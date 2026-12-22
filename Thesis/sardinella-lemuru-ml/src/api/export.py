"""Session-history filtering and evidence-aware CSV/XLSX export helpers."""

from __future__ import annotations

import csv
from datetime import date, datetime
import hashlib
from io import BytesIO, StringIO
import json
import math
from typing import Iterable, Mapping

from src.features.surface_export import SURFACE_FIELDS, surface_export_record, surface_candidate_rows
from src.features.coverage import feature_counters
from src.inference.structural_evidence import requires_human_review
from src.api.feature_export import FEATURE_DETAILS, FEATURE_EXPORT_FIELDS, FEATURE_LABELS, feature_export_values
from src.api.grade_sources import MODEL1_DIRECT_REJECTION, grade_sources
from src.api.provisional import provisional_evidence


def _localized_damage_locations(damage: Mapping) -> list[Mapping]:
    """Check recorded pixel rectangles without changing the raw evidence."""
    def finite(value):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return False
        try:
            return math.isfinite(value)
        except OverflowError:
            return False

    bounds = damage.get("crop_bounds")
    limits = None
    if bounds is not None:
        if not isinstance(bounds, (list, tuple)) or len(bounds) != 4 or not all(map(finite, bounds)):
            return []
        left, top, right, bottom = bounds
        if left < 0 or top < 0 or right <= left or bottom <= top:
            return []
        limits = bounds if damage.get("coordinate_space") == "original_frame" else (0, 0, right - left, bottom - top)
    locations = damage.get("locations")
    accepted = []
    for item in locations if isinstance(locations, list) else []:
        if not isinstance(item, Mapping):
            continue
        values = [item.get(key) for key in ("x", "y", "width", "height")]
        if not all(map(finite, values)):
            continue
        x, y, width, height = values
        right, bottom = x + width, y + height
        if x < 0 or y < 0 or width <= 0 or height <= 0 or not finite(right) or not finite(bottom):
            continue
        if limits is not None and not (x >= limits[0] and y >= limits[1] and right <= limits[2] and bottom <= limits[3]):
            continue
        accepted.append(item)
    return accepted


# The field order is intentionally stable: it preserves the established first
# columns while adding enough source data to reproduce the final AI verdict.
EXPORT_FIELDS = {
    "fish_id": "Fish ID", "timestamp": "Timestamp", "grade": "AI Final Grade",
    "final_weighted_score": "AI Final Support (%)", "best_evidence_class": "Best Evidence Class",
    "best_evidence_score": "Best Evidence Support (%)", "verdict_status": "Verdict Status",
    "verdict_reason_code": "Verdict Reason Code", "reason_codes": "All Verdict Reason Codes", "verdict_reason": "Verdict Reason",
    "second_grade": "Second Evidence Grade", "second_support": "Second Evidence Support (%)", "grade_margin": "Top-vs-Second Margin (%)",
    "manual_grade": "Manual Grade", "manual_override": "Manual Override", "review_timestamp": "Review Timestamp",
    "original_ai_grade": "Original AI Grade", "human_verified_grade": "Human-Verified Grade",
    "verdict_source": "Final Verdict Source",
    "learning_assisted_grade": "Learning-Assisted Grade", "learning_bank_version": "Learning Bank Version",
    "learning_observation_id": "Learning Observation ID",
    "reviewer": "Reviewer", "review_source": "Review Source",
    "detection_confidence": "Model 1 Detection Confidence (%)",
    "grade_confidence": "Accepted Final Grade Support (%)", "observed_region_count": "Observed Region Count",
    "observed_regions": "Observed Regions", "original_weight_coverage": "Original Evidence Coverage (%)",
    "evidence_completeness": "Evidence Completeness", "model2_observation_count": "Model 2 Usable Frame Observations",
    "model2_candidate_grading_frames": "Model 2 Candidate Grading Frames",
    "model2_inference_interval_frames": "Model 2 Inference Interval (Processed Frames)",
    "track_lifetime_detection_frames": "Track Lifetime Model 1 Detection Frames",
    "sharpness_score": "Latest Crop Sharpness (Laplacian Variance)", "best_frame_score": "Best Frame Score",
    "best_frame_id": "Best Frame ID", "best_crop_path": "Best Crop Path",
    "body_observed": "Body Observed", "body_presence": "Body Observation Status", "body_grade": "Body Top Grade",
    "body_grade_confidence": "Body Evidence Score (%)", "body_weight": "Body Original Weight",
    "body_effective_weight": "Body Effective Weight", "body_weighted_contribution": "Body Winning Contribution (%)",
    "body_class_a_contribution": "Body Class A Contribution (%)", "body_class_b_contribution": "Body Class B Contribution (%)",
    "body_class_c_contribution": "Body Class C Contribution (%)", "body_rejected_contribution": "Body Rejected Contribution (%)",
    "body_observation_count": "Body Observation Count", "body_mean_confidence": "Body Mean Evidence (%)",
    "body_max_confidence": "Body Max Evidence (%)", "body_std_dev": "Body Evidence Std Dev (%)",
    "head_observed": "Head Observed", "head_presence": "Head Observation Status", "head_grade": "Head Top Grade",
    "head_grade_confidence": "Head Evidence Score (%)", "head_weight": "Head Original Weight",
    "head_effective_weight": "Head Effective Weight", "head_weighted_contribution": "Head Winning Contribution (%)",
    "head_class_a_contribution": "Head Class A Contribution (%)", "head_class_b_contribution": "Head Class B Contribution (%)",
    "head_class_c_contribution": "Head Class C Contribution (%)", "head_rejected_contribution": "Head Rejected Contribution (%)",
    "head_observation_count": "Head Observation Count", "head_mean_confidence": "Head Mean Evidence (%)",
    "head_max_confidence": "Head Max Evidence (%)", "head_std_dev": "Head Evidence Std Dev (%)",
    "tail_observed": "Tail Observed", "tail_presence": "Tail Observation Status", "tail_grade": "Tail Top Grade",
    "tail_grade_confidence": "Tail Evidence Score (%)", "tail_weight": "Tail Original Weight",
    "tail_effective_weight": "Tail Effective Weight", "tail_weighted_contribution": "Tail Winning Contribution (%)",
    "tail_class_a_contribution": "Tail Class A Contribution (%)", "tail_class_b_contribution": "Tail Class B Contribution (%)",
    "tail_class_c_contribution": "Tail Class C Contribution (%)", "tail_rejected_contribution": "Tail Rejected Contribution (%)",
    "tail_observation_count": "Tail Observation Count", "tail_mean_confidence": "Tail Mean Evidence (%)",
    "tail_max_confidence": "Tail Max Evidence (%)", "tail_std_dev": "Tail Evidence Std Dev (%)",
    "class_a_weighted_score": "Class A Final Competing Support (%)", "class_b_weighted_score": "Class B Final Competing Support (%)",
    "class_c_weighted_score": "Class C Final Competing Support (%)", "rejected_weighted_score": "Rejected Final Competing Support (%)",
    "body_mean_hue": "Body Mean Hue (deg)", "body_median_hue": "Body Median Hue (deg)",
    "body_mean_saturation": "Body Mean Saturation (%)", "body_mean_value": "Body Mean Value (%)", "body_yellow_ratio": "Body Yellow Proxy (%)",
    "head_mean_hue": "Head Mean Hue (deg)", "head_median_hue": "Head Median Hue (deg)",
    "head_mean_saturation": "Head Mean Saturation (%)", "head_mean_value": "Head Mean Value (%)", "head_yellow_ratio": "Head Yellow Proxy (%)",
    "tail_mean_hue": "Tail Mean Hue (deg)", "tail_median_hue": "Tail Median Hue (deg)",
    "tail_mean_saturation": "Tail Mean Saturation (%)", "tail_mean_value": "Tail Mean Value (%)", "tail_yellow_ratio": "Tail Yellow Proxy (%)",
    "whole_fish_mean_hue": "Whole Fish Mean Hue (deg)", "whole_fish_median_hue": "Whole Fish Median Hue (deg)",
    "whole_fish_mean_saturation": "Whole Fish Mean Saturation (%)", "whole_fish_mean_value": "Whole Fish Mean Value (%)", "whole_fish_yellow_ratio": "Whole Fish Yellow Proxy (%)",
    "supporting_image_measurements": "Supporting Image Measurements (not used for final grade)",
    "surface_damage_status": "Surface Damage Status (supporting evidence)",
    "surface_damage_severity": "Surface Damage Severity (supporting evidence)",
    "surface_damage_confidence": "Surface Damage Confidence (%)",
    "surface_damage_length_px": "Surface Damage Estimated Length (px)",
    "surface_damage_locations": "Surface Damage Locations (JSON)",
    "surface_damage_mask_source": "Surface Damage Mask Source",
    "detected_regions": "Raw Model 2 Detected Regions", "model2_classes": "Raw Model 2 Classes",
    "adjustment_applied": "Adjustment Applied", "adjustment_reason": "Adjustment Reason",
    "override_applied": "Rejected Override Applied", "override_reason": "Rejected Override Reason",
    "model1_version": "Model 1 Checkpoint", "model1_hash": "Model 1 SHA256 (short)",
    "model2_version": "Model 2 Checkpoint", "model2_hash": "Model 2 SHA256 (short)",
    "grading_config_version": "Grading Config Version", "detection_threshold": "Model 1 Detector Threshold",
    "model2_detector_threshold": "Model 2 Detector Threshold", "part_evidence_threshold": "Part Evidence Threshold",
    "quality_threshold": "Legacy Model 2 Detector Threshold", "final_verdict_threshold": "Final Verdict Threshold",
    "minimum_coverage_setting": "Minimum Coverage Setting", "minimum_grade_margin_setting": "Minimum Grade Margin",
    "grading_mode": "Grading Mode", "quality_inference_mode": "Model 2 Inference Mode", "roi_padding": "Model 2 ROI Padding (px)",
    "tracker_backend": "Tracker Backend", "camera_settings_session_reference": "Camera Settings Session Reference",
    "final_explanation": "Calculation / Explanation", "processing_time": "Processing Time (ms)",
    "decision_latency_ms": "First Detection to Count-line Decision (ms)",
    "decision_deadline_seconds": "Configured Decision Deadline (s)",
    "decision_deadline_status": "Decision Deadline Status",
    "decision_timing_scope": "Decision Timing Scope",
    # Retain every aggregated Model 2 region/grade support value so a CSV/XLSX
    # export can later be replayed with different weights or acceptance rules.
    # These are evidence/support scores, not calibrated class probabilities.
    "body_presence_confidence": "Body Presence Evidence (%)",
    "body_class_a_evidence": "Body Class A Evidence (%)", "body_class_b_evidence": "Body Class B Evidence (%)",
    "body_class_c_evidence": "Body Class C Evidence (%)", "body_rejected_evidence": "Body Rejected Evidence (%)",
    "head_presence_confidence": "Head Presence Evidence (%)",
    "head_class_a_evidence": "Head Class A Evidence (%)", "head_class_b_evidence": "Head Class B Evidence (%)",
    "head_class_c_evidence": "Head Class C Evidence (%)", "head_rejected_evidence": "Head Rejected Evidence (%)",
    "tail_presence_confidence": "Tail Presence Evidence (%)",
    "tail_class_a_evidence": "Tail Class A Evidence (%)", "tail_class_b_evidence": "Tail Class B Evidence (%)",
    "tail_class_c_evidence": "Tail Class C Evidence (%)", "tail_rejected_evidence": "Tail Rejected Evidence (%)",
    "model2_available": "Model 2 Available", "session_id": "Session ID",
    "physical_id": "Persistent Track ID", "fish_number": "Operator Fish Number",
    "model1_sha256": "Model 1 SHA-256", "model2_sha256": "Model 2 SHA-256",
    "execution_identity": "Recorded Models, Tracker and Policy",
    "policy_hash": "Recorded Policy SHA-256", "inspection_audit": "Decision Audit JSON",
    "weighting_method": "Weighting Method", "tail_evaluation_status": "Tail Evaluation Status",
    "whole_fish_bbox_width_px": "Whole-fish Bounding-box Width (px)",
    "whole_fish_bbox_height_px": "Whole-fish Bounding-box Height (px)",
    "body_bbox_width_px": "Body Bounding-box Width (px)",
    "body_bbox_height_px": "Body Bounding-box Height (px)",
    "relative_body_width_proxy": "Relative Body Width (bounding-box proxy)",
    "body_width_initial_proxy": "Initial Relative Body Width Proxy",
    "body_width_measurement_method": "Body Width Measurement Method",
    "body_width_orientation": "Body Width Orientation",
    "body_width_reliability": "Body Width Measurement Reliability",
    "body_width_reliability_reasons": "Body Width Reliability Reasons",
    "body_width_normal_reference_range": "Body Width Normal Reference Range",
    "body_width_abnormality": "Body Width Abnormality",
    "body_width_score_status": "Body Width Score Status",
    "body_width_class_c_points": "Body Width Class C Supporting Points (0-10)",
    "body_width_class_c_points_display": "Body Width Class C Points / Calibration Status",
    "body_width_scoring_enabled": "Body Width Scoring Enabled",
    "body_width_score_contributed": "Body Width Score Contributed to Final Grade",
    "body_width_applied_body_score_shift": "Body Width Applied Body Score Shift",
    "body_width_contribution_reason": "Body Width Contribution Reason",
    "body_width_threshold_configuration": "Body Width Threshold Configuration (JSON)",
    "body_width_analysis": "Body Width Analysis (JSON; bounding-box proxy)",
    "fish_length_px": "Measured Fish Length (px)",
    "max_body_width_px": "Maximum Body Width (px)",
    "relative_fish_body_width_ratio": "Relative Body Width Ratio (segmentation)",
    "fish_geometry_status": "Fish Geometry Measurement Status",
    "fish_geometry_reliability": "Fish Geometry Measurement Reliability",
    "fish_geometry_reasons": "Fish Geometry Reliability Reasons",
    "fish_geometry_method": "Fish Geometry Measurement Method",
    "fish_geometry_orientation_degrees": "Fish Geometry Orientation (degrees)",
    "fish_geometry_measurement_validated": "Fish Geometry Anatomical Validation",
    "fish_geometry_used_for_grading": "Fish Geometry Used for Grading",
    "fish_length_cm": "Physical Fish Length (cm; calibrated)",
    "max_body_width_cm": "Physical Maximum Body Width (cm; calibrated)",
    "physical_calibration_status": "Physical Calibration Status",
    "physical_calibration": "Physical Calibration (JSON)",
    "fish_geometry_analysis": "Fish Geometry Analysis (JSON)",
    "body_width_measurement_status": "Body Width Measurement Status",
    "body_width_calibration_status": "Body Width Calibration Status",
    "body_width_measurement_available": "Body Width Dimensions Available",
    "body_width_reliable_for_scoring": "Body Width Reliable for Scoring",
    "body_width_score_applied": "Width Score Applied to Classification Evidence",
    "body_width_scoring_method": "Width Scoring Method",
    "body_width_applied_geometric_score_shift": "Width Applied Geometric Support Shift (fraction)",
    "body_width_relative_proxy_source": "Relative Body Width Proxy Measurement Source",
    "body_width_configuration_source": "Body Width Configuration Provenance",
    "body_width_roi_proxy": "Relative Body Width from Existing Pixel ROIs (diagnostic proxy)",
    "body_width_detector_proxy": "Relative Body Width from Detector Boxes (diagnostic proxy)",
    "whole_fish_roi_width_px": "Whole-fish Existing ROI Width (px)",
    "whole_fish_roi_height_px": "Whole-fish Existing ROI Height (px)",
    "body_roi_width_px": "Body Existing ROI Width (px)",
    "body_roi_height_px": "Body Existing ROI Height (px)",
    "original_weighted_grade": "Original Weighted Grade",
    "original_weighted_support": "Original Weighted Support (%)",
    "original_weighted_provisional_grade": "Original Weighted Provisional Grade",
    "original_weighted_provisional_support": "Original Weighted Provisional Support (%)",
    "original_weighted_scores": "Original Weighted Class Support (JSON; fractions)",
    "final_combined_grade": "Final Combined Grade",
    "final_combined_support": "Final Combined Support (%)",
    "final_combined_scores": "Final Combined Class Support (JSON; fractions)",
    "score_scale": "Final Support Scale (raw weighted or normalized combined)",
    "geometric_class_c_points": "Geometric Class C Support (0-10 points; not percent)",
    "geometric_applied_score_shift": "Geometric Class C Applied Support Shift (fraction)",
    "width_changed_classification": "Width Changed Classification",
    "geometric_support": "Geometric Support Calculation (JSON)",
    "grading_configuration": "Per-fish Grading Configuration (JSON)",
    "part_detections": "Original Model 2 Part Detections (JSON)",
    "whole_fish_bbox": "Original Whole-fish Bounding Box (JSON)",
    "inspection_source": "Inspection Source and Frame (JSON)",
    "inspection_source_type": "Inspection Source Type",
    "source_frame_width_px": "Source Frame Width (px)",
    "source_frame_height_px": "Source Frame Height (px)",
    "complete_analysis": "Complete Fish Analysis (JSON)",
    "complete_fish_event": "Complete Structured Fish Event (JSON)",
}
for _grade, _prefix in (("Class A", "class_a"), ("Class B", "class_b"), ("Class C", "class_c"), ("Rejected", "rejected")):
    EXPORT_FIELDS[f"{_prefix}_original_weighted_score"] = f"{_grade} Original Weighted Support (%)"
    EXPORT_FIELDS[f"{_prefix}_final_combined_score"] = f"{_grade} Final Combined Support (%)"
