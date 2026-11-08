---
source_id: src-0cc858d2ba699ba7
---

# NEB and transition states

## Prerequisites

- Relax both endpoints with the same method and confirm they are stable for the intended degrees of freedom.
- Establish atom mapping and a physically meaningful interpolation. Document any constrained atoms and fixed-cell assumption.
- Choose image count and optimizer/spring settings as a proposed baseline tied to path complexity; do not treat a tutorial number as universal.

## Acceptance

Return every image's energy and maximum force, path ordering, endpoint energies, image coordinates/hashes, and whether the highest image was rechecked as a first-order saddle (for example by an appropriate mode or frequency test). A completed path with a smooth-looking plot is not sufficient.

## Diagnostics

- An image below an endpoint, discontinuous path, or kinked atom mapping indicates interpolation or endpoint problems.
- If the barrier changes with image count or constraints, report the sensitivity rather than selecting a preferred number without evidence.
- Keep the cell fixed unless a variable-cell transition state is explicitly justified; the external executor decides how images are submitted.

## Improved dimer method and IRC

- The VASP improved dimer method is invoked with `IBRION=44` and requires a
  trial unstable direction appended to `POSCAR`. A vibrational calculation can
  provide that direction; use the mass-weighted eigenvector convention required
  by the current VASP documentation and preserve the mode-selection evidence.
- Inspect the `DIMER METHOD` block in `OUTCAR`. The dimer curvature should
  approach a negative value at a first-order saddle; a long sequence of positive
  curvatures is a diagnostic of a wrong initial direction or failed search, not
  evidence of a transition state.
- The documented implementation optimizes atomic positions and does not support
  lattice optimization (`ISIF>2`). Recheck the saddle with a mode/frequency
  calculation and distinguish one chemically meaningful imaginary mode from
  small translational artifacts.
- For an IRC or path-coordinate follow-up, retain the `IRCCAR`/`ICONST`
  definitions and direction/step settings. A path plot without continuity and
  endpoint checks is insufficient.

## Boundary

Drafting image directories and a plan does not itself authorize a launch. With user authorization, operate available execution tools to run NEB, submit a bounded array or perform bounded recovery under [execution-authorization.md](execution-authorization.md). Record exact job/array identities; cancellation may affect only authorized session-established jobs or array elements. Preserve image mapping, parent endpoint evidence and every recovery diff.
