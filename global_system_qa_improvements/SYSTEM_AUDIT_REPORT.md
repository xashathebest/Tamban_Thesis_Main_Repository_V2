# Global grading and system QA

## Findings

- Still images, sampled video frames, and live inspection use the registered Model 1 and Model 2 adapters and the shared weighted grades. Tracked inference adds temporal evidence. Review and export retain the original AI result and human grade as separate fields.
- The latest research ZIP contains one retained 4K image, ten recorded fish and zero independently verified whole-fish grades. Its original record contained seven Ungraded fish, three automatic verdicts and zero applied supporting mixtures. A fresh replay at the baseline commit produced different counts, so the original archive records and new checkpoint replays are reported separately.
- The 4K Quick grade replay went from 11.32 to 5.29 seconds median across two warmed repetitions. Grade counts in that profile stayed at two Class A and eight Ungraded. Full evidence went from zero to six automatic verdicts on the same image. All six were Class A. Their correctness is unknown.
- The production path defaults to recorded grading policy for visible measurements. An environment opt-in retains the historical attribute experiment. Source-bound reviewed absence overrides regional quality scores. Strong trained regional rejection has an explicit configuration gate. The severe structural pathway requires a separately reviewed rejection rule and matching source provenance.

## Work products

| Area | Evidence |
|---|---|
| Decision order and gates | [Global grading policy](GLOBAL_GRADING_POLICY.md) and [restriction matrix](GRADING_RESTRICTION_MATRIX.csv) |
| Known failures | [Root-cause analysis](ROOT_CAUSE_ANALYSIS.md), [model audit](MODEL_CLASSIFICATION_AUDIT.md) and [anatomical verification](ANATOMICAL_VERIFICATION_REPORT.md) |
| Physical and model rejection | [Rejection pathway](REJECTION_PATHWAY_REPORT.md) |
| Feature eligibility | [Feature integration matrix](FEATURE_INTEGRATION_MATRIX.csv) |
| Measurements | [Before/after CSV](BEFORE_AFTER_EVALUATION.csv), [performance profile](PERFORMANCE_PROFILE.md) and [threshold sensitivity](THRESHOLD_SENSITIVITY_REPORT.md) |
| Verification | [Regressions](REGRESSION_TEST_RESULTS.md), [video parity](LIVE_VIDEO_PARITY_REPORT.md) and [operator UI](UI_IMPROVEMENTS.md) |
| Outstanding validation | [Remaining limitations](REMAINING_LIMITATIONS.md) |

## Dataset and export

The research ZIP contains the retained upload, where available, and immutable recorded decisions. Its summary includes runtime scope, grading and comparison fields, anatomy, recovery, weights, and feature exclusions. Live session and video job track IDs namespace finalized records. Those IDs identify inspections. The acquisition and physical-specimen IDs have separate provenance. Research ZIP split guards use retained source and annotation metadata and quarantine known conflicts. A specimen that reappears without a verified link can still escape split checks.