for _region in ("body", "head", "tail", "whole_fish"):
    for _metric, _label in (("brown_ratio", "Brown Proxy"), ("dark_area_ratio", "Dark-area Proxy"),
                            ("discoloration_ratio", "Discoloration Proxy"), ("highlight_ratio", "Highlight Proxy"),
                            ("median_saturation", "Median Saturation"), ("median_value", "Median HSV Value")):
        EXPORT_FIELDS[f"{_region}_{_metric}"] = f"{_region.replace('_', ' ').title()} {_label} (%) (diagnostic only; rectangular ROI)"
    EXPORT_FIELDS.setdefault(f"{_region}_bbox_width_px", f"{_region.replace('_', ' ').title()} Bounding-box Width (px)")
    EXPORT_FIELDS.setdefault(f"{_region}_bbox_height_px", f"{_region.replace('_', ' ').title()} Bounding-box Height (px)")
    EXPORT_FIELDS[f"{_region}_measurement_rois"] = f"{_region.replace('_', ' ').title()} Measured ROIs and Frames (JSON)"
    EXPORT_FIELDS[f"{_region}_measurement_status"] = f"{_region.replace('_', ' ').title()} Image Measurement Status"
# These columns describe detector rectangles, not segmented fish or grading
# inputs. Keep the API field keys stable while making standalone CSV/XLSX
# headers carry the limitation even when other columns are omitted.
for _region in ("body", "head", "tail", "whole_fish"):
    for _metric in ("mean_hue", "median_hue", "mean_saturation", "mean_value", "yellow_ratio"):
        _field = f"{_region}_{_metric}"
        EXPORT_FIELDS[_field] += " (diagnostic only; rectangular ROI)"
# Append diagnostics so established columns keep their order and values.
EXPORT_FIELDS.update({
    "surface_damage_evidence_state": "Structural Damage Evidence State",
    "surface_damage_validation_status": "Structural Damage Validation Status",
    "surface_damage_confidence_kind": "Structural Damage Confidence Interpretation",
    "surface_damage_reason": "Structural Damage Evidence Explanation",
    "surface_damage_analysis": "Complete Structural Damage Evidence (JSON)",
    "texture_status": "Texture Analysis Status (diagnostic only)",
    "texture_missing_value_reason": "Texture Unavailability Explanation",
    "texture_analysis": "Complete Texture Evidence (JSON)",
    "fish_mask_analysis": "Foreground Segmentation Evidence (JSON)",
    "mask_context_analysis": "Frame Mask Reuse Diagnostics (JSON)",
    "inspection_performance": "Inspection Stage Performance (JSON)",
    "inspection_compute_report": "Inspection Compute Configuration (JSON)",
    "surface_damage_extent_px": "Structural Discontinuity Support Extent (px)",
    "surface_damage_length_method": "Structural Damage Length Interpretation",
    "surface_damage_coordinate_space": "Structural Damage Location Coordinate Space",
})
# Append-only diagnostics: historical field names/order and numeric grade
# columns above remain unchanged.
EXPORT_FIELDS.update({
    "estimated_fish_length_px": "Estimated Fish Length (px; sampled mask)",
    "estimated_max_body_width_px": "Estimated Maximum Body Width (px; sampled mask)",
    "estimated_relative_width_ratio": "Estimated Relative Width Ratio (sampled mask)",
    "fish_geometry_sampling": "Geometry Mask Sampling and Uncertainty (JSON)",
    "frame_stage_performance": "Shared Frame Stage Performance (JSON)",
    "inspection_gpu_memory": "Recorded Process GPU Memory (JSON)",
    "fish_performance_scope": "Fish Performance Timing Scope",
    "frame_performance_scope": "Shared Frame Performance Timing Scope",
    "fish_color_processing_ms": "Fish Color Extraction (ms)",
    "fish_texture_processing_ms": "Fish Texture Extraction (ms)",
    "fish_grading_policy_ms": "Fish Grading Policy Excluding Features (ms)",
    "fish_structural_damage_ms": "Fish Structural Damage Analysis (ms)",
    "frame_annotation_rendering_ms": "Shared Frame Annotation Rendering (ms)",
    "frame_segmentation_processing_ms": "Shared Frame Segmentation Pipeline (ms)",
    "frame_foreground_grabcut_ms": "Shared Frame GrabCut (ms; CPU)",
    "frame_mask_preprocessing_ms": "Shared Frame Mask Preprocessing (ms)",
    "frame_mask_cache_lookup_ms": "Shared Frame Mask Cache Lookup (ms)",
    "frame_wall_time_ms": "Recorded Frame-Scope Wall Time (ms; do not sum across fish)",
})
EXPORT_FIELDS.update({
    "segmentation_backend": "Fish Segmentation Backend",
    "segmentation_status": "Fish Candidate Mask Status",
    "segmentation_ownership_status": "Fish Candidate Ownership Checks",
    "segmentation_validation_status": "Fish Candidate Validation Status",
    "segmentation_mask_score": "Segmentation Model Mask Score (not ownership confidence)",
    "segmentation_reasons": "Fish Candidate Reliability Explanation",
    "segmentation_checkpoint_sha256": "Segmentation Checkpoint SHA-256",
    "segmentation_frame_id": "Segmentation Original Frame ID",
    "segmentation_embedding_ms": "Shared Image Embedding (ms; do not sum across fish)",
    "segmentation_prompt_ms": "Fish Candidate Mask Decoding (ms)",
    "segmentation_used_for_grading": "Experimental Mask Used for Grading",
    "segmentation_shadow_association": "Experimental Shadow Ownership (JSON; not applied)",
    "segmentation_candidate_evidence": "Fish Candidate Segmentation Evidence (JSON; previews omitted)",
})
EXPORT_FIELDS.update({
    "representative_body_width_px": "Representative Central Body Width (px)",
    "profile_height_to_width_ratio": "Anatomical Centerline Length / Body Width",
    "profile_width_to_length_ratio": "Anatomical Body Width / Centerline Length",
    "estimated_profile_height_to_width_ratio": "Estimated Centerline Length / Body Width",
    "estimated_profile_width_to_length_ratio": "Estimated Body Width / Centerline Length",
    "hsv_foreground_only": "HSV Uses Fish-Only Pixels", "hsv_mask_scope": "HSV Mask Scope",
    "color_support_shift": "Reviewed Color Support Shift", "color_support_reason": "Color Contribution Reason",
    "damage_mask_support": "Crack Mask Support Status",
    "development_feature_mode": "Feature Grading Mode",
    "development_feature_shift": "Provisional Feature Support Shift",
    "development_feature_reason": "Provisional Feature Contribution Reason",
    "development_feature_evidence": "Provisional Feature Contributions (JSON)",
    "overall_support_policy": "Overall Evidence Policy",
    "decision_method": "Grading method",
    "recommended_grade": "Low-confidence recommendation (review only)",
    "recommendation_reason": "Reason for recommendation",
    "decision_audit": "Recorded decision evidence and diagnostic normalization (JSON)",
    "grading_trace": "Model 2, assisted and final decisions (JSON)",
    "overall_configured_weights": "Overall Configured Weights (JSON)",
    "overall_effective_weights": "Overall Effective Weights (JSON)",
    "overall_mixture_applied": "Overall Weighted Mixture Applied",
    "overall_applied_weights": "Overall Applied Decision Weights (JSON)",
    "overall_evidence_mode": "Supporting Evidence Mode",
    "overall_actual_contributions": "Overall Actual Weighted Contributions (JSON)",
    "overall_feature_evidence": "Overall Weighted Feature Evidence (JSON)",
    "overall_feature_reason": "Overall Feature Decision Reason",
    "whole_fish_max_width_px": "Whole-fish Oriented Maximum Width (px)",
    "whole_fish_length_to_width_ratio": "Whole-fish Oriented Length-to-Width Ratio",
    "body_profile_length_px": "Body Profile Longitudinal Length (px)",
    "body_width_to_length_ratio": "Body Width-to-Body-Length Ratio",
    "body_width_profile_cv": "Body Transverse Width Profile CV",
    "body_region_validated": "Body Region Independently Validated",
    "geometry_ownership_validated": "Geometry Ownership Independently Validated",
    "anatomical_measurement_units": "Anatomical Measurement Units (JSON)",
    "anatomical_geometry_estimates": "Unvalidated Anatomical Geometry Estimates (JSON)",
    "width_reference_metric": "Width Calibration Reference Metric",
    "width_reference_sample_count": "Width Reviewed Reference Sample Count",
    "structural_severity": "Reviewed Structural Severity",
    "structural_severity_validated": "Structural Severity Independently Validated",
    "structural_calibration_status": "Structural Grading Calibration Status",
    "structural_score_shift": "Applied Structural Support Shift (fraction)",
    "structural_used_for_grading": "Validated Structural Evidence Used for Grading",
    "structural_contribution_reason": "Structural Contribution Explanation",
    "class_a_eligibility_restricted": "Class A Eligibility Restricted by Validated Rule",
    "class_a_eligibility_rule": "Class A Eligibility Rule and Provenance (JSON)",
    "structural_changed_classification": "Structural Evidence Changed Classification",
    "feature_fusion_original_grade": "Feature Fusion Original Anatomical Grade",
    "feature_fusion_final_grade": "Feature Fusion Final Eligible Grade",
    "feature_fusion": "Geometry and Structural Feature Fusion (JSON)",
    "decision_fusion_mode": "Decision Fusion Mode",
    "model2_only_prediction": "Model 2-only Prediction",
    "feature_only_prediction": "Feature-only Supporting Prediction",
    "final_fused_prediction": "Final Fused Prediction",
    "evidence_agreement_score": "Evidence Agreement Score (fraction)",
    "model_feature_disagreement": "Model-to-feature Disagreement (fraction)",
    "fusion_decision_state": "Decision Fusion State",
    "fusion_decision_confidence": "Fusion Decision Confidence (support, not accuracy)",
    "fusion_review_required": "Fusion Human Review Required",
    "fusion_disagreement_reasons": "Exact Fusion Disagreement Reasons (JSON)",
    "fusion_configured_weights": "Fusion Configured Weights (JSON)",
    "fusion_effective_weights": "Fusion Effective Weights (JSON)",
    "fusion_feature_reliability": "Fusion Per-feature Reliability (JSON)",
    "fusion_class_support": "Fusion Per-class Combined Support (JSON)",
    "fusion_source_contributions": "Fusion Per-source Class Contributions (JSON)",
    "fusion_feature_class_deltas": "Fusion Per-feature Class Support Changes (JSON)",
    "fusion_resolved_score_reasons": "Fusion Resolved Model 2 Score Reasons (JSON)",
    "fusion_model2_leading_grades": "Fusion Model 2 Calibrated Leading Grades (JSON)",
    "fusion_feature_leading_grades": "Fusion Feature-only Leading Grades (JSON)",
    "fusion_combined_leading_grades": "Fusion Combined Leading Grades (JSON)",
    "fusion_tie_resolving_features": "Fusion Features Distinguishing Tied Model 2 Grades (JSON)",
})
EXPORT_FIELDS.update({field: field for field in SURFACE_FIELDS})
EXPORT_FIELDS.update({
    "anatomical_verification_status": "Head / Body Anatomical Verification Status",
    "anatomical_secondary_activated": "Secondary Anatomical Verification Activated",
    "anatomical_automatic_rejection": "Anatomy Automatic Rejection Applied",
    "anatomical_missing_regions": "Confirmed Missing Anatomical Parts",
    "anatomical_rejection_reason": "Anatomical Automatic Rejection Reason",
    "anatomical_verification_reason": "Anatomical Verification Explanation",
    "anatomical_verification": "Complete Anatomical Verification (JSON)",
    "anatomical_fish_id": "Anatomical Verification Fish ID",
    "anatomical_frame_id": "Anatomical Verification Frame ID",
    "anatomical_review_reason": "Anatomical Review Reason",
    "anatomical_uncertainty_causes": "Anatomical Uncertainty Causes",
    "anatomical_geometry_caveat": "Anatomical Geometry Evidence Limitation",
    "needs_review_reason": "Reason for NEEDS REVIEW",
    "model2_tail_detected": "Model 2 Tail Detected (optional)",
    "model2_tail_detection_status": "Model 2 Tail Detection Status (optional)",
    "model2_tail_detection_confidence": "Model 2 Tail Detection Confidence (%) (optional)",
})
for _region in ("head", "body"):
    _label = _region.title()
    EXPORT_FIELDS.update({
        f"model2_{_region}_detected": f"Model 2 {_label} Detected",
        f"model2_{_region}_detection_status": f"Model 2 {_label} Detection Status",
        f"model2_{_region}_detection_confidence": f"Model 2 {_label} Detection Confidence (%)",
        f"{_region}_anatomical_state": f"{_label} Anatomical State",
        f"{_region}_anatomical_source": f"{_label} Anatomical Verification Source",
        f"{_region}_anatomical_confidence": f"{_label} Anatomical Verification Confidence (%)",
        f"{_region}_anatomical_reason": f"{_label} Anatomical Verification Explanation",
        f"{_region}_anatomical_evidence_summary": f"{_label} Recorded Anatomical Supporting Evidence",
        f"{_region}_anatomical_evidence": f"{_label} Recorded Anatomical Supporting Evidence (JSON)",
    })
