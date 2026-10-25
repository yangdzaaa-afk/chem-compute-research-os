# Local Research Workbench

This is the first local web-workbench slice for Chem Compute. Open `index.html`
in a browser, or serve this directory with any static HTTP server. The page uses
Plotly.js for scientific charts and 3Dmol.js for the structure viewer; the
application code owns only the workbench state, task aggregation, and links
between result points and source structures.

The page first tries to load an optional `projection.json` beside `index.html`
using the `chem_compute.ops.research_workbench.v1` schema. When the file or a
chart/structure library is unavailable, the page stays readable and falls back
to the embedded fixture or the result table. The page layout and reusable
chart code do not need to change when a real projection endpoint is added.

The output layer follows publication-style figure conventions: a white figure
surface, explicit axis names and units, restrained line weights, direct state
labels, a stable series legend, and SVG export. The surrounding task navigation
is intentionally lightweight so it does not visually compete with the figure.
Additional result families should add a reusable renderer against the same
projection instead of generating page code per result.
