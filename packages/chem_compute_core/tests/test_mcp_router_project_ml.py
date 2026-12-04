from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from pathlib import Path

import pytest
from _mcp_router_cases import expected_router_run_directory
from _mcp_router_cases import router_project_identity as router_project_identity
from _mcp_router_helpers import load_chem_mcp_server, load_mcp_module, router_stub_result


def test_compute_router_project_ml_prepare_normalizes_local_weight_path_and_preserves_uri(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    external_weights = tmp_path / "models" / "mace.pt"
    external_weights.parent.mkdir()
    external_weights.write_bytes(b"model fixture")
    delegated: list[dict[str, object]] = []

    def delegate_tool(**kwargs):
        delegated.append(kwargs)
        return router_stub_result(mcp_server, kwargs, {"status": "ok"})

    monkeypatch.setattr(load_mcp_module('mcp_lifecycle_preflight'), "lifecycle_delegate_tool", delegate_tool)
    monkeypatch.setattr(load_mcp_module('mcp_project_adapters'), "lifecycle_delegate_tool", delegate_tool)
    monkeypatch.setattr(load_mcp_module('mcp_project_preparation'), "lifecycle_delegate_tool", delegate_tool)

    local_result = mcp_server.chem_compute_project_prepare(
        {
            "project_root": str(project_root),
            "task_id": "ml-local-weight",
            "engine": "ml",
            "backend": "local",
            "model": "mace",
            "weight_ref": str(external_weights),
        }
    )
    uri_result = mcp_server.chem_compute_project_prepare(
        {
            "project_root": str(project_root),
            "task_id": "ml-uri-weight",
            "engine": "ml",
            "backend": "local",
            "model": "mace",
            "weight_ref": "artifact://models/mace-v1",
        }
    )

    assert local_result["status"] == "ok"
    assert local_result["execution_allowed"] is True
    assert delegated[0]["arguments"]["weight_ref"] == str(external_weights.resolve())
    assert uri_result["status"] == "ok"
    assert uri_result["execution_allowed"] is True
    assert delegated[1]["arguments"]["weight_ref"] == "artifact://models/mace-v1"


def test_compute_router_project_ml_prepare_preserves_parameters_resources_and_task_id(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    delegated: list[dict[str, object]] = []

    def delegate_tool(**kwargs):
        delegated.append(kwargs)
        return router_stub_result(mcp_server, kwargs, {"status": "ok"})

    monkeypatch.setattr(load_mcp_module('mcp_lifecycle_preflight'), "lifecycle_delegate_tool", delegate_tool)
    monkeypatch.setattr(load_mcp_module('mcp_project_adapters'), "lifecycle_delegate_tool", delegate_tool)
    monkeypatch.setattr(load_mcp_module('mcp_project_preparation'), "lifecycle_delegate_tool", delegate_tool)

    result = mcp_server.chem_compute_project_prepare(
        {
            "project_root": str(project_root),
            "task_id": "ml-project-task",
            "engine": "ml",
            "backend": "local",
            "model": "mace",
            "weight_ref": "weights/mace.pt",
            "parameters": {"batch_size": 8},
            "resources": {"nodes": 1},
            "preflight_arguments": {
                "model": "sevennet",
                "weight_ref": "weights/sevennet.pt",
                "parameters": {"batch_size": 4},
                "resources": {"nodes": 2},
                "task_id": "nested-task-must-not-win",
            },
        }
    )

    assert result["status"] == "ok"
    assert delegated[0]["tool"] == "mlip_runtime_profile"
    assert delegated[0]["arguments"]["model"] == "sevennet"
    assert delegated[0]["arguments"]["weight_ref"] == str(
        (project_root / "weights" / "sevennet.pt").resolve()
    )
    assert delegated[0]["arguments"]["parameters"] == {"batch_size": 4}
    assert delegated[0]["arguments"]["resources"] == {"nodes": 2}
    assert delegated[0]["arguments"]["task_id"] == "ml-project-task"


def test_compute_router_project_ml_prepare_schema_accepts_model_and_weight_context(
    tmp_path: Path,
    monkeypatch,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    weight = project_root / "weights" / "mace.pt"
    weight.parent.mkdir()
    weight.write_bytes(b"synthetic model metadata fixture; never loaded")
    handoff = tmp_path / "local-model-handoff.json"
    handoff.write_text(json.dumps({
        "environments": [{"id": "fixture", "python": sys.executable}],
        "models": [{"id": "mace.fixture", "family": "mace", "subfamily": "generic",
                    "environment": "fixture", "weight_path": str(weight),
                    "weight_sha256": hashlib.sha256(weight.read_bytes()).hexdigest(),
                    "installation_receipt": "synthetic-profile"}],
        "native_tools": [],
    }))
    config = tmp_path / "local-models.json"
    config.write_text(json.dumps({"handoff_path": str(handoff)}))
    monkeypatch.setenv("CHEM_LOCAL_MODELS_CONFIG", str(config))

    result = mcp_server.chem_compute_project_prepare(
        {
            "project_root": str(project_root),
            "task_id": "ml-schema-context",
            "engine": "ml",
            "backend": "local",
            "model": "mace",
            "weight_ref": "weights/mace.pt",
            "parameters": {"batch_size": 8},
            "resources": {"nodes": 1},
        }
    )

    assert result["status"] == "ok", result
    assert result["execution_allowed"] is True


def test_compute_router_project_ml_submit_execute_does_not_default_to_dry_run(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    delegated: list[dict[str, object]] = []

    def delegate_tool(**kwargs):
        delegated.append(kwargs)
        return router_stub_result(mcp_server, kwargs, {"status": "ok"})

    monkeypatch.setattr(load_mcp_module('mcp_lifecycle_preflight'), "lifecycle_delegate_tool", delegate_tool)
    monkeypatch.setattr(load_mcp_module('mcp_lifecycle_submit'), "lifecycle_delegate_tool", delegate_tool)
    monkeypatch.setattr(load_mcp_module('mcp_project_adapters'), "lifecycle_delegate_tool", delegate_tool)
    monkeypatch.setattr(load_mcp_module('mcp_project_preparation'), "lifecycle_delegate_tool", delegate_tool)

    result = mcp_server.chem_compute_project_submit(
        {
            "project_root": str(project_root),
            "task_id": "ml-01",
            "engine": "ml",
            "backend": "local",
            "manifest_path": str(project_root / "manifest.json"),
            "execute": True,
        }
    )

    assert result["status"] == "ok"
    assert delegated[0]["tool"] == "mlip_score_structure"
    assert delegated[0]["arguments"]["execution_site"] == "local"
    assert delegated[0]["arguments"]["dry_run"] is False


def test_compute_router_project_ml_remote_submit_rejects_relative_manifest_path(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()

    monkeypatch.setattr(
        load_mcp_module('mcp_lifecycle_preflight'),
        "lifecycle_delegate_tool",
        lambda **kwargs: pytest.fail("relative remote ML manifest must be rejected"),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_lifecycle_submit'),
        "lifecycle_delegate_tool",
        lambda **kwargs: pytest.fail("relative remote ML manifest must be rejected"),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_project_adapters'),
        "lifecycle_delegate_tool",
        lambda **kwargs: pytest.fail("relative remote ML manifest must be rejected"),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_project_preparation'),
        "lifecycle_delegate_tool",
        lambda **kwargs: pytest.fail("relative remote ML manifest must be rejected"),
    )

    result = mcp_server.chem_compute_project_submit(
        {
            "project_root": str(project_root),
            "task_id": "ml-relative-manifest",
            "engine": "ml",
            "backend": "remote",
            "target": "yzw-cluster",
            "manifest_path": "batch.json",
            "execute": False,
        }
    )

    assert result["status"] == "blocked"
    assert result["execution_allowed"] is False
    assert result["blockers"] == ["manifest_path_absolute_required"]


def test_compute_router_project_ml_remote_collect_rejects_nested_relative_manifest_path(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()

    monkeypatch.setattr(
        load_mcp_module('mcp_lifecycle_collect'),
        "lifecycle_delegate_tool",
        lambda **kwargs: pytest.fail("relative remote ML manifest must be rejected"),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_project_adapters'),
        "lifecycle_delegate_tool",
        lambda **kwargs: pytest.fail("relative remote ML manifest must be rejected"),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_project_results'),
        "lifecycle_delegate_tool",
        lambda **kwargs: pytest.fail("relative remote ML manifest must be rejected"),
    )

    result = mcp_server.chem_compute_project_collect(
        {
            "project_root": str(project_root),
            "task_id": "ml-relative-collect-manifest",
            "engine": "ml",
            "backend": "remote",
            "target": "yzw-cluster",
            "collect_arguments": {"manifest_path": "batch.json"},
            "execute": False,
        }
    )

    assert result["status"] == "blocked"
    assert result["execution_allowed"] is False
    assert result["blockers"] == ["manifest_path_absolute_required"]


def test_compute_router_project_ml_remote_collect_preserves_absolute_nested_manifest_path(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    delegated: list[dict[str, object]] = []

    def delegate_tool(**kwargs):
        delegated.append(kwargs)
        return router_stub_result(mcp_server, kwargs, {"status": "ok"})

    monkeypatch.setattr(load_mcp_module('mcp_lifecycle_collect'), "lifecycle_delegate_tool", delegate_tool)
    monkeypatch.setattr(load_mcp_module('mcp_project_adapters'), "lifecycle_delegate_tool", delegate_tool)
    monkeypatch.setattr(load_mcp_module('mcp_project_results'), "lifecycle_delegate_tool", delegate_tool)

    remote_manifest = "/remote/project/batch.json"
    result = mcp_server.chem_compute_project_collect(
        {
            "project_root": str(project_root),
            "task_id": "ml-absolute-collect-manifest",
            "engine": "ml",
            "backend": "remote",
            "target": "yzw-cluster",
            "collect_arguments": {"manifest_path": remote_manifest},
            "execute": False,
        }
    )

    assert result["status"] == "ok"
    assert delegated[0]["tool"] == "mlip_collect_batch_results"
    assert delegated[0]["arguments"]["manifest_path"] == remote_manifest


def test_compute_router_project_ml_submit_preserves_parameters_resources_and_task_id(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    remote_root = "/home/gengzi/apps/mlip_runtime/project/ml"
    evidence_root = tmp_path / "evidence"
    evidence_root.mkdir()
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(evidence_root))
    lease = load_mcp_module("servers.authorization").authorization_create_project_lease({
        "project_root": str(project_root),
        "evidence_root": str(evidence_root),
        "target": "yzw-cluster",
        "remote_root": remote_root,
        "engines": ["ml"],
        "allowed_operations": ["submit"],
        "resource_budget": "max_nodes=2 max_ntasks=2",
        "walltime_budget": "max_walltime=00:10:00",
        "ttl_seconds": 3600,
    })
    delegated: list[dict[str, object]] = []

    def delegate_tool(**kwargs):
        delegated.append(kwargs)
        return router_stub_result(mcp_server, kwargs, {"status": "ok"})

    monkeypatch.setattr(load_mcp_module('mcp_lifecycle_preflight'), "lifecycle_delegate_tool", delegate_tool)
    monkeypatch.setattr(load_mcp_module('mcp_lifecycle_submit'), "lifecycle_delegate_tool", delegate_tool)
    monkeypatch.setattr(load_mcp_module('mcp_project_adapters'), "lifecycle_delegate_tool", delegate_tool)
    monkeypatch.setattr(load_mcp_module('mcp_project_preparation'), "lifecycle_delegate_tool", delegate_tool)

    result = mcp_server.chem_compute_project_submit(
        {
            "project_root": str(project_root),
            "task_id": "ml-project-task",
            "engine": "ml",
            "backend": "remote",
            "target": "yzw-cluster",
            "project_lease_path": lease["lease_path"],
            "manifest_path": remote_root + "/manifest.json",
            "parameters": {"batch_size": 8},
            "resources": {"nodes": 1, "ntasks": 2},
            "submit_arguments": {
                "parameters": {"batch_size": 4},
                "resources": {"nodes": 2},
                "task_id": "nested-task-must-not-win",
            },
            "execute": True,
        }
    )

    assert result["status"] == "ok", json.dumps(result, indent=2, default=str)
    assert delegated[0]["tool"] == "mlip_submit_batch"
    assert delegated[0]["arguments"]["parameters"] == {"batch_size": 4}
    assert delegated[0]["arguments"]["resources"] == {"nodes": 2}
    assert delegated[0]["arguments"]["task_id"] == "ml-project-task"


@pytest.mark.parametrize("engine", ["vasp", "gaussian"])
def test_compute_router_project_submit_preserves_lifecycle_fields_for_engine(
    monkeypatch,
    tmp_path: Path,
    engine: str,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    delegated: list[dict[str, object]] = []

    def fake_submit(arguments: dict[str, object]) -> dict[str, object]:
        delegated.append(arguments)
        return {"status": "planned", "side_effects_executed": False}

    monkeypatch.setattr(load_mcp_module('mcp_project_submission'), "chem_compute_real_run_submit", fake_submit)

    expected_identity = {
        "INCAR": {"sha256": "a" * 64, "bytes": 20},
        "POSCAR": {"sha256": "b" * 64, "bytes": 30},
        "KPOINTS": {"sha256": "c" * 64, "bytes": 40},
        "POTCAR": {"sha256": "d" * 64, "bytes": 50},
        "candidate-source.json": {"sha256": "e" * 64, "bytes": 60},
    }

    result = mcp_server.chem_compute_project_submit(
        {
            "project_root": str(project_root),
            "task_id": "project-lifecycle-task",
            "engine": engine,
            "backend": "local",
            "parameters": {"top_level": True},
            "resources": {"nodes": 1},
            **({"expected_input_identity": expected_identity} if engine == "vasp" else {}),
            "submit_arguments": {
                "project_root": str(tmp_path / "wrong-project"),
                "workdir": str(tmp_path / "wrong-workdir"),
                "backend": "remote",
                "parameters": {"nested": True},
                "resources": {"nodes": 2},
                "task_id": "nested-task-must-not-win",
            },
            "execute": False,
        }
    )

    assert result["status"] == "planned"
    assert delegated[0]["parameters"] == {"nested": True}
    assert delegated[0]["resources"] == {"nodes": 2}
    assert delegated[0]["task_id"] == "project-lifecycle-task"
    assert delegated[0]["submit_arguments"]["parameters"] == {"nested": True}
    assert delegated[0]["submit_arguments"]["resources"] == {"nodes": 2}
    assert delegated[0]["submit_arguments"]["task_id"] == "project-lifecycle-task"
    assert delegated[0]["submit_arguments"]["project_root"] == str(project_root.resolve())
    assert delegated[0]["submit_arguments"]["workdir"] == str(
        expected_router_run_directory(
            project_root,
            task_id="project-lifecycle-task",
            engine=engine,
        )
    )
    assert delegated[0]["submit_arguments"]["backend"] == "local"
    if engine == "vasp":
        assert delegated[0]["expected_input_identity"] == expected_identity


def test_project_facade_nested_resources_preserve_top_level_walltime(
    tmp_path: Path,
) -> None:
    project_root = tmp_path / "project"
    project_root.mkdir()
    composed, error = load_mcp_module('mcp_project_context')._project_facade_compose_arguments(
        {
            "project_root": str(project_root),
            "task_id": "walltime-task",
            "engine": "vasp",
            "backend": "remote",
            "remote_root": "/scratch/project",
            "remote_workdir": "/scratch/project/walltime-task",
            "resources": {
                "nodes": 1,
                "whole_node": True,
                "max_ntasks": 64,
                "walltime": "UNLIMITED",
                "partition": "64cores",
            },
            "submit_arguments": {
                "resources": {
                    "nodes": 1,
                    "whole_node": True,
                    "max_ntasks": 64,
                    "partition": "64cores",
                }
            },
        },
        project_root=project_root,
        task_id="walltime-task",
        workdir=project_root / ".chem-compute" / "tasks" / "walltime-task",
        backend="remote",
        nested_key="submit_arguments",
    )

    assert error is None
    assert composed["submit_arguments"]["resources"]["walltime"] == "UNLIMITED"


def test_project_facade_nested_preflight_cannot_replace_remote_root(tmp_path: Path) -> None:
    project_root = tmp_path / "project"
    project_root.mkdir()
    composed, error = load_mcp_module('mcp_project_context')._project_facade_compose_arguments(
        {
            "project_root": str(project_root),
            "task_id": "remote-root-task",
            "engine": "vasp",
            "backend": "remote",
            "remote_root": "/scratch/project",
            "remote_workdir": "/scratch/project/formal/remote-root-task",
            "preflight_arguments": {
                "remote_root": "/scratch/other-project",
                "remote_workdir": "/scratch/other-project/escape",
            },
        },
        project_root=project_root,
        task_id="remote-root-task",
        workdir=project_root / ".chem-compute" / "tasks" / "remote-root-task",
        backend="remote",
        nested_key="preflight_arguments",
    )

    assert error is None
    assert composed["remote_root"] == "/scratch/project"
    assert composed["preflight_arguments"]["remote_root"] == "/scratch/project"
    assert composed["preflight_arguments"]["remote_workdir"] == "/scratch/project/formal/remote-root-task"


def test_compute_router_project_submit_preserves_expected_input_identity(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    expected_identity = {
        "INCAR": {"sha256": "a" * 64, "bytes": 20},
        "POSCAR": {"sha256": "b" * 64, "bytes": 30},
        "KPOINTS": {"sha256": "c" * 64, "bytes": 40},
        "POTCAR": {"sha256": "d" * 64, "bytes": 50},
        "candidate-source.json": {"sha256": "e" * 64, "bytes": 60},
    }
    delegated: list[dict[str, object]] = []

    def fake_submit(arguments: dict[str, object]) -> dict[str, object]:
        delegated.append(arguments)
        return {"status": "planned", "side_effects_executed": False}

    monkeypatch.setattr(load_mcp_module('mcp_project_submission'), "chem_compute_real_run_submit", fake_submit)
    result = mcp_server.chem_compute_project_submit(
        {
            "project_root": str(project_root),
            "task_id": "project-input-identity-task",
            "engine": "vasp",
            "backend": "local",
            "expected_input_identity": expected_identity,
            "execute": False,
        }
    )

    assert result["status"] == "planned"
    assert delegated[0]["expected_input_identity"] == expected_identity


@pytest.mark.parametrize("engine", ["vasp", "gaussian"])
def test_compute_router_project_collect_preserves_lifecycle_fields_for_engine(
    monkeypatch,
    tmp_path: Path,
    engine: str,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    delegated: list[dict[str, object]] = []

    def fake_collect(arguments: dict[str, object]) -> dict[str, object]:
        delegated.append(arguments)
        return {"status": "planned", "side_effects_executed": False}

    monkeypatch.setattr(load_mcp_module('mcp_project_results'), "chem_compute_real_run_collect", fake_collect)

    result = mcp_server.chem_compute_project_collect(
        {
            "project_root": str(project_root),
            "task_id": "project-lifecycle-task",
            "engine": engine,
            "backend": "local",
            "parameters": {"temperature_k": 300},
            "resources": {"nodes": 2},
            "collect_arguments": {
                "project_root": str(tmp_path / "wrong-project"),
                "workdir": str(tmp_path / "wrong-workdir"),
                "backend": "remote",
                "parameters": {"temperature_k": 280},
                "resources": {"nodes": 1},
                "task_id": "nested-task-must-not-win",
            },
            "execute": False,
        }
    )

    assert result["status"] == "planned"
    assert delegated[0]["parameters"] == {"temperature_k": 280}
    assert delegated[0]["resources"] == {"nodes": 1}
    assert delegated[0]["task_id"] == "project-lifecycle-task"
    assert delegated[0]["collect_arguments"]["project_root"] == str(project_root.resolve())
    assert delegated[0]["collect_arguments"]["workdir"] == str(
        expected_router_run_directory(
            project_root,
            task_id="project-lifecycle-task",
            engine=engine,
        )
    )
    assert delegated[0]["collect_arguments"]["backend"] == "local"
    assert delegated[0]["collect_arguments"]["parameters"] == {"temperature_k": 280}
    assert delegated[0]["collect_arguments"]["resources"] == {"nodes": 1}
    assert delegated[0]["collect_arguments"]["task_id"] == "project-lifecycle-task"


def test_compute_router_project_submit_schema_accepts_parameters_and_resources() -> None:
    mcp_server = load_chem_mcp_server()
    spec = next(
        tool
        for tool in mcp_server.build_tools("compute").values()
        if tool.name == "chem_compute_project_submit"
    )

    properties = spec.input_schema["properties"]
    assert properties["parameters"] == {"type": "object"}
    assert properties["resources"]["type"] == "object"
    assert "Explicit Slurm resources." in properties["resources"]["description"]


def test_compute_router_project_ml_submit_reuses_project_lease(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    authorization = importlib.import_module("servers.authorization")
    project_root = tmp_path / "project"
    project_root.mkdir()
    evidence_root = tmp_path / "evidence"
    evidence_root.mkdir()
    lease = authorization.authorization_create_project_lease(
        {
            "project_root": str(project_root),
            "evidence_root": str(evidence_root),
            "target": "yzw-cluster",
            "remote_root": "/home/gengzi/apps/mlip_runtime/project",
            "engines": ["ml"],
            "allowed_operations": ["submit", "collect"],
            "resource_budget": "max_nodes=1 max_ntasks=1",
            "walltime_budget": "max_walltime=00:10:00",
            "ttl_seconds": 3600,
        }
    )
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(evidence_root))
    monkeypatch.setenv("CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT", str(lease["ticket_root"]))
    lease_check = authorization.authorization_check_project_lease(
        {
            "lease_path": str(lease["lease_path"]),
            "project_root": str(project_root),
            "target": "yzw-cluster",
            "engine": "ml",
            "operation": "submit",
            "remote_paths": ["/home/gengzi/apps/mlip_runtime/project/ml/batch.json"],
        }
    )
    assert lease_check["status"] == "authorized", lease_check
    delegated: list[dict[str, object]] = []

    def delegate_tool(**kwargs):
        delegated.append(kwargs)
        return router_stub_result(mcp_server, kwargs, {"status": "ok"})

    monkeypatch.setattr(load_mcp_module('mcp_lifecycle_preflight'), "lifecycle_delegate_tool", delegate_tool)
    monkeypatch.setattr(load_mcp_module('mcp_lifecycle_submit'), "lifecycle_delegate_tool", delegate_tool)
    monkeypatch.setattr(load_mcp_module('mcp_project_adapters'), "lifecycle_delegate_tool", delegate_tool)
    monkeypatch.setattr(load_mcp_module('mcp_project_preparation'), "lifecycle_delegate_tool", delegate_tool)

    result = mcp_server.chem_compute_project_submit(
        {
            "project_root": str(project_root),
            "task_id": "ml-lease-task",
            "engine": "ml",
            "backend": "remote",
            "target": "yzw-cluster",
            "project_lease_path": str(lease["lease_path"]),
            "manifest_path": "/home/gengzi/apps/mlip_runtime/project/ml/batch.json",
            "execute": True,
        }
    )

    assert result["status"] == "ok", json.dumps(result, indent=2, default=str)
    assert result["execution_allowed"] is True
    assert result["project_authorization"]["status"] == "authorized"
    assert result["project_authorization"]["lease_path"] == str(lease["lease_path"])
    assert delegated[0]["server"] == "mlip"
    assert delegated[0]["tool"] == "mlip_submit_batch"
    assert delegated[0]["arguments"]["manifest_path"] == (
        "/home/gengzi/apps/mlip_runtime/project/ml/batch.json"
    )
    assert delegated[0]["arguments"]["project_lease_path"] == str(lease["lease_path"])
    assert "authorization_ticket_path" not in delegated[0]["arguments"]
    assert delegated[0]["arguments"]["dry_run"] is False


def test_compute_router_project_ml_submit_projects_nested_remote_execution_flag(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()

    monkeypatch.setattr(
        load_mcp_module('mcp_lifecycle_preflight'),
        "lifecycle_delegate_tool",
        lambda **kwargs: router_stub_result(
            mcp_server,
            kwargs,
            {"status": "ok", "remote_execution": {"status": "completed"}},
        ),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_lifecycle_submit'),
        "lifecycle_delegate_tool",
        lambda **kwargs: router_stub_result(
            mcp_server,
            kwargs,
            {"status": "ok", "remote_execution": {"status": "completed"}},
        ),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_project_adapters'),
        "lifecycle_delegate_tool",
        lambda **kwargs: router_stub_result(
            mcp_server,
            kwargs,
            {"status": "ok", "remote_execution": {"status": "completed"}},
        ),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_project_preparation'),
        "lifecycle_delegate_tool",
        lambda **kwargs: router_stub_result(
            mcp_server,
            kwargs,
            {"status": "ok", "remote_execution": {"status": "completed"}},
        ),
    )

    result = mcp_server.chem_compute_project_submit(
        {
            "project_root": str(project_root),
            "task_id": "ml-executed",
            "engine": "ml",
            "backend": "local",
            "manifest_path": "ml-executed.json",
            "execute": True,
        }
    )

    assert result["status"] == "ok"
    assert result["execution_allowed"] is True
    assert result["execute_requested"] is True
    assert result["execution_performed"] is True


def test_compute_router_project_ml_collect_reuses_project_lease(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    authorization = importlib.import_module("servers.authorization")
    project_root = tmp_path / "project"
    project_root.mkdir()
    evidence_root = tmp_path / "evidence"
    evidence_root.mkdir()
    lease = authorization.authorization_create_project_lease(
        {
            "project_root": str(project_root),
            "evidence_root": str(evidence_root),
            "target": "yzw-cluster",
            "remote_root": "/home/gengzi/apps/mlip_runtime/project",
            "engines": ["ml"],
            "allowed_operations": ["submit", "collect"],
            "resource_budget": "max_nodes=1 max_ntasks=1",
            "walltime_budget": "max_walltime=00:10:00",
            "ttl_seconds": 3600,
        }
    )
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(evidence_root))
    monkeypatch.setenv("CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT", str(lease["ticket_root"]))
    delegated: list[dict[str, object]] = []

    def delegate_tool(**kwargs):
        delegated.append(kwargs)
        return router_stub_result(mcp_server, kwargs, {"status": "ok"})

    monkeypatch.setattr(load_mcp_module('mcp_lifecycle_collect'), "lifecycle_delegate_tool", delegate_tool)
    monkeypatch.setattr(load_mcp_module('mcp_project_adapters'), "lifecycle_delegate_tool", delegate_tool)
    monkeypatch.setattr(load_mcp_module('mcp_project_results'), "lifecycle_delegate_tool", delegate_tool)

    result = mcp_server.chem_compute_project_collect(
        {
            "project_root": str(project_root),
            "task_id": "ml-lease-task",
            "engine": "ml",
            "backend": "remote",
            "target": "yzw-cluster",
            "project_lease_path": str(lease["lease_path"]),
            "manifest_path": "/home/gengzi/apps/mlip_runtime/project/ml/batch.json",
            "execute": True,
        }
    )

    assert result["status"] == "ok", json.dumps(result, indent=2, default=str)
    assert result["execution_allowed"] is True
    assert result["project_authorization"]["status"] == "authorized"
    assert result["project_authorization"]["lease_path"] == str(lease["lease_path"])
    assert delegated[0]["server"] == "mlip"
    assert delegated[0]["tool"] == "mlip_collect_batch_results"
    assert delegated[0]["arguments"]["manifest_path"] == (
        "/home/gengzi/apps/mlip_runtime/project/ml/batch.json"
    )
    assert delegated[0]["arguments"]["project_lease_path"] == str(lease["lease_path"])
    assert "authorization_ticket_path" not in delegated[0]["arguments"]
    assert delegated[0]["arguments"]["dry_run"] is False


def test_compute_router_project_facade_routes_non_vasp_status_and_ml_collect(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    delegated: list[dict[str, object]] = []

    def delegate_tool(**kwargs):
        delegated.append(kwargs)
        return router_stub_result(mcp_server, kwargs, {"status": "ok"})

    monkeypatch.setattr(load_mcp_module('mcp_lifecycle_collect'), "lifecycle_delegate_tool", delegate_tool)
    monkeypatch.setattr(load_mcp_module('mcp_lifecycle_status'), "lifecycle_delegate_tool", delegate_tool)
    monkeypatch.setattr(load_mcp_module('mcp_project_adapters'), "lifecycle_delegate_tool", delegate_tool)
    monkeypatch.setattr(load_mcp_module('mcp_project_analysis_ports'), "lifecycle_delegate_tool", delegate_tool)
    monkeypatch.setattr(load_mcp_module('mcp_project_results'), "lifecycle_delegate_tool", delegate_tool)

    structure_status = mcp_server.chem_compute_project_status(
        {
            "project_root": str(project_root),
            "task_id": "structure-status",
            "engine": "structure",
            "backend": "local",
        }
    )
    md_status = mcp_server.chem_compute_project_status(
        {
            "project_root": str(project_root),
            "task_id": "md-status",
            "engine": "md",
            "backend": "local",
        }
    )
    ml_status = mcp_server.chem_compute_project_status(
        {
            "project_root": str(project_root),
            "task_id": "ml-status",
            "engine": "ml",
            "backend": "local",
            "manifest_path": "manifest.json",
        }
    )
    ml_collect = mcp_server.chem_compute_project_collect(
        {
            "project_root": str(project_root),
            "task_id": "ml-collect",
            "engine": "ml",
            "backend": "local",
            "manifest_path": "manifest.json",
            "execute": False,
        }
    )

    assert structure_status["status"] == "ok"
    assert md_status["status"] == "ok"
    assert ml_status["status"] == "ok"
    assert ml_collect["status"] == "ok"
    assert [(item["server"], item["tool"]) for item in delegated] == [
        ("structure", "structure_profile"),
        ("md-engine", "md_engine_profile"),
        ("mlip", "mlip_runtime_profile"),
        ("mlip", "mlip_collect_batch_results"),
    ]
    assert delegated[-1]["arguments"]["dry_run"] is True