EXPORT_FIELDS.update({
    "anatomical_length_px": "Anatomical Length (px; MobileSAM)",
    "anatomical_max_body_width_px": "Maximum Body Width (px; MobileSAM)",
    "anatomical_width_to_length_ratio": "Width-to-Length Ratio (MobileSAM)",
    "head_to_body_size_ratio": "Head-to-Body Size Ratio (MobileSAM)",
    "anatomical_orientation_degrees": "Anatomical Orientation (degrees)",
    "head_integrity_classification": "Head Integrity Classification",
    "head_integrity_grade_effect": "Head Integrity Grade Effect",
    "head_integrity_evidence": "Head Integrity Evidence",
    "head_integrity_mask_eligible": "Head Integrity Mask Eligible",
    "head_integrity_orientation_degrees": "Head Integrity Orientation (degrees)",
    "head_integrity_cut_end": "Head Integrity Severed-End Evidence",
    "head_integrity_cut_character": "Head Integrity Cut Character",
    "head_integrity_geometry_decision": "Head Integrity Geometry Decision",
    "head_integrity_representative_body_width_px": "Head Integrity Representative Body Width (px)",
    "head_integrity_end_width_ratios": "Head Integrity Near-End Width Ratios",
    "head_integrity_cut_discontinuity": "Head Integrity Cut Discontinuity",
    "head_integrity_cut_persistence": "Head Integrity Cut Slope Persistence",
    "head_integrity_cut_asymmetry": "Head Integrity Cut Asymmetry",
    "head_integrity_orientation_reliable": "Head Integrity Orientation Reliable",
    "head_integrity_width_profile": "Head Integrity Width Profile (JSON)",
    "head_integrity_posterior_source": "Head Integrity Posterior-End Source",
    "head_integrity_ownership_reliable": "Head Integrity Ownership Reliability",
    "head_integrity_withheld_reasons": "Head Integrity Withheld Rejection Reasons",
    "head_integrity": "Head Integrity Assessment (JSON)",
    "anatomical_measurements": "Anatomical Measurements (JSON)",
})
EXPORT_FIELDS.update(FEATURE_EXPORT_FIELDS)
EXPORT_FIELDS.update({
    "anatomical_association_diagnostics": "Anatomical Association Diagnostics (JSON)",
    "anatomical_part_decisions": "Anatomical Part Decisions and Candidate Scores (JSON)",
    "anatomical_inference_provenance": "Anatomical Inference and Clipping Provenance (JSON)",
    "model2_raw_detection_diagnostics": "Raw Model 2 Detection Diagnostics (JSON)",
})
EXPORT_FIELDS.update({
    "inspection_evidence": "Authoritative inspection evidence (JSON)",
    "feature_utilization": "Calculated / partial / eligible / applied features (JSON)",
    "visible_measurement_scope": "Visible measurement scope",
    "visible_fish_length_px": "Visible fish length (px)",
    "visible_body_length_px": "Visible Body length (px)",
    "visible_max_body_width_px": "Maximum visible Body width (px)",
    "visible_hw_ratio": "Visible H/W ratio",
    "visible_wh_ratio": "Visible W/H ratio",
    "suspected_damage_coverage": "Suspected structural damage coverage (%)",
})
EXPORT_FIELDS.update({
    "provisional_grade": "Provisional Grade",
    "provisional_score": "Provisional Score (0-1)",
    "provisional_support_percent": "Provisional Weighted Grade Support (%)",
    "provisional_display": "Provisional Display",
    "primary_withholding_code": "Primary Withholding Code",
    "primary_withholding_reason": "Primary Withholding Reason",
    "additional_blocking_reasons": "Additional Blocking Reasons",
})
DEFAULT_EXPORT_FIELDS = tuple(EXPORT_FIELDS)


def parse_timestamp(value: object) -> datetime | None:
    try:
        return datetime.fromisoformat(str(value))
    except (TypeError, ValueError):
        return None


def _number(value: object, *, scale: float = 1.0) -> float | str:
    try:
        number = float(value) * scale
    except (TypeError, ValueError):
        return ""
    return round(number, 4) if number == number and abs(number) != float("inf") else ""


def _cut_end(integrity: Mapping[str, object]) -> dict | None:
    ends = integrity.get("end_geometry")
    axis = integrity.get("cut_end_axis")
    if not isinstance(ends, list):
        return None
    for item in ends:
        if isinstance(item, dict) and item.get("axis") == axis and item.get("role") == "severed":
            return item
    return None


def _end_metric(integrity: Mapping[str, object], key: str) -> float | str:
    end = _cut_end(integrity)
    if end is None or end.get(key) is None:
        return ""
    return _number(end.get(key))


def _end_width_ratios(integrity: Mapping[str, object]) -> str:
    ends = integrity.get("end_geometry")
    if not isinstance(ends, list):
        return ""
    parts: list[str] = []
    for item in ends:
        if not isinstance(item, dict):
            continue
        ratios = item.get("near_end_width_ratios")
        if not isinstance(ratios, dict):
            continue
        rendered = ", ".join(f"{name}={value}" for name, value in ratios.items())
        parts.append(f"{item.get('axis')}: {rendered}")
    return "; ".join(parts)


def _part_values(event: Mapping[str, object], key: str) -> str:
    parts = event.get("parts")
    if not isinstance(parts, list):
        return ""
    return ", ".join(sorted({str(part.get(key, "")) for part in parts if isinstance(part, dict) and part.get(key)}))


def _analysis(event: Mapping[str, object]) -> dict[str, object]:
    value = event.get("analysis")
    return dict(value) if isinstance(value, dict) else {}


def _part_analysis(analysis: Mapping[str, object], region: str) -> dict[str, object]:
    parts = analysis.get("part_results")
    value = parts.get(region) if isinstance(parts, dict) else None
    return dict(value) if isinstance(value, dict) else {}


def _color_analysis(analysis: Mapping[str, object], region: str) -> dict[str, object]:
    colors = analysis.get("color")
    value = colors.get(region) if isinstance(colors, dict) else None
    return dict(value) if isinstance(value, dict) else {}


def _top_statistics(part: Mapping[str, object]) -> dict[str, object]:
    temporal = part.get("temporal_statistics")
    if not isinstance(temporal, dict):
        return {}
    top = temporal.get("top_grade_statistics")
    return dict(top) if isinstance(top, dict) else {}


def _traceability(analysis: Mapping[str, object]) -> dict[str, object]:
    trace = analysis.get("traceability")
    return dict(trace) if isinstance(trace, dict) else {}


def _json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False) if isinstance(value, (dict, list, tuple)) else ""


def _anatomical_support_summary(records: list) -> str:
    labels = (("review_id", "Review"), ("reviewer", "reviewer"), ("source", "type"),
              ("source_id", "source"), ("fish_id", "Fish"), ("frame_id", "frame"))
    return " | ".join("; ".join(f"{label}: {record[key]}" for key, label in labels
                                if record.get(key) is not None and record[key] != "")
                      for record in records if isinstance(record, Mapping))


def _box_dimensions(value: object) -> tuple[object, object]:
    if not isinstance(value, (list, tuple)) or len(value) != 4:
        return None, None
    try:
        width, height = float(value[2]) - float(value[0]), float(value[3]) - float(value[1])
    except (TypeError, ValueError):
        return None, None
    return (width, height) if width > 0 and height > 0 else (None, None)


def _export_events(
    events: Iterable[dict[str, object]], *, source_metadata: Mapping[str, object] | None = None,
) -> list[dict[str, object]]:
    """Repair legacy measurement payloads at the structured export boundary.

    Keep the complete batch for geometric ownership/overlap checks. A saved
    width result is authoritative, including deliberately unavailable values;
    historical rows without image geometry are not assigned new measurements.
    """
    from src.inference.inspection_results import normalize_inspection_results, resolve_inspection_timestamp
    from src.inference.body_width import BodyWidthConfig

    values = list(events)
    candidates = []
    for event in values:
        analysis = _analysis(event)
        supporting = analysis.get("supporting_image_measurements")
        regions = supporting.get("regions") if isinstance(supporting, Mapping) else None
        has_geometry = _box_dimensions(event.get("bbox"))[0] is not None or isinstance(regions, Mapping) and bool(regions)
        width = analysis.get("body_width") if isinstance(analysis.get("body_width"), Mapping) else {}
        geometry = analysis.get("geometric_support")
        missing_stage = not isinstance(geometry, Mapping) or "original_grade" not in geometry or "final_grade" not in geometry
        recover_stage = False
        if missing_stage and width.get("threshold_configuration") and isinstance(analysis.get("weighted_scores"), Mapping):
            try:
                BodyWidthConfig.from_mapping(width["threshold_configuration"])
                recover_stage = True
            except (TypeError, ValueError):
                # Opaque historical configurations do not establish an
                # original pre-fusion decision; preserve their unknown fields.
                pass
        candidates.append((not width or not width.get("threshold_configuration") or recover_stage) and has_geometry)
    repaired = normalize_inspection_results(values, source_metadata=source_metadata) if any(candidates) else values
    result = []
    for original, normalized, candidate in zip(values, repaired, candidates):
        event = normalized if candidate else original
        if not event.get("timestamp"):
            timestamp = resolve_inspection_timestamp(event, source_metadata)
            if timestamp:
                event = {**event, "timestamp": timestamp}
        result.append(event)
    return result


