import { scheduleCallback } from "./scheduler";
import { type FSSnapshotIndex, restoreFS, serializeFS } from "./fs/snapshot";

declare var Module: any;

/** @private */
API.getExpectedKeys = function () {
  return [
    null,
    API.config.jsglobals,
    API.public_api,
    API,
    scheduleCallback,
    API,
    API.public_api.loadedPackages,
  ];
};

// Symbol used in our serializer to get the access list
const getAccessorList = Symbol("getAccessorList");
// Symbol used to unwrap receivers
const getObject = Symbol("getObject");
/**
 * @private
 */
export function makeGlobalsProxy(
  obj: any,
  accessorList: (string | symbol)[] = [],
): any {
  return new Proxy(obj, {
    get(target, prop, receiver) {
      if (prop === getAccessorList) {
        return accessorList;
      }
      if (prop === getObject) {
        return target;
      }
      // @ts-ignore
      const orig = Reflect.get(...arguments);
      const descr = Reflect.getOwnPropertyDescriptor(target, prop);
      // We're required to return the original value unmodified if it's an own
      // property with a non-writable, non-configurable data descriptor
      if (descr && descr.writable === false && !descr.configurable) {
        return orig;
      }
      // Or an accessor descriptor with a setter but no getter
      if (descr && descr.set && !descr.get) {
        return orig;
      }
      if (!["object", "function"].includes(typeof orig)) {
        return orig;
      }
      return makeGlobalsProxy(orig, [...accessorList, prop]);
    },
    apply(target, thisArg, argumentList) {
      // If thisArg is a GlobalsProxy it may break APIs that expect the receiver
      // to be unmodified. Unwrap any GlobalsProxy before making the call.
      thisArg = thisArg?.[getObject] ?? thisArg;
      return Reflect.apply(target, thisArg, argumentList);
    },
    getPrototypeOf() {
      // @ts-ignore
      return makeGlobalsProxy(Reflect.getPrototypeOf(...arguments), [
        ...accessorList,
        "[getProtoTypeOf]",
      ]);
    },
  });
}

type SerializedHiwireValue =
  | { path: string[] }
  | { serialized: any }
  | { API: true }
  | null;

/**
 * The result of serializeHiwireState.
 * @hidden
 */
export type HiwireState = {
  hiwireKeys: SerializedHiwireValue[];
  immortalKeys: string[];
};

/**
 * @hidden
 */
export type SnapshotConfig = {
  hiwire: HiwireState;
  fs: FSSnapshotIndex;
};

const SNAPSHOT_MAGIC = 0x706e7300; // "\x00snp"
// Layout of a snapshot:
//
//   header | json config | file system contents | padding | linear memory
//
// The linear memory starts at "offset to binary" and goes to the end.
const HEADER_SIZE_IN_BYTES =
  4 /* magic */ +
  4 /* offset to binary */ +
  4 /* json length */ +
  4 /* padding */ +
  32; /* build id */

function encodeBuildId(buildId: string, buffer: Uint32Array): void {
  if (buffer.length !== 8) {
    throw new Error("Expected 256 bit buffer");
  }
  for (let i = 0; i < 32; i++) {
    buffer[i] = parseInt(buildId.slice(i * 8, (i + 1) * 8), 16);
  }
}

function decodeBuildId(buffer: Uint32Array): string {
  if (buffer.length !== 8) {
    throw new Error("Expected 256 bit buffer");
  }
  return Array.from(buffer, (n) => n.toString(16).padStart(8, "0")).join("");
}

function checkEntry(index: number, value: any, expected: any): void {
  if (value === expected) {
    return;
  }
  if (typeof expected === "function" && typeof value !== "function") {
    console.warn(expected, value);
    throw new Error(`Expected function at index ${index}`);
  }
  let isOkay = false;
  try {
    isOkay = JSON.stringify(value) === JSON.stringify(expected);
  } catch (e) {
    // first comparison returned false and stringify raised
    console.warn(e);
  }
  if (!isOkay) {
    console.warn(expected, value);
    throw new Error(`Unexpected hiwire entry at index ${index}`);
  }
}

// The expected number of static js variables.
// We double check that this is still right in makeSnapshot (when creating the
// snapshot) and in syncUpSnapshotLoad1 (when using it).
const NUM_STATIC_JS_REFS = 6;

