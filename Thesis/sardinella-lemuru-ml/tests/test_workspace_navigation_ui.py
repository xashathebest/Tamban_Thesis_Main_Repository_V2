"""Dashboard navigation and export routing retain the operator's scope."""

from test_sam_preview_ui import node


def test_workspace_links_support_direct_entry_and_preserve_other_url_parameters():
    actual = node(r'''
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const source = fs.readFileSync("frontend/app.js", "utf8");
const html = fs.readFileSync("frontend/index.html", "utf8");
const views = [...html.matchAll(/<a[^>]+href="([^"]+)" data-view="([^"]+)"/g)];
const rendered = [];
const listeners = {};
let pushes = 0;
const window = {
  location: {href: "http://localhost/"},
  history: {pushState(_, title, url) { pushes++; window.location.href = url.href; }},
  addEventListener(type, handler) { listeners[type] = handler; },
};
const viewMeta = Object.fromEntries(views.map(([, , view]) => [view, []]));
const context = vm.createContext({URL, window, viewMeta, selectedView: "live"});
context.showView = (view, options) => {
  context.selectedView = view;
  rendered.push([view, options.focus]);
};
vm.runInContext(source.slice(source.indexOf("function viewFromLocation("),
  source.indexOf("function syncAdvancedAnalytics(")), context);
vm.runInContext(source.slice(source.indexOf('window.addEventListener("popstate"'),
  source.indexOf('for (const [stage, selector] of Object.entries(modelSelectors))', source.indexOf('window.addEventListener("popstate"'))), context);
for (const [, href, view] of views) {
  window.location.href = new URL(href, "http://localhost/").href;
  assert.equal(context.viewFromLocation(), view);
}
window.location.href = "http://localhost/?setup=local&view=constructor#main-content";
assert.equal(context.viewFromLocation(), "live");
context.navigateWorkspaceView("history");
assert.equal(window.location.href, "http://localhost/?setup=local&view=history");
context.navigateWorkspaceView("history");
context.navigateWorkspaceView("live");
assert.equal(window.location.href, "http://localhost/?setup=local");
window.location.href = "http://localhost/?setup=local&view=history";
listeners.popstate();
listeners.popstate();
assert.equal(context.selectedView, "history");
console.log(JSON.stringify({views: Object.keys(viewMeta), pushes, rendered}));
''')
    assert actual == {
        "views": ["live", "history", "review", "analytics", "model"],
        "pushes": 2,
        "rendered": [["history", True], ["history", True], ["live", True], ["history", True]],
    }


def test_export_formats_share_scope_without_reusing_hidden_dates():
    actual = node(r'''
const fs = require("node:fs");
const vm = require("node:vm");
const source = fs.readFileSync("frontend/app.js", "utf8");
let range = "specific_session";
const context = vm.createContext({
  selectedExportRange: () => range,
  exportSessionsLoading: false,
  exportSessionsError: "",
  elements: {
    exportSession: {value: "saved-run", disabled: false},
    exportStartDate: {value: "2026-12-08"},
    exportEndDate: {value: "2026-12-04"},
  },
});
vm.runInContext(source.slice(source.indexOf("function exportScope("),
  source.indexOf("function updateExportSelection(")), context);
const session = context.exportScope();
context.exportSessionsLoading = true;
const loading = context.exportScope();
context.exportSessionsLoading = false;
context.elements.exportSession.value = "";
const missing = context.exportScope();
range = "custom";
const reversed = context.exportScope();
context.elements.exportEndDate.value = "2026-12-10";
const custom = context.exportScope();
console.log(JSON.stringify({session, loading, missing, reversed, custom}));
''')
    assert actual == {
        "session": {"payload": {"range": "current_session", "session_id": "saved-run",
                                "start_date": None, "end_date": None}},
        "loading": {"error": "Loading inspection runs…"},
        "missing": {"error": "Choose an inspection run."},
        "reversed": {"error": "Start date must be on or before end date."},
        "custom": {"payload": {"range": "custom", "start_date": "2026-12-08",
                               "end_date": "2026-12-10"}},
    }
