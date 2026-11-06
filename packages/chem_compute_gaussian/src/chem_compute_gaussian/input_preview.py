from __future__ import annotations

import json
from hashlib import sha256

from chem_compute_core.contracts import (
    DecisionBoundInputManifest,
    EngineFamily,
    ScientificDecisionContext,
)
from chem_compute_core.input_manifest import (
    compiled_input_file_binding,
    issue_decision_bound_input_manifest,
)
from pydantic import BaseModel, Field, model_validator

from chem_compute_gaussian.molecule_ops import (
    GaussianForbiddenSideEffectError,
    GaussianMoleculePreview,
    GaussianQualificationBoundaryError,
)


class GaussianInputPreviewPackage(BaseModel):
    input_preview_id: str
    canonical_object_ref: str
    coordinate_set_ref: str
    molecule_preview_ref: str
    route_preview_ref: str
    research_decision_package_ref: str
    modeling_decision_ref: str
    parameter_decision_set_refs: list[str]
    method_decision_ref: str
    method_profile_ref: str
    method_profile_engine_family: EngineFamily
    method_profile_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    task_graph_ref: str
    route_lines: list[str] = Field(min_length=1)
    input_sections: list[str] = Field(min_length=1)
    charge_multiplicity_line: str
    geometry_source_ref: str
    link0_intent: list[str] = Field(default_factory=list)
    blockers: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    next_actions: list[str] = Field(default_factory=list)
    gjf_preview_ready: bool = True
    writes_files: bool = False
    creates_run_directory: bool = False
    final_input_approved: bool = False
    rejected_remote_execution: bool = True
    qualification_ceiling: str = "fixture_validated_only"
    side_effect_level: str = "P0"
    evidence_level: str = "dry_run"
    forbidden_outputs: list[str] = Field(
        default_factory=lambda: [
            "RunHandle",
            "accepted_claim",
            "capability_promoted",
            "final_success",
            "remote_submit_receipt",
            "scientific_conclusion",
        ]
    )
    decision_bound_input_manifest: DecisionBoundInputManifest | None = None

    @model_validator(mode="after")
    def enforce_input_preview_boundary(self) -> GaussianInputPreviewPackage:
        for field_name in (
            "canonical_object_ref",
            "coordinate_set_ref",
            "method_decision_ref",
            "method_profile_ref",
        ):
            if not getattr(self, field_name).strip():
                raise ValueError(f"{field_name} must be a non-empty string")
        if self.method_profile_engine_family != EngineFamily.GAUSSIAN:
            raise ValueError("Gaussian input preview requires a Gaussian method profile")
        if self.writes_files:
            raise GaussianForbiddenSideEffectError("Gaussian input preview must not write files")
        if self.creates_run_directory:
            raise GaussianForbiddenSideEffectError(
                "Gaussian input preview must not create a run directory"
            )
        if self.final_input_approved:
            raise GaussianQualificationBoundaryError(
                "Gaussian input preview cannot approve final inputs"
            )
        if self.rejected_remote_execution is not True:
            raise GaussianForbiddenSideEffectError(
                "Gaussian input preview must reject remote execution"
            )
        if self.qualification_ceiling != "fixture_validated_only":
            raise GaussianQualificationBoundaryError(
                "Gaussian input preview cannot exceed fixture_validated_only"
            )
        if self.side_effect_level != "P0":
            raise GaussianForbiddenSideEffectError("Gaussian input preview must stay at P0")
        if self.evidence_level != "dry_run":
            raise GaussianQualificationBoundaryError(
                "Gaussian input preview evidence must stay dry_run"
            )
        if self.blockers and self.gjf_preview_ready:
            raise GaussianQualificationBoundaryError(
                "blocked Gaussian input previews cannot be marked ready"
            )
        return self


