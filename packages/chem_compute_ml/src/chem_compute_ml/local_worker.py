"""Isolated worker for local MLIP inference in a registered Python environment."""

from __future__ import annotations

import contextlib
import importlib.metadata
import json
import os
import sys
import traceback
from typing import Any, cast


def _calculator(payload: Any) -> Any:
    torch = importlib.import_module("torch")

    torch.set_num_threads(int(os.environ.get("OMP_NUM_THREADS", "2")))
    model_id = payload["model_id"]
    weights_path = payload["weights_path"]
    device = payload["device"]
    dtype = payload.get("dtype", "float32")
    variant = payload.get("variant", "generic")
    if device == "cuda" and not torch.cuda.is_available():
        raise RuntimeError("local_mlip_cuda_device_unavailable")
    if device == "mps" and not torch.backends.mps.is_available():
        raise RuntimeError("local_mlip_mps_device_unavailable")
    if model_id == "sevennet":
        SevenNetCalculator = importlib.import_module("sevenn.calculator").SevenNetCalculator

        calculator = SevenNetCalculator(
            model=weights_path,
            file_type="checkpoint",
            device=device,
            modal=payload["model_modal"],
        )
        distribution = "sevenn"
    elif model_id == "chgnet":
        CHGNet = importlib.import_module("chgnet.model").CHGNet
        CHGNetCalculator = importlib.import_module("chgnet.model.dynamics").CHGNetCalculator

        compatibility = {}
        if version := payload.get("chgnet_model_version"):
            compatibility = {"version": version, "mlp_out_bias": version == "0.2.0"}
        model = CHGNet.from_file(weights_path, **compatibility).to(device)
        calculator = CHGNetCalculator(model=model, use_device=device)
        distribution = "chgnet"
    elif model_id == "mattersim":
        MatterSimCalculator = importlib.import_module("mattersim.forcefield").MatterSimCalculator
        M3Gnet = importlib.import_module("mattersim.forcefield.potential").M3Gnet
        Potential = importlib.import_module("mattersim.forcefield.potential").Potential

        checkpoint = torch.load(weights_path, map_location=device, weights_only=True)
        if not isinstance(checkpoint, dict) or checkpoint.get("model_name") != "m3gnet":
            raise ValueError("mattersim_checkpoint_model_name_must_be_m3gnet")
        model = M3Gnet(device=device, **checkpoint["model_args"]).to(device)
        model.load_state_dict(checkpoint["model"], strict=False)
        model.eval()
        potential = Potential(
            model,
            device=device,
            model_name="m3gnet",
            last_epoch=-1,
            validation_metrics={"loss": 0.0},
            description="local prescreen inference",
        )
        calculator = MatterSimCalculator(
            potential=potential,
            compute_stress=False,
            device=device,
        )
        distribution = "mattersim"
    elif model_id == "mace":
        calculators = importlib.import_module("mace.calculators")

        kwargs = {"device": device, "default_dtype": dtype}
        if payload.get("head"):
            kwargs["head"] = payload["head"]
        if variant == "generic":
            calculator = calculators.MACECalculator(model_paths=[weights_path], **kwargs)
        else:
            loader = {
                "mp": calculators.mace_mp,
                "off": calculators.mace_off,
                "omol": calculators.mace_omol,
                "polar": calculators.mace_polar,
            }[variant]
            calculator = loader(model=weights_path, **kwargs)
        distribution = "mace-torch"
    elif model_id == "matgl":
        matgl = importlib.import_module("matgl")
        PESCalculator = importlib.import_module("matgl.ext.ase").PESCalculator

        potential = matgl.load_model(weights_path)
        if hasattr(potential, "to"):
            potential = potential.to(device)
        calculator = PESCalculator(potential=potential, stress=False)
        distribution = "matgl"
    elif model_id == "aimnet2":
        AIMNet2ASE = importlib.import_module("aimnet.calculators").AIMNet2ASE
        AIMNet2Calculator = importlib.import_module("aimnet.calculators").AIMNet2Calculator

        base = AIMNet2Calculator(
            payload["model_argument"],
            ensemble_member=payload.get("ensemble_member", 0),
            device=device,
            compile_model=False,
            cuda_graph=False,
        )
        calculator = AIMNet2ASE(base, charge=payload["charge"], mult=payload["multiplicity"])
        distribution = "aimnet"
    elif model_id == "orb":
        pretrained = importlib.import_module("orb_models.forcefield.pretrained")
        ORBCalculator = importlib.import_module("orb_models.forcefield.inference.calculator").ORBCalculator

        loader = {
            "orb_v3": pretrained.orb_v3_conservative_inf_omat,
            "orbmol": pretrained.orbmol_v2,
        }[variant]
        model, adapter = loader(
            weights_path=weights_path,
            device=device,
            precision=dtype,
            compile=False,
        )
        calculator = ORBCalculator(
            model=model,
            atoms_adapter=adapter,
            device=device,
            edge_method="knn_scipy",
        )
        distribution = "orb-models"
    elif model_id == "upet":
        UPETCalculator = importlib.import_module("upet.ase").UPETCalculator

        calculator = UPETCalculator(
            checkpoint_path=weights_path,
            device=device,
            dtype=getattr(torch, dtype),
            non_conservative=False,
        )
        distribution = "upet"
    else:
        raise ValueError("local_mlip_model_not_supported")
    return calculator, importlib.metadata.version(distribution)


