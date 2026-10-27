# 13 CLI Contract

## Single command family

All public commands are under:

```bash
chem-compute ...
```

Legacy CLIs are not supported.

## Command groups

```text
chem-compute version
chem-compute dev verify
chem-compute config show
chem-compute plugin list
chem-compute plugin inspect
chem-compute mission create
chem-compute decision review
chem-compute validate schema
chem-compute auth create-compute
chem-compute run submit
chem-compute run observe
chem-compute run logs
chem-compute run collect
chem-compute run cancel
chem-compute campaign plan
chem-compute campaign submit
chem-compute campaign status
chem-compute artifact register
chem-compute artifact inspect
chem-compute provenance trace
chem-compute knowledge ingest
chem-compute knowledge search
chem-compute hypothesis create
chem-compute hypothesis status
chem-compute claim review
chem-compute ops projection
chem-compute ops report
chem-compute ops repair-admit
chem-compute ops repair-verify
chem-compute ops repair-reenter
chem-compute ops health
```

插件发现命令使用当前仓库内置注册表，不执行 runner 或远端探测：

```bash
chem-compute plugin list
chem-compute plugin list --json
chem-compute plugin inspect --plugin-id PLUGIN_ID --json
chem-compute plugin inspect --json
```

`plugin list --json` 返回 `chem_compute.cli.plugin_inventory.v1`；单插件检查返回
`chem_compute.cli.plugin_inspect.v1`。这些输出只描述内置注册、引擎 family 和本地契约
能力，资格上限为 `engineering_validation`，并固定标记不可执行、未完成科学资格；它们
不能替代 runner、授权、科学门禁或 claim release。

## CLI rules

- CLI functions must be thin.
- CLI must call application services, not implement scientific logic.
- CLI output must support machine-readable JSON for automation.
- `chem-compute ops projection` must expose a read-only projection gap audit covering result level, evidence ceiling, release-decision gaps, overclaim risks, and negative-result structure gaps.
- `chem-compute ops report --projection FILE --static-root DIR --output NEW_HTML` exports a fixed local review snapshot using the existing workbench assets. It returns JSON with the output hash and source fingerprint, never overwrites existing files, follows no source references, preserves qualification/stale/partial-result boundaries, and performs no claim release or calculation. It is a presentation export, not an evidence-store write or scientific-publication route.
- Commands that may trigger real compute must require an authorization ID or authorization file.
- Commands must log provenance events when they mutate state.

## Exit codes

```text
0 success
1 generic failure
2 validation failure
3 authorization failure
4 infrastructure failure
5 scientific gate blocked
6 partial completion
```
