"""Invoke VASP parsers on collected snapshots and keep parsing separate from scientific assessment."""
from __future__ import annotations

import os
import re
from pathlib import Path

from chem_mcp_shared import JsonDict
from mcp_operation_values import file_sha256 as file_sha256
from mcp_operation_values import optional_string as optional_string
from mcp_project_context import (
    _project_facade_delegated_blocked as _project_facade_delegated_blocked,
)
from mcp_project_context import _project_facade_projection as _project_facade_projection
from mcp_project_context import _project_facade_result_payload as _project_facade_result_payload


def _project_facade_vasp_parse_local_outputs(arguments: JsonDict, *, project_root: Path, task_id: str, workdir: Path, output_dir: Path, backend: str, execute_requested: bool, collection: JsonDict | None=None, internal_authorization: JsonDict | None=None, delegate) -> JsonDict:
    from output_identity import verified_output_snapshot

    if arguments.get("analysis_kind") == "neb":
        return _project_facade_vasp_parse_neb_outputs(
            arguments,
            project_root=project_root,
            task_id=task_id,
            workdir=workdir,
            output_dir=output_dir,
            backend=backend,
            execute_requested=execute_requested,
            collection=collection,
        delegate=delegate)

    names = ("OUTCAR", "OSZICAR", "CONTCAR", "vasprun.xml", "vasp.err", "INCAR", "POSCAR", "runbook.md")
    try:
        with verified_output_snapshot(
            [output_dir / name for name in names], collection=collection
        ) as snapshot:
            result = _project_facade_vasp_parse_snapshot(
                arguments,
                project_root=project_root,
                task_id=task_id,
                workdir=workdir,
                output_dir=snapshot.directory,
                backend=backend,
                execute_requested=execute_requested,
                collection=collection,
                internal_authorization=internal_authorization,
            delegate=delegate)
            geometry = snapshot.directory / "CONTCAR"
            if (
                not _project_facade_delegated_blocked(result)
                and geometry.is_file()
                and 0 < geometry.stat().st_size <= 2_000_000
            ):
                result["visualization_structures"] = [
                    {
                        "role": "observed",
                        "format": "vasp",
                        "source_name": "CONTCAR",
                        "data": geometry.read_text(encoding="utf-8"),
                    }
                ]
        if collection is not None:
            # Keep a verified collection even when the parser reports a blocker;
            # a later analysis may use another supported analysis kind.
            result["vasp_collection"] = collection
        if not _project_facade_delegated_blocked(result):
            history = (
                result.get("analysis_result", {})
                .get("oszicar_summary", {})
                .get("electronic_history", {})
            )
            result.update(
                output_identity=snapshot.identity,
                output_origin=snapshot.origin,
                parser_contract="chem.compute.vasp.output.v2",
                parser_parameters={
                    **{
                        key: arguments[key]
                        for key in ("analysis_kind", "dos_projection", "dos_elements")
                        if key in arguments
                    },
                    **(
                        {
                            "electronic_history_parser": {
                                key: history.get(key)
                                for key in ("schema_version", "status", "upstream_versions")
                            }
                        }
                        if history
                        else {}
                    ),
                },
            )
            if (
                execute_requested
                and result.get("status") == "ok"
                and (optional_string(arguments.get("analysis_kind")) or "output")
                in {"output", "convergence"}
                and snapshot.identity.get("OUTCAR", {}).get("bytes", 0) > 0
                and result.get("analysis_result", {}).get("outcar_summary")
            ):
                # The parser consumed a local snapshot and its source bytes
                # were rechecked after parsing. No execution or scientific
                # qualification is inferred from that observation.
                result.update(
                    source_mode="real.local",
                    output_collected=True,
                    output_parsed=True,
                )
        return result
    except (ValueError, OSError) as exc:
        code = (
            str(exc)
            if isinstance(exc, ValueError) and str(exc).startswith("output_")
            else "output_snapshot_failed"
        )
        return _project_facade_projection(
            action="analyze",
            project_root=project_root,
            task_id=task_id,
            engine="vasp",
            workdir=workdir,
            backend=backend,
            delegated={"status": "blocked", "blockers": [code]},
            execution_allowed=False,
            execute_requested=execute_requested,
            extra={"output_identity": {}, "output_origin": None},
        )


