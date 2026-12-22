"""UI and export projections of recorded Ungraded observations. No inference."""
from copy import deepcopy
import csv
import io
import json
from pathlib import Path
import shutil
import subprocess
from zipfile import ZipFile

import cv2
import pytest
from openpyxl import load_workbook

from src.api.domain import TrackingConfig, TrackingManager
from src.api.export import make_csv, make_xlsx, inspection_row, make_surface_csv
from src.api.provisional import UNAVAILABLE, provisional_evidence
from src.api.research_export import build_research_zip
from src.api.saved_analytics import latest_inspection
from test_grade_locking import FRAME_SIZE, fish, summary
from test_live_overlay_presentation import drawing
from test_research_export import setup_case
from test_video_counting import analyze_sequence

GRADES = ("Class A", "Class B", "Class C", "Rejected")
FIELDS = ("grade", "provisional_grade", "provisional_score", "provisional_support_percent",
          "provisional_display", "primary_withholding_code", "primary_withholding_reason",
          "additional_blocking_reasons", "final_weighted_score", "grade_confidence")


def held(grade="Class B", score=.619, identity=1):
    return {"id":identity, "track_id":identity, "quality":"Ungraded", "quality_confidence":.88,
            "analysis":{"fish_id":identity, "final_grade":"Ungraded", "provisional_grade":grade,
                        "provisional_score":score, "best_evidence_class":"Class A", "best_evidence_score":.99,
                        "verdict_reason_code":"UG_ANATOMY_UNCERTAIN", "verdict_reason_text":"Head identity is uncertain.",
                        "verdict_status":"NEEDS_REVIEW",
                        "reason_codes":["UG_ANATOMY_UNCERTAIN","UG_MISSING_PART_EVIDENCE","UG_MISSING_PART_EVIDENCE"]}}


@pytest.mark.parametrize("grade", GRADES)
def test_csv_and_xlsx_round_trip_without_promoting(grade):
    event=held(grade)
    original=deepcopy(event)
    csv_row=list(csv.reader(io.StringIO(make_csv([event], FIELDS).decode("utf-8-sig"))))[1]
    workbook=load_workbook(io.BytesIO(make_xlsx([event], FIELDS, {})), data_only=True)
    sheet=list(workbook["Fish Inspections"].values)[1]
    assert csv_row[:2] == list(sheet[:2]) == ["Ungraded",grade]
    assert [float(n) for n in csv_row[2:4]] == list(sheet[2:4]) == [.619,61.9]
    assert csv_row[4:8] == list(sheet[4:8]) == [f"Provisional: {grade} · 61.90%", "UG_ANATOMY_UNCERTAIN",
                                             "Head identity is uncertain.", "UG_MISSING_PART_EVIDENCE"]
    assert not any(csv_row[8:]) and not any(sheet[8:])
    assert csv_row[4] in list(workbook["Review Queue"].values)[1]
    surface=next(csv.DictReader(io.StringIO(make_surface_csv([event]).decode("utf-8-sig"))))
    assert surface["provisional_display"]==csv_row[4] and surface["original_ai_grade"]=="Ungraded"
    assert event == original


@pytest.mark.parametrize("grade,score", [(None,.8),("Class A",None),("Class A",float("nan")),
    ("Class A",-1),("Rejected",4),("Class B",True),("Ungraded",.6),("Class C","0.7")])
def test_missing_pair_cannot_fall_back_to_best_class_or_model_confidence(grade,score):
    p=provisional_evidence(held(grade,score))
    assert p["provisional_display"] == UNAVAILABLE
    assert p["provisional_grade"] is None and p["provisional_score"] is None
    assert p["primary_withholding_reason"] == "Head identity is uncertain."


