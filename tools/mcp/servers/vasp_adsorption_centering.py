"""Center and recheck adsorption inputs, then publish within the existing submit guard."""

from __future__ import annotations

import base64
import hashlib
import tempfile
from pathlib import Path

from chem_compute_vasp.adsorption_centering import center_adsorption_inputs
from chem_mcp_shared import quote_linux


def centered_adsorption_preflight(arguments, preflight):
    from servers.structure_adsorption_checks import structure_adsorption_preflight

    source = Path(preflight["structure_path"])
    incar_path = source.parent / "INCAR"
    try:
        reference = arguments.get("xy_centering_reference", "adsorbate")
        if reference not in {"adsorbate", "anchors"}:
            raise ValueError("xy_centering_reference_invalid")
        anchors = arguments.get("xy_centering_anchor_indices") or (
            arguments.get("adsorption_scientific_policy") or {}
        ).get("anchor_indices")
        if reference == "anchors" and not anchors:
            raise ValueError("xy_centering_anchor_indices_required")
        normalization = center_adsorption_inputs(
            source.read_bytes().decode(), preflight["adsorbate_indices"],
            arguments.get("adsorbate_bond_pairs") or [],
            incar_path.read_bytes().decode() if incar_path.is_file() else "",
            center_indices=anchors if reference == "anchors" else None,
        )
        with tempfile.TemporaryDirectory(prefix="chem-adsorption-center-") as scratch:
            centered = Path(scratch) / "POSCAR"
            centered.write_text(normalization["files"]["POSCAR"]["content"])
            rechecked = structure_adsorption_preflight({
                **arguments, "structure_path": str(centered), "_adsorption_centering": False,
            })
    except (ValueError, OSError) as exc:
        preflight["review_reasons"].append("adsorption_centering_unavailable:" + str(exc))
        preflight["status"] = "review"
        return preflight
    normalization.update(
        source_structure_path=str(source), source_preflight_status=preflight["status"],
        original_periodic_representation=preflight["periodic_representation"],
        policy=arguments.get("xy_centering_policy", "boundary_only"), center_reference=reference,
        rechecked=True, published=False,
    )
    rechecked.update(
        structure_path=str(source), structure_representation="centered_in_memory",
        adsorption_centering=normalization,
    )
    return rechecked


def centering_submit_guard(normalization):
    """Retain original inputs and atomically replace only the already checked source bytes."""
    commands = ["(", "restore_centering_inputs() {", "  status=$?", "  if test \"$status\" != 0; then"]
    for name, change in normalization["files"].items():
        if name not in {"POSCAR", "INCAR"}:
            raise ValueError("adsorption_centering_input_name_invalid")
        backup = name + ".before-centering." + change["source_sha256"]
        commands.extend([
            f"    actual=$(sha256sum -- {quote_linux(name)}); actual=${{actual%% *}}",
            f"    if test \"$actual\" = {quote_linux(change['sha256'])}; then",
            '      restored=$(mktemp .chem-center-restore-XXXXXXXX)',
            f"      cp -p -- {quote_linux(backup)} \"$restored\" && mv -- \"$restored\" {quote_linux(name)}",
            '      rm -f -- "$restored"',
            '    fi',
        ])
    commands.extend(['  fi', '  exit "$status"', '}', 'trap restore_centering_inputs EXIT'])
    for name, change in normalization["files"].items():
        if name not in {"POSCAR", "INCAR"}:
            raise ValueError("adsorption_centering_input_name_invalid")
        data = change["content"].encode()
        if hashlib.sha256(data).hexdigest() != change["sha256"]:
            raise ValueError("adsorption_centering_content_changed")
        backup = name + ".before-centering." + change["source_sha256"]
        commands.extend([
            f"test ! -L {quote_linux(backup)}",
            f"if test ! -e {quote_linux(backup)}; then cp -pn -- {quote_linux(name)} {quote_linux(backup)}; fi",
            f"printf '%s  %s\\n' {quote_linux(change['source_sha256'])} {quote_linux(backup)} | sha256sum --status -c -",
            '( temporary=$(mktemp .chem-center-XXXXXXXX)',
            '  trap \'rm -f -- "$temporary"\' EXIT',
            f"  cp -p -- {quote_linux(name)} \"$temporary\"",
            f"  printf %s {quote_linux(base64.b64encode(data).decode())} | base64 --decode > \"$temporary\"",
            f"  printf '%s  %s\\n' {quote_linux(change['sha256'])} \"$temporary\" | sha256sum --status -c -",
            f"  mv -- \"$temporary\" {quote_linux(name)}",
            ')',
        ])
        change["backup_path"] = backup
    return [*commands, ")"]