def _project_facade_vasp_parse_neb_outputs(arguments: JsonDict, *, project_root: Path, task_id: str, workdir: Path, output_dir: Path, backend: str, execute_requested: bool, collection: JsonDict | None, delegate) -> JsonDict:
    from output_identity import verified_output_snapshot
    from project_neb import safe_neb_artifact_name

    if collection is not None:
        names = list(collection.get("expected") or [])
    else:
        names = ["INCAR", "neb-path.json", "neb.dat", "NEB.dat", "vasp.err"]
        for directory in sorted(output_dir.iterdir()):
            if re.fullmatch(r"[0-9]{2,3}", directory.name) and directory.is_dir():
                names.extend(
                    directory.name + "/" + filename
                    for filename in ("POSCAR", "CONTCAR", "OUTCAR", "OSZICAR", "vasprun.xml", "vasp.err")
                )
    try:
        if not names or len(names) > 1024 or any(not safe_neb_artifact_name(name) for name in names):
            raise ValueError("neb_output_artifact_names_invalid")
        with verified_output_snapshot(
            [output_dir / name for name in names],
            collection=collection,
            relative_root=output_dir,
        ) as snapshot:
            from chem_compute_vasp.daily_science import incar_values

            incar_path = snapshot.directory / "INCAR"
            incar = incar_values(incar_path.read_text()) if incar_path.is_file() else {}
            image_ids = sorted(
                (child.name for child in snapshot.directory.iterdir() if child.is_dir() and child.name.isdigit()),
                key=int,
            )
            if "IMAGES" in incar and incar["IMAGES"] != str(len(image_ids) - 2):
                raise ValueError("neb_images_incar_mismatch")
            sidecar = snapshot.directory / "neb-path.json"
            if sidecar.is_file():
                from chem_compute_vasp.modeling import NebCandidatePath, review_neb_candidate_path

                path = NebCandidatePath.model_validate_json(sidecar.read_bytes())
                review = review_neb_candidate_path(path)
                if review["status"] != "ok" or image_ids != [item["image_id"] for item in review["images"]]:
                    raise ValueError("neb_collected_path_review_mismatch")
                for image in review["images"]:
                    poscar = snapshot.directory / image["image_id"] / "POSCAR"
                    if not poscar.is_file() or file_sha256(poscar) != image["sha256"]:
                        raise ValueError("neb_collected_image_hash_mismatch")
            if len(image_ids) >= 3:
                consistency = delegate(
                    server="vasp", tool="vasp_neb_input_consistency_gate",
                    arguments={
                        "initial_poscar": str(snapshot.directory / image_ids[0] / "POSCAR"),
                        "final_poscar": str(snapshot.directory / image_ids[-1] / "POSCAR"),
                        "neb_images": len(image_ids) - 2, "incar": incar,
                    },
                )
                if _project_facade_delegated_blocked(consistency):
                    raise ValueError("neb_collected_endpoint_consistency_blocked")
            delegated = delegate(
                server="vasp",
                tool="vasp_parse_neb",
                arguments={"workdir": str(snapshot.directory), "backend": "local"},
            )
            observation = _project_facade_result_payload(delegated)
            blockers = list(observation.get("parser_blockers") or [])
            complete = observation.get("status") == "completed" and not blockers
            payload = {
                "status": "ok" if complete else "blocked",
                "blockers": blockers or ([] if complete else ["neb_parser_observation_incomplete"]),
                "scientific_warnings": ["neb_parser_success_is_not_barrier_qualification"],
            }
            result = _project_facade_projection(
                action="analyze",
                project_root=project_root,
                task_id=task_id,
                engine="vasp",
                workdir=workdir,
                backend=backend,
                delegated=payload,
                execution_allowed=True,
                execute_requested=execute_requested,
                extra={
                    "analysis_result": observation,
                    "output_identity": snapshot.identity,
                    "output_origin": snapshot.origin,
                    "parser_contract": "chem_compute_vasp.neb_observation.v1",
                    "parser_parameters": {"analysis_kind": "neb"},
                    "analyze_executed": True,
                    "scientific_qualification_passed": False,
                    "publication_ready": False,
                    **({"vasp_collection": collection} if collection is not None else {}),
                },
            )
        return result
    except (ValueError, OSError) as exc:
        return _project_facade_projection(
            action="analyze",
            project_root=project_root,
            task_id=task_id,
            engine="vasp",
            workdir=workdir,
            backend=backend,
            delegated={"status": "blocked", "blockers": [str(exc)]},
            execution_allowed=False,
            execute_requested=execute_requested,
            extra={"output_identity": {}, "output_origin": None},
        )


