"""Minimal loopback-only RTSP/TCP fixture for OpenCV. No external server or DVR."""
import re
import shutil
import socketserver
import struct
import subprocess
import threading
import time
from contextlib import contextmanager


def h264_frame(color):
    encoder = shutil.which("ffmpeg")
    if not encoder:
        from imageio_ffmpeg import get_ffmpeg_exe
        encoder = get_ffmpeg_exe()
    raw = subprocess.check_output([
        encoder, "-loglevel", "error", "-f", "lavfi", "-i", f"color={color}:s=160x96:r=10",
        "-frames:v", "1", "-pix_fmt", "yuv420p", "-c:v", "libx264", "-threads", "1",
        "-preset", "ultrafast", "-tune", "zerolatency", "-g", "1", "-f", "h264", "-"
    ])
    units = [x for x in re.split(b"\\x00\\x00\\x00?\\x01", raw) if x and x[0] & 31 in (7, 8, 5)]
    assert [u[0] & 31 for u in units] == [7, 8, 5] and max(map(len, units)) < 1200
    return units


class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        self.connection.settimeout(5)
        try:
            self.session()
        except (OSError, ValueError):
            return

    def session(self):
        while True:
            line = self.rfile.readline()
            if not line:
                return
            method, target, _ = line.decode().split()
            channel = int(target.split("/")[3])
            headers = {}
            while (line := self.rfile.readline()) not in (b"\r\n", b""):
                name, value = line.decode().split(":", 1)
                headers[name.lower()] = value.strip()
            body = ""
            reply = f"RTSP/1.0 200 OK\r\nCSeq: {headers['cseq']}\r\n"
            if method == "OPTIONS":
                reply += "Public: OPTIONS, DESCRIBE, SETUP, PLAY, TEARDOWN\r\n"
            elif method == "DESCRIBE":
                body = ("v=0\r\no=- 1 1 IN IP4 127.0.0.1\r\ns=synthetic\r\nt=0 0\r\n"
                        "m=video 0 RTP/AVP 96\r\nc=IN IP4 127.0.0.1\r\na=rtpmap:96 H264/90000\r\n"
                        "a=fmtp:96 packetization-mode=1\r\na=control:trackID=0\r\n")
                reply += f"Content-Type: application/sdp\r\nContent-Base: {target}\r\n"
            elif method == "SETUP":
                if "RTP/AVP/TCP" not in headers["transport"]:
                    return
                reply += "Transport: RTP/AVP/TCP;unicast;interleaved=0-1\r\nSession: 12345\r\n"
            else:
                reply += "Session: 12345\r\n"
            self.wfile.write((reply + f"Content-Length: {len(body)}\r\n\r\n" + body).encode())
            if method == "PLAY":
                self.server.plays[channel] += 1
                seq = stamp = 0
                while self.server.up[channel].is_set():
                    for unit in self.server.frames[channel]:
                        marker = 128 if unit[0] & 31 == 5 else 0
                        rtp = struct.pack("!BBHII", 128, 96 | marker, seq, stamp, 12345) + unit
                        self.wfile.write(b"$\x00" + struct.pack("!H", len(rtp)) + rtp)
                        seq = (seq + 1) % 65536
                    stamp += 9000
                    time.sleep(.1)
                return


@contextmanager
def synthetic_server():
    with socketserver.ThreadingTCPServer(("127.0.0.1", 0), Handler) as server:
        server.daemon_threads = True
        server.frames = {i: h264_frame(c) for i, c in enumerate(("red", "green", "blue", "white"), 1)}
        server.plays = dict.fromkeys(server.frames, 0)
        server.up = {i: threading.Event() for i in server.frames}
        for flag in server.up.values():
            flag.set()
        server.urls = {i: f"rtsp://127.0.0.1:{server.server_address[1]}/{i}/" for i in server.frames}
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield server
        finally:
            for flag in server.up.values():
                flag.clear()
            server.shutdown()
            thread.join()


def wait_for(check, timeout=15):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if check():
            return
        time.sleep(.05)
    raise AssertionError("Timed out waiting for synthetic feed state")