def build_gaussian_input_preview(
    molecule_preview: GaussianMoleculePreview,
) -> GaussianInputPreviewPackage:
    blockers = list(molecule_preview.blockers)
    next_actions = list(
        dict.fromkeys(
            [
                *molecule_preview.next_actions,
                "bind_checkpoint_and_resource_policy_before_final_gjf_materialization",
                "do_not_write_gjf_until_final_input_approval_is_recorded",
            ]
        )
    )
    preview = GaussianInputPreviewPackage(
        input_preview_id=f"gaussian-input-preview.{molecule_preview.request_id}",
        canonical_object_ref=molecule_preview.canonical_molecule_ref,
        coordinate_set_ref=molecule_preview.coordinate_ref or "",
        molecule_preview_ref=molecule_preview.preview_id,
        route_preview_ref=molecule_preview.route_preview_ref,
        research_decision_package_ref=molecule_preview.research_decision_package_ref,
        modeling_decision_ref=molecule_preview.modeling_decision_ref,
        parameter_decision_set_refs=list(molecule_preview.parameter_decision_set_refs),
        method_decision_ref=molecule_preview.method_decision_ref,
        method_profile_ref=molecule_preview.method_profile_ref,
        method_profile_engine_family=molecule_preview.method_profile_engine_family,
        method_profile_sha256=molecule_preview.method_profile_sha256,
        task_graph_ref=molecule_preview.task_graph_ref,
        route_lines=list(molecule_preview.route_lines),
        input_sections=[
            "link0",
            "route",
            "title",
            "charge_multiplicity",
            "molecule_geometry_ref",
        ],
        charge_multiplicity_line=(
            f"{molecule_preview.charge} {molecule_preview.spin_multiplicity}"
        ),
        geometry_source_ref=molecule_preview.coordinate_ref or "",
        link0_intent=[
            "checkpoint_policy_required_before_final_input",
            "resource_envelope_required_before_submit",
        ],
        blockers=blockers,
        next_actions=next_actions,
        gjf_preview_ready=not blockers,
    )
    if molecule_preview.decision_context is None:
        return preview
    return preview.model_copy(
        update={
            "decision_bound_input_manifest": issue_decision_bound_input_manifest(
                engine_family=EngineFamily.GAUSSIAN,
                candidate_ref=preview.input_preview_id,
                decision_context=molecule_preview.decision_context,
                files=(
                    compiled_input_file_binding(
                        relative_path="gaussian-input-preview.json",
                        role="gaussian_compiled_input_preview",
                        content=_compiled_preview_bytes(preview),
                    ),
                ),
            )
        }
    )


