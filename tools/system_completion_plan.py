from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
OUT_MD = ROOT / "docs" / "execution" / "AGENT_SYSTEM_COMPLETION_QUEUE.md"
OUT_JSON = ROOT / "docs" / "execution" / "AGENT_SYSTEM_COMPLETION_QUEUE.json"


def task(
    title: str,
    deliverable: str,
    targets: list[str],
    acceptance: str,
    validation: list[str],
    hard_gate: str = "none",
) -> dict[str, Any]:
    return {
        "title": title,
        "deliverable": deliverable,
        "targets": targets,
        "acceptance": acceptance,
        "validation": validation,
        "hard_gate": hard_gate,
    }


PACKAGES: list[dict[str, Any]] = [
    {
        "package_id": "SYS-P001",
        "title": "Reality audit and production gap ledger",
        "status": "available",
        "depends_on": [],
        "parallel_with": [],
        "owner": "cross_package",
        "source_anchors": [
            "01_总系统/01_总系统主骨架.md:15",
            "08_实施规格/07_ACCEPTANCE_TEST_MATRIX.yaml",
            "07_附录/18_典型端到端场景详链.md:5",
        ],
        "tasks": [
            task(
                "Inventory completed PLAN-B evidence",
                "Read every completed PLAN-B ledger/test entry and classify its evidence as preview, contract, fixture, local implementation, real validation, or promotion.",
                ["docs/execution/TASK_LOG.md", "docs/execution/TEST_EVIDENCE.md", "docs/execution/PR_LEDGER.md"],
                "Every PLAN-B001..PLAN-B016 row has a maturity classification and evidence link.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\verify_repo_contracts.py"],
            ),
            task(
                "Create production gap ledger",
                "Write the remaining production gaps by capability, explicitly separating system completion work from design coverage closure.",
                ["docs/execution/PRODUCTION_GAP_LEDGER.md"],
                "Gap ledger lists owner, current maturity, missing production behavior, and next SYS task.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\check_text_files.py docs\\execution\\PRODUCTION_GAP_LEDGER.md"],
            ),
            task(
                "Add false-completion guard",
                "Extend repository checks so completed PLAN-B batches cannot be used as production-complete evidence.",
                ["tools/verify_repo_contracts.py", "docs/execution/README.md"],
                "Contract check fails if system completion plan or queue is absent.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\verify_repo_contracts.py"],
            ),
            task(
                "Promote first production task window",
                "Open SYS-P002 and SYS-P003 by marking dependency readiness after the production gap ledger is committed.",
                ["docs/execution/AGENT_SYSTEM_COMPLETION_QUEUE.json", "docs/execution/AGENT_SYSTEM_COMPLETION_QUEUE.md"],
                "Queue has SYS-P002 and SYS-P003 first tasks available, with SYS-P001 completed and linked to commit.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\check_structured_files.py docs\\execution\\AGENT_SYSTEM_COMPLETION_QUEUE.json"],
            ),
        ],
    },
    {
        "package_id": "SYS-P002",
        "title": "Production authoritative models and schema governance",
        "status": "blocked",
        "depends_on": ["SYS-P001"],
        "parallel_with": ["SYS-P003"],
        "owner": "chem_compute_core",
        "source_anchors": [
            "01_总系统/04_核心对象字段字典.md:14",
            "01_总系统/06_核心对象合法引用关系矩阵.md:13",
            "07_附录/16_核心对象最小字段模板.md:3",
        ],
        "tasks": [
            task(
                "Audit current model coverage",
                "Map existing model classes to Mission, Campaign, TaskGraph, TaskNode, ExecutionAttempt, Artifact, EvidencePackage, and ResultPackage requirements.",
                ["packages/chem_compute_core/src/chem_compute_core/", "packages/chem_compute_core/tests/"],
                "Audit identifies implemented, partial, and missing model fields without changing public behavior.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_core/tests/test_contracts.py -q"],
            ),
            task(
                "Implement schema version registry",
                "Add versioned schema identifiers, compatibility metadata, and migration placeholders for shared DTOs.",
                ["packages/chem_compute_core/src/chem_compute_core/contracts.py"],
                "Tests reject unknown schema versions and accept current registered versions.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_core/tests/test_contracts.py -q"],
                "public_contract_change",
            ),
            task(
                "Enforce authoritative reference graph",
                "Validate legal references between core objects and reject orphan or cyclic authoritative refs.",
                ["packages/chem_compute_core/src/chem_compute_core/"],
                "Invalid reference graph fixtures fail with actionable errors; valid graph round-trips.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_core/tests/test_contracts.py -q"],
            ),
            task(
                "Add projection-safe serialization",
                "Expose stable serialization methods that downstream CLI/API/report surfaces can use without leaking internal objects.",
                ["packages/chem_compute_core/src/chem_compute_core/"],
                "Serialization tests cover stable fields, hidden internal fields, and backwards-compatible defaults.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_core/tests/test_contracts.py -q"],
                "public_contract_change",
            ),
        ],
    },
    {
        "package_id": "SYS-P003",
        "title": "Authorization and side-effect gate enforcement",
        "status": "blocked",
        "depends_on": ["SYS-P001"],
        "parallel_with": ["SYS-P002"],
        "owner": "chem_compute_core,chem_compute_ops",
        "source_anchors": [
            "03_执行与数据/03_审批_门禁_权限_人工接管.md:14",
            "07_附录/08_授权与副作用票据模板.md:3",
            "03_执行与数据/06_授权票据_审批记录_副作用字段规范.md:3",
        ],
        "tasks": [
            task(
                "Audit side-effect entry points",
                "Find every CLI, runner, queue, storage, and compute path that can mutate state or consume real resources.",
                ["packages/", "tools/"],
                "Audit lists every side-effect path and its current gate status.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\verify_repo_contracts.py"],
            ),
            task(
                "Implement authorization ticket validator",
                "Validate purpose, operator, scope, resource budget, allowed commands, expiry, and stop condition before side effects.",
                ["packages/chem_compute_core/src/chem_compute_core/authorization.py"],
                "Negative tests block missing, expired, wrong-scope, and over-budget tickets.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_core/tests/test_authorization_ticket.py -q"],
                "authorization_behavior",
            ),
            task(
                "Wire gates into runner and storage ports",
                "Require authorization before remote runner, queue consumer, database migration, object-store write, or vector-store write.",
                ["packages/chem_compute_core/src/chem_compute_core/", "packages/chem_compute_ops/src/chem_compute_ops/"],
                "Dry-run paths pass; real side-effect paths fail without approved ticket.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_core/tests packages/chem_compute_ops/tests -q"],
                "authorization_behavior",
            ),
            task(
                "Record authorization evidence",
                "Emit approval receipts and refusal receipts that downstream reports can cite.",
                ["packages/chem_compute_core/src/chem_compute_core/", "docs/execution/COMPUTE_RUN_REGISTRY.md"],
                "Tests assert receipts contain ticket id, denied reason, and authoritative refs.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_core/tests/test_authorization_ticket.py -q"],
            ),
        ],
    },
    {
        "package_id": "SYS-P004",
        "title": "Artifact, provenance, and evidence spine",
        "status": "blocked",
        "depends_on": ["SYS-P002", "SYS-P003"],
        "parallel_with": ["SYS-P005"],
        "owner": "chem_compute_core,chem_compute_ops",
        "source_anchors": [
            "03_执行与数据/02_结果_证据_历史层.md:14",
            "03_执行与数据/07_执行包_收集包_证据包_报告包字段规范.md:3",
            "07_附录/09_执行包_回执包_证据包_报告包最小字段表.md:3",
        ],
        "tasks": [
            task(
                "Audit existing provenance contracts",
                "Map current artifact/provenance/evidence code to required package fields and lineage semantics.",
                ["packages/chem_compute_core/src/chem_compute_core/", "packages/chem_compute_core/tests/"],
                "Audit identifies missing artifact ids, content hashes, lineage links, and evidence levels.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_core/tests/test_artifact_provenance_receipt.py -q"],
            ),
            task(
                "Implement content-addressed artifact references",
                "Add stable artifact reference objects with hash, media type, logical role, storage location, and producing node.",
                ["packages/chem_compute_core/src/chem_compute_core/artifact_provenance.py"],
                "Artifact reference tests reject tampered content and missing producer links.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_core/tests/test_artifact_provenance_receipt.py -q"],
                "public_contract_change",
            ),
            task(
                "Build evidence package assembler",
                "Assemble inputs, outputs, logs, validation results, source citations, and authorization receipts into evidence packages.",
                ["packages/chem_compute_core/src/chem_compute_core/"],
                "Evidence package tests prove every result has traceable inputs and validation status.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_core/tests/test_artifact_provenance_receipt.py -q"],
            ),
            task(
                "Expose provenance query helpers",
                "Add read-only helpers for CLI/API/report layers to inspect lineage without mutating stores.",
                ["packages/chem_compute_core/src/chem_compute_core/", "packages/chem_compute_ops/src/chem_compute_ops/"],
                "Query tests return lineage graph, missing evidence warnings, and no write side effects.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_core/tests packages/chem_compute_ops/tests -q"],
            ),
        ],
    },
    {
        "package_id": "SYS-P005",
        "title": "Lifecycle event bus, replay, and recovery state machine",
        "status": "blocked",
        "depends_on": ["SYS-P002", "SYS-P003"],
        "parallel_with": ["SYS-P004"],
        "owner": "chem_compute_ops",
        "source_anchors": [
            "03_执行与数据/10_事件总线_队列主题_重放策略.md:14",
            "02_控制与编排/07_正式状态机与状态转移规则.md:3",
            "07_附录/06_状态转移矩阵.md:3",
        ],
        "tasks": [
            task(
                "Audit lifecycle states and events",
                "Map existing lifecycle events to official state families, failure classes, retry, cancel, and reentry semantics.",
                ["packages/chem_compute_core/src/chem_compute_core/lifecycle_events.py", "packages/chem_compute_ops/src/chem_compute_ops/"],
                "Audit identifies state/event gaps and illegal transitions.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_core/tests/test_lifecycle_events.py -q"],
            ),
            task(
                "Implement event envelope and topic policy",
                "Add typed event envelopes, topic names, ordering keys, idempotency keys, and replay metadata.",
                ["packages/chem_compute_core/src/chem_compute_core/lifecycle_events.py"],
                "Envelope tests reject duplicate, out-of-order, and wrong-topic events.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_core/tests/test_lifecycle_events.py -q"],
                "public_contract_change",
            ),
            task(
                "Implement replay reducer",
                "Rebuild mission/task/attempt state from event streams and detect divergence.",
                ["packages/chem_compute_ops/src/chem_compute_ops/event_replay.py"],
                "Replay tests reconstruct successful, failed, retried, cancelled, and reentered lifecycles.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_ops/tests/test_event_replay.py -q"],
            ),
            task(
                "Wire recovery admission events",
                "Connect failure classification to repair admission, sandbox branch creation, verification, and mainline reentry events.",
                ["packages/chem_compute_ops/src/chem_compute_ops/", "packages/chem_compute_core/src/chem_compute_core/repair_contracts.py"],
                "Recovery tests prove failed branches cannot silently become success.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_ops/tests packages/chem_compute_core/tests -q"],
            ),
        ],
    },
    {
        "package_id": "SYS-P006",
        "title": "Research decision and TaskGraph compiler",
        "status": "blocked",
        "depends_on": ["SYS-P004", "SYS-P005"],
        "parallel_with": ["SYS-P007"],
        "owner": "chem_compute_campaign,chem_compute_knowledge",
        "source_anchors": [
            "02_控制与编排/10_科研调研_方案生成_方法参数决策层.md:22",
            "02_控制与编排/11_候选科研路线生成_评分_选择规则.md:13",
            "01_总系统/07_科研决策核心对象字段字典.md:3",
        ],
        "tasks": [
            task(
                "Audit research decision objects",
                "Compare current ResearchQuestion, ResearchContextPackage, CandidateWorkflowSet, scoring, method, model, and parameter objects against design.",
                ["packages/chem_compute_campaign/src/chem_compute_campaign/"],
                "Audit lists missing decision fields, provenance links, and downstream TaskGraph inputs.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_campaign/tests/test_research_decision.py -q"],
            ),
            task(
                "Implement candidate workflow scoring",
                "Produce ranked workflow candidates with explicit scoring factors, evidence references, and rejection reasons.",
                ["packages/chem_compute_campaign/src/chem_compute_campaign/research_decision.py"],
                "Tests prove ranking is deterministic and cites evidence for accepted and rejected routes.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_campaign/tests/test_research_decision.py -q"],
            ),
            task(
                "Compile ResearchDecisionPackage to TaskGraph",
                "Convert selected decisions into executable TaskGraph nodes without bypassing method/model/parameter decisions.",
                ["packages/chem_compute_campaign/src/chem_compute_campaign/task_graph.py"],
                "TaskGraph compiler tests reject missing decisions and emit typed engine nodes.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_campaign/tests/test_research_decision.py -q"],
                "public_contract_change",
            ),
            task(
                "Bind research decision evidence",
                "Attach source routes, evidence packages, and claim qualification to the decision package.",
                ["packages/chem_compute_campaign/src/chem_compute_campaign/", "packages/chem_compute_knowledge/src/chem_compute_knowledge/"],
                "Evidence binding tests prove decisions cannot cite uncaptured sources.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_campaign/tests packages/chem_compute_knowledge/tests -q"],
            ),
        ],
    },
    {
        "package_id": "SYS-P007",
        "title": "Knowledge retrieval, source quality, and claim binding",
        "status": "blocked",
        "depends_on": ["SYS-P004"],
        "parallel_with": ["SYS-P006", "SYS-P008"],
        "owner": "chem_compute_lit,chem_compute_knowledge",
        "source_anchors": [
            "04_共性子程序/01_文献_外部源_知识子程序.md:14",
            "04_共性子程序/08_文献_外部源_知识完整任务链.md:3",
            "07_附录/29_SourceRoutePackage_KnowledgeBindingPackage示例.md:3",
        ],
        "tasks": [
            task(
                "Audit provider and source policies",
                "Map current literature/source code to primary-source rules, provider auth, source classes, and rejection policy.",
                ["packages/chem_compute_lit/src/chem_compute_lit/", "docs/execution/SOURCE_REGISTRY.md"],
                "Audit separates provider gaps from claim-binding gaps.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_lit/tests/test_source_route.py -q"],
            ),
            task(
                "Implement source route package",
                "Create source route objects with provider, query, source class, access limits, evidence level, and rejection reason.",
                ["packages/chem_compute_lit/src/chem_compute_lit/source_route.py"],
                "Tests reject editorials/news as claim evidence unless explicitly scoped as context.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_lit/tests/test_source_route.py -q"],
            ),
            task(
                "Add provider-backed retrieval adapter",
                "Add a production-ready retrieval adapter or recorded-fixture adapter with auth-safe configuration and stable result contracts.",
                ["packages/chem_compute_lit/src/chem_compute_lit/", "docs/execution/SOURCE_REGISTRY.md"],
                "Provider smoke or recorded-fixture replay returns normalized source records and no secrets.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_lit/tests -q"],
                "dependency_or_provider_adoption",
            ),
            task(
                "Bind claims to evidence",
                "Persist claim drafts, evidence bindings, release eligibility, and negative evidence without overstating result strength.",
                ["packages/chem_compute_knowledge/src/chem_compute_knowledge/"],
                "Claim tests prove weak or rejected sources cannot produce publishable claims.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_knowledge/tests/test_evidence_and_claim_basics.py -q"],
            ),
        ],
    },
    {
        "package_id": "SYS-P008",
        "title": "Structure preparation, conversion, and reference states",
        "status": "blocked",
        "depends_on": ["SYS-P004"],
        "parallel_with": ["SYS-P007"],
        "owner": "chem_compute_core",
        "source_anchors": [
            "04_共性子程序/02_结构准备与结构转换子程序.md:14",
            "04_共性子程序/03_跨程序组合与参考态校准.md:13",
            "04_共性子程序/07_ReferenceState_单位_条件_一致性字段规范.md:3",
        ],
        "tasks": [
            task(
                "Audit structure data flow",
                "Map structure object, conversion receipt, topology check, reference state, units, and condition fields to current packages.",
                ["packages/chem_compute_core/src/chem_compute_core/", "packages/chem_compute_vasp/src/chem_compute_vasp/structure_ops.py"],
                "Audit lists owner package for each common structure capability.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\verify_repo_contracts.py"],
            ),
            task(
                "Implement shared structure model",
                "Add shared structure, molecule, topology, unit, and condition objects used by all engine packages.",
                ["packages/chem_compute_core/src/chem_compute_core/"],
                "Structure tests cover valid structures, missing coordinates, unit conversion, and serialization.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_core/tests -q"],
                "public_contract_change",
            ),
            task(
                "Implement conversion receipts",
                "Create conversion receipts that record input format, output format, tool/profile, warnings, and topology changes.",
                ["packages/chem_compute_core/src/chem_compute_core/"],
                "Conversion tests prove warnings are preserved and topology-changing conversions are not silent.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_core/tests -q"],
            ),
            task(
                "Implement reference-state consistency checks",
                "Validate reference states, units, thermodynamic conditions, and cross-engine consistency before result comparison.",
                ["packages/chem_compute_core/src/chem_compute_core/"],
                "Consistency tests reject incompatible units, missing reference states, and mixed-condition comparisons.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_core/tests -q"],
                "scientific_default_or_method_profile",
            ),
        ],
    },
    {
        "package_id": "SYS-P009",
        "title": "Production runner and remote execution ports",
        "status": "blocked",
        "depends_on": ["SYS-P003", "SYS-P004", "SYS-P005"],
        "parallel_with": [],
        "owner": "chem_compute_core,chem_compute_ops",
        "source_anchors": [
            "03_执行与数据/01_执行层.md:14",
            "01_总系统/02_长期运行后台系统总流程.md:21",
            "03_执行与数据/03_审批_门禁_权限_人工接管.md:14",
        ],
        "tasks": [
            task(
                "Audit runner gaps",
                "Compare local preview execution with required runner ports, SSH/SLURM adapter, queue status, logs, cancellation, and recovery.",
                ["packages/chem_compute_core/src/chem_compute_core/", "packages/chem_compute_ops/src/chem_compute_ops/"],
                "Audit separates fake/local runner gaps from remote execution gaps.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\verify_repo_contracts.py"],
            ),
            task(
                "Define runner port contracts",
                "Add shared runner request, submit result, queue status, log stream, cancel request, and artifact collection contracts.",
                ["packages/chem_compute_core/src/chem_compute_core/"],
                "Runner contract tests cover submit, poll, collect, cancel, timeout, and failure classification.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_core/tests -q"],
                "public_contract_change",
            ),
            task(
                "Implement local fake runner",
                "Build deterministic local runner adapter for contract tests and no-side-effect workflows.",
                ["packages/chem_compute_ops/src/chem_compute_ops/"],
                "Fake runner tests exercise queue status transitions and log/artifact capture.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_ops/tests -q"],
            ),
            task(
                "Implement SSH/SLURM adapter skeleton",
                "Add authorized adapter boundary for SSH/SLURM submit, poll, cancel, log collection, and stop condition enforcement.",
                ["packages/chem_compute_ops/src/chem_compute_ops/"],
                "Adapter dry-run tests prove no remote command executes without authorization.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_ops/tests -q"],
                "real_compute_or_remote_mutation",
            ),
            task(
                "Record authorized remote smoke path",
                "Add compute authorization template and smoke workflow for later real cluster validation without running it unless authorized.",
                ["examples/compute_authorizations/", "docs/execution/COMPUTE_RUN_REGISTRY.md"],
                "Smoke plan records purpose, operator, commands, budget, rollback, and expected artifacts.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\check_text_files.py docs\\execution\\COMPUTE_RUN_REGISTRY.md"],
                "real_compute_or_remote_mutation",
            ),
        ],
    },
    {
        "package_id": "SYS-P010",
        "title": "VASP production chain",
        "status": "blocked",
        "depends_on": ["SYS-P008", "SYS-P009"],
        "parallel_with": ["SYS-P011", "SYS-P012", "SYS-P013"],
        "owner": "chem_compute_vasp",
        "source_anchors": [
            "05_领域子程序/VASP子程序/00_VASP子程序总设计.md:14",
            "05_领域子程序/VASP子程序/03_VASP执行_监控_结果流.md:5",
            "05_领域子程序/VASP子程序/04_VASP后处理_资格边界_失败恢复.md:5",
            "07_附录/35_VASP吸附能端到端样例包.md:5",
        ],
        "tasks": [
            task(
                "Audit VASP preview versus production",
                "Classify existing VASP task families, structure ops, input preview, parser, recovery, and analysis as preview or production-ready.",
                ["packages/chem_compute_vasp/src/chem_compute_vasp/", "packages/chem_compute_vasp/tests/"],
                "Audit links each VASP gap to a following SYS-T task.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_vasp/tests -q"],
            ),
            task(
                "Implement VASP input renderer",
                "Render POSCAR/INCAR/KPOINTS/POTCAR manifest from shared structure/reference objects and method profile.",
                ["packages/chem_compute_vasp/src/chem_compute_vasp/input_compile.py"],
                "Renderer tests cover deterministic files, missing POTCAR policy, and scientific profile traceability.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_vasp/tests/test_input_preview_compile.py -q"],
                "scientific_default_or_method_profile",
            ),
            task(
                "Implement VASP preflight and submit package",
                "Create preflight checks and runner submit package with resource profile, expected artifacts, and stop conditions.",
                ["packages/chem_compute_vasp/src/chem_compute_vasp/preflight.py", "packages/chem_compute_vasp/src/chem_compute_vasp/execution_preview.py"],
                "Preflight rejects incomplete inputs and emits runner-ready package.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_vasp/tests/test_domain_chain_preview.py -q"],
            ),
            task(
                "Implement VASP parser and post-processing",
                "Parse real OUTCAR/vasprun/CONTCAR-like fixtures, energies, forces, convergence, and adsorption-energy evidence.",
                ["packages/chem_compute_vasp/src/chem_compute_vasp/parse.py", "packages/chem_compute_vasp/src/chem_compute_vasp/analyze.py"],
                "Parser tests use realistic output fixtures and bind parsed values to evidence packages.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_vasp/tests -q"],
            ),
            task(
                "Implement VASP recovery policy",
                "Classify VASP failures and produce safe recovery, restart, static-from-relax, or negative-result decisions.",
                ["packages/chem_compute_vasp/src/chem_compute_vasp/recovery.py"],
                "Recovery tests cover unconverged, stale static, missing artifact, and queue failure cases.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_vasp/tests -q"],
            ),
        ],
    },
    {
        "package_id": "SYS-P011",
        "title": "Gaussian production chain",
        "status": "blocked",
        "depends_on": ["SYS-P008", "SYS-P009"],
        "parallel_with": ["SYS-P010", "SYS-P012", "SYS-P013"],
        "owner": "chem_compute_gaussian",
        "source_anchors": [
            "05_领域子程序/Gaussian子程序/00_Gaussian子程序总设计.md:9",
            "05_领域子程序/Gaussian子程序/03_Gaussian执行_监控_调度适配.md:5",
            "05_领域子程序/Gaussian子程序/04_Gaussian解析_热化学_结果资格边界.md:5",
            "07_附录/36_Gaussian机理端到端样例包.md:5",
        ],
        "tasks": [
            task(
                "Audit Gaussian preview versus production",
                "Classify current molecule ops, route compile, input preview, parsing, thermochemistry, and recovery maturity.",
                ["packages/chem_compute_gaussian/src/chem_compute_gaussian/", "packages/chem_compute_gaussian/tests/"],
                "Audit links each Gaussian production gap to a following SYS-T task.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_gaussian/tests -q"],
            ),
            task(
                "Implement Gaussian route and input renderer",
                "Render route section, charge/multiplicity, constraints, solvent/model chemistry, and resource directives from method profile.",
                ["packages/chem_compute_gaussian/src/chem_compute_gaussian/route_compile.py", "packages/chem_compute_gaussian/src/chem_compute_gaussian/input_preview.py"],
                "Renderer tests cover deterministic input files and explicit method profile traceability.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_gaussian/tests/test_route_preview.py -q"],
                "scientific_default_or_method_profile",
            ),
            task(
                "Implement Gaussian preflight and submit package",
                "Create preflight checks and runner package for Gaussian jobs with resources, expected logs, checkpoint files, and stop conditions.",
                ["packages/chem_compute_gaussian/src/chem_compute_gaussian/preflight.py", "packages/chem_compute_gaussian/src/chem_compute_gaussian/execution_preview.py"],
                "Preflight rejects incomplete molecule/route/resource profiles and emits runner-ready package.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_gaussian/tests/test_domain_chain_preview.py -q"],
            ),
            task(
                "Implement Gaussian parser and thermochemistry",
                "Parse realistic Gaussian logs, normal termination, frequencies, thermochemistry, imaginary modes, and route metadata.",
                ["packages/chem_compute_gaussian/src/chem_compute_gaussian/parse.py", "packages/chem_compute_gaussian/src/chem_compute_gaussian/thermochemistry.py"],
                "Parser tests bind thermochemistry and failure state to evidence packages.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_gaussian/tests -q"],
            ),
            task(
                "Implement Gaussian recovery policy",
                "Classify SCF, optimization, frequency, memory, walltime, and malformed-output failures into safe recovery or negative-result actions.",
                ["packages/chem_compute_gaussian/src/chem_compute_gaussian/recovery.py"],
                "Recovery tests cover retryable and non-retryable Gaussian failures.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_gaussian/tests -q"],
            ),
        ],
    },
    {
        "package_id": "SYS-P012",
        "title": "MD production chain",
        "status": "blocked",
        "depends_on": ["SYS-P008", "SYS-P009"],
        "parallel_with": ["SYS-P010", "SYS-P011", "SYS-P013"],
        "owner": "chem_compute_md",
        "source_anchors": [
            "05_领域子程序/MD子程序/00_MD子程序总设计.md:9",
            "05_领域子程序/MD子程序/03_MD执行_轨迹分析_结果流.md:5",
            "05_领域子程序/MD子程序/04_MD结果资格边界_失败恢复.md:3",
            "07_附录/37_MD扩散系数端到端样例包.md:5",
        ],
        "tasks": [
            task(
                "Audit MD preview versus production",
                "Classify current MD task families, system prep, backend selection, protocol compile, trajectory index, analysis, and recovery maturity.",
                ["packages/chem_compute_md/src/chem_compute_md/", "packages/chem_compute_md/tests/"],
                "Audit links each MD production gap to a following SYS-T task.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_md/tests -q"],
            ),
            task(
                "Implement MD system preparation",
                "Prepare topology, coordinates, force-field references, solvent/box, constraints, and validation receipts.",
                ["packages/chem_compute_md/src/chem_compute_md/system_prepare.py"],
                "System prep tests reject missing topology, incompatible force field, and unsafe defaults.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_md/tests/test_domain_chain_preview.py -q"],
                "scientific_default_or_method_profile",
            ),
            task(
                "Implement MD protocol and backend package",
                "Compile backend-specific protocol and runner package with resources, trajectory expectations, and stop conditions.",
                ["packages/chem_compute_md/src/chem_compute_md/backend_select.py", "packages/chem_compute_md/src/chem_compute_md/protocol_compile.py"],
                "Protocol tests emit deterministic backend packages and reject unsupported combinations.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_md/tests/test_backend_preview.py packages/chem_compute_md/tests/test_domain_chain_preview.py -q"],
            ),
            task(
                "Implement trajectory ingest and analysis",
                "Ingest trajectory fixtures, compute diffusion/summary metrics, and bind analysis output to evidence.",
                ["packages/chem_compute_md/src/chem_compute_md/trajectory_index.py", "packages/chem_compute_md/src/chem_compute_md/analyze.py"],
                "Trajectory fixture tests validate metrics, units, and evidence binding.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_md/tests -q"],
            ),
            task(
                "Implement MD recovery policy",
                "Classify unstable simulations, missing trajectory, backend failure, and analysis failure into recovery or negative-result actions.",
                ["packages/chem_compute_md/src/chem_compute_md/recovery.py"],
                "Recovery tests cover retryable and non-retryable MD failures.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_md/tests -q"],
            ),
        ],
    },
    {
        "package_id": "SYS-P013",
        "title": "ML production chain",
        "status": "blocked",
        "depends_on": ["SYS-P006", "SYS-P007", "SYS-P009"],
        "parallel_with": ["SYS-P010", "SYS-P011", "SYS-P012"],
        "owner": "chem_compute_ml",
        "source_anchors": [
            "05_领域子程序/ML子程序/00_ML子程序总设计.md:13",
            "05_领域子程序/ML子程序/03_ML注册_主动学习_外部评估桥.md:5",
            "07_附录/38_ML筛选与外部评估端到端样例包.md:13",
        ],
        "tasks": [
            task(
                "Audit ML preview versus production",
                "Classify current dataset, input object, training preview, active learning, analysis, and recovery maturity.",
                ["packages/chem_compute_ml/src/chem_compute_ml/", "packages/chem_compute_ml/tests/"],
                "Audit links each ML production gap to a following SYS-T task.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_ml/tests -q"],
            ),
            task(
                "Implement dataset and feature freeze",
                "Freeze datasets with source hashes, split strategy, feature recipe, leakage checks, and reproducibility metadata.",
                ["packages/chem_compute_ml/src/chem_compute_ml/dataset_ops.py", "packages/chem_compute_ml/src/chem_compute_ml/input_objects.py"],
                "Dataset tests reject leakage, mutable inputs, and missing source evidence.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_ml/tests/test_dataset_freeze.py -q"],
                "scientific_default_or_method_profile",
            ),
            task(
                "Implement training and evaluation package",
                "Compile training job, evaluation metrics, resource profile, model output contract, and stop conditions.",
                ["packages/chem_compute_ml/src/chem_compute_ml/training_preview.py", "packages/chem_compute_ml/src/chem_compute_ml/analyze.py"],
                "Training package tests produce deterministic small-run contracts and metric evidence.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_ml/tests/test_domain_chain_preview.py -q"],
            ),
            task(
                "Implement model registry and active learning bridge",
                "Register model cards, training evidence, uncertainty/selection criteria, and active learning task generation.",
                ["packages/chem_compute_ml/src/chem_compute_ml/active_learning.py"],
                "Active learning tests emit campaign tasks with evidence-bound selection rationale.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_ml/tests -q"],
            ),
            task(
                "Implement ML recovery policy",
                "Classify failed training, bad metrics, external evaluation failure, and dataset drift into recovery or rejection.",
                ["packages/chem_compute_ml/src/chem_compute_ml/recovery.py"],
                "Recovery tests cover retryable and non-retryable ML failures.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_ml/tests -q"],
            ),
        ],
    },
    {
        "package_id": "SYS-P014",
        "title": "Cross-engine campaign orchestration",
        "status": "blocked",
        "depends_on": ["SYS-P006", "SYS-P010", "SYS-P011", "SYS-P012", "SYS-P013"],
        "parallel_with": ["SYS-P015"],
        "owner": "chem_compute_campaign",
        "source_anchors": [
            "01_总系统/01_总系统主骨架.md:15",
            "02_控制与编排/06_修复与优化中心.md:3",
            "07_附录/18_典型端到端场景详链.md:5",
        ],
        "tasks": [
            task(
                "Audit campaign orchestration gaps",
                "Map current mission service and task graph code to required DAG scheduling, active learning, repair branches, and hypothesis routing.",
                ["packages/chem_compute_campaign/src/chem_compute_campaign/", "packages/chem_compute_campaign/tests/"],
                "Audit links each orchestration gap to a following SYS-T task.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_campaign/tests -q"],
            ),
            task(
                "Implement multi-engine DAG scheduler",
                "Schedule VASP/Gaussian/MD/ML nodes with dependencies, resource hints, state transitions, and evidence outputs.",
                ["packages/chem_compute_campaign/src/chem_compute_campaign/task_graph.py"],
                "Scheduler tests prove nodes run only after dependencies and propagate failure states.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_campaign/tests -q"],
            ),
            task(
                "Implement repair branch orchestration",
                "Create repair branch admission, sandbox execution, verification, and mainline reentry orchestration.",
                ["packages/chem_compute_campaign/src/chem_compute_campaign/", "packages/chem_compute_ops/src/chem_compute_ops/"],
                "Repair orchestration tests prevent unverified branch results from replacing mainline state.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_campaign/tests packages/chem_compute_ops/tests -q"],
            ),
            task(
                "Implement campaign dry-run e2e",
                "Run a multi-engine campaign dry-run from research decision to engine packages to reportable evidence.",
                ["packages/chem_compute_campaign/tests/", "packages/chem_compute_core/tests/"],
                "End-to-end dry-run test traverses at least two engine families and emits evidence refs.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_campaign/tests -q"],
            ),
        ],
    },
    {
        "package_id": "SYS-P015",
        "title": "Durable storage profiles and migrations",
        "status": "blocked",
        "depends_on": ["SYS-P004", "SYS-P005"],
        "parallel_with": ["SYS-P014"],
        "owner": "chem_compute_core,chem_compute_ops",
        "source_anchors": [
            "03_执行与数据/11_对象存储_元数据库_向量索引落点规则.md:5",
            "docs/14_REAL_COMPUTE_AUTHORIZATION.md",
            "03_执行与数据/10_事件总线_队列主题_重放策略.md:14",
        ],
        "tasks": [
            task(
                "Audit storage boundaries",
                "Map metadata DB, object store, vector index, local dev store, migration, rollback, and authorization boundaries.",
                ["docs/execution/SOURCE_REGISTRY.md", "packages/chem_compute_core/src/chem_compute_core/"],
                "Audit records which storage actions are local-only and which need authorization.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\verify_repo_contracts.py"],
            ),
            task(
                "Implement local metadata store profile",
                "Add local profile for metadata persistence with migrations, rollback, and replay-safe transaction boundaries.",
                ["packages/chem_compute_core/src/chem_compute_core/", "packages/chem_compute_ops/src/chem_compute_ops/"],
                "Local migration/rollback tests pass without touching shared infrastructure.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_core/tests packages/chem_compute_ops/tests -q"],
                "database_or_storage_write",
            ),
            task(
                "Implement object store abstraction",
                "Add object store port for artifact bytes with content hashes, namespace policy, and authorization gate.",
                ["packages/chem_compute_core/src/chem_compute_core/"],
                "Object store fake tests prove content hash integrity and denied write behavior.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_core/tests -q"],
                "database_or_storage_write",
            ),
            task(
                "Implement vector index persistence boundary",
                "Add vector index write/read boundary for knowledge artifacts with provider registry and no-secret config.",
                ["packages/chem_compute_knowledge/src/chem_compute_knowledge/", "docs/execution/SOURCE_REGISTRY.md"],
                "Vector index fake tests prove writes require configured local profile or authorization.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_knowledge/tests -q"],
                "database_or_storage_write",
            ),
        ],
    },
    {
        "package_id": "SYS-P016",
        "title": "Operator CLI/API workflows",
        "status": "blocked",
        "depends_on": ["SYS-P010", "SYS-P011", "SYS-P012", "SYS-P013", "SYS-P015"],
        "parallel_with": ["SYS-P017"],
        "owner": "chem_compute_cli,cross_package",
        "source_anchors": [
            "03_执行与数据/13_chem-compute命令族目标映射.md:14",
            "03_执行与数据/04_网页与服务接口层.md:3",
            "03_执行与数据/09_入口动作映射_Web_API_CLI_Chat.md:3",
        ],
        "tasks": [
            task(
                "Audit CLI/API workflow gaps",
                "Map current CLI commands to mission creation, decision review, submit, monitor, evidence inspect, report, and recovery workflows.",
                ["packages/chem_compute_cli/src/chem_compute_cli/", "packages/chem_compute_cli/tests/"],
                "Audit lists missing commands, unsafe shortcuts, and output contract gaps.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_cli/tests -q"],
            ),
            task(
                "Implement mission and decision commands",
                "Add CLI/API surfaces for creating missions, reviewing research decisions, and compiling TaskGraphs.",
                ["packages/chem_compute_cli/src/chem_compute_cli/main.py"],
                "CLI tests cover mission creation and decision review without side effects.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_cli/tests -q"],
                "public_contract_change",
            ),
            task(
                "Implement submit, monitor, and cancel commands",
                "Expose authorized submit, queue monitor, log inspect, cancel, and artifact collect commands.",
                ["packages/chem_compute_cli/src/chem_compute_cli/main.py"],
                "CLI tests prove submit is denied without authorization and monitor works on fake runner.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_cli/tests -q"],
                "authorization_behavior",
            ),
            task(
                "Implement evidence and recovery commands",
                "Expose evidence inspect, report preview, repair admission, repair verify, and reentry commands.",
                ["packages/chem_compute_cli/src/chem_compute_cli/main.py"],
                "CLI tests cover evidence refs, negative result, and repair path outputs.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_cli/tests -q"],
            ),
        ],
    },
    {
        "package_id": "SYS-P017",
        "title": "Reports, projections, release decisions, and negative results",
        "status": "blocked",
        "depends_on": ["SYS-P004", "SYS-P016"],
        "parallel_with": ["SYS-P018"],
        "owner": "chem_compute_ops,chem_compute_knowledge",
        "source_anchors": [
            "03_执行与数据/05_报告_展示_结果资格边界.md:3",
            "07_附录/39_结果文案等级与禁止措辞模板.md:3",
            "07_附录/41_negative_result文案与结构模板.md:3",
        ],
        "tasks": [
            task(
                "Audit projection and report gaps",
                "Map current projection/report code to result levels, evidence levels, release decisions, and negative result structures.",
                ["packages/chem_compute_ops/src/chem_compute_ops/projection_surface.py", "packages/chem_compute_knowledge/src/chem_compute_knowledge/"],
                "Audit lists all overclaim risks and missing negative result paths.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_ops/tests/test_ops_projection_cli.py -q"],
            ),
            task(
                "Implement release decision gate",
                "Decide whether outputs can be draft, internal, publishable, rejected, or negative based on evidence package level.",
                ["packages/chem_compute_knowledge/src/chem_compute_knowledge/", "packages/chem_compute_ops/src/chem_compute_ops/"],
                "Tests prove weak evidence cannot become strong claims.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_knowledge/tests packages/chem_compute_ops/tests -q"],
            ),
            task(
                "Implement negative result surface",
                "Represent failed, inconclusive, rejected, and non-promotable results as first-class reportable outputs.",
                ["packages/chem_compute_ops/src/chem_compute_ops/projection_surface.py"],
                "Negative result tests preserve reason, evidence, and next action.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_ops/tests/test_ops_projection_cli.py -q"],
            ),
            task(
                "Implement final report projection",
                "Generate report/projection objects with authoritative refs, result wording level, source citations, and prohibited-phrase guard.",
                ["packages/chem_compute_ops/src/chem_compute_ops/projection_surface.py"],
                "Report tests reject wording that exceeds evidence level.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_ops/tests/test_ops_projection_cli.py -q"],
            ),
        ],
    },
    {
        "package_id": "SYS-P018",
        "title": "Production acceptance matrix and regression selectors",
        "status": "blocked",
        "depends_on": ["SYS-P010", "SYS-P011", "SYS-P012", "SYS-P013", "SYS-P017"],
        "parallel_with": ["SYS-P019"],
        "owner": "cross_package",
        "source_anchors": [
            "08_实施规格/07_ACCEPTANCE_TEST_MATRIX.yaml",
            "07_附录/19_示例payload库索引.md:3",
            "07_附录/40_合法引用关系示例.md:3",
        ],
        "tasks": [
            task(
                "Audit acceptance matrix gaps",
                "Map acceptance matrix rows to existing tests, missing selectors, fixture-only evidence, and production validation evidence.",
                ["docs/execution/TEST_EVIDENCE.md", "packages/*/tests/"],
                "Audit lists every missing production selector and every fixture-only selector.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\verify_repo_contracts.py"],
            ),
            task(
                "Build acceptance selector tool",
                "Add focused acceptance selector command for core, runner, VASP, Gaussian, MD, ML, campaign, CLI, and report paths.",
                ["tools/", "docs/execution/TEST_EVIDENCE.md"],
                "Selector lists and executes the intended focused checks without full-suite default.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\verify_repo_contracts.py"],
            ),
            task(
                "Complete fixture payload library",
                "Ensure e2e payloads cover VASP, Gaussian, MD, ML, campaign, report, negative result, and authorization denial cases.",
                ["packages/chem_compute_core/tests/", "packages/*/tests/fixtures/"],
                "Payload index tests prove every fixture has owner, expected behavior, and evidence level.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\run_focused_tests.py packages/chem_compute_core/tests/test_payload_library_index.py -q"],
            ),
            task(
                "Record acceptance evidence policy",
                "Document which selectors are fixture evidence, local smoke, authorized remote smoke, and production promotion evidence.",
                ["docs/execution/TEST_EVIDENCE.md", "docs/execution/CAPABILITY_REGISTRY.md"],
                "Ledgers distinguish fixture pass from production promotion.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\check_text_files.py docs\\execution\\TEST_EVIDENCE.md docs\\execution\\CAPABILITY_REGISTRY.md"],
            ),
        ],
    },
    {
        "package_id": "SYS-P019",
        "title": "Authorized real-compute validation wave",
        "status": "blocked",
        "depends_on": ["SYS-P018"],
        "parallel_with": [],
        "owner": "cross_package",
        "source_anchors": [
            "docs/14_REAL_COMPUTE_AUTHORIZATION.md",
            "07_附录/35_VASP吸附能端到端样例包.md:5",
            "07_附录/36_Gaussian机理端到端样例包.md:5",
            "07_附录/37_MD扩散系数端到端样例包.md:5",
            "07_附录/38_ML筛选与外部评估端到端样例包.md:13",
        ],
        "tasks": [
            task(
                "Prepare real-compute authorization packets",
                "Write separate authorization records for VASP, Gaussian, MD, and ML validation with budgets, commands, artifacts, and stop conditions.",
                ["examples/compute_authorizations/", "docs/execution/COMPUTE_RUN_REGISTRY.md"],
                "Authorization packets are complete and do not execute jobs.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\check_text_files.py docs\\execution\\COMPUTE_RUN_REGISTRY.md"],
                "real_compute_or_remote_mutation",
            ),
            task(
                "Run authorized VASP validation",
                "Submit or dry-run authorized VASP validation according to the authorization record and capture scheduler/artifact evidence.",
                ["docs/execution/COMPUTE_RUN_REGISTRY.md", "packages/chem_compute_vasp/"],
                "Registry records job id, commands, artifacts, outcome, resource usage, and stop condition.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\verify_repo_contracts.py"],
                "real_compute_or_remote_mutation",
            ),
            task(
                "Run authorized Gaussian validation",
                "Submit or dry-run authorized Gaussian validation according to the authorization record and capture scheduler/artifact evidence.",
                ["docs/execution/COMPUTE_RUN_REGISTRY.md", "packages/chem_compute_gaussian/"],
                "Registry records job id, commands, artifacts, outcome, resource usage, and stop condition.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\verify_repo_contracts.py"],
                "real_compute_or_remote_mutation",
            ),
            task(
                "Run authorized MD validation",
                "Submit or dry-run authorized MD validation according to the authorization record and capture scheduler/artifact evidence.",
                ["docs/execution/COMPUTE_RUN_REGISTRY.md", "packages/chem_compute_md/"],
                "Registry records job id, commands, artifacts, outcome, resource usage, and stop condition.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\verify_repo_contracts.py"],
                "real_compute_or_remote_mutation",
            ),
            task(
                "Run authorized ML validation",
                "Run authorized local or remote ML training/evaluation validation and capture model/evidence artifacts.",
                ["docs/execution/COMPUTE_RUN_REGISTRY.md", "packages/chem_compute_ml/"],
                "Registry records run id, commands, artifacts, outcome, resource usage, and stop condition.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\verify_repo_contracts.py"],
                "real_compute_or_remote_mutation",
            ),
        ],
    },
    {
        "package_id": "SYS-P020",
        "title": "Capability promotion and production readiness closeout",
        "status": "blocked",
        "depends_on": ["SYS-P019"],
        "parallel_with": [],
        "owner": "cross_package",
        "source_anchors": [
            "docs/execution/CAPABILITY_REGISTRY.md",
            "docs/execution/TEST_EVIDENCE.md",
            "07_附录/03_证据等级_结果等级_发布资格矩阵.md:3",
        ],
        "tasks": [
            task(
                "Audit promotion readiness",
                "Compare production validation evidence against capability registry promotion requirements and downstream usability claims.",
                ["docs/execution/CAPABILITY_REGISTRY.md", "docs/execution/TEST_EVIDENCE.md"],
                "Audit identifies promotable, blocked, and fixture-only capabilities.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\verify_repo_contracts.py"],
            ),
            task(
                "Promote eligible capabilities",
                "Update capability registry, interface/component registries, and ledgers only for capabilities with real evidence.",
                ["docs/execution/CAPABILITY_REGISTRY.md", "docs/execution/INTERFACE_REGISTRY.md", "docs/execution/COMPONENT_REGISTRY.md"],
                "No capability is marked dependable upstream without evidence link.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\verify_repo_contracts.py"],
                "capability_promotion",
            ),
            task(
                "Write production runbook",
                "Document operator workflow for mission creation, authorization, submit, monitor, recovery, report, and shutdown.",
                ["docs/execution/PRODUCTION_RUNBOOK.md"],
                "Runbook has commands, expected evidence, stop conditions, and rollback notes.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\check_text_files.py docs\\execution\\PRODUCTION_RUNBOOK.md"],
            ),
            task(
                "Close system completion plan",
                "Mark all SYS-P/SYS-T work complete only after evidence is recorded and repository contracts pass.",
                ["docs/execution/AGENT_SYSTEM_COMPLETION_PLAN.md", "docs/execution/AGENT_SYSTEM_COMPLETION_QUEUE.md"],
                "Final plan shows no open production tasks and cites commit/evidence for every batch.",
                ["B:\\Chem_Compute\\.venv-main\\Scripts\\python.exe tools\\verify_repo_contracts.py"],
            ),
        ],
    },
]


