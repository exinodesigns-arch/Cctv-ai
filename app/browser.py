"""Visible native Chromium; Playwright attaches to its loopback-only CDP port."""
import json
import subprocess
from pathlib import Path
from playwright.sync_api import sync_playwright

profile=Path('/data/browser')
prefs=profile/'Default'/'Preferences'
if not prefs.exists():
    prefs.parent.mkdir(parents=True,exist_ok=True)
    prefs.write_text(json.dumps({'download':{'default_directory':'/data/history','prompt_for_download':False},
                                 'profile':{'default_content_setting_values':{'automatic_downloads':2}}}))
with sync_playwright() as p:
    executable=p.chromium.executable_path
# No Playwright pipe or automated login; native browser retains normal controls.
subprocess.run([executable,'--no-sandbox','--user-data-dir='+str(profile),
    '--remote-debugging-port=9222','--remote-debugging-address=127.0.0.1',
    '--window-size=1280,800','--no-first-run','--no-default-browser-check',
    'about:blank'],check=True)
