# System audit

The application starts in `src.api`; the camera and upload paths share the trained detectors and anatomical grading engine. Live camera capture hands off only the latest frame. The upload path receives the original decoded pixels and analyzes a single image or sampled video frames. The active runtime model pair in the diagnostic image was `model1_v4_best.pt` and `YOLO26_Model2_V3.pt`.

| Area | Production path and baseline |
|---|---|
| Whole fish and live identity | `yolo_fish_detector.py` preserves the Model 1 class label through ByteTrack or IoU association. `candidate_verification.py` controls persistence, corroboration, recovery, and count-line evidence. |
| Model 2 | `yolo_quality_model.py` produces graded Head, Body, and Tail predictions. `association.py` already uses constrained assignment; `instance_association.py` supplies exclusive native-mask support to unresolved rows. |
| MobileSAM | `experimental_segmentation.py` creates per-frame candidates, checks native ownership, and supports scoped Body and visible surface. `crowded_segmentation.py` supplies selective prompt refinement. |
| Quality | `grading_engine.py` aggregates anatomy and temporal evidence. `head_integrity.py` checks independent physical absence. `supporting_feature_fusion.py` applies the optional 70/30 policy. |
| Durability and operators | `camera.py` and `domain.py` store decisions once per scoped track identity. SQLite persistence, manual review, source-bound research export, and frontend rendering use those records. |
| Research and recommendations | The existing learning bank stores immutable original observations and human-reviewed cases. The paired evaluation uses source groups and distinct validation and test roles. |

The archive's seven fish have two Class B, one Rejected, and four Ungraded. Head evidence was accepted for three fish, Body for seven, and Tail for two. The baseline whole-fish path had two complete size measurements. The experimental scoring implementation already present at the start of this optimization chose scoped Body or visible torso when complete length was unavailable.

The initial system pass profiled the native upload and frozen ablation. Model 2 host inference was approximately 446 ms, while the upload took 45.83 s under cProfile. Supporting measurements took 17.47 s and evidence fusion took 2.98 s inside the upload. Those stage timers overlap and cannot be added to infer wall time. The cProfile output for the upload plus the offline comparisons measured about 25.9 s inside recursive deep-copy calls. The original archive recorded 54.36 s on a separate run.

The prerecorded annotated clip opened and delivered frames, but the active Model 1 accepted no fish in the tested section. It is an idle playback check. A separate workload panned the retained fish-bearing source at 960 × 540 and paced it at 30 FPS to measure queue behavior under actual Model 2 and MobileSAM load.
