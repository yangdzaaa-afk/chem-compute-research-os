"""Verified GROMACS text output summaries without trajectory qualification."""

from __future__ import annotations

import math

from chem_compute_core.contracts import ArtifactBundle, ParsedResult
from chem_compute_core.local_engine_files import verify_artifact_file
from chem_compute_core.log_stream import scan_text_log


def parse_md_artifacts(bundle: ArtifactBundle) -> ParsedResult:
    files = []
    refs = []
    if len(bundle.artifacts) > 128:
        raise ValueError("artifact_count_exceeds_128")
    for artifact in bundle.artifacts:
        path = verify_artifact_file(artifact)
        if path.suffix.lower() not in {".xvg", ".log"}:
            continue
        summary = {
            "name": path.name,
            "row_count": 0,
            "column_count": None,
            "first_row": None,
            "last_row": None,
            "axis_labels": [],
            "mdrun_finished": False,
        }

        def consume(text, summary=summary, path=path):
            for line in text.splitlines():
                line = line.strip()
                if line.startswith("@"):
                    if "axis" in line and "label" in line:
                        summary["axis_labels"] = (summary["axis_labels"] + [line])[-4:]
                elif line and not line.startswith("#") and path.suffix.lower() == ".xvg":
                    values = [float(value) for value in line.split()]
                    if len(values) < 2 or not all(math.isfinite(v) for v in values):
                        raise ValueError("invalid_xvg_numeric_row")
                    if (
                        summary["column_count"] is not None
                        and len(values) != summary["column_count"]
                    ):
                        raise ValueError("inconsistent_xvg_columns")
                    summary["column_count"] = len(values)
                    summary["row_count"] += 1
                    if summary["first_row"] is None:
                        summary["first_row"] = values
                    summary["last_row"] = values
                if "Finished mdrun" in line:
                    summary["mdrun_finished"] = True

        receipt = scan_text_log(path, consume)
        if receipt["source_sha256"] != artifact.sha256.lower() or receipt["truncated"]:
            raise ValueError("artifact_changed_during_parsing")
        if path.suffix.lower() == ".xvg" and not summary["row_count"]:
            raise ValueError("xvg_numeric_rows_missing")
        files.append({**summary, **receipt})
        refs.append(artifact.artifact_id)
    if not files:
        raise ValueError("supported_md_output_artifacts_missing")
    return ParsedResult(
        task_id=bundle.artifacts[0].producer_ref or bundle.run_id,
        parser_id="md.collected_text.v1",
        data={"files": files},
        artifact_refs=refs,
    )
