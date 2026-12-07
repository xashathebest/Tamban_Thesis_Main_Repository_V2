"""Read-only research exports and fail-closed split admission.

An exported annotation instance is not a physical specimen. This module never
rewrites a ZIP, promotes its calibration snapshot, or imports its AI labels.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from zipfile import ZipFile


class ResearchArchive:
    def __init__(self, path):
        self.path = Path(path).resolve()
        self.zip = ZipFile(self.path, "r")
        self.manifest = self.read_json("manifest.json")
        self.audit = self.read_json("provenance/split_audit.json")

    def close(self):
        self.zip.close()

    def read_json(self, name):
        return json.loads(self.zip.read(name))

    def verify(self):
        failures, checked = [], 0
        for item in self.read_json("artifact_manifest.json")["artifacts"]:
            if item.get("status") != "available":
                continue
            name = item["path"]
            if name not in self.zip.namelist():
                failures.append({"path": name, "reason": "missing"})
                continue
            data = self.zip.read(name)
            checked += 1
            if len(data) != item["bytes"] or hashlib.sha256(data).hexdigest() != item["sha256"]:
                failures.append({"path": name, "reason": "hash_or_size_mismatch"})
        with self.path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        return {"verified_artifacts": checked, "failures": failures, "archive_sha256": digest}

    def records(self, role):
        rows = self.read_json(f"ground_truth/{role}/reference_records.json")
        # Consult the central audit as well as the embedded record. Neither a
        # filename nor a self-declared role is authority to bypass quarantine.
        accepted, excluded = [], []
        for row in rows:
            reasons = split_exclusions(row, self.audit, role)
            (excluded if reasons else accepted).append(
                {"research_record_id": row.get("research_record_id"), "reasons": reasons} if reasons else row)
        return accepted, excluded


def split_exclusions(row, audit, role):
    record_id = row.get("research_record_id")
    central = audit.get("records", {}).get(record_id)
    embedded = row.get("split_guard")
    if not isinstance(central, dict) or not isinstance(embedded, dict):
        return ["split_audit_record_missing"]
    reasons = []
    for guard in (central, embedded):
        if guard.get("quarantined") is not False:
            reasons.append("quarantined_or_quarantine_status_unknown")
        if guard.get("role") != role:
            reasons.append("research_role_mismatch")
    if row.get("research_role") != role:
        reasons.append("research_role_mismatch")
    if role == "calibration_reference" and not all(
            g.get("calibration_eligible_by_split") is True for g in (central, embedded)):
        reasons.append("not_authorized_for_calibration_by_split")
    for conflict in audit.get("conflicts", []):
        if record_id in conflict.get("record_ids", []):
            reasons.append("linked_source_crosses_research_roles")
    return sorted(set(reasons))


def calibration_admission(row, audit, *, confirmed_label_scope):
    """All reasons are returned; grade approval does not approve a pixel mask."""
    reasons = split_exclusions(row, audit, "calibration_reference")
    if confirmed_label_scope != "whole_fish" or row.get("label_scope") != "annotator_verified_whole_fish_grade":
        reasons.append("whole_fish_label_authority_not_confirmed")
    identity = row.get("physical_specimen_id")
    if (row.get("physical_specimen_identity_verified") is not True or not isinstance(identity, str)
            or not identity.strip() or identity.lower().startswith(("coco:", "hitl:"))):
        reasons.append("verified_physical_specimen_identity_missing")
    if row.get("mask_manually_verified") is not True:
        reasons.append("independent_mask_validation_missing")
    return sorted(set(reasons))
