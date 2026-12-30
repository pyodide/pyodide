// The main thread replaces these functions with the ones from jsverror.ts.
// Pthread workers keep them: EM_JS functions fail there (see
// EM_JS_MAIN_THREAD_ONLY) and C code must be able to recognize the error
// sentinel.
addToLibrary({
  $jsvThreadSentinels:
    "{ error: Symbol('error marker'), novalue: Symbol('novalue marker') }",
  Jsv_GetError_import__deps: ["$jsvThreadSentinels"],
  Jsv_GetError_import: () => jsvThreadSentinels.error,
  JsvError_Check__deps: ["$jsvThreadSentinels"],
  JsvError_Check: (val) => val === jsvThreadSentinels.error,
  Jsv_GetNoValue_import__deps: ["$jsvThreadSentinels"],
  Jsv_GetNoValue_import: () => jsvThreadSentinels.novalue,
  JsvNoValue_Check__deps: ["$jsvThreadSentinels"],
  JsvNoValue_Check: (val) => val === jsvThreadSentinels.novalue,
  JSTag:
    "WebAssembly.JSTag ?? new WebAssembly.Tag({ parameters: ['externref'] })",
});
