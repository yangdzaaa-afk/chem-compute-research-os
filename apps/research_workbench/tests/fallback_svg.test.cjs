const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

// Exercise the production renderer without requiring a browser or external CDN.
const source = fs.readFileSync(path.join(__dirname, "../app.js"), "utf8");
const start = source.indexOf("function renderFallbackSvg(");
const end = source.indexOf("\nfunction ", start + 1);
const context = vm.createContext({
  escapeHtml: value => String(value),
  axisTitle: (label, unit) => unit ? `${label} (${unit})` : label,
});
vm.runInContext(source.slice(start, end), context);
function render(series, chartType = "line") {
  const host = { innerHTML: "" };
  context.renderFallbackSvg(host, { title: "Test", series, chartType, xAxisLabel: "State", yAxisLabel: "Energy" });
  return host.innerHTML;
}

test("categorical gaps retain axis positions and do not fabricate zeros or join across missing values", () => {
  const svg = render([{ label: "A", points: [{ x: "A", y: 0 }, { x: "B", y: null }, { x: "C", y: -1 }] }]);
  assert.equal((svg.match(/<circle /g) || []).length, 2);
  assert.match(svg, /<circle cx="68.0"/);
  assert.match(svg, /<circle cx="700.0"/);
  assert.match(svg, /<path d="M 68.0 [\d.]+  M 700.0 [\d.]+"/);
  assert.match(svg, /<text x="384.0"[^>]*>B<\/text>/);
});

test("shared category positions remain aligned when series arrive in different orders", () => {
  const svg = render([
    { label: "A", points: [{ x: "first", y: 1 }, { x: "last", y: 2 }] },
    { label: "B", points: [{ x: "last", y: 3 }] },
  ]);
  assert.equal((svg.match(/<circle cx="700.0"/g) || []).length, 2);
});

test("scatter points remain unconnected and unavailable numeric samples are omitted", () => {
  const svg = render([{ label: "A", points: [{ x: 0, y: 1 }, { x: 1, y: null }, { x: 2, y: 2 }] }], "scatter");
  assert.equal((svg.match(/<circle /g) || []).length, 2);
  assert.doesNotMatch(svg, /<path /);
  assert.match(svg, /<circle cx="700.0"/);
});
