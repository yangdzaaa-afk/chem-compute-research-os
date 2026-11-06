"""Standalone Python 3.6-compatible remote checkpoint integrity probe (no content export)."""

import hashlib
import json
import math
import os
import struct
import sys
from typing import Any


def inspect_file(path: str, name: str) -> "dict[str, Any]":
    if os.path.islink(path) or not os.path.isfile(path):
        raise ValueError("checkpoint_missing_or_symlink:" + name)
    before = os.stat(path)
    result: dict[str, Any] = {"bytes": before.st_size}
    with open(path, "rb") as stream:
        if name == "WAVECAR":
            record, spin, tag = struct.unpack("<3d", stream.read(24))
            if (
                any(not math.isfinite(v) or int(v) != v for v in (record, spin, tag))
                or record < 104
                or spin not in (1, 2)
                or tag not in (45200, 45210)
            ):
                raise ValueError("wavecar_header_unsupported")
            record, spin = int(record), int(spin)
            stream.seek(record)
            values = struct.unpack("<12d", stream.read(96))
            nk, nb, cutoff = values[:3]
            if (
                not all(math.isfinite(v) for v in values)
                or nk < 1
                or nb < 1
                or int(nk) != nk
                or int(nb) != nb
                or cutoff <= 0
            ):
                raise ValueError("wavecar_dimensions_invalid")
            if before.st_size < record * (2 + spin * int(nk) * (int(nb) + 1)):
                raise ValueError("wavecar_truncated")
            result.update(
                nkpts=int(nk), nbands=int(nb), encut_ev=cutoff, ispin=spin, cell=list(values[3:])
            )
        else:
            stream.seek(0)
            # Validate the POSCAR header and complete first charge-density grid.
            text = (line.decode("ascii") for line in stream)
            next(text)
            scale = float(next(text).split()[0])
            cell = [[float(v) for v in next(text).split()[:3]] for _ in range(3)]
            count_tokens = next(text).split()
            symbols: list[str] = []
            if not all(v.isdigit() for v in count_tokens):
                symbols = count_tokens
                count_tokens = next(text).split()
            counts = [int(v) for v in count_tokens]
            if not counts or min(counts) < 1 or scale <= 0:
                raise ValueError("chgcar_header_invalid")
            mode = next(text).strip().lower()
            if mode.startswith("s"):
                mode = next(text).strip().lower()
            if not mode.startswith(("d", "c", "k")):
                raise ValueError("chgcar_coordinates_invalid")
            for _ in range(sum(counts)):
                if not all(math.isfinite(float(v)) for v in next(text).split()[:3]):
                    raise ValueError("chgcar_coordinates_nonfinite")
            grid = next(line.split() for line in text if line.strip())
            if len(grid) != 3 or not all(v.isdigit() and int(v) > 0 for v in grid):
                raise ValueError("chgcar_grid_invalid")
            expected = int(grid[0]) * int(grid[1]) * int(grid[2])

            def consume_numbers(number: int) -> None:
                consumed = 0
                while consumed < number:
                    tokens = next(text).split()
                    if not all(math.isfinite(float(token)) for token in tokens):
                        raise ValueError("chgcar_density_nonfinite")
                    consumed += len(tokens)
                if consumed != number:
                    raise ValueError("chgcar_grid_invalid_length")

            grids, augmentation = 1, 0
            try:
                consume_numbers(expected)
                for line in text:
                    tokens = line.split()
                    if not tokens:
                        continue
                    if tokens[:2] == ["augmentation", "occupancies"] and len(tokens) == 4:
                        atom, number = int(tokens[2]), int(tokens[3])
                        if not 1 <= atom <= sum(counts) or number < 0:
                            raise ValueError("chgcar_augmentation_invalid")
                        consume_numbers(number)
                        augmentation += 1
                    elif tokens == grid:
                        consume_numbers(expected)
                        grids += 1
                    else:
                        raise ValueError("chgcar_unrecognized_trailing_content")
            except StopIteration as exc:
                raise ValueError("chgcar_grid_or_augmentation_truncated") from exc
            result.update(
                atom_counts=counts,
                symbols=symbols,
                cell=[v * scale for row in cell for v in row],
                grid=[int(v) for v in grid],
                density_grids=grids,
                augmentation_blocks=augmentation,
            )
        stream.seek(0)
        digest = hashlib.sha256()
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    after = os.stat(path)
    if (before.st_size, before.st_mtime, before.st_ino) != (
        after.st_size,
        after.st_mtime,
        after.st_ino,
    ):
        raise ValueError("checkpoint_changed_during_inspection")
    result["sha256"] = digest.hexdigest()
    return result


def inspect_directory(directory: str, names: "list[str]") -> "dict[str, dict[str, Any]]":
    result = {name: inspect_file(os.path.join(directory, name), name) for name in names}
    # Effective dimensions are authoritative, including automatic NBANDS padding.
    import re

    dimensions: dict[str, int] = {}
    with open(os.path.join(directory, "OUTCAR"), errors="replace") as stream:
        for line in stream:
            for key in ("NKPTS", "NBANDS"):
                match = re.search(key + r"\s*=\s*(\d+)", line)
                if match:
                    dimensions[key.lower()] = int(match.group(1))
    if "WAVECAR" in result and any(
        result["WAVECAR"][key] != dimensions.get(key) for key in ("nkpts", "nbands")
    ):
        raise ValueError("wavecar_outcar_dimensions_mismatch")
    return result


if __name__ == "__main__":
    print(json.dumps(inspect_directory(sys.argv[1], sys.argv[2:])))
