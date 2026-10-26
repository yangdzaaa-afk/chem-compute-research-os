const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

function setup() {
  const source = fs.readFileSync(path.join(__dirname, '..', 'app.js'), 'utf8');
  const elements = new Map();
  const byId = id => {
    if (!elements.has(id)) elements.set(id, { value: '', textContent: '', replaceChildren() {} });
    return elements.get(id);
  };
  const calls = [];
  const viewer = { clear() { calls.push('clear'); }, addModel(data, format) {
    calls.push([data, format]);
    return { selectedAtoms() { return data ? [{}] : []; } };
  }, setStyle() {}, zoomTo() {}, rotate(angle, axis) { calls.push(['rotate', angle, axis]); }, render() {}, addUnitCell() { calls.push('cell'); } };
  const state = { view: { structures: [
    { structure_id: 'initial', label: '初始', geometry_role: 'initial', format: 'xyz', data: 'first' },
    { structure_id: 'output', label: '输出', geometry_role: 'observed', format: 'vasp', data: 'second' },
    { structure_id: 'bad', label: '不完整', format: 'xyz', data: '' },
  ] }, structureSignature: null, structureViewer: null };
  const library = { createViewer() { calls.push('create'); return viewer; } };
  const context = vm.createContext({ state, byId, $3Dmol: library, window: { $3Dmol: library },
    WorkbenchTaskScope: { versionLabel: () => '来源待核查' } });
  vm.runInContext(source.slice(source.indexOf('function selectStructure('), source.indexOf('function outputSourcesHtml(')), context);
  return { select: context.selectStructure, state, byId, calls, context };
}

test('switching real structures reuses one viewer; identical updates preserve the camera', () => {
  const { select, byId, calls } = setup();
  select('initial');
  const firstCalls = calls.length;
  select('initial');
  assert.equal(calls.length, firstCalls);
  select('output');
  assert.equal(calls.filter(value => value === 'create').length, 1);
  assert.equal(calls.filter(value => value === 'clear').length, 2);
  assert.equal(byId('structure-choice').value, 'output');
  assert.ok(calls.includes('cell'));
  assert.equal(calls.filter(value => Array.isArray(value) && value[0] === 'rotate').length, 2);
  assert.match(byId('structure-meta').textContent, /收敛状态需核查/);
});

test('automatic updates keep following; explicit structure selection pauses following', () => {
  const { select, state, byId } = setup();
  state.structureFollowLatest = true;
  select('initial', false);
  assert.equal(state.structureFollowLatest, true);
  assert.equal(byId('structure-follow').checked, true);
  select('output');
  assert.equal(state.structureFollowLatest, false);
  assert.equal(byId('structure-follow').checked, false);
  select('output', false);
  assert.equal(state.structureFollowLatest, false);
});

test('incomplete geometry and missing library remain visible failures and permit retry', () => {
  const { select, byId, context, state } = setup();
  select('bad');
  assert.match(byId('structure-viewer').textContent, /暂时无法显示/);
  assert.equal(state.structureSignature, null);
  context.window.$3Dmol = null;
  select('initial');
  assert.match(byId('structure-viewer').textContent, /未加载/);
  assert.equal(state.structureSignature, null);
});
