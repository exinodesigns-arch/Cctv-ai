import json, os, sqlite3, threading, time, socket
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from uuid import uuid4
from zoneinfo import ZoneInfo

from fastapi import FastAPI, HTTPException, Request as Incoming
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from app.rtsp import configured_channels, readers
from app.core import origin, regions, crop_bounds, DEFAULT_REGIONS, CLASSES

DATA=Path(os.getenv("LAB_DATA","/data"))
for folder in ("events","history","models"):
    (DATA/folder).mkdir(parents=True,exist_ok=True)
DB=DATA/"events.db"
IST=ZoneInfo("Asia/Kolkata")
app=FastAPI(title="Private CCTV lab",docs_url=None,redoc_url=None,openapi_url=None)
lock=threading.Lock()
stop=threading.Event()
state={"mode":"idle","message":"Ready — no monitoring active","processed":0}
worker=None
model=None

def utcnow():
    return datetime.now(timezone.utc)

def connect_db():
    con=sqlite3.connect(DB,timeout=10)
    con.row_factory=sqlite3.Row
    return con

with connect_db() as db:
    db.execute("""CREATE TABLE IF NOT EXISTS events(
        id TEXT PRIMARY KEY, stamp TEXT, camera INTEGER, label TEXT,
        confidence REAL, source TEXT, image TEXT)""")
    db.execute("CREATE INDEX IF NOT EXISTS idx_stamp ON events(stamp)")

def update(**kw):
    with lock:
        state.update(kw)

def list_events(camera=None,label=None,day=None,source=None):
    filters=[]; vals=[]
    for col,val in (("camera",camera),("label",label),("source",source)):
        if val not in (None,""):
            filters.append(col+"=?"); vals.append(val)
    if day:
        try:
            d=datetime.strptime(day,"%Y-%m-%d").replace(tzinfo=IST)
        except ValueError:
            raise HTTPException(400,"Invalid date")
        filters.append("stamp>=? AND stamp<?")
        vals.extend([d.astimezone(timezone.utc).isoformat(),(d+timedelta(days=1)).astimezone(timezone.utc).isoformat()])
    query="SELECT * FROM events"+(" WHERE "+" AND ".join(filters) if filters else "")+" ORDER BY stamp DESC LIMIT 300"
    with connect_db() as db:
        return [dict(r) for r in db.execute(query,vals)]

def allowed_page(p,expected):
    from playwright.sync_api import Error
    endpoint=os.getenv("CDP_URL","http://127.0.0.1:9222")
    u=urlsplit(endpoint)
    if u.hostname not in ("localhost","127.0.0.1"):
        endpoint=f"http://{socket.gethostbyname(u.hostname)}:{u.port}"
    browser=p.chromium.connect_over_cdp(endpoint,timeout=8000)
    for ctx in browser.contexts:
        for page in reversed(ctx.pages):
            try:
                if origin(page.url)==expected:
                    return browser,page
            except (ValueError,Error):
                pass
    raise RuntimeError("No tab matches the authorized HTTPS origin. Open live view in the remote browser.")

def capture(page, expected):
    if origin(page.url)!=expected:
        raise RuntimeError("Browser navigated away from approved origin.")
    content=page.screenshot(type="jpeg",quality=78,timeout=8000)
    if origin(page.url)!=expected:
        raise RuntimeError("Browser origin changed.")
    return content

def load_model():
    global model
    if model is None:
        from ultralytics import YOLO
        model=YOLO(str((DATA/"models"/"yolov8n.pt").resolve()))
    return model

