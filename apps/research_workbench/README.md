# Local Research Workbench

This is the local web-workbench for Chem Compute. For a real read-only
projection, start the bundled loopback service from the repository root:

```bash
python tools/serve_research_workbench.py \
  --projection /path/to/project/projection.json \
  --static-root apps/research_workbench \
  --port 4173
```

The service binds to `127.0.0.1`, validates the projection schema, serves
`/health`, `/projection.json`, and `/events`, and never runs an engine or writes
authoritative task state. The page can still be opened directly for the embedded
fixture, but that view is explicitly labelled as demonstration data. The page
uses Plotly.js for scientific charts and 3Dmol.js for the structure viewer; the
application code owns only the workbench state, task aggregation, and links
between result points and source structures.

The page first checks the local service and then tries an optional
`projection.json` beside `index.html` using the
`chem_compute.ops.research_workbench.v1` schema. A connected service with a
missing or invalid projection shows an unavailable state; it does not silently
replace real work with the fixture. The service sends an update event when the
projection file changes, so partial results appear without generating a new page
or chart implementation.

The sidebar starts at “全部任务”. Selecting a task filters its figures, result
rows, and structures together. Optional `task_ids` on figures, series, points,
and structures identify ownership; a point's explicit ownership overrides its
container. Historical data without ownership remain visible under all tasks
with a notice. The operation adapter assigns stable engine/task identities and
keeps unrelated absolute-energy observations in separate figures. Ownership
alone does not establish scientific comparability or a shared reference state.

Incremental updates retain the selected task, expansion state, Plotly zoom and
legend state, and the camera for an unchanged structure. Removed tasks reset
the view to all tasks; a workspace change resets the previous selection. A
disconnected service marks retained data stale. When the chart CDN is
unavailable, native SVG retains missing categories and breaks lines at absent
values; it does not replace Plotly's interactive controls or SVG export.

The output layer follows publication-style figure conventions: a white figure
surface, explicit axis names and units, restrained line weights, direct state
labels, a stable series legend, and SVG export. The surrounding task navigation
is intentionally lightweight so it does not visually compete with the figure.
Additional result families should add a reusable renderer against the same
projection instead of generating page code per result.

Projection files should be produced by the project task/evidence pipeline. They
are a read-only presentation layer: `projection_state`, `stale`, `blockers`,
`warnings`, `evidence_refs`, `authoritative_refs`, and `qualification_ceiling`
must be shown as boundaries, not interpreted as scientific success or publication
approval.
