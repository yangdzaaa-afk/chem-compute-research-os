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
    return { ...projection, energy_path, energy_series, figures, raw_results, structures };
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

  return { selectProjection, reconcileSelection, unassignedCount };
})();

if (typeof module !== "undefined" && module.exports) module.exports = WorkbenchTaskScope;
