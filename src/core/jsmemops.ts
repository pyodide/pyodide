/**
 * Helpers to access wasm memory from the TypeScript files in src/core. They
 * mirror the macros in jsmemops.h, which the EM_JS code in the C files uses.
 *
 * @private
 */

export function HEAP_INDEX_8(addr: number): number {
  return addr >>> 0;
}

export function HEAP_INDEX_16(addr: number): number {
  return addr >>> 1;
}

export function HEAP_INDEX_32(addr: number): number {
  return addr >>> 2;
}

export function DEREF_U32(addr: number, offset: number): number {
  return HEAPU32[HEAP_INDEX_32(addr) + offset];
}

export function DEREF_I32(addr: number, offset: number): number {
  return HEAP32[HEAP_INDEX_32(addr) + offset];
}

export function ASSIGN_U32(addr: number, offset: number, value: number): void {
  HEAPU32[HEAP_INDEX_32(addr) + offset] = value;
}
