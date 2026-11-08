---
title: Restart state provenance MAGMOM ISTART LMAXMIX and MD CHGCAR
source_type: official
source_id: restart-state-provenance
status: conditional
workflow: output_assessment bands spin_u_soc convergence aimd
retrieved_at: 2026-10-18
url: https://www.vasp.at/wiki/index.php/ISTART
applicability: restart state changes, variable-cell continuation and fixed-density postprocessing
---

# 重启不只是文件存在：状态、基组与密度证据

## Magnetic restart / 磁性续算

Official MAGMOM distinguishes fresh starts from reading a magnetized WAVECAR/CHGCAR. On a magnetic restart MAGMOM controls symmetry rather than simply resetting local moments. Removing it can symmetrize away magnetization. Changing its values while reading an existing magnetized state is not proof of an independent magnetic start. A nonmagnetic CHGCAR followed by spin initialization is a distinct branch; document that density's absence of magnetization.

Inspect final local moments, density provenance and symmetry. Zero net moment does not mean nonmagnetic: AFM can have nonzero local moments. ISPIN=2 does not prove the intended order survived. ISYM=-1 does not eliminate spin-DFT local minima. Compare plausible starts with matched final settings without claiming an exhaustive ground-state search. Require parent spin/density, requested and interpreted MAGMOM/ISPIN/ISYM, final local moments with atom mapping, energies and applicable occupations. Never delete restart files automatically.

Source: https://www.vasp.at/wiki/index.php/MAGMOM .

## Constant basis versus constant cutoff / 基组续算

ISTART=1 rebuilds the plane-wave basis for the current cell/cutoff; ISTART=2 retains the previous basis even if cell or nominal ENCUT changed. Matching INCAR ENCUT alone does not prove matching effective basis. Invalid/missing WAVECAR can reset ISTART internally; inspect the actual output.

Two legitimate purposes differ: exact continuation of a variable-cell optimizer uses documented constant-basis restart semantics (ISTART=2); a new constant-cutoff reference, EOS comparison or Pulay-stress correction sequence rebuilds the basis as documented (ISTART=1), then tests stress/volume/energy convergence. Do not prescribe either value universally. Record purpose, cell/cutoff changes, actual restart acceptance and basis provenance. Preserving old settings can preserve an old Pulay error.

Sources: https://www.vasp.at/wiki/index.php/ISTART ; https://www.vasp.at/wiki/index.php/Volume_relaxation .

## PAW information in fixed-density bands / 固定密度能带

ICHARG=11 needs a preceding fully self-consistent charge density from a Brillouin-zone integration mesh, not merely a line-path density. CHGCAR contains PAW one-center occupancies only up to LMAXMIX used by its producer. Missing angular information can cause large DFT+U discrepancies. Official guidance uses 4 for d and 6 for f channels in relevant cases; verify actual pseudopotential channels.

Increasing LMAXMIX only in the consuming non-SCF run does not recreate omitted producer information. Review/regenerate the SCF producer if needed, with matched functional/U/spin and sufficient occupancies, before the band path. This producer requirement is inferred from the documented serialization limit. Do not replace hybrid/meta-GGA-specific workflows with a generic fixed-density recipe.

Sources: https://www.vasp.at/wiki/index.php/ICHARG ; https://www.vasp.at/wiki/index.php/CHGCAR .

## MD charge density / MD 抽帧后处理

Official CHGCAR documentation states that IBRION=0 writes an extrapolated density for continuation. It is not the self-consistent density of CONTCAR, and direct band-structure postprocessing after MD is warned against. Coordinate pairing cannot establish density validity.

For a snapshot, establish an appropriate self-consistent electronic reference at that fixed geometry and target analysis settings, then use it for bands/DOS or density analysis. Do not relax away the thermal snapshot unless that is the requested observable. Preserve time, geometry, ensemble and density-producer IDs. Source: https://www.vasp.at/wiki/index.php/CHGCAR .

Exact build/file support remains version scoped. These distinctions guide external execution, not authorization to run calculations.
