from __future__ import annotations

import copy
import hashlib

import pytest
from chem_compute_campaign.project_scientific import build_scientific_adapters
from chem_compute_ops.project_file_store import ProjectFileError, ProjectFileStore
from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore


@pytest.fixture
def files(tmp_path):
    root = tmp_path / "project"
    root.mkdir()
    (root / "POSCAR").write_text(
        "silicon\n1.0\n3 0 0\n1 3 0\n0.3 0.2 4\nSi\n2\n"
        "Selective dynamics\nDirect\n0 0 0 F F F\n0.5 0.5 0.5 T F T\n"
    )
    evidence = tmp_path / "evidence"
    return ProjectFileStore(
        root, evidence,
        durable_store=SqliteDurableStateStore(database_path=evidence / "authority.sqlite3"),
        adapters=build_scientific_adapters(),
    )


def supercell(files):
    source = files.get_structure("POSCAR")
    step = {"operation": "supercell", "parameters": {"repeat": [2, 1, 1]}}
    preview = files.preview_structure(
        "POSCAR", {"base_sha256": source["source_sha256"], "geometry": source, **step}
    )
    return source, {
        "base_sha256": source["source_sha256"],
        "geometry": preview["geometry"],
        "candidate": {"initial_geometry": source, "steps": [step]},
        "target_format": "extxyz", "save_as": "candidate.extxyz",
    }


def test_construction_preview_then_explicit_save_keeps_parent_and_binds_revision_lineage(files):
    original = (files.root / "POSCAR").read_bytes()
    source, request = supercell(files)
    assert len(request["geometry"]["symbols"]) == 4
    assert list(files.root.iterdir()) == [files.root / "POSCAR"]
    assert files.list_revisions("POSCAR") == []
    conversion = files.preview_conversion("POSCAR", request)
    assert list(files.root.iterdir()) == [files.root / "POSCAR"]
    result = files.save_structure(
        "POSCAR", {**request, "acknowledged_losses": conversion["conversion_losses"]}
    )
    assert result["saved"] and result["recording_status"] == "recorded"
    assert len(result["structure"]["positions"]) == 4
    assert (files.root / "POSCAR").read_bytes() == original
    assert result["scientific_lineage"]["source_sha256"] == source["source_sha256"]
    assert "kpoints" in result["requires_regeneration"]
    revision = files.list_revisions("candidate.extxyz")[-1]
    assert revision["metadata"]["scientific_lineage"] == result["scientific_lineage"]
    assert files.get_structure("candidate.extxyz")["source_sha256"] == hashlib.sha256(
        (files.root / "candidate.extxyz").read_bytes()
    ).hexdigest()


def test_candidate_geometry_cannot_claim_a_different_preview_lineage(files):
    _, request = supercell(files)
    request["geometry"]["positions"][0][0] += 0.2
    with pytest.raises(ProjectFileError, match="preview_changed"):
        files.save_structure("POSCAR", request)
    assert not (files.root / "candidate.extxyz").exists()


def test_explicit_coordinate_edit_after_construction_keeps_site_mapping_and_is_recorded(files):
    _, request = supercell(files)
    request["geometry"]["positions"][0][0] += 0.2
    request["candidate"]["final_edit"] = True
    losses = files.preview_conversion("POSCAR", request)["conversion_losses"]
    result = files.save_structure("POSCAR", {**request, "acknowledged_losses": losses})
    assert result["structure"]["positions"][0][0] == pytest.approx(0.2)
    assert result["scientific_lineage"]["final_edit"]["operation"] == "explicit_coordinate_cell_edit"
    assert len(result["scientific_lineage"]["steps"][0]["site_mapping"]) == 2


