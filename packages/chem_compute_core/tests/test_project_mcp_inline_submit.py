from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
from _mcp_router_helpers import load_mcp_module
from test_daily_project_flow import project as project

POSCAR = "H\n1\n4 0 0\n0 4 0\n0 0 4\nH\n1\nDirect\n0 0 0\n"
INPUTS = {"INCAR": "ENCUT = 400\n", "KPOINTS": "Mesh\n0\nGamma\n1 1 1\n0 0 0\n",
          "POSCAR": POSCAR, "POTCAR": "POTCAR fixture\n"}


@pytest.mark.parametrize(
    "case", ["bundle", "compile", "preview", "check_failed", "changed_after_stage", "submit_drift"]
)
def test_vasp_inline_prepare_submit(project, monkeypatch, case):
    server, args, _ = project
    from servers import authorization, vasp, vasp_daily

    lease = authorization.authorization_create_project_lease(
        {
            **args,
            "resource_budget": "nodes<=1; ntasks<=2",
            "walltime_budget": "00:02:00",
            "ttl_seconds": 600,
            "engines": ["vasp"],
            "allowed_operations": ["prepare", "submit"],
        }
    )
    assert lease["status"] == "ok"
    bundle = Path(args["project_root"]) / "03_计算" / "Cu111_static_01"
    bundle.mkdir(parents=True)
    if case in {"compile", "preview"}:
        (bundle / "POTCAR").write_text(INPUTS["POTCAR"])
        args["input_bundle_arguments"] = {
            "poscar_content": POSCAR,
            "incar_overrides": {"ENCUT": 400},
            "kpoints": [1, 1, 1],
        }
    else:
        for name, content in INPUTS.items():
            (bundle / name).write_text(content)
    args["local_bundle_dir"] = "03_计算/Cu111_static_01"
    args["execute"] = case != "preview"
    args["background_monitor"] = False
    calls = []
    staged_identity = {}

    def delegate(*, server, tool, arguments):
        calls.append(tool)
        if tool == "vasp_input_bundle_compile":
            assert arguments["poscar_content"] == POSCAR
            assert arguments["incar_overrides"] == {"ENCUT": 400}
            assert Path(arguments["workdir"]) == bundle
            if arguments["write"]:
                for name in ("INCAR", "KPOINTS", "POSCAR"):
                    (bundle / name).write_text(INPUTS[name])
            return {"call_status": "ok", "result": {"status": "compiled" if arguments["write"] else "preview"}}
        if tool == "vasp_validate_input_set":
            if case == "check_failed":
                return {"call_status": "ok", "result": {"status": "blocked", "blockers": ["input_missing"]}}
            return {"call_status": "ok", "result": {"status": "ok"}}
        assert tool == "vasp_materialize_input_bundle"
        assert arguments["remote_workdir"] == args["remote_workdir"]
        assert Path(arguments["local_bundle_dir"]) == bundle
        for name in INPUTS:
            content = (bundle / name).read_bytes()
            staged_identity[name] = {"sha256": hashlib.sha256(content).hexdigest(), "bytes": len(content)}
        return {
            "call_status": "ok",
            "result": {
                "status": "ok",
                "readback_verified": True,
                "materialization_performed": True,
                "files": [
                    {"name": name, "sha256": fields["sha256"], "byte_size": fields["bytes"]}
                    for name, fields in staged_identity.items()
                ],
            },
        }

    def run_daily(values, *, expected_plan=None, plan_only=False):
        plan = {
            "status": "planned",
            "can_submit": True,
            "target": values["target"],
            "workdir": values["workdir"],
            "script_sha256": "7" * 64,
            "resource_plan_sha256": "8" * 64,
            "resources": values["resources"],
            "launcher": "srun",
            "module": "",
            "executable": "vasp_std",
            "authorization": {"lease_id": lease["lease_id"]},
            "lease_scope_sha256": "a" * 64,
        }
        if plan_only:
            calls.append("resource_plan")
            return plan
        assert staged_identity, "staging must precede submission preflight"
        input_identity = staged_identity
        if case == "changed_after_stage":
            input_identity = {**input_identity, "POSCAR": {"sha256": "b" * 64}}
        plan["input_sha256"] = "9" * 64
        plan["input_identity"] = input_identity
        if values["dry_run"]:
            calls.append("preflight")
            return plan
        calls.append("submit")
        assert expected_plan["input_sha256"] == plan["input_sha256"]
        assert expected_plan["resource_plan_sha256"] == plan["resource_plan_sha256"]
        assert expected_plan["script_sha256"] == plan["script_sha256"]
        assert expected_plan["lease_id"] == lease["lease_id"]
        assert values["expected_input_identity"] == staged_identity
        if case == "submit_drift":
            return {"status": "blocked", "blockers": ["prepared_input_identity_changed:POSCAR"]}
        return {**plan, "status": "submitted", "job_id": "123", "submission_performed": True}

    monkeypatch.setattr(load_mcp_module('mcp_lifecycle_preflight'), "lifecycle_delegate_tool", delegate)
    monkeypatch.setattr(load_mcp_module('mcp_lifecycle_submit'), "lifecycle_delegate_tool", delegate)
    monkeypatch.setattr(load_mcp_module('mcp_project_adapters'), "lifecycle_delegate_tool", delegate)
    monkeypatch.setattr(load_mcp_module('mcp_project_preparation'), "lifecycle_delegate_tool", delegate)
    monkeypatch.setattr(vasp_daily, "daily_vasp_submit", run_daily)
    monkeypatch.setattr(vasp, "vasp_potcar_verify_order", lambda _: {
        "status": "ok", "potcar_sha256": "c" * 64, "potcar_byte_size": 16,
        "potential_family": "PBE", "potential_mapping": {"H": "H"},
    })

    outcome = server.invoke_mcp_tool(
        "compute", "chem_compute_project_submit", server.build_tools("compute"), args
    )
    assert outcome["call_status"] == "ok", outcome
    result = outcome["payload"]
    if case == "preview":
        assert result["status"] == "planned", result
        assert calls == ["resource_plan", "vasp_input_bundle_compile"]
        assert not (bundle / "POSCAR").exists()
    elif case in {"check_failed", "changed_after_stage", "submit_drift"}:
        assert result["status"] == "blocked", result
        assert not result.get("job_id")
        assert result["blockers"]
        assert ("submit" in calls) is (case == "submit_drift")
    else:
        assert result["status"] == "submitted", result
        assert result["job_id"] == "123"
        assert result["preparation_plan"]["input_sha256"] == "9" * 64
        assert result["input_identity"] == staged_identity
        assert calls == [
            "resource_plan",
            *(["vasp_input_bundle_compile"] if case == "compile" else []),
            "vasp_validate_input_set",
            "vasp_materialize_input_bundle",
            "preflight",
            "submit",
        ]
