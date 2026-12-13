"""Evaluation arithmetic must distinguish abstention from wrong auto-grades."""
from src.evaluation.evaluate_weighted_grading import match_case, metrics


def test_accuracy_coverage_false_classifications_and_false_rejection_denominators():
    result = metrics([{'true_grade': truth, 'predicted_grade': predicted} for truth, predicted in
        [('Class A', 'Class B'), ('Class B', 'Rejected'), ('Rejected', 'Ungraded'), ('Class B', 'Class B')]])
    assert result['accuracy_including_abstentions'] == .25
    assert result['automatic_coverage'] == .75
    assert result['false_classifications'] == 2 and result['selective_accuracy_on_automatic_verdicts'] == 1/3
    assert result['false_rejections'] == 1 and result['false_rejection_rate_on_nonrejected_labels'] == 1/3
    assert result['missed_rejected_labels'] == 1 and result['abstentions'] == 1


def test_no_automatic_predictions_cannot_claim_perfect_selective_accuracy():
    result = metrics([{'true_grade': 'Class B', 'predicted_grade': 'Ungraded'}])
    assert result['accuracy_including_abstentions'] == 0
    assert result['selective_accuracy_on_automatic_verdicts'] is None
    assert result['false_classification_rate_on_automatic_verdicts'] is None
    assert result['automatic_coverage'] == 0 and result['false_classifications'] == 0
    assert metrics([])['accuracy_including_abstentions'] is None


def test_bbox_matching_does_not_use_display_ids_or_ground_truth_to_pick_a_fish():
    case = {'bbox': [10, 10, 100, 200], 'true_grade': 'Rejected'}
    result = match_case(case, {'fish': [{'id': 7, 'bbox': [10, 10, 100, 200], 'quality': 'Class B'},
                                       {'id': 1, 'bbox': [200, 10, 300, 200], 'quality': 'Rejected'}]})
    assert result['display_id'] == 7 and result['predicted_grade'] == 'Class B'
    missing = match_case(case, {'fish': []})
    assert missing['predicted_grade'] == 'Undetected'


def test_overlapping_nearly_identical_parent_boxes_require_adjudication():
    case = {'bbox': [10, 10, 100, 200], 'true_grade': 'Class A'}
    result = match_case(case, {'fish': [{'id': 1, 'bbox': [10, 10, 100, 200], 'quality': 'Class B'},
                                       {'id': 2, 'bbox': [10, 10, 101, 200], 'quality': 'Class A'}]})
    assert result['predicted_grade'] == 'Undetected' and result['match_status'] == 'unresolved_instance_match'
