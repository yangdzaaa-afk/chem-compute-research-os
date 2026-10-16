"""Create an independent MCP source snapshot on Windows, macOS or Linux."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import tomllib
from pathlib import Path

SOURCE_ROOT = Path(__file__).resolve().parents[2]
LAUNCHER = """from pathlib import Path
import os
import runpy
import sys

root = Path(__file__).resolve().parent
os.environ["CHEM_COMPUTE_INSTALL_ROOT"] = str(root)
os.environ["CHEM_COMPUTE_REPO_ROOT"] = str(root)
sys.path[:0] = [str(root / "tools" / "mcp"), str(root)] + [str(p) for p in sorted((root / "packages").glob("*/src"))]
runpy.run_path(str(root / "tools" / "mcp" / "chem_mcp_server.py"), run_name="__main__")
"""


def install(install_root: Path) -> Path:
    root = install_root.expanduser().absolute()
    if root.is_symlink() or root.exists():
        raise ValueError("install_root_must_be_new: existing installations are never overwritten")
    root = root.resolve()
    if root.is_relative_to(SOURCE_ROOT) or SOURCE_ROOT.is_relative_to(root):
        raise ValueError("install_root_must_be_outside_source_repository")
    if Path(sys.executable).absolute().is_relative_to(SOURCE_ROOT):
        raise ValueError(
            "installer_python_must_be_outside_source_repository: use an independent virtual environment"
        )
    root.mkdir(parents=True)
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc", ".*", "*.egg-info")
    requirements = {"mcp>=1.28.0", "PyYAML>=6.0", "jsonschema>=4.23"}
    for package in sorted((SOURCE_ROOT / "packages").iterdir()):
        if not (package / "src").is_dir():
            continue
        destination = root / "packages" / package.name
        shutil.copytree(package / "src", destination / "src", ignore=ignore)
        metadata = tomllib.loads((package / "pyproject.toml").read_text(encoding="utf-8"))
        requirements.update(
            item
            for item in metadata["project"].get("dependencies", [])
            if not item.startswith("chem-compute-")
        )
    shutil.copytree(SOURCE_ROOT / "tools" / "mcp", root / "tools" / "mcp", ignore=ignore)
    shutil.copy2(SOURCE_ROOT / "tools" / "design_kb.py", root / "tools" / "design_kb.py")
    for directory in ("schemas", "fixtures", "prompts"):
        if (SOURCE_ROOT / directory).is_dir():
            shutil.copytree(SOURCE_ROOT / directory, root / directory, ignore=ignore)
    (root / "launch.py").write_text(LAUNCHER, encoding="utf-8")
    (root / "requirements.txt").write_text("\n".join(sorted(requirements)) + "\n", encoding="utf-8")
    # This fragment belongs to the destination computer and never changes the global config.
    config = {
        "mcpServers": {
            "chem-compute": {
                "command": sys.executable,
                "args": [str(root / "launch.py"), "--server", "compute"],
            }
        }
    }
    (root / "mcp-config.json").write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    return root


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--install-root", required=True, type=Path)
    arguments = parser.parse_args()
    root = install(arguments.install_root)
    print(
        json.dumps(
            {
                "install_root": str(root),
                "config_fragment": str(root / "mcp-config.json"),
                "requirements": str(root / "requirements.txt"),
                "global_config_changed": False,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
