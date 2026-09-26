"""Controlled CPU MLIP relaxation bridge for MACE and MatGL runtimes."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path


RUNTIME_ROOT = Path(os.environ.get("MLIP_RUNTIME_ROOT", "/home/gengzi/apps/mlip_runtime"))


def _load_calculator(model: str):
    model_root = RUNTIME_ROOT / "models"
    if model == "mace":
        from mace.calculators import MACECalculator

        return MACECalculator(
            model_paths=[
                str(model_root / "mace/mace-mp-0/mace-mpa-0-medium.model")
            ],
            device="cpu",
            default_dtype="float32",
        )
    if model == "matgl":
        import matgl
        from matgl.ext.ase import PESCalculator

        return PESCalculator(
            potential=matgl.load_model(
                str(model_root / "matgl/m3gnet-mp-2021.2.8-pes")
            ),
            stress=False,
        )
    raise ValueError(f"unsupported model: {model}")


def main() -> None:
    from ase.io import read, write
    from ase.optimize import BFGS

    parser = argparse.ArgumentParser()
    parser.add_argument("structure")
    parser.add_argument("--model", choices=("mace", "matgl"), required=True)
    parser.add_argument("--model-ref", default=None)
    parser.add_argument("--steps", type=int, default=20)
    parser.add_argument("--fmax", type=float, default=0.08)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    atoms = read(args.structure)
    atoms.calc = _load_calculator(args.model)
    optimizer = BFGS(atoms, logfile=None)
    converged = bool(optimizer.run(fmax=args.fmax, steps=args.steps))
    energy = float(atoms.get_potential_energy())
    forces = atoms.get_forces()
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    # MatGL may expose a three-component stress vector while ASE's extxyz
    # writer expects the six-component Voigt form.  The JSON receipt carries
    # energy and force metrics, so keep the structure output independent of
    # calculator result metadata.
    write(output, atoms, format="extxyz", write_results=False)
    print(
        json.dumps(
            {
                "schema_version": "yzw_mlip_relax.v1",
                "status": "executed",
                "model": args.model,
                "model_ref": args.model_ref,
                "input": str(Path(args.structure).resolve()),
                "output": str(output.resolve()),
                "atom_count": len(atoms),
                "energy_ev": energy,
                "force_max_ev_per_ang": float(abs(forces).max()) if len(forces) else 0.0,
                "converged": converged,
                "steps": int(getattr(optimizer, "nsteps", 0)),
                "cpu_only": True,
                "evidence_boundary": "MLIP prescreen only; not final DFT/scientific evidence",
            },
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
