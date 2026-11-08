---
title: Mironenko CO-Pt adsorption reference and site search
source_type: research_group_note
status: conditional
workflow: surface adsorption
versions: check source snapshot and exact installed VASP/tool build
applicability: conditional guidance for the named workflow
source_id: mironenko-adsorption-sites
url: https://mironenkogroup.web.illinois.edu/wiki/doku.php?id=vaspresources%3Asurface_adsorption_calculation
---

Source statements: The Mironenko group tutorial constructs an adsorption-energy cycle from the isolated CO, clean Pt(111) slab and CO-on-slab energies, obtains a bulk lattice reference, fixes selected lower layers, and explicitly recommends testing ontop, bridge, fcc and hcp starting sites for this surface. ASE vacuum in the example is specified on both sides of the centered slab.

Derived review checks: record the adsorption-energy sign convention and molecule count; compare all three references under compatible functional, PAW, cutoff, spin, dispersion, energy and smearing conventions. Test slab thickness, vacuum, lateral coverage and reference molecule cell. Keep initial site/orientation and final relaxed geometry together; a site can move into another basin.

The listed four sites are specific to FCC(111); other facets, steps, reconstructions and adsorbates require other candidates. The example lattice constant, 450 eV cutoff, layer count, height, fixed-z mask and numerical energies are not validated values for another system. Reconcile differences among its reference input examples before using the energy cycle.

Boundary: no ASE/VASP calculator or scheduler is invoked.

