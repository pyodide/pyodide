/**
 * Conversion of Python buffers (the buffer protocol) to JavaScript, used by
 * the C code in python2js_buffer.c and by PyProxy buffer methods.
 *
 * @private
 */
import type { TypedArray } from "types";
import { HEAP_INDEX_8, DEREF_U32, DEREF_I32 } from "./jsmemops";

type TypedArrayConstructor = {
  new (buffer: ArrayBuffer): TypedArray | BigInt64Array | BigUint64Array;
};

/** Turns the raw data of the last dimension into the value to return. */
type BufferConverter = (buff: ArrayBuffer) => any;

/**
 * The Py_buffer fields that _python2js_buffer_recursive needs, plus the
 * converter for the last dimension. `shape`, `strides` and `suboffsets` are
 * pointers to arrays of `ndim` entries; `suboffsets` is 0 if the buffer has
 * none.
 */
type BufferData = {
  ndim: number;
  format: number;
  itemsize: number;
  shape: number;
  strides: number;
  suboffsets: number;
  converter: BufferConverter;
};

/**
 * Determine type and endianness of data from format. This is a helper
 * function for converting buffers from Python to JavaScript, used in
 * PyProxyBufferMethods and in `toJs` on a buffer.
 *
 * To understand this function it will be helpful to look at the tables here:
 * https://docs.python.org/3/library/struct.html#format-strings
 *
 * @arg formatStr A Python format string (caller must convert it to a
 *      JavaScript string).
 * @arg errorMessage Extra stuff to append to an error message if
 *      thrown. Should be a complete sentence.
 * @returns A pair, an appropriate TypedArray constructor and a boolean which
 *      is true if the format suggests a big endian array.
 */
function processBufferFormatString(
  formatStr: string,
  errorMessage: string = "",
): [TypedArrayConstructor, boolean] {
  if (formatStr.length > 2) {
    throw new Error(
      "Expected format string to have length <= 2, " +
        `got '${formatStr}'.` +
        errorMessage,
    );
  }
  let formatChar = formatStr.slice(-1);
  let alignChar = formatStr.slice(0, -1);
  let bigEndian: boolean;
  switch (alignChar) {
    case "!":
    case ">":
      bigEndian = true;
      break;
    case "<":
    case "@":
    case "=":
    case "":
      bigEndian = false;
      break;
    default:
      throw new Error(
        `Unrecognized alignment character ${alignChar}.` + errorMessage,
      );
  }
  let arrayType: TypedArrayConstructor;
  switch (formatChar) {
    case "b":
      arrayType = Int8Array;
      break;
    case "s":
    case "p":
    case "c":
    case "B":
    case "?":
      arrayType = Uint8Array;
      break;
    case "h":
      arrayType = Int16Array;
      break;
    case "H":
      arrayType = Uint16Array;
      break;
    case "i":
    case "l":
    case "n":
      arrayType = Int32Array;
      break;
    case "I":
    case "L":
    case "N":
    case "P":
      arrayType = Uint32Array;
      break;
    case "q":
      arrayType = BigInt64Array;
      break;
    case "Q":
      arrayType = BigUint64Array;
      break;
    case "e":
      if (globalThis.Float16Array === undefined) {
        throw new Error(
          "Float16Array is not supported on this browser." + errorMessage,
        );
      }
      arrayType = Float16Array;
      break;
    case "f":
      arrayType = Float32Array;
      break;
    case "d":
      arrayType = Float64Array;
      break;
    default:
      throw new Error(
        `Unrecognized format character '${formatChar}'.` + errorMessage,
      );
  }
  return [arrayType, bigEndian];
}
Module.processBufferFormatString = processBufferFormatString;

/**
 * Convert a 1-dimensional contiguous buffer to JavaScript.
 *
 * In this case we can just slice the memory out of the wasm HEAP.
 * @param ptr A pointer to the start of the buffer in wasm memory
 * @param stride The size of the entries in bytes
 * @param n The number of entries
 * @returns A new ArrayBuffer with the appropriate data in it (not a view of
 *  the WASM heap)
 */
function python2js_buffer_1d_contiguous(
  ptr: number,
  stride: number,
  n: number,
): ArrayBuffer {
  let byteLength = stride * n;
  // Note: slice here is a copy (as opposed to subarray which is not)
  const start = HEAP_INDEX_8(ptr);
  return HEAP8.slice(start, start + byteLength).buffer;
}

/**
 * Convert a 1d noncontiguous buffer to JavaScript.
 *
 * Since the buffer is not contiguous we have to copy it in chunks.
 * @param ptr The WAM memory pointer to the start of the buffer.
 * @param stride The stride in bytes between each entry.
 * @param suboffset The suboffset from the Python Buffer protocol.
 *  Negative if no suboffsets. (see
 *  https://docs.python.org/3/c-api/buffer.html#c.Py_buffer.suboffsets)
 * @param n The number of entries.
 * @param itemsize The size in bytes of each entry.
 * @returns A new ArrayBuffer with the appropriate data in it (not a view of
 *  the WASM heap)
 */
