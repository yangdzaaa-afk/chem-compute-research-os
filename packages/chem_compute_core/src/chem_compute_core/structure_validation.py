from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from functools import lru_cache
from hashlib import sha256
from math import isclose
from typing import Any

from pydantic import ValidationError

from chem_compute_core.contracts import (
    CanonicalMolecule,
    CanonicalStructure,
    CoordinateSet,
    GateResult,
    GateStatus,
    MethodProfile,
    Quantity,
    QuantityKind,
    ReferenceState,
    Severity,
    StructureConditionSet,
    StructureUnitConversion,
    TopologyDescriptor,
    TopologyReviewPacket,
)

STRUCTURE_SCIENTIFIC_VALIDATION_CONTRACT_VERSION = (
    "chem_compute_core.structure_scientific_validation.v1"
)

_IMPLICIT_DEFAULT_VALUES = {
    "auto",
    "default",
    "implicit",
    "implicit_default",
    "infer",
    "inferred",
    "latest",
    "unspecified",
    "unversioned",
}

_QUANTITY_KIND_REFERENCE_UNITS = {
    QuantityKind.ANGLE: "radian",
    QuantityKind.CHARGE: "coulomb",
    QuantityKind.DIMENSIONLESS: "dimensionless",
    QuantityKind.ENERGY: "joule",
    QuantityKind.FORCE: "newton",
    QuantityKind.FREQUENCY: "hertz",
    QuantityKind.LENGTH: "meter",
    QuantityKind.PRESSURE: "pascal",
    QuantityKind.STRESS: "pascal",
    QuantityKind.TEMPERATURE: "kelvin",
}


def validate_topology_consistency(
    *,
    structure: CanonicalStructure,
    coordinates: CoordinateSet | None,
    topology: TopologyDescriptor | None,
    topology_review: TopologyReviewPacket | None,
) -> GateResult:
    failures: list[str] = []
    blocked: list[str] = []
    warnings: list[str] = []
    evidence_refs: list[str] = []

    try:
        checked_structure = _revalidate_structure(structure)
    except ValidationError:
        return _gate_result(
            gate_id="core.structure.topology.v1",
            label="Structure topology",
            failures=["invalid_canonical_structure_contract"],
        )
    evidence_refs.append(checked_structure.canonical_object_id)

    checked_coordinates = _revalidate_optional(
        CoordinateSet,
        coordinates,
        blocker="invalid_coordinate_set_contract",
        failures=failures,
    )
    checked_topology = _revalidate_optional(
        TopologyDescriptor,
        topology,
        blocker="invalid_topology_descriptor_contract",
        failures=failures,
    )
    checked_review = _revalidate_optional(
        TopologyReviewPacket,
        topology_review,
        blocker="invalid_topology_review_contract",
        failures=failures,
    )

    if checked_coordinates is None:
        blocked.append("missing_coordinate_set")
    else:
        evidence_refs.append(checked_coordinates.coordinate_set_id)
        if checked_structure.coordinate_ref != checked_coordinates.ref():
            failures.append("structure_coordinate_ref_mismatch")

    if checked_topology is None:
        blocked.append("missing_topology_descriptor")
    else:
        evidence_refs.append(checked_topology.topology_descriptor_id)
        if checked_structure.topology_ref is None:
            blocked.append("missing_structure_topology_ref")
        elif checked_structure.topology_ref != checked_topology.ref():
            failures.append("structure_topology_ref_mismatch")
        if checked_topology.system_ref != checked_structure.ref():
            failures.append("topology_system_ref_mismatch")
        if (
            checked_coordinates is not None
            and checked_topology.atom_count != checked_coordinates.atom_count
        ):
            failures.append("topology_atom_count_mismatch")
        if checked_topology.bond_count != len(checked_topology.bond_refs):
            failures.append("topology_bond_count_mismatch")
        if checked_topology.missing_bond_refs:
            blocked.append("topology_descriptor_has_missing_bonds")

    if checked_review is None:
        blocked.append("missing_topology_review_packet")
    else:
        evidence_refs.append(checked_review.topology_review_packet_id)
        if checked_review.system_ref != checked_structure.ref():
            failures.append("topology_review_system_ref_mismatch")
        if checked_review.missing_atoms:
            blocked.append("topology_review_has_missing_atoms")
        if checked_review.missing_bonds:
            blocked.append("topology_review_has_missing_bonds")
        _classify_review_status(
            checked_review.charge_balance_status,
            field_name="topology_charge_balance",
            failures=failures,
            blocked=blocked,
            warnings=warnings,
        )
        _classify_review_status(
            checked_review.parameterization_status,
            field_name="topology_parameterization",
            failures=failures,
            blocked=blocked,
            warnings=warnings,
        )
        if checked_review.human_review_required:
            blocked.append("topology_human_review_required")
        if checked_review.blockers:
            blocked.append("topology_review_declares_blockers")
        if checked_review.warnings:
            warnings.append("topology_review_declares_warnings")

    return _gate_result(
        gate_id="core.structure.topology.v1",
        label="Structure topology",
        failures=failures,
        blocked=blocked,
        warnings=warnings,
        evidence_refs=evidence_refs,
    )


