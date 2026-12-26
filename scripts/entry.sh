#!/usr/bin/env bash
set -euo pipefail
umask 077
mkdir -p /data/history /data/events /data/models /data/browser
Xvfb :99 -screen 0 1280x800x24 -nolisten tcp &
sleep 2
openbox >/tmp/openbox.log 2>&1 &
x11vnc -storepasswd "$VNC_PASSWORD" /tmp/vncpass >/dev/null
x11vnc -display :99 -localhost -rfbauth /tmp/vncpass -forever -shared -rfbport 5900 >/tmp/vnc.log 2>&1 &
websockify --web=/usr/share/novnc 0.0.0.0:6080 localhost:5900 >/tmp/novnc.log 2>&1 &
# Chromium runs as a non-root container user; its debugging port is loopback only.
# Persistent profile enables a manual authorized login; do not expose /data/browser.
if [[ "${CDP_URL}" == "http://127.0.0.1:9222" ]]; then
  python -m app.browser >/tmp/browser.log 2>&1 &
fi
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --no-access-log
