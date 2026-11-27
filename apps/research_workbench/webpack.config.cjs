// The loaders and module assembly follow JupyterLab v4.5.0's standalone
// examples/filebrowser. No Jupyter Server template or webpack CDN is needed.
const path = require("node:path");
const webpack = require("webpack");
const miniSVGDataURI = require("mini-svg-data-uri");

module.exports = {
  entry: "./.build/workbench.js",
  context: __dirname,
  output: {
    path: path.join(__dirname, "workbench-assets"),
    filename: "workbench.js",
    chunkFilename: "[name].[contenthash:12].js",
    publicPath: "auto",
    clean: true
  },
  mode: "production",
  bail: true,
  devtool: false,
  resolve: { symlinks: false, alias: {
    "weas-style": path.join(__dirname, "node_modules", "weas", "dist", "style.css"),
    "workbench-style": path.join(__dirname, "src", "workbench.css")
  } },
  module: {
    rules: [
      { test: /\.css$/, use: ["style-loader", "css-loader"] },
      { test: /\.html$/, type: "asset/resource" },
      { test: /\.md$/, type: "asset/source" },
      { test: /\.svg(?:\?v=[\d.]+)?$/, issuer: /\.css$/, type: "asset/inline", generator: { dataUrl: content => miniSVGDataURI(content.toString()) } },
      { test: /\.svg(?:\?v=[\d.]+)?$/, issuer: /\.[jt]sx?$/, type: "asset/source" },
      { test: /\.(png|jpg|gif|ttf|woff2?|eot)(?:\?v=[\d.]+)?$/, type: "asset" }
    ]
  },
  plugins: [new webpack.DefinePlugin({ "process.cwd": "(() => '/')", "process.env": "{}" })],
  performance: { hints: false }
};
