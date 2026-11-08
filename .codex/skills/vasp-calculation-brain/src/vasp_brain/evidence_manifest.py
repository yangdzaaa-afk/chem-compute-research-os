"""Check declared atom maps and displacement ledgers; never infer chemistry."""
from __future__ import annotations

import math


def audit_evidence_manifest(data: dict) -> dict:
    def invalid():
        return {"schema_version": "1", "status": "requires_review",
                "findings": [{"code": "MANIFEST_SCHEMA_INVALID", "subject": "manifest"}],
                "scientific_acceptance": "calling_model_review_required"}

    if not isinstance(data, dict) or not isinstance(data.get("geometries", {}), dict):
        return invalid()
    if any(not isinstance(g, dict) or not isinstance(g.get("elements", []), list) or
           any(not isinstance(e, str) or not e for e in g.get("elements", []))
           for g in data.get("geometries", {}).values()):
        return invalid()
    for name, child in (("role_maps", "assignments"), ("transfers", "pairs")):
        if not isinstance(data.get(name, []), list):
            return invalid()
        for record in data.get(name, []):
            if not isinstance(record, dict) or not isinstance(record.get(child, []), list) or any(not isinstance(r, dict) for r in record.get(child, [])):
                return invalid()
            if name == "role_maps" and (not isinstance(record.get("required_roles", []), list) or
                any(not isinstance(r, str) for r in record.get("required_roles", [])) or
                not isinstance(record.get("expected_counts", {}), dict)):
                return invalid()
    if "finite_displacements" in data:
        record = data["finite_displacements"]
        if not isinstance(record, dict) or any(not isinstance(record.get(name, []), list) or
            any(not isinstance(r, dict) for r in record.get(name, [])) for name in ("expected", "observed")):
            return invalid()
    findings = []

    def flag(code, subject):
        findings.append({"code": code, "subject": subject})

    geometries = data.get("geometries", {})
    if not isinstance(geometries, dict):
        geometries = {}
        flag("GEOMETRIES_INVALID", "manifest")
    roles = data.get("role_maps", [])
    coverage = data.get("finite_displacements")
    if not roles and not data.get("transfers") and coverage is None:
        flag("EMPTY_MANIFEST", "manifest")

    def atom(geometry, index):
        elements = geometries.get(geometry, {}).get("elements", [])
        return elements[index - 1] if type(index) is int and 1 <= index <= len(elements) else None

    seen_roles = set()
    for mapping in roles:
        gid = mapping.get("geometry_id")
        required = mapping.get("required_roles", [])
        assignments = mapping.get("assignments", [])
        if gid in seen_roles:
            flag("ROLE_MAP_DUPLICATE", gid)
        seen_roles.add(gid)
        if not geometries.get(gid, {}).get("elements") or not mapping.get("evidence_ids"):
            flag("ROLE_PROVENANCE_UNKNOWN", gid)
        if not required:
            flag("REQUIRED_ROLES_UNKNOWN", gid)
        seen, counts = set(), {}
        for row in assignments:
            index, role = row.get("atom"), row.get("role")
            if type(index) is not int or index in seen or not atom(gid, index) or row.get("element") != atom(gid, index) or not role:
                flag("ROLE_ASSIGNMENT_INVALID", gid)
            if type(index) is int:
                seen.add(index)
            counts[role] = counts.get(role, 0) + 1
        for role in required:
            if not counts.get(role):
                flag("REQUIRED_ROLE_EMPTY", f"{gid}:{role}")
        for role, count in mapping.get("expected_counts", {}).items():
            if type(count) is not int or count < 0 or counts.get(role, 0) != count:
                flag("ROLE_COUNT_MISMATCH", f"{gid}:{role}")

    for transfer in data.get("transfers", []):
        src, dst = transfer.get("source_geometry_id"), transfer.get("target_geometry_id")
        pairs = transfer.get("pairs", [])
        if not pairs or not transfer.get("evidence_ids"):
            flag("TRANSFER_PROVENANCE_UNKNOWN", f"{src}->{dst}")
        seen_src, seen_dst = set(), set()
        for pair in pairs:
            a, b = pair.get("source_atom"), pair.get("target_atom")
            valid = type(a) is int and type(b) is int
            if not valid or a in seen_src or b in seen_dst or not atom(src, a) or atom(src, a) != atom(dst, b):
                flag("TRANSFER_MAPPING_INVALID", f"{src}->{dst}")
            if valid:
                seen_src.add(a)
                seen_dst.add(b)

    if coverage is not None:
        gid, settings = coverage.get("reference_geometry_id"), coverage.get("settings_id")
        if not geometries.get(gid, {}).get("elements") or not settings or not coverage.get("plan_evidence_ids"):
            flag("DISPLACEMENT_PLAN_PROVENANCE_UNKNOWN", "finite_displacements")

        def key(row):
            a, direction, amplitude = row.get("atom"), row.get("direction"), row.get("amplitude_A")
            if not atom(gid, a) or direction not in ("x", "y", "z") or type(amplitude) not in (int, float) or not math.isfinite(amplitude) or amplitude == 0:
                return None
            # Canonical float repr avoids guessing a universal amplitude tolerance.
            return (a, direction, float(amplitude))

        expected, observed = set(), set()
        for label, rows, seen in (("EXPECTED", coverage.get("expected", []), expected), ("OBSERVED", coverage.get("observed", []), observed)):
            for row in rows:
                k = key(row)
                if k is None:
                    flag("DISPLACEMENT_INVALID", label)
                    continue
                if k in seen:
                    flag("DISPLACEMENT_DUPLICATE", f"{label}:{k}")
                seen.add(k)
                if label == "OBSERVED":
                    if row.get("reference_geometry_id") != gid or row.get("settings_id") != settings:
                        flag("DISPLACEMENT_REFERENCE_MISMATCH", str(k))
                    if row.get("scf_converged") is not True or not row.get("force_evidence_ids"):
                        flag("DISPLACEMENT_FORCE_UNVERIFIED", str(k))
        if not expected:
            flag("EXPECTED_DISPLACEMENTS_EMPTY", "finite_displacements")
        for k in sorted(expected - observed):
            flag("DISPLACEMENT_MISSING", str(k))
        for k in sorted(observed - expected):
            flag("DISPLACEMENT_UNEXPECTED", str(k))

    return {"schema_version": "1", "status": "requires_review" if findings else "declared_integrity_checked",
            "findings": findings, "scientific_acceptance": "calling_model_review_required",
            "scope": "Declared maps and coverage only; does not inspect artifacts, infer roles or certify forces, geometry, Hessian or thermochemistry."}