def build_queue() -> dict[str, Any]:
    tasks: list[dict[str, Any]] = []
    package_last_task: dict[str, str] = {}
    counter = 1
    for package in PACKAGES:
        previous_task_id = ""
        for index, raw_task in enumerate(package["tasks"], start=1):
            task_id = f"SYS-T{counter:04d}"
            if previous_task_id:
                depends_on_tasks = [previous_task_id]
            else:
                depends_on_tasks = [
                    package_last_task[dependency]
                    for dependency in package["depends_on"]
                    if dependency in package_last_task
                ]
            status = "available" if not depends_on_tasks and package["status"] == "available" and index == 1 else "blocked"
            tasks.append(
                {
                    "task_id": task_id,
                    "package_id": package["package_id"],
                    "package_title": package["title"],
                    "sequence_in_package": index,
                    "status": status,
                    "depends_on_tasks": depends_on_tasks,
                    "depends_on_packages": package["depends_on"] if index == 1 else [],
                    "parallel_with_packages": package["parallel_with"],
                    "owner": package["owner"],
                    "title": raw_task["title"],
                    "deliverable": raw_task["deliverable"],
                    "source_anchors": package["source_anchors"],
                    "target_files": raw_task["targets"],
                    "acceptance": raw_task["acceptance"],
                    "validation_commands": raw_task["validation"],
                    "hard_gate": raw_task["hard_gate"],
                    "claim": {
                        "claimed_by": "",
                        "claimed_at": "",
                        "completed_at": "",
                        "commit": "",
                    },
                }
            )
            previous_task_id = task_id
            counter += 1
        package_last_task[package["package_id"]] = previous_task_id
    return {
        "generated_at": datetime.now(UTC).replace(microsecond=0).isoformat(),
        "plan_kind": "human_curated_production_completion_queue",
        "claim_unit": "SYS-T####",
        "package_count": len(PACKAGES),
        "task_count": len(tasks),
        "available_task_ids": [task["task_id"] for task in tasks if task["status"] == "available"],
        "blocked_task_ids": [task["task_id"] for task in tasks if task["status"] == "blocked"],
        "packages": [
            {
                "package_id": package["package_id"],
                "title": package["title"],
                "status": package["status"],
                "depends_on": package["depends_on"],
                "parallel_with": package["parallel_with"],
                "owner": package["owner"],
                "source_anchors": package["source_anchors"],
                "task_ids": [
                    task["task_id"]
                    for task in tasks
                    if task["package_id"] == package["package_id"]
                ],
            }
            for package in PACKAGES
        ],
        "tasks": tasks,
    }