def _project_facade_vasp_parse_snapshot(arguments: JsonDict, *, project_root: Path, task_id: str, workdir: Path, output_dir: Path, backend: str, execute_requested: bool, collection: JsonDict | None=None, internal_authorization: JsonDict | None=None, delegate) -> JsonDict:
    from project_tasks import latest_task

    task_context = (
        latest_task({"project_root": str(project_root), "task_id": task_id})
        if os.environ.get("CHEM_COMPUTE_EVIDENCE_ROOT")
        else None
    )
    saved_incar = ((task_context or {}).get("input_identity", {}).get("INCAR") or {}).get("text")
    diagnosis = delegate(
        server="vasp",
        tool="vasp_diagnose_convergence",
        arguments={
            "workdir": str(output_dir),
            **({"incar_text": saved_incar} if saved_incar else {}),
            **(
                {"task_type": arguments["task_family"]}
                if optional_string(arguments.get("task_family"))
                else {}
            ),
        },
    )
    if _project_facade_delegated_blocked(diagnosis):
        return _project_facade_projection(
            action="analyze",
            project_root=project_root,
            task_id=task_id,
            engine="vasp",
            workdir=workdir,
            backend=backend,
            delegated=diagnosis,
            execution_allowed=backend != "remote" or collection is not None,
            execute_requested=execute_requested,
        )
    result = _project_facade_result_payload(diagnosis)
    oszicar_path = output_dir / "OSZICAR"
    oszicar: JsonDict = {}
    if oszicar_path.is_file():
        oszicar_delegated = delegate(
            server="vasp",
            tool="vasp_parse_oszicar",
            arguments={"path": str(oszicar_path)},
        )
        if not _project_facade_delegated_blocked(oszicar_delegated):
            oszicar = _project_facade_result_payload(oszicar_delegated)
    analysis_result, scientific_warnings = _project_facade_vasp_analysis_result(
        result,
        oszicar=oszicar,
        output_dir=output_dir,
    )
    if arguments.get("analysis_kind") == "dos":
        analysis_result["analysis_kind"] = "dos"
        xml = output_dir / "vasprun.xml"
        digest = next(
            (
                item.get("local_sha256")
                for item in (collection or {}).get("artifacts", [])
                if item.get("name") == "vasprun.xml"
            ),
            None,
        )
        if not digest and xml.is_file():
            digest = file_sha256(xml)
        dos_result = delegate(
            server="vasp",
            tool="vasp_parse_dos",
            arguments={
                "path": str(xml),
                "source_sha256": digest or "0" * 64,
                "projection": arguments.get("dos_projection", "total"),
                "elements": arguments.get("dos_elements", []),
            },
        )
        dos_payload = _project_facade_result_payload(dos_result)
        if not _project_facade_delegated_blocked(dos_result) and isinstance(
            dos_payload.get("plot_data"), dict
        ):
            analysis_result["plot_data"] = dos_payload["plot_data"]
            analysis_result["observations"].append("vasp_dos_raw_curves_observed")
            # These files/metrics are not required to read DOS from a complete XML.
            # Keep their absence in files/diagnosis, without treating it as a plot failure.
            scientific_warnings = [
                code
                for code in scientific_warnings
                if code
                not in {
                    "vasp_contcar_missing",
                    "vasp_force_missing",
                    "vasp_energy_missing",
                    "vasp_output_missing",
                }
            ]
            scientific_warnings.append("vasp_dos_settings_not_evaluated")
            if analysis_result.get("convergence", {}).get("status") not in {
                "converged",
                "not_converged",
            }:
                scientific_warnings.append("vasp_dos_convergence_not_evaluated")
        else:
            scientific_warnings = sorted(set([*scientific_warnings, "vasp_dos_unavailable"]))
            analysis_result["dos_diagnostic"] = (
                dos_payload.get("reason") or "vasp_dos_parser_failed"
            )
        analysis_result["scientific_warnings"] = scientific_warnings
    enriched = {
        **diagnosis,
        "side_effects_executed": bool(collection),
        "result": {
            **result,
            **analysis_result,
            "scientific_warnings": scientific_warnings,
        },
    }
    extra: JsonDict = {
        "analysis_result": analysis_result,
        "analysis_feedback": _project_facade_vasp_analysis_feedback(
            analysis_result,
            scientific_warnings=scientific_warnings,
        ),
    }
    if collection is not None:
        extra["vasp_collection"] = collection
    if internal_authorization is not None:
        extra[
            "project_authorization"
            if internal_authorization.get("mode") == "project_lease"
            else "internal_authorization"
        ] = internal_authorization
    return _project_facade_projection(
        action="analyze",
        project_root=project_root,
        task_id=task_id,
        engine="vasp",
        workdir=workdir,
        backend=backend,
        delegated=enriched,
        execution_allowed=True,
        execute_requested=execute_requested,
        extra=extra,
    )


