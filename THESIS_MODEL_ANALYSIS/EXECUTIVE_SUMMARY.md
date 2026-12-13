# Executive summary

Analysis snapshot: **December 1, 2026 (America/New_York)**. All generated material is isolated in `THESIS_MODEL_ANALYSIS`.

The repository supports quantitative development comparisons and extensive measurement analysis. It does **not** establish independent four-grade fish-level accuracy or deployment-video performance. This distinction must remain in Chapter 4 and the defense slides.

## Delivered evidence

- 63 figure sets: 300-DPI PNG, vector SVG, numerical CSV and a source-linked caption/interpretation; numbered copies in `11_Thesis_Ready_Figures`.
- A multi-sheet [Excel workbook](10_Summary_Tables/THESIS_NUMERICAL_RESULTS.xlsx), comparison CSV tables and [figure index](FIGURE_INDEX.md).
- Fresh evaluation of V1/V2/V3 on the same **332 images / 2,501 whole-fish boxes**; three Model 2 detectors on identical **32 validation and 17 test images**. Existing checkpoints were reused; no training was performed.
- Dataset/ZIP annotation audits, image SHA-256 exposure checks, checkpoint fingerprints, notebook execution inventory, historical integrated-grading outcomes, and corrected native/normalized feature measurements.

## Main findings

**Model 1.** On the common development cohort at confidence 0.70 and matching IoU 0.50, F1 is **0.1493 for V1, 0.7143 for V2 and 0.7757 for V3**. V3 recall is 0.6449 and precision is 0.9729. This supports the recorded V3 selection for this development setting. It still misses **888/2,501 fish**, and V2 has higher recall in the 30-image low-box-overlap stratum. The historic V2/V3 GPU results and newly computed CPU/custom-AP results are kept separate.

**Model 2.** The actual EfficientNet implementation is **EfficientNetV2-M + RetinaNet**, a detector. On the common 17-image development test, Faster R-CNN has mAP50–95 **0.3507**, YOLO26m **0.3144**, and the supplied EfficientNet checkpoint **0.0000**. Macro F1 is 0.5221, 0.5261 and 0.0000 respectively. YOLO's mean CPU adapter latency is approximately **391 ms**, versus **2,772 ms** for Faster R-CNN and **3,147 ms** for EfficientNet. This is a checkpoint/cohort tradeoff; zero EfficientNet detections do not prove an architecture-wide limitation. The saved active Model 2 selection is Faster R-CNN; the registry default is YOLO.

**Dataset independence.** Fresh byte hashing reproduces **29/32 validation and 15/17 test** matches to the historical training manifest. The v7 test has **no Grade A parts**, only **four Grade B parts**, and no independent expert fish-level study. The source v4 COCO export also has 11 cross-split filename-lineage candidate groups; that raw export is different from the later grouped V2 training cohort.

**Integrated grading.** The latest archived 100-fish safeguard regression has **45 correct automatic verdicts, 24 Ungraded, and 31 Undetected/unresolved**. Thus correctness over all labeled fish and automatic coverage are both **45%**. The often tempting 100% figure applies only to the 45 matched automatic verdicts; **48 unmatched extra predictions** (including 11 grade predictions) must also be disclosed. There are no Grade A truth instances and only one Class B fish. These are historical regression results, not current independent accuracy.

**Features and selection.** Current size, crack, color and texture calibration flags are all false: every recorded 90% source-bootstrap Brier-gain interval crosses zero. Their exclusion from final grading is evidence-based. Configured 70/15/5/5/5 weights are design allocations, not observed feature importance. Optional-tail arithmetic changes anatomical weights from 50/30/20 to **62.5/37.5/0** only when Body and Head are reliable; no independent accuracy gain is established. Two identical-mask regressions confirm the transverse-width repair, without proving grading improvement.

The strongest defensible thesis conclusion is that development improved detection and measurement integrity while exposing unresolved independence, class coverage, association and abstention limitations. [MODEL_COMPARISON_REPORT.md](MODEL_COMPARISON_REPORT.md) supplies the results/discussion prose; [DATA_AVAILABILITY_REPORT.md](DATA_AVAILABILITY_REPORT.md) records every unavailable claim.
