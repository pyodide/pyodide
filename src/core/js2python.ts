/**
 * Conversion from JavaScript to Python, used by `toPy` and by the C code in
 * js2python.c.
 *
 * @private
 */
import type { PyProxy } from "generated/pyproxy";
import { _PropagatePythonError as PropagateError } from "generated/error_handling";
import {
  HEAP_INDEX_8,
  HEAP_INDEX_16,
  HEAP_INDEX_32,
  ASSIGN_U32,
} from "./jsmemops";

// Defined in pre.js
declare function getTypeTag(x: any): string;

/** A `PyObject*`. 0 means NULL. */
type PyObjectPtr = number;

type DefaultConverter = (
  value: any,
  converter: (value: any) => PyProxy,
  cacheConversion: (input: any, output: PyProxy) => void,
) => any;

type ConversionContext = {
  /** JavaScript objects already converted, to handle shared references and cycles. */
  cache: Map<any, PyObjectPtr>;
  /** Python strings for the keys of objects. */
  keyCache: Map<string, PyObjectPtr>;
  depth: number;
  defaultConverter?: DefaultConverter;
  /** First argument for defaultConverter */
  converter: (value: any) => PyProxy;
  /** Second argument for defaultConverter */
  cacheConversion: (input: any, output: PyProxy) => void;
};

function js2python_string_ucs4(value: string): PyObjectPtr {
  // codePointAt combines a surrogate pair into a single code point and
  // returns lone surrogates as their bare code-unit value.
  const length = value.length;
  let num_code_points = 0;
  for (let i = 0; i < length; i++) {
    // If the code point is above 0xffff,
    // it is part of a surrogate pair and we need to increment i to skip the next code unit
    if (value.codePointAt(i)! > 0xffff) {
      i++;
    }
    num_code_points++;
  }

  // 0x10ffff == MAX_UNICODE
  const result = _PyUnicode_New(num_code_points, 0x10ffff);
  if (result === 0) {
    throw new PropagateError();
  }
  js2python_string_copy_ucs4(value, _PyUnicode_Data(result), length);
  return result;
}

// Returns the maximum code unit of `value`, or -1 if `value` contains a
// surrogate pair. A high surrogate (0xD800-0xDBFF) followed by a low surrogate
// (0xDC00-0xDFFF) is a surrogate pair encoding a single code point above
// 0xFFFF. Lone surrogates are kept as their bare code-unit value.
// See:
// https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/String/charCodeAt
function js2python_string_max_code_unit(value: string, length: number): number {
  let max_code_unit = 0;
  for (let i = 0; i < length; i++) {
    const unit = value.charCodeAt(i);
    if (unit > max_code_unit) {
      max_code_unit = unit;
    }
    if (unit >= 0xd800 && unit <= 0xdbff) {
      const next = value.charCodeAt(i + 1);
      if (next >= 0xdc00 && next <= 0xdfff) {
        return -1;
      }
    }
  }
  return max_code_unit;
}

// The copy loops are kept in separate small functions.
// When they were all in js2python_string,
// V8 sometimes produced much slower code for them after a deoptimization
// triggered by memory growth.
function js2python_string_copy_ucs1(
  value: string,
  ptr: number,
  length: number,
): void {
  const heap = HEAPU8;
  const base = HEAP_INDEX_8(ptr);
  for (let i = 0; i < length; i++) {
    heap[base + i] = value.charCodeAt(i);
  }
}

function js2python_string_copy_ucs2(
  value: string,
  ptr: number,
  length: number,
): void {
  const heap = HEAPU16;
  const base = HEAP_INDEX_16(ptr);
  for (let i = 0; i < length; i++) {
    heap[base + i] = value.charCodeAt(i);
  }
}

function js2python_string_copy_ucs4(
  value: string,
  ptr: number,
  length: number,
): void {
  const heap = HEAPU32;
  const base = HEAP_INDEX_32(ptr);
  for (let i = 0, j = 0; i < length; i++, j++) {
    const code_point = value.codePointAt(i)!;
    if (code_point > 0xffff) {
      i++;
    }
    heap[base + j] = code_point;
  }
}

