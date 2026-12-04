from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Mapping
from datetime import UTC, datetime
from itertools import pairwise
from pathlib import Path
from typing import Final, Literal, cast

from chem_compute_core.contracts import (
    CanonicalStructure,
    CompiledInputFileBinding,
    ComputeAuthorization,
    CoordinateSet,
    DecisionBoundInputManifest,
    EngineFamily,
    GateResult,
    GateStatus,
    MaterializedInputBundle,
    MaterializedInputFile,
    MethodProfile,
    ScientificDecisionContext,
    Severity,
)
from chem_compute_core.input_manifest import (
    compiled_input_file_binding,
    issue_decision_bound_input_manifest,
)
from chem_compute_core.structure_validation import method_profile_sha256
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictFloat,
    StrictInt,
    StrictStr,
    model_validator,
)

from chem_compute_vasp.incar_annotations import (
    missing_task_parameter_reasons,
    render_annotated_incar,
)
from chem_compute_vasp.incar_catalog import DEFAULT_VASP_VERSION
from chem_compute_vasp.task_families import (
    ForbiddenSideEffectError,
    QualificationBoundaryError,
    VaspTaskFamily,
    VaspTaskFamilyDecision,
)

_FORBIDDEN_OUTPUTS = {
    "RunHandle",
    "remote_submit_receipt",
    "accepted_claim",
    "scientific_conclusion",
    "capability_promoted",
    "final_success",
}
_DAILY_RENDERING_V1: Final = "chem.compute.vasp.daily-input-rendering.v1"
_DAILY_RENDERING_V2: Final = "chem.compute.vasp.daily-input-rendering.v2"
_DAILY_RENDERING_V3: Final = "chem.compute.vasp.daily-input-rendering.v3"
HISTORICAL_DAILY_VASP_RENDERING_VERSIONS = (_DAILY_RENDERING_V2, _DAILY_RENDERING_V1)
_INCAR_CONTEXT_FIELDS = {"parameter_reasons", "task_family", "vasp_version"}
_FORBIDDEN_SIDE_EFFECTS = {
    "network_call",
    "remote_scheduler_submit",
    "filesystem_write_outside_declared_temp_fixture",
    "ledger_mutation_without_authorization",
    "claim_release",
    "capability_registry_promotion",
}
_REQUIRED_TASK_FAMILY_INPUTS = {
    "task_family",
    "periodic_structure",
    "method_profile",
}
_PREVIEW_LIMITATION = (
    "Preview only: no final VASP input approval, file write, or execution approval is implied."
)
_MATERIALIZATION_BLOCKERS = [
    "final_input_approval_required_before_materialization",
    "potcar_policy_selection_required_before_materialization",
    "filesystem_materialization_requires_explicit_authorization",
]
_MATERIALIZATION_NEXT_ACTIONS = [
    "resolve_potcar_policy_and_license_boundary",
    "route_to_authorized_final_input_compiler_after_approval",
    "materialize_inputs_only_inside_authorized_workdir",
]
_MATERIALIZATION_AUTHORIZATION_COMMAND = "vasp.input.materialize"
_AUTHORIZATION_NEXT_ACTIONS = [
    "resolve_final_input_approval_before_materialization",
    "resolve_potcar_policy_and_license_boundary",
    "keep_filesystem_materialization_disabled_until_all_gates_pass",
]
_PREFLIGHT_NEXT_ACTIONS = [
    "keep_final_input_compiler_disabled_until_preflight_gates_pass",
    "resolve_potcar_policy_and_license_boundary",
    "materialize_inputs_only_inside_authorized_workdir_after_final_input_approval",
]


class VaspKpointsSpec(BaseModel):
    mode: Literal["gamma", "monkhorst"]
    mesh: tuple[int, int, int]
    shift: tuple[float, float, float]

    @model_validator(mode="after")
    def validate_kpoints(self) -> VaspKpointsSpec:
        if any(value < 1 for value in self.mesh):
            raise ValueError("kpoints.mesh values must be positive")
        if any(not math.isfinite(value) for value in self.shift):
            raise ValueError("kpoints.shift values must be finite")
        return self


class VaspPotcarPolicyManifest(BaseModel):
    policy_ref: str
    element_order: list[str] = Field(min_length=1)
    potential_refs: list[str] = Field(min_length=1)
    content_hashes: list[str] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_manifest(self) -> VaspPotcarPolicyManifest:
        _require_non_empty(self.policy_ref, "potcar_policy.policy_ref")
        if not (len(self.element_order) == len(self.potential_refs) == len(self.content_hashes)):
            raise ValueError(
                "potcar_policy element_order, potential_refs, and content_hashes must align"
            )
        for field_name, values in (
            ("element_order", self.element_order),
            ("potential_refs", self.potential_refs),
            ("content_hashes", self.content_hashes),
        ):
            _require_non_empty_list(values, f"potcar_policy.{field_name}")
        if any(not value.startswith("sha256:") for value in self.content_hashes):
            raise ValueError("potcar_policy.content_hashes must use sha256 references")
        return self


class VaspRenderedInputFile(BaseModel):
    relative_path: str
    role: str
    content: str
    content_sha256: str

    @model_validator(mode="after")
    def validate_rendered_file(self) -> VaspRenderedInputFile:
        _require_non_empty(self.relative_path, "relative_path")
        _require_non_empty(self.role, "role")
        _require_non_empty(self.content, "content")
        if self.relative_path == "POTCAR":
            raise QualificationBoundaryError(
                "POTCAR content is never rendered; use POTCAR.manifest.json"
            )
        if self.content_sha256 != _content_sha256(self.content):
            raise ValueError("rendered input content hash does not match content")
        return self


class VaspInputRenderingRequest(BaseModel):
    render_id: str
    research_decision_package_ref: str
    method_decision_ref: str
    modeling_decision_ref: str
    parameter_decision_set_refs: list[str] = Field(min_length=1)
    canonical_structure: CanonicalStructure
    coordinate_set: CoordinateSet
    lattice_vectors_angstrom: list[tuple[float, float, float]] = Field(min_length=3, max_length=3)
    coordinate_mode: Literal["direct", "cartesian"]
    selective_dynamics_flags: list[tuple[bool, bool, bool]] = Field(min_length=1)
    method_profile: MethodProfile
    incar_tags: dict[str, str | int | float | bool] = Field(default_factory=dict)
    parameter_reasons: dict[StrictStr, StrictStr] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    task_family: StrictStr | None = Field(default=None, exclude_if=lambda value: value is None)
    vasp_version: StrictStr | None = Field(default=None, exclude_if=lambda value: value is None)
    kpoints: VaspKpointsSpec | None = None
    potcar_policy: VaspPotcarPolicyManifest
    potcar_content_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    potcar_byte_length: int = Field(gt=0)
    decision_context: ScientificDecisionContext

    @model_validator(mode="after")
    def validate_render_request(self) -> VaspInputRenderingRequest:
        for field_name in (
            "render_id",
            "research_decision_package_ref",
            "method_decision_ref",
            "modeling_decision_ref",
        ):
            _require_non_empty(getattr(self, field_name), field_name)
        _require_non_empty_list(self.parameter_decision_set_refs, "parameter_decision_set_refs")
        _validate_render_structure(self)
        if self.decision_context is None:
            raise ValueError("VASP input rendering requires resolved scientific decisions")
        if self.decision_context is not None:
            self.decision_context.validate_engine_bindings(
                research_decision_package_ref=self.research_decision_package_ref,
                method_decision_ref=self.method_decision_ref,
                modeling_decision_ref=self.modeling_decision_ref,
                parameter_decision_set_refs=self.parameter_decision_set_refs,
            )
            consumption = self.decision_context.require_decision_consumption(EngineFamily.VASP)
            authoritative_method_profile = consumption.method_decision.payload.get(
                "method_profile_ref"
            )
            requested_method_profile = (
                f"{self.method_profile.profile_id}@{self.method_profile.version}"
            )
            if authoritative_method_profile != requested_method_profile:
                raise ValueError("VASP method profile does not match authoritative method decision")
            modeling_payload = consumption.modeling_decision.payload
            structure_refs = modeling_payload.get("structure_refs")
            if not isinstance(structure_refs, list) or not structure_refs:
                raise ValueError("VASP ModelingDecision must bind its selected structure refs")
            if self.canonical_structure.canonical_object_id not in structure_refs:
                raise ValueError(
                    "VASP canonical structure does not match authoritative ModelingDecision"
                )
            authoritative_values = consumption.parameter_values_for_engine(EngineFamily.VASP)
            (
                authoritative_incar,
                authoritative_kpoints,
                authoritative_slab_vacuum,
            ) = _authoritative_vasp_input_values(authoritative_values)
            if authoritative_slab_vacuum is not None:
                available_vacuum = _slab_vacuum_gap_angstrom(self)
                if available_vacuum + 1e-8 < authoritative_slab_vacuum:
                    raise ValueError(
                        "VASP cell vacuum gap is below authoritative "
                        "parameter.vasp.slab_vacuum: "
                        f"{available_vacuum:.8g} < {authoritative_slab_vacuum:.8g} angstrom"
                    )
            mismatched_incar = {
                tag
                for tag, value in authoritative_incar.items()
                if tag in self.incar_tags and self.incar_tags[tag] != value
            }
            if mismatched_incar:
                raise ValueError(
                    "VASP INCAR tags do not match authoritative parameter decisions: "
                    + ", ".join(sorted(mismatched_incar))
                )
            unbound_incar = set(self.incar_tags) - set(authoritative_incar)
            if unbound_incar:
                raise ValueError(
                    "VASP INCAR tags have no authoritative parameter decision: "
                    + ", ".join(sorted(unbound_incar))
                )
            if authoritative_kpoints is None:
                raise ValueError("VASP KPOINTS require an authoritative parameter decision")
            if self.kpoints is not None and self.kpoints != authoritative_kpoints:
                raise ValueError("VASP KPOINTS do not match authoritative parameter decisions")
            self.incar_tags = dict(authoritative_incar)
            self.kpoints = authoritative_kpoints
        _validate_incar_tags(self.incar_tags)
        return self


