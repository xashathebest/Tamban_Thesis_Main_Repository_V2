"""Expert-only outcome scoring. These labels are test fixtures."""
import pytest

from src.evaluation.endpoint_validation import validated_splits, evaluate


def sample(i, label="intact_head"):
    return dict(image_sha256=str(i)*64, instance_id=str(i), endpoint="Head", label=label,
                verified=True, split="test", reviewer="fixture", review_id=f"r{i}",
                specimen_id=f"fish{i}", capture_session_id=f"session{i}")


@pytest.mark.parametrize("field", ["image_sha256", "specimen_id", "capture_session_id"])
def test_reject_leakage(field):
    rows = [sample(1), sample(2)]
    rows[1].update(split="train")
    rows[1][field] = rows[0][field]
    with pytest.raises(ValueError, match="crosses splits"):
        validated_splits(rows)


def test_reject_unverified_and_grade_labels():
    for change in [{"verified":False}, {"label":"Rejected_Head"}, {"label":"tail_endpoint"}]:
        with pytest.raises(ValueError):
            validated_splits([{**sample(1), **change}])


def test_occlusion_separate_from_true_absence():
    rows = validated_splits([sample(1), sample(2, "damaged_head"), sample(3, "occluded_head"),
                             sample(4, "severed_head"), sample(5, "severed_head")])["test"]
    predictions = [dict(image_sha256=str(i)*64, instance_id=i,
                        grade="Rejected" if i in (2,3,4) else "Ungraded",
                        reason="RJ_CONFIRMED_HEAD_ABSENCE" if i in (2,3,4) else "UG_MISSING_PART_EVIDENCE")
                   for i in range(1,6)]
    report = evaluate(rows, predictions)
    assert report["precision"] == report["recall"] == report["false_rejection_rate"] == .5
    assert report["occlusion_rejection_rate"] == 1.
    assert report["ungraded_rate"] == .4
    assert evaluate([], [])["recall"] is None
    with pytest.raises(ValueError, match="matched decision"):
        evaluate(rows, predictions[1:])

