from __future__ import annotations

import json
import sqlite3
import sys
from importlib.machinery import SourceFileLoader
from pathlib import Path
from types import ModuleType
from typing import Any, cast

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[3]


def load_design_kb() -> Any:
    script_path = ROOT / "tools" / "design_kb.py"
    loader = SourceFileLoader("design_kb_for_tests", str(script_path))
    module = ModuleType(loader.name)
    module.__file__ = str(script_path)
    sys.modules[loader.name] = module
    loader.exec_module(module)
    return cast(Any, module)


def write_doc_tree(root: Path) -> Path:
    docs = root / "design"
    (docs / "08_实施规格" / "09_CODEX_SLICE_PROMPTS").mkdir(parents=True)
    (docs / "06_治理与参考").mkdir(parents=True)
    (docs / "07_附录" / "08_本机_远端_Codex工具能力审计_2026-06-22").mkdir(parents=True)
    (docs / "08_实施规格" / "09_CODEX_SLICE_PROMPTS" / "PROMPT-SLICE-VASP-001.md").write_text(
        "# PROMPT-SLICE-VASP-001\n\n"
        "## 设计\n\nVASP task family intake must query tool audit and OSS before code.\n\n"
        "## 执行清单\n\n- [ ] use local tools first\n\n"
        "## 验收记录\n\nfixture only, no final success.\n",
        encoding="utf-8",
    )
    (docs / "06_治理与参考" / "18_本机远端工具能力底图_2026-06-22.md").write_text(
        "# 本机远端工具能力底图 2026-06-22\n\n"
        "## 设计\n\nVASP, Gaussian, WSL, Windows wrapper, yzw-cluster, module load.\n\n"
        "## 执行清单\n\n- [x] tool audit copied\n\n"
        "## 验收记录\n\nraw files indexed.\n",
        encoding="utf-8",
    )
    (
        docs / "07_附录" / "08_本机_远端_Codex工具能力审计_2026-06-22" / "cluster-yzw-audit.txt"
    ).write_text(
        "VASP/6.2.1 Gaussian/16.A03 Slurm module load VASP\n",
        encoding="utf-8",
    )
    (
        docs
        / "07_附录"
        / "08_本机_远端_Codex工具能力审计_2026-06-22"
        / "windows-application-entrypoints.json"
    ).write_text(
        json.dumps({"entries": ["x" * 250_000]}),
        encoding="utf-8",
    )
    docs_index = {
        "documents": [
            {
                "doc_id": "doc.prompt.vasp001",
                "path": "08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-VASP-001.md",
                "display_path": "08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-VASP-001.md",
                "title": "PROMPT-SLICE-VASP-001",
                "layer": "08_实施规格",
                "owner": "chem_compute_vasp",
                "capability_refs": ["capability.vasp.task_family_intake"],
                "slice_refs": ["SLICE-VASP-001"],
                "keywords": ["VASP", "prompt"],
                "chunk_priority": "P0",
                "update_policy": "test",
            },
            {
                "doc_id": "doc.tool.map",
                "path": "06_治理与参考/18_本机远端工具能力底图_2026-06-22.md",
                "display_path": "06_治理与参考/18_本机远端工具能力底图_2026-06-22.md",
                "title": "tool map",
                "layer": "06_治理与参考",
                "owner": "cross_package",
                "capability_refs": ["capability.tooling.local_remote_capability_map"],
                "slice_refs": [],
                "keywords": ["tool", "VASP"],
                "chunk_priority": "P0",
                "update_policy": "test",
            },
            {
                "doc_id": "doc.cluster.audit",
                "path": "07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/cluster-yzw-audit.txt",
                "display_path": "07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/cluster-yzw-audit.txt",
                "title": "cluster audit",
                "layer": "07_附录",
                "owner": "cross_package",
                "capability_refs": ["capability.tooling.local_remote_capability_map"],
                "slice_refs": [],
                "keywords": ["cluster", "VASP"],
                "chunk_priority": "P1",
                "update_policy": "test",
            },
            {
                "doc_id": "doc.large.raw",
                "path": "07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/windows-application-entrypoints.json",
                "display_path": "07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/windows-application-entrypoints.json",
                "title": "large raw",
                "layer": "07_附录",
                "owner": "cross_package",
                "capability_refs": ["capability.tooling.local_remote_capability_map"],
                "slice_refs": [],
                "keywords": ["Windows"],
                "chunk_priority": "P3_raw_large",
                "update_policy": "test",
            },
            {
                "doc_id": "doc.39661c9bb1d9",
                "path": "DOC_INDEX.yaml",
                "display_path": "DOC_INDEX.yaml",
                "title": "DOC_INDEX",
                "layer": "root",
                "owner": "cross_package",
                "capability_refs": [],
                "slice_refs": [],
                "keywords": ["DOC_INDEX"],
                "chunk_priority": "P0",
                "update_policy": "test",
            },
        ]
    }
    (docs / "DOC_INDEX.yaml").write_text(
        yaml.safe_dump(docs_index, allow_unicode=True), encoding="utf-8"
    )
    return docs