def inspection_row(
    event: dict[str, object], *, source_metadata: Mapping[str, object] | None = None,
    _normalized: bool = False,
) -> dict[str, object]:
    """Map one completed fish to numeric, reconstructable export values."""

    if not _normalized:
        event = _export_events([event], source_metadata=source_metadata)[0]
    analysis = _analysis(event)
    grade_provenance = grade_sources(event)
    geometry = analysis.get("geometric_support") if isinstance(analysis.get("geometric_support"), dict) else {}
    fusion = analysis.get("feature_fusion") if isinstance(analysis.get("feature_fusion"), dict) else {}
    final_grade = grade_provenance["original_ai_grade"]
    final_fusion = (fusion.get("schema_version") == "feature_fusion_v1" and fusion.get("final_grade") == final_grade
                    and grade_provenance["verdict_source"] != MODEL1_DIRECT_REJECTION)
    weighted = analysis.get("weighted_scores") if isinstance(analysis.get("weighted_scores"), dict) else {}
    best_grade = geometry.get("original_provisional_grade", analysis.get("best_evidence_class", analysis.get("provisional_grade")))
    best_score = geometry.get("original_provisional_support", analysis.get("best_evidence_score", analysis.get("provisional_score")))
    final_score = fusion.get("final_support") if final_fusion else analysis.get("final_score")
    provisional = provisional_evidence(event, final_grade)
    if final_grade == "Ungraded":
        final_score = None
    reason_codes = analysis.get("reason_codes")
    if isinstance(reason_codes, (list, tuple)):
        reason_codes_text = ", ".join(str(code) for code in reason_codes if code)
    else:
        reason_codes_text = str(analysis.get("verdict_reason_code") or "")
    model1 = analysis.get("model1_detection") if isinstance(analysis.get("model1_detection"), dict) else {}
    detection_confidence = model1.get("confidence")
    if detection_confidence is None:
        detection_confidence = event.get("final_confidence")
    model2_available = analysis.get("model2_available")
    trace = _traceability(analysis)
    temporal_stability = analysis.get("temporal_stability") if isinstance(analysis.get("temporal_stability"), dict) else {}
    track_stability = analysis.get("track_stability") if isinstance(analysis.get("track_stability"), dict) else {}
    frame_quality = analysis.get("frame_quality") if isinstance(analysis.get("frame_quality"), dict) else {}
    latest_quality = frame_quality.get("latest") if isinstance(frame_quality.get("latest"), dict) else {}
    best_frame = analysis.get("best_frame") if isinstance(analysis.get("best_frame"), dict) else {}
    # Match the primary native producer while retaining older observations.
    damage = (analysis.get('whole_fish_surface_damage') or {}) if analysis.get('whole_fish_feature_measurements') else analysis.get("body_surface_damage") or analysis.get("surface_damage") or {}
    supporting = analysis.get("supporting_image_measurements") if isinstance(analysis.get("supporting_image_measurements"), dict) else {}
    texture = supporting.get("texture") if isinstance(supporting.get("texture"), dict) else {}
    performance = analysis.get("performance") if isinstance(analysis.get("performance"), dict) else {}
    damage_locations = _localized_damage_locations(damage)
    provenance = damage.get("validation_provenance")
    recorded_provenance = bool(provenance.strip()) if isinstance(provenance, str) else isinstance(provenance, (Mapping, list)) and bool(provenance)
    damage_validated = (
        damage.get("status") in ("suspected", "validated")
        and bool(damage_locations)
        and damage.get("validation_status") == "validated"
        and damage.get("mask_validated_for_cracks") is True
        and recorded_provenance
    )
    damage_suspected = damage.get("status") == "suspected" and bool(damage_locations)
    conveyor_timing = analysis.get("conveyor_timing") if isinstance(analysis.get("conveyor_timing"), dict) else {}
    row: dict[str, object] = {
        "fish_id": (f"Fish #{event['fish_number']}" if event.get("fish_number") else
                    event.get("fish_label") or ("Inspection" if event.get("session_id") else
                                                f"Fish #{event.get('id', event.get('track_id', ''))}")),
        "session_id": event.get("session_id", ""),
        "physical_id": event.get("track_id", ""), "fish_number": event.get("fish_number", ""),
        "model1_sha256": (event.get("executed_session") or {}).get("model1_sha256", ""),
        "model2_sha256": (event.get("executed_session") or {}).get("model2_sha256", ""),
        "policy_hash": (event.get("executed_session") or {}).get("grading_config_hash", ""),
        "inspection_audit": json.dumps(analysis.get("inspection_audit") or {}, default=str),
        "execution_identity": json.dumps({key: (event.get("executed_session") or {}).get(key) for key in
                ("model1_path", "model2_path", "tracker_backend", "grading_config_hash")}, default=str),
        "timestamp": event.get("timestamp", ""),
        "grade": final_grade,
        # Provisional evidence has its own column and must not be reported as
        # accepted final support when the fish was left Ungraded.
        "final_weighted_score": _number(final_score, scale=100),
        "provisional_grade": provisional.get("provisional_grade") or "",
        "provisional_score": provisional.get("provisional_score") if provisional.get("provisional_grade") else "",
        "provisional_support_percent": _number(provisional.get("provisional_support_percent")),
        "provisional_display": provisional.get("provisional_display", ""),
        "primary_withholding_code": provisional.get("primary_withholding_code", ""),
        "primary_withholding_reason": provisional.get("primary_withholding_reason", ""),
        "additional_blocking_reasons": ", ".join(provisional.get("additional_blocking_reasons", [])),
        "best_evidence_class": best_grade or "",
        "best_evidence_score": _number(best_score, scale=100),
        "verdict_status": "NEEDS_REVIEW" if requires_human_review(analysis) else analysis.get("verdict_status", ""),
        "verdict_reason_code": analysis.get("verdict_reason_code", ""),
        "reason_codes": reason_codes_text,
        "verdict_reason": analysis.get("verdict_reason_text", ""),
        "second_grade": analysis.get("second_grade", ""),
        "second_support": _number(analysis.get("second_support"), scale=100),
        "grade_margin": _number(analysis.get("grade_margin"), scale=100),
        "manual_grade": event.get("manual_grade") or "",
        "original_ai_grade": grade_provenance['original_ai_grade'],
        "verdict_source": grade_provenance['verdict_source'] or "",
        "human_verified_grade": grade_provenance['human_verified_grade'] or "",
        "learning_assisted_grade": grade_provenance['learning_assisted_grade'] or "",
        "learning_bank_version": event.get("learning", {}).get("learning_assisted", {}).get("bank_version", ""),
        "learning_observation_id": event.get("learning", {}).get("observation_id", ""),
        "manual_override": "Yes" if event.get("manual_override") else "No",
        "review_timestamp": event.get("review_timestamp") or "",
        "reviewer": event.get("reviewer") or "",
        "review_source": event.get("review_source") or "",
        "detection_confidence": _number(detection_confidence, scale=100),
        "surface_damage_status": damage.get("status", ""),
        "surface_damage_severity": damage.get("severity", ""),
        "surface_damage_confidence": _number(damage.get("confidence"), scale=100),
        "surface_damage_length_px": _number(damage.get("estimated_length_px")),
        "surface_damage_locations": json.dumps(damage.get("locations", []), ensure_ascii=False, sort_keys=True),
        "surface_damage_mask_source": damage.get("mask_source", ""),
        "surface_damage_evidence_state": "Validated Damage" if damage_validated else "Suspected Damage" if damage_suspected else "No reliable evidence",
        "surface_damage_validation_status": "validated" if damage_validated else "unvalidated",
        "surface_damage_confidence_kind": damage.get("confidence_kind") or "Unvalidated heuristic; not a damage probability",
        "surface_damage_reason": damage.get("reason") or "Structural damage evidence was not recorded for this observation.",
        "surface_damage_analysis": _json(damage) if damage else "",
        "texture_status": texture.get("status") or "unavailable",
        "texture_missing_value_reason": texture.get("missing_value_reason") or ("" if texture.get("status") == "measured" else "Texture analysis was not recorded for this observation"),
        "texture_analysis": _json(texture) if texture else "",
        "fish_mask_analysis": _json(analysis.get("fish_mask")) if isinstance(analysis.get("fish_mask"), dict) else "",
        "mask_context_analysis": _json(analysis.get("mask_context")) if isinstance(analysis.get("mask_context"), dict) else "",
        "inspection_performance": _json(performance) if performance else "",
        "inspection_compute_report": _json(performance.get("compute_report")) if isinstance(performance.get("compute_report"), dict) else "",
        "surface_damage_extent_px": _number(damage.get("estimated_length_px")) if damage_validated or damage_suspected else "",
        "surface_damage_length_method": damage.get("length_method") or "Unvalidated image extent",
        "surface_damage_coordinate_space": damage.get("coordinate_space") or "Unavailable: coordinate provenance not recorded",
        "grade_confidence": "" if final_grade == "Ungraded" else _number(event.get("quality_confidence"), scale=100),
        "observed_region_count": len(analysis.get("observed_regions", ())) if isinstance(analysis.get("observed_regions"), list) else "",
        "observed_regions": ", ".join(str(region) for region in analysis.get("observed_regions", ()) if region),
        "original_weight_coverage": _number(analysis.get("original_weight_coverage"), scale=100),
        "evidence_completeness": analysis.get("evidence_completeness", ""),
        "model2_observation_count": analysis.get("observation_count", ""),
        "model2_candidate_grading_frames": analysis.get("candidate_frame_count", temporal_stability.get("candidate_frame_count", "")),
        "model2_inference_interval_frames": trace.get("model2_inference_interval_frames", ""),
        "track_lifetime_detection_frames": track_stability.get("track_lifetime_detection_frames", track_stability.get("number_of_frames", "")),
        "model2_available": "Yes" if model2_available is True else "No" if model2_available is False else "",
        "sharpness_score": _number(latest_quality.get("sharpness_score") if isinstance(latest_quality, dict) else None),
        "best_frame_score": _number(best_frame.get("best_frame_score") if isinstance(best_frame, dict) else None),
        "best_frame_id": best_frame.get("best_frame_id", "") if isinstance(best_frame, dict) else "",
        "best_crop_path": best_frame.get("best_crop_path", "") if isinstance(best_frame, dict) else "",
        "class_a_weighted_score": _number(weighted.get("Class A") if isinstance(weighted, dict) else None, scale=100),
        "class_b_weighted_score": _number(weighted.get("Class B") if isinstance(weighted, dict) else None, scale=100),
        "class_c_weighted_score": _number(weighted.get("Class C") if isinstance(weighted, dict) else None, scale=100),
        "rejected_weighted_score": _number(weighted.get("Rejected") if isinstance(weighted, dict) else None, scale=100),
        "detected_regions": _part_values(event, "region"),
        "model2_classes": _part_values(event, "source_class_name"),
        "adjustment_applied": "Yes" if analysis.get("adjustments") else "No",
        "adjustment_reason": "; ".join(str(item.get("reason", "")) for item in analysis.get("adjustments", ()) if isinstance(item, dict)),
        "override_applied": "Yes" if isinstance(analysis.get("override"), dict) and analysis["override"].get("applied") else "No",
        "override_reason": analysis.get("override", {}).get("reason", "") if isinstance(analysis.get("override"), dict) else "",
        "model1_version": trace.get("model1_checkpoint", ""),
        "model1_hash": trace.get("model1_checkpoint_sha256", ""),
        "model2_version": trace.get("model2_checkpoint", ""),
        "model2_hash": trace.get("model2_checkpoint_sha256", ""),
        "grading_config_version": trace.get("grading_config_version", ""),
        "detection_threshold": _number(trace.get("detection_threshold")),
        "model2_detector_threshold": _number(trace.get("model2_detector_threshold", trace.get("quality_threshold"))),
        "part_evidence_threshold": _number(trace.get("minimum_part_evidence_threshold", trace.get("minimum_part_confidence"))),
        "quality_threshold": _number(trace.get("quality_threshold")),
        "final_verdict_threshold": _number(trace.get("final_verdict_threshold")),
        "minimum_coverage_setting": _number(trace.get("minimum_original_weight_coverage")),
        "minimum_grade_margin_setting": _number(trace.get("minimum_grade_margin")),
        "grading_mode": trace.get("grading_mode", ""),
        "weighting_method": analysis.get("weighting_method", ""),
        "tail_evaluation_status": analysis.get("tail_status", ""),
        "quality_inference_mode": trace.get("quality_inference_mode", ""),
        "roi_padding": _number(trace.get("roi_padding")),
        "tracker_backend": trace.get("tracker_backend", ""),
        "camera_settings_session_reference": event.get("session_id", ""),
        "final_explanation": " ".join(str(item) for item in analysis.get("explanation", ()) if item),
        "processing_time": event.get("processing_time_ms") if event.get("processing_time_ms") is not None else "",
        "decision_latency_ms": _number(conveyor_timing.get("first_detection_to_decision_ms")),
        "decision_deadline_seconds": _number(conveyor_timing.get("decision_deadline_seconds")),
        "decision_deadline_status": conveyor_timing.get("deadline_status") if isinstance(conveyor_timing.get("deadline_status"), str) else "",
        "decision_timing_scope": conveyor_timing.get("measurement_scope") if isinstance(conveyor_timing.get("measurement_scope"), str) else "",
        "supporting_image_measurements": json.dumps(analysis.get("supporting_image_measurements"), ensure_ascii=False, sort_keys=True, allow_nan=False) if isinstance(analysis.get("supporting_image_measurements"), dict) else "",
    }
    width = analysis.get("body_width") if isinstance(analysis.get("body_width"), dict) else {}
    width_configuration = width.get("threshold_configuration") if isinstance(width.get("threshold_configuration"), dict) else {}
    inspection_source = analysis.get("inspection_source") if isinstance(analysis.get("inspection_source"), dict) else {}
    original_scores = geometry.get("original_scores") if isinstance(geometry.get("original_scores"), dict) else {}
    final_scores = (fusion["final_scores"] if final_fusion and isinstance(fusion.get("final_scores"), dict)
                    else geometry.get("final_scores") if isinstance(geometry.get("final_scores"), dict) else weighted)
    row.update({
        "original_weighted_grade": geometry.get("original_grade", ""),
        "original_weighted_support": _number(geometry.get("original_support"), scale=100),
        "original_weighted_provisional_grade": geometry.get("original_provisional_grade", ""),
        "original_weighted_provisional_support": _number(geometry.get("original_provisional_support"), scale=100),
        "original_weighted_scores": _json(original_scores) if original_scores else "",
        "final_combined_grade": final_grade if final_fusion else geometry.get("final_grade", final_grade),
        "final_combined_support": _number(final_score if final_fusion else geometry.get("final_support", final_score), scale=100),
        "final_combined_scores": _json(final_scores),
        "score_scale": geometry.get("score_scale", "original_weighted_support" if weighted else "Unavailable"),
        "geometric_class_c_points": _number(geometry.get("class_c_points", width.get("class_c_supporting_points"))),
        "geometric_applied_score_shift": _number(geometry.get("applied_score_shift", width.get("applied_geometric_score_shift", width.get("applied_score_shift")))),
        "width_changed_classification": "Yes" if geometry.get("width_changed_classification") is True else "No" if geometry.get("width_changed_classification") is False else "Unavailable",
        "geometric_support": _json(geometry) if geometry else "",
        "grading_configuration": _json(analysis.get("grading_config")),
        "part_detections": _json(event.get("parts")),
        "whole_fish_bbox": _json(event.get("bbox", width.get("whole_fish_bbox"))),
        "complete_analysis": _json(analysis),
        "complete_fish_event": _json(event),
        "inspection_source": _json(inspection_source) if inspection_source else "",
        "inspection_source_type": inspection_source.get("type", ""),
        "source_frame_width_px": _number(inspection_source.get("frame_width_px")),
        "source_frame_height_px": _number(inspection_source.get("frame_height_px")),
        "body_width_scoring_method": geometry.get("scoring_method", width_configuration.get("scoring_method", "")),
        "body_width_relative_proxy_source": width.get("relative_width_proxy_source", width.get("measurement_method", "")),
        "body_width_configuration_source": width.get("threshold_configuration_source", "Recorded" if width_configuration else "Unavailable"),
    })
    for grade, prefix in (("Class A", "class_a"), ("Class B", "class_b"), ("Class C", "class_c"), ("Rejected", "rejected")):
        row[f"{prefix}_original_weighted_score"] = _number(original_scores.get(grade), scale=100)
        row[f"{prefix}_final_combined_score"] = _number(final_scores.get(grade), scale=100)
    for field, source in (
        ("whole_fish_bbox_width_px", "whole_fish_width_px"), ("whole_fish_bbox_height_px", "whole_fish_height_px"),
        ("body_bbox_width_px", "body_width_px"), ("body_bbox_height_px", "body_height_px"),
        ("relative_body_width_proxy", "relative_width_proxy"), ("body_width_initial_proxy", "initial_relative_width_proxy"),
        ("body_width_class_c_points", "class_c_supporting_points"), ("body_width_applied_body_score_shift", "applied_body_score_shift"),
        ("body_width_applied_geometric_score_shift", "applied_geometric_score_shift"),
        ("body_width_roi_proxy", "roi_relative_width_proxy"), ("body_width_detector_proxy", "bbox_relative_width_proxy"),
        ("whole_fish_roi_width_px", "whole_fish_roi_width_px"), ("whole_fish_roi_height_px", "whole_fish_roi_height_px"),
        ("body_roi_width_px", "body_roi_width_px"), ("body_roi_height_px", "body_roi_height_px"),
    ):
        row[field] = _number(width.get(source))
    points = row["body_width_class_c_points"]
    row["body_width_class_c_points_display"] = (
        f"{points:g} / 10" if isinstance(points, (int, float)) else str(width.get("score_status") or "Unavailable")
    )
    for field, source in (
        ("body_width_measurement_method", "measurement_method"), ("body_width_orientation", "orientation"),
        ("body_width_reliability", "reliability"), ("body_width_abnormality", "width_abnormality"),
        ("body_width_score_status", "score_status"), ("body_width_contribution_reason", "contribution_reason"),
        ("body_width_measurement_status", "measurement_status"), ("body_width_calibration_status", "calibration_status"),
    ):
        row[field] = width.get(source) or "Unavailable"
    reasons = width.get("reliability_reasons")
    row["body_width_reliability_reasons"] = "; ".join(str(reason) for reason in reasons) if isinstance(reasons, (list, tuple)) else ""
    for field, source in (("body_width_scoring_enabled", "scoring_enabled"), ("body_width_score_contributed", "score_contributed"),
                          ("body_width_score_applied", "score_applied"), ("body_width_measurement_available", "measurement_available"),
                          ("body_width_reliable_for_scoring", "reliable_for_scoring")):
        row[field] = "Yes" if width.get(source) is True else "No" if width.get(source) is False else "Unavailable"
    for field, source, expected in (
        ("body_width_normal_reference_range", "normal_reference_range", (list, tuple)),
        ("body_width_threshold_configuration", "threshold_configuration", (dict,)),
    ):
        value = width.get(source)
        row[field] = json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False) if isinstance(value, expected) else ""
    row["body_width_analysis"] = json.dumps(width, ensure_ascii=False, sort_keys=True, allow_nan=False) if width else ""
    fish_geometry = analysis.get("fish_geometry") if isinstance(analysis.get("fish_geometry"), dict) else {}
    sampling = fish_geometry.get("sampling") if isinstance(fish_geometry.get("sampling"), dict) else {}
    estimated = sampling.get("mode") in {"bounded_working_grid", "mobilesam_candidate"} and sampling.get("estimated") is True
    sam_estimated = estimated and sampling.get("mode") == "mobilesam_candidate"
    candidates = fish_geometry.get("candidate_measurements") if isinstance(fish_geometry.get("candidate_measurements"), dict) else {}
    physical = fish_geometry.get("physical_calibration") if isinstance(fish_geometry.get("physical_calibration"), dict) else {}
    # Withheld silhouette candidates and historical bounding boxes are never
    # substituted for actual per-fish measurements or physical conversions.
    measured = fish_geometry.get("status") == "measured" and not estimated
    physical_applied = measured and physical.get("validated") is True and physical.get("status") == "Applied"
    geometry_reasons = fish_geometry.get("reasons")
    row.update({
        "fish_length_px": _number(fish_geometry.get("fish_length_px")) if measured else "",
        "max_body_width_px": _number(fish_geometry.get("max_body_width_px")) if measured else "",
        "relative_fish_body_width_ratio": _number(fish_geometry.get("relative_width_ratio")) if measured else "",
        "fish_geometry_status": fish_geometry.get("status") or "unavailable",
        "fish_geometry_reliability": fish_geometry.get("reliability") or "Unavailable",
        "fish_geometry_reasons": "; ".join(str(reason) for reason in geometry_reasons) if isinstance(geometry_reasons, (list, tuple)) else "No per-fish silhouette measurement recorded",
        "fish_geometry_method": fish_geometry.get("method") or "Unavailable",
        "fish_geometry_orientation_degrees": _number(fish_geometry.get("orientation_degrees")) if measured else "",
        "fish_geometry_measurement_validated": "Yes" if not estimated and fish_geometry.get("measurement_validated") is True else "Not validated",
        "fish_geometry_used_for_grading": "Yes" if not estimated and fish_geometry.get("used_for_grading") is True else "No",
        "fish_length_cm": _number(fish_geometry.get("fish_length_cm")) if physical_applied else "",
        "max_body_width_cm": _number(fish_geometry.get("max_body_width_cm")) if physical_applied else "",
        "physical_calibration_status": "Not applied: experimental mask ownership and anatomical boundary are not validated" if sam_estimated else "Not applied: sampled foreground boundary is not validated" if estimated else physical.get("status") or "Not calibrated",
        "physical_calibration": _json(physical) if physical else "",
        "fish_geometry_analysis": _json(fish_geometry) if fish_geometry else "",
    })
    frame = analysis.get("frame_performance") if isinstance(analysis.get("frame_performance"), dict) else {}
    gpu_memory = frame.get("gpu_memory") if isinstance(frame.get("gpu_memory"), dict) else {}
    def estimate(value):
        if not estimated or isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
            return ""
        try:
            return _number(value)
        except OverflowError:
            return ""

    row.update({
        "estimated_fish_length_px": estimate(candidates.get("fish_length_px")),
        "estimated_max_body_width_px": estimate(candidates.get("max_body_width_px")),
        "estimated_relative_width_ratio": estimate(candidates.get("relative_width_ratio")),
        "fish_geometry_sampling": _json(sampling) if sampling else "",
        "frame_stage_performance": _json(frame) if frame else "",
        "inspection_gpu_memory": _json(gpu_memory) if gpu_memory else "",
        "fish_performance_scope": performance.get("scope") or performance.get("timing_scope") or "",
        "frame_performance_scope": frame.get("scope") or frame.get("timing_scope") or "",
        "fish_color_processing_ms": _number(performance.get("color_processing_ms")),
        "fish_texture_processing_ms": _number(performance.get("texture_processing_ms")),
        "fish_grading_policy_ms": _number(performance.get("grading_policy_ms")),
        "fish_structural_damage_ms": _number(performance.get("structural_damage_ms", performance.get("damage_processing_ms"))),
        "frame_annotation_rendering_ms": _number(frame.get("annotation_rendering_ms")),
        "frame_segmentation_processing_ms": _number(frame.get("segmentation_processing_ms")),
        "frame_foreground_grabcut_ms": _number(frame.get("foreground_grabcut_ms")),
        "frame_mask_preprocessing_ms": _number(frame.get("mask_preprocessing_ms")),
        "frame_mask_cache_lookup_ms": _number(frame.get("mask_cache_lookup_ms")),
        "frame_wall_time_ms": _number(frame.get("total_processing_ms")),
    })
    for field in ("representative_body_width_px", "whole_fish_max_width_px", "whole_fish_length_to_width_ratio",
                  "body_profile_length_px", "body_width_to_length_ratio", "body_width_profile_cv"):
        row[field] = _number(fish_geometry.get(field)) if measured else ""
    color_support = fusion.get("color") if isinstance(fusion.get("color"), dict) else {}
    whole_color = analysis.get("color", {}).get("Whole Fish", {})
    development = fusion.get("development_support") or {}
    overall = analysis.get("supporting_feature_fusion") or {}
    from src.inference.inspection_evidence import grade_trace
    audit = analysis.get("decision_audit") or {}
    advice = audit.get("review_recommendation") or {}
    row.update(decision_method=audit.get("decision_method", ""), recommended_grade=advice.get("grade", ""),
               recommendation_reason=advice.get("reason", ""))
    row["decision_audit"] = _json(analysis.get("decision_audit") or {})
    row["grading_trace"] = _json(grade_trace(analysis))
    overall_applied = overall.get('contribution_applied') is True
    actual_weights = {name: component.get('applied_weight', component.get('effective_weight', 0.)) if overall_applied else 0.
        for name, component in overall.get('components', {}).items()}
    actual_contributions = {name: component.get('actual_weighted_contribution', component.get('weighted_contribution', {})) if overall_applied
        else {grade: 0. for grade in component.get('weighted_contribution', {})}
        for name, component in overall.get('components', {}).items()}
    original_decision = overall.get('original_model2_decision') or {}
    if original_decision.get('used') is True:
        actual_weights['model2'] = original_decision['applied_weight']
        actual_contributions['model2'] = original_decision['actual_weighted_contribution']
    row.update({
        "profile_height_to_width_ratio": _number(fish_geometry.get("anatomical_height_to_width_ratio")) if measured else "",
        "profile_width_to_length_ratio": _number(fish_geometry.get("anatomical_width_to_length_ratio")) if measured else "",
        "estimated_profile_height_to_width_ratio": _number(candidates.get("anatomical_height_to_width_ratio")) if not measured else "",
        "estimated_profile_width_to_length_ratio": _number(candidates.get("anatomical_width_to_length_ratio")) if not measured else "",
        "hsv_foreground_only": "Yes" if whole_color.get("foreground_only") is True else "No",
        "hsv_mask_scope": whole_color.get("mask_scope") or whole_color.get("source") or "Unavailable",
        "color_support_shift": _number(color_support.get("score_shift")),
        "color_support_reason": color_support.get("contribution_reason") or "not_calibrated",
        "damage_mask_support": analysis.get("surface_damage", {}).get("mask_support_status") or "unavailable",
        "development_feature_mode": development.get("mode") or "validated_only",
        "development_feature_shift": _number(development.get("total_score_shift", 0.)),
        "development_feature_reason": development.get("reason") or "disabled",
        "development_feature_evidence": _json(development),
        "overall_support_policy": overall.get("configuration", {}).get("policy_id") or "legacy",
        "overall_configured_weights": _json(overall.get("configuration", {}).get("weights", {})),
        "overall_effective_weights": _json({k: v.get("effective_weight", 0.) for k, v in overall.get("components", {}).items()}),
        "overall_mixture_applied": "Yes" if overall.get('contribution_applied') is True else "No",
        "overall_applied_weights": _json(actual_weights),
        "overall_evidence_mode": analysis.get("grading_evidence_mode") or "not_recorded",
        "overall_actual_contributions": _json(actual_contributions),
        "overall_feature_evidence": _json(overall),
        "overall_feature_reason": overall.get("reason") or "legacy",
    })
    structural = fusion.get("structural") if isinstance(fusion.get("structural"), dict) else {}
    eligibility = fusion.get("eligibility") if isinstance(fusion.get("eligibility"), dict) else {}
    confirmed = (structural.get("status") == "confirmed" and structural.get("severity_validated") is True
                 and structural.get("source_bound") is True and bool(structural.get("validation_provenance")))
    applied = confirmed and structural.get("used_for_grading") is True
    restricted = confirmed and eligibility.get("rule_applied") is True and eligibility.get("class_a_eligible") is False
    units = fish_geometry.get("units")
    row.update({
        "body_region_validated": "Yes" if not estimated and fish_geometry.get("body_region_validated") is True else "No",
        "geometry_ownership_validated": "Yes" if not estimated and fish_geometry.get("ownership_validated") is True else "No",
        "anatomical_measurement_units": _json(units) if isinstance(units, dict) else "",
        "anatomical_geometry_estimates": _json(candidates) if estimated and candidates else "",
        "width_reference_metric": width.get("reference_metric") or width.get("metric") or "Not calibrated",
        "width_reference_sample_count": width.get("reference_sample_count") or "",
        "structural_severity": structural.get("severity", "unassessed") if confirmed else "Unassessed",
        "structural_severity_validated": "Yes" if confirmed else "No",
        "structural_calibration_status": structural.get("calibration_status") or "Not calibrated",
        "structural_score_shift": _number(structural.get("score_shift", 0.)) if applied else 0.,
        "structural_used_for_grading": "Yes" if applied else "No",
        "structural_contribution_reason": structural.get("contribution_reason") or "No validated structural grading rule applied.",
        "class_a_eligibility_restricted": "Yes" if restricted else "No",
        "class_a_eligibility_rule": _json(eligibility) if eligibility else "",
        "structural_changed_classification": "Yes" if applied and fusion.get("structural_changed_classification") is True else "No",
        "feature_fusion_original_grade": fusion.get("original_grade") or geometry.get("original_grade") or "",
        "feature_fusion_final_grade": fusion.get("final_grade") or analysis.get("final_grade") or event.get("quality") or "",
        "feature_fusion": _json(fusion) if fusion else "",
    })
    decision_fusion = fusion.get("decision_fusion")
    decision_fusion = decision_fusion if isinstance(decision_fusion, dict) else {}
    decision_features = decision_fusion.get("features")
    decision_features = decision_features if isinstance(decision_features, dict) else {}
    feature_leaders = decision_fusion.get("feature_only_leading_grades", [])
    feature_tie = isinstance(feature_leaders, list) and len(feature_leaders) > 1
    row.update({
        "decision_fusion_mode": decision_fusion.get("mode", ""),
        "model2_only_prediction": decision_fusion.get("model_only_prediction", ""),
        "feature_only_prediction": "Tied: " + " / ".join(feature_leaders) if feature_tie else decision_fusion.get("feature_only_prediction") or "Unavailable",
        "final_fused_prediction": decision_fusion.get("final_fused_prediction", ""),
        "evidence_agreement_score": _number(decision_fusion.get("evidence_agreement_score")),
        "model_feature_disagreement": _number(decision_fusion.get("model_to_feature_disagreement")),
        "fusion_decision_state": decision_fusion.get("decision_state", ""),
        "fusion_decision_confidence": _number(decision_fusion.get("decision_confidence")),
        "fusion_review_required": "Yes" if decision_fusion.get("review_required") is True else "No" if decision_fusion.get("review_required") is False else "",
        "fusion_feature_class_deltas": _json({family: feature.get("class_support_delta")
            for family, feature in decision_features.items() if isinstance(feature, dict)}) if decision_fusion else "",
        **{column: _json(decision_fusion[key]) if key in decision_fusion else "" for column, key in (
            ("fusion_disagreement_reasons", "disagreement_reasons"), ("fusion_configured_weights", "configured_weights"),
            ("fusion_effective_weights", "effective_weights"), ("fusion_feature_reliability", "per_feature_reliability"),
            ("fusion_class_support", "per_class_combined_support"),
            ("fusion_resolved_score_reasons", "resolved_score_review_reasons"),
            ("fusion_model2_leading_grades", "model2_leading_grades"),
            ("fusion_feature_leading_grades", "feature_only_leading_grades"),
            ("fusion_combined_leading_grades", "combined_leading_grades"),
            ("fusion_tie_resolving_features", "tie_resolving_features"),
            ("fusion_source_contributions", "per_source_class_contributions"))},
    })
    segmentation = analysis.get("segmentation") if isinstance(analysis.get("segmentation"), dict) else {}
    experimental = segmentation.get("backend") == "mobilesam_experimental" or segmentation.get("experimental") is True
    segmentation_timings = segmentation.get("timings") if isinstance(segmentation.get("timings"), dict) else {}
    overlay = segmentation.get("mask_overlay") if isinstance(segmentation.get("mask_overlay"), dict) else {}
    evidence = {key: value for key, value in segmentation.items() if key != "source_preview_image"}
    if overlay:
        evidence["mask_overlay"] = {key: value for key, value in overlay.items() if key != "source_preview_image"}
        evidence["mask_overlay"]["source_preview_image_recorded"] = bool(overlay.get("source_preview_image"))
    reasons = segmentation.get("reasons")
    def segmentation_number(value):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return ""
        try:
            return _number(value)
        except OverflowError:
            return ""
    row.update({
        "segmentation_backend": segmentation.get("backend", ""),
        "segmentation_status": segmentation.get("status", ""),
        "segmentation_ownership_status": segmentation.get("ownership_status", ""),
        "segmentation_validation_status": "Not independently validated (experimental)" if experimental else segmentation.get("validation_status", ""),
        "segmentation_mask_score": segmentation_number(segmentation.get("mask_score_unvalidated", segmentation.get("mask_score"))),
        "segmentation_reasons": "; ".join(str(value) for value in reasons) if isinstance(reasons, list) else segmentation.get("reason", ""),
        "segmentation_checkpoint_sha256": segmentation.get("checkpoint_sha256", segmentation.get("checkpointsha", "")),
        "segmentation_frame_id": overlay.get("frame_id", segmentation.get("frame_id", "")),
        "segmentation_embedding_ms": segmentation_number(segmentation_timings.get("embedding_ms", segmentation_timings.get("image_embedding_ms", segmentation.get("shared_embedding_ms")))),
        "segmentation_prompt_ms": segmentation_number(segmentation_timings.get("mask_decode_ms", segmentation_timings.get("prompt_ms"))),
        "segmentation_used_for_grading": "No" if experimental else "",
        "segmentation_shadow_association": _json(segmentation.get("shadow_association")) if segmentation.get("shadow_association") else "",
        "segmentation_candidate_evidence": _json(evidence) if evidence else "",
    })
    winning_grade = str(final_grade if final_grade != "Ungraded" else (best_grade or ""))
    for region, prefix in (("Body", "body"), ("Head", "head"), ("Tail", "tail")):
        part, color, stats = _part_analysis(analysis, region), _color_analysis(analysis, region), _top_statistics(_part_analysis(analysis, region))
        contributions = part.get("contributions") if isinstance(part.get("contributions"), dict) else {}
        grade_evidence = part.get("grade_evidence") if isinstance(part.get("grade_evidence"), dict) else {}
        present = part.get("present")
        row[f"{prefix}_observed"] = "Yes" if present is True else "No" if present is False else ""
        row[f"{prefix}_presence"] = part.get("visibility_state", part.get("status", part.get("observation_status", part.get("missing_status", "unknown"))))
        row[f"{prefix}_presence_confidence"] = _number(part.get("presence_confidence"), scale=100)
        row[f"{prefix}_class_a_evidence"] = _number(grade_evidence.get("Class A"), scale=100)
        row[f"{prefix}_class_b_evidence"] = _number(grade_evidence.get("Class B"), scale=100)
        row[f"{prefix}_class_c_evidence"] = _number(grade_evidence.get("Class C"), scale=100)
        row[f"{prefix}_rejected_evidence"] = _number(grade_evidence.get("Rejected"), scale=100)
        row[f"{prefix}_grade"] = part.get("grade", "")
        row[f"{prefix}_grade_confidence"] = _number(part.get("grade_confidence"), scale=100)
        row[f"{prefix}_weight"] = _number(part.get("original_weight", part.get("weight")))
        row[f"{prefix}_effective_weight"] = _number(part.get("effective_weight", part.get("normalized_weight")))
        row[f"{prefix}_weighted_contribution"] = _number(contributions.get(winning_grade) if isinstance(contributions, dict) else None, scale=100)
        row[f"{prefix}_class_a_contribution"] = _number(contributions.get("Class A") if isinstance(contributions, dict) else None, scale=100)
        row[f"{prefix}_class_b_contribution"] = _number(contributions.get("Class B") if isinstance(contributions, dict) else None, scale=100)
        row[f"{prefix}_class_c_contribution"] = _number(contributions.get("Class C") if isinstance(contributions, dict) else None, scale=100)
        row[f"{prefix}_rejected_contribution"] = _number(contributions.get("Rejected") if isinstance(contributions, dict) else None, scale=100)
        row[f"{prefix}_observation_count"] = stats.get("number_of_valid_observations", "")
        row[f"{prefix}_mean_confidence"] = _number(stats.get("mean_confidence"), scale=100)
        row[f"{prefix}_max_confidence"] = _number(stats.get("max_confidence"), scale=100)
        row[f"{prefix}_std_dev"] = _number(stats.get("standard_deviation"), scale=100)
        row[f"{prefix}_mean_hue"] = _number(color.get("mean_hue_deg"))
        row[f"{prefix}_median_hue"] = _number(color.get("median_hue_deg"))
        row[f"{prefix}_mean_saturation"] = _number(color.get("mean_saturation"), scale=100)
        row[f"{prefix}_mean_value"] = _number(color.get("mean_value"), scale=100)
        row[f"{prefix}_yellow_ratio"] = _number(color.get("yellow_ratio_proxy"), scale=100)
    whole = _color_analysis(analysis, "Whole Fish")
    row["whole_fish_mean_hue"] = _number(whole.get("mean_hue_deg"))
    row["whole_fish_median_hue"] = _number(whole.get("median_hue_deg"))
    row["whole_fish_mean_saturation"] = _number(whole.get("mean_saturation"), scale=100)
    row["whole_fish_mean_value"] = _number(whole.get("mean_value"), scale=100)
    row["whole_fish_yellow_ratio"] = _number(whole.get("yellow_ratio_proxy"), scale=100)
    supporting = analysis.get("supporting_image_measurements")
    regions = supporting.get("regions", {}) if isinstance(supporting, dict) else {}
    detections = event.get("parts", [])
    for region, prefix in (("Body", "body"), ("Head", "head"), ("Tail", "tail"), ("Whole Fish", "whole_fish")):
        measured = regions.get(region, {}) if isinstance(regions, dict) else {}
        measured = measured if isinstance(measured, dict) else {}
        color = _color_analysis(analysis, region)
        values = measured.get("values") if isinstance(measured.get("values"), dict) else color
        # Diagnostic-only snapshots can exist even when the grading policy
        # rejects the frame. Reuse their values rather than hiding valid data.
        for metric, source, scale in (("mean_hue", "mean_hue_deg", 1), ("median_hue", "median_hue_deg", 1),
                                      ("mean_saturation", "mean_saturation", 100), ("mean_value", "mean_value", 100),
                                      ("yellow_ratio", "yellow_ratio_proxy", 100)):
            row[f"{prefix}_{metric}"] = _number(values.get(source), scale=scale)
        rois = measured.get("frame_rois")
        row[f"{prefix}_measurement_rois"] = _json(rois)
        row[f"{prefix}_measurement_status"] = measured.get("status", color.get("status", "Unavailable"))
        for metric, source in (("brown_ratio", "brown_ratio_proxy"), ("dark_area_ratio", "dark_patch_ratio_proxy"),
                               ("discoloration_ratio", "discoloration_coverage_proxy"), ("highlight_ratio", "specular_ratio_proxy"),
                               ("median_saturation", "median_saturation"), ("median_value", "median_value")):
            row[f"{prefix}_{metric}"] = _number(values.get(source), scale=100)
        if row.get(f"{prefix}_bbox_width_px", "") == "":
            if region == "Whole Fish":
                bbox = event.get("bbox")
            else:
                candidates = [part for part in detections if isinstance(part, dict) and part.get("region") == region] if isinstance(detections, list) else []
                # Select the same strongest detector rectangle used by the image diagnostics.
                selected = max(candidates, key=lambda part: float(part.get("confidence") or 0), default={})
                bbox = selected.get("bbox")
            box_width, box_height = _box_dimensions(bbox)
            row[f"{prefix}_bbox_width_px"] = _number(box_width)
            row[f"{prefix}_bbox_height_px"] = _number(box_height)
    inference = analysis.get("quality_inference") if isinstance(analysis.get("quality_inference"), dict) else {}
    association = inference.get("association") or analysis.get("association") or event.get("association")
    association = association if isinstance(association, dict) else {}
    anatomy = analysis.get("anatomical_measurements") if isinstance(analysis.get("anatomical_measurements"), dict) else {}
    integrity = analysis.get("head_integrity") if isinstance(analysis.get("head_integrity"), dict) else {}
    anatomy_measured = anatomy.get("status") == "measured"
    evidence = integrity.get("evidence")
    row.update({
        "anatomical_length_px": _number(anatomy.get("anatomical_length_px")) if anatomy_measured else "",
        "anatomical_max_body_width_px": _number(anatomy.get("max_body_width_px")) if anatomy_measured else "",
        "anatomical_width_to_length_ratio": _number(anatomy.get("width_to_length_ratio")) if anatomy_measured else "",
        "head_to_body_size_ratio": _number(anatomy.get("head_to_body_size_ratio")) if anatomy_measured and anatomy.get("head_to_body_size_ratio") is not None else "",
        "anatomical_orientation_degrees": _number(anatomy.get("orientation_degrees")) if anatomy_measured else "",
        "head_integrity_classification": integrity.get("classification") or "",
        "head_integrity_grade_effect": integrity.get("grade_effect") or "",
        "head_integrity_evidence": "; ".join(str(item) for item in evidence) if isinstance(evidence, (list, tuple)) else "",
        "head_integrity_mask_eligible": "Yes" if isinstance(integrity.get("mask_eligibility"), dict) and integrity["mask_eligibility"].get("eligible") is True else "No" if integrity else "",
        "head_integrity_orientation_degrees": _number(integrity.get("orientation_degrees")) if integrity.get("orientation_degrees") is not None else "",
        "head_integrity_cut_end": "Confirmed" if integrity.get("cut_end_confirmed") is True else "Not confirmed" if integrity else "",
        "head_integrity_cut_character": integrity.get("cut_character") or "",
        "head_integrity_geometry_decision": integrity.get("geometry_decision") or "",
        "head_integrity_representative_body_width_px": _number(integrity.get("representative_body_width_px")) if integrity.get("representative_body_width_px") is not None else "",
        "head_integrity_end_width_ratios": _end_width_ratios(integrity),
        "head_integrity_cut_discontinuity": _end_metric(integrity, "discontinuity"),
        "head_integrity_cut_persistence": _end_metric(integrity, "slope_persistence"),
        "head_integrity_cut_asymmetry": _end_metric(integrity, "asymmetry"),
        "head_integrity_orientation_reliable": "Yes" if integrity.get("orientation_reliable") is True else "No" if integrity else "",
        "head_integrity_width_profile": _json(integrity.get("width_profile_ratio")) if integrity.get("width_profile_ratio") is not None else "",
        "head_integrity_posterior_source": integrity.get("posterior_source") or "",
        "head_integrity_ownership_reliable": "Yes" if integrity.get("reliable_ownership") is True else "No" if integrity else "",
        "head_integrity_withheld_reasons": "; ".join(str(item) for item in integrity.get("withheld_reasons") or []) if integrity else "",
        "head_integrity": _json(integrity) if integrity else "",
        "anatomical_measurements": _json(anatomy) if anatomy else "",
        "anatomical_association_diagnostics": _json(association),
        "anatomical_part_decisions": _json(association.get("parts", [])),
        "anatomical_inference_provenance": _json(inference),
        "model2_raw_detection_diagnostics": _json(analysis.get("model2_debug", {})),
    })
    verification = analysis.get("anatomical_verification")
    verification = verification if isinstance(verification, dict) else {}
    boolean_text = lambda value: "Yes" if value is True else "No" if value is False else ""
    confidence_value = lambda value: _number(value, scale=100) if not isinstance(value, bool) and isinstance(value, (int, float)) and math.isfinite(value) and 0 <= value <= 1 else ""
    review_reason = verification.get("review_reason") or (verification.get("reason") if verification.get("status") == "UNCERTAIN" else "")
    row.update({
        "anatomical_verification_status": verification.get("status") or "UNAVAILABLE",
        "anatomical_secondary_activated": boolean_text(verification.get("activated")),
        "anatomical_automatic_rejection": boolean_text(verification.get("automatic_rejection")),
        "anatomical_missing_regions": ", ".join(str(region) for region in verification.get("missing_regions", []) if region) if isinstance(verification.get("missing_regions"), list) else "",
        "anatomical_rejection_reason": verification.get("rejection_reason") or "",
        "anatomical_verification_reason": verification.get("reason") or "Anatomical verification was not recorded for this observation.",
        "anatomical_verification": _json(verification),
        "anatomical_fish_id": verification.get("fish_id", ""),
        "anatomical_frame_id": verification.get("frame_id", ""),
        "anatomical_review_reason": review_reason,
        "anatomical_uncertainty_causes": ", ".join(str(reason) for reason in verification.get("uncertainty_causes", [])) if isinstance(verification.get("uncertainty_causes"), list) else "",
        "anatomical_geometry_caveat": "Diagnostic only; silhouette geometry is not independently validated to prove anatomical presence or absence.",
        "needs_review_reason": (review_reason or analysis.get("verdict_reason_text") or "Review reason was not recorded.") if requires_human_review(analysis) else "",
    })
    primary = verification.get("primary") if isinstance(verification.get("primary"), dict) else {}
    anatomical_parts = verification.get("parts") if isinstance(verification.get("parts"), dict) else {}
    for region in ("Head", "Body", "Tail"):
        prefix = region.lower()
        detected = primary.get(region) if isinstance(primary.get(region), dict) else {}
        unavailable = detected.get("status") == "unavailable"
        row.update({
            f"model2_{prefix}_detected": "" if unavailable else boolean_text(detected.get("detected")),
            f"model2_{prefix}_detection_status": detected.get("status") or "Not recorded",
            f"model2_{prefix}_detection_confidence": "" if unavailable else confidence_value(detected.get("confidence")),
        })
        if region == "Tail":
            continue
        part = anatomical_parts.get(region) if isinstance(anatomical_parts.get(region), dict) else {}
        records = part.get("evidence") if isinstance(part.get("evidence"), list) else []
        row.update({
            f"{prefix}_anatomical_state": part.get("state") or "UNAVAILABLE",
            f"{prefix}_anatomical_source": part.get("source") or "",
            f"{prefix}_anatomical_confidence": confidence_value(part.get("confidence")),
            f"{prefix}_anatomical_reason": part.get("reason") or "",
            f"{prefix}_anatomical_evidence_summary": _anatomical_support_summary(records),
            f"{prefix}_anatomical_evidence": _json(records),
        })
    row.update(surface_export_record(event))
    inspection = analysis.get("inspection_evidence") or {}
    visible = inspection.get("geometry") or {}
    values = visible.get("values") or {}
    row.update(inspection_evidence=_json(inspection) if inspection else "",
        feature_utilization=_json(inspection.get("utilization", {})) if inspection else "",
        visible_measurement_scope=visible.get("measurement_scope", "unavailable"),
        visible_fish_length_px=_number(values.get("visible_fish_length_px")),
        visible_body_length_px=_number(values.get("visible_body_length_px")),
        visible_max_body_width_px=_number(values.get("max_width_px")),
        visible_hw_ratio=_number(values.get("height_to_width_ratio")),
        visible_wh_ratio=_number(values.get("width_to_height_ratio")),
        suspected_damage_coverage=_number(inspection.get("crack", {}).get("dark_damage_coverage_percent")))
    row.update(feature_export_values(analysis))
    return row


