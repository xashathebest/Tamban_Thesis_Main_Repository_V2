# Root-cause analysis

1. A part detector’s Class A score describes its assigned region. The old presentation could show this evidence near the whole-fish result. High regional support is compatible with a genuinely incomplete specimen or a severe defect elsewhere. The final verdict and provisional Model 2 evidence now have distinct render paths.
2. Anatomy and classification shared a confidence gate. A missing or weak Model 2 detection could trigger both an anatomy hold and a quality-coverage hold. A reviewed region can now satisfy presence with zero grade contribution. Ownership, collection quality and real quality coverage still govern acceptance.
3. A completed Model 2 detection previously short-circuited independent anatomical review. The source-bound review can now contradict even a strong apparent Head or Body detection. A local match requires the fish, frame, acquisition, pixel digest, visibility and ownership.
4. Some video results overwrote the selected frame’s segmentation with a later preview. The job now records the selected evidence frame and latest mask snapshot separately. No mask from a later image is reused as evidence for an earlier verdict.
5. Prior Quick mode selected a lighter mask backend while still calculating expensive rectangular color diagnostics. The browser now requests the actual realtime measurement profile. The archived 4K image spent around five seconds in color diagnostics before this change.
6. Full evidence previously defaulted to an experimental attribute policy. Suspected or broadly interpreted defect evidence could veto acceptance. The default runtime projects the recorded policy. The archive lacks expert labels needed to tell whether the six new Class A decisions are correct.
7. The archived photo still has association, missing Head or Body evidence, and low-support holds. Cases with insufficient ownership or strong unresolved evidence still need review. Distant fish are evaluated separately.

The data demonstrates pipeline behavior and measured latency. The available labels leave model training error, inconsistent human conventions within a grade, and unseen-batch performance unresolved.