def validate_coordinate_unit_consistency(
    *,
    structure: CanonicalStructure,
    coordinates: CoordinateSet | None,
    unit_conversions: Sequence[StructureUnitConversion],
) -> GateResult:
    failures: list[str] = []
    blocked: list[str] = []
    evidence_refs: list[str] = []

    try:
        checked_structure = _revalidate_structure(structure)
    except ValidationError:
        return _gate_result(
            gate_id="core.structure.units.v1",
            label="Structure coordinate units",
            failures=["invalid_canonical_structure_contract"],
        )
    evidence_refs.append(checked_structure.canonical_object_id)

    checked_coordinates = _revalidate_optional(
        CoordinateSet,
        coordinates,
        blocker="invalid_coordinate_set_contract",
        failures=failures,
    )
    checked_conversions: list[StructureUnitConversion] = []
    for conversion in unit_conversions:
        try:
            checked_conversions.append(
                StructureUnitConversion.model_validate(conversion.model_dump(mode="python"))
            )
        except ValidationError:
            failures.append("invalid_unit_conversion_contract")

    if checked_coordinates is None:
        blocked.append("missing_coordinate_set")
    else:
        evidence_refs.append(checked_coordinates.coordinate_set_id)
        if checked_structure.coordinate_ref != checked_coordinates.ref():
            failures.append("structure_coordinate_ref_mismatch")

    structure_unit = (checked_structure.coordinate_units or "").strip()
    if not structure_unit:
        blocked.append("missing_structure_coordinate_units")
    if checked_coordinates is not None and not checked_coordinates.unit.strip():
        blocked.append("missing_coordinate_set_units")

    if checked_coordinates is not None and structure_unit:
        try:
            registry = _unit_registry()
            source_unit = registry.Unit(checked_coordinates.unit)
            target_unit = registry.Unit(structure_unit)
        except ModuleNotFoundError:
            blocked.append("unit_validation_backend_unavailable")
        except _pint_errors():
            failures.append("invalid_coordinate_units")
        else:
            if source_unit.dimensionality != target_unit.dimensionality:
                failures.append("incompatible_coordinate_units")
            elif checked_coordinates.unit != structure_unit:
                matching = [
                    conversion
                    for conversion in checked_conversions
                    if conversion.input_unit == checked_coordinates.unit
                    and conversion.output_unit == structure_unit
                ]
                if not matching:
                    blocked.append("missing_coordinate_unit_conversion")
                elif len(matching) > 1:
                    failures.append("ambiguous_coordinate_unit_conversion")
                else:
                    conversion = matching[0]
                    evidence_refs.append(conversion.unit_conversion_id)
                    if conversion.quantity_kind != QuantityKind.LENGTH:
                        failures.append("coordinate_conversion_kind_mismatch")
                    if conversion.source_ref is None:
                        blocked.append("missing_unit_conversion_source_ref")
                    try:
                        expected_offset, expected_scale = _conversion_parameters(
                            source_unit,
                            target_unit,
                        )
                    except _pint_errors():
                        failures.append("incompatible_coordinate_units")
                    else:
                        if not isclose(
                            conversion.scale_factor,
                            expected_scale,
                            rel_tol=1.0e-12,
                            abs_tol=1.0e-15,
                        ):
                            failures.append("unit_conversion_scale_mismatch")
                        if not isclose(
                            conversion.offset,
                            expected_offset,
                            rel_tol=1.0e-12,
                            abs_tol=1.0e-15,
                        ):
                            failures.append("unit_conversion_offset_mismatch")

    return _gate_result(
        gate_id="core.structure.units.v1",
        label="Structure coordinate units",
        failures=failures,
        blocked=blocked,
        evidence_refs=evidence_refs,
    )


