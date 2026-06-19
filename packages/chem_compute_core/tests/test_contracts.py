from chem_compute_core.contracts import GateResult, GateStatus, Severity
from chem_compute_core.plugin import PluginRegistry


def test_gate_result_contract() -> None:
    gate = GateResult(
        gate_id="gate.test",
        status=GateStatus.PASS,
        severity=Severity.INFO,
        message="ok",
    )
    assert gate.status == GateStatus.PASS


def test_plugin_registry_empty() -> None:
    registry = PluginRegistry()
    assert registry.list_ids() == []
