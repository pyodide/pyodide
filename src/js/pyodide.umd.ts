/**
 * The source for pyodide.js, the entry point for classic `<script>` tags and
 * CommonJS `require()`.
 */
import type { loadPyodide as loadPyodideType } from "./pyodide";
import { version } from "./version";
import { type PackageData } from "./types";

// The URL of pyodide.js if it was loaded by a classic `<script>` tag. A
// relative `import()` doesn't work in a script that was loaded from another
// origin without CORS: the base URL for it is about:blank. So in that case we
// resolve the URL of pyodide.mjs ourselves. We have to look at
// document.currentScript now, it is only set while the script is evaluated.
const scriptSrc: string | undefined = (globalThis as any).document
  ?.currentScript?.src;

/**
 * This is documented in pyodide.ts.
 * @hidden
 */
export const loadPyodide: typeof loadPyodideType = async (options) => {
  const loader = scriptSrc
    ? await import(new URL("pyodide.mjs", scriptSrc).href)
    : // @ts-ignore pyodide.mjs is a build output
      await import("./pyodide.mjs");
  return await loader.loadPyodide(options);
};

export { version, type PackageData };
(globalThis as any).loadPyodide = loadPyodide;
