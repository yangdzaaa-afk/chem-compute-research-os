import sys
from pathlib import Path

import pytest

from chem_compute_vasp import OVITO_RENDER_PROFILE, RawVaspRenderRequest, RenderIntegrityError
from chem_compute_vasp import structure_review_runtime as runtime


def test_audit_retains_virtualenv_and_rejects_another_env_with_same_base_python(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = tmp_path / "first-env" / "bin" / "python"
    second = tmp_path / "second-env" / "bin" / "python"
    first.parent.mkdir(parents=True)
    second.parent.mkdir(parents=True)
    base = Path(sys.executable).resolve()
    try:
        first.symlink_to(base)
        second.symlink_to(base)
    except OSError as error:
        pytest.skip(f"OS does not permit executable symlink fixtures: {error}")
    raw = tmp_path / "POSCAR"
    raw.write_text("synthetic interpreter audit input")
    request = RawVaspRenderRequest.create(
        raw_source=raw, output_directory=tmp_path / "output", profile=OVITO_RENDER_PROFILE
    )
    process_id = "a.ovito.raw-parse-tachyon-render"
    source_files = runtime.runtime_source_files_for_process(process_id)
    inputs = {"raw_input_sha256": request.raw_input_sha256}
    packages = {"ovito": "3.15.5"}
    monkeypatch.setattr(sys, "executable", str(first))
    manifest = runtime.build_runtime_process_manifest(
        request,
        process_id=process_id,
        chain_id="A",
        package_versions=packages,
        loaded_inputs=inputs,
        source_files=source_files,
    )
    assert Path(manifest["interpreter"]["path"]) == first
    probes = []
    monkeypatch.setattr(
        runtime, "_probe_package_versions", lambda path, _names: probes.append(path) or packages
    )
    arguments = dict(
        process_id=process_id,
        chain_id="A",
        required_packages=packages,
        loaded_inputs=inputs,
        source_files=source_files,
    )
    runtime.validate_runtime_process_manifest(
        manifest, request, expected_interpreter=first, **arguments
    )
    assert probes == [first]
    probes.clear()
    with pytest.raises(RenderIntegrityError, match="runtime_interpreter_mismatch"):
        runtime.validate_runtime_process_manifest(
            manifest, request, expected_interpreter=second, **arguments
        )
    assert probes == []