def alert(label,cam,stamp,image):
    token=os.getenv("TELEGRAM_BOT_TOKEN","")
    chat=os.getenv("TELEGRAM_CHAT_ID","")
    if not token or not chat:
        return
    msg=f"CCTV detection: {label}, camera {cam}, {stamp.astimezone(IST):%d %b %H:%M:%S IST}"
    try:
        # No snapshots leave the server unless explicitly enabled.
        if os.getenv("TELEGRAM_IMAGES","0")=="1":
            boundary=uuid4().hex
            body=b""
            for k,v in (("chat_id",chat),("caption",msg)):
                body+=f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode()
            body+=f"--{boundary}\r\nContent-Disposition: form-data; name=\"photo\"; filename=\"event.jpg\"\r\nContent-Type: image/jpeg\r\n\r\n".encode()+image+f"\r\n--{boundary}--\r\n".encode()
            req=Request(f"https://api.telegram.org/bot{token}/sendPhoto",body,{"Content-Type":f"multipart/form-data; boundary={boundary}"})
        else:
            req=Request(f"https://api.telegram.org/bot{token}/sendMessage",json.dumps({"chat_id":chat,"text":msg}).encode(),{"Content-Type":"application/json"})
        with urlopen(req,timeout=5) as res:
            if not json.load(res).get("ok"):
                update(alert_warning="Telegram rejected alert")
    except Exception:
        # Never return the request URL: it contains the bot token.
        update(alert_warning="Telegram delivery failed. Check bot setup and network.")

def save_event(cam,label,conf,stamp,source,frame,notify):
    import cv2
    eid=uuid4().hex
    name=eid+".jpg"
    ok,encoded=cv2.imencode(".jpg",frame,[cv2.IMWRITE_JPEG_QUALITY,75])
    if not ok:
        return
    image=encoded.tobytes()
    (DATA/"events"/name).write_bytes(image)
    with connect_db() as db:
        db.execute("INSERT INTO events VALUES (?,?,?,?,?,?,?)",(eid,stamp.isoformat(),cam,label,conf,source,name))
        # Keep bounded event storage, newest 1000 entries.
        expired=db.execute("SELECT id,image FROM events ORDER BY rowid DESC LIMIT -1 OFFSET 1000").fetchall()
        for row in expired:
            db.execute("DELETE FROM events WHERE id=?",(row["id"],))
            (DATA/"events"/row["image"]).unlink(missing_ok=True)
    if notify:
        alert(label,cam,stamp,image)

def analyse(frame,rects,stamp,source,last,cooldown,notify,camera_base=1):
    import cv2
    h,w=frame.shape[:2]
    tiles=[]
    for rect in rects:
        x,y,x2,y2=crop_bounds(rect,w,h)
        tiles.append(frame[y:y2,x:x2].copy())
    predictions=load_model().predict(tiles,imgsz=320,conf=.5,classes=list(CLASSES),device="cpu",verbose=False)
    for i,(tile,pred) in enumerate(zip(tiles,predictions)):
        cam=camera_base+i
        best={}
        for box in pred.boxes:
            k=int(box.cls.item()); conf=float(box.conf.item())
            if k in CLASSES:
                best[k]=max(best.get(k,0),conf)
        for k,conf in best.items():
            key=(cam,k)
            t=stamp.timestamp()
            if t-last.get(key,float("-inf"))>=cooldown:
                save_event(cam,CLASSES[k],conf,stamp,source,tile,notify)
                last[key]=t

def live_job(expected,rects,minutes,interval):
    import cv2, numpy as np
    from playwright.sync_api import sync_playwright
    deadline=time.monotonic()+minutes*60
    last={}
    count=0
    with sync_playwright() as p:
        browser,page=allowed_page(p,expected)
        while not stop.is_set() and time.monotonic()<deadline:
            started=time.monotonic()
            data=capture(page,expected)
            frame=cv2.imdecode(np.frombuffer(data,np.uint8),cv2.IMREAD_COLOR)
            if frame is None or frame.std()<3:
                update(message="Blank/unavailable video; verify browser playback")
            else:
                analyse(frame,rects,utcnow(),"live",last,60,True)
                count+=1
                update(processed=count,message="Monitoring — sampled frames, not full-rate video")
            stop.wait(max(.1,interval-(time.monotonic()-started)))

