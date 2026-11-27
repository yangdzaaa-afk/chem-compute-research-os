// Browser-only test entry, bundled to the external evidence directory. This
// entry is never included in the product asset manifest or runtime page.
import "@jupyterlab/application/style/index.css";
import "@jupyterlab/codemirror/style/index.css";
import "@jupyterlab/filebrowser/style/index.css";
import "@jupyterlab/theme-light-extension/style/theme.css";
import "weas-style";
import "workbench-style";
import { StructurePane } from "../.build/structure-pane.js";
import { WorkbenchApi } from "../.build/api.js";
import { exportPng, cameraView, latticeDirection } from "../.build/structure-visuals.js";
const host = document.createElement("div"); host.className = "wb-shell wb-view wb-view-structure"; host.style.height = "100vh";
document.body.append(host); const messages = [];
const projectId = new URLSearchParams(location.search).get("project") || "visual";
const pane = new StructurePane(host, new WorkbenchApi({ id: projectId, name: "Visual fixture", root: "/evidence" }), (text, error) => messages.push({ text, error }));
window.structureTest = { pane, messages, exportPng, cameraView, latticeDirection };
