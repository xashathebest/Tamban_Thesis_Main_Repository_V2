"""Headless navigation and responsive action smoke test with a temporary DB."""
import base64
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from websockets.exceptions import ConnectionClosed
from websockets.sync.client import connect

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dashboard_status_smoke import free_port, wait_json
from src.api.database import InspectionDatabase


def seed_saved_inspections(path):
    database = InspectionDatabase(path)
    session = database.create_session({"started_at": "2026-01-01T16:00:00+00:00"}, session_id="navigation-saved")
    database.end_session(session, ended_at="2026-01-01T16:10:00+00:00")
    empty = database.create_session({"started_at": "2026-01-02T16:00:00+00:00"}, session_id="navigation-empty")
    database.end_session(empty, ended_at="2026-01-02T16:10:00+00:00")
    for identifier, grade in ((701, "Class A"), (702, "Ungraded")):
        database.upsert_event(session, {
            "track_id": identifier, "timestamp": f"2026-01-01T16:0{identifier % 10}:00+00:00",
            "quality": grade, "quality_confidence": .8, "processing_time_ms": 20 + identifier % 10,
            "parts": [{"region": "Body"}],
            "analysis": {
                "final_grade": grade, "final_score": .8, "observed_regions": ["Body"],
                "verdict_status": "AUTO_GRADED" if grade == "Class A" else "NEEDS_REVIEW",
                "reason_codes": [] if grade == "Class A" else ["UG_ANATOMY_UNCERTAIN"],
            },
        })
    database.apply_manual_review(session, 702, "Class B")


