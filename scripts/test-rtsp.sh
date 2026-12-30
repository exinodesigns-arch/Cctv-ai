#!/usr/bin/env bash
# No live inputs, credentials, Docker, model weights or Telegram needed.
set -euo pipefail
cd "$(dirname "$0")/.."
work="$(mktemp -d)"
trap 'rm -rf -- "$work"' EXIT
python3 -m venv "$work/env"
"$work/env/bin/python" -m pip install --disable-pip-version-check --no-cache-dir -q -r requirements-test.txt
unset TELEGRAM_BOT_TOKEN TELEGRAM_CHAT_ID TELEGRAM_IMAGES RTSP_ENABLED
export LAB_DATA="$work/data" PYTHONDONTWRITEBYTECODE=1
"$work/env/bin/python" -m unittest discover -s tests -v
