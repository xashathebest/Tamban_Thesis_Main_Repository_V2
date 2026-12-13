"""Calibration must select predictive skill and preserve statistical vetoes."""
from src.evaluation.build_body_calibration import select_candidate


def test_selection_compares_paired_gain_across_different_availability_cohorts():
    useful = {'metric': 'native_area', 'bins': 4, 'cv_brier': .70, 'cv_prior_brier': .90}
    smaller_easy_cohort = {'metric': 'length_normalized', 'bins': 2, 'cv_brier': .65, 'cv_prior_brier': .70}
    assert select_candidate([useful, smaller_easy_cohort]) is useful


def test_equal_skill_prefers_simpler_reference_bins():
    complex_bins = {'bins': 8, 'cv_brier': .6, 'cv_prior_brier': .7}
    simple_bins = {'bins': 2, 'cv_brier': .6, 'cv_prior_brier': .7}
    assert select_candidate([complex_bins, simple_bins]) is simple_bins
