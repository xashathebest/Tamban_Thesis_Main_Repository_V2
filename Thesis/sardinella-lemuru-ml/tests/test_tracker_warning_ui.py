"""Operators must see the initialized tracking backend and degraded status."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def test_tracker_status_and_fallback_warning_are_visible():
    markup = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    script = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")
    assert 'id="live-tracker"' in markup and 'id="tracker-warning" role="alert"' in markup
    assert 'setText("live-tracker", data.tracker_backend' in script
    assert "data.tracker_warning" in script
    assert '$("tracker-warning").classList.toggle("hidden", !warning)' in script
