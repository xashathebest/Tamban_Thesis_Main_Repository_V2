"""Source identity checks shared by blind collection, fitting and policy studies."""

ROLES = {"train": "reference", "learning_train": "reference", "calibration_reference": "reference",
         "valid": "validation", "validation": "validation", "test": "test", "held_out_test": "test"}


def check_partition(rows, *, require_grouping=False):
    """Check *before* filtering, including quarantined and ungradable observations.

    Related frames must use the same capture group for grouped reference CV.
    Rotation/reflection hashes suggest possible duplicates, never independence.
    """
    seen, hashes = {}, {}
    for row in rows:
        role = ROLES.get(row.get("source_split"))
        if not role:
            continue  # The fitting/collection caller rejects unknown candidate roles.
        group = row.get("capture_group")
        keys = [("capture", group), ("file", row.get("image_sha256")),
                ("annotation", row.get("specimen_id")), ("physical fish", row.get("physical_specimen_id")),
                ("derivative family", row.get("derivative_family"))]
        for pixels in (row.get("pixel_sha256"), (row.get("mask_metadata") or {}).get("frame_pixels_sha256")):
            keys.append(("decoded image", pixels))

        def compare(other, kind):
            if other[0] != role:
                raise ValueError(f"{kind} crosses calibration/holdout splits")
            if require_grouping and other[1] != group:
                raise ValueError(f"{kind} spans capture groups. Group related frames together.")

        for kind, value in keys:
            if value:
                key = (kind, str(value).strip().casefold())
                compare(seen.setdefault(key, (role, group)), kind)
        digest = row.get("image_sha256")
        if not row.get("fingerprints") or digest in hashes:
            continue
        current = {int(h, 16) for h in row["fingerprints"]}
        for previous, other in hashes.values():
            if other != (role, group) and any((x ^ y).bit_count() <= 4 for x in current for y in previous):
                compare(other, "Possible near duplicate")
        hashes[digest] = current, (role, group)
