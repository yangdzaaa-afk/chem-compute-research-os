# Pymatgen NEB fixture derivative

Source: `materialsproject/pymatgen`, tag `v2026.5.4`, commit
`8495e941504cd5123701635b6572942c78d9589c`.

Upstream path:
`test-files/io/vasp/fixtures/neb_analysis/neb1/neb`.

License: MIT. The upstream license text is retained in
`UPSTREAM_LICENSE.txt`.

Derivation:

- Upstream images `00`, `02`, and `04` map to local images `00`, `01`, and
  `02`.
- Endpoint `POSCAR` files and the internal `CONTCAR` retain upstream structure
  bytes. The internal `CONTCAR` is also used as its required input `POSCAR`.
- Large `OUTCAR` files are reduced to the records required by pymatgen
  `Outcar` and `NEBAnalysis.from_dir`, while retaining the upstream final
  `energy(sigma->0)` values and internal tangent force.
- Minimal `INCAR`, `OSZICAR`, complete force blocks, and completion markers are
  added so the Chem Compute project provider can exercise its input and bounded
  observation contracts without running VASP.

Expected pymatgen `2026.5.4` replay:

- reaction coordinate: `(0.0, 1.3957038208243058, 2.792027063255357)`
- energies (eV): `(-255.97992669, -255.65472488, -255.98097765)`
- tangent forces (eV/A): `(0.0, 0.007216, 0.0)`

This fixture proves parser and adapter behavior only. It is not evidence of a
Chem Compute run, scientific convergence, or a publishable barrier.