def _project_facade_vasp_analysis_result(
    diagnosis: JsonDict,
    *,
    oszicar: JsonDict,
    output_dir: Path,
) -> tuple[JsonDict, list[str]]:
    outcar = (
        diagnosis.get("outcar_summary") if isinstance(diagnosis.get("outcar_summary"), dict) else {}
    )
    convergence = (
        diagnosis.get("convergence") if isinstance(diagnosis.get("convergence"), dict) else {}
    )
    files = {
        name: (output_dir / name).is_file()
        for name in ("OUTCAR", "OSZICAR", "CONTCAR", "vasprun.xml", "vasp.err")
    }
    energy = outcar.get("total_energy_ev")
    if energy is None:
        energy = oszicar.get("last_free_energy")
    max_force = outcar.get("max_force_ev_per_ang")
    warnings: list[str] = []
    if not files["OUTCAR"] and not files["OSZICAR"]:
        warnings.append("vasp_output_missing")
    if not files["CONTCAR"]:
        warnings.append("vasp_contcar_missing")
    if not files["vasprun.xml"]:
        warnings.append("vasp_vasprun_missing")
    if energy is None:
        warnings.append("vasp_energy_missing")
    if max_force is None:
        warnings.append("vasp_force_missing")
    if (
        convergence.get("status") == "not_converged"
        or diagnosis.get("failure_class") == "completed_without_required_accuracy"
    ):
        warnings.append("vasp_not_converged")
    if outcar.get("nelm_reached"):
        warnings.append("vasp_electronic_not_converged")
    if outcar.get("error_markers"):
        warnings.append("vasp_runtime_error")
    observations: list[str] = []
    if energy is not None:
        observations.append(f"vasp_energy_ev:{energy}")
    if max_force is not None:
        observations.append(f"vasp_max_force_ev_per_ang:{max_force}")
    if convergence.get("status"):
        observations.append(f"vasp_convergence:{convergence['status']}")
    if files["CONTCAR"]:
        observations.append("vasp_final_structure_observed")
    return (
        {
            "energy_ev": energy,
            "max_force_ev_per_ang": max_force,
            "convergence": convergence,
            "failure_class": diagnosis.get("failure_class"),
            "output_trends": diagnosis.get("output_trends"),
            "iteration_limits": diagnosis.get("iteration_limits"),
            "outcar_summary": outcar,
            "oszicar_summary": oszicar,
            "files": files,
            "observations": observations,
            "scientific_warnings": sorted(set(warnings)),
            "qualification_ceiling": "engineering_validation",
        },
        sorted(set(warnings)),
    )


def _project_facade_vasp_analysis_feedback(
    analysis_result: JsonDict,
    *,
    scientific_warnings: list[str],
) -> JsonDict:
    convergence = (
        analysis_result.get("convergence")
        if isinstance(analysis_result.get("convergence"), dict)
        else {}
    )
    return {
        "status": "observed" if not scientific_warnings else "review",
        "observations": list(analysis_result.get("observations") or []),
        "possible_explanation": (
            "VASP 输出提供了能量、力或收敛状态的工程观察; 这些观察仍取决于方法、结构、参考态和采样条件。"
        ),
        "experiment_correspondence": "可与实验能量、结构变化、力学趋势或反应现象进行条件化对照。",
        "uncertainty": sorted(
            set(
                [
                    *scientific_warnings,
                    "method_structure_and_reference_state_not_independently_reviewed",
                    "parser_success_and_convergence_markers_are_not_scientific_qualification",
                ]
            )
        ),
        "next_steps": [
            "核对任务类型、交换相关方法、结构和参考态",
            "检查 OUTCAR/OSZICAR/CONTCAR/vasprun.xml 是否完整并复核收敛证据",
            "需要文章或正式证据时再进入严格结果资格和 claim 流程",
        ],
        "convergence_status": convergence.get("status"),
        "can_promote_to_success": False,
        "publication_ready": False,
    }
