# Legacy Reuse Ledger

This ledger records every meaningful reuse, adaptation, rejection, or behavioral migration from legacy repositories.

| ID | Date | Legacy path | Candidate summary | Class | New target | Action | Tests/fixtures | Coupling removed | Status | PR/task |
|---|---|---|---|---|---|---|---|---|---|---|
| LR-0000 | 2026-06-20 | legacy repository inventory | Ledger created to govern reusable tool extraction from legacy code while rejecting legacy workflow architecture | policy | docs | created policy and ledger | repository contract verification | n/a | accepted | bootstrap |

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
Why old architecture was not reused:
New package/component:
Validation evidence:
Remaining risk:
```
