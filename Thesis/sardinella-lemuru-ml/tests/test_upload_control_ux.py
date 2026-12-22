"""Static UX contracts for the Analyze Media control flow."""

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_upload_launcher_and_picker_have_distinct_clear_actions():
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")

    assert 'id="upload-mode-button"' in html
    assert 'aria-controls="upload-workspace"' in html
    assert 'aria-expanded="false"' in html
    assert '>Analyze Media</button>' in html
    assert 'role="dialog"' in html
    assert 'class="upload-workspace upload-modal surface hidden"' in html
    assert 'id="select-upload-button"' in html
    assert '>Choose media</button>' in html
    assert 'id="upload-media-stage" data-upload-drop-zone' in html
    assert 'id="media-remove"' in html
    assert '>Remove</button>' in html
    assert 'id="upload-file-name"' in html
    assert '>Run analysis</button>' in html
    assert 'id="upload-status" role="status" aria-live="polite"' in html


def test_live_view_has_separate_actions_and_a_camera_setup():
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    javascript = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")

    for action in ("Start Inspection", "Stop Inspection", "Reset Session"):
        assert html.count(f">{action}</button>") == 1
    assert 'id="live-camera-select"' in html
    assert 'id="camera-setup"' in html
    assert 'elements.start.addEventListener("click"' in javascript
    for path in ("inspection/stop", "inspection/start", "session/reset"):
        assert f'postControl("/api/{path}")' in javascript
    assert 'window.confirm("Reset this session?' in javascript


def test_analyze_media_downloads_have_no_dataset_assignment_controls():
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    javascript = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")
    downloads = html.split('id="upload-dataset">', 1)[1].split("</details>", 1)[0]
    assert "<summary>Downloads</summary>" in downloads
    assert 'id="upload-research-csv"' in downloads and 'id="upload-research-zip"' in downloads
    assert "learning-dataset-split" not in html + javascript
    assert "learning-capture-group" not in html + javascript


def test_upload_flow_focuses_the_picker_and_guards_selection_during_analysis():
    javascript = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")

    for token in (
        "uploadSelectionVersion",
        "uploadRequestVersion",
        "function updateUploadControls()",
        "elements.shell.inert = anyOpen && !uploadOpen",
        "elements.selectUpload.disabled = uploadInFlight",
        "elements.uploadProgress.classList.toggle(\"hidden\", !uploadInFlight)",
        "elements.analyze.classList.add(\"is-analyzing\")",
        'elements.uploadWorkspace.setAttribute("aria-busy", String(uploadInFlight))',
        "requestAnimationFrame(() => elements.selectUpload.focus({ preventScroll: true }))",
        "const upload = selectedUpload;",
        "if (requestVersion !== uploadRequestVersion || upload !== selectedUpload) return;",
        "elements.analyze.textContent = \"Run analysis\"",
        "revokeUploadPreview()",
    ):
        assert token in javascript


def test_latest_feature_panel_reports_supported_brightness_and_evidence_state_for_cracks():
    javascript = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")

    assert 'measuredBrightness = analysis.brightness || {}' in javascript
    assert 'const brightness = measuredBrightness.mean_brightness;' in javascript
    assert 'HSV value; whole owned mask' in javascript
    assert 'Not measured: owned whole-fish mask unavailable' in javascript
    assert "const damageEvidence = surfaceDamageEvidence(event);" in javascript
    assert '["Cracks", damageEvidence.state' in javascript
