# CCTV Lab — private Codespaces prototype

Built for four authorized CP Plus cameras, **without RTSP**. All inference is CPU-only, and no third-party vision API is required. It captures rendered Chromium tabs using Playwright, not a hidden DVR protocol. This is a prototype, not a permanent surveillance service.

## Before you start: cost and privacy

- GitHub personal Free includes 120 core-hours/month (60 active hours on a 2-core machine) and a storage allowance. Check your actual account allowance and organization policy: https://docs.github.com/en/billing/reference/product-usage-included
- Select a **2-core** Codespace. Check Billing > Budgets and alerts; where available set a Codespaces budget of zero additional spend with stop-on-limit enabled. If you cannot enforce the limit, do not enable paid usage. Build time counts too.
- Start with a 15-minute test. Stop the Codespace from https://github.com/codespaces once finished; stopping the app alone does NOT stop billing. A saved Codespace can still consume storage. Delete the Codespace after exporting needed files, or monitor storage. Do not use keep-alive tricks.
- GitHub stops idle sessions and has a maximum session lifetime; no 24/7 or overnight guarantee. The application itself limits each analysis job to 30 minutes (an in-flight inference/network operation may extend slightly).
- Never make ports public. In VS Code's Ports panel verify 8000, 6080 and optional 3000 say **Private**, not Public. GitHub's authenticated private forwarding is the access boundary; the dashboard has no independent login. On other hosts use an authenticated tunnel; never publish the ports on the internet. Keep the repo private.
- Credentials live in the browser profile and .env (both ignored by git); do not upload either. Do not paste CP Plus passwords into ChatGPT, URLs or logs. GitHub hosts the remote computer and footage may be visible to the hosting environment. Store only authorized footage and follow applicable privacy obligations.
- Snapshots are kept locally inside the Codespace, capped at 1000 events; raw recordings are not continuously recorded. Delete event snapshots and imported videos when no longer needed. Telegram text alerts are optional; snapshots require a separate opt-in.
- No face recognition, identity tracking, license-plate reading or automatic access to old recordings. False positives and missed events are possible. Use only on cameras you are authorized to monitor.

## 1. Repository (not published by the assistant)

Review the ZIP. Once you explicitly approve publishing, place its contents in a new **private** GitHub repository (including hidden .devcontainer and .gitignore). Do not commit data, .env, model weights or footage. In the GitHub repository choose Code > Codespaces > Create codespace. Choose a 2-core machine, and open the web VS Code terminal. No physical desktop is required.

## 2. Install and open

Run from repository root:

    bash scripts/setup.sh
    docker compose build lab
    docker compose up -d lab

Initial build downloads Linux packages, Chromium, CPU PyTorch and Python packages; allow disk space and several minutes. First detection downloads the YOLOv8n weights from Ultralytics. If builds fail, check architecture, disk, network and Docker readiness; do not repeatedly rebuild at the expense of quota.

In Ports open 6080 (private), append /vnc.html?autoconnect=true to the forwarded URL. Enter the VNC password from your local .env file. Open 8000 (private) for the dashboard. If ports are not automatically forwarded, add them in the Ports panel and retain Private visibility. If the VNC websocket fails, check forwarded URL, authentication and browser WebSocket support.

See source docs: https://docs.github.com/en/codespaces/developing-in-a-codespace/forwarding-ports-in-your-codespace and https://docs.github.com/en/codespaces/developing-in-a-codespace/stopping-and-starting-a-codespace

## 3. Mandatory compatibility gate

1. In the noVNC Chromium window, navigate manually to your verified CP Plus web portal (use the portal specified for your DVR series). Sign in normally, including any required verification. Do not bypass security. Select a 2x2 live grid with a low-resolution substream if available.
2. Confirm all four channels actually play and the screen updates for at least two minutes. Legacy ActiveX/Windows-only plugins, native codecs, geolocation or vendor cloud restrictions may make the portal unusable here. gCMOB alone does not establish browser access.
3. Enter the exact HTTPS origin in the CCTV dashboard, click Capture preview. Compare against live view. If blank/black/stale, do not enable detection. Do not capture login forms or other user data.
4. Draw each of the four rectangles on the preview, one per camera, excluding menus and sensitive areas. Click the confirmation and start a 1-minute monitoring test. Make sure the selected browser stays on the same camera layout/tab. After page resize or navigation, stop and recalibrate. Browser tab selection uses matching origin, not channel ID.
5. Confirm expected person/vehicle detections, snapshots and timestamps. The live timestamp is server receipt time, NOT the DVR overlay timestamp. If no events appear, check status and docker compose logs lab. An empty result does not prove no activity. Browser/player freezes cannot be reliably detected by this prototype.

If CP Plus fails this gate, stop here rather than purchasing a VPS. A compatible vendor SDK or Windows KVMS could be needed.

