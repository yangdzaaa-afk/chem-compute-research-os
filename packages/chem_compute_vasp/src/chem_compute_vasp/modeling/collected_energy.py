"""Read-only collected-byte binding, with no execution or scientific promotion.

The collection manifest and review gates are caller-selected authorities. This
adapter checks their consistency against actual bytes; it cannot authenticate
their issuer, reconstruct the executed INCAR/POTCAR, or calibrate references.
"""

from __future__ import annotations

import json
import math
import re
from hashlib import sha256
from pathlib import Path
from typing import Any, Literal, cast

from chem_compute_core.contracts import (
    ArtifactBundle,
    ArtifactReceipt,
    ArtifactRole,
    GateResult,
    GateStatus,
    ParsedResult,
    ParserReceipt,
)
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SerializerFunctionWrapHandler,
    field_validator,
    model_serializer,
    model_validator,
)

from chem_compute_vasp.input_compile import (
    VaspDailyInputRenderingReceipt,
    restore_daily_vasp_input_bundle,
)
from chem_compute_vasp.modeling.electrochemistry import (
    ElectrochemicalCorrection,
    ElectrochemicalReactionLabel,
    ElectrochemicalReactionRequest,
    QualifiedEnergyState,
    derive_electrochemical_reaction_label,
)
from chem_compute_vasp.parse import (
    VaspRealOutputDirectoryRequest,
    parse_vasp_real_output_directory,
)

OutputName = Literal["OUTCAR", "vasprun.xml", "CONTCAR", "POSCAR"]
EnergyKind = Literal["free_energy", "energy_sigma0", "energy_without_entropy"]
_InputName = Literal["POSCAR", "INCAR", "KPOINTS", "POTCAR"]
_NAMES: tuple[OutputName, ...] = ("OUTCAR", "vasprun.xml", "CONTCAR", "POSCAR")
_ENERGY_FIELDS = {
    "free_energy": ("outcar_toten_ev", "OUTCAR.TOTEN"),
    "energy_sigma0": ("vasprun_e0_energy_ev", "vasprun.xml.e_0_energy"),
    "energy_without_entropy": (
        "vasprun_energy_without_entropy_ev",
        "vasprun.xml.e_wo_entrp",
    ),
}
_LIMITATIONS = (
    "local byte readback only; no VASP execution or collection issuer authentication",
    "method, references, corrections and review gates are supplied, not independently qualified",
    "parser success does not establish scientific convergence or publication eligibility",
    "raw XML energies are observed values; no historical extrapolation bugfix is applied",
    "receipt revalidation requires the original files; no artifact persistence is performed",
)