def main():
    chrome = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")
    api_port, cdp_port = free_port(), free_port()
    output = Path(os.environ.get("TAMBAN_NAV_SMOKE_OUTPUT", Path(__file__).resolve().parents[1] / "qa" / "final"))
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="tamban_navigation_", ignore_cleanup_errors=os.name == "nt") as tmp:
        env = dict(os.environ, LEMURU_PORT=str(api_port), FISH_INSPECTION_DB_PATH=str(Path(tmp) / "test.sqlite3"), YOLO_CONFIG_DIR=tmp)
        hidden = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        code = "import os,uvicorn; from src.api.app import app; uvicorn.run(app,host='127.0.0.1',port=int(os.environ['LEMURU_PORT']))"
        api = subprocess.Popen([sys.executable, "-c", code], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=hidden)
        browser = None
        try:
            wait_json(f"http://127.0.0.1:{api_port}/api/status/live", api, timeout=60)
            seed_saved_inspections(env["FISH_INSPECTION_DB_PATH"])
            chrome_args = ["--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={Path(tmp) / 'chrome'}", f"--remote-debugging-port={cdp_port}", "--remote-allow-origins=*"]
            if os.getenv("TAMBAN_CHROME_NO_SANDBOX", "").strip().lower() in {"1", "true", "yes", "on"}:
                chrome_args.append("--no-sandbox")
            chrome_args.append(f"http://127.0.0.1:{api_port}/")
            browser = subprocess.Popen([str(chrome), *chrome_args], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=hidden)
            page = next(target for target in wait_json(f"http://127.0.0.1:{cdp_port}/json", browser) if target.get("type") == "page")
            with connect(page["webSocketDebuggerUrl"], open_timeout=5) as ws:
                counter = 0
                def command(method, params=None):
                    nonlocal counter
                    counter += 1
                    ws.send(json.dumps({"id": counter, "method": method, "params": params or {}}))
                    while True:
                        message = json.loads(ws.recv(timeout=15))
                        if message.get("id") == counter:
                            if "error" in message:
                                raise AssertionError(message["error"])
                            return message["result"]
                def evaluate(expression):
                    result = command("Runtime.evaluate", {"expression": expression, "returnByValue": True})
                    if "exceptionDetails" in result:
                        raise AssertionError(result["exceptionDetails"])
                    return result["result"].get("value")
                def wait_for(expression):
                    deadline = time.monotonic() + 8
                    while time.monotonic() < deadline:
                        if evaluate(expression):
                            return
                        time.sleep(.05)
                    raise AssertionError(expression)
                time.sleep(3)
                for width, height, label in ((1280, 900, "desktop"), (1366, 768, "laptop"), (1920, 1080, "wide"), (390, 844, "mobile"), (375, 812, "mobile375"), (320, 640, "mobile320"), (768, 1024, "tablet")):
                    command("Emulation.setDeviceMetricsOverride", {"width": width, "height": height, "deviceScaleFactor": 1, "mobile": width < 600})
                    evaluate("document.querySelector('.overlay-settings').open = false")
                    for view in ("history", "review", "analytics", "model", "live"):
                        evaluate(f"document.querySelector('[data-view={view}]').focus()")
                        command("Input.dispatchKeyEvent", {"type": "keyDown", "key": "Enter", "code": "Enter", "windowsVirtualKeyCode": 13, "text": "\r"})
                        command("Input.dispatchKeyEvent", {"type": "keyUp", "key": "Enter", "code": "Enter", "windowsVirtualKeyCode": 13})
                        assert evaluate(f"!document.getElementById('view-{view}').classList.contains('hidden')"), (label, view, evaluate("JSON.stringify({ready:document.readyState, focus:document.activeElement?.outerHTML, handler:typeof showView, inert:document.getElementById('app-shell').inert})"))
                        assert evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth"), (label, view)
                    for name in ("settings", "export"):
                        target = f"{name}-button"
                        assert evaluate(f"document.getElementById('{target}').getClientRects().length > 0"), (label, name)
                        evaluate(f"document.getElementById('{target}').focus()")
                        command("Input.dispatchKeyEvent", {"type": "keyDown", "key": "Enter", "code": "Enter", "windowsVirtualKeyCode": 13, "text": "\r"})
                        command("Input.dispatchKeyEvent", {"type": "keyUp", "key": "Enter", "code": "Enter", "windowsVirtualKeyCode": 13})
                        panel = "settings-drawer" if name == "settings" else "export-modal"
                        assert evaluate(f"document.getElementById('{panel}').getAttribute('aria-hidden') === 'false'"), (label, target, evaluate("document.activeElement?.id"))
                        command("Input.dispatchKeyEvent", {"type": "keyDown", "key": "Escape", "code": "Escape", "windowsVirtualKeyCode": 27})
                        command("Input.dispatchKeyEvent", {"type": "keyUp", "key": "Escape", "code": "Escape", "windowsVirtualKeyCode": 27})
                    assert evaluate("document.getElementById('settings-grades').closest('section').classList.contains('hidden') && !document.querySelector('.overlay-settings').open")
                    evaluate("document.querySelector('.overlay-settings').open = true")
                    assert evaluate("document.getElementById('toggle-grades').getClientRects().length > 0")
                    evaluate("document.querySelector('.overlay-settings').open = false")
                    assert evaluate("""(() => {
                        const latest = document.querySelector('#result-panel').getBoundingClientRect();
                        const totals = document.querySelector('.live-session-card').getBoundingClientRect();
                        return latest.left === totals.left && latest.width === totals.width && latest.bottom <= totals.top;
                    })()"""), label
                    evaluate("document.querySelector('#camera-setup summary').click()")
                    assert evaluate("document.querySelector('#live-camera-select').getClientRects().length > 0")
                    evaluate("document.querySelector('#dataset-tools summary').click()")
                    assert evaluate("""(() => {
                        const links = document.querySelector('.dataset-links').getBoundingClientRect();
                        return links.width > 0 && links.left >= 0 && links.right <= document.documentElement.clientWidth;
                    })()"""), label
                    evaluate("document.querySelector('#upload-mode-button').click()")
                    assert evaluate("document.querySelector('#select-upload-button').getClientRects().length > 0")
                    assert evaluate("!document.querySelector('#media-evidence-inspector').getClientRects().length")
                    evaluate("document.querySelector('#close-upload-button').click()")
                    evaluate("document.querySelector('#dataset-tools').open = false")
                    assert evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth"), label
                    screenshot = command("Page.captureScreenshot", {"format": "png"})["data"]
                    (output / f"13_navigation_{label}.png").write_bytes(base64.b64decode(screenshot))
                command("Emulation.setDeviceMetricsOverride", {"width": 1366, "height": 768, "deviceScaleFactor": 1, "mobile": False})
                evaluate("document.querySelector('[data-view=history]').click()")
                wait_for("document.querySelectorAll('#history-body tr').length === 2 && document.querySelectorAll('.history-session-item').length === 1")
                evaluate("document.querySelector('#history-session-empty-toggle').click()")
                assert evaluate("document.querySelector('[data-session-id=navigation-empty]') !== null")
                evaluate("document.querySelector('[data-session-id=navigation-empty]').click()")
                wait_for("!document.querySelector('#history-empty').classList.contains('hidden') && document.querySelector('#history-empty').textContent.includes('Completed inspections')")
                evaluate("document.querySelector('#history-session-empty-toggle').click()")
                wait_for("document.querySelectorAll('#history-body tr').length === 2")
                evaluate("document.querySelector('#history-grade').value = 'Class A'; document.querySelector('#history-filters').requestSubmit()")
                wait_for("document.querySelectorAll('#history-body tr').length === 1 && document.querySelector('#history-body').textContent.includes('Class A')")
                evaluate("document.querySelector('#history-body .history-evidence-button').click()")
                assert evaluate("document.querySelector('#history-analysis-dialog').open")
                evaluate("document.querySelector('#history-analysis-dialog').close()")
                evaluate("document.querySelector('#history-export-menu').open = true; document.querySelector('#history-export-data').click()")
                wait_for("document.querySelector('#export-session').value === 'navigation-saved'")
                evaluate("document.querySelector('#close-export-button').click()")
                evaluate("""(() => {
                  const open = window.open;
                  window.open = () => ({closed: false,
                    document: {write: html => window.historyReport = html, close() {}},
                    close() {}, focus() {}, print() {}});
                  document.querySelector('#history-export-menu').open = true;
                  document.querySelector('#history-export-pdf').click();
                  window.open = open;
                })()""")
                wait_for("window.historyReport?.includes('navigation-saved') && window.historyReport.includes('Unique fish: 2')")
                assert evaluate("window.historyReport.includes('Ungraded (1)') && !window.historyReport.includes('Class B (1)')")
                evaluate("document.querySelector('[data-view=analytics]').click()")
                assert evaluate("!document.getElementById('view-analytics').classList.contains('hidden') && document.getElementById('view-live').classList.contains('hidden')")
                wait_for("!document.querySelector('#analytics-content').classList.contains('hidden') && document.querySelector('#analytics-total').textContent === '2'")
                assert evaluate("document.querySelector('#analytics-coverage').textContent === '50.0%' && !!document.querySelector('#throughput-chart .analytics-stack-chart') && !!document.querySelector('#analytics-latency-chart svg')")
                evaluate("document.querySelector('#analytics-research').open = true")
                wait_for("document.querySelector('#analytics-provenance').textContent.includes('verified reference labels')")
                evaluate("document.querySelector('[data-view=live]').click()")
                states = evaluate("""JSON.stringify((() => {
                  const results = {};
                  for (const value of ['stopped', 'starting', 'running', 'stopping', 'errored']) {
                    streamAttached = true;
                    renderCamera({...latestStatus, model_status:'ready', inspection_status:value, message:'Synthetic tracker error'});
                    const actions = [...document.querySelectorAll('#view-live button')].filter(button =>
                      /^(Start|Stop) inspection$/.test(button.textContent.trim()) && button.getClientRects().length > 0);
                    results[value] = {state:elements.liveBadge.textContent, action:elements.start.textContent, disabled:elements.start.disabled, description:elements.placeholderCopy.textContent, visibleControls:actions.length};
                  }
                  renderCamera(latestStatus);
                  return results;
                })())""")
                states = json.loads(states)
                assert states['stopped']['action'] == 'Start inspection' and not states['stopped']['disabled']
                assert states['starting']['action'] == 'Stop inspection' and not states['starting']['disabled']
                assert states['running']['action'] == 'Stop inspection' and not states['running']['disabled']
                assert states['stopping']['disabled']
                assert states['errored']['description'] == 'Synthetic tracker error'
                assert all(state['visibleControls'] == 1 for state in states.values()), states
                (output / "14_synthetic_states.json").write_text(json.dumps(states, indent=2), encoding="utf-8")
                print("PASS: keyboard navigation, menus, media entry, saved History/Analytics and 320–1920 px layout")
                print("PASS: simulated stopped/starting/running/stopping/error controls")
            try:
                endpoint = wait_json(f"http://127.0.0.1:{cdp_port}/json/version", browser, timeout=3)
                with connect(endpoint["webSocketDebuggerUrl"], open_timeout=3, close_timeout=1) as control:
                    control.send(json.dumps({"id": 1, "method": "Browser.close"}))
                    control.recv(timeout=3)
            except (ConnectionClosed, RuntimeError, OSError, TimeoutError):
                pass
        finally:
            try:
                if browser is not None:
                    try:
                        browser.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        if os.name == "nt":
                            subprocess.run(["taskkill.exe", "/PID", str(browser.pid), "/T", "/F"],
                                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30, check=False)
                        else:
                            browser.kill()
                        browser.wait(timeout=20)
            finally:
                api.terminate()
                api.wait(timeout=10)


if __name__ == "__main__":
    main()
