# Cctv-ai • direct RTSP review and Android setup

This is a local review build against [main at 4efef8c](https://github.com/exinodesigns-arch/Cctv-ai/tree/4efef8c17ddf1783598e64f7ac8bad865179a0d8). Nothing is deployed. Publishing and connecting to a live DVR require separate approvals. The steps in the first section use generated video only.

## 1. Test from Android without a camera

1. Check [included Codespaces usage](https://docs.github.com/en/codespaces/troubleshooting/troubleshooting-included-usage) for both compute and storage. Use a personal allowance with extra spending blocked. If a paid account would be billed or you cannot confirm a zero-spend limit, run the same test locally on Linux instead.
2. Download **Cctv-ai-RTSP.patch** to your phone. In Chrome select **Desktop site** and use landscape mode. Open [Cctv-ai](https://github.com/exinodesigns-arch/Cctv-ai), then **Code → Codespaces**. Use a clean codespace on main with two cores. Keep existing work separate. A Codespace runs on GitHub's computer, even when you control it from Android.
3. In the VS Code web editor, use Explorer's folder menu or long-press the repository root and select **Upload**. Pick the patch from Downloads. Do not upload a DVR password, recordings, bot secrets or your .env. Use **Terminal → New Terminal**. Confirm the terminal is in the repository root.
4. Run this block. It checks the base and applies changes only to the Codespace working tree. No push, deployment, Telegram message or camera connection occurs.

```bash
test "$(git rev-parse HEAD)" = 4efef8c17ddf1783598e64f7ac8bad865179a0d8 &&
git apply --check Cctv-ai-RTSP.patch &&
git apply Cctv-ai-RTSP.patch &&
bash scripts/test-rtsp.sh
```

If the base differs or the patch fails, leave the checkout intact. As an alternative, upload **Cctv-ai-RTSP.zip** into an empty working directory and run the commands below. Use this route if Android renames the patch, or if you prefer a standalone copy. Skip patching when using the ZIP.

```bash
python3 -m zipfile -e Cctv-ai-RTSP.zip .
cd Cctv-ai-RTSP
bash scripts/test-rtsp.sh
```

The script uses Python 3.11 or 3.12 with venv on Linux x86-64. On a fresh Ubuntu 24.04 Codespace missing venv, run `sudo apt-get update && sudo apt-get install -y python3 python3-venv`, then retry **only** `bash scripts/test-rtsp.sh`. The script downloads free test dependencies into a temporary environment. It uses FFmpeg with libx264 from the system or the bundled imageio-ffmpeg package. No Docker build or YOLO weights are needed for the tests.

**Expected result** — 13 tests and OK. A local RTSP server binds to a random loopback port for the tests. Do not forward it. Four different H.264 frames travel over RTSP/TCP. Channel 2 drops and reconnects while the others keep updating. The API test substitutes detector output and intercepts Telegram, then checks event records, channel IDs, cooldown and shutdown. It never reads your DVR file.

**Optional dashboard preview with no live credentials** — From the project root on a clean copy, run the commands below only if disk space and included compute allow. The image build is considerably larger than the tests.

```bash
bash scripts/setup.sh
docker compose build lab
RTSP_ENABLED=0 docker compose up -d lab
```

In **Ports**, verify 8000 and 6080 are **Private**. Open only 8000. You should see **Idle** and **Direct RTSP · Off**. Leave the portal unsigned and do not select any live action. The dashboard has no separate login. Never publish the dashboard, noVNC, Webtop, debugging or DVR ports.

Run `docker compose down` if you started the lab, then go to [Codespaces](https://github.com/codespaces) → **… → Stop codespace**. Closing Chrome alone can leave compute running. Retained storage still counts. Delete the test codespace only after preserving any needed work.

## 2. Plan the private route

Use one recorder with up to four camera channels. The app initiates TCP connections to its configured private IPv4 address. There is no port forwarding, discovery or vendor cloud login in direct mode. Ordinary RTSP can expose traffic on the network.

| Location of the analysis computer | Configuration |
| --- | --- |
| Same site, preferred | Use an existing trusted computer on the DVR LAN. Reserve the DVR address. Restrict access with the router or VLAN firewall to that computer and the configured RTSP TCP port. |
| Remote site | Use an existing authenticated, encrypted private VPN to the site. Route only the DVR address, for example 192.168.1.50/32, over the tunnel. Allow only the analysis host to reach that address and configured TCP port. Block DVR access if the tunnel drops. |
| GitHub Codespaces | Keep it for synthetic tests. The phone's Wi-Fi or VPN gives no route to the cloud container. A separate approved route from the actual container would be required. Cloud execution also places footage and secrets on a hosted machine. |

For either private route, keep router WAN forwarding, DMZ and UPnP mappings off for the DVR. Never expose RTSP, DVR administration or the lab to the public internet. Check for VPN or Docker subnet overlap. Restrict destination access at the network layer too. The app checks the initial address only and cannot enforce routing or police every media-server redirect. Use a trusted DVR and patched firmware. No paid tunnel, public address or subscription is required for a LAN test.

## 3. Confirm compatibility before a live session

**Stop here until the owner separately approves camera access.** Neither gCMOB nor KVMS playback establishes RTSP support. Verify the exact recorder model, firmware, authorized streaming account, RTSP port, simultaneous session limit and substream settings in the manufacturer's manual or local menu. Do not guess credentials or probe alternative ports.

The example uses a convention from the [CP Plus Vedaan MDVR manual, section 5.6.1](https://cpplusworld.com/vedaan-series/img/User_Manual_MDVR.pdf#page=99). Your DVR may use different paths or lack this feature. Each JSON key is the camera number saved in the log. Values contain only a path and optional query.

| Camera | Example low-resolution path |
| --- | --- |
| 1 | /cam/realmonitor?channel=1&subtype=1 |
| 2 | /cam/realmonitor?channel=2&subtype=1 |
| 3 | /cam/realmonitor?channel=3&subtype=1 |
| 4 | /cam/realmonitor?channel=4&subtype=1 |

Choose H.264 on the extra stream where available. An initial target is 640×360, 5–10 fps and 256–512 kbps per camera. Leave the main recording profile unchanged. Four such feeds total roughly 1–2 Mbps before overhead. Reducing AI sample frequency does not reduce the DVR's network bitrate. Lower resolution can miss distant objects. If RTSP is unsupported, leave it off and follow the browser compatibility checks in README.md or analyse an authorized exported recording.

## 4. Local setup after separate live approval

Use a private Linux host with Docker Compose and the project root as the current directory. The standard container uses UID 1000. Make sure that account can read the private files and write data. Avoid broad permissions or shared machines.

```bash
bash scripts/setup.sh
test -e data/rtsp.json || install -m 600 rtsp.example.json data/rtsp.json
chmod 700 data
chmod 600 .env data/rtsp.json
```

1. Edit **data/rtsp.json** locally. Keep the sample file blank of credentials. Supply a numeric 10.x, 172.16–31.x or 192.168.x address, verified port and a unique view-only account. Enter raw username and password as JSON strings. The app escapes URL characters. Use only verified paths. For the first session, retain only entry "1" under "paths", with no trailing comma. Keep the keys for other cameras when adding them later. No DNS, public host, full URL, token in a path or credentials in the dashboard.
2. Set **RTSP_ENABLED=1** in the private **.env**. Leave Telegram token and chat ID empty for the first live test. Set TELEGRAM_IMAGES=0. Keep both files out of backups, Git, screenshots, shell history and support messages. The container can read mounted data. Never open untrusted pages on this host.
3. Start the dashboard. For a direct-only session with no remote desktop, use this foreground command. Stop any existing lab container first to avoid sharing the database or port.

```bash
docker compose build lab
docker compose run --rm --no-deps -p 127.0.0.1:8000:8000 --entrypoint uvicorn lab app.main:app --host 0.0.0.0 --port 8000 --no-access-log
```

4. On the same computer open [the local dashboard](http://127.0.0.1:8000). The enabled badge indicates permission to configure a session. No DVR connection starts on boot. Review **Direct RTSP**, select one minute and three seconds, confirm the full-frame scope and tap **Start direct monitoring**. Do this only after authorization. Browser crop boundaries do not apply. Direct mode can save an entire camera image on detection.
5. Verify the channel is **online** and sample count advances. Filter the event log by **rtsp**. Confirm channel mapping using an authorized test event. No live preview is shown by the RTSP panel. Press **Stop analysis** and wait for idle. Add the other verified paths to the private JSON and start a separate approved session if the first worked. There is no automatic fallback or second connection via Playwright.
6. After a successful test, Telegram remains optional. Use README section 5 only with explicit permission to send messages to that chat. Configured tokens enable text alerts. Photos also require TELEGRAM_IMAGES=1. Recreate the service after changing environment settings. To return to browser mode, stop the foreground command with Ctrl+C, set RTSP_ENABLED=0 and use `docker compose up -d --build lab`. Remove private configuration when no longer needed.

### Runtime behaviour and recovery

- **One session at a time.** The existing Stop button, 1–30 minute limit and 2–30 second sampling interval apply. A reader per channel continuously decodes over TCP and keeps a single frame, capped at 640 pixels on the longer edge. The CPU model samples each channel independently. A slow model, download or alert request can delay analysis and completion of Stop.
- **Connecting / retrying.** OpenCV uses five-second open/read timeouts and reconnects after 1, 2, 4, 8, 16 and then 30 seconds between consecutive failures. Stop promptly on repeated failures to avoid account lockout. Check rights, path, VPN route, codec and session limits. Raw decoder errors are suppressed to protect credentials.
- **Stalled / reader stopped.** Frames older than six seconds and previously processed samples are skipped. A crashed decoder process requires stopping and restarting the session. A DVR that keeps sending identical new frames can still look online.
- **Events.** The existing YOLO class filter and 60-second cooldown per class and camera apply. The timestamp is based on host receipt time. The existing database retains up to 1,000 event records with snapshots. Review and delete sensitive events when finished. No automatic recording of full RTSP video. History still uses exported files and sends no alerts.

### References

[GitHub private networking](https://docs.github.com/en/codespaces/developing-in-a-codespace/connecting-to-a-private-network) · [Private port settings](https://docs.github.com/en/codespaces/developing-in-a-codespace/forwarding-ports-in-your-codespace) · [Stopping a Codespace](https://docs.github.com/en/codespaces/developing-in-a-codespace/stopping-and-starting-a-codespace) · [Network segmentation and remote access](https://www.cisa.gov/sites/default/files/2023-04/CISA%20TIC%203.0%20Remote%20User%20Use%20Case_508c.pdf#page=45)
