import { build } from "esbuild";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(__dirname, "..");
const pluginsDir = path.join(repoRoot, "plugins");

const HOST_VIRTUAL_MODULES = {
  react: `
const R = window.__OOPZ_ADMIN_HOST__.React;
export default R;
export const {
  Children, Component, Fragment, PureComponent, StrictMode, Suspense,
  cloneElement, createContext, createElement, createRef, forwardRef,
  isValidElement, lazy, memo, startTransition, useCallback, useContext,
  useDebugValue, useDeferredValue, useEffect, useId, useImperativeHandle,
  useInsertionEffect, useLayoutEffect, useMemo, useReducer, useRef,
  useState, useSyncExternalStore, useTransition
} = R;
`,
  "react/jsx-runtime": `
const J = window.__OOPZ_ADMIN_HOST__.jsxRuntime;
export const { jsx, jsxs, Fragment } = J;
`,
  "react/jsx-dev-runtime": `
const J = window.__OOPZ_ADMIN_HOST__.jsxRuntime;
export const { jsx, jsxs, Fragment } = J;
export const jsxDEV = J.jsx;
`,
  "framer-motion": `
const FM = window.__OOPZ_ADMIN_HOST__.framerMotion;
export const { motion, AnimatePresence } = FM;
`,
  "@oopz/admin-host": `
const H = window.__OOPZ_ADMIN_HOST__;
export const {
  uiApiVersion,
  apiReq,
  apiUpload,
  adminUrl,
  copyText,
  formatDuration,
  useApp,
  errorMessage,
  components
} = H;
export const {
  AnimatedNumber,
  AreaStrip,
  EdButton,
  EditorialSelect,
  HelpTip,
  SlideSheet,
  ToggleSwitch
} = H.components;
`,
};

const hostBridgePlugin = {
  name: "oopz-admin-host-bridge",
  setup(b) {
    b.onResolve({ filter: /^(react|react\/jsx-runtime|react\/jsx-dev-runtime|framer-motion|@oopz\/admin-host)$/ }, (args) => ({
      path: args.path,
      namespace: "oopz-host",
    }));
    b.onLoad({ filter: /.*/, namespace: "oopz-host" }, (args) => ({
      contents: HOST_VIRTUAL_MODULES[args.path],
      loader: "js",
    }));
  },
};

const onlyArg = process.argv[2]?.trim() || "";
const entries = fs
  .readdirSync(pluginsDir, { withFileTypes: true })
  .filter((d) => d.isDirectory() && (!onlyArg || d.name === onlyArg))
  .map((d) => ({
    name: d.name,
    entry: path.join(pluginsDir, d.name, "admin_ui", "index.tsx"),
    outfile: path.join(pluginsDir, d.name, "assets", "admin", "index.mjs"),
  }))
  .filter((item) => fs.existsSync(item.entry));

if (entries.length === 0) {
  console.log("No plugin admin_ui entries found.");
  process.exit(0);
}

for (const item of entries) {
  fs.mkdirSync(path.dirname(item.outfile), { recursive: true });
  await build({
    entryPoints: [item.entry],
    outfile: item.outfile,
    bundle: true,
    format: "esm",
    target: ["es2022"],
    minify: true,
    jsx: "automatic",
    plugins: [hostBridgePlugin],
  });
  const stat = fs.statSync(item.outfile);
  console.log(`[admin-ui] ${item.name} -> ${path.relative(repoRoot, item.outfile)} (${(stat.size / 1024).toFixed(1)} KB)`);
}