def rtsp_job(channels, minutes, interval):
    deadline = time.monotonic() + minutes * 60
    last, seen, due = {}, {}, {}
    count = 0
    with readers(channels, deadline) as active:
        while not stop.is_set() and time.monotonic() < deadline:
            health = {}
            for cam, (slot, process) in active.items():
                if stop.is_set() or time.monotonic() >= deadline:
                    break
                if not process.is_alive():
                    health[cam] = "reader stopped"
                    continue
                ready = time.monotonic() >= due.get(cam, 0)
                status, stamp, frame = slot.latest(seen.get(cam, 0) if ready else float("inf"))
                health[cam] = status
                if frame is None:
                    continue
                seen[cam] = stamp
                due[cam] = time.monotonic() + interval
                received = utcnow() - timedelta(seconds=max(0, time.monotonic() - stamp))
                analyse(frame, [[0,0,1,1]], received, "rtsp", last, 60, True, cam)
                count += 1
            online = sum(v == "online" for v in health.values())
            update(processed=count, cameras=health,
                   message=f"RTSP · {online}/{len(active)} online · full frames")
            stop.wait(0.2)


def history_job(path,cam,start,minutes):
    import cv2
    cap=cv2.VideoCapture(str(path))
    try:
        if not cap.isOpened():
            raise RuntimeError("Video cannot be decoded; export MP4 from authorized playback.")
        fps=cap.get(cv2.CAP_PROP_FPS)
        if not (0<fps<=240):
            raise RuntimeError("Video frame rate unavailable")
        frames=cap.get(cv2.CAP_PROP_FRAME_COUNT)
        deadline=time.monotonic()+minutes*60
        last={}; count=0; pos=0
        while not stop.is_set() and time.monotonic()<deadline:
            cap.set(cv2.CAP_PROP_POS_FRAMES,pos)
            ok,frame=cap.read()
            if not ok:
                break
            stamp=start+timedelta(seconds=pos/fps)
            analyse(frame,[[0,0,1,1]],stamp,"history",last,10,False,cam)
            count+=1
            update(processed=count,message=f"Historical samples: {count}; video offset {pos/fps:.1f}s",progress=min(100,round(100*pos/frames,1)) if frames>0 else None)
            pos+=max(1,round(fps*2))
        if not stop.is_set() and time.monotonic()>=deadline:
            update(message="Time limit reached; historical results may be partial")
        else:
            update(message="Historical scan stopped" if stop.is_set() else "Historical scan completed")
    finally:
        cap.release()

def start_job(mode,fn,*args):
    global worker
    with lock:
        if worker and worker.is_alive():
            raise HTTPException(409,"A job is already running")
        stop.clear()
        state.clear(); state.update(mode=mode,message="Starting; first model load may download weights",processed=0)
        def run():
            try:
                fn(*args)
                if mode in ("live", "rtsp"):
                    update(message="Monitoring stopped" if stop.is_set() else "Monitoring time limit reached")
            except Exception as e:
                # Never log browser URLs, Telegram tokens or raw exception payloads.
                update(message=str(e) if isinstance(e,RuntimeError) and str(e).startswith(("No tab matches","Browser navigated","Browser origin","Video cannot","Video frame")) else f"Job failed ({type(e).__name__}); verify browser, model download and input.")
            finally:
                update(mode="idle", cameras={})
        worker=threading.Thread(target=run,daemon=True)
        worker.start()

@app.middleware("http")
async def private_requests(request:Incoming,call_next):
    if request.method not in ("GET","HEAD","OPTIONS") and request.headers.get("x-lab-request")!="1":
        return Response("Request header required",status_code=403)
    response=await call_next(request)
    response.headers["Cache-Control"]="no-store"
    response.headers["X-Content-Type-Options"]="nosniff"
    response.headers["Referrer-Policy"]="no-referrer"
    response.headers["X-Frame-Options"]="DENY"
    return response

@app.get("/")
def home():
    return FileResponse("/opt/lab/web/index.html" if Path("/opt/lab/web/index.html").exists() else Path(__file__).resolve().parents[1]/"web/index.html")

@app.get("/api/status")
def status():
    with lock:
        return dict(state, rtsp_enabled=os.getenv("RTSP_ENABLED") == "1",
                    telegram=bool(os.getenv("TELEGRAM_BOT_TOKEN") and os.getenv("TELEGRAM_CHAT_ID")),
                    telegram_images=os.getenv("TELEGRAM_IMAGES") == "1")

