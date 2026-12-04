"""The universal workspace lock must cover exactly the declared Python support."""

import tomllib
from pathlib import Path

import pytest
from packaging.specifiers import SpecifierSet

ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.parametrize("version", ["3.11.0", "3.12.0", "3.12.99", "3.13.0", "3.15.0"])
def test_workspace_packages_and_lock_share_python_support(version):
    root = tomllib.loads((ROOT / "pyproject.toml").read_text())
    declared = root["project"]["requires-python"]
    supported = version in SpecifierSet(declared)
    assert supported is version.startswith("3.12.")
    for path in sorted((ROOT / "packages").glob("*/pyproject.toml")):
        package = tomllib.loads(path.read_text())
        assert package["project"]["requires-python"] == declared, path
    lock = tomllib.loads((ROOT / "uv.lock").read_text())
    assert (version in SpecifierSet(lock["requires-python"])) is supported