/**
 * Check that the last static js ref in the immortal table is the novalue
 * sentinel. The sentinel is an opaque wasm-gc struct so we compare it by
 * identity against Module.novalue.
 */
function checkJsNoValue() {
  const shouldBeJsNoValue = Module.__hiwire_immortal_get(NUM_STATIC_JS_REFS);
  if (shouldBeJsNoValue !== Module.novalue) {
    throw new Error(
      `Internal error: expected js_no_value object at index ${NUM_STATIC_JS_REFS}`,
    );
  }
}

API.serializeHiwireState = function (
  serializer?: (obj: any) => any,
  checkEntryFn?: (index: number, value: any, expected: any) => void,
): HiwireState {
  if (!checkEntryFn) {
    checkEntryFn = checkEntry;
  }
  const hiwireKeys: SerializedHiwireValue[] = [];
  const expectedKeys = API.getExpectedKeys();
  for (let i = 0; i < expectedKeys.length; i++) {
    let value;
    try {
      value = Module.__hiwire_get(i);
    } catch (e) {
      throw new Error(`Failed to get value at index ${i}`);
    }
    checkEntry(i, value, expectedKeys[i]);
  }

  for (let i = expectedKeys.length; ; i++) {
    let value;
    try {
      value = Module.__hiwire_get(i);
    } catch (e) {
      break;
    }
    if (!["object", "function"].includes(typeof value)) {
      throw new Error(
        `Unexpected object of type ${typeof value} at index ${i}`,
      );
    }
    if (value === null) {
      hiwireKeys.push(value);
      continue;
    }
    let path;
    try {
      path = value[getAccessorList];
    } catch (e) {}
    if (path) {
      hiwireKeys.push({ path });
      continue;
    }
    if (value === API) {
      hiwireKeys.push({ API: true });
      continue;
    }
    if (serializer) {
      const serialized = serializer(value);
      try {
        JSON.stringify(serialized);
      } catch (e) {
        console.warn(
          `Serializer returned result that cannot be JSON.stringify'd at index ${i}.`,
        );
        console.warn("  Input: ", value);
        console.warn("  Output:", serialized);
        throw new Error(
          `Serializer returned result that cannot be JSON.stringify'd at index ${i}.`,
        );
      }
      hiwireKeys.push({ serialized });
      continue;
    }
    throw new Error(`Can't serialize object at index ${i}`);
  }
  const immortalKeys = [];
  checkJsNoValue();
  for (let i = NUM_STATIC_JS_REFS + 1; ; i++) {
    let v;
    try {
      v = Module.__hiwire_immortal_get(i);
    } catch (e) {
      break;
    }
    if (typeof v !== "string") {
      throw new Error("Expected a string");
    }
    immortalKeys.push(v);
  }
  return {
    hiwireKeys,
    immortalKeys,
  };
};

API.makeSnapshot = function (serializer?: (obj: any) => any): Uint8Array {
  if (!API.config._makeSnapshot) {
    throw new Error(
      "makeSnapshot only works if you passed the makeSnapshot option to loadPyodide",
    );
  }
  // The memory refers to the code of the shared libraries by table index and
  // to their data by address. We don't record where they were loaded so we
  // can't put them back in the same place.
  const loadedLibs = Object.keys(Module.LDSO.loadedLibsByName).filter(
    (name) => name !== "__main__",
  );
  if (loadedLibs.length > 0) {
    throw new Error(
      "Cannot make a memory snapshot after loading shared libraries: " +
        loadedLibs.join(", "),
    );
  }
  const fs = serializeFS(Module.FS);
  const snapshotConfig: SnapshotConfig = {
    hiwire: API.serializeHiwireState(serializer),
    fs: fs.index,
  };
  const json = new TextEncoder().encode(JSON.stringify(snapshotConfig));
  const fsOffset = HEADER_SIZE_IN_BYTES + json.length;
  // align to 16 bytes
  const snapshotOffset = Math.ceil((fsOffset + fs.size) / 16) * 16;
  const snapshot = new Uint8Array(snapshotOffset + Module.HEAP8.length);
  snapshot.set(json, HEADER_SIZE_IN_BYTES);
  let pos = fsOffset;
  for (const chunk of fs.chunks) {
    snapshot.set(chunk, pos);
    pos += chunk.length;
  }
  const uint32View = new Uint32Array(snapshot.buffer);
  uint32View[0] = SNAPSHOT_MAGIC;
  uint32View[1] = snapshotOffset;
  uint32View[2] = json.length;
  uint32View[3] = 0; // padding
  encodeBuildId(API.config.BUILD_ID, uint32View.subarray(4, 4 + 8));
  snapshot.subarray(snapshotOffset).set(Module.HEAP8);
  return snapshot;
};

