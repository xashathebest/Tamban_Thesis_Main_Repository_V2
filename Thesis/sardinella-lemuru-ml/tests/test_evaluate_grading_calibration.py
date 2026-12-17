from src.evaluation.evaluate_grading_calibration import match_references, summarize_replays


def test_reference_matching_is_one_to_one_and_ignores_grade():
    references = [{'grade': 'Class B', 'parent_bbox': (0, 0, 10, 10)},
                  {'grade': 'Class C', 'parent_bbox': (5, 0, 15, 10)}]
    found = [{'fish_id': 1, 'grade': 'Class C', 'bbox': (0, 0, 10, 10)},
             {'fish_id': 2, 'grade': 'Class B', 'bbox': (5, 0, 15, 10)}]
    assert match_references(references, found, .5) == {0: (1, 1.), 1: (2, 1.)}
    assert match_references(references, found[:1], .3) == {0: (1, 1.)}
    assert match_references(references, [], .5) == {}


def test_paired_metrics_keep_missed_fish_and_abstentions_in_the_denominator():
    variants = {'current': {'grade': 'Class C'}, 'model2_with_integrity': {'grade': 'Ungraded'}}
    replay = {'model': 'example', 'role': 'held_out_test', 'capture_group': 'frame1',
              'reference': [{'id': 'r1', 'grade': 'Class C'}, {'id': 'r2', 'grade': 'Class B'}],
              'fish': [{'fish_id': 1, 'variants': variants, 'features': {}, 'body_highlights_corroborate_class_c': True}],
              'geometry_matches': {str(iou): {'0': (1, .80)} for iou in (.3, .5, .65)},
              'api_seconds_including_ablation': 1., 'ablation_seconds': .1}
    report = summarize_replays([replay])['results']['example']['held_out_test']
    scores = report['by_geometry_iou']['0.5']['scores']
    assert scores['current']['accuracy_including_abstentions'] == .5
    assert scores['current']['unresolved_instance_matches'] == 1
    assert scores['model2_with_integrity']['abstentions'] == 1
    assert report['paired_changes_to_current']['model2_with_integrity'] == {'changed_to_correct': 1}
