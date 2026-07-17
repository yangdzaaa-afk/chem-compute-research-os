import importlib
import importlib.util

import chem_compute_core as core


def test_runner_gap_audit_separates_local_preview_from_remote_execution() -> None:
    spec = importlib.util.find_spec("chem_compute_core._runner_gap_audit")
    assert spec is not None, "runner gap audit module must exist"

    audit_module = importlib.import_module("chem_compute_core._runner_gap_audit")
    findings = {
        finding.capability_id: finding
        for finding in audit_module.audit_runner_gaps()
    }

    assert set(findings) == {
        "runner_port_contract",
        "local_noop_runner",
        "execution_attempt_lifecycle",
        "remote_execution_adapter",
        "recovery_and_cancellation",
    }

    assert findings["runner_port_contract"].owner_package == "chem_compute_core"
    assert findings["runner_port_contract"].status == audit_module.RunnerGapStatus.IMPLEMENTED
    assert findings["runner_port_contract"].missing_capabilities == ()
    assert findings["runner_port_contract"].next_task == "PROM-T0022"
    assert {"collect", "cancel", "timeout classification"}.issubset(
        findings["runner_port_contract"].implemented_capabilities
    )

    assert findings["local_noop_runner"].status == audit_module.RunnerGapStatus.PARTIAL
    assert findings["local_noop_runner"].side_effect_level == "P2"
    assert "external_compute=false" in findings["local_noop_runner"].notes

    assert findings["remote_execution_adapter"].owner_package == "chem_compute_ops"
    assert findings["remote_execution_adapter"].status == audit_module.RunnerGapStatus.PARTIAL
    assert findings["remote_execution_adapter"].requires_authorization is True
    assert "authorized real runner lifecycle validation" in (
        findings["remote_execution_adapter"].missing_capabilities
    )
    assert findings["remote_execution_adapter"].next_task == "PROM-T0022"

    assert findings["recovery_and_cancellation"].status == audit_module.RunnerGapStatus.PARTIAL
    assert findings["recovery_and_cancellation"].next_task == "PROM-T0022"

    for finding in findings.values():
        assert finding.source_anchors

    assert "audit_runner_gaps" not in core.__all__
    assert not hasattr(core, "audit_runner_gaps")
