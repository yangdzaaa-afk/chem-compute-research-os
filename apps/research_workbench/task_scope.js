/* Task ownership is display scope, not evidence of scientific comparability. */
const WorkbenchTaskScope = (() => {
  function owners(item, inherited = []) {
    const explicit = Array.isArray(item?.task_ids) ? item.task_ids.filter(id => typeof id === "string" && id) : [];
    return explicit.length ? explicit : inherited;
  }

  function filterSeries(series, taskId, inherited = []) {
    return (series || []).flatMap(item => {
      const bound = owners(item, inherited);
      const points = (item.points || []).filter(point => owners(point, bound).includes(taskId));
      return points.length || (!item.points?.length && bound.includes(taskId)) ? [{ ...item, points }] : [];
    });
  }

  function selectProjection(projection, taskId) {
    if (!taskId) return projection;
    const energy_path = (projection.energy_path || []).filter(item => owners(item).includes(taskId));
    const energy_series = filterSeries(projection.energy_series, taskId);
    const figures = (projection.figures || []).flatMap(item => {
      const series = filterSeries(item.series, taskId, owners(item));
      return series.length ? [{ ...item, series }] : [];
    });
    const raw_results = (projection.raw_results || []).filter(item => owners(item).includes(taskId));
    const referenced = new Set([...energy_path, ...energy_series.flatMap(item => item.points), ...raw_results]
      .map(item => item.structure_ref?.ref_id).filter(Boolean));
    const structures = (projection.structures || []).filter(item => owners(item).includes(taskId) || referenced.has(item.structure_id));
    // Unbound legacy notices remain available in the all-task view only.
    const noticesApply = (projection.notice_task_ids || []).includes(taskId);
    return { ...projection, energy_path, energy_series, figures, raw_results, structures,
      blockers: noticesApply ? projection.blockers : [],
      warnings: noticesApply ? projection.warnings : [],
      next_actions: noticesApply ? projection.next_actions : [],
    };
  }

  function resultNote(task) {
    const notes = (task.stages || []).map(stage => stage.result_note).filter(Boolean)
      .sort((a, b) => (b.recorded_at || "").localeCompare(a.recorded_at || ""));
    const note = notes[0] || null;
    const bound = Boolean(note && task.current_run_id && note.source_id === task.current_run_id);
    return { note, bound, historical: Boolean(note && task.current_run_id && !bound) };
  }

  function resultRows(projection) {
    return (projection.raw_results || []).filter(item => !["warning", "blocker"].includes(item.type));
  }

  function unavailableProjection(previous, fallback) {
    const canRetain = previous && !["demo", "unavailable", "unspecified"].includes(previous.projection_state);
    return canRetain ? { ...previous, stale: true, stale_reason: "暂时无法读取最新数据；保留上次结果，请核对更新时间。" } : fallback;
  }

  function unassignedCount(projection) {
    let count = [...(projection.raw_results || []), ...(projection.structures || []), ...(projection.energy_path || [])]
      .filter(item => !owners(item).length).length;
    for (const figure of [...(projection.figures || []), { series: projection.energy_series || [] }]) {
      for (const series of figure.series || []) {
        count += (series.points || []).filter(point => !owners(point, owners(series, owners(figure))).length).length;
      }
    }
    return count;
  }

  function reconcileSelection(previous, projection) {
    if (previous.projection?.workspace_id !== projection.workspace_id) {
      return { selectedTask: null, selectedStructure: null, expandedTasks: new Set() };
    }
    const ids = new Set((projection.tasks || []).map(task => task.task_id));
    const selectedTask = ids.has(previous.selectedTask) ? previous.selectedTask : null;
    const visible = selectProjection(projection, selectedTask);
    return {
      selectedTask,
      expandedTasks: new Set([...(previous.expandedTasks || [])].filter(id => ids.has(id))),
      selectedStructure: visible.structures?.some(item => item.structure_id === previous.selectedStructure) ? previous.selectedStructure : null,
    };
  }

  return { selectProjection, reconcileSelection, unassignedCount, resultNote, resultRows, unavailableProjection };
})();

if (typeof module !== "undefined" && module.exports) module.exports = WorkbenchTaskScope;
