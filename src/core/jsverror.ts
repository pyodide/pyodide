// @ts-ignore Can't find jsverror.wasm or it's corresponding type declarations
import jsverrorWasm from "./jsverror.wasm";

declare const jsverrorWasm: BufferSource;

type JsvErrorInstance<E, N> = {
  Jsv_GetError_import: () => E;
  JsvError_Check: (val: any) => val is E;
  Jsv_GetNoValue_import: () => N;
  JsvNoValue_Check: (val: any) => val is N;
};

/**
 * Returns the sentinel-related functions that are imported into the main
 * wasm module. These are the exports of jsverror.wasm and the sentinels are
 * opaque wasm-gc structs.
 * @private
 */
export async function getJsvErrorImport(): Promise<
  JsvErrorInstance<Symbol, Symbol>
> {
  const { instance } = await WebAssembly.instantiate(jsverrorWasm);
  return instance.exports as JsvErrorInstance<Symbol, Symbol>;
}
