"""Read-only, compact convergence evidence using the existing VASP parsers."""

from __future__ import annotations

import ast
import hashlib
import inspect
import math
import re
import time
from pathlib import Path
from textwrap import dedent
from typing import Any

from chem_compute_vasp.daily_science import compare_geometry_text, incar_values
from chem_compute_vasp.force_metrics import ForceMetrics, poscar_mask_text
from chem_compute_vasp.text_output import OUTCAR_ERROR_PATTERNS, ElectronicCycleTracker

EVIDENCE_SCHEMA = "chem.compute.vasp.monitor-convergence.v1"


def _read_convergence(workdir: str, patterns: list[Any]) -> dict[str, Any]:
    """Also runs remotely with stdlib only; source parsers are embedded unchanged."""
    root = Path(workdir)
    result: dict[str, Any] = {"schema": "chem.compute.vasp.monitor-convergence.v1", "workdir": workdir, "status": "unknown"}

    def regular(name: str) -> Path:
        path = root / name
        if path.is_symlink() or not path.is_file() or path.resolve() != path:
            raise ValueError("convergence_file_missing_or_symlink:" + name)
        return path

    def identity(path: Path) -> tuple[Any, ...]:
        stat = path.stat()
        return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns

    try:
        outcar = regular("OUTCAR")
        before = identity(outcar)
        with outcar.open("rb") as handle:
            handle.seek(max(0, before[2] - 8192))
            tail = handle.read().decode("utf-8", errors="replace")
        # Ordinary polling never scans the large output. Scan on a native end/convergence marker.
        if not any(marker in tail for marker in ("reached required accuracy", "General timing and accounting", "Voluntary context switches")):
            return {**result, "status": "not_ready"}
        texts, identities = {}, {}
        for name in ("INCAR", "POSCAR", "CONTCAR"):
            if name == "CONTCAR" and not (root / name).exists():
                continue
            path = regular(name)
            if path.stat().st_size > 65536:
                raise ValueError("convergence_structure_or_input_too_large")
            identities[name] = identity(path)
            texts[name] = path.read_text(encoding="utf-8")
        mask = poscar_mask_text(texts["POSCAR"])
        forces = ForceMetrics(mask)
        cycles = ElectronicCycleTracker()
        digest = hashlib.sha256()
        compiled = [(name, re.compile(pattern, flags)) for name, pattern, flags in patterns]
        errors: set[str] = set()
        accuracy, completed = False, False
        started = time.monotonic()
        with outcar.open("rb") as handle:
            for raw in iter(lambda: handle.readline(1_048_577), b""):
                if len(raw) > 1_048_576 or time.monotonic() - started > 20:
                    raise ValueError("convergence_scan_limit_reached")
                digest.update(raw)
                line = raw.decode("utf-8", errors="replace")
                cycles.consume_line(line)
                forces.consume(line)
                # Monitoring needs the final force block, not an unbounded history.
                forces.history[:] = forces.history[-1:]
                accuracy |= "reached required accuracy" in line
                completed |= "General timing and accounting" in line or "Voluntary context switches" in line
                errors.update(name for name, pattern in compiled if pattern.search(line))
        if identity(outcar) != before or any(identity(regular(name)) != value for name, value in identities.items()):
            raise ValueError("convergence_evidence_changed_during_read")
        result.update(
            status="observed", electronic=cycles.result(), forces=forces.result(),
            timezone_offset_seconds=time.localtime().tm_gmtoff,
            reached_required_accuracy=accuracy, normal_termination=completed, error_markers=sorted(errors),
            outcar_sha256=digest.hexdigest(), outcar_size=before[2], outcar_mtime=before[3] / 1e9,
            input_texts=texts,
            file_sha256={name: hashlib.sha256(text.encode()).hexdigest() for name, text in texts.items()},
        )
    except (OSError, ValueError, IndexError, UnicodeError) as exc:
        result["blocker"] = str(exc).split("\n")[0][:160]
    return result


