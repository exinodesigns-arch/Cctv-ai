#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
mkdir -p data/history data/events data/models
if [[ ! -f .env ]]; then
  python3 - <<'PY'
import secrets
from pathlib import Path
Path('.env').write_text('VNC_PASSWORD='+secrets.token_hex(4)+'\nWEBTOP_PASSWORD='+secrets.token_urlsafe(22)+'\nTELEGRAM_BOT_TOKEN=\nTELEGRAM_CHAT_ID=\nTELEGRAM_IMAGES=0\n')
PY
fi
chmod 600 .env
echo "Secrets generated in .env. Keep private; open it locally for your VNC password."
echo "Check GitHub billing and private port visibility BEFORE building."