function js2python_string(value: string): PyObjectPtr {
  // The general idea here is to allocate a Python string and then
  // have JavaScript write directly into its buffer. We first need
  // to determine if it needs to be a 1-, 2- or 4-byte string, since
  // Python handles all 3.
  //
  // Strings without surrogate pairs are the common case. For these, code
  // points are exactly the UTF-16 code units, so we compute the maximum code
  // unit in a first pass and copy the code units in a second pass without
  // allocating a temporary array. Strings with surrogate pairs need the
  // 4-byte representation and are handled by js2python_string_ucs4.
  const length = value.length;
  const max_code_point = js2python_string_max_code_unit(value, length);
  if (max_code_point === -1) {
    return js2python_string_ucs4(value);
  }

  const result = _PyUnicode_New(length, max_code_point);
  if (result === 0) {
    throw new PropagateError();
  }

  const ptr = _PyUnicode_Data(result);
  if (max_code_point > 0xff) {
    js2python_string_copy_ucs2(value, ptr, length);
  } else {
    js2python_string_copy_ucs1(value, ptr, length);
  }
  return result;
}

function js2python_bigint(value: bigint): PyObjectPtr {
  let value_orig = value;
  let length = 0;
  if (value < 0) {
    value = -value;
  }
  value <<= BigInt(1);
  while (value) {
    length++;
    value >>= BigInt(32);
  }
  const orig = stackSave();
  const ptr = stackAlloc(length * 4);
  value = value_orig;
  for (let i = 0; i < length; i++) {
    ASSIGN_U32(ptr, i, Number(value & BigInt(0xffffffff)));
    value >>= BigInt(32);
  }
  const resInt = __PyLong_FromByteArray(
    ptr,
    length * 4 /* length in bytes */,
    true /* little endian */,
    true /* signed? */,
  );
  stackRestore(orig);
  const res = __js2python_bigint(resInt);
  _Py_DecRef(resInt);
  return res;
}

/**
 * This function converts immutable types. numbers, bigints, strings,
 * booleans, undefined, and null are converted. PyProxies are unwrapped.
 *
 * If `value` is of any other type then `undefined` is returned.
 *
 * If `value` is one of those types but an error is raised during conversion,
 * we throw a PropagateError to propagate the error out to C. This causes
 * special handling in the EM_JS wrapper.
 */
function js2python_convertImmutable(
  value: any,
): PyObjectPtr | undefined {
  let result = js2python_convertImmutableInner(value);
  if (result === 0) {
    throw new PropagateError();
  }
  return result;
}
// js2python_convertImmutable is used from js2python.c so we need to add it
// to Module.
Module.js2python_convertImmutable = js2python_convertImmutable;

/**
 * Returns a pointer to a Python object, 0, or undefined.
 *
 * If we return 0 it means we tried to convert but an error occurred, if we
 * return undefined, no conversion was attempted.
 */
function js2python_convertImmutableInner(value: any): PyObjectPtr | undefined {
  let type = typeof value;
  if (type === "string") {
    return js2python_string(value);
  } else if (type === "number") {
    if (Number.isSafeInteger(value)) {
      return _PyLong_FromDouble(value);
    } else {
      return _PyFloat_FromDouble(value);
    }
  } else if (type === "bigint") {
    return js2python_bigint(value);
  } else if (value === undefined) {
    return __js2python_none();
  } else if (value === null) {
    return __js2python_null();
  } else if (value === true) {
    return __js2python_true();
  } else if (value === false) {
    return __js2python_false();
  } else if (API.isPyProxy(value)) {
    const { props, shared } = Module.PyProxy_getAttrs(value);
    if (props.roundtrip) {
      return _JsProxy_create(value);
    } else {
      return __js2python_pyproxy(shared.ptr);
    }
  }
  return undefined;
}

