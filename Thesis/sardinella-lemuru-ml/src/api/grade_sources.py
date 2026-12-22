"""Keep model decisions, reviewed labels, and accepted assistance independent."""
from collections import Counter
from collections.abc import Mapping

from src.api.domain import (ANATOMICAL_REJECTION, MODEL1_DIRECT_REJECTION, MODEL2_FEATURE_GRADING,
                            PHYSICAL_REJECTION, anatomical_rejection, independently_rejected, large_crack_verdict)

GRADES = ('Class A', 'Class B', 'Class C', 'Rejected', 'Ungraded')


def original_ai_grade(fish):
    """Resolve the recorded whole-fish verdict before older evidence fields."""
    analysis = fish.get('analysis') or fish.get('quality_analysis')
    analysis = analysis if isinstance(analysis, Mapping) else {}
    lock = analysis.get('grade_lock') or {}
    if isinstance(lock, Mapping) and lock.get('locked') is True and lock.get('grade') in GRADES[:4]:
        return lock['grade']
    verdict = analysis.get("final_verdict")
    if isinstance(verdict, Mapping) and verdict.get("schema") == "inspection_verdict_v1" and verdict.get("grade") in GRADES:
        return verdict["grade"]
    fusion = analysis.get('feature_fusion') or {}
    inspection = analysis.get("inspection_evidence") or {}
    if (isinstance(inspection, Mapping) and inspection.get("schema_version") == "inspection_evidence_v1"
            and inspection.get("final_grade") in GRADES
            and not (isinstance(fusion, Mapping) and fusion.get("schema_version") == "feature_fusion_v1")):
        return inspection["final_grade"]
    original = (fusion.get('final_grade') if isinstance(fusion, Mapping) and fusion.get('schema_version') == 'feature_fusion_v1' else
        next((v for v in (fish.get('ai_final_grade'), analysis.get('ai_final_grade'), fish.get('final_grade'),
            analysis.get('final_grade'), fish.get('quality'), analysis.get('quality'), fish.get('grade')) if v), None))
    return original if original in GRADES else 'Ungraded'


def grade_sources(fish):
    analysis = fish.get('analysis') or fish.get('quality_analysis') or {}
    original = original_ai_grade(fish)
    learning = fish.get('learning') or {}
    case = learning.get('case') or {}; review = case.get('review') or {}
    human = learning.get('human_verified_grade')
    if (human not in GRADES[:4] or review.get('verification_status') != 'verified'
            or review.get('grade') != human or case.get('excluded') or case.get('deleted')):
        human = None
    assistance = learning.get('learning_assisted') or {}
    assisted = assistance.get('grade')
    if assisted not in GRADES[:4] or (assistance.get('eligibility_checks') or {}).get('accepted') is not True:
        assisted = None
    verdict_source = analysis.get('verdict_source')
    if original == 'Ungraded':
        verdict_source = None
    elif original == 'Rejected' and anatomical_rejection(analysis):
        verdict_source = ANATOMICAL_REJECTION
    elif original == 'Rejected' and verdict_source == PHYSICAL_REJECTION and independently_rejected(analysis):
        verdict_source = PHYSICAL_REJECTION
    elif original == 'Class B' and large_crack_verdict(analysis):
        verdict_source = 'Experimental crack size rule'
    elif original != 'Rejected' or verdict_source != MODEL1_DIRECT_REJECTION:
        verdict_source = MODEL2_FEATURE_GRADING
    return {'original_ai_grade': original, 'human_verified_grade': human, 'learning_assisted_grade': assisted,
        'verdict_source': verdict_source,
        'learning_suggested_grade': assistance.get('suggested_grade'), 'display_grade': original,
        'display_grade_source': 'Original AI Grade', 'automatic_classified': original != 'Ungraded',
        'manual_correction': human is not None and human != original}


def grade_source_summary(fish):
    records = [grade_sources(row) for row in fish]
    def counts(key):
        counted = Counter(row[key] for row in records if row[key])
        return {grade: counted[grade] for grade in GRADES}
    return {'fish': len(records), 'original_ai_counts': counts('original_ai_grade'),
        'human_verified_counts': counts('human_verified_grade'),
        'learning_assisted_counts': counts('learning_assisted_grade'),
        'automatic_classified': sum(row['automatic_classified'] for row in records),
        'automatic_ungraded': sum(not row['automatic_classified'] for row in records),
        'human_verified': sum(row['human_verified_grade'] is not None for row in records),
        'learning_assisted': sum(row['learning_assisted_grade'] is not None for row in records),
        'manual_corrections': sum(row['manual_correction'] for row in records), 'automatic_accuracy': None,
        'accuracy_reason': 'Reviewed learning examples are not an independent automatic-classification accuracy study.'}
