// The sentinel functions are defined in jsverror.wat, which is merged into the
// main module after linking. The linker requires a definition for every
// import, so we define stubs here. They are not called unless the merge step
// was skipped.
//
// Marking them as stubs makes the dynamic linker replace them with the exports
// of the main module, so that side modules can import them too.
addToLibrary({
  Jsv_GetError_import: () => abort("jsverror.wasm was not merged"),
  Jsv_GetError_import__postset: "_Jsv_GetError_import.stub = true;",
  JsvError_Check: () => abort("jsverror.wasm was not merged"),
  JsvError_Check__postset: "_JsvError_Check.stub = true;",
  Jsv_GetNoValue_import: () => abort("jsverror.wasm was not merged"),
  Jsv_GetNoValue_import__postset: "_Jsv_GetNoValue_import.stub = true;",
  JsvNoValue_Check: () => abort("jsverror.wasm was not merged"),
  JsvNoValue_Check__postset: "_JsvNoValue_Check.stub = true;",
  JSTag: "WebAssembly.JSTag",
});
