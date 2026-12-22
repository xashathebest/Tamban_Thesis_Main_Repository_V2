"""Run the dashboard functions in Node without using a camera or live server."""
from test_sam_preview_ui import node


def test_cached_view_never_restores_a_failed_heartbeat():
    result = node(r"""
const fs = require("fs"), vm = require("vm");
const source = fs.readFileSync("frontend/app.js", "utf8");
const context = {heartbeatFailures: 1, latestStatus: {}, retiredSessions: new Set()};
const render = vm.runInNewContext("(" + source.slice(source.indexOf("function render(data) {"),
  source.indexOf("function renderBackendUnavailable(")) + ")", context);
for(const failures of [1, 3, 7]) {
  context.heartbeatFailures = failures;
  render(context.latestStatus);
}
console.log(JSON.stringify(context.heartbeatFailures));
""")
    assert result == 7


def test_closely_spaced_time_labels_keep_room_for_the_last_tick():
    result = node(r"""
const fs = require("fs"), vm = require("vm");
const source = fs.readFileSync("frontend/analytics-workspace.js","utf8");
const draw = vm.runInNewContext("(" + source.slice(source.indexOf("function drawTimeLabels("),
  source.indexOf("function axisTime(")) + ")", {axisTime: v => v, sv: (_, props) => props.x});
const labels = [];
draw({append(x) { labels.push(x); }}, [38, 105, 180, 181, 385, 390, 400].map(x => ({x, item:{label:"11-05"}})), 220);
console.log(JSON.stringify(labels));
""")
    assert result == [38, 180, 400]
