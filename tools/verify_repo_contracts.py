from __future__ import annotations

import ast
import importlib.util
import json
import re
import sys
import tomllib
from pathlib import Path


def _load_powershell_checker():
    checker_path = Path(__file__).resolve().with_name("check_powershell_safety.py")
    spec = importlib.util.spec_from_file_location(
        "chem_compute_check_powershell_safety",
        checker_path,
    )
    if spec is None or spec.loader is None:
        raise ImportError(f"unable to load PowerShell checker: {checker_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.check_file


check_powershell_file = _load_powershell_checker()

ROOT = Path(__file__).resolve().parents[1]

REQUIRED_FILES = [
    "AGENTS.md",
    "README.md",
    "pyproject.toml",
    "docs/00_PROJECT_CHARTER.md",
    "docs/01_TARGET_ARCHITECTURE.md",
    "docs/02_ARCHITECTURE_INVARIANTS.md",
    "docs/03_CODEX_EXECUTION_PROTOCOL.md",
    "docs/ARCHITECTURE_MAP.md",
    "docs/04_PACKAGE_BOUNDARIES.md",
    "docs/06_ENGINE_PLUGIN_CONTRACT.md",
    "docs/09_DATA_PLATFORM_CONTRACT.md",
    "docs/14_REAL_COMPUTE_AUTHORIZATION.md",
    "docs/22_LEGACY_TOOL_REUSE_POLICY.md",
    "docs/23_OPEN_SOURCE_REUSE_POLICY.md",
    "docs/execution/TASK_LOG.md",
    "docs/execution/PR_LEDGER.md",
    "docs/execution/TEST_EVIDENCE.md",
    "docs/execution/COMPONENT_REGISTRY.md",
    "docs/execution/CAPABILITY_REGISTRY.md",
    "docs/execution/SOURCE_REGISTRY.md",
    "docs/execution/TASK_REGISTRY.md",
    "docs/execution/LEGACY_REUSE_LEDGER.md",
    "docs/execution/OSS_REUSE_LEDGER.md",
    "docs/execution/INTERFACE_REGISTRY.md",
    "docs/adr/ADR-0014-route-based-execution-doc-system.md",
    "docs/adr/ADR-0015-capability-gated-task-admission.md",
    "docs/templates/CAPABILITY_RECORD.md",
    "docs/templates/TASK_READINESS_REPORT.md",
    "schemas/plugin_manifest.schema.json",
    "schemas/gate_result.schema.json",
    "schemas/compute_authorization.schema.json",
    "schemas/evidence_ledger.schema.json",
    "schemas/claim_release_policy.schema.json",
    "schemas/claim_release_decision.schema.json",
    "schemas/scientific_rule_kernel.schema.json",
    "schemas/reference_state.schema.json",
    "schemas/repair_attempt.schema.json",
    "schemas/source_registry.schema.json",
    "schemas/secret_ref.schema.json",
]

PACKAGES = [
    "chem_compute_core",
    "chem_compute_cli",
    "chem_compute_vasp",
    "chem_compute_gaussian",
    "chem_compute_md",
    "chem_compute_ml",
    "chem_compute_campaign",
    "chem_compute_knowledge",
    "chem_compute_lit",
    "chem_compute_ops",
]

FORBIDDEN_IMPORT_SNIPPETS = [
    "import scripts",
    "from scripts",
    "import automation",
    "from automation",
    "import gaussian_automation",
    "from gaussian_automation",
    "import cas_md_automation",
    "from cas_md_automation",
    "import vasp_calculDFT",
    "from vasp_calculDFT",
]

LEGACY_IMPORT_ROOTS = {
    "automation",
    "cas_md_automation",
    "gaussian_automation",
    "machine_learning",
    "scripts",
    "vasp_calculDFT",
}

FORBIDDEN_PRODUCTION_IMPORT_ROOTS = {
    "deploy",
    "docs",
    "examples",
    "notebooks",
    "scratch",
    "tests",
    "tools",
}

ALLOWED_PROJECT_IMPORTS = {
    "chem_compute_core": set(),
    "chem_compute_cli": {"chem_compute_campaign", "chem_compute_core", "chem_compute_ops"},
    "chem_compute_vasp": {"chem_compute_core"},
    "chem_compute_gaussian": {"chem_compute_core"},
    "chem_compute_md": {"chem_compute_core"},
    "chem_compute_ml": {"chem_compute_core"},
    "chem_compute_campaign": {
        "chem_compute_core",
        "chem_compute_gaussian",
        "chem_compute_knowledge",
        "chem_compute_lit",
        "chem_compute_md",
        "chem_compute_ml",
        "chem_compute_vasp",
    },
    "chem_compute_knowledge": {"chem_compute_core"},
    "chem_compute_lit": {"chem_compute_core", "chem_compute_knowledge"},
    "chem_compute_ops": {"chem_compute_core"},
}


def system_completion_queue_progress_error(queue: dict[str, object]) -> str | None:
    tasks = queue.get("tasks")
    if not isinstance(tasks, list):
        return "Agent system completion queue tasks must be a list"

    listed_available = queue.get("available_task_ids")
    if not isinstance(listed_available, list):
        return "Agent system completion queue available_task_ids must be a list"

    actual_available: set[str] = set()
    non_terminal: list[str] = []
    for task in tasks:
        if not isinstance(task, dict):
            return "Agent system completion queue task must be an object"
        task_id = str(task.get("task_id", ""))
        status = str(task.get("status", ""))
        if status == "available":
            actual_available.add(task_id)
        elif status not in {"completed", "blocked"}:
            non_terminal.append(task_id or "<missing task_id>")

    if set(map(str, listed_available)) != actual_available:
        return "Agent system completion queue available_task_ids does not match task statuses"
    if actual_available:
        return None
    if non_terminal:
        return (
            "Agent system completion queue has no available task and non-terminal tasks: "
            + ", ".join(sorted(non_terminal))
        )
    return None


def production_gap_open_ids(ledger_text: str) -> set[str]:
    open_gap_ids: set[str] = set()
    for line in ledger_text.splitlines():
        if not line.startswith("| GAP-"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) < 7:
            continue
        gap_id = cells[0]
        status = cells[6].lower()
        if status.startswith("open"):
            open_gap_ids.add(gap_id)
    return open_gap_ids


def production_promotion_queue_error(
    queue: dict[str, object], open_gap_ids: set[str]
) -> str | None:
    if queue.get("claim_unit") != "PROM-T####":
        return "Agent production promotion queue must use PROM-T#### claim units"
    if queue.get("queue_kind") != "open_gap_production_promotion_queue":
        return "Agent production promotion queue kind is invalid"

    packages = queue.get("packages")
    if not isinstance(packages, list):
        return "Agent production promotion queue packages must be a list"
    tasks = queue.get("tasks")
    if not isinstance(tasks, list):
        return "Agent production promotion queue tasks must be a list"
    listed_available = queue.get("available_task_ids")
    if not isinstance(listed_available, list):
        return "Agent production promotion queue available_task_ids must be a list"
    listed_blocked = queue.get("blocked_task_ids")
    if not isinstance(listed_blocked, list):
        return "Agent production promotion queue blocked_task_ids must be a list"

    if queue.get("package_count") != len(packages):
        return "Agent production promotion queue package_count does not match packages length"
    if queue.get("task_count") != len(tasks):
        return "Agent production promotion queue task_count does not match tasks length"

    queue_open_gap_ids = {str(gap_id) for gap_id in queue.get("open_gap_ids", [])}
    if queue_open_gap_ids != open_gap_ids:
        return (
            "Agent production promotion queue open_gap_ids do not match ledger open gaps: "
            f"queue={sorted(queue_open_gap_ids)} ledger={sorted(open_gap_ids)}"
        )

    task_gap_ids: set[str] = set()
    actual_available: set[str] = set()
    actual_blocked: set[str] = set()
    has_pending = False
    for task in tasks:
        if not isinstance(task, dict):
            return "Agent production promotion queue task must be an object"
        task_id = str(task.get("task_id", ""))
        status = str(task.get("status", ""))
        if not task_id.startswith("PROM-T"):
            return f"Agent production promotion task id must start with PROM-T: {task_id}"
        if status == "available":
            actual_available.add(task_id)
        elif status == "blocked":
            actual_blocked.add(task_id)
        elif status == "pending":
            has_pending = True
        elif status != "completed":
            return f"Agent production promotion task has invalid status {status}: {task_id}"
        for gap_id in task.get("source_gap_ids", []):
            task_gap_ids.add(str(gap_id))

    if set(map(str, listed_available)) != actual_available:
        return "Agent production promotion queue available_task_ids does not match task statuses"
    if set(map(str, listed_blocked)) != actual_blocked:
        return "Agent production promotion queue blocked_task_ids does not match task statuses"
    if not actual_available and has_pending:
        return "Agent production promotion queue has pending tasks but no available task"
    missing_task_gap_ids = open_gap_ids - task_gap_ids
    if missing_task_gap_ids:
        return (
            "Agent production promotion queue tasks do not cover open production gaps: "
            + ", ".join(sorted(missing_task_gap_ids))
        )
    return None


PROJECT_SCRIPT_ALLOWLIST = {
    "chem_compute_cli": {"chem-compute"},
}

REQUIRED_GOVERNANCE_CONTRACTS = {
    "EvidenceLedger": "schemas/evidence_ledger.schema.json",
    "ClaimReleasePolicy": "schemas/claim_release_policy.schema.json",
    "ClaimReleaseDecision": "schemas/claim_release_decision.schema.json",
    "ScientificRuleKernel": "schemas/scientific_rule_kernel.schema.json",
    "ReferenceState": "schemas/reference_state.schema.json",
    "RepairAttempt": "schemas/repair_attempt.schema.json",
}

REQUIRED_PROVIDER_CONTRACTS = {
    "SecretRef": "schemas/secret_ref.schema.json",
    "ProviderCapability": "schemas/source_registry.schema.json",
    "SourceProvider": "schemas/source_registry.schema.json",
    "SourceRegistry": "schemas/source_registry.schema.json",
}

REQUIRED_PROVIDER_ENV_VARS = {
    "CHEM_COMPUTE_CROSSREF_MAILTO",
    "CHEM_COMPUTE_OPENALEX_API_KEY",
    "CHEM_COMPUTE_SEMANTIC_SCHOLAR_API_KEY",
    "CHEM_COMPUTE_MATERIALS_PROJECT_API_KEY",
}


def fail(message: str) -> None:
    print(f"[FAIL] {message}")
    raise SystemExit(1)


def check_required_files() -> None:
    missing = [path for path in REQUIRED_FILES if not (ROOT / path).exists()]
    if missing:
        fail("Missing required files: " + ", ".join(missing))


def check_packages() -> None:
    for package in PACKAGES:
        base = ROOT / "packages" / package
        for rel in ["AGENTS.md", "pyproject.toml", f"src/{package}/__init__.py"]:
            if not (base / rel).exists():
                fail(f"Missing {package}/{rel}")


def check_json_schemas() -> None:
    for schema in (ROOT / "schemas").glob("*.schema.json"):
        with schema.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
        if "$schema" not in data or "title" not in data:
            fail(f"Invalid schema metadata: {schema}")


def check_forbidden_imports() -> None:
    for pyfile in (ROOT / "packages").rglob("*.py"):
        if pyfile.name.startswith("._"):
            continue
        text = pyfile.read_text(encoding="utf-8")
        for snippet in FORBIDDEN_IMPORT_SNIPPETS:
            if snippet in text:
                fail(f"Forbidden legacy import in {pyfile}: {snippet}")


def extract_import_roots(pyfile: Path) -> set[str]:
    try:
        tree = ast.parse(pyfile.read_text(encoding="utf-8"), filename=str(pyfile))
    except SyntaxError as exc:
        fail(f"Syntax error while checking imports in {pyfile}: {exc}")

    imports: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.update(alias.name.split(".", 1)[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            imports.add(node.module.split(".", 1)[0])
    return imports


def check_production_import_boundaries() -> None:
    project_packages = set(PACKAGES)
    for package in PACKAGES:
        package_src = ROOT / "packages" / package / "src" / package
        allowed_project_imports = ALLOWED_PROJECT_IMPORTS[package] | {package}
        for pyfile in package_src.rglob("*.py"):
            if pyfile.name.startswith("._"):
                continue
            for import_root in extract_import_roots(pyfile):
                if import_root in LEGACY_IMPORT_ROOTS:
                    fail(f"Forbidden legacy import in {pyfile}: {import_root}")
                if import_root in FORBIDDEN_PRODUCTION_IMPORT_ROOTS:
                    fail(f"Forbidden production import in {pyfile}: {import_root}")
                if import_root in project_packages and import_root not in allowed_project_imports:
                    fail(f"Forbidden project import in {pyfile}: {package} -> {import_root}")


def parse_project_dependency(specifier: str) -> str | None:
    package_name = re.split(r"[\s<>=!~;\[]", specifier, maxsplit=1)[0].strip().lower()
    if package_name.startswith("chem-compute-"):
        return package_name.replace("-", "_")
    return None


def check_package_dependency_boundaries() -> None:
    project_packages = set(PACKAGES)
    for package in PACKAGES:
        pyproject = ROOT / "packages" / package / "pyproject.toml"
        with pyproject.open("rb") as fh:
            data = tomllib.load(fh)
        dependencies = data.get("project", {}).get("dependencies", [])
        allowed_project_dependencies = ALLOWED_PROJECT_IMPORTS[package] | {package}
        for dependency in dependencies:
            dependency_package = parse_project_dependency(dependency)
            if (
                dependency_package in project_packages
                and dependency_package not in allowed_project_dependencies
            ):
                fail(
                    "Forbidden project dependency in "
                    f"{pyproject}: {package} -> {dependency_package}"
                )


def check_cli_entrypoints() -> None:
    for package in PACKAGES:
        pyproject = ROOT / "packages" / package / "pyproject.toml"
        with pyproject.open("rb") as fh:
            data = tomllib.load(fh)
        scripts = set(data.get("project", {}).get("scripts", {}))
        allowed_scripts = PROJECT_SCRIPT_ALLOWLIST.get(package, set())
        if scripts - allowed_scripts:
            fail(f"Forbidden public CLI script in {pyproject}: {', '.join(sorted(scripts))}")


def check_governance_contract_registration() -> None:
    contracts_path = (
        ROOT / "packages" / "chem_compute_core" / "src" / "chem_compute_core" / "contracts.py"
    )
    contracts_tree = ast.parse(contracts_path.read_text(encoding="utf-8"))
    class_names = {node.name for node in ast.walk(contracts_tree) if isinstance(node, ast.ClassDef)}
    interface_registry = (ROOT / "docs" / "execution" / "INTERFACE_REGISTRY.md").read_text(
        encoding="utf-8"
    )
    component_registry = (ROOT / "docs" / "execution" / "COMPONENT_REGISTRY.md").read_text(
        encoding="utf-8"
    )

    for contract_name, schema_path in REQUIRED_GOVERNANCE_CONTRACTS.items():
        if contract_name not in class_names:
            fail(f"Missing governance contract class: {contract_name}")
        if not (ROOT / schema_path).exists():
            fail(f"Missing governance contract schema for {contract_name}: {schema_path}")
        if contract_name not in interface_registry:
            fail(f"Governance contract not registered in INTERFACE_REGISTRY: {contract_name}")

    for component_name in [
        "Evidence ledger",
        "Claim release policy",
        "Scientific rule kernel",
        "Reference state",
        "Self-repair governance",
    ]:
        if component_name not in component_registry:
            fail(f"Governance component not registered in COMPONENT_REGISTRY: {component_name}")


def check_provider_contract_registration() -> None:
    contracts_path = (
        ROOT / "packages" / "chem_compute_core" / "src" / "chem_compute_core" / "contracts.py"
    )
    contracts_tree = ast.parse(contracts_path.read_text(encoding="utf-8"))
    class_names = {node.name for node in ast.walk(contracts_tree) if isinstance(node, ast.ClassDef)}
    interface_registry = (ROOT / "docs" / "execution" / "INTERFACE_REGISTRY.md").read_text(
        encoding="utf-8"
    )
    component_registry = (ROOT / "docs" / "execution" / "COMPONENT_REGISTRY.md").read_text(
        encoding="utf-8"
    )
    source_registry = (ROOT / "docs" / "execution" / "SOURCE_REGISTRY.md").read_text(
        encoding="utf-8"
    )
    env_example = (ROOT / ".env.example").read_text(encoding="utf-8")

    for contract_name, schema_path in REQUIRED_PROVIDER_CONTRACTS.items():
        if contract_name not in class_names:
            fail(f"Missing provider contract class: {contract_name}")
        if not (ROOT / schema_path).exists():
            fail(f"Missing provider contract schema for {contract_name}: {schema_path}")
        if contract_name not in interface_registry:
            fail(f"Provider contract not registered in INTERFACE_REGISTRY: {contract_name}")

    for component_name in ["Source provider registry", "Secret references"]:
        if component_name not in component_registry:
            fail(f"Provider component not registered in COMPONENT_REGISTRY: {component_name}")

    for provider_id in [
        "provider.crossref",
        "provider.openalex",
        "provider.semantic-scholar",
        "provider.materials-project",
    ]:
        if provider_id not in source_registry:
            fail(f"Required candidate provider missing from SOURCE_REGISTRY: {provider_id}")

    for env_var in REQUIRED_PROVIDER_ENV_VARS:
        if env_var not in source_registry:
            fail(f"Required provider env var missing from SOURCE_REGISTRY: {env_var}")
        if f"{env_var}=" not in env_example:
            fail(f"Required provider env var missing from .env.example: {env_var}")


def check_execution_routing_contracts() -> None:
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    architecture_map = (ROOT / "docs" / "ARCHITECTURE_MAP.md").read_text(encoding="utf-8")
    task_registry = (ROOT / "docs" / "execution" / "TASK_REGISTRY.md").read_text(encoding="utf-8")
    execution_protocol = (ROOT / "docs" / "03_CODEX_EXECUTION_PROTOCOL.md").read_text(
        encoding="utf-8"
    )
    task_template = (ROOT / "docs" / "templates" / "CODEX_TASK.md").read_text(encoding="utf-8")
    pr_template = (ROOT / "docs" / "templates" / "CODEX_PR_REPORT.md").read_text(encoding="utf-8")
    adr_index = (ROOT / "docs" / "execution" / "ADR_INDEX.md").read_text(encoding="utf-8")

    for marker in [
        "## Reading Flow",
        "## Task Routes",
        "## Ownership Boundaries",
        "docs/execution/TASK_REGISTRY.md",
    ]:
        if marker not in architecture_map:
            fail(f"Execution route missing from ARCHITECTURE_MAP: {marker}")

    for marker in [
        "## Task Status Model",
        "## Implementation Phases",
        "## Active Queue",
        "## Required Reading Packs",
        "Completion standard:",
        "Risk gate:",
        "AGENT_TASK_QUEUE",
    ]:
        if marker not in task_registry:
            fail(f"Execution registry section missing from TASK_REGISTRY: {marker}")

    for rel in [
        "tools/agent_task_queue.py",
        "docs/execution/AGENT_TASK_QUEUE.md",
        "docs/execution/AGENT_TASK_QUEUE.json",
        "docs/execution/AGENT_FULL_IMPLEMENTATION_TASKS.md",
        "docs/execution/AGENT_FULL_IMPLEMENTATION_TASKS.json",
        "docs/execution/AGENT_EXECUTION_BATCHES.md",
        "docs/execution/AGENT_EXECUTION_BATCHES.json",
        "docs/execution/AGENT_EXECUTION_PLAN.md",
        "docs/execution/AGENT_EXECUTION_PLAN.json",
        "docs/execution/AGENT_SYSTEM_COMPLETION_PLAN.md",
        "docs/execution/AGENT_SYSTEM_COMPLETION_PLAN.json",
        "docs/execution/AGENT_SYSTEM_COMPLETION_QUEUE.md",
        "docs/execution/AGENT_SYSTEM_COMPLETION_QUEUE.json",
        "docs/execution/AGENT_PRODUCTION_PROMOTION_QUEUE.md",
        "docs/execution/AGENT_PRODUCTION_PROMOTION_QUEUE.json",
        "docs/execution/PRODUCTION_GAP_LEDGER.md",
        "tools/acceptance_selectors.py",
        "tools/system_completion_plan.py",
    ]:
        if not (ROOT / rel).exists():
            fail(f"Batch-first agent task queue artifact missing: {rel}")

    for source_name, text in [
        ("AGENTS.md", agents),
        ("docs/03_CODEX_EXECUTION_PROTOCOL.md", execution_protocol),
        (
            "docs/execution/README.md",
            (ROOT / "docs" / "execution" / "README.md").read_text(encoding="utf-8"),
        ),
    ]:
        if "AGENT_SYSTEM_COMPLETION_PLAN" not in text:
            fail(f"Agent system completion entry point missing from {source_name}")
        if "AGENT_SYSTEM_COMPLETION_QUEUE" not in text:
            fail(f"Agent system completion queue missing from {source_name}")
        if "AGENT_PRODUCTION_PROMOTION_QUEUE" not in text:
            fail(f"Agent production promotion queue missing from {source_name}")
        if "AGENT_EXECUTION_PLAN" not in text:
            fail(f"Agent design coverage index missing from {source_name}")

    production_gap_ledger = (ROOT / "docs" / "execution" / "PRODUCTION_GAP_LEDGER.md").read_text(
        encoding="utf-8"
    )
    for marker in [
        "Production Gap Ledger",
        "Current maturity",
        "Missing production behavior",
        "Next SYS task",
        "PLAN-B001",
        "PLAN-B016",
        "SYS-T0086",
        "AGENT_PRODUCTION_PROMOTION_QUEUE",
        "PROM-T0052",
    ]:
        if marker not in production_gap_ledger:
            fail(f"Production gap ledger missing false-completion marker: {marker}")
    if "Production readiness must be traced through" not in (
        ROOT / "docs" / "execution" / "README.md"
    ).read_text(encoding="utf-8"):
        fail("Execution README must preserve the PLAN-B false-completion guard")

    plan = json.loads(
        (ROOT / "docs" / "execution" / "AGENT_EXECUTION_PLAN.json").read_text(encoding="utf-8")
    )
    coverage = plan.get("coverage", {})
    for field in [
        "missing_document_task_count",
        "missing_section_task_count",
        "duplicate_document_task_count",
        "duplicate_section_task_count",
    ]:
        if coverage.get(field) != 0:
            fail(f"Agent execution plan coverage is not closed: {field}={coverage.get(field)}")
    if coverage.get("assigned_document_task_count") != plan.get("design_document_task_count"):
        fail("Agent execution plan does not assign every design document")
    if coverage.get("assigned_section_task_count") != plan.get("design_section_task_count"):
        fail("Agent execution plan does not assign every design section")
    for batch in plan.get("batches", []):
        for field in [
            "batch_id",
            "depends_on",
            "source_document_tasks",
            "source_section_tasks",
            "evidence_refs",
            "claim_command",
            "complete_command",
        ]:
            if field not in batch:
                fail(f"Agent execution plan batch missing field {field}: {batch.get('batch_id')}")
        if not batch["source_document_tasks"]:
            fail(f"Agent execution plan batch has no source documents: {batch['batch_id']}")
        if not batch["source_section_tasks"]:
            fail(f"Agent execution plan batch has no source sections: {batch['batch_id']}")

    system_plan = json.loads(
        (ROOT / "docs" / "execution" / "AGENT_SYSTEM_COMPLETION_PLAN.json").read_text(
            encoding="utf-8"
        )
    )
    system_batches = system_plan.get("batches", [])
    if len(system_batches) < 10:
        fail("Agent system completion plan has too few production batches")
    for batch in system_batches:
        batch_id = str(batch.get("batch_id", ""))
        if not batch_id.startswith("SYS-P"):
            fail(f"Agent system completion batch id must start with SYS-P: {batch_id}")
        for field in [
            "status",
            "depends_on",
            "owner",
            "deliverable",
            "source_anchors",
            "acceptance",
            "claim",
        ]:
            if field not in batch:
                fail(f"Agent system completion batch missing field {field}: {batch_id}")
        if not batch["source_anchors"]:
            fail(f"Agent system completion batch has no source anchors: {batch_id}")
    has_available_batch = any(batch.get("status") == "available" for batch in system_batches)
    all_batches_completed = bool(system_batches) and all(
        batch.get("status") == "completed" for batch in system_batches
    )
    if not has_available_batch and not all_batches_completed:
        fail("Agent system completion plan has no available or completed terminal state")
    if all_batches_completed and system_plan.get("status") != "completed":
        fail("Agent system completion plan batches are completed but plan status is not completed")

    system_queue = json.loads(
        (ROOT / "docs" / "execution" / "AGENT_SYSTEM_COMPLETION_QUEUE.json").read_text(
            encoding="utf-8"
        )
    )
    if system_queue.get("claim_unit") != "SYS-T####":
        fail("Agent system completion queue must use SYS-T#### claim units")
    queue_tasks = system_queue.get("tasks", [])
    if len(queue_tasks) < 80:
        fail("Agent system completion queue is too coarse; expected at least 80 tasks")
    if system_queue.get("task_count") != len(queue_tasks):
        fail("Agent system completion queue task_count does not match tasks length")
    if queue_progress_error := system_completion_queue_progress_error(system_queue):
        fail(queue_progress_error)
    for task in queue_tasks:
        task_id = str(task.get("task_id", ""))
        if not task_id.startswith("SYS-T"):
            fail(f"Agent system completion task id must start with SYS-T: {task_id}")
        for field in [
            "package_id",
            "status",
            "depends_on_tasks",
            "owner",
            "deliverable",
            "source_anchors",
            "target_files",
            "acceptance",
            "validation_commands",
            "hard_gate",
            "claim",
        ]:
            if field not in task:
                fail(f"Agent system completion task missing field {field}: {task_id}")
        if not task["source_anchors"]:
            fail(f"Agent system completion task has no source anchors: {task_id}")
        if not task["validation_commands"]:
            fail(f"Agent system completion task has no validation commands: {task_id}")

    promotion_queue = json.loads(
        (ROOT / "docs" / "execution" / "AGENT_PRODUCTION_PROMOTION_QUEUE.json").read_text(
            encoding="utf-8"
        )
    )
    open_gap_ids = production_gap_open_ids(production_gap_ledger)
    if not open_gap_ids:
        fail("Production gap ledger has no open gaps for production promotion queue")
    if promotion_queue_error := production_promotion_queue_error(promotion_queue, open_gap_ids):
        fail(promotion_queue_error)
    promotion_tasks = promotion_queue.get("tasks", [])
    if len(promotion_tasks) < 40:
        fail("Agent production promotion queue is too coarse; expected at least 40 tasks")
    for task in promotion_tasks:
        task_id = str(task.get("task_id", ""))
        for field in [
            "package_id",
            "status",
            "depends_on_tasks",
            "owner",
            "deliverable",
            "source_gap_ids",
            "source_anchors",
            "target_files",
            "acceptance",
            "validation_commands",
            "hard_gate",
            "claim",
        ]:
            if field not in task:
                fail(f"Agent production promotion task missing field {field}: {task_id}")
        if not task["source_gap_ids"]:
            fail(f"Agent production promotion task has no source gap ids: {task_id}")
        if not task["source_anchors"]:
            fail(f"Agent production promotion task has no source anchors: {task_id}")
        if not task["validation_commands"]:
            fail(f"Agent production promotion task has no validation commands: {task_id}")

    for status in ["candidate", "ready", "in_progress", "blocked", "completed"]:
        if f"`{status}`" not in task_registry:
            fail(f"Task status missing from TASK_REGISTRY status model: {status}")

    for marker in [
        "## Start-of-task Protocol",
        "## Task Registration Rules",
        "## Decision Levels",
        "required reading pack",
    ]:
        if marker not in execution_protocol:
            fail(f"Execution protocol route requirement missing: {marker}")

    for marker in ["Status:", "Phase:", "## Required Reading Pack", "## Risk Gate"]:
        if marker not in task_template:
            fail(f"Task template missing execution routing field: {marker}")

    for marker in ["Task registry status:", "## Required Reading Pack Followed"]:
        if marker not in pr_template:
            fail(f"PR report template missing execution routing field: {marker}")

    if "ADR-0014" not in adr_index:
        fail("ADR-0014 missing from ADR_INDEX")

    for marker in [
        "用户可见汇报语言",
        "必须中文优先",
        "先写中文解释",
    ]:
        if marker not in agents:
            fail(f"User-facing reporting language rule missing from AGENTS.md: {marker}")

    for marker in [
        "## 用户可见汇报语言",
        "必须中文优先",
        "先写中文解释",
        "开源复用门禁",
        "不要在聊天汇报里使用英文堆叠的工程缩写",
    ]:
        if marker not in execution_protocol:
            fail(f"User-facing reporting language rule missing from execution protocol: {marker}")


def check_capability_gated_task_admission_contracts() -> None:
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    task_registry = (ROOT / "docs" / "execution" / "TASK_REGISTRY.md").read_text(encoding="utf-8")
    capability_registry = (ROOT / "docs" / "execution" / "CAPABILITY_REGISTRY.md").read_text(
        encoding="utf-8"
    )
    execution_protocol = (ROOT / "docs" / "03_CODEX_EXECUTION_PROTOCOL.md").read_text(
        encoding="utf-8"
    )
    component_registry = (ROOT / "docs" / "execution" / "COMPONENT_REGISTRY.md").read_text(
        encoding="utf-8"
    )
    interface_registry = (ROOT / "docs" / "execution" / "INTERFACE_REGISTRY.md").read_text(
        encoding="utf-8"
    )
    readiness_template = (ROOT / "docs" / "templates" / "TASK_READINESS_REPORT.md").read_text(
        encoding="utf-8"
    )
    capability_template = (ROOT / "docs" / "templates" / "CAPABILITY_RECORD.md").read_text(
        encoding="utf-8"
    )
    adr_index = (ROOT / "docs" / "execution" / "ADR_INDEX.md").read_text(encoding="utf-8")

    for marker in [
        "dependency and closure analysis before implementation",
        "must not implement downstream capabilities as mainline work when upstream capability clusters are missing",
        "must distinguish task completion from capability promotion",
        "Capability promotion is required before a capability can be treated as a dependable upstream",
    ]:
        if marker not in agents:
            fail(f"Capability-gated governance rule missing from AGENTS.md: {marker}")

    for marker in [
        "## Task Admission Protocol",
        "Task Readiness Report",
        "Dependency Gate",
        "Closure Gate",
        "Mock/Dry-run Debt Gate",
        "Mainline Eligibility Decision",
        "Allowed Action Mode",
        "Promotion Plan",
    ]:
        if marker not in execution_protocol:
            fail(f"Capability-gated protocol section missing: {marker}")

    for marker in [
        "completed` means the task was executed with the required closeout evidence for its protocol tier",
        "does not mean the produced capability is promoted",
        "Allowed action mode",
        "mainline eligibility",
        "blocked_by_dependency",
        "blocked_by_closure",
    ]:
        if marker not in task_registry:
            fail(f"Capability-gated task registry marker missing: {marker}")

    for marker in [
        "# Capability Registry",
        "## Capability Status Lifecycle",
        "## Closure Levels",
        "## Mock And Dry-Run Debt Categories",
        "## Promotion Record Minimum",
        "capability.source.crossref_dry_run_search",
        "capability.campaign.dry_run_orchestration",
        "capability.vasp.oszicar_fixture_replay",
    ]:
        if marker not in capability_registry:
            fail(f"Capability registry marker missing: {marker}")

    for marker in [
        "task_id:",
        "required_upstream_capabilities:",
        "dependency_gate:",
        "closure_gate:",
        "mock_dry_run_debt_gate:",
        "allowed_action_mode:",
        "closed_loop_distance_effect:",
        "promotion_target:",
    ]:
        if marker not in readiness_template:
            fail(f"Task readiness template field missing: {marker}")

    for marker in [
        "capability_id:",
        "promotion_level:",
        "validation_level:",
        "mock_dependencies:",
        "dry_run_dependencies:",
        "real_dependencies:",
        "promotion_policy:",
        "rollback_policy:",
        "last_verified:",
    ]:
        if marker not in capability_template:
            fail(f"Capability record template field missing: {marker}")

    for marker in ["Capability registry", "Task readiness admission"]:
        if marker not in component_registry:
            fail(f"Capability-gated component missing from COMPONENT_REGISTRY: {marker}")

    for marker in ["CapabilityPromotion", "CapabilityPromotionLevel", "ValidationLevel"]:
        if marker not in interface_registry:
            fail(f"Capability-gated interface marker missing from INTERFACE_REGISTRY: {marker}")

    if "ADR-0015" not in adr_index:
        fail("ADR-0015 missing from ADR_INDEX")


def check_oss_reuse_governance_contracts() -> None:
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    execution_protocol = (ROOT / "docs" / "03_CODEX_EXECUTION_PROTOCOL.md").read_text(
        encoding="utf-8"
    )
    oss_policy = (ROOT / "docs" / "23_OPEN_SOURCE_REUSE_POLICY.md").read_text(encoding="utf-8")
    oss_ledger = (ROOT / "docs" / "execution" / "OSS_REUSE_LEDGER.md").read_text(encoding="utf-8")
    pr_template = (ROOT / "docs" / "templates" / "CODEX_PR_REPORT.md").read_text(encoding="utf-8")
    start_context = (ROOT / "tools" / "start_task_context.py").read_text(encoding="utf-8")

    for marker in [
        "Before implementing any non-trivial feature, search for mature open-source implementations",
        "Search for mature open-source implementations before building non-trivial functionality from scratch",
        "Default to mature production libraries, official tools, current Chem Compute abstractions",
    ]:
        if marker not in agents:
            fail(f"OSS reuse rule missing from AGENTS.md: {marker}")

    for marker in [
        "Reuse mature open-source implementations",
        "Prefer dependency, optional dependency, adapter, or behavior-reference reuse",
        "Do not hand-write commodity structure conversion",
        "Record open-source reuse checks",
    ]:
        if marker not in execution_protocol:
            fail(f"OSS reuse rule missing from execution protocol: {marker}")

    for marker in [
        "Before implementing any non-trivial feature",
        "official documentation or official repositories",
        "Search terms must be recorded",
        "license evidence",
        "Reason for from-scratch implementation",
    ]:
        if marker not in oss_policy:
            fail(f"OSS reuse policy marker missing: {marker}")

    for marker in [
        "| Date | Task ID | Feature | Search terms | Projects considered | Selected option |",
        "License evidence",
        "Dependency impact",
    ]:
        if marker not in oss_ledger:
            fail(f"OSS reuse ledger structure missing: {marker}")

    for marker in [
        "Open-source reuse check performed:",
        "Search terms:",
        "Projects considered:",
        "License evidence:",
        "OSS reuse ledger updated:",
        "Reason for from-scratch implementation",
    ]:
        if marker not in pr_template:
            fail(f"PR template OSS reuse field missing: {marker}")

    for marker in [
        "oss_reuse_gate",
        "infer_oss_reuse_gate",
        "closeout_blocker",
        "official documentation or official repositories",
        "docs/execution/OSS_REUSE_LEDGER.md",
    ]:
        if marker not in start_context:
            fail(f"Fast-start OSS reuse gate marker missing: {marker}")


def check_windows_command_safety_contracts() -> None:
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    agents_markers = agents.replace("\\", "/")
    execution_protocol = (ROOT / "docs" / "03_CODEX_EXECUTION_PROTOCOL.md").read_text(
        encoding="utf-8"
    )
    pre_commit = (ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8")

    for marker in [
        "## Windows PowerShell collection guard",
        "tools/check_powershell_safety.py",
        "Materialize the statement result first",
        "Do not retry the same shape",
    ]:
        if marker not in agents_markers:
            fail(f"PowerShell safety rule missing from AGENTS.md: {marker}")

    for marker in [
        "### Windows Command Construction Gate",
        "check_powershell_safety.py",
        "statement-form `foreach`",
        "powershell.exe -NoProfile -File",
    ]:
        if marker not in execution_protocol:
            fail(f"PowerShell execution gate missing from protocol: {marker}")

    if "id: check-powershell-safety" not in pre_commit:
        fail("PowerShell safety pre-commit hook is not registered")

    roots = [ROOT / "tools", ROOT / "packages", ROOT / "examples"]
    for root in roots:
        if not root.exists():
            continue
        for path in sorted(root.rglob("*")):
            if path.name.startswith("._"):
                continue
            if path.suffix.lower() not in {".ps1", ".psm1"}:
                continue
            failures = check_powershell_file(path)
            if failures:
                fail(failures[0])


def main() -> int:
    check_required_files()
    check_packages()
    check_json_schemas()
    check_forbidden_imports()
    check_production_import_boundaries()
    check_package_dependency_boundaries()
    check_cli_entrypoints()
    check_governance_contract_registration()
    check_provider_contract_registration()
    check_execution_routing_contracts()
    check_capability_gated_task_admission_contracts()
    check_oss_reuse_governance_contracts()
    check_windows_command_safety_contracts()
    print("[OK] repository contracts verified")
    return 0


if __name__ == "__main__":
    sys.exit(main())
