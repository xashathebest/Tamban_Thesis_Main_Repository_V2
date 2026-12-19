"""Read-only projection for an Ungraded observation, independent of the grading engine."""
from collections.abc import Mapping
from decimal import Decimal, ROUND_HALF_UP
from math import isfinite

from src.api.grade_sources import GRADES, original_ai_grade

UNAVAILABLE = "Provisional grade unavailable."


def _mapping(value):
    return value if isinstance(value, Mapping) else {}


def _matches_identity(event, analysis, lock):
    """A video track and the original detection may use different ID spaces."""
    identity = next((event[key] for key in ("track_id", "id", "fish_id") if event.get(key) is not None), None)
    source = _mapping(analysis.get("inspection_source"))
    expected = identity
    if source.get("type") == "uploaded_video":
        track, detection = source.get("video_track_id"), source.get("source_detection_id")
        if track is not None and str(track) != str(identity):
            return False
        if detection is not None:
            external = event.get("source_detection_id")
            if external is not None and str(external) != str(detection):
                return False
            if track is not None:
                expected = detection
    fish_id, lock_id = analysis.get("fish_id"), lock.get("track_id")
    if identity is None:
        return True
    return ((fish_id is None or str(fish_id) == str(expected))
            and (lock_id is None or str(lock_id) in (str(identity), str(expected))))


def provisional_evidence(event, final_grade=None):
    """No ranking, thresholding, aggregation or reuse from another observation."""
    a = _mapping(event.get("analysis") or event.get("quality_analysis") or event)
    lock = _mapping(a.get("grade_lock"))
    if (event.get("grade_locked") or lock.get("locked") or event.get("quality") in GRADES[:4]
            or original_ai_grade(event) != "Ungraded"
            or final_grade is not None and final_grade != "Ungraded"):
        return {}
    if (event.get("grade_state") == "pending" and a.get("final_grade") != "Ungraded"
            and event.get("quality") != "Ungraded"):
        return {}
    if not _matches_identity(event, a, lock):
        a = {}
    grade, score = a.get("provisional_grade"), a.get("provisional_score")
    valid = (grade in GRADES[:4] and isinstance(score, (int, float)) and not isinstance(score, bool)
             and 0 <= score <= 1 and isfinite(score))
    codes = a.get("reason_codes") or []
    if isinstance(codes, str):
        codes = codes.split(",")
    if not isinstance(codes, (list, tuple)):
        codes = []
    codes = list(dict.fromkeys(v.strip() for v in codes if isinstance(v, str) and v.strip()))
    code = str(a.get("verdict_reason_code") or "").strip() or next(iter(codes), "")
    reason = str(a.get("verdict_reason_text") or "").strip() or code.removeprefix("UG_").replace("_", " ").lower()
    # Match Number.toFixed(2) in the browser, including exact half-cent ties.
    percent = None
    if valid:
        percent = float(Decimal.from_float(float(100 * score)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
    return {
        "provisional_grade": grade if valid else None,
        "provisional_score": score if valid else None,
        "provisional_support_percent": percent,
        "provisional_display": f"Provisional: {grade} · {percent:.2f}%" if valid else UNAVAILABLE,
        "primary_withholding_code": code,
        "primary_withholding_reason": reason or "Reason not recorded.",
        "additional_blocking_reasons": [v for v in codes if v != code],
    }


def research_fields(event, final_grade):
    """Preserve existing raw columns for graded observations without issuing a secondary verdict."""
    a = _mapping(event.get("analysis") or event.get("quality_analysis"))
    return {
        "provisional_score": a.get("provisional_score"),
        "provisional_support_percent": None,
        "provisional_display": None,
        "primary_withholding_code": None,
        "primary_withholding_reason": None,
        "additional_blocking_reasons": [],
        **provisional_evidence(event, final_grade),
    }
