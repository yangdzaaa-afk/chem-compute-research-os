from __future__ import annotations

import hashlib
from types import SimpleNamespace

import pytest
from _mcp_router_helpers import load_chem_mcp_server, load_mcp_module


@pytest.mark.parametrize("damage", [None, "changed", "missing", "symlink", "remote_potcar_changed"])
def test_frozen_three_file_prepare_reuses_only_hash_verified_remote_plan(tmp_path, monkeypatch, damage):
    load_chem_mcp_server()
    names = ("INCAR", "POSCAR", "KPOINTS")
    hashes = {}
    for name in names:
        data = (name + " original bytes\r\n").encode()
        (tmp_path / name).write_bytes(data)
        hashes[name] = hashlib.sha256(data).hexdigest()
    hashes["POTCAR"] = "a" * 64
    previous = {
        "input_sha256": "b" * 64, "local_bundle_dir": str(tmp_path), "local_hashes": hashes,
        "script_sha256": "c" * 64, "resource_plan_sha256": "d" * 64,
        "lease_id": "lease.test", "lease_scope_sha256": "e" * 64,
    }
    resource = {**previous, "authorization": {"lease_id": "lease.test"}}
    if damage == "changed":
        (tmp_path / "INCAR").write_bytes(b"changed")
    elif damage == "missing":
        (tmp_path / "KPOINTS").unlink()
    elif damage == "symlink":
        (tmp_path / "KPOINTS").unlink()
        (tmp_path / "KPOINTS").symlink_to(tmp_path / "INCAR")
    calls = []

    def recheck(arguments, *, expected_plan):
        calls.append(arguments)
        assert expected_plan["local_hashes"]["POTCAR"] == "a" * 64
        return {"status": "blocked", "can_submit": False, "blockers": ["input_hash_mismatch"]} if damage == "remote_potcar_changed" else {"status": "planned", "can_submit": True}

    monkeypatch.setattr(load_mcp_module("servers.vasp_daily"), "daily_vasp_submit", recheck)
    intent = SimpleNamespace(
        arguments={}, remote_input_sources={}, nested_preflight={}, input_bundle_arguments={},
        execute=True, remote_workdir="/scratch/task", daily_mode=True,
        previous_plan=previous, local_bundle_path=tmp_path,
    )
    result = load_mcp_module("mcp_vasp_prepare")._reuse_prepared_inputs(intent, resource)
    if damage in {"changed", "missing", "symlink"}:
        assert result is None and not calls
    else:
        checked, stages, error = result
        assert error is None and len(calls) == 1
        assert stages["remote_staging"]["reused_existing_inputs"] is True
        assert stages["readback_verified"] is (damage is None)
        assert checked["can_submit"] is (damage is None)
    assert not (tmp_path / "POTCAR").exists()
