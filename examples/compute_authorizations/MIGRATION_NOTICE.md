# Real Authorization Files Migration Notice

## Background

This directory previously contained real compute authorization tickets and execution records. These files have been migrated to an external evidence root to enforce the development directory boundary.

## Migration Date

2026-09-12

## Reason

Development workspace must not contain real authorization tickets, execution records, precheck hashes, or remote run artifacts. These files can contain:

- Actual cluster credentials and paths
- Real job IDs and resource usage
- Actual artifact hashes and collection receipts
- Sensitive infrastructure details

All real compute evidence must be written to an external `CHEM_COMPUTE_EVIDENCE_ROOT` directory (e.g., `B:\Chem_Compute\evidence`), never to the source repository.

## What Was Migrated

All files matching these patterns were moved:

- `auth.*.yaml` (real authorization tickets)
- `auth.*.execution.jsonl` (execution records)
- `task-*.json` (task deployment plans)
- Other execution artifacts

Total files migrated: See `real_auth_manifest.json` for the complete list with SHA-256 hashes.

## What Remains

This directory now contains only:

- Templates (e.g., `*_template.yaml`)
- Test fixtures (e.g., `TEST-AUTH-*.yaml`)
- Example configurations (e.g., `demo_allowed.yaml`)
- This migration notice
- `real_auth_manifest.json` (manifest of migrated files with hashes)

## External Evidence Root

Real authorization and execution records are now maintained in:

```
B:\Chem_Compute\evidence\
├── legacy-import\          # Migrated files from dev workspace
│   └── 20260912-dev-workspace-migration\
│       ├── real_auth_manifest.json
│       └── [all migrated files]
└── [future authorized runs]
```

## Enforcement

1. **Runtime check**: Real execution entrypoints now refuse to run unless `CHEM_COMPUTE_EVIDENCE_ROOT` is explicitly set.

2. **Test enforcement**: `tests/test_evidence_root_boundary.py` verifies that any attempt to write real authorization or execution records to repository directories fails.

3. **Git ignore**: `.gitignore` excludes `auth.*.yaml`, `auth.*.jsonl`, and related patterns while preserving templates and test fixtures.

## For Future Real Compute

Before running real VASP, Gaussian, MD, ML, SSH, SLURM, database writes, or object-store operations:

1. Set `CHEM_COMPUTE_EVIDENCE_ROOT` environment variable to an external directory
2. Create authorization ticket in that external root
3. Run compute; all evidence will be written to the external root
4. Reference the evidence by its external path in task logs and reports
5. **Never** copy real authorization or execution records back into the source repository

## Recovery

If you need to inspect the original migrated files:

1. Check `real_auth_manifest.json` for the filename and SHA-256 hash
2. Look in `B:\Chem_Compute\evidence\legacy-import\20260912-dev-workspace-migration\`
3. Verify the file hash matches the manifest before use
