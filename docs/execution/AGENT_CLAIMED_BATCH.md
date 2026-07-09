# Claimed Batch PLAN-B003

- Status: `completed`
- Owner: `chem_compute_knowledge`
- Goal: Bind local evidence and draft claims without releasing scientific claims.
- Depends on: `PLAN-B002`

## Source Anchors

- `06_治理与参考/19_知识库向量索引后端_SiliconFlow_Qwen3VL_2026-06-22.md` (DESIGN-DOC-0112): 知识库向量索引后端 SiliconFlow Qwen3VL 2026-06-22
  - line 3: 设计
  - line 5: 1. 是什么
  - line 14: 2. 为什么存在
  - line 20: 3. 负责什么
  - line 27: 4. 不负责什么
  - line 34: 5. 输入
  - line 41: 6. 输出
  - line 47: 7. authoritative state / refs
- `08_实施规格/04_SLICE_CARDS/SLICE-KNOW-001-evidence-and-claim-basics.md` (DESIGN-DOC-0195): SLICE-KNOW-001 evidence and claim basics
  - line 3: 设计
  - line 5: 1. 是什么
  - line 9: 2. 为什么存在
  - line 13: 3. 负责什么
  - line 18: 4. 不负责什么
  - line 22: 5. 输入
  - line 27: 6. 输出
  - line 31: 7. authoritative state / refs
- `08_实施规格/09_CODEX_SLICE_PROMPTS/PROMPT-SLICE-KNOW-001.md` (DESIGN-DOC-0211): PROMPT-SLICE-KNOW-001 — SLICE-KNOW-001 evidence and claim basics
  - line 5: 设计
  - line 7: 1. 是什么
  - line 11: 2. 为什么存在
  - line 16: 3. 负责什么
  - line 21: 4. 不负责什么
  - line 26: 执行清单
  - line 32: 可复制提示词
  - line 160: 验收记录

## Validation

- `uv run pytest packages/chem_compute_knowledge/tests/test_evidence_and_claim_basics.py -q`
- `uv run pytest packages/chem_compute_core/tests/test_artifact_provenance_receipt.py -q`