def _compiled_preview_bytes(preview: GaussianInputPreviewPackage) -> bytes:
    return json.dumps(
        {
            "canonical_object_ref": preview.canonical_object_ref,
            "coordinate_set_ref": preview.coordinate_set_ref,
            "geometry_source_ref": preview.geometry_source_ref,
            "charge_multiplicity_line": preview.charge_multiplicity_line,
            "route_lines": list(preview.route_lines),
            "input_sections": list(preview.input_sections),
            "link0_intent": list(preview.link0_intent),
        },
        ensure_ascii=True,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


class GaussianResourceDirective(BaseModel):
    checkpoint_name: str
    memory_mb: int = Field(ge=1)
    cpu_count: int = Field(ge=1)

    @model_validator(mode="after")
    def validate_resource_directive(self) -> GaussianResourceDirective:
        if not self.checkpoint_name.strip():
            raise ValueError("checkpoint_name must be a non-empty string")
        return self


class GaussianGjfRenderingRequest(BaseModel):
    request_id: str
    input_preview_ref: str
    method_profile_ref: str
    method_spec: str
    basis_spec: str
    job_keywords: list[str] = Field(min_length=1)
    solvent_model: str
    constraints: list[str]
    resource: GaussianResourceDirective
    title: str
    charge: int
    multiplicity: int = Field(ge=1)
    geometry_lines: list[str] = Field(min_length=1)
    research_decision_package_ref: str | None = None
    method_decision_ref: str | None = None
    modeling_decision_ref: str | None = None
    parameter_decision_set_refs: list[str] = Field(default_factory=list)
    decision_context: ScientificDecisionContext | None = None

    @model_validator(mode="after")
    def validate_explicit_rendering_inputs(self) -> GaussianGjfRenderingRequest:
        required = {
            "request_id": self.request_id,
            "input_preview_ref": self.input_preview_ref,
            "method_profile_ref": self.method_profile_ref,
            "method_spec": self.method_spec,
            "basis_spec": self.basis_spec,
            "solvent_model": self.solvent_model,
            "title": self.title,
        }
        for field_name, value in required.items():
            if not value.strip():
                raise ValueError(f"{field_name} must be a non-empty string")
        if any(not value.strip() for value in self.job_keywords):
            raise ValueError("job_keywords must contain non-empty values")
        if any(not value.strip() for value in self.constraints):
            raise ValueError("constraints must contain non-empty values")
        if any(not value.strip() for value in self.geometry_lines):
            raise ValueError("geometry_lines must contain non-empty values")
        if self.decision_context is not None:
            decision_refs: dict[str, str | None] = {
                "research_decision_package_ref": self.research_decision_package_ref,
                "method_decision_ref": self.method_decision_ref,
                "modeling_decision_ref": self.modeling_decision_ref,
            }
            if any(
                not isinstance(value, str) or not value.strip() for value in decision_refs.values()
            ):
                raise ValueError("Gaussian decision-bound rendering requires all decision refs")
            if self.research_decision_package_ref is None or self.method_decision_ref is None:
                raise ValueError("Gaussian decision-bound rendering requires all decision refs")
            if not self.parameter_decision_set_refs:
                raise ValueError(
                    "Gaussian decision-bound rendering requires parameter decision refs"
                )
            self.decision_context.validate_engine_bindings(
                research_decision_package_ref=self.research_decision_package_ref,
                task_graph_ref=None,
                method_decision_ref=self.method_decision_ref,
                modeling_decision_ref=self.modeling_decision_ref,
                parameter_decision_set_refs=self.parameter_decision_set_refs,
            )
            consumption = self.decision_context.require_decision_consumption(EngineFamily.GAUSSIAN)
            authoritative_values = consumption.parameter_values_for_engine(EngineFamily.GAUSSIAN)
            authoritative_fields = {
                "gaussian.method_spec": self.method_spec,
                "gaussian.basis_spec": self.basis_spec,
                "gaussian.solvent_model": self.solvent_model,
            }
            for key, actual in authoritative_fields.items():
                expected = authoritative_values.get(key)
                if expected is not None and expected != actual:
                    raise GaussianQualificationBoundaryError(
                        f"{key} does not match authoritative parameter decisions"
                    )
            authoritative_keywords = authoritative_values.get("gaussian.job_keywords")
            if authoritative_keywords is not None and authoritative_keywords != self.job_keywords:
                raise GaussianQualificationBoundaryError(
                    "gaussian.job_keywords does not match authoritative parameter decisions"
                )
        return self


class GaussianGjfRenderingReceipt(BaseModel):
    render_id: str
    input_preview_ref: str
    method_profile_ref: str
    route_line: str
    gjf_text: str
    compiled_bytes_sha256: str
    decision_bound_input_manifest: DecisionBoundInputManifest | None = None
    writes_files: bool = False
    remote_submit_permitted: bool = False
    qualification_ceiling: str = "fixture_validated_only"
    side_effect_level: str = "P0"

    @model_validator(mode="after")
    def enforce_rendering_boundary(self) -> GaussianGjfRenderingReceipt:
        if self.compiled_bytes_sha256 != sha256(self.gjf_text.encode("utf-8")).hexdigest():
            raise GaussianQualificationBoundaryError(
                "Gaussian GJF compiled byte hash does not match rendered text"
            )
        if self.writes_files or self.remote_submit_permitted:
            raise GaussianForbiddenSideEffectError(
                "Gaussian GJF rendering cannot write files or submit remotely"
            )
        if self.decision_bound_input_manifest is not None:
            if self.decision_bound_input_manifest.engine_family != EngineFamily.GAUSSIAN:
                raise GaussianQualificationBoundaryError(
                    "Gaussian input manifest must use the Gaussian engine family"
                )
            if self.decision_bound_input_manifest.candidate_ref != self.input_preview_ref:
                raise GaussianQualificationBoundaryError(
                    "Gaussian input manifest candidate must match the input preview"
                )
            if tuple(item.relative_path for item in self.decision_bound_input_manifest.files) != (
                "input.gjf",
            ):
                raise GaussianQualificationBoundaryError(
                    "Gaussian input manifest must cover the compiled GJF"
                )
        if self.qualification_ceiling != "fixture_validated_only" or self.side_effect_level != "P0":
            raise GaussianQualificationBoundaryError(
                "Gaussian GJF rendering must remain a P0 fixture preview"
            )
        return self


def render_gaussian_gjf_preview(
    request: GaussianGjfRenderingRequest,
) -> GaussianGjfRenderingReceipt:
    route_line = (
        f"#p {request.method_spec}/{request.basis_spec} {' '.join(request.job_keywords)} "
        f"scrf=({request.solvent_model})"
    )
    lines = [
        f"%chk={request.resource.checkpoint_name}",
        f"%mem={request.resource.memory_mb}MB",
        f"%nprocshared={request.resource.cpu_count}",
        route_line,
        "",
        request.title,
        "",
        f"{request.charge} {request.multiplicity}",
        *request.geometry_lines,
        *request.constraints,
        "",
    ]
    gjf_text = "\n".join(lines)
    decision_bound_input_manifest = None
    if request.decision_context is not None:
        decision_bound_input_manifest = issue_decision_bound_input_manifest(
            engine_family=EngineFamily.GAUSSIAN,
            candidate_ref=request.input_preview_ref,
            decision_context=request.decision_context,
            files=(
                compiled_input_file_binding(
                    relative_path="input.gjf",
                    role="gaussian_input",
                    content=gjf_text.encode("utf-8"),
                ),
            ),
        )
    return GaussianGjfRenderingReceipt(
        render_id=f"gaussian-gjf-render.{request.request_id}",
        input_preview_ref=request.input_preview_ref,
        method_profile_ref=request.method_profile_ref,
        route_line=route_line,
        gjf_text=gjf_text,
        compiled_bytes_sha256=sha256(gjf_text.encode("utf-8")).hexdigest(),
        decision_bound_input_manifest=decision_bound_input_manifest,
    )
