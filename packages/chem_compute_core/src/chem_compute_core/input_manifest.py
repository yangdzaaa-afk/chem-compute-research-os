"""Helpers for binding compiled input bytes to scientific decision authority."""

from __future__ import annotations

from collections.abc import Iterable
from hashlib import sha256

from chem_compute_core.contracts import (
    CompiledInputFileBinding,
    DecisionBoundInputManifest,
    EngineFamily,
    ScientificDecisionContext,
)


def compiled_input_file_binding(
    *,
    relative_path: str,
    role: str,
    content: bytes,
) -> CompiledInputFileBinding:
    """Create one immutable file binding from the exact bytes to be written."""

    return CompiledInputFileBinding(
        relative_path=relative_path,
        role=role,
        byte_length=len(content),
        content_sha256=sha256(content).hexdigest(),
    )


def issue_decision_bound_input_manifest(
    *,
    engine_family: EngineFamily,
    candidate_ref: str,
    decision_context: ScientificDecisionContext,
    files: Iterable[CompiledInputFileBinding],
    potcar_content_sha256: str | None = None,
) -> DecisionBoundInputManifest:
    """Issue the shared manifest without constructing or weakening authority."""

    return DecisionBoundInputManifest.issue(
        engine_family=engine_family,
        candidate_ref=candidate_ref,
        decision_context=decision_context,
        files=tuple(files),
        potcar_content_sha256=potcar_content_sha256,
    )


__all__ = [
    "compiled_input_file_binding",
    "issue_decision_bound_input_manifest",
]
