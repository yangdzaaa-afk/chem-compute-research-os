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
chem-compute ops repair-admit
chem-compute ops repair-verify
chem-compute ops repair-reenter
chem-compute ops health
```

## CLI rules

- CLI functions must be thin.
- CLI must call application services, not implement scientific logic.
- CLI output must support machine-readable JSON for automation.
- `chem-compute ops projection` must expose a read-only projection gap audit covering result level, evidence ceiling, release-decision gaps, overclaim risks, and negative-result structure gaps.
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
