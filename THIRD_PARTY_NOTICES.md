# Third-Party Notices

This file records third-party code copied, vendored, or substantially derived into this repository.

## Custodian VASP error signatures (adapted subset)

The read-only VASP error-signature catalog in
`packages/chem_compute_vasp/src/chem_compute_vasp/custodian_vasp_signatures.py`
is adapted from `VaspErrorHandler.error_msgs` in Custodian's
`src/custodian/vasp/handlers.py`. The downloaded source declares version
2026.10.21 and MIT licensing in its `pyproject.toml`; its archive has no Git
metadata, so the source commit could not be verified. Upstream:
https://github.com/materialsproject/custodian . Only selected diagnostic
signatures are reused. Warning-only entries, process control, file mutation,
recovery handlers, and the rest of the Custodian framework are excluded.

The MIT License (MIT)

Copyright (c) 2011-2012 MIT & LBNL

Permission is hereby granted, free of charge, to any person obtaining a copy of
this software and associated documentation files (the "Software"), to deal in
the Software without restriction, including without limitation the rights to
use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of
the Software, and to permit persons to whom the Software is furnished to do so,
subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS
FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR
COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER
IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN
CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.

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