def validate_reference_state_completeness(
    *,
    structure: CanonicalStructure,
    reference_state: ReferenceState | None,
    condition_set: StructureConditionSet | None,
    method_profile: MethodProfile,
) -> GateResult:
    try:
        checked_structure = _revalidate_structure(structure)
        checked_profile = MethodProfile.model_validate(method_profile.model_dump(mode="python"))
    except ValidationError:
        return _gate_result(
            gate_id="core.structure.reference_state.v1",
            label="Reference state",
            failures=["invalid_structure_or_method_profile_contract"],
        )

    if reference_state is None:
        return _gate_result(
            gate_id="core.structure.reference_state.v1",
            label="Reference state",
            blocked=["missing_reference_state"],
            evidence_refs=[checked_structure.canonical_object_id],
        )

    failures: list[str] = []
    blocked: list[str] = []
    evidence_refs = [checked_structure.canonical_object_id]
    try:
        checked_reference = ReferenceState.model_validate(
            reference_state.model_dump(mode="python")
        )
    except ValidationError:
        return _gate_result(
            gate_id="core.structure.reference_state.v1",
            label="Reference state",
            failures=["invalid_reference_state_contract"],
            evidence_refs=evidence_refs,
        )
    evidence_refs.append(checked_reference.reference_state_id)

    checked_condition = _revalidate_optional(
        StructureConditionSet,
        condition_set,
        blocker="invalid_condition_set_contract",
        failures=failures,
    )
    if checked_condition is None:
        blocked.append("missing_reference_condition_set")
    else:
        evidence_refs.append(checked_condition.condition_set_id)
        if checked_structure.condition_set_ref is None:
            blocked.append("missing_structure_condition_set_ref")
        elif checked_structure.condition_set_ref != checked_condition.ref():
            failures.append("structure_condition_set_ref_mismatch")
        if checked_condition.ref() not in checked_reference.condition_refs:
            failures.append("reference_condition_ref_mismatch")
        _validate_condition_set(checked_condition, failures)

    if checked_reference.source_object_ref is None:
        failures.append("missing_reference_source_object")
    if checked_reference.reference_value is None:
        failures.append("missing_reference_value")
    if not (checked_reference.unit_system or "").strip():
        failures.append("missing_reference_unit_system")
    if not checked_reference.condition_refs:
        failures.append("missing_reference_condition_ref")
    if not checked_reference.condition_summary:
        failures.append("missing_reference_condition_summary")
    if checked_reference.consistency_policy_ref is None:
        failures.append("missing_reference_consistency_policy")
    if checked_profile.ref() not in checked_reference.method_profile_refs:
        failures.append("reference_method_profile_mismatch")

    if checked_reference.reference_value is not None and checked_reference.unit_system:
        try:
            registry = _unit_registry()
            value_unit = registry.Unit(checked_reference.reference_value.unit)
            system_unit = registry.Unit(checked_reference.unit_system)
        except ModuleNotFoundError:
            blocked.append("unit_validation_backend_unavailable")
        except _pint_errors():
            failures.append("invalid_reference_units")
        else:
            if value_unit.dimensionality != system_unit.dimensionality:
                failures.append("reference_unit_system_mismatch")
            expected_unit = _QUANTITY_KIND_REFERENCE_UNITS.get(
                checked_reference.reference_value.kind
            )
            if expected_unit is not None:
                expected_dimension = registry.Unit(expected_unit).dimensionality
                if value_unit.dimensionality != expected_dimension:
                    failures.append("reference_quantity_kind_unit_mismatch")

    return _gate_result(
        gate_id="core.structure.reference_state.v1",
        label="Reference state",
        failures=failures,
        blocked=blocked,
        evidence_refs=evidence_refs,
    )


