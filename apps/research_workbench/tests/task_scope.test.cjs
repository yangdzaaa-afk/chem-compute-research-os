const test = require("node:test");
const assert = require("node:assert/strict");
const scope = require("../task_scope.js");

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
