/**
 * The source for pyodide.js, the entry point for classic `<script>` tags and
 * CommonJS `require()`.
 */
import type { loadPyodide as loadPyodideType } from "./pyodide";
import { version } from "./version";
import { type PackageData } from "./types";

export const loadPyodide: typeof loadPyodideType = async (options) => {
  // @ts-ignore pyodide.mjs is a build output
  const loader = await import("./pyodide.mjs");
  return await loader.loadPyodide(options);
};

export { version, type PackageData };
(globalThis as any).loadPyodide = loadPyodide;