API.restoreSnapshot = function (snapshot: Uint8Array): SnapshotConfig {
  const uint32View = new Uint32Array(
    snapshot.buffer,
    snapshot.byteOffset,
    snapshot.byteLength / 4,
  );
  if (uint32View[0] !== SNAPSHOT_MAGIC) {
    throw new Error("Snapshot has invalid magic number");
  }
  const snapshotOffset = uint32View[1];
  const jsonLength = uint32View[2];
  const buildId = decodeBuildId(uint32View.subarray(4, 4 + 8));
  if (buildId !== API.config.BUILD_ID) {
    throw new Error(
      "Snapshot build id mismatch\n" +
        `expected: ${API.config.BUILD_ID}\n` +
        `got     : ${buildId}\n`,
    );
  }
  const jsonBuf = snapshot.subarray(
    HEADER_SIZE_IN_BYTES,
    HEADER_SIZE_IN_BYTES + jsonLength,
  );
  const jsonStr = new TextDecoder().decode(jsonBuf);
  const snapshotConfig: SnapshotConfig = JSON.parse(jsonStr);
  // The files are views into this buffer and writing to a file can write to
  // the buffer, so we need our own copy.
  const fsData = snapshot.slice(
    HEADER_SIZE_IN_BYTES + jsonLength,
    snapshotOffset,
  );
  restoreFS(Module.FS, snapshotConfig.fs, fsData);
  // @ts-ignore
  Module.HEAP8.set(snapshot.subarray(snapshotOffset));
  return snapshotConfig;
};

/**
 * Set up some of the JavaScript state that is normally set up by C
 * initialization code. TODO: adjust C code to simplify.
 *
 * This is divided up into two parts: syncUpSnapshotLoad1 has to happen at the
 * beginning of finalizeBootstrap before the public API is setup,
 * syncUpSnapshotLoad2 happens near the end so that API.public_api exists.
 *
 * This code is quite sensitive to the details of our setup, so it might break
 * if we move stuff around far away in the code base. Ideally over time we can
 * structure the code to make it less brittle.
 * @private
 */
export function syncUpSnapshotLoad1() {
  // Usually importing _pyodide_core would trigger jslib_init but we need to manually call it.
  Module._jslib_init();
  // We expect everything after this in the immortal table to be interned strings.
  // We need to know where to start looking for the strings so that we serialized correctly.
  checkJsNoValue();
  // Set API._pyodide to a proxy of the _pyodide module.
  // Normally called by import _pyodide.
  Module._init_pyodide_proxy();
  // FIXME: The Pyodide snapshot messes with the Emscripten counter that determines whether the runtime
  // should be kept alive or not. Without this, the Emscripten runtime will exit the Pyodide module
  // when we calls an Emscripten API that changes the counter, such as dlopen.
  // To prevent this, we manually push a counter to adjust the counter to 1.
  Module.runtimeKeepalivePush();
}

function tableSet(idx: number, val: any): void {
  if (Module.__hiwire_set(idx, val) < 0) {
    throw new Error("table set failed");
  }
}

/**
 * Fill in the JsRef table.
 * @private
 */
export function syncUpSnapshotLoad2(
  jsglobals: any,
  snapshotConfig: SnapshotConfig,
  deserializer?: (serialized: any) => any,
) {
  const expectedKeys = API.getExpectedKeys();
  expectedKeys.forEach((v, idx) => tableSet(idx, v));
  snapshotConfig.hiwire.hiwireKeys.forEach((e, idx) => {
    let x;
    if (!e) {
      x = e;
    } else if ("path" in e) {
      x = e.path.reduce((x, y) => x[y], jsglobals) || null;
    } else if ("API" in e) {
      x = API;
    } else {
      if (!deserializer) {
        throw new Error(
          "You must pass an appropriate deserializer as _snapshotDeserializer",
        );
      }
      x = deserializer(e.serialized);
    }
    // @ts-ignore
    tableSet(expectedKeys.length + idx, x);
  });
  snapshotConfig.hiwire.immortalKeys.forEach((v) =>
    Module.__hiwire_immortal_add(v),
  );
}