def test_native_edit_between_two_constructions_is_an_explicit_replay_step(files):
    _, request = supercell(files)
    modified = copy.deepcopy(request["geometry"])
    modified["positions"][0][0] += 0.2
    edit = {"operation": "coordinate_cell_edit", "parameters": {"geometry": modified}}
    next_step = {"operation": "translate", "parameters": {
        "site_ids": [modified["site_ids"][1]], "vector": [0, 0.1, 0],
    }}
    preview = files.preview_structure("POSCAR", {
        "base_sha256": request["base_sha256"], "geometry": modified, **next_step,
    })
    request["candidate"]["steps"].extend([edit, next_step])
    request["geometry"] = preview["geometry"]
    losses = files.preview_conversion("POSCAR", request)["conversion_losses"]
    saved = files.save_structure("POSCAR", {**request, "acknowledged_losses": losses})
    assert saved["structure"]["positions"][0][0] == pytest.approx(0.2)
    assert saved["scientific_lineage"]["steps"][1]["operation"] == "explicit_coordinate_cell_edit"
    assert len(saved["scientific_lineage"]["steps"]) == 3


def test_repeated_construction_preserves_explicit_properties_on_new_sites(files):
    (files.root / "custom.extxyz").write_text(
        '2\nLattice="4 0 0 0.5 4 0 0 0 4" Properties=species:S:1:pos:R:3:custom:R:1 pbc="T T T"\n'
        'Si 0 0 0 1.25\nSi 1 1 1 2.5\n'
    )
    source = files.get_structure("custom.extxyz")
    steps = [{"operation": "supercell", "parameters": {"repeat": [2, 1, 1]}},
             {"operation": "center", "parameters": {"vacuum": 3, "axis": [2]}}]
    geometry = source
    for step in steps:
        geometry = files.preview_structure("custom.extxyz", {
            "base_sha256": source["source_sha256"], "geometry": geometry, **step,
        })["geometry"]
    request = {
        "base_sha256": source["source_sha256"], "geometry": geometry,
        "candidate": {"initial_geometry": source, "steps": steps},
        "target_format": "extxyz", "save_as": "two-steps.extxyz",
    }
    losses = files.preview_conversion("custom.extxyz", request)["conversion_losses"]
    saved = files.save_structure("custom.extxyz", {**request, "acknowledged_losses": losses})
    assert saved["structure"]["metadata"]["site_properties"]["custom"] == [1.25, 2.5, 1.25, 2.5]
    assert len(saved["scientific_lineage"]["steps"]) == 2


def test_source_changed_after_preview_and_target_mismatch_preserve_inputs(files):
    _, request = supercell(files)
    with pytest.raises(ProjectFileError):
        files.save_structure("POSCAR", {**request, "save_as": "candidate.gjf"})
    assert not (files.root / "candidate.gjf").exists()
    (files.root / "POSCAR").write_bytes((files.root / "POSCAR").read_bytes() + b"\n")
    with pytest.raises(ProjectFileError) as error:
        files.preview_conversion("POSCAR", request)
    assert error.value.status_code == 409
    assert not (files.root / "candidate.extxyz").exists()


def test_site_count_changes_require_new_path_and_explicit_format(files):
    _, request = supercell(files)
    request.pop("save_as")
    with pytest.raises(ProjectFileError, match="requires_new_candidate_path"):
        files.save_structure("POSCAR", request)


def test_explicit_supercell_operation_preserves_parent_even_when_atom_count_is_unchanged(files):
    source = files.get_structure("POSCAR")
    step = {"operation": "supercell", "parameters": {"repeat": [1, 1, 1]}}
    preview = files.preview_structure(
        "POSCAR", {"base_sha256": source["source_sha256"], "geometry": source, **step}
    )
    with pytest.raises(ProjectFileError, match="requires_new_candidate_path"):
        files.save_structure("POSCAR", {
            "base_sha256": source["source_sha256"], "geometry": preview["geometry"],
            "candidate": {"initial_geometry": source, "steps": [step]},
        })


def test_real_cross_format_conversion_uses_target_writer_and_requires_loss_ack(files):
    source = files.get_structure("POSCAR")
    request = {
        "base_sha256": source["source_sha256"], "geometry": source,
        "target_format": "xyz", "save_as": "molecule.xyz",
    }
    preview = files.preview_conversion("POSCAR", request)
    assert preview["conversion_losses"]
    with pytest.raises(ProjectFileError):
        files.save_structure("POSCAR", request)
    assert not (files.root / "molecule.xyz").exists()
    result = files.save_structure(
        "POSCAR", {**request, "acknowledged_losses": preview["conversion_losses"]}
    )
    assert result["structure"]["format"] in {"xyz", "extxyz"}
    assert (files.root / "molecule.xyz").read_text().startswith("2\n")
    assert result["conversion_losses"] == preview["conversion_losses"]