def filter_events(events: Iterable[dict[str, object]], *, range_name: str = "current_session", start_date: str | None = None, end_date: str | None = None) -> list[dict[str, object]]:
    values = list(events)
    if range_name == "current_session":
        return values
    if range_name == "today":
        today = date.today()
        return [event for event in values if (parsed := parse_timestamp(event.get("timestamp"))) and parsed.date() == today]
    if range_name != "custom":
        raise ValueError("Unsupported export range.")
    try:
        lower = date.fromisoformat(start_date) if start_date else None
        upper = date.fromisoformat(end_date) if end_date else None
    except ValueError as exc:
        raise ValueError("Custom export dates must use YYYY-MM-DD.") from exc
    if lower and upper and lower > upper:
        raise ValueError("The start date must not be after the end date.")
    return [
        event for event in values
        if (parsed := parse_timestamp(event.get("timestamp"))) is not None
        and (not lower or parsed.date() >= lower) and (not upper or parsed.date() <= upper)
    ]


def _csv_spreadsheet_text(value: object) -> object:
    """Keep user-supplied text from becoming a formula in spreadsheet apps."""

    if isinstance(value, str) and value and (
        value[0] in "\t\r\n" or value.lstrip().startswith(("=", "+", "-", "@"))
    ):
        return "'" + value
    return value


