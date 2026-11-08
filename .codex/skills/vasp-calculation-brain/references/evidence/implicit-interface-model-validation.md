---
title: Implicit interface model validation, PZC reference and ensemble comparison
source_id: implicit-interface-model-validation
source_type: method_paper
status: conditional
workflow: solvation surface free_energy
url: https://doi.org/10.1021/acs.chemrev.1c00675
applicability: metallic solid-liquid interfaces, implicit electrolyte, CHE and grand potential
---

# 隐式界面：参数、电位参考与系综的验收

Source: Ringe, Hörmann, Oberhofer and Reuter, *Implicit Solvation Methods for Catalysis at Electrified Interfaces*, Chem. Rev. 2022, 122, 10777–10820. DOI: 10.1021/acs.chemrev.1c00675. Page anchors below use the supplied 44-page PDF; printed page = PDF page + 10776. These are method-level findings from a 2022 review, not evidence of the capabilities of a particular current VASPsol build. Review the implementation separately via [vaspsol-boundary-and-convergence.md](vaspsol-boundary-and-convergence.md).

## Parameter transferability / 参数迁移、空腔与双电层

Sections 2.1, 2.6 (PDF pp.6,18,20; printed 10782,10794,10796): dielectric response, non-electrostatic contributions and ionic response have distinct parameters. Molecular solvation fitting does not establish accuracy for extended metallic interfaces. Terms proportional to cavity volume can spuriously depend on substrate thickness; small chemically narrow training sets can overfit even a few parameters. Fitting neutral solutes does not validate ions, and infinite-dilution solvation data does not calibrate all finite-concentration electrolyte physics.

Derived calculation guidance: record model/parameter provenance and intended chemical domain, cavity definition, non-electrostatic terms, ionic exclusion/Stern model and electrolyte conditions. Test the target observable against parameter variation and relevant interface reference data where available; do not merely set the bulk dielectric constant and declare specific-ion accuracy. Distinguish a well-behaved countercharge model from validated quantitative solvation. Specific adsorption, directed hydrogen bonding and solvent-mediated reaction coordinates may require explicit species/configurational sampling; adding one water molecule alone does not demonstrate such convergence (PDF p.6).

## PZC and potential reference / 零电荷电位、SHE、RHE

Section 3.2 (PDF p.24; printed 10800): the PZC of an assumed pristine interface is not obtained on the experimental absolute scale merely by substituting an implicit-solvent potential plateau for vacuum. The implicit solvent–vacuum alignment is a separate issue; explicit-water inner-potential shifts are not automatically the implicit-model shift. A fitted reference offset is calibration, not independent validation. Relative PZC trends can cancel a common reference shift, while absolute accuracy remains unestablished. Specific adsorption can change the assumed pristine interface.

Require the potential zero, sign/units, electrode scale, pH/temperature convention, reference offset and calibration provenance. Do not insert a universal vacuum-to-SHE number without identifying its convention. Section 3.3 (PDF p.26; printed 10802) distinguishes the CHE reservoir relation on SHE/RHE scales from a self-consistently charged interface: its basic PZC-density approximation yields only the corresponding Nernstian pH dependence. This does not establish that a real interface has no additional pH or cation effects.

## Constant potential, charge and thermodynamic potential / 恒电位与恒电荷

Section 3.5 (PDF pp.29–30; printed 10805–10806), equations 46–48: determine electron number for a target potential with a consistent reference, then compare the appropriate fixed-composition grand potentials at that same potential. In conventional thermodynamic notation the electron Legendre term is −μ_e N_e; with μ_e=−eΦ this becomes +eΦ N_e. This notation is an explanation, not a universal correction to a VASP output column: establish which electrolyte/electron reservoir terms the implementation already includes to prevent double counting. Other exchanged species need their own chemical-potential terms and stoichiometric bookkeeping.

A set of fixed-electron-number calculations can support a potential-dependent interpolation/Legendre construction if charge–potential and energy data resolve the target range and the reference/model are consistent. Direct comparison at equal NELECT is insufficient. Equal excess surface charge also need not imply equal potential after adsorption changes the PZC. Constant-charge approximations can exploit error cancellation but are quantitatively distinct at finite coverage/cell size; their equivalence in a dilute thermodynamic limit does not prove equivalence for a practical cell. Require charge definition, coverage/lateral size, potential mismatch, model uncertainty and interpolation checks before making that approximation. Do not forbid all fixed-charge studies or claim only one patch can establish a valid thermodynamic construction.

Section 3.1 (PDF p.23; printed 10799): candidate-based ab initio thermodynamics identifies the minimum only in the sampled composition/structure space. Geometry relaxation cannot discover omitted compositions. For a surface Pourbaix or stable-intermediate claim return candidate compositions/coverages, chemical reservoirs, ensemble, sampling omissions and comparable free-energy evidence; qualify equilibrium claims accordingly.

Minimum returned evidence: implementation/model and parameter provenance; potential scale/offset; charge–potential data and chosen ensemble; energy-column/reservoir accounting; candidate coverage/composition ledger; convergence and uncertainty for the claimed observable.
