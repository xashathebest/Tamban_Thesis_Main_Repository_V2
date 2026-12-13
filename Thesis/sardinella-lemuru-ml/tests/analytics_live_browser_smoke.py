"""Verify Analytics against actual tracking, persistence, API and headless Chrome.

Uses temporary data and fixture grades, without loading weights or a camera.
Run: python tests/analytics_live_browser_smoke.py
"""
from __future__ import annotations

import base64
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from urllib.request import Request, urlopen

from websockets.sync.client import connect
from dashboard_status_smoke import free_port, wait_json

ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = ROOT.parent / "tmp" / "analytics_live_smoke"


def main():
    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    hidden = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    api_port, cdp_port = free_port(), free_port()
    origin = f"http://127.0.0.1:{api_port}"
    results = []
    with tempfile.TemporaryDirectory(prefix="tamban_analytics_") as tmp, (ARTIFACTS / "server.log").open("w", encoding="utf-8") as log:
        env = dict(os.environ, LEMURU_PORT=str(api_port), FISH_INSPECTION_DB_PATH=str(Path(tmp)/"history.sqlite3"),
                   YOLO_CONFIG_DIR=tmp, YOLO_AUTOINSTALL="false", PYTHONIOENCODING="utf-8")

        def start():
            server = subprocess.Popen([sys.executable, "-X", "utf8", "-m", "tests.analytics_live_browser_server"],
                                      cwd=ROOT, env=env, stdout=log, stderr=log, creationflags=hidden)
            wait_json(origin+"/api/status/live", server, timeout=60)
            return server

        def post(path, payload=None):
            request = Request(origin+path, data=json.dumps(payload or {}).encode(), headers={"Content-Type":"application/json"})
            with urlopen(request, timeout=20) as response:
                return json.load(response)

        api = browser = None
        try:
            api = start()
            chrome_args = [r"C:\Program Files\Google\Chrome\Application\chrome.exe", "--headless=new", "--disable-gpu",
                           "--no-first-run", f"--user-data-dir={Path(tmp)/'chrome'}", f"--remote-debugging-port={cdp_port}",
                           "--remote-allow-origins=*", origin]
            if os.getenv("TAMBAN_CHROME_NO_SANDBOX", "").lower() in {"1", "true", "yes", "on"}:
                chrome_args.insert(1, "--no-sandbox")
            browser = subprocess.Popen(chrome_args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=hidden)
            targets = wait_json(f"http://127.0.0.1:{cdp_port}/json", browser)
            page = next(target for target in targets if target.get("type") == "page")
            with connect(page["webSocketDebuggerUrl"], open_timeout=5) as ws:
                serial = 0

                def command(method, params=None):
                    nonlocal serial
                    serial += 1
                    ws.send(json.dumps({"id":serial, "method":method, "params":params or {}}))
                    while True:
                        response = json.loads(ws.recv(timeout=30))
                        if response.get("id") == serial:
                            if "error" in response:
                                raise AssertionError(response)
                            return response.get("result", {})

                def evaluate(expression):
                    result = command("Runtime.evaluate", {"expression":expression, "returnByValue":True, "awaitPromise":True})
                    if result.get("exceptionDetails"):
                        raise AssertionError(result)
                    return result.get("result", {}).get("value")

                def wait_for(expression, label, timeout=25):
                    deadline = time.monotonic()+timeout
                    while time.monotonic() < deadline:
                        if evaluate(expression):
                            results.append(label)
                            return
                        time.sleep(.25)
                    raise AssertionError(f"Timed out: {label}; "+str(evaluate("document.querySelector('#sa-status')?.textContent")))

                def screenshot(name):
                    data = command("Page.captureScreenshot", {"format":"png", "captureBeyondViewport":True})["data"]
                    (ARTIFACTS / name).write_bytes(base64.b64decode(data))

                total = "document.querySelector('#sa-kpis strong')?.textContent"
                command("Emulation.setDeviceMetricsOverride", {"width":1440,"height":1050,"deviceScaleFactor":1,"mobile":False})
                wait_for("Boolean(window.TambanInspection)", "application loaded")
                evaluate("window.TambanInspection.showView('analytics')")
                wait_for(total+" === '0'", "empty persisted state")
                stamp = datetime.now(timezone.utc).isoformat()
                post("/__test__/finalize", {"track_id":1, "timestamp":stamp})
                wait_for(total+" === '1' && document.querySelectorAll('#sa-latest-body tr[data-inspection-id]').length===1", "new finalized fish appears automatically")
                assert evaluate("/\\d{1,2}:\\d{2}:\\d{2}/.test(document.querySelector('.ax-inspection-time').textContent)")
                post("/__test__/finalize", {"track_id":1, "timestamp":stamp})
                time.sleep(2)
                assert evaluate(total) == "1"
                results.append("repeated frames count once")
                for identity, grade in enumerate(("Class B", "Class C", "Rejected", "Ungraded"), 2):
                    post("/__test__/finalize", {"track_id":identity, "grade":grade, "timestamp":stamp})
                wait_for(total+" === '5' && document.querySelectorAll('#sa-latest-body tr[data-inspection-id]').length===5", "all five grades and identical timestamps")
                assert evaluate("new Set([...document.querySelectorAll('#sa-latest-body tr[data-inspection-id]')].map(x=>x.dataset.inspectionId)).size") == 5
                assert evaluate("document.querySelector('#sa-chart-grade-trends svg') !== null")
                evaluate("document.querySelector('#sa-session-toggle').click()")
                assert evaluate("document.querySelectorAll('.ax-session-option').length") <= 28
                assert evaluate("document.querySelector('#sa-session-options').getBoundingClientRect().height") <= 240
                evaluate("document.querySelector('#sa-session-search').value='history-059';document.querySelector('#sa-session-search').dispatchEvent(new Event('input'))")
                wait_for("document.querySelectorAll('.ax-session-option').length===4", "bounded searchable session selector")
                evaluate("document.querySelector('#sa-session-toggle').click();document.querySelector('#sa-grade').value='Class B';document.querySelector('#sa-filters').requestSubmit()")
                wait_for(total+" === '1'", "grade filter matches counters and records")
                evaluate("document.querySelector('#sa-refresh').click()")
                wait_for("document.querySelector('#sa-grade').value==='Class B' && "+total+"==='1'", "refresh preserves grade filter")
                evaluate("document.querySelector('#sa-records').click()")
                wait_for("document.querySelector('#sh-grade')?.value==='Class B' && document.querySelectorAll('#sh-records .sw-fish-card').length===1", "View All retains selected grade")
                evaluate("document.querySelector('#sh-clear').click()")
                wait_for("document.querySelectorAll('#sh-records .sw-fish-card').length===5", "history filters can be cleared")
                evaluate("window.TambanInspection.showView('analytics')")
                evaluate("document.querySelector('#sa-grade').value='';document.querySelector('#sa-filters').requestSubmit()")
                wait_for(total+" === '5'", "all grades restored")
                post("/__test__/camera", {"status":"disconnected"})
                wait_for("document.querySelector('#sa-camera-state').textContent.includes('disconnected')", "camera disconnect visible")
                assert evaluate(total) == "5"
                post("/__test__/camera", {"status":"connected"})
                wait_for("document.querySelector('#sa-camera-state').textContent.includes('connected')", "camera reconnect visible")
                screenshot("analytics-desktop.png")
                assert evaluate("getComputedStyle(document.querySelector('.ax-latest-table td')).display") == "table-cell"
                evaluate("document.querySelector('.ax-evidence-link').click()")
                wait_for("Boolean(document.querySelector('#history-analysis-dialog[open]'))", "persisted evidence opens")
                evaluate("document.querySelector('#history-analysis-dialog').close()")
                api.terminate(); api.wait(timeout=20)
                wait_for("document.querySelector('#sa-sync-state').textContent.includes('Reconnecting')", "connection failure keeps saved results")
                assert evaluate(total) == "5"
                api = start()
                wait_for("document.querySelector('#sa-sync-state').textContent==='Live saved results' && "+total+"==='5'", "backend restart resynchronizes persisted history", timeout=40)
                post("/__test__/session")
                post("/__test__/finalize", {"track_id":1, "grade":"Class B"})
                wait_for(total+" === '6'", "new session can reuse track ID without collisions")
                assert evaluate("new Set([...document.querySelectorAll('#sa-latest-body tr[data-inspection-id]')].map(x=>x.dataset.inspectionId)).size") == 6
                evaluate("document.querySelector('#sa-session').value='current';document.querySelector('#sa-session').dispatchEvent(new Event('change'))")
                wait_for(total+" === '1'", "current session scope updates cards and table")
                evaluate("document.querySelector('#sa-session').value='';document.querySelector('#sa-session').dispatchEvent(new Event('change'))")
                wait_for(total+" === '6'", "all sessions scope restored")
                command("Emulation.setDeviceMetricsOverride", {"width":390,"height":844,"deviceScaleFactor":1,"mobile":True})
                time.sleep(.6)
                assert evaluate("document.documentElement.scrollWidth<=window.innerWidth+1")
                assert evaluate("getComputedStyle(document.querySelector('.ax-latest-table td')).display") == "table-cell"
                screenshot("analytics-mobile.png")
                command("Page.reload")
                wait_for("Boolean(window.TambanInspection)", "page reload loaded")
                evaluate("window.TambanInspection.showView('analytics')")
                wait_for(total+" === '6'", "page refresh preserves all saved records")
                (ARTIFACTS/"browser-state.json").write_text(json.dumps(evaluate("({status:document.querySelector('#sa-sync-state').textContent,totals:document.querySelector('#sa-kpis').innerText,rows:document.querySelector('#sa-latest-body').innerText})"),indent=2), encoding="utf-8")
            (ARTIFACTS/"results.json").write_text(json.dumps(results,indent=2), encoding="utf-8")
            print(json.dumps({"passed":len(results),"checks":results,"artifacts":str(ARTIFACTS)},indent=2))
        finally:
            for process in (browser, api):
                if process is not None and process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=20)
                    except subprocess.TimeoutExpired:
                        process.kill(); process.wait(timeout=10)


if __name__ == "__main__":
    main()
