const test = require("node:test");
const assert = require("node:assert/strict");
const scope = require("../task_scope.js");

test("output sources preserve exact hashes and reject paths or arbitrary payloads", () => {
  const files = scope.outputSources({ output_identity: {
    "OUTCAR": { sha256: "A".repeat(64), bytes: 19, local_path: "/secret" },
    "../private": { sha256: "b".repeat(64), bytes: 2 },
    "bad.log": { sha256: "not-a-digest" },
  } });
  assert.deepEqual(files, [{ name: "OUTCAR", sha256: "a".repeat(64), bytes: 19 }]);
  assert.deepEqual(scope.outputSources({}), []);
});

test("a real outage preserves last results and timestamp; embedded demo never becomes real history", () => {
  const previous = { projection_state: "live", updated_at: "previous-time", raw_results: [{ value: 1 }] };
  const fallback = { projection_state: "unavailable", raw_results: [] };
  const stale = scope.unavailableProjection(previous, fallback);
  assert.equal(stale.stale, true);
  assert.equal(stale.updated_at, "previous-time");
  assert.deepEqual(stale.raw_results, previous.raw_results);
  assert.equal(previous.stale, undefined);
  assert.equal(scope.unavailableProjection({ projection_state: "demo" }, fallback), fallback);
});

test("operation notices follow their task; legacy notices stay in all-task view", () => {
  const p = { tasks: [], blockers: ["failure-b"], warnings: ["warning-b"], next_actions: ["check-b"], notice_task_ids: ["b"] };
  assert.deepEqual(scope.selectProjection(p, "a").blockers, []);
  assert.deepEqual(scope.selectProjection(p, "b").warnings, ["warning-b"]);
  assert.deepEqual(scope.selectProjection({ ...p, notice_task_ids: [] }, "a").next_actions, []);
  assert.equal(scope.selectProjection(p, null), p);
});

test("old notes cannot describe a newly submitted run and missing source is explicit", () => {
  const task = { current_run_id: "run.2", stages: [{ result_note: { source_id: "run.1", recorded_at: "2026-10-25" } }] };
  assert.equal(scope.resultNote(task).historical, true);
  assert.equal(scope.resultNote({ ...task, current_run_id: "run.1" }).bound, true);
  assert.equal(scope.resultNote({ ...task, current_run_id: null }).bound, false);
  assert.equal(scope.resultNote({ stages: [] }).note, null);
});

test("numeric and operation rows stay available while repeated diagnostics use details", () => {
  assert.deepEqual(scope.resultRows({ raw_results: [{ type: "warning" }, { type: "blocker" }, { type: "energy" }, { type: "operation_status" }] }).map(item => item.type), ["energy", "operation_status"]);
});

const projection = {
  workspace_id: "project-a",
  tasks: [{ task_id: "a" }, { task_id: "b" }],
  energy_path: [{ point_id: "ea", task_ids: ["a"], structure_ref: { ref_id: "sa" } }],
  energy_series: [],
  structures: [{ structure_id: "sa" }, { structure_id: "sb", task_ids: ["b"] }],
  raw_results: [{ result_id: "ra", task_ids: ["a"] }, { result_id: "rb", task_ids: ["b"] }, { result_id: "legacy" }],
  figures: [
    { figure_id: "shared", series: [{ series_id: "s", points: [
      { point_id: "a", task_ids: ["a"], y: 1 },
      { point_id: "b", task_ids: ["b"], y: 2 },
      { point_id: "unknown", y: 3 },
    ] }] },
    { figure_id: "only-b", task_ids: ["b"], series: [{ series_id: "bs", points: [{ point_id: "bp", y: 2 }] }] },
    { figure_id: "legacy", series: [{ series_id: "ls", points: [{ point_id: "lp", y: 4 }] }] },
  ],
};

test("calculation identity survives changing operation sources; absent binding is unknown", () => {
  const task = { current_run_id: "query.2", current_calculation_id: "a", stages: [{ result_note: { source_id: "analyze.1", calculation_id: "a" } }] };
  assert.equal(scope.resultNote(task).bound, true);
  assert.equal(scope.resultNote(task).historical, false);
  assert.equal(scope.resultNote({ ...task, current_calculation_id: "b" }).historical, true);
  assert.equal(scope.resultNote({ ...task, current_calculation_id: null }).bound, false);
});

test("current, unknown and historical curves retain gaps and do not join across versions", () => {
  const p = { tasks: [{ task_id: "a", current_calculation_id: "new" }], energy_path: [
    { point_id: "one", task_ids: ["a"], calculation_id: "new", order: 0, relative_energy: 0 },
    { point_id: "two", task_ids: ["a"], calculation_id: "old", order: 1, relative_energy: 1 },
    { point_id: "three", task_ids: ["a"], calculation_id: "new", order: 2, relative_energy: 2 },
    { point_id: "four", task_ids: ["a"], order: 3, relative_energy: 3 },
  ], raw_results: [{ task_ids: ["a"], calculation_id: "old", type: "energy" }], figures: [] };
  const current = scope.selectResultVersion(p);
  assert.deepEqual(current.energy_series.find(s => s.series_id.endsWith(":current")).points.map(p => p.relative_energy), [0, null, 2, null]);
  assert.deepEqual(current.energy_series.find(s => s.series_id.endsWith(":unknown")).points.map(p => p.relative_energy), [null, null, null, 3]);
  assert.equal(current.raw_results.length, 0);
  const history = scope.selectResultVersion(p, "history");
  assert.deepEqual(history.energy_series[0].points.map(p => p.relative_energy), [null, 1, null, null]);
  assert.equal(history.raw_results[0].result_version, "historical");
  assert.equal(p.energy_path[1].relative_energy, 1);
});

