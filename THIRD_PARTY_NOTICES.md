# Third-Party Notices

This file records third-party code copied, vendored, or substantially derived into this repository.

## 3Dmol.js 2.5.5

The unmodified official browser bundle is distributed under
`apps/research_workbench/vendor/3dmol/`. Source:
https://registry.npmjs.org/3dmol/-/3dmol-2.5.5.tgz ; upstream:
https://github.com/3dmol/3Dmol.js . Copyright (c) 2014, University of
Pittsburgh and contributors. License: BSD-3-Clause, including upstream's
GLmol (MIT option), Three.js and jQuery notices. The complete upstream
`LICENSE` and bundled notice are retained as `LICENSE.txt` and
`3Dmol-min.js.LICENSE.txt`. Declared dependency license references for
pako (MIT AND Zlib), upng-js, iobuffer and netcdfjs (MIT) are retained in
`DEPENDENCY_LICENSES.txt`; their reference versions do not attest to the
exact dependency versions inside the upstream compiled bundle.

`source.json` records the npm archive integrity and individual file hashes.
The report exporter embeds the same viewer and complete retained notices;
the portable payload includes these files. No JavaScript code is copied
into the project's own renderer or modified. User-authorized code reuse:
TASK-0314. The browser runtime requires WebGL; no npm or Python dependency
installation is required for this resource.

Dependencies used through package managers are tracked in `docs/execution/EXTERNAL_DEPENDENCY_REGISTRY.md`. Open-source reuse decisions are tracked in `docs/execution/OSS_REUSE_LEDGER.md`.
