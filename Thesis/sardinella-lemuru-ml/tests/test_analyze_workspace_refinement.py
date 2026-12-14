"""Analyze Media layout follows selection and completion without changing evidence."""
import json
from pathlib import Path
import shutil
import subprocess

import pytest


ROOT = Path(__file__).resolve().parents[1]


def run_node(script):
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js required for Analyze Media state checks")
    harness = r'''
const fs=require('fs'),vm=require('vm'),source=fs.readFileSync('frontend/app.js','utf8');
function include(name){
 const start=source.indexOf(`function ${name}(`);
 if(start<0)throw new Error(`Missing function ${name}`);
 const next=source.slice(start+1).search(/\n(?:async )?function /);
 vm.runInThisContext(source.slice(start,next<0?source.length:start+1+next));
}
'''
    output = subprocess.run([node, "-e", harness + script], cwd=ROOT, check=True, capture_output=True, text=True)
    return json.loads(output.stdout)


def test_workspace_state_distinguishes_preview_processing_and_completed_zero_fish():
    states = run_node(r'''
include('uploadWorkspaceState');
const media={name:'fish.png'};
const cases=[
 [null,false,'',[]],
 [media,false,'',[]],
 [media,true,'',[]],
 [media,false,'upload:completed',[]],
 [media,false,'upload:completed',[{id:1,quality:'Class A'}]],
 [{name:'replacement.png'},false,'',[]],
 [null,false,'',[]]
];
const output=cases.map(([file,busy,scope,rows])=>{
 global.selectedUpload=file;global.uploadInFlight=busy;
 global.resultDatasets={upload:{scope,rows,metadata:{}}};
 return uploadWorkspaceState();
});
console.log(JSON.stringify(output));
''')
    assert states == [
        {"hasMedia": False, "hasResults": False, "processing": False},
        {"hasMedia": True, "hasResults": False, "processing": False},
        {"hasMedia": True, "hasResults": False, "processing": True},
        {"hasMedia": True, "hasResults": True, "processing": False},
        {"hasMedia": True, "hasResults": True, "processing": False},
        {"hasMedia": True, "hasResults": False, "processing": False},
        {"hasMedia": False, "hasResults": False, "processing": False},
    ]


def test_completed_analysis_discloses_results_and_preserves_the_cached_rows():
    output = run_node(r"""
const scripts=fs.readFileSync("frontend/viewer-ui.js","utf8");
const start=scripts.indexOf("  function syncAnalysis(data)");
vm.runInThisContext(scripts.slice(start,scripts.indexOf("  function updateFile(",start)));
const disclosure={open:true,classList:{toggle(_name,value){this.hidden=value;}}};
global.$=()=>disclosure;
global.select={value:"all",options:[],replaceChildren(...items){this.options=items;},append(item){this.options.push(item);}};
global.elements={maskPreviewZoom:{value:"2"}};
global.compare={setAttribute(){}};
global.resultDatasets={upload:{rows:[{id:1,quality:"Class A"}]}};
global.node=()=>({});
global.fishZoomId=fish=>fish.id;
global.updateMediaEvidence=()=>{};
global.mediaViewData=null;global.coverageKey=null;
global.fetch=()=>{throw new Error("Displaying results must preserve cached evidence");};
const before=JSON.stringify(resultDatasets);
syncAnalysis(null);
const empty={hidden:disclosure.classList.hidden,open:disclosure.open,zoom:elements.maskPreviewZoom.value};
syncAnalysis({fish:resultDatasets.upload.rows});
console.log(JSON.stringify({empty,hidden:disclosure.classList.hidden,options:select.options.map(option=>option.value),
 beforeEqualsAfter:before===JSON.stringify(resultDatasets)}));
""")
    assert output == {"empty": {"hidden":True, "open":False, "zoom":"1"}, "hidden":False,
                      "options":["all", "1"], "beforeEqualsAfter":True}


def test_upload_file_sizes_are_compact_and_never_display_invalid_numbers():
    sizes = run_node(r'''
include('uploadFileSize');
console.log(JSON.stringify([0,1,5120,1048576,3145728,-1,NaN,Infinity].map(uploadFileSize)));
''')
    assert "KB" in sizes[2]
    assert "MB" in sizes[3]
    assert "MB" in sizes[4]
    assert all(isinstance(size, str) and not any(word in size for word in ("NaN", "Infinity", "undefined")) for size in sizes)


def test_mount_completed_zero_fish_results_keeps_the_existing_dashboard_and_exports():
    output = run_node(r"""
include('mountResultsDashboard');
let countsParent='live',resultsHidden=true,parent='home';
const counts={};
const label={after(item){if(item!==counts)throw new Error('Count controls replaced');countsParent='upload';}};
const dashboard={exports:['CSV','PDF'],gradeGroups:['Class A','Class B','Class C','Rejected','Ungraded'],
 querySelector:()=>label};
global.elements={resultsDashboard:dashboard,resultsCounts:counts,uploadResults:{
 append:item=>{if(item!==dashboard)throw new Error('Dashboard was replaced');parent='upload';},
 classList:{toggle:(name,value)=>{if(name==='hidden')resultsHidden=value;}}
}};
global.$=()=>({append(item){if(item!==counts)throw new Error('Count controls replaced');countsParent='live';}});
global.resultsHomeAnchor={after:item=>{if(item!==dashboard)throw new Error('Dashboard was replaced');parent='home';}};
global.resultDatasets={upload:{scope:'',rows:[],metadata:{}}};
mountResultsDashboard(true);
const before={resultsHidden,parent,countsParent};
resultDatasets.upload.scope='upload:complete-zero-fish';
mountResultsDashboard(true);
const complete={resultsHidden,parent,countsParent};
mountResultsDashboard(false);
console.log(JSON.stringify({before,complete,parent,countsParent,dashboard}));
""")
    assert output["before"] == {"resultsHidden": True, "parent": "upload", "countsParent":"upload"}
    assert output["complete"] == {"resultsHidden": False, "parent": "upload", "countsParent":"upload"}
    assert output["parent"] == "home" and output["countsParent"] == "live"
    assert output["dashboard"]["exports"] == ["CSV", "PDF"]
    assert len(output["dashboard"]["gradeGroups"]) == 5