def md_cell(value: Any) -> str:
    if isinstance(value, list):
        text = "<br>".join(str(item) for item in value)
    else:
        text = str(value)
    return text.replace("|", "\\|").replace("\n", "<br>")


def render_markdown(queue: dict[str, Any]) -> str:
    lines = [
        "# Agent System Completion Queue",
        "",
        "This is the detailed claim queue for finishing the production system. It is human-curated by real capability delivery, not mechanically split from design headings.",
        "",
        f"- Generated: `{queue['generated_at']}`",
        f"- Claim unit: `{queue['claim_unit']}`",
        f"- Packages: `{queue['package_count']}`",
        f"- Tasks: `{queue['task_count']}`",
        f"- Available now: `{', '.join(queue['available_task_ids'])}`",
        "",
        "## Claim Rules",
        "",
        "- Claim a `SYS-T####` task, not a design section.",
        "- Continue within the same `SYS-P###` package when the next task depends only on the task you just completed and no hard gate is crossed.",
        "- Split immediately at real compute, remote mutation, public contract, scientific default, dependency adoption, authorization/security, or capability promotion gates.",
        "- Do not mark fixture, dry-run, preview, or ledger-only evidence as production completion unless the task acceptance says it is sufficient.",
        "",
        "## Package Flow",
        "",
        "| Package | Status | Depends On | Parallel With | Owner | Tasks | Source Anchors |",
        "|---|---|---|---|---|---|---|",
    ]
    for package in queue["packages"]:
        lines.append(
            "| "
            + " | ".join(
                [
                    md_cell(package["package_id"]),
                    md_cell(package["status"]),
                    md_cell(package["depends_on"] or "none"),
                    md_cell(package["parallel_with"] or "none"),
                    md_cell(package["owner"]),
                    md_cell(package["task_ids"]),
                    md_cell(package["source_anchors"]),
                ]
            )
            + " |"
        )
    lines.extend(["", "## Detailed Claim Queue", ""])
    for package in queue["packages"]:
        package_tasks = [
            task for task in queue["tasks"] if task["package_id"] == package["package_id"]
        ]
        lines.extend(
            [
                f"### {package['package_id']} - {package['title']}",
                "",
                f"- Depends on: `{', '.join(package['depends_on']) if package['depends_on'] else 'none'}`",
                f"- Parallel with: `{', '.join(package['parallel_with']) if package['parallel_with'] else 'none'}`",
                f"- Source anchors: `{'; '.join(package['source_anchors'])}`",
                "",
                "| Task | Status | Depends On | Owner | Deliverable | Targets | Acceptance | Validation | Hard Gate |",
                "|---|---|---|---|---|---|---|---|---|",
            ]
        )
        for task_item in package_tasks:
            lines.append(
                "| "
                + " | ".join(
                    [
                        md_cell(f"{task_item['task_id']} {task_item['title']}"),
                        md_cell(task_item["status"]),
                        md_cell(task_item["depends_on_tasks"] or task_item["depends_on_packages"] or "none"),
                        md_cell(task_item["owner"]),
                        md_cell(task_item["deliverable"]),
                        md_cell(task_item["target_files"]),
                        md_cell(task_item["acceptance"]),
                        md_cell(task_item["validation_commands"]),
                        md_cell(task_item["hard_gate"]),
                    ]
                )
                + " |"
            )
        lines.append("")
    return "\n".join(lines)


def write_queue(queue: dict[str, Any]) -> None:
    with OUT_JSON.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(queue, ensure_ascii=False, indent=2) + "\n")
    with OUT_MD.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(render_markdown(queue).rstrip() + "\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Inspect the checked-in system-completion queue. The JSON and Markdown "
            "queue files are human-maintained execution sources; static bootstrap data "
            "may overwrite them only with explicit operator intent."
        )
    )
    parser.add_argument(
        "--write-static-bootstrap",
        action="store_true",
        help="replace the queue from this legacy static bootstrap template",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="required with --write-static-bootstrap because it replaces claim state",
    )
    args = parser.parse_args(argv)

    if args.write_static_bootstrap:
        if not args.force:
            parser.error("--write-static-bootstrap requires --force")
        queue = build_queue()
        write_queue(queue)
        print(f"wrote {OUT_JSON}")
        print(f"wrote {OUT_MD}")
        print(f"tasks: {queue['task_count']}")
        return 0

    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