def make_csv(
    events: Iterable[dict[str, object]], fields: Iterable[str], *,
    source_metadata: Mapping[str, object] | None = None,
) -> bytes:
    selected = tuple(fields)
    buffer = StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=[EXPORT_FIELDS[field] for field in selected], extrasaction="ignore")
    writer.writeheader()
    for event in _export_events(events, source_metadata=source_metadata):
        row = inspection_row(event, _normalized=True)
        writer.writerow({EXPORT_FIELDS[field]: _csv_spreadsheet_text(row[field]) for field in selected})
    return buffer.getvalue().encode("utf-8-sig")


def _style_header(sheet) -> None:
    from openpyxl.styles import Font, PatternFill
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="2563EB")


def _surface_rows(events):
    """Repeat the recorded fish verdict for each candidate without counting it again."""
    for event in events:
        grade = grade_sources(event)["original_ai_grade"]
        held = provisional_evidence(event, grade)
        fields = {"original_ai_grade":grade, "provisional_grade":held.get("provisional_grade") or "",
                  "provisional_score":held.get("provisional_score"),
                  "provisional_support_percent":held.get("provisional_support_percent"),
                  "provisional_display":held.get("provisional_display", ""),
                  "primary_withholding_code":held.get("primary_withholding_code", ""),
                  "primary_withholding_reason":held.get("primary_withholding_reason", ""),
                  "additional_blocking_reasons":", ".join(held.get("additional_blocking_reasons", []))}
        for candidate in surface_candidate_rows([event]):
            yield {**candidate, **fields}


