"""Bind explicit engineering parser backends to the active execution attempt."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Literal
from urllib.parse import unquote, urlsplit

from chem_compute_core.contracts import (
    ArtifactReceipt,
    ArtifactRole,
    CanonicalExecutionChain,
    CanonicalExecutionContext,
    DomainRef,
)
from chem_compute_core.execution_lifecycle import (
    CollectedArtifactIdentity,
    ExecutionAttemptRecord,
    ExecutionLifecycleStage,
)
from chem_compute_core.execution_mode import (
    ExecutionMode,
    active_execution_mode,
    configured_execution_mode,
)
from execution_authority import active_decision_authority_receipt, active_execution_attempt
from output_identity import verified_output_snapshot
from pydantic import BaseModel, ConfigDict, Field, StrictInt, StrictStr, field_validator

_BACKEND_ENGINES = {
    "vasp_output_replay": "vasp",
    "gaussian_log_replay": "gaussian",
    "md_metrics_replay": "md",
    "ml_external_evaluation": "ml",
}
_CONTRACT = "chem.compute.canonical-parser.v1"
_LIMITATIONS = [
    "Source bytes and execution references are bound; source issuance is not authenticated.",
    "Parser replay and evaluation-package ingestion do not establish scientific qualification.",
    "Scientific claims, claim release and capability promotion remain prohibited.",
]


class CanonicalParserSource(ArtifactReceipt):
    """One exact local source; producing_run_id always identifies its declared run."""

    model_config = ConfigDict(extra="forbid", frozen=True, revalidate_instances="always")

    artifact_id: StrictStr = Field(min_length=1)
    uri: StrictStr = Field(min_length=1)
    sha256: StrictStr = Field(pattern=r"^[0-9a-f]{64}$")
    byte_size: StrictInt = Field(ge=0, le=128_000_000)
    media_type: StrictStr = Field(min_length=1)
    role: ArtifactRole
    producing_run_id: StrictStr = Field(min_length=1)

    @field_validator("artifact_id", "uri", "producing_run_id")
    @classmethod
    def normalized_identity(cls, value: str) -> str:
        if value != value.strip() or any(character in value for character in "\0\r\n"):
            raise ValueError("source identity must be nonempty, normalized and single-line")
        return value


class CanonicalParserInput(BaseModel):
    """Inputs for explicit engineering parsers; caller context is never accepted."""

    model_config = ConfigDict(extra="forbid", frozen=True, revalidate_instances="always")

    backend: Literal[
        "vasp_output_replay",
        "gaussian_log_replay",
        "md_metrics_replay",
        "ml_external_evaluation",
    ]
    sources: list[CanonicalParserSource] = Field(
        min_length=1,
        max_length=4,
        description=(
            "Exact local source receipts. VASP requires OUTCAR/vasprun.xml/CONTCAR as "
            "raw_output; ML requires one input dataset and one analysis_result evaluation JSON."
        ),
    )
    task_id: StrictStr | None = Field(
        default=None,
        min_length=1,
        description="Required for unbound daily parsing; must match any active durable task.",
    )

    @field_validator("task_id")
    @classmethod
    def normalized_task(cls, value: str | None) -> str | None:
        if value is not None and (
            value != value.strip() or any(character in value for character in "\0\r\n")
        ):
            raise ValueError("task_id must be normalized and single-line")
        return value


class _ParserBlocked(ValueError):
    pass


def canonical_parser_schema() -> dict[str, Any]:
    """Return an embeddable schema without document-root-relative definitions."""
    schema = CanonicalParserInput.model_json_schema()
    definitions = schema.pop("$defs", {})

    def expand(value: Any) -> Any:
        if isinstance(value, list):
            return [expand(item) for item in value]
        if not isinstance(value, dict):
            return value
        if "$ref" in value:
            name = value["$ref"].rsplit("/", 1)[-1]
            return expand({**definitions[name], **{k: v for k, v in value.items() if k != "$ref"}})
        return {key: expand(item) for key, item in value.items()}

    return expand(schema)


def _source_path(source: CanonicalParserSource) -> Path:
    raw = source.uri
    path = Path(raw)
    if not path.is_absolute():
        parsed = urlsplit(raw)
        if (
            parsed.scheme != "file"
            or parsed.netloc
            or parsed.query
            or parsed.fragment
            or not parsed.path.startswith("/")
        ):
            raise _ParserBlocked("canonical_parser_source_not_local_absolute")
        path = Path(unquote(parsed.path))
    if not path.is_absolute() or str(path).startswith(("//", "\\\\")):
        raise _ParserBlocked("canonical_parser_source_not_local_absolute")
    return path


def _source_layout(request: CanonicalParserInput) -> list[Path]:
    paths = [_source_path(source) for source in request.sources]
    if any(path.name in {"", ".", ".."} for path in paths):
        raise _ParserBlocked("canonical_parser_source_name_invalid")
    if len({source.artifact_id for source in request.sources}) != len(paths):
        raise _ParserBlocked("canonical_parser_source_id_duplicate")
    if len({path.name for path in paths}) != len(paths):
        raise _ParserBlocked("canonical_parser_source_name_duplicate")
    if len({source.producing_run_id for source in request.sources}) != 1:
        raise _ParserBlocked("canonical_parser_source_run_mismatch")
    if request.backend == "vasp_output_replay":
        if {path.name for path in paths} != {"OUTCAR", "vasprun.xml", "CONTCAR"} or any(
            source.role is not ArtifactRole.RAW_OUTPUT for source in request.sources
        ):
            raise _ParserBlocked("canonical_parser_vasp_sources_invalid")
    elif request.backend == "ml_external_evaluation":
        if len(paths) != 2 or {source.role for source in request.sources} != {
            ArtifactRole.INPUT,
            ArtifactRole.ANALYSIS_RESULT,
        }:
            raise _ParserBlocked("canonical_parser_ml_sources_invalid")
    elif len(paths) != 1:
        raise _ParserBlocked("canonical_parser_source_count_invalid")
    elif request.backend == "gaussian_log_replay" and request.sources[0].role not in {
        ArtifactRole.RAW_OUTPUT,
        ArtifactRole.LOG,
    }:
        raise _ParserBlocked("canonical_parser_gaussian_source_role_invalid")
    elif request.backend == "md_metrics_replay" and request.sources[0].role not in {
        ArtifactRole.RAW_OUTPUT,
        ArtifactRole.ANALYSIS_RESULT,
    }:
        raise _ParserBlocked("canonical_parser_md_source_role_invalid")
    return paths


def _trusted_context(
    *, engine: str, request: CanonicalParserInput, action: str
) -> tuple[str, CanonicalExecutionContext | None, ExecutionAttemptRecord | None]:
    attempt = active_execution_attempt()
    mode = active_execution_mode() or configured_execution_mode()
    if attempt is None:
        if mode is ExecutionMode.CONTROLLED:
            raise _ParserBlocked("canonical_parser_execution_attempt_required")
        if request.task_id is None:
            raise _ParserBlocked("canonical_parser_task_id_required")
        return request.task_id, None, None
    authority = active_decision_authority_receipt()
    if authority is None or authority.get("engine_family") != engine:
        raise _ParserBlocked("canonical_parser_authority_engine_mismatch")
    expected_stage, completed_stage = {
        "collect": (ExecutionLifecycleStage.OBSERVED, ExecutionLifecycleStage.COLLECTED),
        "parse": (ExecutionLifecycleStage.COLLECTED, ExecutionLifecycleStage.PARSED),
        "qualification": (ExecutionLifecycleStage.PARSED, ExecutionLifecycleStage.QUALIFIED),
    }[action]
    if attempt.stage not in {expected_stage, completed_stage}:
        raise _ParserBlocked("canonical_parser_execution_stage_invalid")
    if attempt.run_ref is None:
        raise _ParserBlocked("canonical_parser_run_ref_required")
    if request.task_id is not None and request.task_id != attempt.task_ref.ref_id:
        raise _ParserBlocked("canonical_parser_task_mismatch")
    for source in request.sources:
        if (
            action != "collect"
            and DomainRef(ref_id=source.artifact_id, ref_type="artifact")
            not in attempt.artifact_refs
        ):
            raise _ParserBlocked("canonical_parser_source_not_collected")
        if source.producing_run_id != attempt.run_ref.ref_id:
            raise _ParserBlocked("canonical_parser_source_run_mismatch")
    context = attempt.canonical_execution_context
    chain = attempt.canonical_execution_chain
    if context is None:
        if chain is None:
            raise _ParserBlocked("canonical_parser_canonical_identity_required")
        context = CanonicalExecutionContext.issue(
            research_decision_package_ref=chain.research_decision_package_ref,
            task_graph_ref=chain.task_graph_ref,
            task_ref=chain.task_ref,
            submission_request_ref=chain.submission_request_ref,
            run_ref=chain.run_ref,
        )
    if (
        context.research_decision_package_ref != attempt.decision_package_ref
        or context.task_graph_ref != attempt.task_graph_ref
        or context.task_ref != attempt.task_ref
        or context.run_ref != attempt.run_ref
    ):
        raise _ParserBlocked("canonical_parser_canonical_identity_mismatch")
    if chain is not None and context.bind_run(attempt.run_ref) != CanonicalExecutionChain.issue(
        research_decision_package_ref=chain.research_decision_package_ref,
        task_graph_ref=chain.task_graph_ref,
        task_ref=chain.task_ref,
        submission_request_ref=chain.submission_request_ref,
        run_ref=chain.run_ref,
    ):
        raise _ParserBlocked("canonical_parser_canonical_identity_mismatch")
    if action != "collect" or attempt.stage is completed_stage:
        if not attempt.collected_artifacts:
            raise _ParserBlocked("canonical_parser_collected_identity_required")
        collected = {item.artifact_ref.ref_id: item for item in attempt.collected_artifacts}
        if action == "collect" and set(collected) != {
            source.artifact_id for source in request.sources
        }:
            raise _ParserBlocked("canonical_parser_collected_identity_mismatch")
        for source in request.sources:
            identity = CollectedArtifactIdentity.from_artifact(source, run_ref=attempt.run_ref)
            if collected.get(source.artifact_id) != identity:
                raise _ParserBlocked("canonical_parser_collected_identity_mismatch")
    return attempt.task_ref.ref_id, context, attempt


def _source_manifest(request: CanonicalParserInput, paths: list[Path]) -> dict[str, Any]:
    return {
        "collection_status": "completed",
        "artifacts": [
            {
                "name": path.name,
                "local_path": str(path),
                "sha256": source.sha256,
                "bytes": source.byte_size,
            }
            for path, source in zip(paths, request.sources, strict=True)
        ],
    }


def collect_canonical_sources(
    *, engine: str, payload: object, execute: bool = False
) -> dict[str, Any]:
    """Establish local-import byte facts without claiming engine or remote issuance."""
    base = {
        "schema_version": "chem.compute.canonical-local-collection.v1",
        "engine": engine,
        "action": "collect",
        "collection_origin": "local_import",
        "side_effects_executed": False,
        "remote_artifact_transfer_executed": False,
        "scientific_claims_permitted": False,
        "publication_ready": False,
        "can_promote_to_success": False,
        "can_promote_to_claim_evidence": False,
        "source_issuance_authenticated": False,
        "limitations": [
            "Local file import records observed bytes and caller-declared artifact identities.",
            "Import does not authenticate the producing engine or remote collection issuer.",
            "No scientific qualification, claim release or capability promotion is performed.",
        ],
    }
    try:
        if type(execute) is not bool:
            raise _ParserBlocked("canonical_parser_action_invalid")
        request = CanonicalParserInput.model_validate(payload)
        if _BACKEND_ENGINES[request.backend] != engine:
            raise _ParserBlocked("canonical_parser_backend_engine_mismatch")
        paths = _source_layout(request)
        task_id, _context, attempt = _trusted_context(
            engine=engine, request=request, action="collect"
        )
        if not execute:
            return {**base, "status": "planned", "source_bytes_read": False}
        with verified_output_snapshot(paths, collection=_source_manifest(request, paths)):
            identities = [
                CollectedArtifactIdentity.from_artifact(
                    source,
                    run_ref=attempt.run_ref
                    if attempt is not None
                    else DomainRef(ref_id=source.producing_run_id, ref_type="run"),
                )
                for source in request.sources
            ]
        identities.sort(key=lambda identity: identity.artifact_ref.ref_id)
        return {
            **base,
            "status": "ok",
            "task_id": task_id,
            "source_bytes_read": True,
            "run_ref": identities[0].run_ref.model_dump(mode="json"),
            "artifact_refs": [item.artifact_ref.model_dump(mode="json") for item in identities],
            "collected_artifacts": [item.model_dump(mode="json") for item in identities],
            "source_bindings": [source.model_dump(mode="json") for source in request.sources],
        }
    except _ParserBlocked as exc:
        blocker = str(exc)
    except (OSError, ValueError, TypeError, OverflowError):
        blocker = "canonical_parser_input_invalid_or_unavailable"
    return {**base, "status": "BLOCK", "blockers": [blocker]}


def _parse_package(
    request: CanonicalParserInput,
    *,
    task_id: str,
    context: CanonicalExecutionContext | None,
    snapshot_directory: Path,
    paths: list[Path],
) -> Any:
    sources = {path.name: source for path, source in zip(paths, request.sources, strict=True)}
    texts = {
        name: (snapshot_directory / name).read_text(encoding="utf-8")
        for name, source in sources.items()
        if request.backend != "ml_external_evaluation"
        or source.role is ArtifactRole.ANALYSIS_RESULT
    }
    common = {"task_id": task_id, "canonical_execution_context": context}
    if request.backend == "vasp_output_replay":
        from chem_compute_vasp.parse import (
            VaspOutputFixtureBundleRequest,
            parse_vasp_output_fixture_bundle,
        )

        return parse_vasp_output_fixture_bundle(
            VaspOutputFixtureBundleRequest(
                task_id=task_id,
                outcar_artifact=sources["OUTCAR"],
                outcar_text=texts["OUTCAR"],
                vasprun_artifact=sources["vasprun.xml"],
                vasprun_text=texts["vasprun.xml"],
                contcar_artifact=sources["CONTCAR"],
                contcar_text=texts["CONTCAR"],
            ),
            canonical_execution_context=context,
        )
    if request.backend == "gaussian_log_replay":
        from chem_compute_gaussian.parse import parse_gaussian_log_fixture

        return parse_gaussian_log_fixture(
            artifact=request.sources[0], text=texts[paths[0].name], **common
        )
    if request.backend == "md_metrics_replay":
        from chem_compute_md.trajectory_index import index_md_trajectory_fixture

        metrics = json.loads(texts[paths[0].name])
        if not isinstance(metrics, dict):
            raise _ParserBlocked("canonical_parser_md_metrics_invalid")
        return index_md_trajectory_fixture(
            artifact=request.sources[0], metrics_payload=metrics, **common
        )
    from chem_compute_ml.external_evaluation import (
        ExternalEvaluationPackage,
        parse_external_evaluation_package,
    )

    dataset = next(item for item in request.sources if item.role is ArtifactRole.INPUT)
    evaluation_source = next(
        item for item in request.sources if item.role is ArtifactRole.ANALYSIS_RESULT
    )
    evaluation_name = next(name for name, item in sources.items() if item is evaluation_source)
    evaluation = ExternalEvaluationPackage.model_validate_json(texts[evaluation_name])
    matches = [
        item
        for item in evaluation.evaluation_datasets
        if item.dataset_artifact_ref == dataset.artifact_id
    ]
    if (
        len(matches) != 1
        or matches[0].content_hash_algorithm != "sha256"
        or matches[0].content_hash != dataset.sha256
    ):
        raise _ParserBlocked("canonical_parser_ml_dataset_hash_mismatch")
    return parse_external_evaluation_package(
        artifact=dataset,
        evaluation=evaluation,
        evaluation_artifact=evaluation_source,
        **common,
    )


def parse_canonical_result(
    *, engine: str, payload: object, action: str = "parse", execute: bool = True
) -> dict[str, Any]:
    """Parse captured source bytes without accepting caller-supplied execution identity."""
    base = {
        "schema_version": _CONTRACT,
        "engine": engine,
        "action": action,
        "side_effects_executed": False,
        "scientific_claims_permitted": False,
        "scientific_qualification_performed": False,
        "claim_release_performed": False,
        "publication_ready": False,
        "can_promote_to_success": False,
        "can_promote_to_claim_evidence": False,
        "limitations": list(_LIMITATIONS),
    }
    parser_invoked = False
    try:
        if action not in {"parse", "qualification"} or type(execute) is not bool:
            raise _ParserBlocked("canonical_parser_action_invalid")
        request = CanonicalParserInput.model_validate(payload)
        if _BACKEND_ENGINES[request.backend] != engine:
            raise _ParserBlocked("canonical_parser_backend_engine_mismatch")
        paths = _source_layout(request)
        task_id, context, attempt = _trusted_context(engine=engine, request=request, action=action)
        if not execute:
            return {
                **base,
                "status": "planned",
                "backend": request.backend,
                "task_id": task_id,
                "parser_invoked": False,
                "source_bytes_read": False,
            }
        collection = _source_manifest(request, paths)
        with verified_output_snapshot(paths, collection=collection) as snapshot:
            parser_invoked = True
            package = _parse_package(
                request,
                task_id=task_id,
                context=context,
                snapshot_directory=snapshot.directory,
                paths=paths,
            )
        parser_ref = package.parser_receipt.ref()
        qualification_ref = package.qualification_result.ref()
        if (
            attempt is not None
            and (action == "qualification" or attempt.stage is ExecutionLifecycleStage.PARSED)
            and attempt.parser_receipt_ref != parser_ref
        ):
            raise _ParserBlocked("canonical_parser_persisted_receipt_mismatch")
        if (
            attempt is not None
            and attempt.stage is ExecutionLifecycleStage.QUALIFIED
            and attempt.qualification_result_ref != qualification_ref
        ):
            raise _ParserBlocked("canonical_parser_persisted_qualification_mismatch")
        chain = package.canonical_execution_chain
        if chain is not None and action == "parse":
            chain = context.bind_run(context.run_ref).with_stage(parser_receipt_ref=parser_ref)
        return {
            **base,
            "status": "ok",
            "backend": request.backend,
            "task_id": task_id,
            "parser_invoked": True,
            "source_bytes_read": True,
            "parser_status": package.parser_receipt.status.value,
            "qualification_status": package.qualification_result.status.value,
            "parser_receipt_ref": parser_ref.model_dump(mode="json"),
            **(
                {"qualification_result_ref": qualification_ref.model_dump(mode="json")}
                if action == "qualification"
                else {}
            ),
            "canonical_execution_chain": None if chain is None else chain.model_dump(mode="json"),
            "source_bindings": [source.model_dump(mode="json") for source in request.sources],
            "parser_package": package.model_dump(mode="json"),
        }
    except _ParserBlocked as exc:
        blocker = str(exc)
    except (ImportError, OSError, ValueError, TypeError, OverflowError):
        blocker = "canonical_parser_input_invalid_or_unavailable"
    return {
        **base,
        "status": "BLOCK",
        "blockers": [blocker],
        "parser_invoked": parser_invoked,
        "parser_success_is_scientific_success": False,
    }
