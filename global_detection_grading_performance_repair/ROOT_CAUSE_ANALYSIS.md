# Grading and export repair

This report documents the initial repair benchmark. The [system update document](../Thesis/sardinella-lemuru-ml/docs/system_updates.md) describes the current assisted grading policy and Class C appearance rule.

The supplied grading CSV contained 17,108 columns, 10 records, and 82,842,153 bytes. The separate surface CSV contained 877 rows including rows without candidates. The supplied ZIP passed its CRC check and contained 276 members totaling 252,854,365 uncompressed bytes. Its ten fish were recorded as Ungraded.

Three saved verdicts carried `UG_CLASS_A_CONFLICTING_DEFECT_EVIDENCE` from `attribute_support_v1`. The remaining seven were held by required-part evidence or ambiguous ownership. The archived YAML described the disabled weighted policy. A separate experimental pathway made the three Class A holds. The configuration snapshot alone could not identify that decision path.

The two Analyze Media modes previously changed the segmentation backend, feature execution profile, and video sampling cap. These settings control part ownership, crop recovery, and which frame contributes the final verdict. Offline SAM scheduling also depended on elapsed wall time. The modes now share the configured backend, the same inputs for grading, and a deterministic frame-based offline schedule. Full Evidence adds diagnostic measurements and overlays. An explicit backend request still controls which backend the API uses.

The standard grading CSV now uses a fixed schema. ZIP preparation reads saved evidence, stores repeated JSON fields by content hash, and reports preparation progress separately from analysis. The previous technical CSV remains available. The default weighted policy now uses validated mode, while per-fish provenance records which policy applied. The available whole-fish calibrations remain excluded by their approval gates.

The [photo replay](photo_replay.json) includes per-fish verdicts, support, reason codes, timing, and both archive measurements. The [remaining limitations](REMAINING_LIMITATIONS.md) cover what the data can establish.
