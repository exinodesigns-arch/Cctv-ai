"""Opt-in, private DVR inputs. Each isolated decoder owns just one latest frame."""
import ipaddress
import json
import multiprocessing as mp
import os
import re
import time
from contextlib import contextmanager
from urllib.parse import quote

PRIVATE = tuple(map(ipaddress.ip_network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))
CONNECTING, ONLINE, RETRYING = range(3)
STATES = ("connecting", "online", "retrying")
MAX_EDGE = 640
TIMEOUT_MS = 5000
STALE_SECONDS = 6


def configured_channels(path):
    """Read one operator-supplied DVR, never a URL from the API."""
    cfg = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(cfg, dict) or set(cfg) != {"host", "port", "username", "password", "paths"}:
        raise ValueError("Invalid configuration")
    host, port, paths = cfg["host"], cfg["port"], cfg["paths"]
    if not isinstance(host, str) or not any(ipaddress.IPv4Address(host) in net for net in PRIVATE):
        raise ValueError("Use a private IPv4 address")
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError("Invalid port")
    if not isinstance(paths, dict) or not paths or not paths.keys() <= {"1", "2", "3", "4"}:
        raise ValueError("Invalid camera selection")
    credentials = (cfg["username"], cfg["password"])
    if any(not isinstance(s, str) or not s or not s.isprintable() for s in credentials):
        raise ValueError("Missing or invalid credentials")
    auth = ":".join(quote(s, safe="") for s in credentials)
    result = {}
    for cam, suffix in sorted(paths.items()):
        if (not isinstance(suffix, str) or not re.fullmatch(r"/[A-Za-z0-9_./?=&+~-]{1,512}", suffix)
                or "//" in suffix or ".." in suffix):
            raise ValueError("Invalid channel path")
        result[int(cam)] = f"rtsp://{auth}@{host}:{port}{suffix}"
    if len(set(result.values())) != len(result):
        raise ValueError("Duplicate streams")
    return result


class Slot:
    def __init__(self, ctx):
        self.lock = ctx.Lock()
        self.pixels = ctx.RawArray("B", MAX_EDGE * MAX_EDGE * 3)
        self.shape = ctx.RawArray("i", 2)
        self.stamp = ctx.RawValue("d", 0)
        self.state = ctx.RawValue("i", CONNECTING)

    def publish(self, frame):
        import numpy as np
        with self.lock:
            self.shape[:] = frame.shape[:2]
            np.frombuffer(self.pixels, np.uint8, count=frame.size)[:] = frame.ravel()
            self.stamp.value = time.monotonic()
            self.state.value = ONLINE

    def latest(self, after):
        import numpy as np
        if not self.lock.acquire(timeout=0.05):
            return "busy", after, None
        try:
            stamp = self.stamp.value
            if self.state.value != ONLINE:
                return STATES[self.state.value], after, None
            if time.monotonic() - stamp > STALE_SECONDS:
                return "stalled", after, None
            if stamp <= after:
                return "online", after, None
            h, w = self.shape[:]
            frame = np.frombuffer(self.pixels, np.uint8, count=h*w*3).reshape(h, w, 3)
            return "online", stamp, frame.copy()
        finally:
            self.lock.release()


def _decode(url, slot, done, deadline):
    # FFmpeg errors can contain credentials. Silence native output in this child only.
    with open(os.devnull, "wb") as devnull:
        for fd in (1, 2):
            os.dup2(devnull.fileno(), fd)
    os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"] = "rtsp_transport;tcp"
    import cv2
    cv2.setNumThreads(1)
    options = [cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, TIMEOUT_MS,
               cv2.CAP_PROP_READ_TIMEOUT_MSEC, TIMEOUT_MS,
               cv2.CAP_PROP_N_THREADS, 1]
    delay = 1
    while not done.is_set() and time.monotonic() < deadline:
        cap = cv2.VideoCapture()
        try:
            if cap.open(url, cv2.CAP_FFMPEG, options):
                next_copy = 0
                while not done.is_set() and time.monotonic() < deadline:
                    ok, frame = cap.read()
                    if not ok or frame is None or not frame.size:
                        break
                    now = time.monotonic()
                    if now < next_copy:
                        continue
                    scale = MAX_EDGE / max(frame.shape[:2])
                    if scale < 1:
                        frame = cv2.resize(frame, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
                    slot.publish(frame)
                    next_copy = now + 0.25
                    delay = 1
        except Exception:
            # Connection and decode errors stay local to this channel.
            pass
        finally:
            cap.release()
        with slot.lock:
            slot.state.value = RETRYING
        done.wait(max(0, min(delay, deadline - time.monotonic())))
        delay = min(30, delay * 2)


@contextmanager
def readers(channels, deadline):
    ctx = mp.get_context("spawn")
    done = ctx.Event()
    active = {}
    try:
        for cam, url in channels.items():
            slot = Slot(ctx)
            process = ctx.Process(target=_decode, args=(url, slot, done, deadline), daemon=True)
            process.start()
            active[cam] = (slot, process)
        yield active
    finally:
        done.set()
        grace = time.monotonic() + 0.8
        for _, process in active.values():
            process.join(max(0, grace - time.monotonic()))
            if process.is_alive():
                process.kill()
            process.join()
            process.close()