function js2python_convertList(
  obj: ArrayLike<any>,
  context: ConversionContext,
): PyObjectPtr {
  let list = _PyList_New(obj.length);
  if (list === 0) {
    return 0;
  }
  try {
    context.cache.set(obj, list);
    const length = obj.length;
    for (let i = 0; i < length; i++) {
      const item = js2python_convert_with_context(obj[i], context);
      // PyList_SetItem steals a reference to item no matter what
      if (_PyList_SetItem(list, i, item) === -1) {
        throw new PropagateError();
      }
    }
  } catch (e) {
    _Py_DecRef(list);
    throw e;
  }

  return list;
}

function js2python_convertMap(
  obj: Map<any, any>,
  entries: Iterable<[any, any]>,
  context: ConversionContext,
): PyObjectPtr {
  let dict = _PyDict_New();
  if (dict === 0) {
    return 0;
  }
  let key_py: PyObjectPtr | undefined = 0;
  let value_py: PyObjectPtr = 0;
  try {
    context.cache.set(obj, dict);
    for (let [key_js, value_js] of entries) {
      key_py = js2python_convertImmutable(key_js);
      if (key_py === undefined) {
        let key_type =
          (key_js.constructor && key_js.constructor.name) || typeof key_js;
        throw new Error(
          `Cannot use key of type ${key_type} as a key to a Python dict`,
        );
      }
      value_py = js2python_convert_with_context(value_js, context);

      if (_PyDict_SetItem(dict, key_py, value_py) === -1) {
        throw new PropagateError();
      }
      _Py_DecRef(key_py);
      key_py = 0;
      _Py_DecRef(value_py);
      value_py = 0;
    }
  } catch (e) {
    // key_py is undefined if the key couldn't be converted.
    _Py_DecRef(key_py ?? 0);
    _Py_DecRef(value_py);
    _Py_DecRef(dict);
    throw e;
  }
  return dict;
}

/**
 * Like js2python_convertMap, but for plain objects. Iterating over Object.keys()
 * instead of Object.entries() avoids allocating an array for each entry.
 */
function js2python_convertObject(
  obj: { [key: string]: any },
  context: ConversionContext,
): PyObjectPtr {
  let dict = _PyDict_New();
  if (dict === 0) {
    return 0;
  }
  let value_py: PyObjectPtr = 0;
  try {
    context.cache.set(obj, dict);
    for (const key_js of Object.keys(obj)) {
      // keyCache is used to reuse Python strings for the same key.
      // It is useful, for example, when converting a array of JSON values:
      // [ { id: 1, name: "Alice" }, { id: 2, name: "Bob" } ]
      let key_py = context.keyCache.get(key_js);
      if (key_py === undefined) {
        key_py = js2python_string(key_js);
        context.keyCache.set(key_js, key_py);
      }
      value_py = js2python_convert_with_context(obj[key_js], context);
      if (_PyDict_SetItem(dict, key_py, value_py) === -1) {
        throw new PropagateError();
      }
      _Py_DecRef(value_py);
      value_py = 0;
    }
  } catch (e) {
    _Py_DecRef(value_py);
    _Py_DecRef(dict);
    throw e;
  }
  return dict;
}

function js2python_convertSet(
  obj: Set<any>,
  context: ConversionContext,
): PyObjectPtr {
  let set = _PySet_New(0);
  if (set === 0) {
    return 0;
  }
  let key_py: PyObjectPtr | undefined = 0;
  try {
    context.cache.set(obj, set);
    for (let key_js of obj) {
      key_py = js2python_convertImmutable(key_js);
      if (key_py === undefined) {
        let key_type =
          (key_js.constructor && key_js.constructor.name) || typeof key_js;
        throw new Error(
          `Cannot use key of type ${key_type} as a key to a Python set`,
        );
      }
      const err = _PySet_Add(set, key_py);
      if (err === -1) {
        throw new PropagateError();
      }
      _Py_DecRef(key_py);
      key_py = 0;
    }
  } catch (e) {
    // key_py is undefined if the key couldn't be converted.
    _Py_DecRef(key_py ?? 0);
    _Py_DecRef(set);
    throw e;
  }
  return set;
}

