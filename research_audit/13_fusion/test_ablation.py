"""Synthetic checks for split leakage, abstention accounting and paired scoring."""
from copy import deepcopy
import pytest
from ablation import CLASSES, PROFILES, ROLES, evaluate


def sample():
    rows = []
    for i, role in enumerate((*ROLES[:3], *([ROLES[-1]]*4))):
        row = dict(split=role, source_group=f"group-{i}", physical_specimen_id=f"fish-{i}",
                   source_sha256=f"{i:064x}", physical_specimen_identity_verified="true")
        if role == "held_out_test":
            grade = CLASSES[i-3]
            row.update(human_verified="true", reviewer="synthetic", truth=grade,
                       label_scope="annotator_verified_whole_fish_grade")
            row.update({p:grade for p in PROFILES})
            row.update({"changed_"+p:"false" for p in PROFILES[1:]})
        rows.append(row)
    return rows


def test_changes_and_abstentions():
    rows = sample()
    rows[3]["100_0"] = "Class B"
    for name in PROFILES[1:]:
        rows[3]["changed_"+name] = "true"
    rows[4].update({"60_40":"Rejected", "changed_60_40":"true"})
    rows[5].update({p:"Ungraded" for p in PROFILES})
    report = evaluate(rows)["profiles"]["60_40"]
    assert report["accuracy"] == .5 and report["ungraded_rate"] == .25
    assert report["confusion_truth_by_prediction"]["Class C"]["Ungraded"] == 1
    assert report["false_rejection_rate"] == pytest.approx(1/3)
    assert report["rejected_recall"] == 1 and report["per_class"]["Rejected"]["precision"] == .5
    assert report["macro_f1"] == pytest.approx((1+2/3)/4)
    assert report["correct_assisted_changes"] == report["incorrect_assisted_changes"] == 1


@pytest.mark.parametrize("field", ["physical_specimen_id","source_sha256","source_group"])
@pytest.mark.parametrize("partition", [0,1,2])
def test_leakage(field, partition):
    rows = sample()
    rows[-1][field] = rows[partition][field].upper()
    with pytest.raises(ValueError, match="leakage"):
        evaluate(rows)


@pytest.mark.parametrize("field,value", [("human_verified","false"),("physical_specimen_identity_verified","false"),
    ("label_scope","body_only"),("50_50",""),("truth","Ungraded"),("changed_60_40","true")])
def test_ambiguous_truth_or_unpaired_results(field, value):
    rows = sample()
    rows[-1][field] = value
    with pytest.raises(ValueError):
        evaluate(rows)


def test_no_invented_test_cohort():
    assert all(v is None for v in evaluate([])["profiles"].values())
    rows = sample()
    with pytest.raises(ValueError, match="Duplicate test specimen"):
        evaluate([*rows, deepcopy(rows[-1])])
    with pytest.raises(ValueError, match="inventories"):
        evaluate(rows[1:])


def paired_replay():
    from ablation import REPLAY_MODES
    return [dict(profile=p, mode=m, sha256="c"*64, seconds=1., fish=[
        dict(weight_profile=p, bbox=[1,2,3,4], state="PRESENT", grade="Class A",
             original="Class A", original_support=.65, support=.65 if p=="100_0" else .68,
             applied={"model2":1., "color":0.} if p=="100_0" else {"model2":.8,"color":.2}, changed=False),
        dict(weight_profile=p, bbox=[10,20,30,40], state="CONFIRMED_ABSENT", grade="Rejected",
             original="Ungraded", original_support=None, support=None,
             applied={"model2":0., "color":0.}, changed=False)]) for p,m in REPLAY_MODES]


def test_operational_diagnostics_exclude_rule_based_rejection_from_weight_mean():
    from ablation import diagnostics
    results = diagnostics(paired_replay())["profiles"]
    assert results["100_0_quick"]["mean_applied_weights_on_assisted_decisions"] is None
    run = results["60_40_quick"]
    assert run["mean_applied_weights_on_assisted_decisions"] == {"model2":.8, "color":.2}
    assert run["approved_grade_support_adjustments"] == 1
    assert run["feature_changes"] == run["changed_from_baseline"] == 0


@pytest.mark.parametrize("field,value", [("bbox",[8,9,10,11]), ("state","UNCERTAIN"),
                                         ("original","Class B"), ("weight_profile","70_30")])
def test_mismatched_diagnostic_pair_rejected(field,value):
    from ablation import diagnostics
    runs = paired_replay()
    runs[-1]["fish"][0][field] = value
    with pytest.raises(ValueError):
        diagnostics(runs)


def test_large_crack_changes_count_separately_from_numeric_mixtures():
    from ablation import diagnostics
    runs = paired_replay()
    for run in runs:
        if run["profile"] == "60_40":
            run["fish"][0].update(grade="Class B", reason="GR_LARGE_CRACK_CLASS_B", support=None,
                                  changed=True, applied={"model2": 0., "crack": 0.})
    result = diagnostics(runs)["profiles"]["60_40_quick"]
    assert result["large_crack_class_b_limits"] == result["feature_changes"] == 1
    assert result["supporting_evidence_applied"] == result["changed_from_baseline"] == 1
    assert not result["weighted_decisions"] and result["mean_applied_weights_on_assisted_decisions"] is None