def test_fractional_constraint_candidate_writes_native_selective_dynamics_and_roundtrips(files):
    source = files.get_structure("POSCAR")
    step = {
        "operation": "constraints",
        "parameters": {"site_ids": [source["site_ids"][1]], "mask": [True, False, True],
                       "basis": "fractional", "mode": "set"},
    }
    preview = files.preview_structure(
        "POSCAR", {"base_sha256": source["source_sha256"], "geometry": source, **step}
    )
    receipt = files.save_structure("POSCAR", {
        "base_sha256": source["source_sha256"], "geometry": preview["geometry"],
        "candidate": {"initial_geometry": source, "steps": [step]},
    })
    assert receipt["recording_status"] == "recorded"
    assert receipt["structure"]["constraints"][1]["mask"] == [True, False, True]
    assert (files.root / "POSCAR").read_text().splitlines()[-1].split()[3:6] == ["F", "T", "F"]


def test_sealed_structure_reports_in_place_unwritable_but_can_create_new_candidate(files):
    files.is_protected = lambda path: path == "POSCAR"
    source, request = supercell(files)
    assert source["writable"] is False
    assert source["capabilities"]["save_in_place"]["supported"] is False
    losses = files.preview_conversion("POSCAR", request)["conversion_losses"]
    saved = files.save_structure("POSCAR", {**request, "acknowledged_losses": losses})
    assert saved["saved"] and (files.root / "candidate.extxyz").exists()


def test_saved_gaussian_candidate_is_consumed_by_existing_preparation_flow(tmp_path, monkeypatch):
    from chem_compute_campaign.project_workbench import build_project_engines
    from chem_compute_ops.project_application import ProjectApplication
    from chem_compute_ops.project_execution import ProjectExecutionRuntime

    root = tmp_path / "project"
    root.mkdir()
    evidence = tmp_path / "evidence"
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(evidence))
    monkeypatch.delenv("CHEM_COMPUTE_TASK_AUTHORITY_DSN", raising=False)
    monkeypatch.delenv("CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT", raising=False)
    application = ProjectApplication(
        root, engines=build_project_engines(ProjectExecutionRuntime()),
        configuration={
            "backend": "remote", "target": "fixture", "remote_root": "/fixture/project",
            "resources": {"nodes": 1, "ntasks": 1, "mem": "1GB", "partition": "test",
                          "walltime": "00:01:00"},
        },
    )
    files = ProjectFileStore(
        root, application.authority_context["evidence_root"],
        durable_store=application.durable_store, adapters=build_scientific_adapters(),
    )
    original = "%nprocshared=1\n%mem=1GB\n#p hf/sto-3g sp\n\nH2\n\n0 1\nH 0 0 0\nH 0 0 0.74\n\n"
    (root / "source.gjf").write_text(original)
    source = files.get_structure("source.gjf")
    step = {"operation": "translate", "parameters": {"site_ids": source["site_ids"],
                                                      "vector": [0.1, 0.2, 0.3]}}
    preview = files.preview_structure(
        "source.gjf", {"base_sha256": source["source_sha256"], "geometry": source, **step}
    )
    saved = files.save_structure("source.gjf", {
        "base_sha256": source["source_sha256"], "geometry": preview["geometry"],
        "candidate": {"initial_geometry": source, "steps": [step]},
        "target_format": "gaussian-input", "save_as": "candidate.gjf",
    })
    prepared = application.call("prepare", {
        "task_id": "candidate", "engine": "gaussian", "input_file": "candidate.gjf",
        "display_name": "candidate", "remote_name": "candidate_sp", "execute": True,
    })
    assert prepared["status"] == "prepared", prepared.get("blockers")
    task = application.task("candidate")
    assert task["input_identity"]["candidate.gjf"]["sha256"] == saved["structure"]["source_sha256"]
    assert not task["job_ids"]
    assert (root / "source.gjf").read_text() == original