class VaspDailyInputRenderingRequest(BaseModel):
    """Explicit daily inputs; no scientific defaults or authority are inferred.

    Source refs are caller declarations bound to this payload, not authenticated
    evidence. Charge/spin metadata do not automatically set NELECT/ISPIN/MAGMOM.
    """

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    execution_mode: Literal["assist", "reproducible"]
    render_id: str = Field(min_length=1)
    source_refs: list[str] = Field(min_length=1)
    canonical_structure: CanonicalStructure
    coordinate_set: CoordinateSet
    lattice_vectors_angstrom: list[tuple[StrictFloat, StrictFloat, StrictFloat]] = Field(
        min_length=3, max_length=3
    )
    coordinate_mode: Literal["direct", "cartesian"]
    selective_dynamics_flags: list[tuple[StrictBool, StrictBool, StrictBool]] = Field(min_length=1)
    method_profile: MethodProfile
    incar_tags: dict[str, StrictStr | StrictInt | StrictFloat | StrictBool] = Field(min_length=1)
    parameter_reasons: dict[StrictStr, StrictStr] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    task_family: StrictStr | None = Field(default=None, exclude_if=lambda value: value is None)
    vasp_version: StrictStr | None = Field(default=None, exclude_if=lambda value: value is None)
    kpoints: VaspKpointsSpec
    potcar_policy: VaspPotcarPolicyManifest
    potcar_content_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    potcar_byte_length: StrictInt = Field(gt=0)

    @model_validator(mode="before")
    @classmethod
    def validate_nested_payloads(cls, value: object) -> object:
        if not isinstance(value, Mapping):
            return value
        for key, model in (
            ("canonical_structure", CanonicalStructure),
            ("coordinate_set", CoordinateSet),
            ("method_profile", MethodProfile),
            ("kpoints", VaspKpointsSpec),
            ("potcar_policy", VaspPotcarPolicyManifest),
        ):
            raw = value.get(key)
            if isinstance(raw, Mapping) and set(raw) - model.model_fields.keys():
                raise ValueError(f"{key} has unsupported fields")
        kpoints = value.get("kpoints")
        if isinstance(kpoints, Mapping):
            mesh = kpoints.get("mesh", [])
            shift = kpoints.get("shift", [])
            if not isinstance(mesh, (list, tuple)) or any(type(v) is not int for v in mesh):
                raise ValueError("kpoints.mesh requires explicit integers")
            if not isinstance(shift, (list, tuple)) or any(
                type(v) not in (float, int) for v in shift
            ):
                raise ValueError("kpoints.shift requires explicit numbers")
        return value

    @model_validator(mode="after")
    def validate_daily_request(self) -> VaspDailyInputRenderingRequest:
        _require_non_empty_list(self.source_refs, "source_refs")
        for text in (self.render_id, *self.source_refs):
            if not text.strip() or any(c in text for c in "\n\r\x00"):
                raise ValueError("render_id and source_refs must be non-empty single lines")
        _validate_render_structure(self)
        if self.coordinate_set.source_ref.ref_id != self.canonical_structure.canonical_object_id:
            raise ValueError("coordinate_set.source_ref must match canonical structure")
        if self.canonical_structure.coordinate_units != self.coordinate_set.unit:
            raise ValueError("canonical_structure.coordinate_units must match coordinate_set.unit")
        if any(not math.isfinite(v) for row in self.coordinate_set.coordinates for v in row):
            raise ValueError("coordinates must be finite")
        if any(
            re.fullmatch(r"[A-Z][a-z]?", label) is None for label in self.coordinate_set.atom_labels
        ):
            raise ValueError("daily POSCAR labels require explicit element symbols")
        _validate_incar_tags(self.incar_tags)
        if any(
            isinstance(v, str) and (not v.strip() or any(c in v for c in "\n\r\x00;#!"))
            for v in self.incar_tags.values()
        ):
            raise ValueError(
                "daily INCAR string values must be single values without comments or separators"
            )
        if any(
            re.fullmatch(r"sha256:[0-9a-f]{64}", v) is None
            for v in self.potcar_policy.content_hashes
        ):
            raise ValueError("POTCAR component hashes must be complete sha256 references")
        if not self.method_profile.profile_id.strip() or not self.method_profile.version.strip():
            raise ValueError("method profile identity and version must be explicit")
        return self


