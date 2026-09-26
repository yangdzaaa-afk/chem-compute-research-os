"""CPU MLIP scoring bridge for the controlled cluster runtime."""

import argparse
import json
import os
import sys
from pathlib import Path


def _score_new_model(structure: str, model: str, model_ref: str | None) -> dict:
    from ase.io import read

    atoms = read(structure)
    if model == "mace":
        from mace.calculators import MACECalculator

        calculator = MACECalculator(
            model_paths=[
                "/home/gengzi/apps/mlip_runtime/models/mace/mace-mp-0/"
                "mace-mpa-0-medium.model"
            ],
            device="cpu",
            default_dtype="float32",
        )
    else:
        import matgl
        from matgl.ext.ase import PESCalculator

        potential = matgl.load_model(
            "/home/gengzi/apps/mlip_runtime/models/matgl/"
            "m3gnet-mp-2021.2.8-pes"
        )
        calculator = PESCalculator(potential=potential, stress=False)
    atoms.calc = calculator
    energy = float(atoms.get_potential_energy())
    forces = atoms.get_forces()
    return {
        "schema_version": "yzw_mlip_score.v2",
        "status": "executed",
        "model": model,
        "model_ref": model_ref,
        "structure": str(Path(structure).resolve()),
        "atom_count": len(atoms),
        "energy_ev": energy,
        "force_max_ev_per_ang": float(abs(forces).max()) if len(forces) else 0.0,
        "cpu_only": True,
        "evidence_boundary": "MLIP prescreen only; not final DFT/scientific evidence",
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("structure")
    parser.add_argument("--model", required=True)
    parser.add_argument("--model-ref", default=None)
    args, rest = parser.parse_known_args()
    if args.model not in {"mace", "matgl"}:
        legacy = [
            sys.executable,
            "/home/gengzi/apps/mlip_runtime/scripts/mlip_score.py",
            args.structure,
            "--model",
            args.model,
            "--model-ref",
            args.model_ref or "",
            *rest,
        ]
        os.execv(sys.executable, legacy)
    print(json.dumps(_score_new_model(args.structure, args.model, args.model_ref), sort_keys=True))


if __name__ == "__main__":
    main()