def test_offline_index_query_and_slice_gate(tmp_path: Path) -> None:
    design_kb = load_design_kb()
    docs = write_doc_tree(tmp_path)
    db_path = tmp_path / "design_kb.sqlite"

    design_kb.index_design_tree(
        docs_root=docs,
        db_path=db_path,
        provider="offline",
        model="offline-test",
        include_large_raw=False,
        include_priorities={"P0", "P1", "P2", "P2_raw"},
        progress=False,
    )

    with sqlite3.connect(db_path) as conn:
        chunk_count = conn.execute("select count(*) from chunks").fetchone()[0]
        raw_large_count = conn.execute(
            "select count(*) from chunks where path like '%windows-application-entrypoints.json'"
        ).fetchone()[0]

    assert chunk_count >= 3
    assert raw_large_count == 0

    results = design_kb.query_design_kb(
        db_path=db_path,
        query="VASP yzw-cluster module load",
        provider="offline",
        model="offline-test",
        top_k=3,
    )

    assert results[0].score > 0
    assert any("cluster-yzw-audit.txt" in result.path for result in results)

    verification = design_kb.verify_design_kb(
        docs_root=docs,
        db_path=db_path,
        expected_provider="offline",
        expected_model="offline-test",
    )

    assert verification["status"] == "ready"
    assert verification["db"]["chunk_count"] == chunk_count
    assert verification["missing_doc_paths"] == []

    with sqlite3.connect(db_path) as conn:
        conn.execute("update metadata set value = ? where key = 'document_count'", ("999",))

    stale_verification = design_kb.verify_design_kb(
        docs_root=docs,
        db_path=db_path,
        expected_provider="offline",
        expected_model="offline-test",
    )

    assert stale_verification["status"] == "not_ready"
    assert "metadata_document_count_mismatch" in stale_verification["problems"]

    gate = design_kb.build_slice_gate_report(
        db_path=db_path,
        slice_id="SLICE-VASP-001",
        provider="offline",
        model="offline-test",
        top_k=5,
    )

    assert gate["slice_id"] == "SLICE-VASP-001"
    assert gate["status"] == "retrieval_gate_ready"
    assert gate["must_read"]
    assert gate["search_checks"]["tooling_query"]["results"]
    assert gate["search_checks"]["oss_query"]["results"]
    assert gate["boundaries"]["not_capability_promotion"] is True


