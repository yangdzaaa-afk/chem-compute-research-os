from __future__ import annotations

import json
import sys
import tomllib
from pathlib import Path

import yaml


def check_file(path: Path) -> list[str]:
    suffix = path.suffix.lower()
    try:
        if suffix == ".json":
            with path.open("r", encoding="utf-8") as fh:
                json.load(fh)
        elif suffix == ".toml":
            with path.open("rb") as fh:
                tomllib.load(fh)
        elif suffix in {".yaml", ".yml"}:
            with path.open("r", encoding="utf-8") as fh:
                yaml.safe_load(fh)
    except Exception as exc:
        return [f"{path}: {exc}"]
    return []


def main(argv: list[str]) -> int:
    failures: list[str] = []
    for raw_path in argv:
        path = Path(raw_path)
        if path.exists():
            failures.extend(check_file(path))
    for failure in failures:
        print(failure)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
