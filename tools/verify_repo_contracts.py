from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

REQUIRED_FILES = [
    'AGENTS.md',
    'README.md',
    'pyproject.toml',
    'docs/00_PROJECT_CHARTER.md',
    'docs/01_TARGET_ARCHITECTURE.md',
    'docs/02_ARCHITECTURE_INVARIANTS.md',
    'docs/03_CODEX_EXECUTION_PROTOCOL.md',
    'docs/04_PACKAGE_BOUNDARIES.md',
    'docs/06_ENGINE_PLUGIN_CONTRACT.md',
    'docs/09_DATA_PLATFORM_CONTRACT.md',
    'docs/14_REAL_COMPUTE_AUTHORIZATION.md',
    'docs/22_LEGACY_TOOL_REUSE_POLICY.md',
    'docs/23_OPEN_SOURCE_REUSE_POLICY.md',
    'docs/execution/TASK_LOG.md',
    'docs/execution/PR_LEDGER.md',
    'docs/execution/TEST_EVIDENCE.md',
    'docs/execution/COMPONENT_REGISTRY.md',
    'docs/execution/LEGACY_REUSE_LEDGER.md',
    'docs/execution/OSS_REUSE_LEDGER.md',
    'docs/execution/INTERFACE_REGISTRY.md',
    'schemas/plugin_manifest.schema.json',
    'schemas/gate_result.schema.json',
    'schemas/compute_authorization.schema.json',
]

PACKAGES = [
    'chem_compute_core',
    'chem_compute_cli',
    'chem_compute_vasp',
    'chem_compute_gaussian',
    'chem_compute_md',
    'chem_compute_ml',
    'chem_compute_campaign',
    'chem_compute_knowledge',
    'chem_compute_lit',
    'chem_compute_ops',
]

FORBIDDEN_IMPORT_SNIPPETS = [
    'import scripts',
    'from scripts',
    'import automation',
    'from automation',
    'import gaussian_automation',
    'from gaussian_automation',
    'import cas_md_automation',
    'from cas_md_automation',
    'import vasp_calculDFT',
    'from vasp_calculDFT',
]


def fail(message: str) -> None:
    print(f'[FAIL] {message}')
    raise SystemExit(1)


def check_required_files() -> None:
    missing = [path for path in REQUIRED_FILES if not (ROOT / path).exists()]
    if missing:
        fail('Missing required files: ' + ', '.join(missing))


def check_packages() -> None:
    for package in PACKAGES:
        base = ROOT / 'packages' / package
        for rel in ['AGENTS.md', 'pyproject.toml', f'src/{package}/__init__.py']:
            if not (base / rel).exists():
                fail(f'Missing {package}/{rel}')


def check_json_schemas() -> None:
    for schema in (ROOT / 'schemas').glob('*.schema.json'):
        with schema.open('r', encoding='utf-8') as fh:
            data = json.load(fh)
        if '$schema' not in data or 'title' not in data:
            fail(f'Invalid schema metadata: {schema}')


def check_forbidden_imports() -> None:
    for pyfile in (ROOT / 'packages').rglob('*.py'):
        text = pyfile.read_text(encoding='utf-8')
        for snippet in FORBIDDEN_IMPORT_SNIPPETS:
            if snippet in text:
                fail(f'Forbidden legacy import in {pyfile}: {snippet}')


def main() -> int:
    check_required_files()
    check_packages()
    check_json_schemas()
    check_forbidden_imports()
    print('[OK] repository contracts verified')
    return 0


if __name__ == '__main__':
    sys.exit(main())
