from __future__ import annotations

from importlib.machinery import SourceFileLoader
from pathlib import Path
from types import ModuleType
from typing import Any, cast

import pytest

ROOT = Path(__file__).resolve().parents[3]


def load_verifier() -> Any:
    script_path = ROOT / "tools" / "verify_repo_contracts.py"
    loader = SourceFileLoader("verify_repo_contracts_for_tests", str(script_path))
    module = ModuleType(loader.name)
    module.__file__ = str(script_path)
    loader.exec_module(module)
    return cast(Any, module)


def write_source(root: Path, package: str, text: str) -> None:
    source_path = root / "packages" / package / "src" / package / "module.py"
    source_path.parent.mkdir(parents=True, exist_ok=True)
    source_path.write_text(text, encoding="utf-8")


def write_pyproject(root: Path, package: str, text: str) -> None:
    pyproject = root / "packages" / package / "pyproject.toml"
    pyproject.parent.mkdir(parents=True, exist_ok=True)
    pyproject.write_text(text, encoding="utf-8")


def test_import_boundary_allows_engine_to_import_core(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    verifier = load_verifier()
    monkeypatch.setattr(verifier, "ROOT", tmp_path)
    monkeypatch.setattr(verifier, "PACKAGES", ["chem_compute_core", "chem_compute_vasp"])
    write_source(
        tmp_path, "chem_compute_vasp", "from chem_compute_core.contracts import EngineFamily\n"
    )

    verifier.check_production_import_boundaries()


def test_macos_metadata_sidecars_are_not_python_sources(tmp_path: Path, monkeypatch) -> None:
    verifier = load_verifier()
    monkeypatch.setattr(verifier, "ROOT", tmp_path)
    monkeypatch.setattr(verifier, "PACKAGES", ["chem_compute_core"])
    write_source(tmp_path, "chem_compute_core", "import json\n")
    (tmp_path / "packages/chem_compute_core/src/chem_compute_core/._module.py").write_bytes(
        b"\x00\x05\x16\x07\xff"
    )
    verifier.check_forbidden_imports()
    verifier.check_production_import_boundaries()


def test_import_boundary_rejects_engine_to_engine_import(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    verifier = load_verifier()
    monkeypatch.setattr(
        verifier,
        "PACKAGES",
        ["chem_compute_core", "chem_compute_vasp", "chem_compute_gaussian"],
    )
    monkeypatch.setattr(verifier, "ROOT", tmp_path)
    write_source(tmp_path, "chem_compute_vasp", "import chem_compute_gaussian\n")

    with pytest.raises(SystemExit):
        verifier.check_production_import_boundaries()


def test_dependency_boundary_rejects_engine_dependency_on_engine(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    verifier = load_verifier()
    monkeypatch.setattr(
        verifier,
        "PACKAGES",
        ["chem_compute_core", "chem_compute_vasp", "chem_compute_gaussian"],
    )
    monkeypatch.setattr(verifier, "ROOT", tmp_path)
    write_pyproject(
        tmp_path,
        "chem_compute_vasp",
        '[project]\ndependencies = ["chem-compute-core", "chem-compute-gaussian"]\n',
    )
    write_pyproject(tmp_path, "chem_compute_core", "[project]\ndependencies = []\n")
    write_pyproject(tmp_path, "chem_compute_gaussian", "[project]\ndependencies = []\n")

    with pytest.raises(SystemExit):
        verifier.check_package_dependency_boundaries()


def test_only_cli_package_may_define_public_scripts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    verifier = load_verifier()
    monkeypatch.setattr(verifier, "PACKAGES", ["chem_compute_cli", "chem_compute_vasp"])
    monkeypatch.setattr(verifier, "ROOT", tmp_path)
    write_pyproject(
        tmp_path,
        "chem_compute_cli",
        '[project]\ndependencies = []\n[project.scripts]\nchem-compute = "chem_compute_cli.main:app"\n',
    )
    write_pyproject(
        tmp_path,
        "chem_compute_vasp",
        '[project]\ndependencies = []\n[project.scripts]\nvasp-run = "chem_compute_vasp.main:app"\n',
    )

    with pytest.raises(SystemExit):
        verifier.check_cli_entrypoints()


def test_governance_contract_registration_is_verified() -> None:
    verifier = load_verifier()

    verifier.check_governance_contract_registration()


def test_provider_contract_registration_is_verified() -> None:
    verifier = load_verifier()

    verifier.check_provider_contract_registration()
