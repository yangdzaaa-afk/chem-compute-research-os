from __future__ import annotations

import argparse
import importlib
import importlib.metadata
import json

_MODULE_BY_DISTRIBUTION = {
    "pillow": "PIL",
}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", action="append", default=[])
    arguments = parser.parse_args()
    versions: dict[str, str | None] = {}
    for package_name in sorted(set(arguments.package)):
        module_name = _MODULE_BY_DISTRIBUTION.get(package_name, package_name.replace("-", "_"))
        try:
            importlib.import_module(module_name)
            versions[package_name] = importlib.metadata.version(package_name)
        except (ImportError, ModuleNotFoundError, importlib.metadata.PackageNotFoundError):
            versions[package_name] = None
    print(
        json.dumps(
            {"versions": versions},
            ensure_ascii=True,
            separators=(",", ":"),
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
