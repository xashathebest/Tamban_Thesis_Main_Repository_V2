"""Operator model selectors share the registry's current and legacy groups."""

from pathlib import Path

from test_sam_preview_ui import node

ROOT = Path(__file__).resolve().parents[1]


def test_model_selectors_are_labeled():
    markup = (ROOT / "frontend/index.html").read_text(encoding="utf-8")
    for selector in ("model1-selector", "model2-selector", "live-model-selector"):
        assert f'for="{selector}"' in markup
        assert f'aria-describedby="{selector}-status"' in markup
        assert f'id="{selector}-status"' in markup


def test_selector_groups_preserve_active_legacy_choice_and_incompatible_model():
    result = node(r"""
const fs = require("fs");
const vm = require("vm");
const script = fs.readFileSync("frontend/app.js", "utf8");
const available = {availability: "available", role: "model2_part_quality", selectable: true};
const models = [
  {...available, generation: "latest", id: "yolo26_v3_seg"},
  {...available, generation: "latest", id: "resnet50_maskrcnn_v3"},
  {...available, generation: "latest", id: "efficientnet_maskrcnn_v3"},
  {...available, generation: "legacy", id: "yolo26m_partdet"},
  {...available, generation: "legacy", id: "effnetv2m_retinanet", selectable: false},
];
const select = {
  groups: [], replaceChildren() { this.groups = []; },
  append(group) { this.groups.push(group); },
  get options() { return this.groups.flatMap(group => group.items || [group]); },
};
const context = vm.createContext({
  modelSelectors: {model2: {ids: ["selector"], models}},
  $: () => select,
  document: {createElement() { return {
    items: [], append(option) { this.items.push(option); },
    get childElementCount() { return this.items.length; },
  }; }},
  Option: function(label, value) { this.label = label; this.value = value; },
});
vm.runInContext(script.slice(script.indexOf("function activeModelId("), script.indexOf("function syncModelSelector(")), context);
context.renderModelSelectorOptions("model2", "yolo26m_partdet");
console.log(JSON.stringify({active: select.value, groups: select.groups.map(group => ({
  name: group.label, options: group.items.map(option => [option.value, option.disabled])
}))}));
""")
    assert result == {
        "active": "yolo26m_partdet",
        "groups": [
            {"name": "Latest", "options": [
                ["yolo26_v3_seg", False], ["resnet50_maskrcnn_v3", False],
                ["efficientnet_maskrcnn_v3", False],
            ]},
            {"name": "Legacy", "options": [
                ["yolo26m_partdet", False], ["effnetv2m_retinanet", True],
            ]},
        ],
    }