def main() -> int:
    try:
        if hasattr(os, "nice"):
            os.nice(10)
        payload = json.load(sys.stdin)
        with contextlib.redirect_stdout(sys.stderr):
            result = _run_payload(payload)
        json.dump(result, sys.stdout, allow_nan=False)
        return 0
    except Exception as exc:  # worker errors are normalized by the parent MCP process
        json.dump(
            {
                "status": "failed",
                "error_type": type(exc).__name__,
                "error": str(exc)[:500],
                "traceback": traceback.format_exc(limit=4)[-2000:],
            },
            sys.stdout,
        )
        return 1


def _run_payload(payload: Any) -> Any:
    from ase import Atoms
    from ase.constraints import FixAtoms
    from ase.io import read
    from ase.optimize import BFGS, FIRE

    calculator, package_version = _calculator(payload)
    records = []
    for candidate in payload["candidates"]:
        structure = candidate.get("structure")
        if structure is not None:
            atoms: Any = Atoms(
                symbols=structure["species"],
                scaled_positions=structure["fractional_coordinates"],
                cell=structure["lattice_angstrom"],
                pbc=structure["pbc"],
            )
            fixed = sorted({index for group in structure["constraints"] for index in group})
            if fixed:
                cast(Any, atoms.set_constraint)(cast(Any, FixAtoms)(indices=fixed))
        else:
            atoms = read(candidate["path"], index=candidate.get("frame", -1))
        for key, value in (
            ("charge", payload.get("charge")),
            ("spin", payload.get("multiplicity")),
            ("external_field", payload.get("external_field")),
        ):
            if value is not None:
                atoms.info[key] = value
        # Different candidates and electronic states cannot reuse ASE result caches.
        calculator.reset()
        atoms.calc = calculator
        optimizer_id = payload["optimizer_id"]
        optimizer_converged = None
        optimizer_steps = None
        if optimizer_id != "none":
            optimizer_type = {"BFGS": BFGS, "FIRE": FIRE}[optimizer_id]
            optimizer = optimizer_type(atoms, logfile=None)
            optimizer_converged = bool(
                optimizer.run(
                    fmax=payload["fmax_ev_per_angstrom"],
                    steps=payload["max_steps"],
                )
            )
            optimizer_steps = int(getattr(optimizer, "nsteps", 0))
        energy = float(cast(Any, atoms.get_potential_energy)())
        forces = cast(Any, atoms.get_forces)(apply_constraint=False).tolist()
        record = {
            "candidate_id": candidate["candidate_id"],
            "energy_ev": energy,
            "forces_ev_per_angstrom": forces,
            "geometry": {
                "species": cast(Any, atoms.get_chemical_symbols)(),
                "positions_angstrom": atoms.positions.tolist(),
                "cell_angstrom": atoms.cell.tolist(),
                "pbc": atoms.pbc.tolist(),
            },
        }
        if optimizer_id != "none":
            record.update(
                {
                    "fractional_coordinates": cast(Any, atoms.get_scaled_positions)(wrap=False).tolist(),
                    "optimizer_converged": optimizer_converged,
                    "optimizer_steps": optimizer_steps,
                }
            )
        records.append(record)
    return {
        "status": "ok",
        "package_version": package_version,
        "records": records,
    }


if __name__ == "__main__":
    raise SystemExit(main())
