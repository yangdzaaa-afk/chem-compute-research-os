"""CIF viewing through pymatgen, retaining occupancy and symmetry evidence.

Editing a CIF is an explicit candidate conversion: an expanded P1 structure
cannot faithfully overwrite the original asymmetric-unit and refinement data.
"""

from __future__ import annotations

import json
import re
import warnings
from hashlib import sha256
from typing import Any

from chem_compute_core.project_scientific import (
    ScientificEditError,
    structure_capabilities,
    structure_dto,
)


def read_cif_structure(engine: str, path: str, content: bytes) -> dict[str, Any]:
    from monty.json import MontyEncoder
    from pymatgen.io.cif import CifParser

    try:
        text = content.decode("utf-8")
        with warnings.catch_warnings(record=True) as captured:
            warnings.simplefilter("always")
            parser = CifParser.from_str(
                text, occupancy_tolerance=1.0, site_tolerance=1e-8, frac_tolerance=0, check_cif=True
            )
            structures = parser.parse_structures(
                primitive=False, symmetrized=True, check_occu=True, on_error="raise"
            )
        if not structures:
            raise ValueError("no structure")
        structure = structures[0]
        labels = [site.label for site in structure]
        generated_indices = [
            int(label[6:]) for label in labels if re.fullmatch(r"ccsite\d+", label)
        ]
        if len(generated_indices) == len(labels) and set(generated_indices) == set(
            range(len(labels))
        ):
            # CifParser groups species. Our explicit P1 writer carries exact
            # site labels so a later independent read recovers atom order.
            from pymatgen.core.structure import Structure

            structure = Structure.from_sites(
                [
                    structure[index]
                    for index in sorted(
                        range(len(labels)), key=lambda index: int(labels[index][6:])
                    )
                ]
            )
        occupancy = [
            {str(species): float(amount) for species, amount in site.species.items()}
            for site in structure
        ]
        partial = any(abs(sum(values.values()) - 1) > 1e-8 for values in occupancy)
        ordered = structure.is_ordered and not partial
        raw_blocks = parser.as_dict()
        # Keep the entire raw CIF externally as source bytes. The DTO exposes
        # parsed fields needed to explain the expansion and conversion loss.
        metadata = {
            "adapter_version": "pymatgen-cif-workbench-v1",
            "frames": len(structures),
            "is_ordered": ordered,
            "partial_occupancy": partial,
            "species_occupancies": occupancy,
            "expanded_site_labels": [site.label for site in structure],
            "structure_model": structure.as_dict(),
            "cif_blocks": raw_blocks,
            "parser_warnings": [str(item.message) for item in captured],
            "symmetry_policy": "source_asymmetric_unit_expanded_without_primitive_reduction",
            "source_container_sha256": sha256(content).hexdigest(),
        }
        # SymmetrizedStructure includes SymmOp objects in its dictionary.
        # Preserve their scientific representation using pymatgen's standard
        # MSON encoder before returning the HTTP transport DTO.
        metadata = json.loads(json.dumps(metadata, cls=MontyEncoder, allow_nan=False))
        symbols = [site.specie.symbol if site.is_ordered else "X" for site in structure]
    except (ValueError, KeyError, TypeError, IndexError, UnicodeDecodeError) as exc:
        raise ScientificEditError("cif_structure_parse_failed") from exc
    blockers = ["cif_original_container_requires_explicit_candidate_conversion"]
    if not ordered:
        blockers.append("cif_disordered_or_partial_occupancy_requires_explicit_ordered_model")
    if len(structures) != 1:
        blockers.append("multiple_structure_frames_require_explicit_frame_selection")
    return structure_dto(
        engine=engine,
        path=path,
        content=content,
        format="cif",
        symbols=symbols,
        positions=structure.cart_coords.tolist(),
        cell=structure.lattice.matrix.tolist(),
        pbc=[True, True, True],
        metadata=metadata,
        blockers=blockers,
        capabilities=structure_capabilities(
            {},
            blockers=blockers,
            save_formats=("cif", "vasp", "extxyz", "xyz"),
            conversion_blockers=[
                item
                for item in blockers
                if item != "cif_original_container_requires_explicit_candidate_conversion"
            ],
        ),
    )
