"use strict";
const path = require("node:path");
const original = require("../webpack.config.cjs");
const evidence = process.env.CHEM_COMPUTE_FRONTEND_EVIDENCE;
if (!evidence || !path.isAbsolute(evidence)) throw new Error("Set absolute external CHEM_COMPUTE_FRONTEND_EVIDENCE for the test-only bundle.");
module.exports = { ...original, entry: path.join(__dirname, "structure-visual-harness.js"), output: { ...original.output, path: path.join(evidence, "harness"), filename: "harness.js" }, performance: { hints: false } };
