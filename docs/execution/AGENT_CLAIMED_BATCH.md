# Claimed Batch PLAN-B016

- Status: `completed`
- Owner: `cross_package`
- Goal: Reconcile raw audits and stale index entries after implementation paths are stable.
- Depends on: `PLAN-B001, PLAN-B014`

## Source Anchors

- `07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/MCP_DEPENDENCY_DELTA_2026-06-23.json` (DESIGN-DOC-0121): DEPENDENCY DELTA 2026-06-23
- `07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/MCP_DEPENDENCY_DELTA_2026-06-23.md` (DESIGN-DOC-0122): DEPENDENCY DELTA 2026-06-23
  - line 5: lmdb 2.2.1
- `07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/MCP_DEPENDENCY_DELTA_2026-06-27.json` (DESIGN-DOC-0123): DEPENDENCY DELTA 2026-06-27
- `07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/MCP_DEPENDENCY_DELTA_2026-06-27.md` (DESIGN-DOC-0124): DEPENDENCY DELTA 2026-06-27
  - line 5: pyprocar dedicated env
  - line 13: main-python note
  - line 21: MiKTeX
  - line 27: main-python cclib
  - line 35: main-python Open Babel Python binding
  - line 44: yzw-cluster Gaussian utility smoke
  - line 52: main-python Gaussian/QC light helpers
  - line 60: optking dedicated QC env
- `07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/TOOL_AUDIT.md` (DESIGN-DOC-0125): tool audit raw: TOOL_AUDIT.md
  - line 8: How To Use This Document
  - line 12: High-Level Summary
  - line 25: Command Entry Points
  - line 70: D Drive Chemistry Tools
  - line 105: Python Environments
  - line 132: Language Runtimes
  - line 148: WSL Ubuntu
  - line 171: Codex Skills, Plugins, MCP, Apps
- `07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/chem-tools-bin.json` (DESIGN-DOC-0126): tool audit raw: chem-tools-bin.json
- `07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/chem-tools-inventory.json` (DESIGN-DOC-0127): tool audit raw: chem-tools-inventory.json
- `07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/cluster-yzw-audit.txt` (DESIGN-DOC-0128): tool audit raw: cluster-yzw-audit.txt
- `07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/codex-config-files.json` (DESIGN-DOC-0129): tool audit raw: codex-config-files.json
- `07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/codex-plugin-cache.json` (DESIGN-DOC-0130): tool audit raw: codex-plugin-cache.json
- `07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/codex-roots.json` (DESIGN-DOC-0131): tool audit raw: codex-roots.json
- `07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/codex-skills.json` (DESIGN-DOC-0132): tool audit raw: codex-skills.json
- `07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/language-runtime-versions.json` (DESIGN-DOC-0133): tool audit raw: language-runtime-versions.json
- `07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/python-envs-summary.json` (DESIGN-DOC-0134): tool audit raw: python-envs-summary.json
- `07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/python-envs-summary.txt` (DESIGN-DOC-0135): tool audit raw: python-envs-summary.txt
- `07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/python-freeze-main-python.txt` (DESIGN-DOC-0136): tool audit raw: python-freeze-main-python.txt
- `07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/python-packages-main-python.json` (DESIGN-DOC-0137): tool audit raw: python-packages-main-python.json
- `07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/windows-app-paths.json` (DESIGN-DOC-0138): tool audit raw: windows-app-paths.json
- `07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/windows-application-entrypoints-focused.json` (DESIGN-DOC-0139): tool audit raw: windows-application-entrypoints-focused.json
- `07_附录/08_本机_远端_Codex工具能力审计_2026-06-22/windows-application-entrypoints-summary.json` (DESIGN-DOC-0140): tool audit raw: windows-application-entrypoints-summary.json

## Validation

- `uv run pytest packages/chem_compute_core/tests/test_authoritative_state_models.py -q`
- `uv run pytest packages/chem_compute_core/tests/test_authorization_ticket.py -q`
- `uv run pytest packages/chem_compute_core/tests/test_artifact_provenance_receipt.py -q`
- `uv run pytest packages/chem_compute_campaign/tests/test_mission_service.py -q`
- `uv run pytest packages/chem_compute_lit/tests/test_source_route.py -q`
- `uv run pytest packages/chem_compute_ops/tests/test_repair_admission.py -q`
- `uv run pytest packages/chem_compute_knowledge/tests/test_evidence_and_claim_basics.py -q`
- `uv run pytest packages/chem_compute_ml/tests/test_dataset_freeze.py -q`
- `uv run pytest packages/chem_compute_vasp/tests/test_task_family_intake.py -q`
- `uv run pytest packages/chem_compute_gaussian/tests/test_route_preview.py -q`
- `uv run pytest packages/chem_compute_md/tests/test_backend_preview.py -q`
- `uv run pytest packages/chem_compute_vasp/tests/test_input_preview_compile.py -q`