@app.post("/api/preview")
def preview(body:dict):
    try:
        expected=origin(body.get("url",""))
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            browser,page=allowed_page(p,expected)
            return Response(capture(page,expected),media_type="image/jpeg")
    except Exception:
        raise HTTPException(400,"Open the authorized HTTPS live view; verify Chromium and the exact origin.")

@app.post("/api/live")
def live(body:dict):
    try:
        expected=origin(body.get("url",""))
        rects=regions(body.get("regions",DEFAULT_REGIONS))
        minutes=int(body.get("minutes",15)); interval=float(body.get("interval",3))
        if not 1<=minutes<=30 or not 2<=interval<=30:
            raise ValueError("Use 1–30 minutes and 2–30 seconds between samples")
    except (ValueError,TypeError) as e:
        raise HTTPException(400,str(e))
    start_job("live",live_job,expected,rects,minutes,interval)
    return {"ok":True}

@app.post("/api/rtsp")
def direct(body: dict):
    if os.getenv("RTSP_ENABLED") != "1" or body.get("confirm") is not True:
        raise HTTPException(403, "Enable RTSP locally and confirm this session first.")
    minutes, interval = body.get("minutes", 1), body.get("interval", 3)
    if (set(body) - {"minutes", "interval", "confirm"}
            or type(minutes) is not int or not 1 <= minutes <= 30
            or type(interval) not in (int, float) or not 2 <= interval <= 30):
        raise HTTPException(400, "Use 1–30 minutes and 2–30 seconds. Configure channels locally.")
    try:
        channels = configured_channels(DATA/"rtsp.json")
    except (ValueError, OSError, RecursionError):
        raise HTTPException(400, "Check private data/rtsp.json, credentials and channel paths.") from None
    start_job("rtsp", rtsp_job, channels, minutes, interval)
    return {"ok": True}


@app.post("/api/stop")
def halt():
    stop.set()
    return {"ok":True}

@app.get("/api/history/files")
def history_files():
    return sorted(p.name for p in (DATA/"history").iterdir() if p.is_file() and not p.is_symlink() and p.suffix.lower() in (".mp4",".avi",".mkv",".mov"))

@app.post("/api/history")
def history(body:dict):
    try:
        name=body["file"]
        if name not in history_files():
            raise ValueError("Select an existing exported video")
        cam=int(body["camera"]); minutes=int(body.get("minutes",15))
        start=datetime.fromisoformat(body["start"])
        if start.tzinfo is None:
            start=start.replace(tzinfo=IST)
        if not 1<=cam<=4 or not 1<=minutes<=30:
            raise ValueError("Invalid camera or duration")
    except (KeyError,ValueError,TypeError) as e:
        raise HTTPException(400,str(e))
    start_job("history",history_job,DATA/"history"/name,cam,start.astimezone(timezone.utc),minutes)
    return {"ok":True}

@app.get("/api/events")
def events(camera:int|None=None,label:str|None=None,day:str|None=None,source:str|None=None):
    return list_events(camera,label,day,source)

@app.get("/api/events/{eid}/image")
def event_image(eid:str):
    if len(eid)!=32 or any(c not in "0123456789abcdef" for c in eid):
        raise HTTPException(404)
    with connect_db() as db:
        row=db.execute("SELECT image FROM events WHERE id=?",(eid,)).fetchone()
    if not row or not (DATA/"events"/row["image"]).exists():
        raise HTTPException(404)
    return FileResponse(DATA/"events"/row["image"],media_type="image/jpeg")

@app.post("/api/purge")
def purge():
    with lock:
        if worker and worker.is_alive():
            raise HTTPException(409,"Stop monitoring first")
        with connect_db() as db:
            db.execute("DELETE FROM events")
        for p in (DATA/"events").glob("*.jpg"):
            p.unlink()
    return {"ok":True}

web_dir=Path(__file__).resolve().parents[1]/"web"
app.mount("/static",StaticFiles(directory=web_dir),name="static")
