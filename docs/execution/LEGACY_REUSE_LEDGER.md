# Legacy Reuse Ledger

This ledger records every meaningful reuse, adaptation, rejection, or behavioral migration from legacy repositories.

| ID | Date | Legacy path | Candidate summary | Class | New target | Action | Tests/fixtures | Coupling removed | Status | PR/task |
|---|---|---|---|---|---|---|---|---|---|---|
| LR-0000 | 2026-06-20 | legacy repository inventory | Ledger created to govern reusable tool extraction from legacy code while rejecting legacy workflow architecture | policy | docs | created policy and ledger | repository contract verification | n/a | accepted | bootstrap |
| LR-0001 | 2026-06-20 | `D:\SYSTEM\Desktop\codex-main\chemistry_programs` | Registered user-owned local legacy tool reference source for future inventory, behavior extraction, fixture migration, and reuse classification | source registration | docs / future package owners | documented source only; no code inspected or reused in this entry | none | no production dependency, imports, CLI, or architecture reused | accepted | TASK-0004 |

## Class legend

- A: direct adoption of isolated utility
- B: extract and adapt
- C: reimplement from behavior
- D: test oracle or fixture only
- E: reject as legacy architecture or duplicated infrastructure

## Required note format

```text
Legacy path:
Behavior reused:
Why it is valuable:
Alternatives compared:
Selected option and reason:
Rejected alternatives:
Why old architecture was not reused:
New package/component:
Validation evidence:
Remaining risk:
```