def validate_method_profile_integrity(
    *,
    method_profile: MethodProfile,
    previous_method_profile: MethodProfile | None = None,
) -> GateResult:
    failures: list[str] = []
    evidence_refs: list[str] = []
    try:
        checked_profile = MethodProfile.model_validate(method_profile.model_dump(mode="python"))
    except ValidationError:
        return _gate_result(
            gate_id="core.structure.method_profile.v1",
            label="Method profile integrity",
            failures=["invalid_method_profile_contract"],
        )

    evidence_refs.append(_method_profile_evidence_ref(checked_profile))
    evidence_refs.append(
        f"method_profile_engine_family:{checked_profile.engine_family.value}"
    )
    evidence_refs.append(_method_profile_digest_ref(checked_profile))
    if not checked_profile.profile_id.strip():
        failures.append("missing_method_profile_id")
    if not checked_profile.version.strip():
        failures.append("missing_method_profile_version")

    implicit_paths: list[str] = []
    implicit_paths.extend(_implicit_default_paths(checked_profile.profile_id, "profile_id"))
    implicit_paths.extend(_implicit_default_paths(checked_profile.version, "version"))
    implicit_paths.extend(
        _implicit_default_paths(checked_profile.software_versions, "software_versions")
    )
    implicit_paths.extend(_implicit_default_paths(checked_profile.parameters, "parameters"))
    implicit_paths.extend(_implicit_default_paths(checked_profile.convergence, "convergence"))
    implicit_paths.extend(
        _implicit_default_paths(checked_profile.validator_gate_ids, "validator_gate_ids")
    )
    failures.extend(
        f"method_profile_contains_implicit_default:{path}" for path in implicit_paths
    )

    if previous_method_profile is not None:
        try:
            checked_previous = MethodProfile.model_validate(
                previous_method_profile.model_dump(mode="python")
            )
        except ValidationError:
            failures.append("invalid_previous_method_profile_contract")
        else:
            evidence_refs.append(_method_profile_evidence_ref(checked_previous))
            evidence_refs.append(_method_profile_digest_ref(checked_previous))
            if (
                checked_profile.profile_id == checked_previous.profile_id
                and checked_profile.version == checked_previous.version
                and checked_profile.model_dump(mode="json", exclude={"version"})
                != checked_previous.model_dump(mode="json", exclude={"version"})
            ):
                failures.append("method_profile_changed_without_version_bump")

    return _gate_result(
        gate_id="core.structure.method_profile.v1",
        label="Method profile integrity",
        failures=failures,
        evidence_refs=evidence_refs,
    )


def validate_structure_scientific_inputs(
    *,
    structure: CanonicalStructure,
    coordinates: CoordinateSet | None,
    topology: TopologyDescriptor | None,
    topology_review: TopologyReviewPacket | None,
    unit_conversions: Sequence[StructureUnitConversion],
    reference_state: ReferenceState | None,
    condition_set: StructureConditionSet | None,
    method_profile: MethodProfile,
    previous_method_profile: MethodProfile | None = None,
) -> tuple[GateResult, GateResult, GateResult, GateResult]:
    return (
        validate_topology_consistency(
            structure=structure,
            coordinates=coordinates,
            topology=topology,
            topology_review=topology_review,
        ),
        validate_coordinate_unit_consistency(
            structure=structure,
            coordinates=coordinates,
            unit_conversions=unit_conversions,
        ),
        validate_reference_state_completeness(
            structure=structure,
            reference_state=reference_state,
            condition_set=condition_set,
            method_profile=method_profile,
        ),
        validate_method_profile_integrity(
            method_profile=method_profile,
            previous_method_profile=previous_method_profile,
        ),
    )


def _revalidate_structure(structure: CanonicalStructure) -> CanonicalStructure:
    model_type = CanonicalMolecule if isinstance(structure, CanonicalMolecule) else CanonicalStructure
    return model_type.model_validate(structure.model_dump(mode="python"))


def _revalidate_optional(
    model_type: type[Any],
    value: Any | None,
    *,
    blocker: str,
    failures: list[str],
) -> Any | None:
    if value is None:
        return None
    try:
        return model_type.model_validate(value.model_dump(mode="python"))
    except (AttributeError, ValidationError):
        failures.append(blocker)
        return None


def _classify_review_status(
    status: GateStatus,
    *,
    field_name: str,
    failures: list[str],
    blocked: list[str],
    warnings: list[str],
) -> None:
    if status == GateStatus.FAIL:
        failures.append(f"{field_name}_not_pass")
    elif status == GateStatus.BLOCKED:
        blocked.append(f"{field_name}_not_pass")
    elif status == GateStatus.WARN:
        warnings.append(f"{field_name}_warning")
    elif status != GateStatus.PASS:
        blocked.append(f"{field_name}_not_pass")