def remote_convergence_program() -> str:
    """Reuse the local parsers on cluster Python 3.6+ without extra packages."""
    class ClusterSource(ast.NodeTransformer):
        def visit_FunctionDef(self, node: Any) -> Any:
            self.generic_visit(node)
            node.returns = None
            return node

        def visit_arg(self, node: Any) -> Any:
            node.annotation = None
            return node

        def visit_AnnAssign(self, node: Any) -> Any:
            return ast.copy_location(
                ast.Assign(targets=[node.target], value=node.value)
                if node.value is not None else ast.Pass(), node,
            )

        def visit_Call(self, node: Any) -> Any:
            self.generic_visit(node)
            if isinstance(node.func, ast.Name) and node.func.id == "zip":
                node.func.id = "_monitor_zip"
            elif (isinstance(node.func, ast.Attribute) and node.func.attr == "hypot"
                  and isinstance(node.func.value, ast.Name) and node.func.value.id == "math"):
                node.func = ast.Name(id="_monitor_hypot", ctx=ast.Load())
            return node

    source = "\n".join(inspect.getsource(parser) for parser in (
        ElectronicCycleTracker, ForceMetrics, poscar_mask_text, _read_convergence,
    ))
    source = ast.unparse(ast.fix_missing_locations(ClusterSource().visit(ast.parse(source))))
    patterns = [(name, pattern.pattern, pattern.flags) for name, pattern in OUTCAR_ERROR_PATTERNS]
    return "\n".join([
        "import hashlib, json, math, re, sys, time",
        "from pathlib import Path",
        "from itertools import zip_longest",
        dedent("""\
        def _monitor_zip(*iterables, strict=False):
            if not strict:
                yield from zip(*iterables)
                return
            missing = object()
            for row in zip_longest(*iterables, fillvalue=missing):
                if any(value is missing for value in row):
                    raise ValueError('zip() arguments have different lengths')
                yield row

        def _monitor_hypot(*values):
            norm = 0.0
            for value in values:
                norm = math.hypot(norm, value)
            return norm
        """),
        source,
        f"print(json.dumps(_read_convergence(sys.argv[1], {patterns!r}), separators=(',', ':')))",
    ])


def assess_monitor_convergence(evidence: dict[str, Any], *, identity: dict[str, Any] | None = None, require_identity: bool = False) -> dict[str, Any]:
    """A monitoring qualification, distinct from the full result/claim assessment."""
    result: dict[str, Any] = {"status": "unknown", "scope": "monitoring_convergence", "blockers": []}
    if evidence.get("schema") != EVIDENCE_SCHEMA or evidence.get("status") != "observed":
        return {**result, "blockers": [evidence.get("blocker") or "convergence_evidence_unavailable"]}
    result["outcar_sha256"] = evidence.get("outcar_sha256")
    try:
        texts = evidence["input_texts"]
        values = incar_values(texts["INCAR"])
        ibrion = int(values.get("IBRION", "-1"))
        nsw = int(values.get("NSW", "0"))
        ediff = float(values.get("EDIFF", "0"))
        if not math.isfinite(ediff) or ediff <= 0:
            raise ValueError("explicit_ediff_required")
        electronic = evidence["electronic"]
        blockers = result["blockers"]
        if not electronic.get("cycles") or not electronic.get("last_cycle_converged"):
            blockers.append("final_electronic_cycle_not_converged")
        if not electronic.get("all_cycles_converged"):
            blockers.append("electronic_cycles_not_all_converged")
        if evidence.get("error_markers"):
            blockers.append("vasp_error_markers_present")
        static = nsw == 0 or ibrion == -1
        if int(values.get("IMAGES", "0")) or (not static and ibrion not in {1, 2, 3}):
            raise ValueError("task_family_requires_separate_qualification")
        result["stage"] = "static" if static else "relax"
        if static:
            # Full, stable final-cycle EDIFF evidence is required even before the timing footer.
            result["normal_termination"] = evidence.get("normal_termination", False)
        else:
            ediffg = float(values.get("EDIFFG", "0"))
            if not math.isfinite(ediffg) or ediffg >= 0:
                raise ValueError("explicit_force_ediffg_required")
            mask = poscar_mask_text(texts["POSCAR"])
            if not any(any(row) for row in mask):
                blockers.append("no_active_degrees_of_freedom")
            forces = evidence["forces"]
            force = forces.get("active_max_force_ev_per_ang")
            if not forces.get("latest_force_block_complete") or force is None or not math.isfinite(force) or force > -ediffg:
                blockers.append("active_force_not_converged")
            if not evidence.get("reached_required_accuracy"):
                blockers.append("ionic_accuracy_marker_missing")
            geometry = compare_geometry_text(texts["POSCAR"], texts["CONTCAR"], {})
            blockers.extend(geometry["blockers"])
            result.update(active_max_force_ev_per_ang=force, force_threshold_ev_per_ang=-ediffg)
        if require_identity and (identity or {}).get("status") != "intact_observed":
            blockers.append("scientific_identity_not_confirmed")
        result["status"] = "converged" if not blockers else "not_converged"
    except (ValueError, KeyError, TypeError, IndexError, OSError) as exc:
        result["blockers"].append(str(exc).split("\n")[0][:160])
    return result
