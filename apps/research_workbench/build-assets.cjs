"use strict";
// Build time only. Runtime needs only the manifest-listed static assets.
const fs = require("node:fs");
const path = require("node:path");
const crypto = require("node:crypto");
const root = __dirname;
const bundle = path.join(root, "workbench-assets");
const modules = fs.realpathSync(path.join(root, "node_modules"));

fs.mkdirSync(path.join(root, "vendor", "plotly"), { recursive: true });
fs.copyFileSync(require.resolve("plotly.js-dist-min"), path.join(root, "vendor", "plotly", "plotly-2.35.2.min.js"));

function walk(directory) {
  return fs.readdirSync(directory, { withFileTypes: true }).filter(entry => !entry.name.startsWith(".")).flatMap(entry => {
    const filename = path.join(directory, entry.name);
    return entry.isDirectory() ? walk(filename) : [filename];
  });
}

// Include complete notices for both the runtime modules and their build tools.
// This is intentionally broader than the webpack tree and preserves upstream
// BSD NOTICE/LICENCE files even when a minifier discards source comments.
const packages = [];
function collectPackages(directory) {
  for (const entry of fs.readdirSync(directory, { withFileTypes: true })) {
    if (entry.name.startsWith(".") || !entry.isDirectory()) continue;
    const folder = path.join(directory, entry.name);
    if (entry.name.startsWith("@")) collectPackages(folder);
    else {
      packages.push(folder);
      const nested = path.join(folder, "node_modules");
      if (fs.existsSync(nested)) collectPackages(nested);
    }
  }
}
collectPackages(modules);
const notices = [];
const packageVersions = {};
for (const folder of packages.sort()) {
  const packageFile = path.join(folder, "package.json");
  if (!fs.existsSync(packageFile)) continue;
  const pkg = JSON.parse(fs.readFileSync(packageFile, "utf8"));
  packageVersions[pkg.name] = pkg.version;
  const licenseFiles = fs.readdirSync(folder).filter(name => /^(?:licen[cs]e|copying|notice)(?:[._-].*)?$/i.test(name) && fs.statSync(path.join(folder, name)).isFile());
  notices.push(`${pkg.name} ${pkg.version}\nLicense: ${typeof pkg.license === "string" ? pkg.license : JSON.stringify(pkg.license ?? "See package notice")}\n${licenseFiles.map(name => `${name}\n${fs.readFileSync(path.join(folder, name), "utf8")}`).join("\n")}\n`);
}
fs.writeFileSync(path.join(bundle, "THIRD_PARTY_LICENSES.txt"), notices.join("\n========================================\n\n").replace(/\r\n/g, "\n"));
const files = ["workbench.html", "THIRD_PARTY.md", "index.html", "app.js", "styles.css", "task_scope.js",
  ...walk(bundle).filter(file => !file.endsWith("asset-manifest.json")).map(file => path.relative(root, file)),
  ...walk(path.join(root, "vendor")).map(file => path.relative(root, file))
].sort();
const sha256 = Object.fromEntries(files.map(file => [file, crypto.createHash("sha256").update(fs.readFileSync(path.join(root, file))).digest("hex")]));
fs.writeFileSync(path.join(bundle, "asset-manifest.json"), JSON.stringify({
  schema_version: "chem_compute.workbench.assets.v1", files, sha256,
  upstreams: {
    jupyterlab: { version: "4.5.0", reference_commit: "791aecc59e9266990060de7b8616bccbae16912f", license: "BSD-3-Clause" },
    weas: { version: "0.2.10", reference_commit: "79893dbd97536f3a97dbef7a357c8e6c55352d44", license: "MIT" },
    plotly: { version: "2.35.2", license: "MIT" }
  },
  package_versions: packageVersions,
  lockfile_sha256: crypto.createHash("sha256").update(fs.readFileSync(path.join(root, "package-lock.json"))).digest("hex")
}, null, 2) + "\n");
console.log(`Packaged ${files.length} local assets (${files.reduce((sum, file) => sum + fs.statSync(path.join(root, file)).size, 0)} bytes); manifest hashes verified at installation.`);