class VaspDailyInputRenderingReceipt(BaseModel):
    """Recoverable, internally consistent rendering, without execution permission."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[
        "chem.compute.vasp.daily-input-rendering.v1",
        "chem.compute.vasp.daily-input-rendering.v2",
        "chem.compute.vasp.daily-input-rendering.v3",
    ] = _DAILY_RENDERING_V1
    request: VaspDailyInputRenderingRequest
    request_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    rendered_files: list[VaspRenderedInputFile]
    filesystem_materialized: Literal[False] = False
    final_input_approved: Literal[False] = False
    execution_permitted: Literal[False] = False
    potcar_content_rendered: Literal[False] = False
    qualification_ceiling: Literal["engineering_validation"] = "engineering_validation"

    @property
    def missing_incar_parameter_reasons(self) -> tuple[str, ...]:
        if self.schema_version == _DAILY_RENDERING_V1:
            return ()
        return missing_task_parameter_reasons(
            self.request.incar_tags, self.request.parameter_reasons
        )

    @model_validator(mode="after")
    def validate_derivation(self) -> VaspDailyInputRenderingReceipt:
        legacy = self.schema_version == _DAILY_RENDERING_V1
        if legacy and self.request.model_fields_set & _INCAR_CONTEXT_FIELDS:
            raise ValueError("legacy daily VASP receipt cannot contain INCAR annotation context")
        if not legacy and not self.request.vasp_version:
            raise ValueError("annotated daily VASP receipt requires a reference VASP version")
        request = VaspDailyInputRenderingRequest.model_validate_json(
            json.dumps(self.request.model_dump(mode="json"), allow_nan=False)
        )
        if self.request_sha256 != _daily_payload_sha256(request.model_dump(mode="json")):
            raise ValueError("daily rendering request digest drift")
        expected = [
            item.model_dump(mode="json")
            for item in _render_vasp_input_files(request, incar_receipt_version=self.schema_version)
        ]
        if [item.model_dump(mode="json") for item in self.rendered_files] != expected:
            raise ValueError("daily rendered files differ from explicit request")
        return self


def render_daily_vasp_input_bundle(
    request: VaspDailyInputRenderingRequest,
) -> VaspDailyInputRenderingReceipt:
    return replay_daily_vasp_input_bundle(request, schema_version=_DAILY_RENDERING_V3)


def replay_legacy_daily_vasp_input_bundle(
    request: VaspDailyInputRenderingRequest,
) -> VaspDailyInputRenderingReceipt:
    """Reproduce v1 bytes for comparison with an existing historical commitment."""
    return replay_daily_vasp_input_bundle(request, schema_version=_DAILY_RENDERING_V1)


def replay_daily_vasp_input_bundle(
    request: VaspDailyInputRenderingRequest,
    *,
    schema_version: str,
) -> VaspDailyInputRenderingReceipt:
    """Recompute the representation of a known receipt version."""
    if schema_version not in {_DAILY_RENDERING_V1, _DAILY_RENDERING_V2, _DAILY_RENDERING_V3}:
        raise ValueError("unsupported daily VASP rendering version")
    # Reparse nested models too: model_copy and later list mutation bypass validation.
    legacy = schema_version == _DAILY_RENDERING_V1
    if legacy and request.model_fields_set & _INCAR_CONTEXT_FIELDS:
        raise ValueError("legacy daily VASP receipt cannot contain INCAR annotation context")
    payload = request.model_dump(mode="json")
    if not legacy and request.vasp_version is None:
        payload["vasp_version"] = DEFAULT_VASP_VERSION
    request = VaspDailyInputRenderingRequest.model_validate_json(
        json.dumps(payload, allow_nan=False)
    )
    return VaspDailyInputRenderingReceipt(
        schema_version=cast(Literal[
            "chem.compute.vasp.daily-input-rendering.v1",
            "chem.compute.vasp.daily-input-rendering.v2",
            "chem.compute.vasp.daily-input-rendering.v3",
        ], schema_version),
        request=request,
        request_sha256=_daily_payload_sha256(request.model_dump(mode="json")),
        rendered_files=_render_vasp_input_files(request, incar_receipt_version=schema_version),
    )


def _daily_payload_sha256(payload: object) -> str:
    return _content_sha256(
        json.dumps(
            payload, allow_nan=False, ensure_ascii=True, sort_keys=True, separators=(",", ":")
        )
    )


def vasp_daily_input_receipt_sha256(receipt: VaspDailyInputRenderingReceipt) -> str:
    checked = VaspDailyInputRenderingReceipt.model_validate_json(
        json.dumps(receipt.model_dump(mode="json"), allow_nan=False)
    )
    return _daily_payload_sha256(checked.model_dump(mode="json"))


def restore_daily_vasp_input_bundle(
    receipt: VaspDailyInputRenderingReceipt | Mapping[str, object], *, expected_sha256: str
) -> VaspDailyInputRenderingReceipt:
    """Revalidate a saved receipt against a separately retained digest.

    Digest equality proves content identity, not source authenticity or scientific
    suitability. This function reads no paths and never materializes inputs.
    """
    payload = receipt.model_dump(mode="json") if isinstance(receipt, BaseModel) else dict(receipt)
    checked = VaspDailyInputRenderingReceipt.model_validate_json(
        json.dumps(payload, allow_nan=False)
    )
    if not re.fullmatch(r"[0-9a-f]{64}", expected_sha256) or (
        _daily_payload_sha256(checked.model_dump(mode="json")) != expected_sha256
    ):
        raise ValueError("daily rendering receipt digest mismatch")
    return checked


class VaspInputRenderingReceipt(BaseModel):
    render_id: str
    canonical_object_ref: str
    coordinate_set_ref: str
    research_decision_package_ref: str
    method_decision_ref: str
    modeling_decision_ref: str
    parameter_decision_set_refs: list[str]
    method_profile_ref: str
    method_profile_engine_family: EngineFamily
    method_profile_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    potcar_policy_ref: str
    potcar_content_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    potcar_byte_length: int = Field(gt=0)
    rendered_files: list[VaspRenderedInputFile]
    decision_bound_input_manifest: DecisionBoundInputManifest | None = None
    filesystem_materialized: bool = False
    final_input_approved: bool = False
    execution_permitted: bool = False
    potcar_content_rendered: bool = False
    qualification_ceiling: str = "engineering_validation"
    limitations: list[str] = Field(
        default_factory=lambda: [
            "In-memory rendering only; filesystem materialization requires later authorization.",
            "POTCAR bytes are not exposed by this renderer; the local materializer must verify the bound digest against policy-ordered source files.",
            "Rendered inputs do not approve execution or establish a scientific result.",
        ]
    )

    @model_validator(mode="after")
    def validate_render_receipt(self) -> VaspInputRenderingReceipt:
        _require_non_empty(self.render_id, "render_id")
        _require_non_empty(self.canonical_object_ref, "canonical_object_ref")
        _require_non_empty(self.coordinate_set_ref, "coordinate_set_ref")
        _require_non_empty(self.method_profile_ref, "method_profile_ref")
        _require_non_empty(self.potcar_policy_ref, "potcar_policy_ref")
        _require_non_empty_list(self.parameter_decision_set_refs, "parameter_decision_set_refs")
        if self.method_profile_engine_family != EngineFamily.VASP:
            raise ValueError("VASP rendering receipt requires a VASP method profile")
        if {item.relative_path for item in self.rendered_files} != {
            "POSCAR",
            "INCAR",
            "KPOINTS",
            "POTCAR.manifest.json",
        }:
            raise ValueError(
                "rendered VASP inputs must include POSCAR, INCAR, KPOINTS, and POTCAR manifest"
            )
        potcar_manifest = next(
            item for item in self.rendered_files if item.relative_path == "POTCAR.manifest.json"
        )
        try:
            potcar_payload = json.loads(potcar_manifest.content)
        except json.JSONDecodeError as exc:
            raise ValueError("POTCAR manifest must contain valid JSON") from exc
        if potcar_payload.get("policy_ref") != self.potcar_policy_ref:
            raise ValueError("POTCAR manifest policy_ref must match the rendering receipt")
        if self.filesystem_materialized or self.final_input_approved or self.execution_permitted:
            raise QualificationBoundaryError(
                "in-memory VASP rendering cannot materialize, approve, or execute inputs"
            )
        if self.potcar_content_rendered:
            raise QualificationBoundaryError("VASP input rendering cannot render POTCAR content")
        if self.decision_bound_input_manifest is not None:
            if self.decision_bound_input_manifest.engine_family != EngineFamily.VASP:
                raise QualificationBoundaryError(
                    "VASP input manifest must use the VASP engine family"
                )
            if self.decision_bound_input_manifest.candidate_ref != self.render_id:
                raise QualificationBoundaryError(
                    "VASP input manifest candidate must match the render id"
                )
            manifest_paths = {
                item.relative_path for item in self.decision_bound_input_manifest.files
            }
            rendered_paths = {item.relative_path for item in self.rendered_files}
            expected_paths = rendered_paths | {"POTCAR"}
            if manifest_paths != expected_paths:
                raise QualificationBoundaryError(
                    "VASP input manifest must cover every rendered file and POTCAR"
                )
            binding = next(
                item
                for item in self.decision_bound_input_manifest.files
                if item.relative_path == "POTCAR"
            )
            if (
                binding.role != "pseudopotential_input"
                or binding.content_sha256 != self.potcar_content_sha256
                or binding.byte_length != self.potcar_byte_length
                or self.decision_bound_input_manifest.potcar_content_sha256
                != self.potcar_content_sha256
            ):
                raise QualificationBoundaryError(
                    "VASP POTCAR binding must match the rendered input receipt"
                )
        if self.qualification_ceiling != "engineering_validation":
            raise QualificationBoundaryError(
                "VASP input rendering must remain engineering validation evidence"
            )
        return self


def render_vasp_input_bundle(
    request: VaspInputRenderingRequest,
) -> VaspInputRenderingReceipt:
    rendered_files = _render_vasp_input_files(request)
    decision_bound_input_manifest = None
    if request.decision_context is not None:
        decision_bound_input_manifest = issue_decision_bound_input_manifest(
            engine_family=EngineFamily.VASP,
            candidate_ref=request.render_id,
            decision_context=request.decision_context,
            files=(
                *(
                    compiled_input_file_binding(
                        relative_path=item.relative_path,
                        role=item.role,
                        content=item.content.encode("utf-8"),
                    )
                    for item in rendered_files
                ),
                CompiledInputFileBinding(
                    relative_path="POTCAR",
                    role="pseudopotential_input",
                    byte_length=request.potcar_byte_length,
                    content_sha256=request.potcar_content_sha256,
                ),
            ),
            potcar_content_sha256=request.potcar_content_sha256,
        )
    return VaspInputRenderingReceipt(
        render_id=request.render_id,
        canonical_object_ref=request.canonical_structure.canonical_object_id,
        coordinate_set_ref=request.coordinate_set.coordinate_set_id,
        research_decision_package_ref=request.research_decision_package_ref,
        method_decision_ref=request.method_decision_ref,
        modeling_decision_ref=request.modeling_decision_ref,
        parameter_decision_set_refs=list(request.parameter_decision_set_refs),
        method_profile_ref=f"{request.method_profile.profile_id}@{request.method_profile.version}",
        method_profile_engine_family=request.method_profile.engine_family,
        method_profile_sha256=method_profile_sha256(request.method_profile),
        potcar_policy_ref=request.potcar_policy.policy_ref,
        potcar_content_sha256=request.potcar_content_sha256,
        potcar_byte_length=request.potcar_byte_length,
        rendered_files=rendered_files,
        decision_bound_input_manifest=decision_bound_input_manifest,
    )


class VaspInputPreviewRequest(BaseModel):
    request_id: str
    research_decision_package_ref: str
    campaign_spec_ref: str | None = None
    task_graph_ref: str
    task_node_ref: str | None = None
    method_decision_ref: str
    modeling_decision_ref: str
    parameter_decision_set_refs: list[str] = Field(min_length=1)
    authorization_ticket_ref: str
    periodic_structure_ref: str
    method_profile_ref: str
    task_family_decision: VaspTaskFamilyDecision
    source_refs: list[str] = Field(default_factory=list)
    operator_ref: str | None = None

    @model_validator(mode="after")
    def validate_preview_request(self) -> VaspInputPreviewRequest:
        _require_non_empty(self.request_id, "request_id")
        _require_non_empty(self.research_decision_package_ref, "research_decision_package_ref")
        _require_non_empty(self.task_graph_ref, "task_graph_ref")
        _require_non_empty(self.method_decision_ref, "method_decision_ref")
        _require_non_empty(self.modeling_decision_ref, "modeling_decision_ref")
        _require_non_empty(self.authorization_ticket_ref, "authorization_ticket_ref")
        _require_non_empty(self.periodic_structure_ref, "periodic_structure_ref")
        _require_non_empty(self.method_profile_ref, "method_profile_ref")
        _require_non_empty_list(self.parameter_decision_set_refs, "parameter_decision_set_refs")
        _enforce_task_family_boundary(self.task_family_decision)
        return self


class VaspInputTextPreview(BaseModel):
    relative_path: str
    role: str
    preview_text: str | None = None
    write_mode: str
    would_write: bool = False
    evidence_level: str = "dry_run"
    qualification_ceiling: str = "fixture_validated_only"
    limitations: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def enforce_text_preview_boundary(self) -> VaspInputTextPreview:
        _require_non_empty(self.relative_path, "relative_path")
        _require_non_empty(self.role, "role")
        _require_non_empty(self.write_mode, "write_mode")
        if self.would_write:
            raise ForbiddenSideEffectError("VASP text previews must not write")
        if self.evidence_level != "dry_run":
            raise QualificationBoundaryError("VASP text previews must remain dry_run")
        if self.qualification_ceiling != "fixture_validated_only":
            raise QualificationBoundaryError(
                "VASP text previews cannot exceed fixture_validated_only"
            )
        if self.relative_path == "POTCAR":
            if self.write_mode != "selection_required":
                raise QualificationBoundaryError(
                    "POTCAR preview must require selection before final input"
                )
            if self.preview_text is not None:
                raise QualificationBoundaryError(
                    "POTCAR content must not be rendered by input preview"
                )
        else:
            if self.write_mode != "dry_run_preview":
                raise ForbiddenSideEffectError(
                    "VASP text previews must stay in dry_run_preview mode"
                )
            _require_non_empty(self.preview_text, "preview_text")
        return self


class VaspInputMaterializationReadiness(BaseModel):
    readiness_id: str
    task_id: str
    workdir: Path
    required_inputs: list[str]
    file_manifest: list[MaterializedInputFile]
    blockers: list[str] = Field(default_factory=lambda: list(_MATERIALIZATION_BLOCKERS))
    next_actions: list[str] = Field(default_factory=lambda: list(_MATERIALIZATION_NEXT_ACTIONS))
    materialization_permitted: bool = False
    filesystem_materialized: bool = False
    writes_files: bool = False
    creates_run_directory: bool = False
    final_input_approved: bool = False
    potcar_content_rendered: bool = False
    runner_dispatch_permitted: bool = False
    qualification_ceiling: str = "fixture_validated_only"
    side_effect_level: str = "P0"
    evidence_level: str = "dry_run"
    forbidden_outputs: list[str] = Field(default_factory=lambda: sorted(_FORBIDDEN_OUTPUTS))
    forbidden_side_effects: list[str] = Field(
        default_factory=lambda: sorted(_FORBIDDEN_SIDE_EFFECTS)
    )

    @model_validator(mode="after")
    def enforce_materialization_readiness_boundary(
        self,
    ) -> VaspInputMaterializationReadiness:
        _require_non_empty(self.readiness_id, "readiness_id")
        _require_non_empty(self.task_id, "task_id")
        if self.required_inputs != ["INCAR", "KPOINTS", "POSCAR", "POTCAR"]:
            raise QualificationBoundaryError(
                "VASP materialization readiness must cover INCAR/KPOINTS/POSCAR/POTCAR"
            )
        if [item.relative_path for item in self.file_manifest] != self.required_inputs:
            raise QualificationBoundaryError(
                "VASP materialization readiness manifest must match required inputs"
            )
        if any(item.would_write for item in self.file_manifest):
            raise ForbiddenSideEffectError("VASP materialization readiness manifest must not write")
        potcar = next(item for item in self.file_manifest if item.relative_path == "POTCAR")
        if potcar.write_mode != "selection_required":
            raise QualificationBoundaryError(
                "POTCAR must remain selection_required before materialization"
            )
        if set(self.blockers) != set(_MATERIALIZATION_BLOCKERS):
            raise QualificationBoundaryError(
                "VASP materialization readiness blockers boundary changed"
            )
        if set(self.next_actions) != set(_MATERIALIZATION_NEXT_ACTIONS):
            raise QualificationBoundaryError(
                "VASP materialization readiness next actions boundary changed"
            )
        if self.materialization_permitted:
            raise QualificationBoundaryError(
                "VASP materialization readiness cannot permit materialization"
            )
        if self.filesystem_materialized:
            raise ForbiddenSideEffectError(
                "VASP materialization readiness must not materialize files"
            )
        if self.writes_files:
            raise ForbiddenSideEffectError("VASP materialization readiness must not write files")
        if self.creates_run_directory:
            raise ForbiddenSideEffectError(
                "VASP materialization readiness must not create a run directory"
            )
        if self.final_input_approved:
            raise QualificationBoundaryError(
                "VASP materialization readiness cannot approve final inputs"
            )
        if self.potcar_content_rendered:
            raise QualificationBoundaryError(
                "VASP materialization readiness cannot render POTCAR content"
            )
        if self.runner_dispatch_permitted:
            raise ForbiddenSideEffectError(
                "VASP materialization readiness cannot permit runner dispatch"
            )
        if self.qualification_ceiling != "fixture_validated_only":
            raise QualificationBoundaryError(
                "VASP materialization readiness cannot exceed fixture_validated_only"
            )
        if self.side_effect_level != "P0":
            raise ForbiddenSideEffectError("VASP materialization readiness must stay at P0")
        if self.evidence_level != "dry_run":
            raise QualificationBoundaryError("VASP materialization readiness must remain dry_run")
        if set(self.forbidden_outputs) != _FORBIDDEN_OUTPUTS:
            raise ForbiddenSideEffectError("forbidden_outputs boundary changed")
        if set(self.forbidden_side_effects) != _FORBIDDEN_SIDE_EFFECTS:
            raise ForbiddenSideEffectError("forbidden_side_effects boundary changed")
        return self


class VaspInputMaterializationAuthorizationPreview(BaseModel):
    authorization_preview_id: str
    task_id: str
    readiness_id: str
    authorization_id: str
    workdir: Path
    required_inputs: list[str]
    required_authorization_command: str = _MATERIALIZATION_AUTHORIZATION_COMMAND
    file_manifest: list[MaterializedInputFile]
    final_input_gate: GateResult
    potcar_policy_gate: GateResult
    filesystem_authorization_gate: GateResult
    blockers: list[str] = Field(default_factory=list)
    next_actions: list[str] = Field(default_factory=list)
    filesystem_authorized: bool = False
    materialization_permitted: bool = False
    filesystem_materialized: bool = False
    writes_files: bool = False
    creates_run_directory: bool = False
    final_input_approved: bool = False
    potcar_content_rendered: bool = False
    runner_dispatch_permitted: bool = False
    qualification_ceiling: str = "fixture_validated_only"
    side_effect_level: str = "P0"
    evidence_level: str = "dry_run"
    forbidden_outputs: list[str] = Field(default_factory=lambda: sorted(_FORBIDDEN_OUTPUTS))
    forbidden_side_effects: list[str] = Field(
        default_factory=lambda: sorted(_FORBIDDEN_SIDE_EFFECTS)
    )

    @model_validator(mode="after")
    def enforce_materialization_authorization_preview_boundary(
        self,
    ) -> VaspInputMaterializationAuthorizationPreview:
        _require_non_empty(self.authorization_preview_id, "authorization_preview_id")
        _require_non_empty(self.task_id, "task_id")
        _require_non_empty(self.readiness_id, "readiness_id")
        _require_non_empty(self.authorization_id, "authorization_id")
        if self.required_authorization_command != _MATERIALIZATION_AUTHORIZATION_COMMAND:
            raise QualificationBoundaryError(
                "VASP materialization authorization command boundary changed"
            )
        if self.required_inputs != ["INCAR", "KPOINTS", "POSCAR", "POTCAR"]:
            raise QualificationBoundaryError(
                "VASP materialization authorization must cover INCAR/KPOINTS/POSCAR/POTCAR"
            )
        if [item.relative_path for item in self.file_manifest] != self.required_inputs:
            raise QualificationBoundaryError(
                "VASP materialization authorization manifest must match required inputs"
            )
        if any(item.would_write for item in self.file_manifest):
            raise ForbiddenSideEffectError(
                "VASP materialization authorization preview must not write"
            )
        if self.final_input_gate.status != GateStatus.BLOCKED:
            raise QualificationBoundaryError(
                "VASP final input gate must remain blocked before materialization"
            )
        if self.potcar_policy_gate.status != GateStatus.BLOCKED:
            raise QualificationBoundaryError(
                "VASP POTCAR policy gate must remain blocked before materialization"
            )
        expected_filesystem_authorized = (
            self.filesystem_authorization_gate.status == GateStatus.PASS
        )
        if self.filesystem_authorized != expected_filesystem_authorized:
            raise QualificationBoundaryError(
                "VASP filesystem authorization flag must mirror the gate result"
            )
        if self.materialization_permitted:
            raise QualificationBoundaryError(
                "VASP materialization authorization preview cannot permit materialization"
            )
        if self.filesystem_materialized:
            raise ForbiddenSideEffectError(
                "VASP materialization authorization preview must not materialize files"
            )
        if self.writes_files:
            raise ForbiddenSideEffectError(
                "VASP materialization authorization preview must not write files"
            )
        if self.creates_run_directory:
            raise ForbiddenSideEffectError(
                "VASP materialization authorization preview must not create a run directory"
            )
        if self.final_input_approved:
            raise QualificationBoundaryError(
                "VASP materialization authorization preview cannot approve final inputs"
            )
        if self.potcar_content_rendered:
            raise QualificationBoundaryError(
                "VASP materialization authorization preview cannot render POTCAR content"
            )
        if self.runner_dispatch_permitted:
            raise ForbiddenSideEffectError(
                "VASP materialization authorization preview cannot permit runner dispatch"
            )
        if self.qualification_ceiling != "fixture_validated_only":
            raise QualificationBoundaryError(
                "VASP materialization authorization preview cannot exceed fixture_validated_only"
            )
        if self.side_effect_level != "P0":
            raise ForbiddenSideEffectError(
                "VASP materialization authorization preview must stay at P0"
            )
        if self.evidence_level != "dry_run":
            raise QualificationBoundaryError(
                "VASP materialization authorization preview must remain dry_run"
            )
        if set(self.forbidden_outputs) != _FORBIDDEN_OUTPUTS:
            raise ForbiddenSideEffectError("forbidden_outputs boundary changed")
        if set(self.forbidden_side_effects) != _FORBIDDEN_SIDE_EFFECTS:
            raise ForbiddenSideEffectError("forbidden_side_effects boundary changed")
        return self


class VaspFinalInputMaterializationPreflight(BaseModel):
    preflight_id: str
    task_id: str
    preview_receipt_id: str
    research_decision_package_ref: str
    task_graph_ref: str
    method_decision_ref: str
    modeling_decision_ref: str
    parameter_decision_set_refs: list[str]
    authorization_ticket_ref: str
    workdir: Path
    required_inputs: list[str]
    input_bundle_preview: MaterializedInputBundle
    materialization_readiness: VaspInputMaterializationReadiness
    materialization_authorization_preview: VaspInputMaterializationAuthorizationPreview
    final_input_gate: GateResult
    potcar_policy_gate: GateResult
    filesystem_authorization_gate: GateResult
    file_manifest: list[MaterializedInputFile]
    blockers: list[str] = Field(default_factory=list)
    next_actions: list[str] = Field(default_factory=list)
    filesystem_authorized: bool = False
    final_input_compiler_permitted: bool = False
    materialization_permitted: bool = False
    filesystem_materialized: bool = False
    writes_files: bool = False
    creates_run_directory: bool = False
    final_input_approved: bool = False
    potcar_content_rendered: bool = False
    runner_dispatch_permitted: bool = False
    qualification_ceiling: str = "fixture_validated_only"
    side_effect_level: str = "P0"
    evidence_level: str = "dry_run"
    forbidden_outputs: list[str] = Field(default_factory=lambda: sorted(_FORBIDDEN_OUTPUTS))
    forbidden_side_effects: list[str] = Field(
        default_factory=lambda: sorted(_FORBIDDEN_SIDE_EFFECTS)
    )

    @model_validator(mode="after")
    def enforce_final_input_preflight_boundary(
        self,
    ) -> VaspFinalInputMaterializationPreflight:
        _require_non_empty(self.preflight_id, "preflight_id")
        _require_non_empty(self.task_id, "task_id")
        _require_non_empty(self.preview_receipt_id, "preview_receipt_id")
        _require_non_empty(self.research_decision_package_ref, "research_decision_package_ref")
        _require_non_empty(self.task_graph_ref, "task_graph_ref")
        _require_non_empty(self.method_decision_ref, "method_decision_ref")
        _require_non_empty(self.modeling_decision_ref, "modeling_decision_ref")
        _require_non_empty_list(self.parameter_decision_set_refs, "parameter_decision_set_refs")
        _require_non_empty(self.authorization_ticket_ref, "authorization_ticket_ref")
        if self.required_inputs != ["INCAR", "KPOINTS", "POSCAR", "POTCAR"]:
            raise QualificationBoundaryError(
                "VASP final input preflight must cover INCAR/KPOINTS/POSCAR/POTCAR"
            )
        if self.input_bundle_preview.task_id != self.task_id:
            raise QualificationBoundaryError(
                "VASP preflight bundle task_id must match the preview task"
            )
        if Path(self.input_bundle_preview.workdir) != Path(self.workdir):
            raise QualificationBoundaryError(
                "VASP preflight bundle workdir must match the preflight workdir"
            )
        if self.materialization_readiness.task_id != self.task_id:
            raise QualificationBoundaryError(
                "VASP preflight readiness task_id must match the preview task"
            )
        if Path(self.materialization_readiness.workdir) != Path(self.workdir):
            raise QualificationBoundaryError(
                "VASP preflight readiness workdir must match the preflight workdir"
            )
        if self.materialization_authorization_preview.task_id != self.task_id:
            raise QualificationBoundaryError(
                "VASP preflight authorization task_id must match the preview task"
            )
        if Path(self.materialization_authorization_preview.workdir) != Path(self.workdir):
            raise QualificationBoundaryError(
                "VASP preflight authorization workdir must match the preflight workdir"
            )
        if [item.relative_path for item in self.file_manifest] != self.required_inputs:
            raise QualificationBoundaryError(
                "VASP final input preflight manifest must match required inputs"
            )
        if any(item.would_write for item in self.file_manifest):
            raise ForbiddenSideEffectError("VASP final input preflight manifest must not write")
        if self.file_manifest[3].write_mode != "selection_required":
            raise QualificationBoundaryError(
                "POTCAR must remain selection_required in final input preflight"
            )
        if self.final_input_gate.status != GateStatus.BLOCKED:
            raise QualificationBoundaryError(
                "VASP final input preflight must keep final input gate blocked"
            )
        if self.potcar_policy_gate.status != GateStatus.BLOCKED:
            raise QualificationBoundaryError(
                "VASP final input preflight must keep POTCAR gate blocked"
            )
        expected_filesystem_authorized = (
            self.filesystem_authorization_gate.status == GateStatus.PASS
        )
        if self.filesystem_authorized != expected_filesystem_authorized:
            raise QualificationBoundaryError(
                "VASP preflight filesystem flag must mirror the gate result"
            )
        if not set(_PREFLIGHT_NEXT_ACTIONS).issubset(set(self.next_actions)):
            raise QualificationBoundaryError(
                "VASP final input preflight next actions boundary changed"
            )
        if self.final_input_compiler_permitted:
            raise QualificationBoundaryError(
                "VASP final input preflight cannot permit final input compilation"
            )
        if self.materialization_permitted:
            raise QualificationBoundaryError(
                "VASP final input preflight cannot permit materialization"
            )
        if self.filesystem_materialized:
            raise ForbiddenSideEffectError("VASP final input preflight must not materialize files")
        if self.writes_files:
            raise ForbiddenSideEffectError("VASP final input preflight must not write files")
        if self.creates_run_directory:
            raise ForbiddenSideEffectError(
                "VASP final input preflight must not create a run directory"
            )
        if self.final_input_approved:
            raise QualificationBoundaryError(
                "VASP final input preflight cannot approve final inputs"
            )
        if self.potcar_content_rendered:
            raise QualificationBoundaryError(
                "VASP final input preflight cannot render POTCAR content"
            )
        if self.runner_dispatch_permitted:
            raise ForbiddenSideEffectError(
                "VASP final input preflight cannot permit runner dispatch"
            )
        if self.qualification_ceiling != "fixture_validated_only":
            raise QualificationBoundaryError(
                "VASP final input preflight cannot exceed fixture_validated_only"
            )
        if self.side_effect_level != "P0":
            raise ForbiddenSideEffectError("VASP final input preflight must stay at P0")
        if self.evidence_level != "dry_run":
            raise QualificationBoundaryError("VASP final input preflight must remain dry_run")
        if set(self.forbidden_outputs) != _FORBIDDEN_OUTPUTS:
            raise ForbiddenSideEffectError("forbidden_outputs boundary changed")
        if set(self.forbidden_side_effects) != _FORBIDDEN_SIDE_EFFECTS:
            raise ForbiddenSideEffectError("forbidden_side_effects boundary changed")
        return self


class VaspInputPreviewReceipt(BaseModel):
    preview_receipt_id: str
    request_id: str
    task_family: VaspTaskFamily
    task_family_decision_ref: str
    research_decision_package_ref: str
    task_graph_ref: str
    method_decision_ref: str
    modeling_decision_ref: str
    parameter_decision_set_refs: list[str]
    authorization_ticket_ref: str
    periodic_structure_ref: str
    method_profile_ref: str
    input_role_previews: list[MaterializedInputFile]
    compiled_input_previews: list[VaspInputTextPreview]
    blockers: list[str] = Field(default_factory=list)
    next_actions: list[str] = Field(default_factory=list)
    writes_files: bool = False
    creates_run_directory: bool = False
    final_input_approved: bool = False
    rejected_remote_execution: bool = True
    qualification_ceiling: str = "fixture_validated_only"
    side_effect_level: str = "P0"
    evidence_level: str = "dry_run"
    source_refs: list[str] = Field(default_factory=list)
    forbidden_outputs: list[str] = Field(default_factory=lambda: sorted(_FORBIDDEN_OUTPUTS))
    forbidden_side_effects: list[str] = Field(
        default_factory=lambda: sorted(_FORBIDDEN_SIDE_EFFECTS)
    )

    @model_validator(mode="after")
    def enforce_preview_boundary(self) -> VaspInputPreviewReceipt:
        _require_non_empty(self.preview_receipt_id, "preview_receipt_id")
        _require_non_empty(self.request_id, "request_id")
        if self.qualification_ceiling != "fixture_validated_only":
            raise QualificationBoundaryError(
                "VASP input preview cannot exceed fixture_validated_only"
            )
        if self.side_effect_level != "P0":
            raise ForbiddenSideEffectError("VASP input preview must stay at P0")
        if self.writes_files:
            raise ForbiddenSideEffectError("VASP input preview must not write files")
        if self.creates_run_directory:
            raise ForbiddenSideEffectError("VASP input preview must not create a run directory")
        if self.final_input_approved:
            raise QualificationBoundaryError("VASP input preview cannot approve final inputs")
        if self.rejected_remote_execution is not True:
            raise ForbiddenSideEffectError("VASP input preview must reject remote execution")
        if set(self.forbidden_outputs) != _FORBIDDEN_OUTPUTS:
            raise ForbiddenSideEffectError("forbidden_outputs boundary changed")
        if set(self.forbidden_side_effects) != _FORBIDDEN_SIDE_EFFECTS:
            raise ForbiddenSideEffectError("forbidden_side_effects boundary changed")
        if {item.relative_path for item in self.input_role_previews} != {
            "INCAR",
            "KPOINTS",
            "POSCAR",
            "POTCAR",
        }:
            raise QualificationBoundaryError(
                "VASP input preview must include INCAR/KPOINTS/POSCAR/POTCAR roles"
            )
        if any(item.would_write for item in self.input_role_previews):
            raise ForbiddenSideEffectError("VASP input preview roles must not write")
        if {item.relative_path for item in self.compiled_input_previews} != {
            "INCAR",
            "KPOINTS",
            "POSCAR",
            "POTCAR",
        }:
            raise QualificationBoundaryError(
                "VASP input preview must include compiled INCAR/KPOINTS/POSCAR/POTCAR previews"
            )
        if any(item.would_write for item in self.compiled_input_previews):
            raise ForbiddenSideEffectError("VASP input text previews must not write")
        return self


def compile_vasp_input_preview(
    request: VaspInputPreviewRequest,
) -> VaspInputPreviewReceipt:
    _enforce_task_family_boundary(request.task_family_decision)
    return VaspInputPreviewReceipt(
        preview_receipt_id=f"{request.request_id}.receipt",
        request_id=request.request_id,
        task_family=request.task_family_decision.task_family,
        task_family_decision_ref=request.task_family_decision.decision_id,
        research_decision_package_ref=request.research_decision_package_ref,
        task_graph_ref=request.task_graph_ref,
        method_decision_ref=request.method_decision_ref,
        modeling_decision_ref=request.modeling_decision_ref,
        parameter_decision_set_refs=list(request.parameter_decision_set_refs),
        authorization_ticket_ref=request.authorization_ticket_ref,
        periodic_structure_ref=request.periodic_structure_ref,
        method_profile_ref=request.method_profile_ref,
        input_role_previews=_build_preview_roles(),
        compiled_input_previews=_build_compiled_input_previews(request),
        blockers=[
            "potcar_selection_required_before_final_input",
            "final_input_compilation_not_approved_by_preview",
        ],
        next_actions=[
            "review_preview_against_method_modeling_parameter_decisions",
            "route_to_final_input_compile_only_after_authorized_method_gate",
        ],
        source_refs=list(request.source_refs),
    )


def build_vasp_preview_materialized_input_bundle(
    receipt: VaspInputPreviewReceipt,
    workdir: Path,
) -> MaterializedInputBundle:
    if receipt.writes_files:
        raise ForbiddenSideEffectError("VASP preview bundle must not write files")
    if receipt.creates_run_directory:
        raise ForbiddenSideEffectError("VASP preview bundle must not create a run directory")
    if receipt.final_input_approved:
        raise QualificationBoundaryError("VASP preview bundle cannot approve final inputs")
    return MaterializedInputBundle(
        task_id=receipt.request_id,
        workdir=Path(workdir),
        command_preview=[
            "preview-only: build VASP MaterializedInputBundle from receipt "
            f"{receipt.preview_receipt_id}",
            f"request: {receipt.request_id}",
            f"research-decision-package: {receipt.research_decision_package_ref}",
            f"task-graph: {receipt.task_graph_ref}",
            f"authorization-ticket: {receipt.authorization_ticket_ref}",
            "no-write: manifest mirrors VaspInputPreviewReceipt.input_role_previews",
            "blocked: final_input_approved=false; POTCAR selection_required; "
            "runner dispatch not allowed",
        ],
        file_manifest=[
            input_role.model_copy(deep=True) for input_role in receipt.input_role_previews
        ],
    )


def evaluate_vasp_input_materialization_readiness(
    bundle: MaterializedInputBundle,
) -> VaspInputMaterializationReadiness:
    return VaspInputMaterializationReadiness(
        readiness_id=f"vasp-input-materialization-readiness.{bundle.task_id}",
        task_id=bundle.task_id,
        workdir=Path(bundle.workdir),
        required_inputs=["INCAR", "KPOINTS", "POSCAR", "POTCAR"],
        file_manifest=[file.model_copy(deep=True) for file in bundle.file_manifest],
    )


def preview_vasp_input_materialization_authorization(
    readiness: VaspInputMaterializationReadiness,
    authorization: ComputeAuthorization,
) -> VaspInputMaterializationAuthorizationPreview:
    if readiness.materialization_permitted:
        raise QualificationBoundaryError(
            "VASP materialization authorization cannot start from permitted readiness"
        )
    if readiness.filesystem_materialized:
        raise ForbiddenSideEffectError(
            "VASP materialization authorization cannot start from materialized readiness"
        )
    if readiness.writes_files:
        raise ForbiddenSideEffectError(
            "VASP materialization authorization cannot start from write-capable readiness"
        )
    if readiness.final_input_approved:
        raise QualificationBoundaryError(
            "VASP materialization authorization cannot start from approved final inputs"
        )
    if readiness.potcar_content_rendered:
        raise QualificationBoundaryError(
            "VASP materialization authorization cannot start from rendered POTCAR content"
        )

    filesystem_blockers = _filesystem_authorization_blockers(authorization)
    blockers = list(
        dict.fromkeys(
            [
                "final_input_approval_required_before_materialization",
                "potcar_policy_selection_required_before_materialization",
                *filesystem_blockers,
            ]
        )
    )
    next_actions = list(_AUTHORIZATION_NEXT_ACTIONS)
    if filesystem_blockers:
        next_actions.append("refresh_materialization_compute_authorization")

    return VaspInputMaterializationAuthorizationPreview(
        authorization_preview_id=(f"vasp-input-materialization-authorization.{readiness.task_id}"),
        task_id=readiness.task_id,
        readiness_id=readiness.readiness_id,
        authorization_id=authorization.authorization_id,
        workdir=Path(readiness.workdir),
        required_inputs=list(readiness.required_inputs),
        file_manifest=[file.model_copy(deep=True) for file in readiness.file_manifest],
        final_input_gate=_blocked_gate(
            gate_id="vasp.input_materialization.final_input_approval",
            blocker="final_input_approval_required_before_materialization",
            message="Final VASP input approval is required before materialization.",
            evidence_ref=readiness.readiness_id,
        ),
        potcar_policy_gate=_blocked_gate(
            gate_id="vasp.input_materialization.potcar_policy",
            blocker="potcar_policy_selection_required_before_materialization",
            message="POTCAR policy and license boundary must be resolved before materialization.",
            evidence_ref=readiness.readiness_id,
        ),
        filesystem_authorization_gate=_filesystem_authorization_gate(
            authorization,
            filesystem_blockers,
        ),
        blockers=blockers,
        next_actions=next_actions,
        filesystem_authorized=not filesystem_blockers,
    )


def build_vasp_final_input_materialization_preflight(
    receipt: VaspInputPreviewReceipt,
    workdir: Path,
    authorization: ComputeAuthorization,
) -> VaspFinalInputMaterializationPreflight:
    bundle = build_vasp_preview_materialized_input_bundle(receipt, workdir)
    readiness = evaluate_vasp_input_materialization_readiness(bundle)
    authorization_preview = preview_vasp_input_materialization_authorization(
        readiness,
        authorization,
    )
    blockers = list(dict.fromkeys([*readiness.blockers, *authorization_preview.blockers]))
    next_actions = list(
        dict.fromkeys(
            [
                *authorization_preview.next_actions,
                *readiness.next_actions,
                *_PREFLIGHT_NEXT_ACTIONS,
            ]
        )
    )

    return VaspFinalInputMaterializationPreflight(
        preflight_id=f"vasp-final-input-materialization-preflight.{receipt.request_id}",
        task_id=receipt.request_id,
        preview_receipt_id=receipt.preview_receipt_id,
        research_decision_package_ref=receipt.research_decision_package_ref,
        task_graph_ref=receipt.task_graph_ref,
        method_decision_ref=receipt.method_decision_ref,
        modeling_decision_ref=receipt.modeling_decision_ref,
        parameter_decision_set_refs=list(receipt.parameter_decision_set_refs),
        authorization_ticket_ref=receipt.authorization_ticket_ref,
        workdir=Path(workdir),
        required_inputs=list(readiness.required_inputs),
        input_bundle_preview=bundle,
        materialization_readiness=readiness,
        materialization_authorization_preview=authorization_preview,
        final_input_gate=authorization_preview.final_input_gate,
        potcar_policy_gate=authorization_preview.potcar_policy_gate,
        filesystem_authorization_gate=authorization_preview.filesystem_authorization_gate,
        file_manifest=[file.model_copy(deep=True) for file in readiness.file_manifest],
        blockers=blockers,
        next_actions=next_actions,
        filesystem_authorized=authorization_preview.filesystem_authorized,
    )


def _blocked_gate(
    *,
    gate_id: str,
    blocker: str,
    message: str,
    evidence_ref: str,
) -> GateResult:
    return GateResult(
        gate_id=gate_id,
        status=GateStatus.BLOCKED,
        severity=Severity.HIGH,
        message=message,
        evidence_refs=[evidence_ref],
        blockers=[blocker],
        recommendations=[message],
    )


def _filesystem_authorization_blockers(
    authorization: ComputeAuthorization,
) -> list[str]:
    blockers: list[str] = []
    if authorization.expires_at <= datetime.now(UTC):
        blockers.append("compute_authorization_expired")
    if _MATERIALIZATION_AUTHORIZATION_COMMAND not in authorization.allowed_commands:
        blockers.append("materialization_command_not_authorized")
    return blockers


def _filesystem_authorization_gate(
    authorization: ComputeAuthorization,
    blockers: list[str],
) -> GateResult:
    recommendations: list[str] = []
    if "compute_authorization_expired" in blockers:
        recommendations.append("Create a fresh ComputeAuthorization.")
    if "materialization_command_not_authorized" in blockers:
        recommendations.append(f"Add {_MATERIALIZATION_AUTHORIZATION_COMMAND} to allowed_commands.")
    return GateResult(
        gate_id="vasp.input_materialization.filesystem_authorization",
        status=GateStatus.PASS if not blockers else GateStatus.FAIL,
        severity=Severity.INFO if not blockers else Severity.HIGH,
        message=(
            "VASP materialization command scope is authorized for preview only."
            if not blockers
            else "VASP materialization command scope is not authorized."
        ),
        evidence_refs=[authorization.authorization_id],
        blockers=list(blockers),
        recommendations=recommendations,
    )


def _build_preview_roles() -> list[MaterializedInputFile]:
    return [
        MaterializedInputFile(
            relative_path="INCAR",
            role="parameter_input",
            description=(
                "Planned VASP parameter input role from MethodDecision and "
                "ParameterDecisionSet refs; no INCAR tags are rendered."
            ),
            write_mode="dry_run_preview",
            would_write=False,
            limitations=[_PREVIEW_LIMITATION],
        ),
        MaterializedInputFile(
            relative_path="KPOINTS",
            role="kpoint_input",
            description=(
                "Planned VASP k-point input role from MethodDecision refs; no mesh "
                "or path is rendered."
            ),
            write_mode="dry_run_preview",
            would_write=False,
            limitations=[_PREVIEW_LIMITATION],
        ),
        MaterializedInputFile(
            relative_path="POSCAR",
            role="structure_input",
            description=(
                "Planned VASP periodic-structure input role from the structure ref; "
                "no coordinates are rendered."
            ),
            write_mode="dry_run_preview",
            would_write=False,
            limitations=[_PREVIEW_LIMITATION],
        ),
        MaterializedInputFile(
            relative_path="POTCAR",
            role="pseudopotential_input",
            description=(
                "Planned VASP pseudopotential input role; no POTCAR is selected or "
                "rendered in this preview."
            ),
            write_mode="selection_required",
            would_write=False,
            limitations=[
                "POTCAR role is required before final input compilation, but "
                "pseudopotential selection is outside this preview slice."
            ],
        ),
    ]


def _build_compiled_input_previews(
    request: VaspInputPreviewRequest,
) -> list[VaspInputTextPreview]:
    parameter_refs = ", ".join(request.parameter_decision_set_refs)
    return [
        VaspInputTextPreview(
            relative_path="INCAR",
            role="parameter_input",
            preview_text="\n".join(
                [
                    "# Chem Compute VASP INCAR preview",
                    "# preview_only = true",
                    f"SYSTEM = {request.periodic_structure_ref}",
                    f"# method_decision_ref = {request.method_decision_ref}",
                    f"# modeling_decision_ref = {request.modeling_decision_ref}",
                    f"# parameter_decision_set_refs = {parameter_refs}",
                    f"# method_profile_ref = {request.method_profile_ref}",
                    "# final_input_approved = false",
                ]
            ),
            write_mode="dry_run_preview",
            limitations=[_PREVIEW_LIMITATION],
        ),
        VaspInputTextPreview(
            relative_path="KPOINTS",
            role="kpoint_input",
            preview_text="\n".join(
                [
                    "Chem Compute VASP KPOINTS preview",
                    "0",
                    "Gamma",
                    "1 1 1",
                    "0 0 0",
                    "# preview_only = true",
                    f"# method_profile_ref = {request.method_profile_ref}",
                ]
            ),
            write_mode="dry_run_preview",
            limitations=[
                _PREVIEW_LIMITATION,
                "Gamma 1x1x1 is a deterministic fixture preview, not a k-point policy approval.",
            ],
        ),
        VaspInputTextPreview(
            relative_path="POSCAR",
            role="structure_input",
            preview_text="\n".join(
                [
                    "Chem Compute VASP POSCAR preview",
                    f"# structure_ref = {request.periodic_structure_ref}",
                    "# coordinates_not_rendered = true",
                    "# preview_only = true",
                ]
            ),
            write_mode="dry_run_preview",
            limitations=[
                _PREVIEW_LIMITATION,
                "Structure coordinates and lattice vectors are not rendered by this preview slice.",
            ],
        ),
        VaspInputTextPreview(
            relative_path="POTCAR",
            role="pseudopotential_input",
            preview_text=None,
            write_mode="selection_required",
            limitations=[
                "POTCAR selection and content rendering require a later authorized pseudopotential policy gate."
            ],
        ),
    ]


def _enforce_task_family_boundary(decision: VaspTaskFamilyDecision) -> None:
    if decision.review_required:
        raise QualificationBoundaryError(
            "VASP input preview requires a resolved task-family decision"
        )
    if decision.task_family in {
        VaspTaskFamily.REVIEW_REQUIRED,
        VaspTaskFamily.UNSUPPORTED,
    }:
        raise QualificationBoundaryError("VASP input preview requires a supported task family")
    if not _REQUIRED_TASK_FAMILY_INPUTS.issubset(set(decision.required_inputs)):
        raise QualificationBoundaryError(
            "VASP input preview requires task_family, periodic_structure, and method_profile inputs"
        )
    if decision.rejected_remote_execution is not True:
        raise ForbiddenSideEffectError(
            "VASP input preview requires task-family intake to reject remote execution"
        )
    if decision.side_effect_level != "P0":
        raise ForbiddenSideEffectError("VASP input preview must stay at P0")
    if decision.qualification_ceiling != "fixture_validated_only":
        raise QualificationBoundaryError("VASP input preview cannot exceed fixture_validated_only")


def _require_non_empty(value: str | None, field_name: str) -> None:
    if value is None or not value.strip():
        raise ValueError(f"{field_name} is required")


def _require_non_empty_list(values: list[str], field_name: str) -> None:
    if not values or any(not value.strip() for value in values):
        raise ValueError(f"{field_name} must contain at least one non-empty ref")


def _validate_render_structure(
    request: VaspInputRenderingRequest | VaspDailyInputRenderingRequest,
) -> None:
    if request.method_profile.engine_family != EngineFamily.VASP:
        raise ValueError("VASP input rendering requires a VASP method profile")
    if (
        request.canonical_structure.coordinate_ref.ref_id
        != request.coordinate_set.coordinate_set_id
    ):
        raise ValueError("canonical_structure.coordinate_ref must match coordinate_set")
    if request.canonical_structure.element_symbols != request.coordinate_set.atom_labels:
        raise ValueError("canonical_structure.element_symbols must match coordinate_set labels")
    if request.canonical_structure.periodic_boundary_flags != (True, True, True):
        raise ValueError("VASP input rendering requires fully periodic boundary flags")
    if request.coordinate_mode != request.coordinate_set.coordinate_system.lower():
        raise ValueError("coordinate_mode must match coordinate_set.coordinate_system")
    expected_unit = "fractional" if request.coordinate_mode == "direct" else "angstrom"
    if request.coordinate_set.unit.lower() != expected_unit:
        raise ValueError(
            f"{request.coordinate_mode} coordinates require coordinate_set.unit={expected_unit}"
        )
    if len(request.selective_dynamics_flags) != request.coordinate_set.atom_count:
        raise ValueError("selective_dynamics_flags must match coordinate count")
    _validate_lattice_vectors(request.lattice_vectors_angstrom)
    element_order = _ordered_element_labels(request.coordinate_set.atom_labels)
    if request.potcar_policy.element_order != element_order:
        raise ValueError("potcar_policy.element_order must match grouped structure elements")


def _validate_lattice_vectors(vectors: list[tuple[float, float, float]]) -> None:
    if len(vectors) != 3 or any(len(vector) != 3 for vector in vectors):
        raise ValueError("lattice_vectors_angstrom must contain exactly three 3D vectors")
    if any(not math.isfinite(component) for vector in vectors for component in vector):
        raise ValueError("lattice_vectors_angstrom values must be finite")
    a, b, c = vectors
    volume = (
        a[0] * (b[1] * c[2] - b[2] * c[1])
        - a[1] * (b[0] * c[2] - b[2] * c[0])
        + a[2] * (b[0] * c[1] - b[1] * c[0])
    )
    if math.isclose(volume, 0.0, abs_tol=1e-12):
        raise ValueError("lattice_vectors_angstrom must span a non-zero cell volume")


def _validate_incar_tags(tags: Mapping[str, str | int | float | bool]) -> None:
    if not tags:
        raise ValueError("incar_tags must be non-empty")
    for name, value in tags.items():
        if not name or name != name.upper() or not name.replace("_", "").isalnum():
            raise ValueError("incar_tags keys must be uppercase VASP tag names")
        if isinstance(value, float) and not math.isfinite(value):
            raise ValueError(f"incar_tags.{name} must be finite")


def _authoritative_vasp_input_values(
    values: Mapping[str, object],
) -> tuple[dict[str, str | int | float | bool], VaspKpointsSpec | None, float | None]:
    incar: dict[str, str | int | float | bool] = {}
    kpoints: VaspKpointsSpec | None = None
    slab_vacuum: float | None = None
    unsupported: list[str] = []
    direct_incar = ("vasp.incar.", "incar.")
    gga_functionals = {"pbe": "PE", "pbesol": "PS", "rpbe": "RP", "revpbe": "RE"}
    parameter_tags = {
        "parameter.vasp.energy_cutoff": "ENCUT",
        "parameter.vasp.neb_images": "IMAGES",
        "parameter.vasp.spring_constant": "SPRING",
    }
    for key, value in values.items():
        if key.startswith(direct_incar):
            tag = key.removeprefix("vasp.incar.").removeprefix("incar.").upper()
        elif key in parameter_tags:
            tag = parameter_tags[key]
        elif key == "parameter.vasp.exchange_correlation":
            functional = value.strip().casefold() if isinstance(value, str) else ""
            gga_tag = gga_functionals.get(functional)
            if gga_tag is None:
                raise ValueError(f"unsupported VASP exchange-correlation decision: {value!r}")
            tag, value = "GGA", gga_tag
        elif key == "parameter.vasp.slab_vacuum":
            if (
                isinstance(value, bool)
                or not isinstance(value, int | float)
                or not math.isfinite(value)
                or value <= 0
            ):
                raise ValueError("parameter.vasp.slab_vacuum must be a positive finite number")
            slab_vacuum = float(value)
            continue
        elif key == "parameter.vasp.kpoints":
            kpoints = VaspKpointsSpec.model_validate(value)
            continue
        else:
            unsupported.append(key)
            continue
        if not isinstance(value, (str, int, float, bool)):
            raise ValueError(f"authoritative VASP INCAR value for {tag} is not scalar")
        if isinstance(value, float) and not math.isfinite(value):
            raise ValueError(f"authoritative VASP INCAR value for {tag} must be finite")
        if isinstance(value, str) and ("\n" in value or "\r" in value):
            raise ValueError(f"authoritative VASP INCAR value for {tag} must be one line")
        if key == "parameter.vasp.energy_cutoff" and (
            isinstance(value, bool)
            or not isinstance(value, int | float)
            or not math.isfinite(value)
            or value <= 0
        ):
            raise ValueError("parameter.vasp.energy_cutoff must be a positive finite number")
        if key == "parameter.vasp.neb_images" and (
            isinstance(value, bool) or not isinstance(value, int) or value < 1
        ):
            raise ValueError("parameter.vasp.neb_images must be a positive integer")
        if key == "parameter.vasp.spring_constant" and (
            isinstance(value, bool)
            or not isinstance(value, int | float)
            or not math.isfinite(value)
        ):
            raise ValueError("parameter.vasp.spring_constant must be a finite number")
        if tag in incar and incar[tag] != value:
            raise ValueError(f"conflicting authoritative VASP values for INCAR {tag}")
        incar[tag] = value
    if unsupported:
        raise ValueError(
            "VASP input compiler cannot consume authoritative parameter decisions: "
            + ", ".join(sorted(unsupported))
        )
    return incar, kpoints, slab_vacuum


def _slab_vacuum_gap_angstrom(
    request: VaspInputRenderingRequest | VaspDailyInputRenderingRequest,
) -> float:
    a, b, c = request.lattice_vectors_angstrom
    normal = (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )
    normal_length = math.sqrt(sum(component * component for component in normal))
    if math.isclose(normal_length, 0.0, abs_tol=1e-12):
        raise ValueError("VASP slab surface vectors must span a non-zero area")
    unit_normal = tuple(component / normal_length for component in normal)
    signed_height = sum(component * axis for component, axis in zip(c, unit_normal, strict=True))
    cell_height = abs(signed_height)
    if math.isclose(cell_height, 0.0, abs_tol=1e-12):
        raise ValueError("VASP slab cell vector must have a non-zero surface-normal component")

    if request.coordinate_mode == "direct":
        fractional_heights = [
            coordinate[2] % 1.0 for coordinate in request.coordinate_set.coordinates
        ]
    else:
        fractional_heights = [
            (
                sum(
                    component * axis
                    for component, axis in zip(coordinate, unit_normal, strict=True)
                )
                / signed_height
            )
            % 1.0
            for coordinate in request.coordinate_set.coordinates
        ]
    if any(not math.isfinite(value) for value in fractional_heights):
        raise ValueError("VASP slab coordinates must be finite to validate vacuum thickness")

    ordered = sorted(fractional_heights)
    periodic_gaps = [after - before for before, after in pairwise(ordered)]
    periodic_gaps.append(1.0 - ordered[-1] + ordered[0])
    return max(periodic_gaps) * cell_height


def _ordered_element_labels(atom_labels: list[str]) -> list[str]:
    element_order: list[str] = []
    closed_elements: set[str] = set()
    current_element: str | None = None
    for label in atom_labels:
        if label != current_element:
            if label in closed_elements:
                raise ValueError(
                    "POSCAR rendering requires coordinate labels grouped by element order"
                )
            if current_element is not None:
                closed_elements.add(current_element)
            element_order.append(label)
            current_element = label
    return element_order


def _render_vasp_input_files(
    request: VaspInputRenderingRequest | VaspDailyInputRenderingRequest,
    *,
    incar_receipt_version: str = _DAILY_RENDERING_V3,
) -> list[VaspRenderedInputFile]:
    element_order = _ordered_element_labels(request.coordinate_set.atom_labels)
    element_counts = [
        request.coordinate_set.atom_labels.count(element) for element in element_order
    ]
    return [
        _rendered_input_file(
            relative_path="POSCAR",
            role="structure_input",
            content=_render_poscar(request, element_order, element_counts),
        ),
        _rendered_input_file(
            relative_path="INCAR",
            role="parameter_input",
            content=(
                _render_legacy_incar(request.incar_tags)
                if incar_receipt_version == _DAILY_RENDERING_V1
                else render_annotated_incar(
                    {tag: _format_incar_value(value) for tag, value in request.incar_tags.items()},
                    task_family=request.task_family or "unspecified",
                    parameter_reasons=request.parameter_reasons,
                    vasp_version=request.vasp_version,
                    display_full_catalog=incar_receipt_version == _DAILY_RENDERING_V2,
                )
            ),
        ),
        _rendered_input_file(
            relative_path="KPOINTS",
            role="kpoint_input",
            content=_render_kpoints(request),
        ),
        _rendered_input_file(
            relative_path="POTCAR.manifest.json",
            role="pseudopotential_manifest",
            content=_render_potcar_manifest(
                request.potcar_policy,
                content_sha256=request.potcar_content_sha256,
                byte_length=request.potcar_byte_length,
            ),
        ),
    ]


def _render_poscar(
    request: VaspInputRenderingRequest | VaspDailyInputRenderingRequest,
    element_order: list[str],
    element_counts: list[int],
) -> str:
    coordinate_mode = "Direct" if request.coordinate_mode == "direct" else "Cartesian"
    lines = [
        f"Chem Compute VASP input: {request.render_id}",
        "1.0",
        *[
            " ".join(_format_number(value) for value in vector)
            for vector in request.lattice_vectors_angstrom
        ],
        " ".join(element_order),
        " ".join(str(count) for count in element_counts),
        "Selective dynamics",
        coordinate_mode,
    ]
    for coordinate, flags in zip(
        request.coordinate_set.coordinates, request.selective_dynamics_flags, strict=True
    ):
        flag_text = " ".join("T" if enabled else "F" for enabled in flags)
        coordinate_text = " ".join(_format_number(value) for value in coordinate)
        lines.append(f"{coordinate_text} {flag_text}")
    return "\n".join(lines)


def _render_legacy_incar(tags: Mapping[str, str | int | float | bool]) -> str:
    return "\n".join(f"{name} = {_format_incar_value(tags[name])}" for name in sorted(tags))


def _render_kpoints(
    request: VaspInputRenderingRequest | VaspDailyInputRenderingRequest,
) -> str:
    kpoints = request.kpoints
    if kpoints is None:
        raise ValueError("VASP KPOINTS are required for rendering")
    mode = "Gamma" if kpoints.mode == "gamma" else "Monkhorst-Pack"
    mesh = " ".join(str(value) for value in kpoints.mesh)
    shift = " ".join(_format_number(value) for value in kpoints.shift)
    return "\n".join(
        [
            f"Chem Compute VASP KPOINTS: {request.render_id}",
            "0",
            mode,
            mesh,
            shift,
        ]
    )


def _render_potcar_manifest(
    policy: VaspPotcarPolicyManifest,
    *,
    content_sha256: str,
    byte_length: int,
) -> str:
    return json.dumps(
        {
            "content_rendering": "digest_bound_not_embedded",
            "content_hashes": policy.content_hashes,
            "potcar_content_sha256": content_sha256,
            "potcar_byte_length": byte_length,
            "element_order": policy.element_order,
            "policy_ref": policy.policy_ref,
            "potential_refs": policy.potential_refs,
        },
        ensure_ascii=True,
        sort_keys=True,
        separators=(",", ":"),
    )


def _rendered_input_file(*, relative_path: str, role: str, content: str) -> VaspRenderedInputFile:
    return VaspRenderedInputFile(
        relative_path=relative_path,
        role=role,
        content=content,
        content_sha256=_content_sha256(content),
    )


def _format_incar_value(value: str | int | float | bool) -> str:
    if isinstance(value, bool):
        return ".TRUE." if value else ".FALSE."
    if isinstance(value, float):
        return _format_number(value)
    return str(value)


def _format_number(value: float | int) -> str:
    return format(value, ".12g")


def _content_sha256(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()
