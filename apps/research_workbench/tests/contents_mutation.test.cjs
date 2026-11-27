const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const ts = require("typescript");

const source = fs.readFileSync(path.join(__dirname, "../src/contents.ts"), "utf8");
const compiled = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 } }).outputText;
class Signal {
  constructor() { this.listeners = []; }
  connect(listener) { this.listeners.push(listener); }
  emit(value) { for (const listener of this.listeners) listener(this, value); }
  static clearData() {}
}
const exportsObject = {};
vm.runInNewContext(compiled, {
  exports: exportsObject, location: { origin: "http://127.0.0.1" }, URLSearchParams,
  require(name) {
    if (name === "@jupyterlab/services") return { ServerConnection: { makeSettings: value => value } };
    if (name === "@lumino/signaling") return { Signal };
    throw new Error(`Unexpected runtime dependency: ${name}`);
  }
});
const { ProjectDrive } = exportsObject;

function harness(targetType) {
  const requests = [];
  const target = { path: "target", name: "target", type: targetType, hash: "current-exact-hash" };
  const api = {
    project: { id: "project.fixture" },
    url: (_resource, filename = "") => `/contents/${filename}`,
    async request(url, method = "GET", body) {
      requests.push({ url, method, body });
      if (method === "GET" && url.startsWith("/contents/?")) {
        return { path: "", type: "directory", hash: null, content: [{ ...target, hash: null }] };
      }
      if (method === "GET") return { ...target };
      if (method === "PATCH") return { ...target, path: body.path };
      return undefined;
    }
  };
  return { drive: new ProjectDrive(api), requests };
}

test("renaming a directory obtains its exact revision after metadata-only browsing", async () => {
  const { drive, requests } = harness("directory");
  await drive.get("");
  await drive.rename("target", "renamed");
  assert.equal(requests.length, 3);
  assert.equal(requests[1].method, "GET");
  assert.match(requests[1].url, /\/target\?content=0&hash=1$/);
  assert.equal(requests[2].method, "PATCH");
  assert.equal(requests[2].body.base_sha256, "current-exact-hash");
});

test("deleting an unopened file obtains its revision when the listing has no hash", async () => {
  const { drive, requests } = harness("file");
  await drive.get("");
  await drive.delete("target");
  assert.equal(requests[1].method, "GET");
  assert.match(requests[1].url, /\/target\?content=0&hash=1$/);
  assert.equal(requests[2].method, "DELETE");
  assert.match(requests[2].url, /base_sha256=current-exact-hash$/);
});

test("a loaded document keeps its original revision when later metadata observes another edit", async () => {
  const { drive, requests } = harness("file");
  const context = {
    ready: Promise.resolve(), contentsModel: { hash: "loaded-base-hash" }, localPath: "target",
    model: { dirty: true, stateChanged: new Signal(), toString: () => "browser draft" },
    pathChanged: new Signal(), disposed: new Signal(), save: async () => {}, revert: async () => {}
  };
  drive.bind(context, "target");
  await context.ready;
  await drive.get("target", { content: false, hash: true });
  await drive.delete("target");
  assert.equal(requests.length, 2, "mutation must not silently refresh a loaded document's base");
  assert.equal(requests[1].method, "DELETE");
  assert.match(requests[1].url, /base_sha256=loaded-base-hash$/);
  assert.equal(context.model.dirty, true);
});