def _validate_condition_set(
    condition: StructureConditionSet,
    failures: list[str],
) -> None:
    if condition.temperature is None:
        failures.append("missing_reference_temperature")
    else:
        _validate_quantity_dimension(
            condition.temperature,
            expected_kind=QuantityKind.TEMPERATURE,
            expected_unit="kelvin",
            blocker="reference_temperature_unit_mismatch",
            failures=failures,
        )
    if condition.pressure is None:
        failures.append("missing_reference_pressure")
    else:
        _validate_quantity_dimension(
            condition.pressure,
            expected_kind=QuantityKind.PRESSURE,
            expected_unit="pascal",
            blocker="reference_pressure_unit_mismatch",
            failures=failures,
        )
    if not (condition.standard_state or "").strip():
        failures.append("missing_reference_standard_state")
    if not (condition.solvent_model or "").strip():
        failures.append("missing_reference_solvent_model")
    if not condition.electrochemical_context:
        failures.append("missing_reference_electrochemical_context")


def _validate_quantity_dimension(
    quantity: Quantity,
    *,
    expected_kind: QuantityKind,
    expected_unit: str,
    blocker: str,
    failures: list[str],
) -> None:
    if quantity.kind != expected_kind:
        failures.append(blocker)
        return
    try:
        registry = _unit_registry()
        actual = registry.Unit(quantity.unit).dimensionality
        expected = registry.Unit(expected_unit).dimensionality
    except ModuleNotFoundError:
        failures.append(blocker)
        return
    except _pint_errors():
        failures.append(blocker)
        return
    if actual != expected:
        failures.append(blocker)


def _implicit_default_paths(value: Any, path: str) -> list[str]:
    if isinstance(value, str):
        return [path] if value.strip().lower() in _IMPLICIT_DEFAULT_VALUES else []
    if isinstance(value, Mapping):
        paths: list[str] = []
        for key in sorted(value, key=str):
            paths.extend(_implicit_default_paths(value[key], f"{path}.{key}"))
        return paths
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        paths = []
        for index, item in enumerate(value):
            paths.extend(_implicit_default_paths(item, f"{path}[{index}]"))
        return paths
    return []


def _method_profile_evidence_ref(profile: MethodProfile) -> str:
    return f"method_profile:{profile.profile_id}@{profile.version}"


def method_profile_sha256(profile: MethodProfile) -> str:
    checked_profile = MethodProfile.model_validate(profile.model_dump(mode="python"))
    payload = json.dumps(
        checked_profile.model_dump(mode="json"),
        ensure_ascii=True,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return sha256(payload).hexdigest()


def _method_profile_digest_ref(profile: MethodProfile) -> str:
    return f"method_profile_sha256:{method_profile_sha256(profile)}"


@lru_cache(maxsize=1)
def _unit_registry() -> Any:
    from pint import UnitRegistry

    return UnitRegistry()


def _pint_errors() -> tuple[type[Exception], ...]:
    try:
        from pint.errors import PintError
    except ModuleNotFoundError:
        return (ValueError, TypeError, ArithmeticError)
    return (PintError, ValueError, TypeError, ArithmeticError)


def _conversion_parameters(source_unit: Any, target_unit: Any) -> tuple[float, float]:
    registry = _unit_registry()
    zero = float(registry.Quantity(0.0, source_unit).to(target_unit).magnitude)
    one = float(registry.Quantity(1.0, source_unit).to(target_unit).magnitude)
    return zero, one - zero


def _gate_result(
    *,
    gate_id: str,
    label: str,
    failures: Sequence[str] = (),
    blocked: Sequence[str] = (),
    warnings: Sequence[str] = (),
    evidence_refs: Sequence[str] = (),
) -> GateResult:
    unique_failures = _unique(failures)
    unique_blocked = _unique(blocked)
    unique_warnings = _unique(warnings)
    blockers = [*unique_failures, *unique_blocked]
    if unique_failures:
        status = GateStatus.FAIL
        severity = Severity.HIGH
        message = f"{label} validation failed."
    elif unique_blocked:
        status = GateStatus.BLOCKED
        severity = Severity.HIGH
        message = f"{label} validation is blocked."
    elif unique_warnings:
        status = GateStatus.WARN
        severity = Severity.MEDIUM
        message = f"{label} validation requires review."
    else:
        status = GateStatus.PASS
        severity = Severity.INFO
        message = f"{label} validation passed."
    recommendations = [
        f"Resolve blocker: {blocker}" for blocker in blockers
    ] + [f"Review warning: {warning}" for warning in unique_warnings]
    return GateResult(
        gate_id=gate_id,
        status=status,
        severity=severity,
        message=message,
        evidence_refs=_unique(evidence_refs),
        blockers=blockers,
        recommendations=recommendations,
    )


def _unique(values: Sequence[str]) -> list[str]:
    return list(dict.fromkeys(values))