def test_incremental_refresh_embeds_only_changed_documents(tmp_path: Path) -> None:
    design_kb = load_design_kb()
    docs = write_doc_tree(tmp_path)
    db_path = tmp_path / "design_kb.sqlite"
    include_priorities = {"P0", "P1", "P2", "P2_raw"}

    full = design_kb.index_design_tree(
        docs_root=docs,
        db_path=db_path,
        provider="offline",
        model="offline-test",
        include_large_raw=False,
        include_priorities=include_priorities,
        progress=False,
    )
    assert full["chunks"] > 0

    unchanged = design_kb.incremental_index_design_tree(
        docs_root=docs,
        db_path=db_path,
        provider="offline",
        model="offline-test",
        include_large_raw=False,
        include_priorities=include_priorities,
        progress=False,
    )

    assert unchanged["index_mode"] == "incremental"
    assert unchanged["changed_paths"] == []
    assert unchanged["removed_paths"] == []
    assert unchanged["embedded_chunks"] == 0

    target = docs / "06_治理与参考" / "18_本机远端工具能力底图_2026-06-22.md"
    target.write_text(
        target.read_text(encoding="utf-8") + "\n增量刷新只应重算这个文件。\n",
        encoding="utf-8",
    )

    changed = design_kb.incremental_index_design_tree(
        docs_root=docs,
        db_path=db_path,
        provider="offline",
        model="offline-test",
        include_large_raw=False,
        include_priorities=include_priorities,
        progress=False,
    )

    assert changed["changed_paths"] == ["06_治理与参考/18_本机远端工具能力底图_2026-06-22.md"]
    assert changed["removed_paths"] == []
    assert changed["embedded_chunks"] >= 1
    assert changed["embedded_chunks"] < full["chunks"]
    assert changed["db_chunks"] >= full["chunks"]


