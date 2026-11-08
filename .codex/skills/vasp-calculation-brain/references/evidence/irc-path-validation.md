---
title: Intrinsic reaction coordinate path validation
source_id: irc-path-validation
source_type: official_guideline_plus_inferred
status: conditional
workflow: neb advanced_md
versions: VASP version/build dependent
url: https://vasp.at/wiki/Intrinsic-reaction-coordinate_calculations
applicability: VASP IRC following from a verified transition state at fixed cell shape
tags: IRC IRCCAR IRC_DIRECTION IRC_STOP IRC_VNORM0 transition state connectivity
---

# IRC：从鞍点核实反应路径

Reviewed 2026-10-24 against the VASP Wiki [Intrinsic reaction coordinate calculations](https://vasp.at/wiki/Intrinsic-reaction-coordinate_calculations). Treat the tag availability and behavior as build/version-specific and verify the installed executable's documentation.

IRC starts from a well-relaxed transition state and follows its unstable vibrational direction. A complete connection requires two independent branches, `IRC_DIRECTION=1` and `IRC_DIRECTION=-1`. Before interpreting the path, verify the starting structure, selected unstable eigenvector, atom mapping, and that the two endpoints correspond to the intended chemical basins. A path that merely moves downhill is not proof that the chosen saddle connects the desired reactant and product.

The VASP documentation states that this implementation uses a fixed cell shape (`ISIF=2`) and requires a tightly optimized saddle. `IRC_STOP` counts consecutive steps with monotonically increasing energy; a value that is too small can stop near the saddle because of numerical noise, so the documentation recommends a value greater than 1. `IRC_VNORM0` controls the velocity norm: smaller values follow the ideal IRC more closely but require more ionic steps. These are documented relationships, not universal parameter values; converge the path resolution for the intended system and build.

Acceptance requires both directions, step-linked structures and energies, mode/sign provenance, continuity, and chemically checked endpoints. If the endpoints are not stable minima or the two branches do not lead to the intended states, return to the saddle or reaction-coordinate definition. Distinguish a zero-temperature IRC path from a finite-temperature dynamical dividing surface: IRC does not replace a committor test when the claim is about finite-temperature reaction-coordinate quality.

## Minimum returned evidence

- VASP version/build and effective IRC-related tags.
- Parent saddle geometry, force convergence, unstable mode/eigenvector, and direction convention.
- Complete positive and negative branch structure/energy records and termination reason.
- Endpoint identity and stability evidence, plus path-continuity review.
- Fixed-cell assumption and any limitations on interpreting this path as finite-temperature kinetics.

