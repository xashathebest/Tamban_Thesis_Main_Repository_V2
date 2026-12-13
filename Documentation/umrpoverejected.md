Investigate and improve the existing head-integrity detection pathway in the Tamban fish inspection system.

The system correctly rejects clearly headless fish in isolated images, but fails on images containing multiple closely positioned or overlapping fish, frequently returning Ungraded even when head removal appears visually evident.

**Required improvements:**

1. Trace why each fish becomes Ungraded, including Model 2 part detection, part-to-parent association, MobileSAM mask validity, orientation, clipping, occlusion, and head-integrity rejection gates. Identify the actual failure points before modifying the logic.

2. Improve individual-fish mask ownership and anatomical orientation. Ensure overlapping masks and neighboring fish parts cannot contaminate measurements or produce false headless verdicts.

3. Add orientation-independent anatomical geometry analysis using validated MobileSAM masks. Calculate the centerline, cross-sectional width profile, normalized terminal width, abrupt terminal truncation, body taper, and visible head-region extension.

4. Combine geometric evidence with Model 2 Head, Body, and Tail detections. Missing Head detection alone must never establish head removal. Evaluate multiple independent indicators of actual anatomical truncation.

5. Allow the independent head-integrity pathway to operate when normal quality grading has insufficient part evidence, provided its own anatomical and mask-reliability requirements are satisfied.

6. Distinguish confirmed head removal from missing detections, occlusion, overlapping fish, image-boundary clipping, and unreliable segmentation. Preserve Ungraded whenever head integrity cannot be determined confidently.

7. Add per-fish diagnostic evidence showing terminal-width ratio, truncation evidence, orientation confidence, mask ownership, Head detection status, occlusion/clipping checks, and the exact reason a rejection gate passed or failed.

8. Validate changes using the previously successful headless image and the new six-fish failure image, plus intact, overlapping, rotated, and partially clipped fish. Compare predictions before and after. Do not tune thresholds using only these two images; calibrate using independently labeled examples.

**Critical constraints:** Do not retrain or replace Model 1, Model 2, or MobileSAM. Preserve existing grade weights, detection thresholds, safeguards, and functioning features. Do not hardcode results for particular images. Prioritize reliable anatomical evidence over forcing a verdict.

The objective is to improve headless-fish recall without introducing false rejection of intact or uncertain fish.