## 4. Historical analysis

Use the portal's own authorized playback controls to choose the camera, date and time and export a recording (MP4 recommended). Chromium requests downloads into data/history; verify exported filename and completion. Alternatively upload an already exported file through the VS Code Explorer into data/history. Proprietary DAV files, encrypted exports or raw DVR disks are not supported; use the vendor's authorized conversion tool.

In the dashboard choose Refresh files, select the video, camera number, recording's exact start local time (IST), and processing cap. Click Analyse video. The worker samples every 2 seconds, detects objects and assigns timestamps from the supplied start time plus frame position. Variable frame rate, gaps in recording and incorrect time input can cause timestamp error. It processes one job at a time; stop live monitoring first. History does not trigger Telegram alerts. Filter events by date, camera, object and source; export visible rows as CSV.

Automated CP Plus date/time UI selection is not implemented: DVR model, actual portal markup and playback export must be verified first. Playwright is already used for tab capture, and a portal-specific adapter can be added after this test. No automatic footage reconstruction.

## 5. Telegram

Create your bot via the official BotFather and get your chat ID using Telegram's documented bot API, or use a known authorized private chat ID. Start the bot in your own Telegram conversation. Edit .env privately (never send token in chat), set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID. Keep TELEGRAM_IMAGES=0 for text only; set 1 only if authorized to share images with Telegram and all recipients. Restart with:

    docker compose up -d --force-recreate lab

Live detections are throttled to one detection per class per camera per 60 seconds. Telegram sends when a qualifying detection occurs, not on a timer. A failed delivery is reported in the status; no retry queue. History never sends alerts.

## 6. Optional Docker Webtop desktop

The modern LinuxServer Webtop uses Selkies, not noVNC. The default lab uses noVNC independently, so you don't pay compute for two desktops unnecessarily. If you want Webtop as the **actual** Chromium source, stop lab first, then:

    docker compose down
    docker compose -f compose.yaml -f compose.webtop.yaml --profile webtop up -d --build

Forward 3000 privately, open it, sign in with username cctv and WEBTOP_PASSWORD from .env. In Webtop's terminal run:

    start-cctv-browser

This launches a dedicated Chromium profile with an internal-only CDP bridge. Use that Chromium window, not the preinstalled browser. Do not forward 9222 or 9223. Playwright attaches through Docker's private network. Repeat the mandatory compatibility gate. If Webtop demands HTTPS or fails over forwarded websockets, revert to the default noVNC setup; do not disable port privacy. Webtop runs a second desktop, may exceed a 2-core machine's practical resources, and is not proven in Codespaces. Stop it when not testing.

    docker compose -f compose.yaml -f compose.webtop.yaml --profile webtop down
    docker compose up -d lab

Webtop is documented at https://docs.linuxserver.io/images/docker-webtop/. Playwright CDP at https://playwright.dev/python/docs/api/class-browsertype#browser-type-connect-over-cdp.

## 7. Shut down

Click Stop analysis. Export only necessary event rows/footage. Use Delete all events to remove database entries and event snapshots. Close the browser session and sign out of CCTV when finished. To stop containers:

    docker compose down

For Webtop use the profile-specific down command above. Stop the **Codespace itself** via GitHub's Codespaces list. Delete the Codespace and remove its credentials/recordings as appropriate. Avoid logging or committing secrets.

## 8. Development and scope

- app/browser.py: Chromium source
- app/main.py: Playwright capture, CPU YOLO, OpenCV video analysis, SQLite, Telegram, FastAPI
- app/core.py: validated normalized coordinates and authorized origins
- web/: responsive dashboard
- compose.yaml: local-only forwarded ports, CPU/memory caps, optional Webtop
- .devcontainer/: Codespaces Docker-in-Docker configuration

Run lightweight API tests in a compatible Python environment with FastAPI/httpx:

    python -m unittest discover -s tests -v

Runtime validation still required: Docker build, Chromium CDP, Webtop, actual CP Plus codecs and playback, YOLO inference and Telegram delivery. No real credentials or live footage are included. This code is intended for private evaluation; check the Ultralytics AGPL/enterprise licensing requirements before commercial deployment or redistribution of integrated software. See https://www.ultralytics.com/license. Dependencies use pinned prototype versions; update and security-review before production. Chromium uses container isolation rather than its own browser sandbox (Playwright default); only browse the verified CCTV portal in this lab.

## Validation report

Local validation: seven API/core tests passed; JavaScript and Bash syntax checks passed; Python byte-compilation and Compose YAML parsing passed. Full browser smoke test could not start: this build environment lacks the actual Chromium executable and Docker. No deployed Codespace, actual camera feed, AI model inference or Telegram bot was tested. Treat the first deployment as a compatibility experiment.
