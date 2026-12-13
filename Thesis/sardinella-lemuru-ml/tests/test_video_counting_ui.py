"""Video count estimates retain their scope in the printable report."""

import json
from pathlib import Path
import shutil
import subprocess

import pytest


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is required")
def test_report_discloses_sampled_video_count_and_escapes_note():
    script = r'''
const fs = require("fs"), vm = require("vm");
const source = fs.readFileSync("frontend/app.js", "utf8");
const start = source.indexOf("function resultReportHtml(");
const end = source.indexOf("\nasync function exportResultsPdf(", start);
vm.runInThisContext(source.slice(start, end));
global.sessionGradeBuckets = [];
global.resultsSource = "upload";
global.resultsFilter = "All";
global.resultGrade = event => event.quality || "Ungraded";
global.resultDatasets = {upload: {metadata: {source_name: "video.mp4", counting: {
  scope: "sampled_video_detections", note: "Estimated fish count <sampled>; fish between frames can be missed."
}}}};
const video = resultReportHtml([]);
delete resultDatasets.upload.metadata.counting;
console.log(JSON.stringify({video, photo: resultReportHtml([])}));
'''
    result = subprocess.run([shutil.which("node"), "-e", script],
                            cwd=Path(__file__).resolve().parents[1],
                            input="", capture_output=True, text=True, check=True)
    rendered = json.loads(result.stdout)
    assert "Estimated fish count &lt;sampled&gt;; fish between frames can be missed." in rendered["video"]
    assert "Estimated fish count <sampled>" not in rendered["video"]
    assert "Estimated fish count" not in rendered["photo"]