@pytest.mark.parametrize("level",["summary","recorded","full"])
def test_research_archive_projects_original_grade_and_reasons(level,tmp_path):
    root,store,source,_,_,_,event=setup_case(tmp_path)
    event["analysis"].update(held()["analysis"])
    audit = {"final_grade":"Ungraded", "required_completeness":.5, "normalized_is_diagnostic":True}
    event["analysis"]["decision_audit"] = audit
    obs=store.observe(source["source_id"],event,pipeline={"fixture":"provisional-report"})
    original=deepcopy(obs["original"])
    with build_research_zip([],root=root,database=store.path,media_root=store.media_root,detail=level,
            observation_ids=[obs["observation_id"]]) as stream, ZipFile(stream) as z:
        row,=list(csv.DictReader(io.StringIO(z.read("summary/fish.csv").decode("utf-8-sig"))))
        assert row["original_ai_grade"] == "Ungraded" and row["provisional_grade"]=="Class B"
        assert float(row["provisional_score"])==.619 and float(row["provisional_support_percent"])==61.9
        assert row["primary_withholding_reason"]=="Head identity is uncertain."
        assert json.loads(row["decision_audit"]) == audit
        if level != "summary":
            decision = next(k for k in z.namelist() if k.endswith("/grading_decision.json"))
            assert json.loads(z.read(decision))["decision_audit"] == audit
        assert "UG_MISSING_PART_EVIDENCE" in row["additional_blocking_reasons"]
        assert row["provisional_display"]==provisional_evidence(event)["provisional_display"]
        if level=="summary":
            assert json.loads(z.read("summary/fish.json"))[0]["verdict_reason_code"]=="UG_ANATOMY_UNCERTAIN"
    assert store.observation(obs["observation_id"])["original"]==original


def test_decision_audit_survives_csv_and_excel_without_promoting():
    event = held()
    audit = {"final_grade":"Ungraded","required_completeness":.5,"available_region_support":{"Class B":.91}}
    event["analysis"]["decision_audit"] = audit
    fields = ("grade","provisional_score","decision_audit")
    row = list(csv.reader(io.StringIO(make_csv([event],fields).decode("utf-8-sig"))))[1]
    book = load_workbook(io.BytesIO(make_xlsx([event],fields,{})),data_only=True)
    sheet = list(book["Fish Inspections"].values)[1]
    assert json.loads(row[2]) == json.loads(sheet[2]) == audit
    assert row[0] == sheet[0] == "Ungraded" and float(row[1]) == sheet[1] == .619


def test_recent_inspections_keep_provisional_support_out_of_final_column():
    event = held()
    current = latest_inspection(event)
    assert current["confidence"] is None and current["final_grade"] == "Ungraded"
    assert (current["provisional_grade"], current["provisional_score"]) == ("Class B", .619)
    event["track_id"] = 44
    assert latest_inspection(event)["provisional_grade"] is None
    event["analysis"]["grade_lock"] = {"locked": True, "grade": "Class C", "track_id": 44}
    locked = latest_inspection(event)
    assert locked["final_grade"] == "Class C" and locked["provisional_score"] is None


def test_percentage_rounding_and_conflicting_source_track():
    item=held(score=.03125)
    assert provisional_evidence(item)["provisional_support_percent"]==3.13
    item["analysis"]["inspection_source"]={"type":"uploaded_video","video_track_id":2,"source_detection_id":1}
    assert provisional_evidence(item)["provisional_display"]==UNAVAILABLE
    item.update(track_id="2", source_detection_id=1)
    assert provisional_evidence(item)["provisional_grade"]=="Class B"
    item["analysis"]["grade_lock"]={"locked":False, "track_id":64}
    assert provisional_evidence(item)["provisional_display"]==UNAVAILABLE


def test_live_update_missing_refresh_and_lock_do_not_duplicate():
    tracker=TrackingManager(TrackingConfig(line_position=.5))
    def push(x,when,grade):
        tracker.update([fish(1,x)],FRAME_SIZE,timestamp=when,grades={1:grade})
    for i,grade in enumerate(GRADES):
        observation=summary("Ungraded")
        observation.analysis.update(held(grade)["analysis"])
        push(30 if i==0 else 60,i/10,observation)
        assert provisional_evidence(tracker.active_tracks()[0])["provisional_grade"]==grade
        if i:
            assert inspection_row(tracker.history()[0])["provisional_grade"]==grade
            assert tracker.quality_counters()["Ungraded"]==tracker.counters()["total"]==1
    push(66,.5,summary("Ungraded"))
    assert provisional_evidence(tracker.history()[0])["provisional_display"]==UNAVAILABLE
    push(72,.6,summary("Class C"))
    push(73,.7,observation)
    assert tracker.quality_counters()["Class C"]==tracker.counters()["total"]==1
    assert not provisional_evidence(tracker.history()[0])
    assert not inspection_row(tracker.history()[0])["provisional_display"]