test("shared figures evaluate per-point task and calculation bindings", () => {
  const p = { tasks: [{ task_id: "a", current_calculation_id: "a1" }, { task_id: "b", current_calculation_id: "b2" }], figures: [{ figure_id: "mixed", series: [{ series_id: "s", label: "s", points: [
    { point_id: "a", task_ids: ["a"], calculation_id: "a1", x: 0, y: 1 },
    { point_id: "b", task_ids: ["b"], calculation_id: "b1", x: 1, y: 2 },
  ] }] }] };
  const selected = scope.selectResultVersion(scope.selectProjection(p, "a"));
  assert.deepEqual(selected.figures[0].series[0].points.map(p => p.y), [1]);
  assert.equal(scope.selectResultVersion(scope.selectProjection(p, "b")).figures.length, 0);
  assert.equal(scope.selectResultVersion(scope.selectProjection(p, "b"), "history").figures[0].series[0].points[0].y, 2);
});

test("a task includes only bound results, shared points and referenced structures", () => {
  const selected = scope.selectProjection(projection, "a");
  assert.deepEqual(selected.raw_results.map(item => item.result_id), ["ra"]);
  assert.deepEqual(selected.figures.map(item => item.figure_id), ["shared"]);
  assert.deepEqual(selected.figures[0].series[0].points.map(item => item.point_id), ["a"]);
  assert.deepEqual(selected.structures.map(item => item.structure_id), ["sa"]);
  assert.equal(projection.figures[0].series[0].points.length, 3);
});

test("container ownership is inherited, explicit point ownership overrides it", () => {
  const selected = scope.selectProjection({ ...projection, figures: [{ figure_id: "mixed", task_ids: ["a"], series: [{ points: [
    { point_id: "inherited" }, { point_id: "override", task_ids: ["b"] },
  ] }] }] }, "a");
  assert.deepEqual(selected.figures[0].series[0].points.map(item => item.point_id), ["inherited"]);
});

test("all tasks retain legacy data and unknown tasks do not leak another task", () => {
  assert.equal(scope.selectProjection(projection, null), projection);
  const selected = scope.selectProjection(projection, "missing");
  for (const key of ["figures", "raw_results", "energy_path", "energy_series", "structures"]) assert.deepEqual(selected[key], []);
  assert.ok(scope.unassignedCount(projection) > 0);
});

test("refresh retains a live selection, deletion and workspace changes reset it", () => {
  const prior = { projection, selectedTask: "b", expandedTasks: new Set(["a", "b", "gone"]), selectedStructure: "sb" };
  assert.equal(scope.reconcileSelection(prior, projection).selectedTask, "b");
  assert.deepEqual([...scope.reconcileSelection(prior, projection).expandedTasks], ["a", "b"]);
  assert.equal(scope.reconcileSelection(prior, { ...projection, tasks: [{ task_id: "a" }] }).selectedTask, null);
  const changed = scope.reconcileSelection(prior, { ...projection, workspace_id: "project-b" });
  assert.equal(changed.selectedTask, null);
  assert.equal(changed.selectedStructure, null);
  assert.equal(changed.expandedTasks.size, 0);
});

test("structure refresh follows the latest observation of the viewed task without jumping to another task", () => {
  const initial = { structure_id: "initial-a", task_ids: ["a"], geometry_role: "initial" };
  const first = { structure_id: "first-a", task_ids: ["a"], geometry_role: "observed" };
  const second = { structure_id: "second-a", task_ids: ["a"], geometry_role: "observed" };
  const other = { structure_id: "latest-b", task_ids: ["b"], geometry_role: "observed" };
  assert.equal(scope.structureSelection([initial], null), initial.structure_id);
  assert.equal(scope.structureSelection([initial, first], initial.structure_id), first.structure_id);
  assert.equal(scope.structureSelection([initial, first, second, other], first.structure_id), second.structure_id);
  assert.equal(scope.structureSelection([initial, first, second, other], first.structure_id, false), first.structure_id);
  assert.equal(scope.structureSelection([second], first.structure_id, false), second.structure_id);
  assert.equal(scope.structureSelection([], first.structure_id), null);
});

test("structure choices distinguish repeated snapshots with a per-task sequence and latest marker", () => {
  const items = [
    { structure_id: "a1", label: "模型", task_ids: ["a"], geometry_role: "observed" },
    { structure_id: "b1", label: "其他模型", task_ids: ["b"], geometry_role: "observed" },
    { structure_id: "a2", label: "模型", task_ids: ["a"], geometry_role: "observed" },
  ];
  const labels = scope.structureChoices(items).map(item => item.choice_label);
  assert.match(labels[0], /观察 1/);
  assert.doesNotMatch(labels[0], /最新/);
  assert.match(labels[1], /观察 1 · 最新/);
  assert.match(labels[2], /观察 2 · 最新/);
  assert.equal(items[0].choice_label, undefined);
});