def test_incremental_refresh_without_changes_does_not_call_embedding_provider(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    design_kb = load_design_kb()
    docs = write_doc_tree(tmp_path)
    db_path = tmp_path / "design_kb.sqlite"
    include_priorities = {"P0", "P1", "P2", "P2_raw"}

    design_kb.index_design_tree(
        docs_root=docs,
        db_path=db_path,
        provider="offline",
        model="offline-test",
        include_large_raw=False,
        include_priorities=include_priorities,
        progress=False,
    )

    def fail_if_called(*args: object, **kwargs: object) -> object:
        raise AssertionError("unchanged incremental refresh should not call embedding provider")

    monkeypatch.setattr(design_kb, "get_embedding_provider", fail_if_called)

    unchanged = design_kb.incremental_index_design_tree(
        docs_root=docs,
        db_path=db_path,
        provider="offline",
        model="offline-test",
        include_large_raw=False,
        include_priorities=include_priorities,
        progress=False,
    )

    assert unchanged["changed_paths"] == []
    assert unchanged["embedded_chunks"] == 0


def test_lexical_query_does_not_call_embedding_provider(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    design_kb = load_design_kb()
    docs = write_doc_tree(tmp_path)
    db_path = tmp_path / "design_kb.sqlite"

    design_kb.index_design_tree(
        docs_root=docs,
        db_path=db_path,
        provider="offline",
        model="offline-test",
        include_large_raw=False,
        include_priorities={"P0", "P1", "P2", "P2_raw"},
        progress=False,
    )

    def fail_if_called(*args: object, **kwargs: object) -> object:
        raise AssertionError("lexical query should not call embedding provider")

    monkeypatch.setattr(design_kb, "get_embedding_provider", fail_if_called)

    results = design_kb.query_design_kb(
        db_path=db_path,
        query="VASP yzw-cluster module load",
        provider="siliconflow",
        model="Qwen/Qwen3-VL-Embedding-8B",
        top_k=3,
        query_mode="lexical",
    )

    assert results
    assert any("cluster-yzw-audit.txt" in result.path for result in results)


def test_index_fails_when_doc_index_path_is_missing(tmp_path: Path) -> None:
    design_kb = load_design_kb()
    docs = write_doc_tree(tmp_path)
    index_path = docs / "DOC_INDEX.yaml"
    index_data = yaml.safe_load(index_path.read_text(encoding="utf-8"))
    index_data["documents"].append(
        {
            "doc_id": "doc.missing",
            "path": "missing/file.md",
            "title": "missing",
            "layer": "test",
            "owner": "test",
            "chunk_priority": "P0",
        }
    )
    index_path.write_text(yaml.safe_dump(index_data, allow_unicode=True), encoding="utf-8")

    with pytest.raises(SystemExit, match=r"DOC_INDEX\.yaml contains missing paths"):
        design_kb.index_design_tree(
            docs_root=docs,
            db_path=tmp_path / "design_kb.sqlite",
            provider="offline",
            model="offline-test",
            include_large_raw=False,
            include_priorities={"P0"},
            progress=False,
        )


def test_verify_and_index_detect_unindexed_documents_then_refresh_fixes_them(
    tmp_path: Path,
) -> None:
    design_kb = load_design_kb()
    docs = write_doc_tree(tmp_path)
    new_doc = docs / "02_控制与编排" / "10_科研调研_方案生成_方法参数决策层.md"
    new_doc.parent.mkdir(parents=True)
    new_doc.write_text(
        "# 科研调研 方案生成 方法参数决策层\n\n"
        "ResearchDecisionPackage MethodDecision ModelingDecision ParameterDecisionSet.\n",
        encoding="utf-8",
    )

    stale_verification = design_kb.verify_design_kb(
        docs_root=docs,
        db_path=tmp_path / "missing.sqlite",
        expected_provider="offline",
        expected_model="offline-test",
    )

    assert stale_verification["status"] == "not_ready"
    assert "doc_index_unindexed_paths" in stale_verification["problems"]
    assert (
        "02_控制与编排/10_科研调研_方案生成_方法参数决策层.md"
        in stale_verification["unindexed_doc_paths"]
    )

    with pytest.raises(SystemExit, match=r"DOC_INDEX\.yaml is stale"):
        design_kb.index_design_tree(
            docs_root=docs,
            db_path=tmp_path / "design_kb.sqlite",
            provider="offline",
            model="offline-test",
            include_large_raw=False,
            include_priorities={"P0"},
            progress=False,
        )

    refresh_summary = design_kb.refresh_doc_index(docs_root=docs)

    assert refresh_summary["documents"] == 6
    assert refresh_summary["added_paths"] == [
        "02_控制与编排/10_科研调研_方案生成_方法参数决策层.md"
    ]

    refreshed_records = design_kb.load_doc_index(docs)
    refreshed_paths = {record.path for record in refreshed_records}
    refreshed_new_doc = next(
        record
        for record in refreshed_records
        if record.path == "02_控制与编排/10_科研调研_方案生成_方法参数决策层.md"
    )

    assert "02_控制与编排/10_科研调研_方案生成_方法参数决策层.md" in refreshed_paths
    assert refreshed_new_doc.owner == "chem_compute_campaign"
    assert refreshed_new_doc.chunk_priority == "P0"
    assert "ResearchDecisionPackage" in refreshed_new_doc.keywords

    db_path = tmp_path / "design_kb.sqlite"
    design_kb.index_design_tree(
        docs_root=docs,
        db_path=db_path,
        provider="offline",
        model="offline-test",
        include_large_raw=False,
        include_priorities={"P0", "P1"},
        progress=False,
    )
    ready_verification = design_kb.verify_design_kb(
        docs_root=docs,
        db_path=db_path,
        expected_provider="offline",
        expected_model="offline-test",
    )

    assert ready_verification["status"] == "ready"
    assert ready_verification["unindexed_doc_paths"] == []


def test_slice_gate_blocks_unknown_slice_without_embedding_call(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    design_kb = load_design_kb()
    docs = write_doc_tree(tmp_path)
    db_path = tmp_path / "design_kb.sqlite"
    design_kb.index_design_tree(
        docs_root=docs,
        db_path=db_path,
        provider="offline",
        model="offline-test",
        include_large_raw=False,
        include_priorities={"P0", "P1"},
        progress=False,
    )

    def fail_if_called(*args: object, **kwargs: object) -> object:
        raise AssertionError("unknown slice gate should not call the embedding provider")

    monkeypatch.setattr(design_kb, "get_embedding_provider", fail_if_called)

    gate = design_kb.build_slice_gate_report(
        db_path=db_path,
        slice_id="SLICE-UNKNOWN-999",
        provider="offline",
        model="offline-test",
        top_k=5,
    )

    assert gate["status"] == "retrieval_gate_blocked_unknown_slice"
    assert gate["must_read"] == []
    assert gate["search_checks"] == {}


def test_siliconflow_provider_requires_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    design_kb = load_design_kb()
    monkeypatch.delenv("SILICONFLOW_API_KEY", raising=False)

    with pytest.raises(SystemExit, match="SILICONFLOW_API_KEY"):
        design_kb.get_embedding_provider(provider="siliconflow", model="Qwen/Qwen3-VL-Embedding-8B")