function checkBoolIntCollision(obj: Map<any, any> | Set<any>, ty: string) {
  if (obj.has(1) && obj.has(true)) {
    throw new Error(
      `Cannot faithfully convert ${ty} into Python since it ` +
        "contains both 1 and true as keys.",
    );
  }
  if (obj.has(0) && obj.has(false)) {
    throw new Error(
      `Cannot faithfully convert ${ty} into Python since it ` +
        "contains both 0 and false as keys.",
    );
  }
}

/**
 * Convert mutable types: Array, Map, Set, and Objects whose prototype is
 * either null or the default. Anything else is wrapped in a Proxy. This
 * should only be used on values for which js2python_convertImmutable
 * returned `undefined`.
 */
function js2python_convertOther(
  value: any,
  context: ConversionContext,
): PyObjectPtr | undefined {
  let typeTag = getTypeTag(value);
  if (
    Array.isArray(value) ||
    typeTag === "[object HTMLCollection]" ||
    typeTag === "[object NodeList]"
  ) {
    return js2python_convertList(value, context);
  }
  if (typeTag === "[object Map]" || value instanceof Map) {
    checkBoolIntCollision(value, "Map");
    return js2python_convertMap(value, value.entries(), context);
  }
  if (typeTag === "[object Set]" || value instanceof Set) {
    checkBoolIntCollision(value, "Set");
    return js2python_convertSet(value, context);
  }
  if (
    typeTag === "[object Object]" &&
    (value.constructor === undefined || value.constructor.name === "Object")
  ) {
    return js2python_convertObject(value, context);
  }
  if (typeTag === "[object ArrayBuffer]" || ArrayBuffer.isView(value)) {
    let [format_utf8, itemsize] = API.get_buffer_datatype(value);
    if (itemsize) {
      return _JsBuffer_CopyIntoMemoryView(
        value,
        value.byteLength,
        format_utf8,
        itemsize,
      );
    }
  }
  return undefined;
}

/**
 * Convert a JavaScript object to Python to a given depth.
 */
function js2python_convert_with_context(
  value: any,
  context: ConversionContext,
): PyObjectPtr {
  let result = js2python_convertImmutable(value);
  if (result !== undefined) {
    return result;
  }
  if (context.depth === 0) {
    return _JsProxy_create(value);
  }
  result = context.cache.get(value);
  if (result !== undefined) {
    _Py_IncRef(result);
    return result;
  }
  context.depth--;
  try {
    result = js2python_convertOther(value, context);
    if (result !== undefined) {
      return result;
    }
    if (!context.defaultConverter) {
      return _JsProxy_create(value);
    }
    let result_js = context.defaultConverter(
      value,
      context.converter,
      context.cacheConversion,
    );
    result = js2python_convertImmutable(result_js);
    if (API.isPyProxy(result_js)) {
      Module.pyproxy_destroy(result_js, "", false);
    }
    if (result !== undefined) {
      return result;
    }
    return _JsProxy_create(result_js);
  } finally {
    context.depth++;
  }
}

/**
 * Convert a JavaScript object to Python to a given depth.
 */
function js2python_convert(
  val: any,
  {
    depth,
    defaultConverter,
  }: { depth: number; defaultConverter?: DefaultConverter },
): PyObjectPtr {
  let context: ConversionContext = {
    cache: new Map(),
    keyCache: new Map(),
    depth,
    defaultConverter,
    converter: (x) =>
      Module.pyproxy_new(js2python_convert_with_context(x, context)),
    cacheConversion(input, output) {
      if (API.isPyProxy(output)) {
        context.cache.set(input, Module.PyProxy_getPtr(output));
      } else {
        throw new Error("Second argument should be a PyProxy!");
      }
    },
  };
  try {
    return js2python_convert_with_context(val, context);
  } finally {
    for (const key of context.keyCache.values()) {
      _Py_DecRef(key);
    }
  }
}

Module.js2python_convert = js2python_convert;