def _digest(payload: object) -> str:
    return sha256(
        json.dumps(
            payload,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
    ).hexdigest()


class VaspCollectedInputBinding(BaseModel):
    """An explicitly selected prepared-input identity, not execution authentication."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    contract_version: Literal["chem_compute_vasp.collected_input_binding.v1"] = (
        "chem_compute_vasp.collected_input_binding.v1"
    )
    receipt: VaspDailyInputRenderingReceipt
    receipt_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    file_artifact_ids: dict[Literal["POSCAR", "INCAR", "KPOINTS", "POTCAR"], str]
    publication_binding_ref: str | None = Field(
        default=None, pattern=r"^ml\.state-input-publication\.[0-9a-f]{64}$"
    )

    @model_serializer(mode="wrap")
    def serialize_optional_publication(self, handler: SerializerFunctionWrapHandler) -> Any:
        value = handler(self)
        if self.publication_binding_ref is None:
            value.pop("publication_binding_ref", None)
        return value

    @model_validator(mode="after")
    def validate_binding(self) -> VaspCollectedInputBinding:
        restore_daily_vasp_input_bundle(self.receipt, expected_sha256=self.receipt_sha256)
        if set(self.file_artifact_ids) != {"POSCAR", "INCAR", "KPOINTS", "POTCAR"} or (
            len(set(self.file_artifact_ids.values())) != 4
            or any(not v.strip() or v != v.strip() for v in self.file_artifact_ids.values())
        ):
            raise ValueError("prepared inputs require exactly four distinct artifact identities")
        return self

    def expected_files(self) -> dict[str, tuple[str, int]]:
        expected = {
            f.relative_path: (f.content_sha256, len(f.content.encode("utf-8")))
            for f in self.receipt.rendered_files
            if f.relative_path in {"POSCAR", "INCAR", "KPOINTS"}
        }
        expected["POTCAR"] = (
            self.receipt.request.potcar_content_sha256,
            self.receipt.request.potcar_byte_length,
        )
        return expected


class VaspCollectedEnergySource(BaseModel):
    """Explicit readback context to be cited by independent review gates.

    ``file_artifact_ids`` maps fixed local filenames to original collection
    artifact IDs; source URIs may refer to remote origins and are never fetched.
    An energy kind is mandatory. No smearing, correction or reference policy is
    inferred from a numerical value or chosen by this adapter.

    Original collection inputs may retain their ``input`` role only when the
    complete prepared-input binding is selected and verified. No artifact is
    relabelled; unbound POSCAR still requires ``rendered_input``.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    task_id: str = Field(min_length=1)
    run_id: str = Field(min_length=1)
    state_ref: str = Field(min_length=1)
    output_directory: str = Field(min_length=1)
    artifact_bundle: ArtifactBundle
    file_artifact_ids: dict[OutputName, str]
    collection_evidence_ref: str = Field(min_length=1)
    execution_evidence_ref: str = Field(min_length=1)
    expected_atom_count: int = Field(ge=1)
    energy_kind: EnergyKind
    structure_identity_ref: str = Field(min_length=1)
    method_profile_ref: str = Field(min_length=1)
    reference_state_refs: tuple[str, ...] = Field(min_length=1)
    correction_terms: tuple[ElectrochemicalCorrection, ...] = ()
    input_binding: VaspCollectedInputBinding | None = None

    @model_serializer(mode="wrap")
    def serialize_optional_binding(self, handler: SerializerFunctionWrapHandler) -> Any:
        # Existing v1 JSON and review/receipt digests remain byte-identical when
        # callers have not selected the additive prepared-input contract.
        value = handler(self)
        if self.input_binding is None:
            value.pop("input_binding", None)
        return value

    @property
    def required_file_artifact_ids(self) -> tuple[str, ...]:
        return tuple(
            sorted(
                {
                    *self.file_artifact_ids.values(),
                    *(self.input_binding.file_artifact_ids.values() if self.input_binding else ()),
                }
            )
        )

    @property
    def input_binding_evidence_refs(self) -> tuple[str, ...]:
        if self.input_binding is None:
            return ()
        return (
            "vasp.daily-input-receipt." + self.input_binding.receipt_sha256,
            *(
                (self.input_binding.publication_binding_ref,)
                if self.input_binding.publication_binding_ref
                else ()
            ),
        )

    @field_validator(
        "task_id",
        "run_id",
        "state_ref",
        "output_directory",
        "collection_evidence_ref",
        "execution_evidence_ref",
        "structure_identity_ref",
        "method_profile_ref",
    )
    @classmethod
    def require_nonblank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("identity references and paths must not be blank")
        return value

    @model_validator(mode="after")
    def validate_manifest(self) -> VaspCollectedEnergySource:
        if self.artifact_bundle.run_id != self.run_id:
            raise ValueError("collection bundle run mismatch")
        artifacts = self.artifact_bundle.artifacts
        by_id = {a.artifact_id: a for a in artifacts}
        if len(by_id) != len(artifacts) or any(not a.artifact_id.strip() for a in artifacts):
            raise ValueError("collection artifact IDs must be nonempty and unique")
        if set(self.file_artifact_ids) != set(_NAMES):
            raise ValueError("file mapping must bind exactly OUTCAR/vasprun.xml/CONTCAR/POSCAR")
        if len(set(self.file_artifact_ids.values())) != len(_NAMES):
            raise ValueError("file mapping must bind distinct artifact IDs")
        input_roles = {ArtifactRole.RENDERED_INPUT}
        if self.input_binding is not None:
            # The full receipt/hash/size/run checks below establish prepared
            # identity independently of the original collection role spelling.
            input_roles.add(ArtifactRole.INPUT)
        for name, artifact_id in self.file_artifact_ids.items():
            artifact = by_id.get(artifact_id)
            if artifact is None:
                raise ValueError(f"collection artifact missing: {name}")
            if artifact.producing_run_id != self.run_id:
                raise ValueError(f"collection artifact run mismatch: {name}")
            if not re.fullmatch(r"[0-9a-fA-F]{64}", artifact.sha256) or artifact.byte_size <= 0:
                raise ValueError(f"invalid collection hash or size: {name}")
            if not artifact.uri.strip():
                raise ValueError(f"collection source URI missing: {name}")
            roles = input_roles if name == "POSCAR" else {ArtifactRole.RAW_OUTPUT}
            if artifact.role not in roles:
                raise ValueError(f"collection artifact role mismatch: {name}")
        if binding := self.input_binding:
            prepared = binding.receipt.request
            if (
                self.structure_identity_ref != prepared.canonical_structure.canonical_object_id
                or self.method_profile_ref != prepared.method_profile.profile_id
                or self.expected_atom_count != len(prepared.coordinate_set.atom_labels)
                or binding.file_artifact_ids["POSCAR"] != self.file_artifact_ids["POSCAR"]
                or len(self.required_file_artifact_ids) != 7
            ):
                raise ValueError("collected identity differs from prepared input binding")
            for input_name, (digest, size) in binding.expected_files().items():
                artifact = by_id.get(binding.file_artifact_ids[cast("_InputName", input_name)])
                if (
                    artifact is None
                    or artifact.role not in input_roles
                    or artifact.producing_run_id != self.run_id
                    or artifact.sha256.lower() != digest
                    or artifact.byte_size != size
                    or not artifact.uri.strip()
                ):
                    raise ValueError(
                        f"collected input artifact differs from prepared receipt: {input_name}"
                    )
        if any(not ref.strip() for ref in self.reference_state_refs) or len(
            set(self.reference_state_refs)
        ) != len(self.reference_state_refs):
            raise ValueError("reference states must be nonempty and unique")
        return self


def vasp_collected_energy_review_ref(source: VaspCollectedEnergySource) -> str:
    """Content identity for review, including expected bytes and scientific choices.

    This is an integrity anchor, not a signature or an approval service. Review
    gates must come from the caller's selected authority and cite this context.
    """
    payload = source.model_dump(
        mode="python", exclude={"convergence_gate", "structure_identity_gate"}
    )
    source = VaspCollectedEnergySource.model_validate(payload)
    return "vasp.collected-energy-context." + _digest(source.model_dump(mode="json"))


class VaspCollectedEnergyRequest(VaspCollectedEnergySource):
    """Reviewed context for read-only state binding; no numerical energy input."""

    convergence_gate: GateResult
    structure_identity_gate: GateResult

    @model_validator(mode="after")
    def validate_reviews(self) -> VaspCollectedEnergyRequest:
        if self.convergence_gate.gate_id == self.structure_identity_gate.gate_id:
            raise ValueError("convergence and structure reviews must have distinct gate IDs")
        required = {
            vasp_collected_energy_review_ref(self),
            self.task_id,
            self.run_id,
            self.collection_evidence_ref,
            self.execution_evidence_ref,
            self.method_profile_ref,
            *self.reference_state_refs,
            *self.required_file_artifact_ids,
            *self.input_binding_evidence_refs,
        }
        for name, gate, extra in (
            ("convergence", self.convergence_gate, set()),
            ("structure", self.structure_identity_gate, {self.structure_identity_ref}),
        ):
            if not gate.gate_id.strip() or gate.status != GateStatus.PASS or gate.blockers:
                raise ValueError(f"{name} review requires a passing gate without blockers")
            if not (required | extra).issubset(gate.evidence_refs):
                raise ValueError(f"{name} review evidence binding incomplete")
        return self


class VaspCollectedEnergyReceipt(BaseModel):
    """Replayable binding; construction alone does not re-read source files."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    contract_version: Literal["chem_compute_vasp.collected_energy.v1"] = (
        "chem_compute_vasp.collected_energy.v1"
    )
    binding_id: str
    request: VaspCollectedEnergyRequest
    energy_kind: EnergyKind
    energy_source: str
    state: QualifiedEnergyState
    parsed_result: ParsedResult
    parser_receipt: ParserReceipt
    evidence_refs: tuple[str, ...]
    qualification_ceiling: Literal["engineering_validation"] = "engineering_validation"
    limitations: tuple[str, ...] = _LIMITATIONS
    receipt_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


def bind_vasp_collected_energy_state(
    request: VaspCollectedEnergyRequest,
) -> VaspCollectedEnergyReceipt:
    """Reparse actual bytes and bind them to the expected collection manifest."""
    # Reconstruct nested mutable core models too; model_copy is not validation.
    request = VaspCollectedEnergyRequest.model_validate(request.model_dump(mode="python"))
    root = Path(request.output_directory)
    if not root.is_absolute() or root.resolve(strict=True) != root or not root.is_dir():
        raise ValueError("output directory must be an absolute existing path without links")
    for name in (*_NAMES, *(("INCAR", "KPOINTS", "POTCAR") if request.input_binding else ())):
        if (root / name).is_symlink() or not (root / name).is_file():
            raise ValueError(f"collected source must be a regular file without links: {name}")
    if binding := request.input_binding:
        for name, (digest, size) in binding.expected_files().items():
            if name == "POSCAR":
                # POSCAR is checked against the parser's same-buffer artifact below.
                continue
            if size > 128 * 1024 * 1024 or (root / name).stat().st_size != size:
                raise ValueError(f"collected prepared input size mismatch: {name}")
            with (root / name).open("rb") as handle:
                raw = handle.read(size + 1)
            if len(raw) != size or sha256(raw).hexdigest() != digest:
                raise ValueError(f"collected prepared input content mismatch: {name}")
    by_id = {a.artifact_id: a for a in request.artifact_bundle.artifacts}
    expected = {name: by_id[request.file_artifact_ids[name]] for name in _NAMES}
    package = parse_vasp_real_output_directory(
        VaspRealOutputDirectoryRequest(
            task_id=request.task_id,
            run_label=request.run_id,
            output_directory=str(root),
            expected_poscar_sha256=expected["POSCAR"].sha256,
            expected_contcar_sha256=expected["CONTCAR"].sha256,
            expected_atom_count=request.expected_atom_count,
            execution_evidence_ref=request.execution_evidence_ref,
        )
    )
    # Compare receipts generated from the SAME byte buffers used by the parser,
    # rather than hashing files in a separate read and trusting a saved result.
    observed: dict[str, ArtifactReceipt] = {
        a.uri.rsplit("/", 1)[-1]: a for a in package.artifact_receipts
    }
    for name, artifact in expected.items():
        actual = observed.get(name)
        if actual is None or (
            actual.sha256 != artifact.sha256.lower() or actual.byte_size != artifact.byte_size
        ):
            raise ValueError(f"collected content hash/size mismatch: {name}")
    gate = package.parser_quality_gate
    if gate.status != GateStatus.PASS or gate.blockers or package.parser_receipt is None:
        raise ValueError(f"collected output parser blocked: {gate.blockers}")
    field, source = _ENERGY_FIELDS[request.energy_kind]
    energy = package.parsed_result.data["energy_summary"][field]
    if not isinstance(energy, (int, float)) or not math.isfinite(energy):
        raise ValueError(f"selected energy kind is missing or invalid: {request.energy_kind}")
    binding_id = "vasp.collected-energy." + _digest(
        {
            "contract_version": "chem_compute_vasp.collected_energy.v1",
            "request": request.model_dump(mode="json"),
            "parsed_result": package.parsed_result.model_dump(mode="json"),
            "parser_receipt": package.parser_receipt.model_dump(mode="json"),
            "energy_source": source,
        }
    )
    state = QualifiedEnergyState(
        state_ref=request.state_ref,
        total_energy_ev=energy,
        energy_source_ref=binding_id,
        structure_identity_ref=request.structure_identity_ref,
        method_profile_ref=request.method_profile_ref,
        reference_state_refs=request.reference_state_refs,
        convergence_gate_ref=request.convergence_gate.gate_id,
        convergence_gate_status="pass",
        structure_identity_gate_ref=request.structure_identity_gate.gate_id,
        structure_identity_gate_status="pass",
        correction_terms=request.correction_terms,
    )
    receipt = VaspCollectedEnergyReceipt(
        binding_id=binding_id,
        request=request,
        energy_kind=request.energy_kind,
        energy_source=source,
        state=state,
        parsed_result=package.parsed_result,
        parser_receipt=package.parser_receipt,
        evidence_refs=tuple(
            sorted(
                {
                    request.collection_evidence_ref,
                    request.execution_evidence_ref,
                    *request.required_file_artifact_ids,
                    *request.input_binding_evidence_refs,
                    request.convergence_gate.gate_id,
                    request.structure_identity_gate.gate_id,
                    package.parser_receipt.receipt_id,
                }
            )
        ),
        receipt_sha256="0" * 64,
    )
    return receipt.model_copy(
        update={
            "receipt_sha256": _digest(receipt.model_dump(mode="json", exclude={"receipt_sha256"})),
        }
    )


def validate_vasp_collected_energy_receipt(
    receipt: VaspCollectedEnergyReceipt,
) -> VaspCollectedEnergyReceipt:
    """Re-read originals and compare the entire derivation, not a self-hash alone."""
    receipt = VaspCollectedEnergyReceipt.model_validate(receipt.model_dump(mode="python"))
    actual = bind_vasp_collected_energy_state(receipt.request)
    if receipt.model_dump(mode="json") != actual.model_dump(mode="json"):
        raise ValueError("collected energy receipt differs from reparsed derivation")
    return actual


def derive_collected_electrochemical_reaction_label(
    request: ElectrochemicalReactionRequest,
    *,
    energy_receipts: tuple[VaspCollectedEnergyReceipt, ...],
) -> ElectrochemicalReactionLabel:
    """Recheck every source before calling the existing reaction formula.

    The generic hand-supplied-state API remains available separately. This
    entry point requires exact state coverage and one explicit energy kind.
    """
    request = ElectrochemicalReactionRequest.model_validate(request.model_dump(mode="python"))
    receipts = tuple(validate_vasp_collected_energy_receipt(item) for item in energy_receipts)
    by_state = {item.state.state_ref: item for item in receipts}
    if len(by_state) != len(receipts) or set(by_state) != {s.state_ref for s in request.states}:
        raise ValueError("collected receipts must cover exactly the reaction states")
    if len({item.energy_kind for item in receipts}) != 1:
        raise ValueError("reaction states must use the same explicit energy kind")
    for state in request.states:
        if state != by_state[state.state_ref].state:
            raise ValueError("reaction state differs from collected energy receipt")
    label = derive_electrochemical_reaction_label(request)
    publications = {
        item.request.input_binding.publication_binding_ref
        for item in receipts
        if item.request.input_binding and item.request.input_binding.publication_binding_ref
    }
    if publications:
        label = label.model_copy(
            update={"evidence_refs": tuple(sorted({*label.evidence_refs, *publications}))}
        )
    return label
