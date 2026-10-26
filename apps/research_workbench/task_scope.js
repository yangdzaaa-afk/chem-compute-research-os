/* Task ownership is display scope, not evidence of scientific comparability. */
const WorkbenchTaskScope = (() => {
  function outputSources(item) {
    const raw = item?.output_identity;
    if (!raw || typeof raw !== "object" || Array.isArray(raw)) return [];
    return Object.entries(raw).slice(0, 32).flatMap(([name, file]) =>
      /^[A-Za-z0-9_.-]{1,128}$/.test(name) && ![".", ".."].includes(name) && /^[a-f0-9]{64}$/i.test(file?.sha256 || "")
        ? [{ name, sha256: file.sha256.toLowerCase(), bytes: Number.isSafeInteger(file.bytes) && file.bytes >= 0 ? file.bytes : null }]
        : []);
  }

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

  function resultNote(task, mode = "current") {
    const notes = [...(task.result_history || []), ...(task.stages || []).map(stage => stage.result_note)].filter(Boolean)
      .sort((a, b) => (b.recorded_at || "").localeCompare(a.recorded_at || ""));
    const legacy = !Object.hasOwn(task, "current_calculation_id");
    const matches = note => task.current_calculation_id
      ? note.calculation_id === task.current_calculation_id
      : Boolean(legacy && task.current_run_id && note.source_id === task.current_run_id);
    const historical = note => task.current_calculation_id
      ? Boolean(note.calculation_id && note.calculation_id !== task.current_calculation_id)
      : Boolean(legacy && task.current_run_id && note.source_id !== task.current_run_id);
    const note = notes.find(mode === "history" ? historical : matches) || (mode === "history" ? null : notes[0]) || null;
    return { note, bound: Boolean(note && matches(note)), historical: Boolean(note && historical(note)) };
  }

  function currentness(item, projection, inherited = {}) {
    const bound = owners(item, owners(inherited));
    const calculation = item.calculation_id || inherited.calculation_id;
    const tasks = bound.map(id => (projection.tasks || []).find(task => task.task_id === id));
    if (!calculation || !tasks.length || tasks.some(task => !task?.current_calculation_id)) return "unknown";
    const matches = tasks.map(task => task.current_calculation_id === calculation);
    if (matches.every(Boolean)) return "current";
    return matches.every(value => !value) ? "historical" : "unknown";
  }

  function versionLabel(version) {
    return ({ current: "当前计算", historical: "历史结果", unknown: "来源待核查" })[version] || "来源待核查";
  }

  function selectResultVersion(projection, mode = "current") {
    const allowed = version => mode === "history" ? version === "historical" : version !== "historical";
    const annotate = (item, inherited = {}) => ({ ...item, result_version: currentness(item, projection, inherited) });
    const rows = (items, status = false) => (items || []).map(item => annotate(item)).filter(item =>
      status && ["operation_status", "scheduler_job_status", "warning", "blocker"].includes(item.type) ? mode !== "history" : allowed(item.result_version));
    // Keep holes and split versions into separate traces; filtering alone would join across a missing state.
    function seriesVersions(series, inherited = {}) {
      const parent = { ...inherited, ...series, task_ids: owners(series, owners(inherited)), calculation_id: series.calculation_id || inherited.calculation_id };
      const points = (series.points || []).map(point => annotate(point, parent));
      const key = point => point.result_version === "historical" ? `historical:${point.calculation_id || parent.calculation_id}` : point.result_version;
      const keys = [...new Set(points.filter(point => allowed(point.result_version)).map(key))];
      return keys.map(group => {
        const accepted = points.filter(point => key(point) === group);
        const selected = new Map(accepted.map(point => [point.order ?? point.point_id, point]));
        const seen = new Set();
        const masked = points.flatMap(point => {
          const id = point.order ?? point.point_id;
          if (seen.has(id)) return [];
          seen.add(id);
          return [selected.get(id) || { ...point, y: null, energy: null, relative_energy: null, status: "pending", structure_ref: null }];
        });
        return { ...series, series_id: `${series.series_id}:${group}`, label: `${series.label} · ${versionLabel(accepted[0].result_version)}${group.startsWith("historical:") ? ` ${group.slice(-8)}` : ""}`, points: masked };
      });
    }
    const energy_path = rows(projection.energy_path);
    const energy_series = (projection.energy_series?.length ? projection.energy_series : [{ series_id: "default", label: "反应路径", points: projection.energy_path || [] }]).flatMap(series => seriesVersions(series));
    const figures = (projection.figures || []).flatMap(figure => {
      const series = (figure.series || []).flatMap(item => seriesVersions(item, figure));
      const versions = [...new Set(series.flatMap(item => item.points.filter(point => point.y != null).map(point => point.result_version)))];
      return series.length ? [{ ...figure, series, version_note: versions.map(versionLabel).join("；") || versionLabel(currentness(figure, projection)) }] : [];
    });
    return { ...projection, energy_path, energy_series, figures, raw_results: rows(projection.raw_results, true), structures: rows(projection.structures) };
  }

  function resultRows(projection) {
    return (projection.raw_results || []).filter(item => !["warning", "blocker"].includes(item.type));
  }

  function structureSelection(structures, selectedId, followLatest = true) {
    const selected = structures.find(item => item.structure_id === selectedId);
    if (selected && !followLatest) return selectedId;
    const bound = owners(selected);
    const candidates = bound.length ? structures.filter(item => owners(item).some(id => bound.includes(id))) : structures;
    // Snapshots arrive in capture order. Prefer output geometry over an input model.
    const observed = candidates.filter(item => item.geometry_role === "observed");
    return (observed.at(-1) || candidates.at(-1))?.structure_id || null;
  }

  function structureChoices(structures) {
    const group = item => JSON.stringify([owners(item).slice().sort(), item.calculation_id || "", item.geometry_role || ""]);
    const groups = new Map();
    for (const item of structures) {
      const key = group(item);
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(item.structure_id);
    }
    return structures.map(item => {
      const snapshots = groups.get(group(item));
      const index = snapshots.indexOf(item.structure_id);
      const snapshot = item.geometry_role === "observed" ? ` · 观察 ${index + 1}${index === snapshots.length - 1 ? " · 最新" : ""}` : "";
      return { ...item, choice_label: `${item.label}${snapshot} · ${versionLabel(item.result_version)}` };
    });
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
      return { selectedTask: null, selectedStructure: null, structureFollowLatest: true, expandedTasks: new Set() };
    }
    const ids = new Set((projection.tasks || []).map(task => task.task_id));
    const selectedTask = ids.has(previous.selectedTask) ? previous.selectedTask : null;
    const visible = selectProjection(projection, selectedTask);
    const selectedStructure = visible.structures?.some(item => item.structure_id === previous.selectedStructure) ? previous.selectedStructure : null;
    return {
      selectedTask,
      expandedTasks: new Set([...(previous.expandedTasks || [])].filter(id => ids.has(id))),
      selectedStructure,
      structureFollowLatest: selectedStructure ? previous.structureFollowLatest !== false : true,
    };
  }

  return { outputSources, selectProjection, selectResultVersion, currentness, versionLabel, reconcileSelection, unassignedCount, resultNote, resultRows, structureSelection, structureChoices, unavailableProjection };
})();

if (typeof module !== "undefined" && module.exports) module.exports = WorkbenchTaskScope;
