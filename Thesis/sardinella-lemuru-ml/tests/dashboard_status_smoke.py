"""Headless Chrome smoke test for status polling; requires websockets and Chrome."""
from __future__ import annotations

import json
import argparse
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
from urllib.request import urlopen

from websockets.sync.client import connect
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.api.database import InspectionDatabase


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def wait_json(url: str, process: subprocess.Popen, timeout: float = 30) -> object:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline and process.poll() is None:
        try:
            with urlopen(url, timeout=1) as response:
                return json.load(response)
        except OSError:
            time.sleep(.2)
    raise RuntimeError(f"Service did not respond: {url}; exit={process.poll()}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--profile-file", type=Path)
    args = parser.parse_args()
    chrome = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")
    if not chrome.is_file():
        raise RuntimeError("Chrome executable not found")
    api_port, cdp_port = free_port(), free_port()
    with tempfile.TemporaryDirectory(prefix="tamban_dashboard_") as tmp:
        env = dict(os.environ, LEMURU_PORT=str(api_port), FISH_INSPECTION_DB_PATH=str(Path(tmp) / "test.sqlite3"), YOLO_CONFIG_DIR=tmp)
        hidden = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        server_code = ("import importlib, os, uvicorn; m=importlib.import_module('src.api.app'); "
                       "m.inspection_sessions.start({}); uvicorn.run(m.app, host='127.0.0.1', port=int(os.environ['LEMURU_PORT']))")
        api = subprocess.Popen([sys.executable, "-c", server_code], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=hidden)
        browser = None
        try:
            initial_status = wait_json(f"http://127.0.0.1:{api_port}/api/status/live", api)
            session_id = initial_status["durable_session"]["session_id"]
            chrome_args = ["--headless=new", "--disable-gpu", "--no-first-run",
                           f"--user-data-dir={Path(tmp) / 'chrome'}", f"--remote-debugging-port={cdp_port}",
                           "--remote-allow-origins=*"]
            # Some sandboxed Windows QA environments cannot launch headless
            # Chrome with its normal sandbox. Keep the less-isolated mode an
            # explicit, test-only opt-in rather than changing ordinary runs.
            if os.getenv("TAMBAN_CHROME_NO_SANDBOX", "").strip().lower() in {"1", "true", "yes", "on"}:
                chrome_args.append("--no-sandbox")
            chrome_args.append(f"http://127.0.0.1:{api_port}/")
            browser = subprocess.Popen([str(chrome), *chrome_args],
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=hidden)
            targets = wait_json(f"http://127.0.0.1:{cdp_port}/json", browser)
            page = next(target for target in targets if target.get("type") == "page")
            with connect(page["webSocketDebuggerUrl"], open_timeout=5) as ws:
                time.sleep(5)
                expression = """JSON.stringify({title: document.title,
                  status: typeof latestStatus === 'undefined' ? null : latestStatus.inspection_status,
                  analytics: typeof latestStatus === 'undefined' ? false : Boolean(latestStatus.analytics),
                  gradeCount: latestStatus?.analytics?.grade_distribution?.Ungraded,
                  manualReviewed: latestStatus?.analytics?.manual_reviewed,
                  live: performance.getEntriesByType('resource').filter(x => x.name.includes('/api/status/live')).length,
                  analyticsRequests: performance.getEntriesByType('resource').filter(x => x.name.includes('/api/analytics?')).length})"""
                def read_page(number):
                    ws.send(json.dumps({"id": number, "method": "Runtime.evaluate", "params": {"expression": expression, "returnByValue": True}}))
                    while True:
                        message = json.loads(ws.recv(timeout=10))
                        if message.get("id") == number:
                            return json.loads(message["result"]["result"]["value"])
                next_id = 100
                def evaluate(script):
                    nonlocal next_id
                    next_id += 1
                    ws.send(json.dumps({"id": next_id, "method": "Runtime.evaluate", "params": {"expression": script, "returnByValue": True}}))
                    while True:
                        message = json.loads(ws.recv(timeout=10))
                        if message.get("id") == next_id:
                            if "exceptionDetails" in message["result"]:
                                raise AssertionError(message["result"]["exceptionDetails"])
                            return message["result"]["result"].get("value")
                def wait_until(expression, timeout=15):
                    deadline = time.monotonic() + timeout
                    while not evaluate(expression):
                        if time.monotonic() >= deadline:
                            raise AssertionError(f"Timed out waiting for {expression}")
                        time.sleep(.15)
                evaluate("performance.setResourceTimingBufferSize(5000)")
                result = read_page(1)
                if result["status"] != "stopped" or not result["analytics"] or result["live"] < 2 or result["analyticsRequests"] != 1:
                    raise AssertionError(result)
                queue_diagnostic = json.loads(evaluate("""(() => {
                  const disclosure = document.querySelector('#advanced-diagnostics');
                  disclosure.open = true; renderRuntimeDiagnostics(latestStatus);
                  const row = [...elements.runtimeDiagnosticsValues.querySelectorAll('div')]
                    .find(item => item.querySelector('dt')?.textContent === 'Event write queue (pending / capacity)');
                  return JSON.stringify({label: row?.querySelector('dt')?.textContent || null,
                    value: row?.querySelector('dd')?.textContent || null});
                })()"""))
                if queue_diagnostic["label"] != "Event write queue (pending / capacity)" or queue_diagnostic["value"] != "0 / 256":
                    raise AssertionError(queue_diagnostic)
                preview_diagnostic = json.loads(evaluate("""(() => {
                  const originalStatus = latestStatus; latestStatus = {...latestStatus, inspection_status: 'running'};
                  streamAttached = true; streamReady = false; resetBrowserPreviewImageLoads(); elements.video.dispatchEvent(new Event('load'));
                  const eventRecorded = previewImageLoadTimes.length === 1 && streamReady;
                  latestStatus = originalStatus;
                  const now = performance.now(); resetBrowserPreviewImageLoads();
                  recordBrowserPreviewImageLoad(now - 200); recordBrowserPreviewImageLoad(now - 100); recordBrowserPreviewImageLoad(now);
                  renderRuntimeDiagnostics(latestStatus);
                  const row = [...elements.runtimeDiagnosticsValues.querySelectorAll('div')]
                    .find(item => item.querySelector('dt')?.textContent === "This browser's MJPEG image-load FPS");
                  const value = row?.querySelector('dd')?.textContent || null;
                  detachStream();
                  return JSON.stringify({label: row?.querySelector('dt')?.textContent || null, value,
                    eventRecorded, reset: browserPreviewImageLoadFps() === null && !streamAttached && !streamReady});
                })()"""))
                if preview_diagnostic != {"label": "This browser's MJPEG image-load FPS", "value": "10.0 FPS (recent load events)", "eventRecorded": True, "reset": True}:
                    raise AssertionError(preview_diagnostic)
                device_badges = json.loads(evaluate("""(() => {
                  const base = {...latestStatus, inspection_status: 'stopped', model_status: 'ready', segmenter_status: 'ready'};
                  const result = {};
                  for (const device of [0, 'cuda:0', 'cpu', 'unresolved']) {
                    renderCamera({...base, model_info: {...base.model_info, detector: {...base.model_info?.detector, device}}});
                    result[String(device)] = elements.devicePill.classList.contains('healthy');
                  }
                  renderCamera(latestStatus); return JSON.stringify(result);
                })()"""))
                if device_badges != {"0": True, "cuda:0": True, "cpu": True, "unresolved": False}:
                    raise AssertionError(device_badges)
                if args.profile_file:
                    instrument = """(() => {
                      window.__pollProfile = {samples: [], analyticsCalls: 0, mutations: 0};
                      const originalRender = render, originalAnalytics = refreshAnalytics;
                      render = function(...args) { const start = performance.now(); try { return originalRender(...args); }
                        finally { window.__pollProfile.samples.push(performance.now() - start); } };
                      refreshAnalytics = function(...args) { window.__pollProfile.analyticsCalls++; return originalAnalytics(...args); };
                      new MutationObserver(records => { window.__pollProfile.mutations += records.length; }).observe(document.querySelector('#view-live'),
                        {subtree: true, childList: true, attributes: true, characterData: true}); return true;
                    })()"""
                    ws.send(json.dumps({"id": 10, "method": "Runtime.evaluate", "params": {"expression": instrument, "returnByValue": True}}))
                    while True:
                        setup = json.loads(ws.recv(timeout=10))
                        if setup.get("id") == 10:
                            assert "exceptionDetails" not in setup["result"], setup
                            break
                    time.sleep(5)
                    ws.send(json.dumps({"id": 11, "method": "Runtime.evaluate", "params": {"expression": "JSON.stringify(window.__pollProfile)", "returnByValue": True}}))
                    while True:
                        message = json.loads(ws.recv(timeout=10))
                        if message.get("id") == 11:
                            profile = json.loads(message["result"]["result"]["value"])
                            break
                    assert profile["samples"], profile
                    with args.profile_file.open("x", encoding="utf-8") as handle:
                        json.dump(profile, handle, indent=2)
                    print("profile:", json.dumps(profile))
                database = InspectionDatabase(Path(tmp) / "test.sqlite3")
                database.upsert_event(session_id, {"track_id": 1, "timestamp": "2026-01-01T00:00:00+00:00", "quality": "Ungraded",
                                                  "manual_override": False, "analysis": {"final_grade": "Ungraded", "verdict_status": "NEEDS_REVIEW"}})
                time.sleep(3)
                inserted = read_page(2)
                if inserted["gradeCount"] != 1 or inserted["analyticsRequests"] != 2:
                    raise AssertionError(inserted)
                database.apply_manual_review(session_id, 1, "Class A")
                time.sleep(3)
                reviewed = read_page(3)
                if reviewed["manualReviewed"] != 1 or reviewed["analyticsRequests"] != 3:
                    raise AssertionError(reviewed)
                for track_id in range(2, 28):
                    database.upsert_event(session_id, {"track_id": track_id, "timestamp": "2026-01-01T00:00:00+00:00", "quality": "Ungraded",
                                                      "manual_override": False, "analysis": {"final_grade": "Ungraded", "verdict_status": "NEEDS_REVIEW"}})
                time.sleep(3)
                evaluate("showView('history')")
                wait_until("elements.historyPage.textContent === 'Page 1 of 2' && !elements.historyNext.disabled")
                page_one = json.loads(evaluate("JSON.stringify({rows: elements.historyBody.rows.length, page: elements.historyPage.textContent, next: !elements.historyNext.disabled, requests: performance.getEntriesByType('resource').filter(x => x.name.includes('/api/history?')).length})"))
                time.sleep(2)
                stable_requests = evaluate("performance.getEntriesByType('resource').filter(x => x.name.includes('/api/history?')).length")
                if page_one["rows"] != 25 or page_one["page"] != "Page 1 of 2" or not page_one["next"] or stable_requests != page_one["requests"]:
                    raise AssertionError((page_one, stable_requests))
                evaluate("elements.historyNext.click()")
                wait_until("elements.historyPage.textContent === 'Page 2 of 2'")
                page_two = json.loads(evaluate("JSON.stringify({rows: elements.historyBody.rows.length, page: elements.historyPage.textContent})"))
                if page_two != {"rows": 2, "page": "Page 2 of 2"}:
                    raise AssertionError(page_two)
                # Delay history requests, change views twice, then ensure the newest view wins.
                evaluate("""window.__realFetch = window.fetch; window.fetch = async (url, options) => {
                  if (String(url).includes('/api/history?')) await new Promise(resolve => setTimeout(resolve, 1500));
                  return window.__realFetch(url, options);
                }; showView('review'); showView('history'); showView('review'); true""")
                wait_until("elements.reviewBody.rows.length === 25 && selectedView === 'review'")
                time.sleep(1.6)
                rapid = json.loads(evaluate("JSON.stringify({view: selectedView, rows: elements.reviewBody.rows.length, aborted: historyController === null || historyController.signal.aborted})"))
                if rapid["view"] != "review" or rapid["rows"] != 25 or not rapid["aborted"]:
                    raise AssertionError(rapid)
                evaluate("window.fetch = window.__realFetch; elements.reviewBody.querySelector('.review-action').click(); const select = document.querySelector('[aria-label=\"Manual final grade\"]'); select.value = 'B'; select.dispatchEvent(new Event('change')); document.querySelector('.manual-review-panel button').click(); true")
                # Wait for the review response, including its refreshed audit,
                # rather than assuming a fixed disk/GPU load on the test PC.
                deadline = time.monotonic() + 15
                while True:
                    saved = evaluate("document.querySelector('.manual-review-message')?.textContent || ''")
                    if "Class B" in saved or time.monotonic() >= deadline:
                        break
                    time.sleep(.2)
                if "Class B" not in saved:
                    raise AssertionError(saved)
                evaluate("document.querySelector('#history-analysis-dialog').close(); Object.defineProperty(document, 'hidden', {value: true, configurable: true}); document.dispatchEvent(new Event('visibilitychange')); true")
                time.sleep(1)
                hidden_before = evaluate("performance.getEntriesByType('resource').filter(x => x.name.includes('/api/status/live')).length")
                time.sleep(2)
                hidden_after = evaluate("performance.getEntriesByType('resource').filter(x => x.name.includes('/api/status/live')).length")
                evaluate("Object.defineProperty(document, 'hidden', {value: false, configurable: true}); document.dispatchEvent(new Event('visibilitychange')); true")
                time.sleep(2)
                resumed = evaluate("performance.getEntriesByType('resource').filter(x => x.name.includes('/api/status/live')).length")
                if hidden_before != hidden_after or resumed <= hidden_after:
                    raise AssertionError((hidden_before, hidden_after, resumed))
                evaluate("""showView('live'); window.previousRun = latestStatus;
                  window.confirm = () => false; elements.reset.click(); true""")
                assert evaluate("!controlRequestInFlight && elements.reset.disabled === false")
                evaluate("window.confirm = () => true; elements.reset.click(); true")
                for _ in range(100):
                    if evaluate("!controlRequestInFlight"): break
                    time.sleep(.1)
                assert evaluate("""latestStatus.durable_session.session_id !== previousRun.durable_session.session_id
                  && latestStatus.counters.total === 0 && latestStatus.latest_event == null && !elements.reset.disabled""")
                assert evaluate("""render(previousRun); latestStatus.durable_session.session_id !==
                  previousRun.durable_session.session_id && latestStatus.counters.total === 0""")
                print("Reset confirmed. Cancel, saved prior session and stale response checks passed.")
                for width, height in ((1440, 900), (390, 844), (360, 740)):
                    next_id += 1
                    ws.send(json.dumps({"id": next_id, "method": "Emulation.setDeviceMetricsOverride",
                        "params": {"width": width, "height": height, "deviceScaleFactor": 1, "mobile": width < 600}}))
                    while True:
                        reply = json.loads(ws.recv(timeout=10))
                        if reply.get("id") == next_id:
                            assert "error" not in reply, reply
                            break
                    for fullscreen in (False, True):
                        if fullscreen:
                            evaluate("document.querySelector('#live-fullscreen-button').click()")
                        time.sleep(.3)
                        layout = evaluate("""(() => {
                          const panel = document.getElementById("live-inspection-viewer");
                          const controls = ["start", "stop", "reset"].map(name =>
                            document.getElementById(name + "-button").getBoundingClientRect());
                          return {width: innerWidth, page: document.documentElement.scrollWidth,
                            full: panel.classList.contains("is-fullscreen"),
                            controls: controls.map(r => [r.x, r.y, r.width, r.height].map(Math.round)),
                            preview: document.getElementById("live-media-stage").clientHeight};
                        })()""")
                        print("Layout", layout, flush=True)
                        assert layout["full"] == fullscreen and layout["preview"] >= 140, layout
                        assert layout["page"] <= width + 1 and layout["width"] <= width + 1, layout
                        for x, y, w, h in layout["controls"]:
                            assert w >= 60 and h >= 32 and x >= 0 and x+w <= width+1 and 0 <= y < height, layout
                    evaluate("document.querySelector('#live-fullscreen-button').click()")
                print(json.dumps({"history_page_one": page_one, "history_page_two": page_two, "rapid_views": rapid,
                                  "review": saved, "hidden_polls": [hidden_before, hidden_after], "resumed_polls": resumed}, indent=2))
            print(json.dumps({"initial": result, "queue_diagnostic": queue_diagnostic, "preview_diagnostic": preview_diagnostic,
                              "device_badges": device_badges,
                              "after_insert": inserted, "after_review": reviewed}, indent=2))
        finally:
            if browser and browser.poll() is None:
                browser.terminate()
                browser.wait(timeout=10)
            if api.poll() is None:
                api.terminate()
                api.wait(timeout=10)


if __name__ == "__main__":
    main()