def make_surface_csv(events):
    """One candidate per row, repeating the fish's exact brightness summary."""
    rows = list(_surface_rows(events))
    fields = list(rows[0]) if rows else ["fish_id", *SURFACE_FIELDS]
    buffer = StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=fields)
    writer.writeheader()
    for row in rows:
        writer.writerow({key: _csv_spreadsheet_text(value) for key, value in row.items()})
    return buffer.getvalue().encode("utf-8-sig")


def make_xlsx(
    events: Iterable[dict[str, object]],
    fields: Iterable[str],
    summary: dict[str, object],
    grading_rules: Mapping[str, object] | None = None,
    *,
    session_configuration: Mapping[str, object] | None = None,
    session_configurations: Iterable[Mapping[str, object]] | None = None,
    source_metadata: Mapping[str, object] | None = None,
) -> bytes:
    """Create explainable inspection sheets plus an optional durable session snapshot."""

    try:
        from openpyxl import Workbook
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError("Excel export requires openpyxl. Install the project requirements.") from exc
    selected, event_rows = tuple(fields), _export_events(events, source_metadata=source_metadata)
    workbook = Workbook()
    workbook.properties.title = "Tamban Quality Inspection"
    workbook.properties.subject = "Sardinella lemuru inspection records"
    extended_rows = []

    def append(sheet, values, *, field_keys=(), fish_id=""):
        """Retain long source text before openpyxl silently truncates cells."""
        from openpyxl.utils import get_column_letter
        rendered = []
        row_number = sheet.max_row + 1
        for column, value in enumerate(values, start=1):
            if not isinstance(value, str) or len(value.encode("utf-16-le")) // 2 <= 32767:
                rendered.append(value)
                continue
            # Excel counts UTF-16 units. Avoid splitting a supplementary
            # Unicode character or exceeding the limit with emoji/review text.
            chunks, start, units = [], 0, 0
            for index, character in enumerate(value):
                size = 2 if ord(character) > 0xFFFF else 1
                if units + size > 30000:
                    chunks.append(value[start:index])
                    start, units = index, 0
                units += size
            chunks.append(value[start:])
            record_key = f"{sheet.title}!{get_column_letter(column)}{row_number}"
            digest = hashlib.sha256(value.encode("utf-8")).hexdigest()
            field = field_keys[column - 1] if column <= len(field_keys) else str(sheet.cell(1, column).value or "")
            reference = {"sheet": "Extended Evidence", "record_key": record_key, "chunk_count": len(chunks),
                         "character_count": len(value), "sha256": digest, "contains_full_value": False}
            try:
                json.loads(value)
                replacement = json.dumps({"xlsx_extended_evidence": reference}, ensure_ascii=False)
            except (ValueError, TypeError):
                replacement = f"Full text stored in Extended Evidence: {record_key}; {len(chunks)} chunks; SHA-256 {digest}"
            rendered.append(replacement)
            for number, chunk in enumerate(chunks, start=1):
                extended_rows.append([record_key, sheet.title, row_number, get_column_letter(column), field,
                                      fish_id, number, len(chunks), digest, chunk])
        sheet.append(rendered)

    inspections = workbook.active
    inspections.title = "Fish Inspections"
    inspections.append([EXPORT_FIELDS[field] for field in selected])
    _style_header(inspections)
    for event in event_rows:
        row = inspection_row(event, _normalized=True)
        append(inspections, [row[field] for field in selected], field_keys=selected, fish_id=row["fish_id"])
    inspections.freeze_panes = "A2"
    for column in inspections.columns:
        inspections.column_dimensions[column[0].column_letter].width = min(48, max(14, max(len(str(cell.value or "")) for cell in column) + 2))

    surface_rows = list(_surface_rows(event_rows))
    if surface_rows:
        surface_sheet = workbook.create_sheet("Surface Candidates")
        surface_fields = list(surface_rows[0])
        surface_sheet.append(surface_fields)
        _style_header(surface_sheet)
        for record in surface_rows:
            append(surface_sheet, [record[field] for field in surface_fields], field_keys=surface_fields,
                   fish_id=record["fish_id"])
    summary_sheet = workbook.create_sheet("Session Summary")
    summary_sheet.append(["Metric", "Value"])
    _style_header(summary_sheet)
    for label, value in summary.items():
        append(summary_sheet, [label, value])
    summary_sheet.column_dimensions["A"].width, summary_sheet.column_dimensions["B"].width = 42, 26

    feature_sheet = workbook.create_sheet("Feature Summary")
    feature_sheet.append(["Feature", "Count", "Percentage of fish", "Source", "Unavailable / not observed", "Total fish"])
    _style_header(feature_sheet)
    total = len(event_rows)
    coverage = feature_counters(event_rows)
    for region in ("Head", "Body", "Tail"):
        count = sum(int(_part_analysis(_analysis(event), region).get("present") is True) for event in event_rows)
        feature_sheet.append([f"{region} confidently observed", count, round(count / total * 100, 2) if total else 0.0, "Model 2 part detector", total-count, total])
    measured_color = sum(
        1 for event in event_rows
        if any(_color_analysis(_analysis(event), region).get("status") == "measured"
               for region in ("Whole Fish", "Body", "Head", "Tail"))
    )
    weighted_color = any((_analysis(event).get('supporting_feature_fusion') or {}).get('contribution_applied') is True
                         and ((_analysis(event).get('supporting_feature_fusion') or {}).get('components', {}).get('color') or {}).get('eligible') is True
                         for event in event_rows)
    feature_sheet.append(["HSV colour metrics" if weighted_color else "HSV colour metrics (diagnostic only)", measured_color,
                          round(measured_color / total * 100, 2) if total else 0.0,
                          ("Mask-owned calibrated evidence; see Supporting Feature Evidence" if weighted_color
                           else "Rectangular ROI proxy; not used for grading"), total-measured_color, total])
    feature_sheet.append(["Trained defect labels", 0, 0.0, "None in supplied Model 1/Model 2 checkpoints", total, total])
    for name in ("Brightness", "Oiliness", "Cracks"):
        detail = coverage[name]
        feature_sheet.append([f"{name} {detail['basis']}", detail["count"],
                              round(detail["count"] / total * 100, 2) if total else 0.0,
                              detail["source"], detail["unavailable"], detail["total"]])
    for name, label in (('size', 'Size'), ('crack', 'Surface pattern'), ('color', 'HSV color'), ('texture', 'Texture')):
        used = sum(1 for event in event_rows if (_analysis(event).get('supporting_feature_fusion') or {}).get('contribution_applied') is True
                   and ((_analysis(event).get('supporting_feature_fusion') or {}).get('components', {}).get(name) or {}).get('eligible') is True)
        feature_sheet.append([label+' used in weighted decision', used, round(used/total*100, 2) if total else 0.,
                              'Applied calibrated evidence; an uncertain mixture may still yield Ungraded'])
    for column, width in {"A": 30, "B": 14, "C": 22, "D": 56}.items():
        feature_sheet.column_dimensions[column].width = width

    configurations = list(session_configurations) if session_configurations is not None else None
    rules = dict(grading_rules or {})
    weights = rules.get("part_weights") if isinstance(rules.get("part_weights"), dict) else {}
    rule_sheet = workbook.create_sheet("Grade Calculation Rules")
    rule_sheet.append(["Rule", "Value", "Status"])
    _style_header(rule_sheet)
    if configurations is not None:
        rule_sheet.append(["Configuration provenance", "Multiple sessions; see Session Configurations and Row Session Mapping.", "Per session"])
    elif not rules:
        rule_sheet.append(["Configuration provenance", "The session grading configuration was not recorded.", "Unavailable"])
    else:
        for region in ("Body", "Head", "Tail"):
            rule_sheet.append([f"{region} original weight", weights.get(region, ""), "Recorded" if region in weights else "Not recorded"])
        rule_keys = (
            ("Configuration version", "version"), ("Aggregation", "aggregation"), ("Unavailable region", "unavailable_region"),
            ("Body required", "require_body"), ("Grading mode", "grading_mode"), ("Minimum regions", "minimum_regions_observed"),
            ("Minimum original coverage", "minimum_original_weight_coverage"), ("Minimum valid frames", "minimum_track_observations"),
            ("Rejected override threshold", "rejected_override_threshold"), ("HSV adjustments", "color_adjustments_enabled"),
            ("Defect adjustments", "defect_adjustments_enabled"),
        )
        for label, key in rule_keys:
            value = rules.get(key)
            append(rule_sheet, [label, "" if value is None else value, "Recorded" if key in rules else "Not recorded"])
        threshold_key = "active_final_verdict_threshold" if "active_final_verdict_threshold" in rules else "final_verdict_threshold"
        rule_sheet.append(["Final verdict threshold", rules.get(threshold_key, ""), "Recorded" if threshold_key in rules else "Not recorded"])
        width_rules = rules.get("body_width")
        if isinstance(width_rules, Mapping):
            rule_sheet.append(["Geometric scoring method", width_rules.get("scoring_method", "body_component_v1"), "Recorded"])
            rule_sheet.append(["Width scoring enabled", width_rules.get("scoring_enabled", False), "Recorded"])
            rule_sheet.append(["Width calibration validated", width_rules.get("calibration_validated", False), "Recorded"])
            append(rule_sheet, ["Complete width configuration", _json(dict(width_rules)), "Recorded"])
    rule_sheet.column_dimensions["A"].width, rule_sheet.column_dimensions["B"].width, rule_sheet.column_dimensions["C"].width = 30, 96, 42

    review_sheet = workbook.create_sheet("Review Queue")
    review_headers = ["Fish ID", "Timestamp", "Best Evidence Class", "Best Score (%)", "Evidence Coverage (%)", "Observed Regions", "Review Reason", "Manual Grade"]
    review_fields = ("grade","provisional_grade","provisional_support_percent","primary_withholding_reason","additional_blocking_reasons","provisional_display")
    review_sheet.append([*review_headers, *(EXPORT_FIELDS[k] for k in review_fields)])
    _style_header(review_sheet)
    for event in event_rows:
        analysis = _analysis(event)
        if not requires_human_review(analysis) or event.get("manual_override"):
            continue
        row = inspection_row(event, _normalized=True)
        append(review_sheet, [
            row["fish_id"], row["timestamp"], row["best_evidence_class"], row["best_evidence_score"],
            row["original_weight_coverage"], row["observed_regions"], row["verdict_reason"], row["manual_grade"],
            *(row[k] for k in review_fields),
        ], fish_id=row["fish_id"])
    for column, width in {"A": 14, "B": 27, "C": 22, "D": 16, "E": 22, "F": 28, "G": 74, "H": 18, "I": 18, "J": 22, "K": 42, "L": 62, "M": 56, "N": 38}.items():
        review_sheet.column_dimensions[column].width = width
    review_sheet.freeze_panes = "A2"

    if session_configuration is not None:
        configuration_sheet = workbook.create_sheet("Session Configuration")
        configuration_sheet.append(["Field", "Value"])
        _style_header(configuration_sheet)
        for key, value in session_configuration.items():
            if isinstance(value, (dict, list, tuple)):
                rendered = json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)
            else:
                rendered = "" if value is None else value
            append(configuration_sheet, [str(key), rendered])
        configuration_sheet.column_dimensions["A"].width = 32
        configuration_sheet.column_dimensions["B"].width = 100
        configuration_sheet.freeze_panes = "A2"
    if configurations is not None:
        configuration_sheet = workbook.create_sheet("Session Configurations")
        configuration_sheet.append(["Session ID", "Model 1 SHA256", "Model 2 SHA256", "Grading Config Hash", "Grading Configuration", "Status"])
        _style_header(configuration_sheet)
        for configuration in configurations:
            policy = configuration.get("grading_config")
            append(configuration_sheet, [
                configuration.get("session_id") or "Not recorded", configuration.get("model1_sha256") or "",
                configuration.get("model2_sha256") or "", configuration.get("grading_config_hash") or "",
                json.dumps(policy, ensure_ascii=False, sort_keys=True, default=str) if isinstance(policy, Mapping) else "",
                "Recorded" if isinstance(policy, Mapping) and policy else "Unavailable",
            ])
        for column, width in {"A": 36, "B": 66, "C": 66, "D": 66, "E": 100, "F": 20}.items():
            configuration_sheet.column_dimensions[column].width = width
        configuration_sheet.freeze_panes = "A2"
        mapping_sheet = workbook.create_sheet("Row Session Mapping")
        mapping_sheet.append(["Fish Inspections row", "Session ID"])
        _style_header(mapping_sheet)
        for row_number, event in enumerate(event_rows, start=2):
            mapping_sheet.append([row_number, event.get("session_id") or "Not recorded"])
        mapping_sheet.column_dimensions["A"].width, mapping_sheet.column_dimensions["B"].width = 25, 40
        mapping_sheet.freeze_panes = "A2"
    if any((_analysis(event).get('supporting_feature_fusion') or {}).get('components') for event in event_rows):
        evidence_sheet = workbook.create_sheet('Supporting Feature Evidence')
        evidence_sheet.append(['Fish ID', 'Feature', 'Measurement reliable', 'Configured weight', 'Eligible mixture weight',
                               'Mixture applied', 'Applied decision weight', 'Raw measurements', 'Calibration status',
                               'Reason', 'Class evidence', 'Actual weighted contribution', 'Actual influence', 'Measurement scope'])
        _style_header(evidence_sheet)
        for event in event_rows:
            report = _analysis(event).get('supporting_feature_fusion') or {}
            applied = report.get('contribution_applied') is True
            for name, component in report.get('components', {}).items():
                original = (report.get('original_model2_decision') or {}) if name == 'model2' else {}
                contribution = component.get('actual_weighted_contribution', component.get('weighted_contribution')) or {}
                actual_contribution = original.get('actual_weighted_contribution') if original.get('used') else contribution if applied else {g: 0. for g in contribution}
                applied_weight = original.get('applied_weight') if original.get('used') else component.get('applied_weight', component.get('effective_weight', 0.)) if applied else 0.
                append(evidence_sheet, [event.get('fish_id', event.get('track_id', event.get('id', ''))), name,
                    component.get('measurement_reliable'), component.get('configured_weight'), component.get('effective_weight'),
                    applied, applied_weight, _json(component.get('raw_measurements', {})),
                    component.get('calibration_validated'), component.get('reason'), _json(component.get('class_evidence', {})),
                    _json(actual_contribution),
                    _json(component.get('actual_influence', {})), component.get('measurement_scope', '')])
        evidence_sheet.freeze_panes = 'A2'
        evidence_sheet.auto_filter.ref = evidence_sheet.dimensions
        for column in evidence_sheet.columns:
            evidence_sheet.column_dimensions[column[0].column_letter].width = min(64, max(16, len(str(column[0].value))+2))
    feature_names = [name for name in FEATURE_LABELS if any(field.startswith(f'feature_{name}_') for field in selected)]
    if feature_names:
        measurements_sheet = workbook.create_sheet('Feature Measurements')
        detail_keys = [key for key in FEATURE_DETAILS if key != 'raw']
        measurements_sheet.append(['Fish ID', 'Feature', 'Measurement', 'Recorded value',
            *[FEATURE_DETAILS[key] for key in detail_keys]])
        _style_header(measurements_sheet)
        for event in event_rows:
            values = feature_export_values(_analysis(event))
            for name in feature_names:
                prefix = f'feature_{name}_'
                raw = json.loads(values[prefix+'raw'])
                for metric, value in raw.items() or [('No raw measurements recorded', '')]:
                    append(measurements_sheet, [event.get('fish_id', event.get('track_id', event.get('id', ''))),
                        FEATURE_LABELS[name], metric, _json(value) if isinstance(value, (dict, list)) else value,
                        *[values[prefix+key] for key in detail_keys]])
        measurements_sheet.freeze_panes = 'D2'
        measurements_sheet.auto_filter.ref = measurements_sheet.dimensions
        for column in measurements_sheet.columns:
            measurements_sheet.column_dimensions[column[0].column_letter].width = 28
    if extended_rows:
        evidence = workbook.create_sheet("Extended Evidence")
        evidence.append(["Record key", "Source sheet", "Source row", "Source column", "Field key", "Fish ID",
                         "Chunk number", "Chunk count", "SHA-256", "Text chunk"])
        _style_header(evidence)
        for row in extended_rows:
            evidence.append(row)
        evidence.freeze_panes = "A2"
        evidence.auto_filter.ref = evidence.dimensions
        for column in "ABCDEFGHI":
            evidence.column_dimensions[column].width = 24 if column != "I" else 68
        evidence.column_dimensions["J"].width = 100
    # Workbook text originates partly in operator-entered/session data. Force
    # formula-looking strings to remain literal values in every sheet.
    for sheet in workbook.worksheets:
        for row in sheet.iter_rows():
            for cell in row:
                if cell.data_type == "f":
                    cell.data_type = "s"
    output = BytesIO()
    for sheet in workbook.worksheets:
        sheet.oddHeader.left.text = "Tamban  |  Quality inspection"
        sheet.oddHeader.left.color = "087664"
        sheet.oddHeader.right.text = "&A"
        sheet.oddFooter.right.text = "Page &P of &N"
    workbook.save(output)
    return output.getvalue()
