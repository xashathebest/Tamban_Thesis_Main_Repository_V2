"""Shared record filters for History, saved analytics, review and exports."""
import json
from pathlib import PureWindowsPath


def combination(detector, segmenter):
    return " + ".join(PureWindowsPath(path).name if path else "Unknown" for path in (detector, segmenter))


def source_of(analysis):
    value = analysis.get("inspection_source")
    if isinstance(value, dict):
        value = value.get("type")
    return value if isinstance(value, str) and value else "Unknown"


def defects(analysis):
    """Recorded positive findings only. Never infer a defect from a missing mask."""
    result = set()
    physical = analysis.get("physical_rejection_assessment") or {}
    if isinstance(physical, dict) and physical.get("confirmed_head_absence") is True:
        result.add("Confirmed head absence")
    damage = analysis.get("surface_damage") or {}
    if isinstance(damage, dict) and damage.get("status") in ("suspected", "confirmed"):
        result.add("Surface damage · " + damage["status"])
    recorded = analysis.get("defects")
    for item in recorded if isinstance(recorded, list) else []:
        label = item.get("class_name") if isinstance(item, dict) else item
        if isinstance(label, str) and label.strip():
            result.add(label.strip())
    return result


def record_matches(raw, source, defect):
    try:
        analysis = json.loads(raw)
        return int(isinstance(analysis, dict) and (not source or source_of(analysis) == source)
                   and (not defect or defect in defects(analysis)))
    except (TypeError, ValueError):
        return 0


def filters(where, params, *, combination_name=None, source=None, defect=None, review=None):
    clauses = []
    if combination_name:
        clauses.append("session_id IN (SELECT session_id FROM inspection_sessions WHERE model_pair(model1_path,model2_path)=:model_pair)")
        params["model_pair"] = combination_name
    if source or defect:
        clauses.append("operator_matches(analysis_json,:source,:defect)")
        params.update(source=source, defect=defect)
    if review:
        flagged = "EXISTS (SELECT 1 FROM operator_notes n WHERE n.session_id=fish_inspections.session_id AND n.track_id=fish_inspections.track_id AND n.flagged=1)"
        pending = "COALESCE(json_extract(event_json,'$.manual_override'),0)=0"
        if review == "flagged":
            clauses.append(flagged)
        elif review == "low":
            clauses.append("model1_confidence >= 0 AND model1_confidence < 0.6")
        elif review == "ungraded":
            clauses.append("final_grade='Ungraded' AND " + pending)
        elif review == "pending":
            clauses.append(f"({flagged} OR ((final_grade='Ungraded' OR history_verdict(event_json,analysis_json)='NEEDS_REVIEW') AND {pending}))")
        elif review == "verified":
            clauses.append("json_extract(event_json,'$.manual_override')=1")
        else:
            raise ValueError("Unsupported review filter.")
    return where + ((" AND " if where else " WHERE ") + " AND ".join(clauses) if clauses else "")