function python2js_buffer_1d_noncontiguous(
  ptr: number,
  stride: number,
  suboffset: number,
  n: number,
  itemsize: number,
): ArrayBuffer {
  let byteLength = itemsize * n;
  // Make new memory of the appropriate size
  let buffer = new Uint8Array(byteLength);
  for (let i = 0; i < n; ++i) {
    let curptr = ptr + i * stride;
    if (suboffset >= 0) {
      curptr = DEREF_U32(curptr, 0) + suboffset;
    }
    const start = HEAP_INDEX_8(curptr);
    buffer.set(HEAP8.subarray(start, start + itemsize), i * itemsize);
  }
  return buffer.buffer;
}

/**
 * Convert an ndarray to a nested JavaScript array, the main function.
 *
 * This is called by _python2js_buffer_inner (defined in python2js_buffer.c).
 * There are two layers of setup that need to be done to get the base case of
 * the recursion right.
 *
 * The last dimension of the array is handled by the appropriate 1d array
 * converter: python2js_buffer_1d_contiguous or
 * python2js_buffer_1d_noncontiguous.
 *
 * @param ptr The pointer into the buffer
 * @param curdim What dimension are we currently working on? 0 <= curdim < ndim.
 * @param bufferData All of the data out of the Py_buffer, plus the converter
 * function.
 * @returns A nested JavaScript array, the result of the conversion.
 */
function python2js_buffer_recursive(
  ptr: number,
  curdim: number,
  bufferData: BufferData,
): any {
  const { shape, strides, ndim, converter, itemsize, suboffsets } = bufferData;
  // Stride and suboffset are signed, n is unsigned.
  let n = DEREF_U32(shape, curdim);
  let stride = DEREF_I32(strides, curdim);
  let suboffset = -1;
  if (ndim === 0) {
    return converter(python2js_buffer_1d_contiguous(ptr, itemsize, 1));
  }
  if (suboffsets !== 0) {
    suboffset = DEREF_I32(suboffsets, curdim);
  }
  if (curdim === ndim - 1) {
    // Last dimension, use appropriate 1d converter
    let arraybuffer;
    if (stride === itemsize && suboffset < 0) {
      arraybuffer = python2js_buffer_1d_contiguous(ptr, stride, n);
    } else {
      arraybuffer = python2js_buffer_1d_noncontiguous(
        ptr,
        stride,
        suboffset,
        n,
        itemsize,
      );
    }
    return converter(arraybuffer);
  }

  let result = [];
  for (let i = 0; i < n; ++i) {
    // See:
    // https://docs.python.org/3/c-api/buffer.html#pil-style-shape-strides-and-suboffsets
    let curPtr = ptr + i * stride;
    if (suboffset >= 0) {
      curPtr = DEREF_U32(curPtr, 0) + suboffset;
    }
    result.push(python2js_buffer_recursive(curPtr, curdim + 1, bufferData));
  }
  return result;
}
Module._python2js_buffer_recursive = python2js_buffer_recursive;

/**
 * Get the appropriate converter function.
 *
 * The converter function takes an ArrayBuffer and returns an appropriate
 * TypedArray. If the buffer is big endian, the converter will convert the
 * data to little endian.
 *
 * The converter function does something special if the format character is
 * "?" or "s". If it's "?" we return an array of booleans, if it's "s" we
 * return a string.
 *
 * @param format A pointer to the format string of the buffer.
 * @param itemsize Should be one of 1, 2, 4, 8. Used for big endian
 * conversion.
 * @returns A converter function ArrayBuffer => TypedArray
 */
function get_converter(
  format: number,
  itemsize: number,
): BufferConverter {
  let formatStr = UTF8ToString(format);
  let [ArrayType, bigEndian] = processBufferFormatString(formatStr);
  let formatChar = formatStr.slice(-1);
  switch (formatChar) {
    case "s":
      let decoder = new TextDecoder("utf8", { ignoreBOM: true });
      return (buff) => decoder.decode(buff);
    case "?":
      return (buff) => Array.from(new Uint8Array(buff), (x) => !!x);
  }

  if (!bigEndian) {
    return (buff) => new ArrayType(buff);
  }
  let getFuncName: "getUint16" | "getUint32" | "getBigUint64";
  let setFuncName: "setUint16" | "setUint32" | "setBigUint64";
  switch (itemsize) {
    case 2:
      getFuncName = "getUint16";
      setFuncName = "setUint16";
      break;
    case 4:
      getFuncName = "getUint32";
      setFuncName = "setUint32";
      break;
    case 8:
      getFuncName = "getBigUint64";
      setFuncName = "setBigUint64";
      break;
    default:
      throw new Error(`Unexpected size ${itemsize}`);
  }
  function swapFunc(buff: ArrayBuffer): ArrayBuffer {
    let dataview = new DataView(buff);
    // The get/set methods differ in value type (number or bigint), but we only
    // pass values from the getter to the matching setter.
    let getFunc = dataview[getFuncName].bind(dataview) as (
      byteOffset: number,
      littleEndian: boolean,
    ) => any;
    let setFunc = dataview[setFuncName].bind(dataview) as (
      byteOffset: number,
      value: any,
      littleEndian: boolean,
    ) => void;
    for (let byte = 0; byte < dataview.byteLength; byte += itemsize) {
      // Get value as little endian, set back as big endian.
      setFunc(byte, getFunc(byte, true), false);
    }
    return buff;
  }
  return (buff) => new ArrayType(swapFunc(buff));
}
Module.get_converter = get_converter;
