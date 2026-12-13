External ground-truth annotations are stored here independently of AI grades
and the Ungraded-only Review & Teach workflow. Research export reads these JSON
sidecars; it does not write reviews, fit calibration, or change AI results.

Each file must contain `schema_version: "external_fish_ground_truth_v1"` and a
`records` array. Supply only fields actually documented by the annotator:

```json
{
  "schema_version": "external_fish_ground_truth_v1",
  "records": []
}
```

Record fields: `image_sha256` (original encoded bytes), `pixel_sha256` (decoded
BGR bytes, when known), `parent_bbox` (original x1,y1,x2,y2 half-open),
`capture_group`, `physical_specimen_id` (only if known), `source_split`
(`train`, `valid`, `test`, `calibration_reference`, `validation`, or
`held_out_test`), `grade`, `verification_status`, `annotation_source`,
`annotation_reference`, `reviewer`, `verified_at`, `label_scope`,
`head_condition`, `head_condition_verified`, `crack_severity`,
`crack_severity_verified`, `abnormal_proportions`,
`abnormal_proportions_verified`, and `mask_manually_verified`.

A grade should have `verification_status: "verified"`, an annotation source
and reference, and `label_scope: "annotator_verified_whole_fish_grade"` only
when that verification actually exists. Missing optional labels stay null.
An instance identifier is not a physical specimen identifier. Do not assign a
test derivative to train, and keep all known captures of a specimen together.
The exporter checks source identities transitively and quarantines conflicts.
Unknown identities do not establish independence. The existing frozen
calibration references are exported separately with their original provenance.