def test_labels_follow_id_when_video_detection_order_swaps(monkeypatch):
    left, right = [4,6,26,32],[55,7,88,35]
    def item(i,box,grade):
        row=held(grade,identity=i)
        row.pop("track_id")
        return dict(row,bbox=box,detector_confidence=.93)
    result=analyze_sequence(monkeypatch,[[item(1,left,"Class A"),item(2,right,"Rejected")],
        [item(1,right,"Rejected"),item(2,left,"Class A")]])
    assert result["frame_tracks"][1]==[{"track_id":2,"bbox":right},{"track_id":1,"bbox":left}]
    assert result["quality_counters"]["Ungraded"]==2
    assert [provisional_evidence(f)["provisional_grade"] for f in result["fish"]]==["Class A","Rejected"]


def test_camera_secondary_label_and_grade_toggle(drawing,monkeypatch):
    service,detections,frame=drawing
    event=dict(held(),counted=True)
    monkeypatch.setattr(service.state.tracking,"active_tracks",lambda:[event])
    texts=[]
    write=cv2.putText
    def capture(image,text,*args,**kwargs):
        texts.append(text)
        return write(image,text,*args,**kwargs)
    monkeypatch.setattr(cv2,"putText",capture)
    service._annotate(frame,detections[:1],cv2)
    assert any("Ungraded" in s and "Analyzing" in s for s in texts)
    assert any("Provisional: Class B" in s and "61.90%" in s for s in texts)
    texts.clear()
    event["analysis"]["fish_id"]=2
    service._annotate(frame,detections[:1],cv2)
    assert UNAVAILABLE in texts and not any("Class B" in s for s in texts)
    service.state.set_display_settings({"grades":False})
    texts.clear()
    service._annotate(frame,detections[:1],cv2)
    assert not any("Provisional" in s for s in texts)


@pytest.mark.parametrize("label", ["20261206_095544", "20261219_104439"])
def test_saved_archive_agrees_with_browser_and_table_when_available(label):
    # Optional integration reference, consumed read-only. No expected grades or
    # thresholds are copied into the test or production.
    repo=Path(__file__).resolve().parents[3]
    archives=sorted(p for directory in (repo,Path.home()/"Downloads")
                    for p in directory.glob(f"fish-research-dataset_{label}*.zip"))
    if not (repo/"global_detection_grading_performance_repair"/"read_research_record.py").is_file():
        pytest.skip("Read-only archive resolver unavailable in isolated copy")
    node=shutil.which("node")
    if not archives or not node:
        pytest.skip("Supplemental recorded Ungraded archive and Node required")
    from importlib.util import module_from_spec, spec_from_file_location
    spec=spec_from_file_location("read_research_record",repo/"global_detection_grading_performance_repair"/"read_research_record.py")
    resolver=module_from_spec(spec)
    spec.loader.exec_module(resolver)
    items=[]
    with ZipFile(archives[0]) as z:
        for name in z.namelist():
            if not name.endswith("/recorded_ai_event.json"):
                continue
            original=resolver.resolve(z,json.loads(z.read(name)))
            if original["quality"]!="Ungraded":
                continue
            a=original["analysis"]
            fields=("fish_id","final_grade","provisional_grade","provisional_score","verdict_reason_code",
                    "verdict_reason_text","reason_codes","grade_lock")
            event={"id":original["id"],"quality":original["quality"],"analysis":{k:a.get(k) for k in fields}}
            table=inspection_row(original,_normalized=True)
            assert table["grade"]=="Ungraded" and table["provisional_grade"]==a["provisional_grade"]
            assert table["provisional_score"]==a["provisional_score"]
            items.append((event,table["provisional_display"],table["additional_blocking_reasons"]))
    assert items
    script="""require('./frontend/provisional.js');
        const rows=JSON.parse(require('fs').readFileSync(0,'utf8'));
        for (const [event,label,extra] of rows) {
          const v=TambanProvisional.read(event);
          if (v.label!==label || v.additional.join(', ')!==extra) throw Error('recorded event mismatch');
        }"""
    subprocess.run([node,"-e",script],input=json.dumps(items),text=True,check=True,cwd=repo/"Thesis/sardinella-lemuru-ml")


def test_browser_contract():
    node=shutil.which("node")
    if not node:
        pytest.skip("Node.js is unavailable")
    subprocess.run([node,str(Path(__file__).with_name("provisional_display.js"))],check=True)
