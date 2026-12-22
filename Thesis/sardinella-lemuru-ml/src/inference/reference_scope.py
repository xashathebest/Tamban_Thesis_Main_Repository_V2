"""Reject legacy part-label imports even if an old export called them whole-fish truth."""


def part_only_reference(row):
    return (row.get("source_kind") == "annotated_dataset"
            or any(str(row.get(key, "")).casefold().startswith("coco:")
                   for key in ("specimen_id", "instance_reference_id"))
            or row.get("label_scope") == "independent_part_grades")
