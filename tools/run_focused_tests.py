from __future__ import annotations

import argparse
import os
import subprocess
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MANAGED_PYTHON = Path(r"B:\Chem_Compute\.venv-main\Scripts\python.exe")


def path_separator() -> str:
    return os.pathsep


def collect_package_src_paths(repo_root: Path) -> list[Path]:
    packages_dir = repo_root / "packages"
    if not packages_dir.exists():
        return []

    src_paths = [
        package / "src" for package in packages_dir.iterdir() if (package / "src").is_dir()
    ]
    return sorted(set(src_paths))


def _dedupe_paths(paths: Sequence[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for path in paths:
        if not path or path in seen:
            continue
        seen.add(path)
        result.append(path)
    return result


def build_test_environment(
    *,
    repo_root: Path,
    pytest_target: Path,
    base_env: Mapping[str, str] | None = None,
) -> dict[str, str]:
    env = dict(os.environ if base_env is None else base_env)
    existing_pythonpath = env.get("PYTHONPATH", "")
    entries = [str(pytest_target)]
    entries.extend(str(path) for path in collect_package_src_paths(repo_root))
    entries.extend(existing_pythonpath.split(path_separator()))
    env["PYTHONPATH"] = path_separator().join(_dedupe_paths(entries))
    return env


def compose_pytest_command(*, python_executable: Path, selectors: Sequence[str]) -> list[str]:
    pytest_args = list(selectors) if selectors else ["packages"]
    return [str(python_executable), "-m", "pytest", *pytest_args]


def default_python_executable() -> Path:
    configured = os.environ.get("CHEM_COMPUTE_TEST_PYTHON")
    if configured:
        return Path(configured)
    for candidate in (
        DEFAULT_MANAGED_PYTHON,
        Path.home() / "Python" / "environments" / "main-py312" / "bin" / "python",
    ):
        if candidate.exists():
            return candidate
    return Path(sys.executable)


def pytest_is_importable(python_executable: Path, env: Mapping[str, str]) -> bool:
    result = subprocess.run(
        [str(python_executable), "-c", "import pytest"],
        env=dict(env),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    return result.returncode == 0


def ensure_pytest(
    *,
    python_executable: Path,
    pytest_target: Path,
    env: Mapping[str, str],
    force: bool,
) -> int:
    if not force and pytest_is_importable(python_executable, env):
        return 0

    command = [
        str(python_executable),
        "-m",
        "pip",
        "install",
        "--target",
        str(pytest_target),
        "pytest>=8.0",
    ]
    print("pytest_install_command:")
    print("  " + " ".join(command))
    return run_command(command, dict(env))


def run_command(command: Sequence[str], env: Mapping[str, str]) -> int:
    result = subprocess.run(list(command), env=dict(env), check=False)
    return result.returncode


def print_plan(
    *,
    python_executable: Path,
    pytest_target: Path,
    env: Mapping[str, str],
    selectors: Sequence[str],
    command: Sequence[str],
    dry_run: bool,
) -> None:
    print("focused_test_plan:")
    print(f"  dry_run: {str(dry_run).lower()}")
    print(f"  python: {python_executable}")
    print(f"  pytest_target: {pytest_target}")
    print("  selectors:")
    for selector in selectors or ["packages"]:
        print(f"    - {selector}")
    print("  command:")
    print("    " + " ".join(command))
    print("  pythonpath:")
    for entry in env["PYTHONPATH"].split(path_separator()):
        print(f"    - {entry}")


def parse_args(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run focused pytest selectors with the Chem Compute local fallback path."
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="Print the plan without running pytest."
    )
    parser.add_argument(
        "--python",
        type=Path,
        default=default_python_executable(),
        help="Python executable used to run pytest.",
    )
    parser.add_argument(
        "--pytest-target",
        type=Path,
        default=ROOT / "work" / "pytest-target",
        help="Local target directory containing pytest fallback dependencies.",
    )
    parser.add_argument(
        "--ensure-pytest",
        action="store_true",
        help="Reinstall pytest into the fallback target even if it is already importable.",
    )
    parser.add_argument(
        "--no-install",
        action="store_true",
        help="Do not install missing pytest; run with the current environment only.",
    )
    parser.add_argument("pytest_args", nargs=argparse.REMAINDER)
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    selectors = list(args.pytest_args)
    env = build_test_environment(
        repo_root=ROOT, pytest_target=args.pytest_target, base_env=os.environ
    )
    command = compose_pytest_command(python_executable=args.python, selectors=selectors)

    print_plan(
        python_executable=args.python,
        pytest_target=args.pytest_target,
        env=env,
        selectors=selectors,
        command=command,
        dry_run=args.dry_run,
    )
    sys.stdout.flush()
    if args.dry_run:
        return 0

    if not args.no_install:
        install_code = ensure_pytest(
            python_executable=args.python,
            pytest_target=args.pytest_target,
            env=env,
            force=args.ensure_pytest,
        )
        if install_code != 0:
            print(f"exit_code: {install_code}")
            return install_code

    exit_code = run_command(command, env)
    print(f"exit_code: {exit_code}")
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
