---
myst:
  substitutions:
    API: "<span class='badge badge-warning'>API Change</span>"
    Enhancement: "<span class='badge badge-success'>Enhancement</span>"
    Performance: "<span class='badge badge-info'>Performance</span>"
    Feature: "<span class='badge badge-success'>Feature</span>"
    Fix: "<span class='badge badge-success'>Fix</span>"
    Update: "<span class='badge badge-success'>Update</span>"
    ABI: "<span class='badge badge-danger'>ABI Break</span>"
    Breaking: "<span class='badge badge-danger'>BREAKING CHANGE</span>"
---

(changelog)=

# Change Log

## Unreleased

### General

- {{ Fix }} Fixed concurrent promise rejections overwriting each other and
  falsy rejection values being dropped in `run_sync`.
  {pr}`6683`

- {{ Fix }} Accessing `headers` property of the `pyfetch` and `pyxhr` responses
  now returns a `email.message.Message` object instead of a `dict`. {pr}`6303`

- {{ Fix }} Fixed failed TCP connections under `NodeSockFS` triggering an
  unhandled promise rejection in Node.js and leaving the socket stuck in
  `EISCONN` on retry.
  {pr}`6670`

- {{ Fix }} Fixed `uv` failing to inspect the Pyodide interpreter or a Pyodide
  virtual environment on Windows.
  {pr}`6630`

- {{ Breaking }} Removed support for JSPI with Node 20. This support used an
  early version of the JSPI proposal. Node 20 is end of life since March 2026.
  {pr}`6465`

- {{ Fix }} With JSPI, `asyncio.Runner` and `asyncio.run(..., loop_factory=...)`
  can now be used while the `WebLoop` is running, like `asyncio.run()`.
  {pr}`6633`

- {{ Fix }} The running event loop is now saved and restored per task when stack
  switching, so the loop that a `WebLoop` callback installs no longer leaks into
  code that runs later, such as calls from JavaScript.
  {pr}`6633`

- {{ Breaking }} `WebLoop.close()` now closes the event loop instead of being
  ignored, except on the event loop that Pyodide starts with. A closed loop
  discards the callbacks it has not run yet and raises
  `RuntimeError("Event loop is closed")` when asked to schedule new ones. This
  affects loops made by `asyncio.new_event_loop()` and `asyncio.Runner`.
  {pr}`6633`

- {{ Breaking }} The minimum supported runtimes are now Firefox 131, Chrome
  132, Safari 18.4, and Node.js 22.3. Pyodide is also broken on iOS versions
  less than 18.6 because of a WebKit bug. Pyodide now requires a JavaScript
  runtime that supports WebAssembly GC: the fallbacks for runtimes without it
  are removed, including the JavaScript call trampoline in CPython.
  {pr}`6465` {pr}`6637` {pr}`6658` {pr}`6706` {pr}`6707` {pr}`6708`

- {{ Enhancement }} If JSPI is used and stack switching is not possible, instead
  of a fatal error, Pyodide will raise a `JsException` wrapping the
  `WebAssembly.SuspendError` that the browser engine raises.
  {pr}`6580`

- {{ Update }} Upgraded libffi to 3.8.1. This fixes `ctypes` calls and
  callbacks failing once the WebAssembly heap has grown past 2 GiB.
  {pr}`6560`

- {{ Feature }} The `sqlite3` module now supports loadable extensions:
  `sqlite3.Connection.enable_load_extension()` and
  `sqlite3.Connection.load_extension()` are now available.
  {pr}`6533`

- {{ Enhancement }} JSPI is now tested on Firefox, which enables it by default
  since Firefox 160.
  {pr}`6572`

- {{ Fix }} JavaScript errors without a `stack` property are now converted to
  `JsException`.
  {pr}`6653`

- {{ Fix }} The command line runner now exits with the status passed to
  `os._exit()` when it is called from an `atexit` handler, from an event loop
  callback, or from a finalizer that runs at exit.
  {pr}`6596`

- {{ Fix }} The command line runner now finalizes the interpreter after an
  uncaught exception, so `atexit` handlers run and buffered output is flushed.
  {pr}`6596`

- {{ Fix }} In Node.js, the default standard streams now work when
  `process.stdout`, `process.stderr` or `process.stdin` are not backed by a file
  descriptor, e.g., in a worker thread. Previously, printing (including the
  messages printed by `loadPackage`) raised `OSError: [Errno 29] I/O error`.
  In this case, stdin is now treated as empty and reading from it returns EOF.
  {pr}`6555`

- {{ Breaking }} `pyodide.js` now is a wrapper around `pyodide.mjs`. We
  encourage users who still include `pyodide.js` to switch to  using
  `pyodide.mjs` directly if possible.
  {pr}`6684`

### JavaScript API

- {{ Fix }} In Node.js, {js:func}`~pyodide.loadPackage` now fetches absolute
  wheel URLs in a lock file directly, including those saved by
  `micropip.freeze()`.
  {pr}`6691`

- {{ Fix }} {js:func}`~pyodide.loadPackage` now rejects with an
  `AggregateError` if one or more packages fail to load instead of only logging
  the errors. Successfully loaded packages are not rolled back. This also
  prevents `micropip.install()` from reporting a successful lockfile
  installation when a package failed to install.
  {pr}`6579`

- {{ Enhancement }} Added a `maxMemoryBytes` option to {js:func}`~exports.loadPyodide`
  that caps how far the WebAssembly heap of that instance may grow. Once the
  total heap reaches the limit, further allocations fail with a `MemoryError`.
  {pr}`6483`

- {{ Fix }} {js:func}`~exports.loadPyodide` now rejects when `pyodide.asm.wasm`
  fails to load or instantiate. Before, it never settled.
  {pr}`6584`

- {{ Fix }} When the request for the lock file fails with an HTTP error, or
  returns something that isn't JSON, {js:func}`~exports.loadPyodide` now
  rejects saying which file failed and why. Before, it parsed the error page
  as JSON and rejected with a bare `SyntaxError`.
  {pr}`6615`

- {{ API }} `pyodide.registerComlink()` is deprecated and has no effect. It
  never worked as intended: Comlink proxies were always detected like ordinary
  JavaScript objects.
  {pr}`6541`

- {{ Fix }} Concurrent calls to {js:func}`~pyodide.loadPackage` with
  `messageCallback` or `errorCallback` no longer race on shared callback state,
  misroute log messages between calls, or leak callbacks to subsequent calls.
  {pr}`6641`
- {{ Fix }} Fixed an infinite loop and buffer over-read in
  {js:func}`~pyodide.setStdin` when a custom `stdin` callback returns numeric
  character codes, and returned immediately on zero-length reads.
  {pr}`6636`

- {{ Performance }} Shared libraries inside a package are no longer all
  compiled while the package is installing. By default only libraries of 8MiB
  or more, which Chromium refuses to compile synchronously on the main thread,
  are compiled during installation; the rest are compiled when they are first
  imported. This makes {js:func}`pyodide.loadPackage` faster and avoids
  compiling libraries that are never imported. The threshold can be configured
  with the `sharedLibraryPreloadThreshold` option of
  {js:func}`~exports.loadPyodide`; pass `0` to get the previous behavior.
  {pr}`6422`

### Python API

- {{ Fix }} Tracebacks for code run with a `filename` now show carets under the
  right characters when the source was indented.
  {pr}`6576`

- {{ Fix }} {py:func}`pyodide.code.eval_code` with
  `return_mode="last_expr_or_assign"` now returns `None` instead of raising a
  `NameError` when the last statement is a bare annotation such as `x: int`.
  {pr}`6583`

- {{ Fix }} `pyfetch` raises `OSError` again instead of `AbortError` when a
  request fails for a reason other than an abort, such as a network or CORS
  error. When reading the body of a `FetchResponse` fails the same way, its
  methods now raise `OSError` instead of `AttributeError`.
  {pr}`6601`

- {{ Fix }} {py:func}`pyodide.code.relaxed_call` and
  `PyProxy.callRelaxed` now work on callables that are not hashable,
  such as instances of a dataclass that defines `__call__`.
  {pr}`6589`

- {{ Fix }} `ssl.SSLContext.wrap_socket()` now keeps the timeout of the socket
  it wraps. Previously the wrapped socket lost the timeout and reads raised
  `BlockingIOError`, so HTTPS requests made with a timeout, such as
  `urllib.request.urlopen(url, timeout=10)`, failed with Node.js sockets.
  {pr}`6661`

- {{ Fix }} {py:func}`pyodide.code.eval_code_async` no longer disables top-level
  `await` when `flags` is passed.
  {pr}`6686`

### Python / JavaScript type conversions

- {{ Feature }} Added {js:meth}`PyProxy.is() <pyodide.ffi.PyProxy.is>` to check
  whether two `PyProxy` objects refer to the same Python object.
  {pr}`6698`

- {{ Breaking }} Removed the deprecated `JsProxy.as_object_map()`. Use
  {py:meth}`JsProxy.as_py_json() <pyodide.ffi.JsProxy.as_py_json>` instead.
  {pr}`6665`

- {{ Fix }} Fixed a memory leak that could occur when a JavaScript error passed
  through Python exception-handling code.
  {pr}`6578`

- {{ Enhancement }} Pyodide now supports `Float16Array`. It will translate half
  float Python buffers into `Float16Array` and vice versa. Converting a half
  float buffer requires a JavaScript runtime with `Float16Array` support.
  {pr}`6005`

- {{ Performance }} The internal "no value" sentinel used during Python to
  JavaScript conversion is now a wasm-gc object, like the error sentinel. This
  means checking for it no longer requires calling out to JavaScript.
  {pr}`6519`

- {{ Fix }} `toJs()` no longer raises a `ConversionError` for dictionary keys
  that are also properties of `Object.prototype`, such as `toString` or
  `constructor`.
  {pr}`6566`

- {{ Fix }} Fixed a stack buffer overflow in `JsProxy` subtype creation when
  wrapping JavaScript objects that combine many traits (such as `Array`,
  iterator, map-like, thenable, and error properties).
  {pr}`6650`
- {{ Fix }} Calling `throw()` on a JavaScript iterator obtained from a
  `PyProxy` iterable no longer triggers a fatal error and now propagates the
  thrown error to the caller while cleaning up the underlying Python iterator.
  {pr}`6639`

- {{ Fix }} Converting a big endian 64 bit integer buffer to JavaScript no
  longer corrupts values such as `-1` in Safari and Bun. The byte swap went
  through a `float64`, and JavaScriptCore replaces any value whose bytes look
  like a NaN with a canonical NaN.
  {pr}`6646`

- {{ Fix }} Converting a `ctypes` array to JavaScript no longer returns the
  first element repeated. `ctypes` does not fill in the strides of its buffers,
  which Pyodide assumed were always present.
  {pr}`6645`

- {{ Fix }} Extending or concatenating a JavaScript `Array` proxy from Python
  (`extend()`, `+`, `+=`) with a non-iterable now raises `TypeError` instead of
  crashing WebAssembly, and no longer leaks references to the iterable or its
  yielded elements.
  {pr}`6660`

- {{ Fix }} Fixed a bug where SystemError was thrown when a JS iterator's next() returns null.
  {pr}`6635`

- {{ Fix }} Calling `bind_sig()` or `as_py_json()` on non-callable `JsProxy`
  objects (such as buffers or errors) no longer crashes the runtime.
  {pr}`6662`

## Version 314.0.8

_November 13, 2026_

### General

- {{ Fix }} Fixed a fatal error when using pybind11 extensions that acquire the
  GIL. PyBind11 caches a thread state in a TLS variable, which since we only
  have one thread is a global. It then assumes it can restore this tstate.
  However, {pr}`6421` gave each stack switching task a thread state of its own,
  violating this assumption. There is now a single thread state again, just like
  the way greenlet handles stack switching.
  {pr}`6466` {pr}`6487`

- {{ Fix }} Stack switching now works with Safari on iOS. This drops support for
  iOS versions 18.0 -- 18.5 but nobody should be running those versions because
  they have unpatched security vulnerabilities.
  {pr}`6552`

### JavaScript API

- {{ Fix }} Fixed a `SystemError` caused by `pyodide.setDebug(true)`.
  {pr}`6524`

- {{ Fix }} Fixed `PyProxy.getBuffer()` when the address of the buffer is larger
  than 2GB.
  {pr}`6546`

- {{ Fix }} Fixed a bug that `instanceof pyodide.ffi.PyMutableSequence` was true
  for every Python sequence, including `tuple`.
  {pr}`6503`

### Python API

- {{ Fix }} `WebLoop.create_task()` no longer raises an `AttributeError` when a
  task factory is set. It now passes its arguments on to the task factory like
  the default asyncio event loop does.
  {pr}`6525`

- {{ Fix }} `WebLoop.call_later()` and `WebLoop.call_at()` no longer raise
  `ValueError("Can't schedule in the past")` for a delay in the past: as in
  CPython, the callback runs as soon as possible.
  {pr}`6489`

- {{ Fix }} Fixed a new event loop silently replacing the current running loop when
  `asyncio.new_event_loop()` is called. {pr}`6342`

### Python / JavaScript type conversions

- {{ Fix }} Fixed `toJs()` conversion of a dictionary with a list inside with a
  circular reference to the outer dictionary.
  {pr}`6550`

- {{ Fix }} A Python `int` equal to `Number.MAX_SAFE_INTEGER` or
  `-Number.MAX_SAFE_INTEGER` is now converted to a `Number` instead of a
  `BigInt`. {pr}`6510`

- {{ Fix }} `NodeList` and `HTMLCollection` are now converted to a Python list
  when passed to `to_py()`.
  {pr}`6498`

- {{ Fix }} Fixed an exception when converting a multidimensional PIL-style
  buffer to JavaScript with `toJs()`.
  {pr}`6497`

### `python` CLI entrypoint

- {{ Fix }} The Windows `python` CLI now handles paths across multiple drive
  letters by mounting referenced drives at distinct virtual roots such as `/c`
  and `/d`.
  {pr}`6467`

### Build system

- {{ Fix }} The cross-build environment now ships pkg-config files for Python
  (`python-3.14.pc`, `python3.pc`) in the directory
  that `sysconfig.get_config_var("LIBPC")` points to. Before, build systems
  like meson that look Python up via pkg-config could pick up the host
  system's Python headers.
  {pr}`6556`

## Version 314.0.7

_September 14, 2026_

- {{ Feature }} Added a `dedent` option to {js:func}`pyodide.runPython` and
  {js:func}`pyodide.runPythonAsync` (and to the underlying
  {py:func}`pyodide.code.eval_code`, {py:func}`pyodide.code.eval_code_async`
  and {py:class}`pyodide.code.CodeRunner`) to control whether the source is
  dedented before being run. Defaults to `True`, which preserves the existing
  behavior. {pr}`6448`

## Version 314.0.6

_August 25, 2026_

- {{ Fix }} Fixed a regression in the interaction between signal handling and
  stack switching caused by {pr}`6421`.
  {pr}`6435`

- {{ Fix }} `sys.settrace()` and `sys.setprofile()` callbacks are now correctly
  handled when stack switching.
  {pr}`6435`

- {{ Fix }} {py:func}`asyncio.get_running_loop` no longer reports a loop that is
  not actually running from inside a function called with stack switching
  enabled. {pr}`6435`

- {{ Fix }} Fixed `loadPackage()` reporting `No known package with name` when it
  is given a requirement specifier such as `numpy>=1.0`. It now points at
  `micropip.install()`, which does accept them. See {issue}`5135`. {pr}`6432`

## Version 314.0.5

_August 15, 2026_

- {{ Fix }} Fixed several bugs in how the Python thread state is managed when
  stack switching, which made `contextvars` and `threading.local()` behave
  incorrectly around `pyodide.ffi.run_sync()`:

  - Top level code no longer loses its `contextvars` context,
    `threading.local()` values and thread dict when suspended stacks resume in a
    different order than they suspended in.
  - `contextvars` set inside a call that suspends are no longer visible to a
    later unrelated stack switch, and no longer keep the objects they reference
    alive forever.
  - `threading.local()` is now consistently shared with calls that stack
    switch.
  - `sys.set_asyncgen_hooks()` now applies inside a call that stack switches, so
    async generators created there are handed to the event loop that has to shut
    them down.
  - `PyThreadState_Clear()` is now called before `PyThreadState_Delete()`, as
    the C API requires.
  - A Python entry point invoked with stack switching enabled now runs
    with a copy of the `contextvars` context so `ContextVar.set()` calls it makes
    are never visible to the caller afterwards.
  {pr}`6421`

## Version 314.0.4

_August 4, 2026_

- {{ Fix }} Fixed `loop.create_connection()` not handling synthetic IP addresses
  returned by Emscripten's `getaddrinfo()`. {pr}`6397`

## Version 314.0.3

_July 24, 2026_

- {{ Enhancement }} Reduced the standard library size by excluding the
  `zoneinfo/_zoneinfo.py` Python implementation; `zoneinfo.ZoneInfo` continues
  to use the `_zoneinfo` C extension. {pr}`6331`

- {{ Fix }} Fixed startTls() not releasing the stream lock when upgrading a
  socket to TLS, which could cause a crash in some JS runtimes. {pr}`6344`

- {{ Enhancement }} Release archives for cross build envs are now
  also published as `.tar.gz` alongside the existing `.tar.bz2` archives. New
  releases will use `.tar.gz` as the primary format in the cross-build
  environment metadata. {pr}`6346`

## Version 314.0.2

_June 30, 2026_

- {{ Fix }} Fixed a reference-counting bug when copying FFI converters that
  could free a converter's pre/post-convert callback while still in use.
  {pr}`6294`

- {{ Enhancement }} Package changes in the lockfile:
  - healpy is added back to the lockfile, which was removed in 314.0.0 release.
  - scipy is updated from 1.17.1 to 1.18.0
  - Following packages are removed from the lockfile as these packages now have PyEmscripten wheels in PyPI.
    - blosc2
    - fastcan
    - gsw
    - RobotRaconteur

## Version 314.0.1

_June 26, 2026_

- {{ Fix }} `setTimeout()`'s 32-bit signed integer limit was causing a
  `TimeoutOverflowWarning` for delays past ~24.8 days in
  `WebLoop.call_later()`. Finite delays past that limit are now clamped to
  it, and an infinite delay (`asyncio.sleep(math.inf)`) now stays pending
  until cancelled. {pr}`6306`, {pr}`6310`

- {{ Fix }} `PyodideFuture.then()` and `finally_()` no longer hang when the
  source future is cancelled; the cancellation now propagates to the chained
  future. {pr}`6290`

- {{ Fix }} Deserialized JavaScript errors now keep their original type
  (`TypeError`, `RangeError`, etc.) instead of always becoming a plain `Error`.
  {pr}`6291`

- {{ Fix }} `SSLSocket.read()` no longer raises `TypeError` when called with a
  buffer argument. {pr}`6295`

- {{ Fix }} Fixed memory leaks of internal `JsFuncSignature` and `Buffer`
  objects, whose deallocators never freed the object itself. {pr}`6293`

- {{ Fix }} `update()` on a JavaScript `Map` proxy now applies keyword
  arguments instead of silently dropping them. {pr}`6292`

- {{ Fix }} Fixed Node.js socket stream lock release order. {pr}`6312`

- {{ Performance }} Sped up PyProxy creation. {pr}`6280`

- {{ Performance }} Sped up conversion of small integers from Python to JavaScript. {pr}`6279`

- {{ Performance }} Sped up conversion of strings from JavaScript to Python. {pr}`6281`

- {{ Performance }} Sped up conversion of ASCII strings from Python to JavaScript using TextDecoder. {pr}`6283`

- {{ Performance }} Sped up JsProxy operations by caching type flags. {pr}`6282`

## Version 314.0.0

_June 09, 2026_

### General

- {{ Update }} Upgraded to Python 3.14.2. {pr}`6161`

- {{ ABI }} Upgraded Emscripten to 5.0.3 {pr}`6161`

- {{ Breaking }} We do not unvendor stdlibs anymore. `sqlite3` and `lzma` are now bundled into Pyodide by default. The `pydecimal` and `test` packages have been removed from the distribution.
  `pydoc_data` package is still in the distribution but needs to be explicitly loaded with
  `loadPackage("pydoc_data")` to use. The `fullstdlib` option in loadPyodide is deprecated and a no-op.
  {pr}`6151`

- {{ Breaking }} The `ssl` module is now a stub implementation bundled with
  Pyodide instead of being dynamically loaded with OpenSSL. This means the `ssl`
  module is available immediately without loading additional packages, but
  OpenSSL-dependent features (actual SSL/TLS connections, certificate validation,
  etc.) are not available. Code that only imports `ssl` for constants, types, or
  `SSLContext` configuration will continue to work. Code that attempts actual
  SSL operations will raise `NotImplementedError`. Note that socket operations
  using `ssl` never worked in Pyodide even before this change.
  This change saves us more than 3MB (uncompressed) of space when using `ssl` module.
  {pr}`6044`

- {{ Breaking }} We do not provide hash functions in hashlib that are provided by OpenSSL.
  Previously, this was available by running `pyodide.loadPackage('hashlib')` before importing
  hashlib. Now, we do not provide hash functions coming from OpenSSL.
  {pr}`6044`

- {{ Breaking }} `pyodide.asm.js` has been renamed to `pyodide.asm.mjs` to properly indicate it is an ES module.
  This change affects:
  - Classic (non-module) workers: No longer supported
  - Service workers: Instead of statically importing `pyodide.asm.js` they must now statically import `createPyodideModule` from `pyodide.asm.mjs`and pass the result as an argument to `loadPyodide` (see {ref}`using_from_service_worker`)
  - Bundlers: Update configuration to reference the new filename
  {pr}`6111`

- {{ Feature }} The `compression.zstd` module (new in CPython 3.14) is now bundled in
  Pyodide, providing native zstd compression and decompression support via `_zstd`.
  {pr}`6240`

- {{ Fix }} Stack switching used to sometimes leak stack memory, this is now
  fixed. As a side effect, `callPromising()` and `runPythonAsync()` now always
  yields to the event loop once before Python begins executing, so the ordering
  of such calls may change.
  {pr}`6260`

### Python API

- {{ Enhancement }} `PyProxy` now has a `[Symbol.dispose]` method.
  {pr}`6003`

- {{ Enhancement }} `PyBufferView` (the return value of `PyProxy.getBuffer()`)
  now has a `[Symbol.dispose]` method.
  {pr}`6003`

- {{ Enhancement }} If `isatty` is set to true on `stdout` or `stderr` it is now
  possible to set the window size by providing a stdout/stderr handler which
  implements the `getTerminalSize()` method. In particular, the default `stdout`
  and `stderr` in Node now define this handler. These terminal sizes are
  reported by `os.get_terminal_size()` and `shutil.get_terminal_size()`.
  {pr}`6157`

- {{ Enhancement }} Added experimental socket support in Node.js environment.
  {pr}`6191` {pr}`6108` {pr}`6145` {pr}`6166` {pr}`6174`

### JavaScript API

- {{ Enhancement }} A JavaScript object is now treated as an array-like object
  if it has a `length` property and is iterable. Every JsProxy of an array-like
  object now implements subscripting.
  {pr}`5991`

- {{ Enhancement }} It is now possible to slice-subscript a JsProxy of an
  array-like object.
  {pr}`6019`

- {{ Enhancement }} A `JsProxy` of an object with a `[Symbol.dispose]` method is
  now a context manager. A `JsProxy` of an object with a `[Symbol.asyncDispose]`
  method is now an async context manager.
  {pr}`6007` {pr}`6014`

- {{ Enhancement }} Added `pyodide.ffi.JsBigInt` which is a subtype of `int`.
  Now bigint will be translated to Python as a `JsBigInt` and `JsBigInt` will be
  translated to bigint. In particular, this makes bigint round trip. Now Python
  integers greater than 2**53 will round trip to a `JsBigInt`. Since `JsBigInt`
  supports all operations supported by `int`, this change should cause very
  limited backwards incompatibility.
  {pr}`6022`

- {{ Fix }} Fixed invalid refcounting when multiple JS objects that share a reference
  are passed to Python.
  {pr}`6245`

## Version 0.29.5

_September 15, 2026_

{{Fix}} Fix compatibility of python cli with Node 26.

## Version 0.29.4

_May 7, 2026_

- {{ Enhancement }} Made Pyodide compatible with wheels tagged `pyemscripten`.
  {pr}`6180`, {pr}`6203`

- {{ Fix }} Fixed a bug where Python strings that contained codepoints above
  0x00FF would be corrupted when read from JavaScript when they were located at
  a WebAssembly memory address above 2GB. {pr}`6217`

## Version 0.29.3

_January 28, 2026_

- {{ Enhancement }} Improved support for Windows platform in the `python` CLI entrypoint.
  {pr}`6087`

## Version 0.29.2

_January 21, 2026_

- {{ Enhancement }} Improved support for Windows platform in the `python` CLI entrypoint.
  {pr}`6059` {pr}`6058`

- {{ Fix }} Added missing `timeout=None` parameter to
  `pyodide.webloop.WebLoop.shutdown_default_executor()`.
  {pr}`6050`

- {{ Enhancement }} New packages added:
  - Bottleneck (1.6.0)
  - Cartopy (0.25.0) (Disabled in 0.28, re-enabled)
  - geopandas (1.1.1) (Disabled in 0.28, re-enabled)
  - google-crc32c (1.8.0)
  - healpy (1.19.0)
  - ml_dtypes (0.5.4)
  - pyarrow (22.0.0) (Disabled in 0.28, re-enabled)
  - pycdfpp (0.8.5)
  - pyproj (3.7.2) (Disabled in 0.28, re-enabled)
  - pyrodigal (3.7.0)
  - typing-inspection (0.4.2)

## Version 0.29.1

_January 7, 2026_

- {{ Enhancement }} Improved support for Windows/MacOS platform in the `python` CLI entrypoint.
  {pr}`6018` {pr}`6012` {pr}`6026` {pr}`6034` {pr}`6025`

## Version 0.29.0

_October 20, 2025_

- {{ Feature }} Added `pyxhr`, a synchronous HTTP client using XMLHttpRequest
  that provides a requests-like API for making synchronous HTTP requests in
  browser environments. This includes `XHRResponse` class and support for all
  common HTTP methods (GET, POST, PUT, DELETE, HEAD, PATCH, OPTIONS).
  {pr}`5841`

- {{ Feature }} `pyfetch` now works when passed a JS Request object instead of a
  url. {pr}`5866`

- {{ Breaking }} The default behavior of `toJs()`/`to_js` was changed to convert
  dictionaries to JavaScript objects. To opt into the old behavior, pass
  `toJsLiteralMap: true` to `loadPyodide()`. This is deprecated.
  {pr}`5912`

- {{ Breaking }} Deprecated `JsProxy.as_object_map()`. It will be removed in Pyodide
  0.31.0. Use `JsProxy.as_js_json()` instead.
  {pr}`5899`

- {{ Fix }} Fixed a bug where a weird object was used as `this` when there is no
  relevant `this`. See {issue}`5929`.
  {pr}`5937`

### Packages

- {{ Enhancement }} New packages added:
  - bilby.cython (0.5.3)
  - fastapi (0.116.1)
  - highspy (1.11.0)
  - jsonpatch (1.33)
  - jsonpointer (3.0.0)
  - pylimer-tools (0.3.11)
  - python-calamine (0.4.0)
  - starlette (0.47.2)
  - vrplib (2.0.1)

## Version 0.28.3

_September 22, 2025_

- {{ Fix }} In 0.28.2 we accidentally disabled a performance optimization that
  makes the foreign function interface about 5% slower. {pr}`5890`

- {{ Enhancement }} Added ``get_debug``/``set_debug`` methods to webloop. These
  are methods on ``AbstractEventLoop``. There are currently no differences in
  behavior when debug mode is set on the event loop. {pr}`5886`

- {{ Enhancement }} The typescript types for `pyodide.FS` are now slightly more
  complete. {pr}`5863`

## Version 0.28.2

_August 19, 2025_

- {{ Fix }} Fixed a bug where package download and caching did not work in Node.js
  which was introduced in 0.28.1.
  {pr}`5824`

- {{ Enhancement }} Improve error message when a dynamic library fails to load.
  {pr}`5840`

- {{ Fix }} In 0.28.1 we accidentally removed the `PyodideInterface` type
  export. We added it back. {pr}`5827`

## Version 0.28.1

_August 04, 2025_

### General

- {{ Update }} Upgraded `micropip` to 0.10.1 {pr}`5739`

- {{ Fix }} The python CLI is now included in the `pyodide-core` release
  artifact. {pr}`5747`

### Python API

- {{ Fix }} Fixed cancelled futures causing a traceback to be printed.
  {pr}`5784`

- {{ Enhancement }} `json.dumps()` now encodes `jsnull` as `null`. {pr}`5804`

### JavaScript API

- {{ Fix }} Fixed a bug where preloading packages using the `packages` parameter
  of `loadPyodide()` did not work when `lockfileURL` was set to a custom URL.
  {pr}`5737`

- {{ Fix }} Fixed a bug in Node.js which providing a relative path to
  `lockFileURL` parameter of `loadPyodide()` did not work.
  {pr}`5750`

- {{ Enhancement }} Added `lockfileContents` and `packageBaseURL` options to
  `loadPyodide`. This allows providing a lock file as a `Promise` for the
  contents rather than a URL. If `lockfileContents` is provided, then
  `packageBaseURL` must also be provided in order to resolve relative paths in
  the lockfile.
  {pr}`5764`

- {{ Enhancement }} Update typescript types to include `FS.unmount()`.
  {pr}`5788`

### Packages

- {{ Enhancement }} New packages added:
  - audioop-lts (0.2.1)
  - cobs (1.2.1)
  - PyMuPDF (1.26.3)

## Version 0.28.0

_July 4, 2025_

### General

- {{ Update }} Upgraded to Python 3.13.2. {pr}`5498`

- {{ ABI }} Upgraded Emscripten to 4.0.9 {pr}`5343` {pr}`5350` {pr}`5357`
  {pr}`5334` {pr}`5363` {pr}`5360` {pr}`5379` {pr}`5382` {pr}`5333` {pr}`5391`
  {pr}`5397` {pr}`5337` {pr}`5399` {pr}`5401` {pr}`5403` {pr}`5332` {pr}`5557`
  {pr}`5560` {pr}`5595` {pr}`5616` {pr}`5653`

- {{ ABI }} Switched to using WebAssembly exception handling for C++ errors,
  Rust panics, and setjmp/longjmp. Projects and build system helpers that have
  previously set the `-fexceptions` compilation flag **must** switch to using
  `-fwasm-exceptions`. Furthermore, if a project uses `setjmp`/`longjmp`, they
  must now pass `-fwasm-exceptions` or `-sSUPPORT_LONGJMP=wasm` or both at
  compile time and link time.
  {pr}`5320`

- {{ Fix }} Fixed a regression in 0.27.1 which caused Pyodide to crash on iPad +
  Safari. {pr}`5695`

- {{ Enhancement }} Enable WebGL 2 (-sMAX_WEBGL_VERSION=2). WebGL 1 is still
  available but must be required explicitly (for example, by using OpenGL ES
  2.0) {pr}`5708`

### Python API

- {{ Enhancement }} `time.sleep()` will now stack switch if possible. This
  allows other events on the event loop to be processed during the sleep.
  {pr}`5686`

- {{ Enhancement }} Added `JsProxy.to_weakref()` as a helper method equivalent
  to `WeakRef.new(proxy)`. Used it to remove a memory leak that occurs when
  `add_event_listener()` is used and then the DOM element is removed from
  JavaScript.
  {pr}`5687`

### JavaScript API

- {{ Breaking }} When `lockfileURL` is given to `loadPyodide`, the base URL for
  the packages is now calculated from the lockfile URL, not from the `indexURL`.
  {pr}`5652`

- {{ Enhancement }} Added support for custom fetchers to `pyfetch`. {pr}`5653`

- {{ Enhancement }} Property access on a `PyProxy` of a dictionary will now fall
  back to `__getitem__()` if there is no attribute of the given name.
  {pr}`5674`

- {{ Fix }} Fixes a bug where `pyodide.loadPackage()` did not respect
  `messageCallback` and `errorCallback` options in some cases. {pr}`5692`

- {{ Breaking }} JavaScript `null` is now converted to `pyodide.ffi.jsnull` and
  not to `None`. If you want to opt into the old behavior you can pass
  `convertNullToNone: true` to `loadPyodide()`. This compatibility option will
  be removed in a later release of Pyodide.
  {pr}`5719`

- {{ Enhancement }} It is now possible to pass `null` to JavaScript functions
  and assign it to JavaScript properties via `pyodide.ffi.jsnull`.
  {pr}`5719`

### `python` CLI entrypoint

- {{ Fix }} The `python` CLI now mounts the `/tmp` directory. In
  old versions of Emscripten this would crash but was fixed over a year ago.
  {pr}`5477`

### Packages

- {{ Enhancement }} The packages included in the Pyodide distribution are now built
  in a separate repository, [`pyodide/pyodide-recipes`](http://github.com/pyodide/pyodide-recipes/). This decouples the set of packages
  from the Pyodide version and allows people to use the different sets of packages
  easily with different Pyodide versions.
  {pr}`5699`

- {{ Enhancement }} Pyodide now respects the runtime paths of the libraries it loads.
  Previously, packages that put the libraries in a different directory would not work,
  but now they will work as long as the `-rpath` parameter is set correctly during linking.
  {pr}`5610`

- {{ Fix }} Importing matplotlib should now be significantly faster. {pr}`5569`

- {{ Breaking }} The default backend for Matplotlib is now `webagg` instead of
  `matplotlib-pyodide`. `webagg` is a modified version of the WebAgg backend
  that ships with Matplotlib and is more complete that `matplotlib-pyodide`.
  Users who want to use `matplotlib-pyodide` need to explicitly call
  `matplotlib.use("module://matplotlib_pyodide.wasm_backend")`.
  {pr}`5374` {pr}`5398`

- {{ Enhancement }} New packages added:
  - aiohappyeyeballs (2.6.1)
  - blosc2 (3.2.0)
  - diskcache (5.6.3)
  - donfig (0.8.1.post1)
  - imgui-bundle (1.92.0)
  - inspice (1.6.3.3)
  - lz4 (4.4.4)
  - ndindex (1.9.2)
  - platformdirs (4.3.6)
  - ply (3.11)
  - propcache (0.3.0)
  - pytaglib (3.0.1)
  - rustworkx (0.17.0a3)
  - soundfile (0.12.1)
  - texture2ddecoder (1.0.5)
  - ujson (5.10.0)

- {{ Breaking }} The following packages are removed from the Pyodide distribution because of the build issues. We will try to fix them in the future:
  - arro3-compute
  - arro3-core
  - arro3-io
  - Cartopy
  - duckdb
  - gensim
  - geopandas
  - mne
  - osqp
  - polars
  - pyarrow
  - pygame-ce
  - pyproj
  - zarr

## Version 0.27.8

_September 15, 2026_

{{Fix}} Fix compatibility of python cli with Node 26.

## Version 0.27.7

_June 04, 2025_

- {{ Fix }} Fix memory leak caused by `asyncio.sleep(0)` in a WebWorker.
  {pr}`5599`
- {{ Fix }} Add the current working directory to the path instead of `$HOME`.
  {pr}`5630`
- {{ Fix }} Fixed a fatal error when stack switching is enabled on a function
  that raises an asynchronous error.
  {pr}`5678`

- {{ Enhancement }} `pyodide.loadPackage` now prints the output to the `stdout`
  and `stderr` streams that are passed to `loadPyodide()` or by
  `pyodide.setStdout()` and `pyodide.setStderr()`.
  {pr}`5621`

- {{ Breaking }} The `enableRunUntilComplete` option to `loadPyodide()` is
  now on by default. This makes `run_until_complete` block using stack
  switching, or crash if stack switching is disabled. If you need the old no-op
  behavior, pass `enableRunUntilComplete: false` to `loadPyodide()`.
  {pr}`5681`

## Version 0.27.6

_May 15, 2025_

- {{ Enhancement }} Added an `eager_converter` argument to `to_js` which allows
  overriding the default conversion behavior. {pr}`5613`

### `python` CLI entrypoint

- {{ Enhancement }} Stack switching and `asyncio.run()` now work in the `python`
  CLI. {pr}`5544`

### Packages

- Upgraded `fsspec` to 2025.3.2 {pr}`5604`

## Version 0.27.5

_April 04, 2025_

- {{ Enhancement }} Added `fsInit` argument to `loadPyodide()` to schedule a
  hook to run to setup the file system. {pr}`5539`

- {{ Fix }} It's now possible to call JavaScript callables that do not inherit
  from `Function` from the JS FFI.
  {pr}`5555`

### `python` CLI entrypoint

- {{ Enhancement }} The `python` CLI is now included in `pyodide-core-{version}.tar.gz`.
  {pr}`5566`

### Packages

- Added `jiter` 0.8.2 {pr}`5388`
- Added `openai` 1.68.2 {pr}`5536`
- Added `osqp` 1.0.0 {pr}`5510`

## Version 0.27.4

_March 17, 2025_

- {{ Fix }} Uncaught exceptions that occur in Python tasks with no
  `done_callback` will now log a message to the console. {pr}`5479`
- {{ Fix }} Replaced uses of the deprecated `File.lastModifiedDate` property. {pr}`5426`
- {{ Fix }} Correct use of `console.log` to `this.logStdout` in `load-package.ts` {pr}`5514`

### `python` CLI entrypoint

- {{ Enhancement }} The `python` CLI will pass the contents of the `NODEFLAGS`
  environment variable as flags to node when starting. {pr}`5478`
- {{ Fix }} For a Pyodide virtual environment, `.venv-pyodide/bin/python -m pip`
  now works even if the virtual environment has not been sourced.
  {pr}`5448`

### Packages

- Upgraded `PyWavelets` to 1.8.0 {pr}`5387`. Optional runtime requirements SciPy and Matplotlib have been removed, please install them separately.
- {{ Fix }} Removed debug prints from `httpx` {pr}`5385`

## Version 0.27.3

_February 26, 2025_

- Added the `context` parameter to `WebLoop.create_task()` {pr}`5431`

- {{ Fix }} `mountNativeFS` API now correctly propagates the error. {pr}`5434`
- {{ Fix }} `registerJsModule()` now works with non-extensible JS objects, such
  as ES6 modules. {pr}`5452`
- {{ Fix }} The Pyodide CLI runner now works correctly on macs when stdout is
  not a tty. {pr}`5430`
- {{ Fix }} Since 0.27.1, Pyodide has been broken in iOS because iOS ships
  broken wasm-gc support. Pyodide feature detects whether the runtime supports
  wasm-gc and uses it if it is present. Unfortunately, iOS passes the feature
  detection but wasm-gc doesn't work as expected. {pr}`5445`
- Upgraded `micropip` to 0.9.0 {pr}`5461`

### Packages

- Added `h3` 4.2.1 {pr}`5436`
- Added `pcodec` 0.3.3 {pr}`5432`
- Upgraded `narwhals` to 1.24.1 {pr}`5386`
- Upgraded `awkward-cpp` to 44 {pr}`5376`

## Version 0.27.2

_January 23, 2025_

### Packages

- Added `httpx` 0.28.1 {pr}`5302`
- Added `apsw` 3.47.2.0 {pr}`5251`
- Upgraded `scikit-learn` to 1.6.1 {pr}`5342`
- Upgraded `pydantic` to 2.10.5 and fixed a version mismatch with
  `pydantic_core` {pr}`5368`
- Upgraded `packaging` to 24.2 {pr}`5370`

## Version 0.27.1

_January 15, 2025_

- {{ Enhancement }} Improve stack switching performance by using a wasm-gc based
  function signature adaptor when it is available. {pr}`5310`

### Packages

- {{ Fix }} PyArrow was accidentally missing from 0.27.0. Now it's really
  available. {pr}`5300`
- Upgraded `protobuf` to 5.29.2 {pr}`5298`
- Added `css_inline` 0.14.6 {pr}`5304`
- Upgraded `nlopt` to 2.9.1 {pr}`5305`
- Upgraded `zengl` to 2.7.1 {pr}`5258`

## Version 0.27.0

_January 1, 2025_

- {{ Enhancement }} Upgrade to Python 3.12.7.
  {pr}`5149`

- {{ Enhancement }} Add unix-timezones module, which installs Unix compatible
  timezone data in /usr/share/zoneinfo, for use with C/C++ libraries which do
  timezone handling.
  {pr}`4889`

- {{ Enhancement }} `HttpStatusError` now store their the corresponding request
  `status`, `status_message` and `url`
  {pr}`4974`.

- {{ Breaking }} Shared libraries are now loaded locally. This means that packages that
  depend on shared libraries link to the shared libraries explicitly.
  {pr}`4876`

- {{ Enhancement }} Added implementation to abort `pyfetch` and `FetchResponse`
  manually or automatically.
  {pr}`4846`

- {{ Enhancement }} Unvendored stdlibs are now packaged in a wheel format
  {pr}`4902`

- {{ Breaking }} Prebuilt third-party libraries like `openblas`, `openssl`, `zlib` are
  not included in the cross-build env anymore.
  {pr}`4995`

- {{ Enhancement }} Added `JsProxy.as_py_json` method to adapt from JavaScript
  JSON (Arrays and Objects). to Python JSON (lists and dicts).
  {pr}`4666`

- {{ Enhancement }} `pyodide.loadPackage` will now install data files inside the wheel.
  {pr}`5034`

- {{ Enhancement }} `find_imports("import pkg.module.submodule")` will now
  return `["pkg", "pkg.module", "pkg.module.submodule"]`. This improves support
  for namespace packages.
  {pr}`5039`

- {{ Breaking }} Removed `webworker.js` from the distribution files. It was a
  pretty small file, if someone is using it for something they can just copy it into
  their own code.
  {pr}`5114`

- {{ Enhancement }} Enabled `pyodide.FS.trackingDelegate` which can be used to track
  file system operations. See
  [Emscripten docs](https://emscripten.org/docs/api_reference/Filesystem-API.html#FS.trackingDelegate[callback%20name])
  for more information.
  {pr}`5100`

- {{ Enhancement }} When using the Pyodide console, the standard streams inherit
  `TextIOBase` and behave more like normal IO streams. In particular, they have
  methods like `writelines()` and `readlines()`. They still don't have file
  descriptors though.
  {pr}`5056`

- {{ Breaking }} The WASM backend is now the default backend for `matplotlib-pyodide` and
  the HTML5 backend has been disabled, temporarily redirecting to it. Power users
  might see minor incompatibilities and subtle differences. Please see
  https://github.com/pyodide/matplotlib-pyodide/issues/64 and
  https://github.com/pyodide/matplotlib-pyodide/issues/65
  for more information and if you wish to contribute to the discussion.
  {pr}`4510`

### Packages

- Upgraded `numpy` to 2.0.2 {pr}`4925`
- Upgraded `RobotRaconteur` to 1.2.2 {pr}`4925`
- Upgraded `gsw` to 3.6.19 {pr}`4925`
- Upgraded `opencv-python` to 4.10.0.84 {pr}`4925`
- Upgraded `yt` to 4.3.1 {pr}`4925`
- Upgraded `xgboost` to 2.1.2 {pr}`4925`
- Upgraded `autograd` to 1.7.0 {pr}`4925`
- Upgraded `sisl` to 0.15.1 {pr}`4925`
- Upgraded `cartopy` to 0.24.1 {pr}`4925`
- Upgraded `astropy` to 7.0.0 {pr}`4925`
- Upgraded `biopython` to 1.84 {pr}`4925`
- Upgraded `fastparquet` to 2024.5.0 {pr}`4925`
- Upgraded `geopandas` to 1.0.1 {pr}`4925`
- Upgraded `imageio` to 2.36.0 {pr}`4925`
- Upgraded `lightgbm` to 4.5.0 {pr}`4925`
- Upgraded `netcdf4` to 1.7.2 {pr}`4925`
- Upgraded `networkx` to 3.4.2 {pr}`4925`
- Upgraded `numcodecs` to 0.13.1 {pr}`4925`
- Upgraded `pandas` to 2.2.3 {pr}`4893`, {pr}`4925`
- Upgraded `pywavelets` to 1.7.0 {pr}`4925`
- Upgraded `shapely` to 2.0.6 {pr}`4925`
- Upgraded `threadpoolctl` to 3.5.0 {pr}`4925`
- Upgraded `unyt` to 3.0.3 {pr}`4925`
- Upgraded `xarray` to 2024.10.0 {pr}`4925`
- Upgraded `zarr` to 2.18.3 {pr}`4925`
- Upgraded `h5py` to 3.12.1 {pr}`4925`
- Upgraded `cftime` to 1.6.4.post1 {pr}`4925`
- Upgraded `clarabel` to 0.9.0 {pr}`4925`
- Upgraded `ewah_bool_utils` to 1.2.2 {pr}`4925`
- Upgraded `galpy` to 1.10.1 {pr}`4925`
- Upgraded `mne-python` to 1.8.0 {pr}`4925`
- Upgraded `pyxirr` to 0.10.6 {pr}`4925`
- Upgraded `regex` to 2024.9.11 {pr}`4925`
- Upgraded `crc32c` to 2.7.1 {pr}`5169`
- Upgraded `rebound` to 4.4.3 {pr}`5163`
- Upgraded `reboundx` to 4.3.0 {pr}`5163`
- Upgraded `msprime` to 1.3.3 {pr}`5159`
- Upgraded `tskit` to 0.6.0 {pr}`5157`
- Upgraded `pydantic_core` to 2.25.1 {pr}`5151`
- Upgraded `pydantic` to 2.9.2 {pr}`5151`
- Upgraded `msgpack` to 1.1.0 {pr}`5144`
- Upgraded `protobuf` to 5.28.3 {pr}`5136`
- Upgraded `scikit-learn` to 1.5.2 {pr}`4823`, {pr}`5016`, {pr}`5072`
- Upgraded `libcst` to 1.4.0 {pr}`4856`
- Upgraded `lakers` to 0.3.3 {pr}`4885`
- Upgraded `certifi` to 2024.12.14 {pr}`5257`
- Upgraded `bokeh` to 3.6.0 {pr}`4888`, {pr}`5047`, {pr}`5118`
- Upgraded `awkward-cpp` to 43 {pr}`5214`, {pr}`5247`
- Upgraded `zengl` to 2.7.1 {pr}`5258`
- Upgraded `protobuf` to 5.29.1 {pr}`5257`
- Upgraded `sourmash` to 4.8.11 {pr}`4980`
- Upgraded `scipy` to 1.14.1 {pr}`4719`, {pr}`5011`, {pr}`5012`, {pr}`5031`
- Upgraded `scikit-image` to 0.24.0 {pr}`5003`
- Upgraded `statsmodels` to 0.14.4 {pr}`5058`
- Upgraded `contourpy` to 1.3.0 {pr}`5048`
- Upgraded `boost-histogram` to 1.5.0 {pr}`5074`
- Upgraded `duckdb` to 1.1.0 {pr}`5078`
- Upgraded `sympy` to 1.13.3 {pr}`5098`
- Upgraded `tree-sitter` to 0.23.1 {pr}`5110`
- Upgraded `altair` to 5.4.1 {pr}`5124`
- Upgraded `PyYAML` to 6.0.2 {pr}`5137`
- Upgraded `duckdb` to 1.1.2 {pr}`5142`
- Upgraded `matplotlib` to 3.8.4 {pr}`4510`
- Upgraded `matplotlib-pyodide` to 0.2.3 {pr}`4510`
- Upgraded `cysignals` to 1.12.2 {pr}`5267`
- Added `soxr` 0.5.0.post1 {pr}`5150`
- Added `tiktoken` v0.8.0 in {pr}`5147`
- Added `casadi` 3.6.7 {pr}`4936`, {pr}`5057`, {pr}`4925`
- Added `pyarrow` 18.1.0 {pr}`4950`, {pr}`5266`
- Added `polars` 1.18.0 {pr}`5282`
- Added `rasterio` 1.4.2, `affine` 2.4.0 {pr}`4983`, {pr}`4925`
- Added `iminuit` 2.30.1 {pr}`4767`, {pr}`5072`, {pr}`4925`
- Added `rateslib` 1.6.0 {pr}`5146`, {pr}`5235`
- Added `arro3-core`, `arro3-io`, and `arro3-compute` 0.3.0, 0.4.0, 0.4.1 {pr}`5020`, {pr}`5095`, {pr}`5104`
- Added `tree-sitter` 0.23.0 {pr}`5099`
- Added `tree-sitter-go` 0.23.1 {pr}`5102`
- Added `tree-sitter-java` 0.23.2 {pr}`5102`
- Added `tree-sitter-python` 0.23.2 {pr}`5102`
- Added `Narwhals` 1.9.4 {pr}`5121`
- Added `libzfp` and `zfpy` 1.0.1 {pr}`5172`
- Added `vega-datasets` 0.9.0 {pr}`5183`
- Added `clingo` 5.7.1 {pr}`5184`
- Added `argon2-cffi` `argon2-cffi-bindings` 23.1.0 {pr}`5281`
- Upgraded `tree-sitter` to 0.23.2 {pr}`5185`
- Upgraded `tree-sitter-go` to 0.23.3 {pr}`5185`
- Upgraded `tree-sitter-java` to 0.23.4 {pr}`5185`
- Upgraded `tree-sitter-python` to 0.23.4 {pr}`5185`
- Upgraded `xarray` to 2024.11.0 {pr}`5224`
- Upgraded `lakers-python` to 0.4.1 {pr}`5225`
- Upgraded `pure-eval` to 0.2.3 {pr}`5086`, {pr}`5244`
- Upgraded `cffi` to 1.17.1 {pr}`5261`
- Upgraded `pillow-heif` to 0.20.0 and `pyheif` 0.8.0 {pr}`5178`

## Version 0.26.4

_November 15, 2024_

- {{ Fix }} JSPI support now works with support for new JSPI and no WebAssembly type reflection.
  {pr}`5129`

- {{ Fix }} Fix sessionStorage-related crash when running in sandboxed iframe.
  {pr}`5186`

- {{ Fix }} `JsFinder.find_spec()` no longer crashes when called during pytest test collection.
  {pr}`5170`

## Version 0.26.3

_October 19, 2024_

- {{ Performance }} Attribute lookup on a `JsProxy` is now about 40% faster.
  {pr}`4961`

- {{ Performance }} Method calls on a `JsProxy` are now much faster. If the
  method has no arguments and no return value, it is about 80% faster. The
  speedup for methods with arguments is less drastic but still quite a lot.
  {pr}`4963`

- {{ Enhancement }} Updated stack switching support to handle new JSPI.
  {pr}`4982`

- {{ Fix }} `pyimport("a.b")` won't fail when `a` is removed by `del sys.modules["a"]`
  {pr}`4993`

- {{ Fix }} It now works to convert a 0d Python buffer to JavaScript.
  {pr}`5092`

- {{ Fix }} It now works to convert buffers of 64 bit signed or unsigned integers to JavaScript.
  {pr}`5092`

## Version 0.26.2

_July 26, 2024_

- {{ Fix }} Don't leak the values in a dictionary when applying `to_js` to it.
  {pr}`4853`

- {{ Fix }} Loading of dynamic libraries now works slightly better in the cli
  runner. Resolved {issue}`3865`.
  {pr}`4871`

- {{ Fix }} Restored the pre-0.26.0 behavior of calling `exit()` or raising
  `SystemExit`. In 0.26.0 and 0.26.1, `exit()` shuts down the Python
  interpreter. In all other versions of Pyodide it does not.
  {pr}`4867`

- {{ Fix }} Fixed a weird regression occurring in difficult to describe
  circumstances introduced by {pr}`4837`. See {issue}`4861`.
  {pr}`4861`

- {{ Fix }} Recursive fortran functions now work correctly in scipy {issue}`4818`.
  {pr}`4822`

- {{ Enhancement }} Allow setting `dont_inherit` and `optimize` for `compile`
  in `CodeRunner` and `Console`.
  {pr}`4897`

- {{ Fix }} Fixed a bug that caused `Console`'s `formatted_traceback` being truncated
  unexpectedly when `filename` is specified.
  {pr}`4905`

- {{ Fix }} Locked `PyodideConsole.runcode` to block `loadPackagesFromImports`.
  {pr}`4905`

- {{ Enhancement }} Added `checkAPIVersion` option to `loadPyodide` to allow
  bootstrapping pyodide with a different version.
  {pr}`4907`

- {{ Enhancement }} Added `can_run_sync` to test whether or not `run_sync`
  should work.
  {pr}`4913`

- {{ Fix }} Fixed a bug with the JSPI that made it interact incorrectly with
  JavaScript code that iterates a `PyProxy`.
  {pr}`4919`

- {{ Fix }} Pyodide now loads correctly when `define` and `define.amd` are
  defined in the global scope.
  {pr}`4866`

- {{ Fix }} Fixed keyboard input handling in SDL-based packages.
  {pr}`4865`

### Packages

- Added `duckdb` 1.0.0 {pr}`4684`

## Version 0.26.1

_June 7, 2024_

### Build system

- {{ Fix }} Fix `pyodide config` command printing extra output.
  {pr}`4814`

- {{ Enhancement }} Added implementation to read build settings from `pyproject.toml`.
  {pr}`4831`

- {{ Fix }} In the Pyodide virtual environment, pip sees `platform.system()` as
  "Emscripten" and not as "emscripten".
  {pr}`4812`

- {{ Fix }} Resolution of JavaScript symbols in dynamic libraries doesn't fail
  anymore in the command line runner.
  {pr}`4836`

- {{ Fix }} Pyodide virtual environments now work correctly in Fedora and other
  platforms with platlibdir not equal to "lib".
  {pr}`4844`

### Runtime / FFI

- {{ Enhancement }} Added the `enableRunUntilComplete` option to `loadPyodide`
  which makes `run_until_complete` block using stack switching, or crash if
  stack switching is disabled.
  {pr}`4817`

- {{ Fix }} Resolved an issue where string keys in `PyProxyJsonAdaptor` were
  unexpectedly cast to numbers.
  {pr}`4825`

- {{ Fix }} When a `Future` connected to a `Promise` is cancelled, don't raise
  `InvalidStateError`.
  {pr}`4837`

### Packages

- New Packages: `pytest-asyncio` {pr}`4819`

## Version 0.26.0

_May 27, 2024_

### General

- {{ Update }} Upgraded Python to v3.12.1
  {pr}`4431` {pr}`4435`

- {{ Update }} The wheel tag for Pyodide wheels has changed to pyodide_2024_0_wasm32.
  {pr}`4777`, {pr}`4780`

- {{ ABI }} Updated Emscripten to version 3.1.58
  {pr}`4399` {pr}`4715`

- {{ Breaking }} Pyodide will not fallback to `node-fetch` anymore when `fetch`
  is not available in the Node.js < 18 environment.
  {pr}`4417`

- {{ Enhancement }} Improved support for stack switching.
  {pr}`4532`, {pr}`4547`, {pr}`4615`, {pr}`4639`

- {{ Breaking }} The experimental `callSyncifying` method was renamed to
  `callPromising`.
  {pr}`4608`

- {{ Fix }} `dup` now works correctly in the Node filesystem.
  {pr}`4554`

- {{ Enhancement }} `asyncio.sleep(0)` now runs the next task a lot faster.
  {pr}`4590`

### JavaScript APIs

- {{ Enhancement }} `pyodide.loadPackage` now checks if the cache directory
  exists and calls `mkdir` only when it doesn't to avoid an error on read-only
  file systems in Node.js environment.
  {pr}`4738`

- {{ Fix }} `pyodide.mountNativeFS` will no longer silently overwrite an
  existing nonempty directory. Also it throws much clearer error messages when
  it fails.
  {pr}`4559`

- {{ Enhancement }} Added a new API `pyodide.mountNodeFS` which mounts a host
  directory into the Pyodide file system when running in node.
  {pr}`4561`

- {{ Enhancement }} Updated `pyimport` to support `pyimport("module.attribute")`.
  {pr}`4395`

### FFI

- {{ Enhancement }} `str(jsproxy)` has been adjusted to not raise an error if
  `jsproxy.toString` is undefined. Instead, it will use
  `Object.prototype.toString` in this case. If `jsproxy.toString` is defined and
  throws or is not defined but `jsproxy[Symbol.toStringTag]` is defined and
  throws, then `str` will still raise.
  {pr}`4574`

- {{ Enhancement }} Fixed a memory leak when iterating over a PyProxy.
  {pr}`4546`

- {{ Enhancement }} When a dictionary is converted to JavaScript with `toJs` the
  result is now a `LiteralMap`. String keys are accessible via direct property
  access unless they match a function on the `Map` prototype.
  {pr}`4576`

- {{ Fix }} `toJs` now works as expected on subclasses of `dict`.
  {pr}`4637`

- {{ Enhancement }} Added `PyProxy.asJsJson` method to adapt between Python JSON
  (lists and dicts) and JavaScript JSON (Arrays and Objects).
  {pr}`4666`

- {{ Enhancement }} Added a new `callRelaxed` to PyProxies of callables that
  discards extra arguments rather than raising a `TypeError``.
{pr}`4392`

- {{ Enhancement }} A new `callWithOptions` method was added to PyProxies of
  callables.
  {pr}`4608`

### Build

- {{ Fix }} pyodide-build now use response file when passing list of exported symbols to `emcc`.
  This fixes "Argument list too long" error.
  {pr}`4717``

- {{ Fix }} Pass through `-E` (command mode) arguments in CMake wrapper
  {pr}`4705`.

- {{ Fix }} Fix exception handling in dynamic linking of int64 functions
  {pr}`4698`.

- {{ Breaking }} `pyodide-build` entrypoint is removed in favor of `pyodide`.
  This entrypoint was deprecated since 0.22.0.
  {pr}`4368`

- {{ Breaking }} The `--no-deps` option to `pyodide build-recipes` has been
  replaced with a separate subcommand `pyodide build-recipes-no-deps`.
  {pr}`4443`

- {{ Enhancement }} The `build/post` script now runs under the directory
  where the built wheel is unpacked.
  {pr}`4481`

### Packages

- New Packages: `cysignals`, `ppl`, `pplpy` {pr}`4407`, `flint`, `python-flint` {pr}`4410`,
  `memory_allocator` {pr}`4393`, `primesieve`, `primecount`, `primecountpy` {pr}`4477`,
  `pyxirr` {pr}`4513`, `ipython`, `asttokens`, `executing`, `prompt_toolkit`,
  `pure_eval`, `stack_data`, `traitlets`, `wcwidth` {pr}`4452`, `altair` {pr}`4580`,
  `cvxpy` {pr}`4587`, `clarabel` {pr}`4587`, `matplotlib-inline` {pr}`4626`,
  `pygame-ce` {pr}`4602`, `libcst` {pr}`4665`, `mmh3`, `pyiceberg` {pr}`4648`,
  `lakers-python` {pr}`4763`, `crc32c` {pr}`4789`, `zstandard` {pr}`4792`

- Upgraded `contourpy` to 1.2.1 {pr}`4680`
- Upgraded `sourmash` to 4.8.8 {pr}`4683`

## Version 0.25.1

_March 31, 2024_

- {{ Fix }} Fixed pyodide-build to work with pypa/build>=1.2.
  {pr}`4653`

- {{ Fix }} Fixed a bug that pyodide-build setting `MESON` env variable,
  which overwrites the binary path of meson.
  {pr}`4502`

## Version 0.25.0

_January 18, 2024_

### General

- {{ ABI }} Updated Emscripten to version 3.1.46
  {pr}`4359`

- {{ Breaking }} Node.js < 18 is no longer officially supported. Older versions
  of Node.js might still work, but they are not tested or guaranteed to work.
  {pr}`4269`

- {{ Enhancement }} Added experimental support for stack switching.
  {pr}`3957`, {pr}`3964`, {pr}`3987`, {pr}`3990`, {pr}`3210`

### JavaScript API

- {{ Fix }} `pyodide.setStdin` now does not consider an empty string as EOF.
  {pr}`4327`

- {{ Breaking }} `loadPyodide` does not accept `homedir` option anymore, use
  `env: {HOME: "/the/home/directory"}` instead. This have been deprecated since
  Pyodide 0.24.
  {pr}`4342`

- {{ Enhancement }} `pyodide.loadPackage` now returns an object with metadata
  about the loaded packages.
  {pr}`4306`

- {{ Fix }} Fixed default indexURL calculation in Node.js environment.
  {pr}`4288`

### Python API

- {{ Enhancement }} The `pyodide-py` package on `pypi` now includes `py.typed`
  markers so mypy will use the types.
  {pr}`4321`

- {{ Fix }} Fixed a bug that micropip would fail to install packages from
  pyodide-lock.json if the package's name differs from its normalized name.
  {pr}`4319`

- {{ Enhancement }} Added a no-op `WebLoop.close` method so that attempts to
  close the event loop will not raise an exception.
  {pr}`4329`

### Python / JavaScript Foreign Function Interface

- {{ Fix }} `jsarray.pop` now works correctly. It previously returned the wrong
  value and leaked memory.
  {pr}`4236`

- {{ Breaking }} `PyProxy.toString` now calls `str` instead of `repr`. For now
  you can opt into the old behavior by passing `pyproxyToStringRepr: true` to
  `loadPyodide`, but this may be removed in the future.
  {pr}`4247`

- {{ Fix }} when accessing a `JsProxy` attribute invokes a getter and the getter
  throws an error, that error is propagated instead of being turned into an
  `AttributeError`.
  {pr}`4254`

- {{ Fix }} `import type { PyProxy } from "pyodide/ffi"` now works with the
  `NodeNext` typescript target.
  {pr}`4256`

- {{ Fix }} Fixed a bug that occurs when using `toJs` with both `dictConverter`
  and `defaultConverter` arguments.
  {pr}`4263`

- {{ Enhancement }} Added `JsArray.remove` and `JsArray.insert` methods.
  {pr}`4326`

- {{ Breaking }} Type exports of `PyProxy` subtypes have been moved from
  `pyodide` to `pyodide/ffi` and many of them have changed names.
  {pr}`4342`

- {{ Breaking }} The methods for checking `PyProxy` capabilities (e.g.,
  `supportsHas`, `isCallable`) are now removed. Use e.g.,
  `instanceof pyodide.ffi.PyCallable` instead.
  {pr}`4342`

### Pyodide CLI

- {{ Enhancement }} `pyodide config` command now show additional config
  variables: `rustflags`, `cmake_toolchain_file`, `pyo3_config_file`,
  `rust_toolchain`, `cflags` `cxxflags`, `ldflags`, `meson_cross_file`. These
  variables can be used in out-of-tree build to set the same variables as
  in-tree build.
  {pr}`4241`

- {{ Enhancement }} `pyodide build` command now accepts `--config-setting`
  (`-C`) option to pass flags to the build backend, just like `python -m build`
  command.
  {pr}`4308`

### Load time & size optimizations

- {{ Performance }} Do not use `importlib.metadata` when identifying installed
  packages, which reduces the time to load Pyodide.
  {pr}`4147`

### Build system

- {{ Fix }} Fixed `Emscripten.cmake` not vendored in pyodide-build since 0.24.0.
  {pr}`4223`

- {{ Fix }} pyodide-build now does not override `CMAKE_CONFIG_FILE` and
  `PYO3_CONFIG_FILE` env variables if provided by user.
  {pr}`4223`

- {{ Fix }} Fixed a bug that webpack messes up dynamic import of `pyodide.asm.js`.
  {pr}`4294`

### Packages

- New Packages: `river` {pr}`4197`, `sisl` {pr}`4210`, `frozenlist` {pr}`4231`,
  `zengl` {pr}`4208`, `msgspec` {pr}`4265`, `aiohttp` {pr}`4282`, `pysam` {pr}`4268`,
  `requests`, `urllib3` {pr}`4332`, `nh3` {pr}`4387`
- Upgraded zengl to 2.2.0 {pr}`4364`

## Version 0.24.1

_September 25, 2023_

- {{ Fix }} Fixed `LONG_BIT definition appears wrong for platform` error happened in out-of-tree build.
  {pr}`4136`

- {{ Fix }} Fixed an Emscripten bug that broke some matplotlib functionality.
  {pr}`4163`

- {{ Fix }} `pyodide.checkInterrupt` works when there is no interrupt buffer and
  the gil is not held.
  {pr}`4164`

### Packages

- Upgraded scipy to 1.11.2 {pr}`4156`
- Upgraded sourmash to 4.8.4 {pr}`4154`
- Upgraded scikit-learn to 1.3.1 {pr}`4161`
- Upgraded micropip to 0.5.0 {pr}`4167`

## Version 0.24.0

_September 13, 2023_

### General

- {{ Update }} Pyodide now runs Python 3.11.3.
  {pr}`3741`

- {{ ABI }} Updated Emscripten to version 3.1.45 {pr}`3665`,
  {pr}`3659`, {pr}`3822`, {pr}`3889`, {pr}`3890`, {pr}`3888`, {pr}`4055`,
  {pr}`4056`, {pr}`4073`, {pr}`4094`

### JavaScript API

- {{ Performance }} Added a `packages` optional argument to `loadPyodide`.
  Passing packages here saves time by downloading them during the Pyodide
  bootstrap.
  {pr}`4100`

- {{ Enhancement }} `runPython` and `runPythonAsync` now accept a `filename`
  optional argument which is passed as the `filename` argument to `eval_code`
  (resp. `eval_code_async`). Also, if a `filename` is passed to `eval_code`
  which does not start with `<` and end with `>`, Pyodide now uses the
  `linecache` module to ensure that source lines can appear in tracebacks.
  {pr}`3993`

- {{ Performance }} For performance reasons, don't render extra information in
  PyProxy destroyed message by default. By using `pyodide.setDebug(true)`, you
  can opt into worse performance and better error messages.
  {pr}`4027`

- {{ Enhancement }} It is now possible to pass environment variables to
  `loadPyodide` via the `env` argument. `homedir` is deprecated in favor of
  `{env: {HOME: whatever_directory}}`.
  {pr}`3870`

- {{ Enhancement }} The `setStdin`, `setStdout` and `setStderr` APIs have been
  improved with extra control and better performance.
  {pr}`4035`

### Python API

- {{ Enhancement }} Added `headers` property to `pyodide.http.FetchResponse`.
  {pr}`2078`

- {{ Enhancement }} Added `FetchResponse.text()` as a synonym to
  `FetchResponse.string()` for better compatibility with other requests APIs.
  {pr}`4052`

- {{ Breaking }} Changed the `FetchResponse` body getter methods to no longer
  throw an `OSError` exception for 400 and above response status codes. Added
  `FetchResponse.raise_for_status` to raise an `OSError` for error status codes.
  {pr}`3986` {pr}`4053`

### Python / JavaScript Foreign Function Interface

- {{ Performance }} Improved performance of PyProxy creation.
  {pr}`4096`

- {{ Fix }} Fixed adding getters/setters to a `PyProxy` with
  `Object.defineProperty` and improved compliance with JavaScript rules around
  Proxy traps.
  {pr}`4033`

- {{ Enhancement }} The promise methods `then`, `catch` and `finally_` are now
  present also on `Task`s as well as `Future`s.
  {pr}`3748`

- {{ Enhancement }} Added methods to a `PyProxy` of a `list` to make these work
  as drop-in replacements for JavaScript Arrays.
  {pr}`3853`

- {{ Enhancement }} When a `JsProxy` of an array is passed to Python builtin
  functions that use the `PySequence_*` APIs, it now works as expected. Also
  `jsarray * n` repeats the array `n` times and `jsarray + iterable` returns a
  new array with the result values from the iterable appended.
  {pr}`3904`

### Deployment

- {{ API }} Changed the name of the default lockfile from `repodata.json` to
  `pyodide-lock.json`
  {pr}`3824`

### Build System

- {{ Update }} The docker image now has node v20 instead of node v14.
  {pr}`3819`

- {{ Enhancement }} Added `check_wasm_magic_number` function to validate `.so`
  files for WebAssembly (WASM) compatibility.
  {pr}`4018`

- {{ Enhancement }} In pyodide build, automatically skip building package
  dependencies that are already included in the pyodide distribution.
  {pr}`4058`

### Packages

- New packages: sourmash {pr}`3635`, screed {pr}`3635`, bitstring {pr}`3635`,
  deprecation {pr}`3635`, cachetools {pr}`3635`, xyzservices {pr}`3786`,
  simplejson {pr}`3801`, protobuf {pr}`3813`, peewee {pr}`3897`, Cartopy
  {pr}`3909`, pyshp {pr}`3909`, netCDF4 {pr}`3910`, igraph {pr}`3991`, CoolProp
  {pr}`4028`, contourpy {pr}`4102`, awkward-cpp {pr}`4101`, orjson {pr}`4036`.

- Upgraded numpy to 1.25.2 {pr}`4125`

- Upgraded scipy to 1.11.1 {pr}`3794`, {pr}`3996`

- OpenBLAS has been added and scipy now uses OpenBLAS rather than CLAPACK
  {pr}`3331`.

### Pyodide CLI

- {{ Enhancement }} `pyodide build-recipes` now accepts a `--metadata-files`
  option to install `*.whl.metadata` files as specified in
  [PEP 658](https://peps.python.org/pep-0658/).
  {pr}`3981`

### Misc

- {{ Enhancement }} Add an example for `loadPyodide` and `pyodide.runPython
{pr}`4012`, {pr}`4011`

## Version 0.23.4

_July 6, 2023_

- {{ Enhancement }} The environment variable `PYODIDE_BUILD_EXPORTS` can now be
  used instead of the `--exports` argument to `pyodide build` to specify `.so`
  file exports of packages.
  {pr}`3973`

- {{ Fix }} Pin `pydantic` to `<2`.
  {pr}`3971`

- {{ Enhancement }} Allow customizing cache location for packages when running in Node
  {pr}`3967`

- {{ Enhancement }} Re-enabled sparseqr, freesasa, lightgbm, opencv-python, and wordcloud
  {pr}`3783`, {pr}`3970`

- {{ Fix }} A `JSProxy` of a `DOMException` will now inherit from exception so
  it can be raised in Python.
  {pr}`3868`

- {{ Fix }} The feature detection for `JSProxy` has been improved so that it
  should never fail even when handling strange or ill-behaved JavaScript proxy
  objects.
  {pr}`3740`, {pr}`3750`

- {{ Fix }} A `PyProxy` of a callable is now an `instanceof Function`. (If you
  are trying to feature detect whether something is callable or not in
  JavaScript, the correct way is to use `typeof o === "function"`. But you may
  have dependencies that don't do this correctly.)
  {pr}`3925`

- {{ Fix }} `from jsmodule import *` now works.
  {pr}`3903`

## Version 0.23.3

_June 17, 2023_

- {{ Fix }} `getattr(jsproxy, 'python_reserved_word')` works as expected again
  (as well as `hasattr` and `setattr`). This fixes a regression introduced in
  {pr}`3617`.
  {pr}`3926`

- {{ Fix }} `pyodide build` now replaces native `.so` slugs with Emscripten
  slugs. Usually `.so`s in the generated wheels are actually Emscripten `.so`s
  so this is good. If they are actually native `.so`s then there is a problem
  either way.
  {pr}`3903`

## Version 0.23.2

_May 2, 2023_

- {{ Enhancement }} Changed the name of the `--output-directory` argument to
  `pyodide build` to `--outdir` to match pypa/build. `--output-directory` is
  still accepted for backwards compatibility.
  {pr}`3811`

## Version 0.23.1

_April 13, 2023_

### Deployment

- {{ Fix }} Export `python_stdlib.zip` in `package.json`.
  {pr}`3723`

### CLI

- {{ Enhancement }} `pyodide build` now accepts an `--output-directory` argument.
  {pr}`3746`

- {{ Fix }} Fix `pyodide py-compile` not to ignore the `--compression-level`
  option when applied on a single file.
  {pr}`3727`

- {{ Fix }} Fix an issue where the `pyodide venv` command did not work correctly in pyodide-build
  version 0.23.0 because of missing `python_stdlib.zip`.
  {pr}`3760`

- {{ Fix }} `python -m pip` works correctly in the Pyodide venv now.
  {pr}`3761`

- {{ Fix }} Executables installed in a Pyodide virtual environment now run in
  Pyodide not in the host Python.
  {pr}`3752`

### Build System

- {{ Fix }} Fix `PYODIDE_ROOT` to point the correct directory when running out-of-tree build.
  {pr}`3751`

## Version 0.23.0

_March 30, 2023_

### General

- {{ Update }} Pyodide now runs Python 3.11.2 which officially supports
  WebAssembly as a [PEP11 Tier 3](https://peps.python.org/pep-0011/#tier-3) platform.
  {pr}`3252`, {pr}`3614`

- {{ Update }} We now build libpyodide.a so the Pyodide foreign function
  interface can be experimentally linked into other Emscripten builds of Python.
  {pr}`3335`

- {{ Enhancement }} Updated Emscripten to version 3.1.32
  {pr}`3471`, {pr}`3517`, {pr}`3599`

### JavaScript API

- {{ Breaking }} Type exports of `PyProxy` subtypes have been moved from
  `pyodide` to `pyodide/ffi` and many of them have changed names. The original
  exports are still available but they are deprecated.
  {pr}`3523`

- {{ Breaking }} The methods for checking `PyProxy` capabilities (e.g.,
  `supportsHas`, `isCallable`) are now deprecated. Use e.g.,
  `instanceof pyodide.ffi.PyCallable` instead.
  {pr}`3523`

- {{ Enhancement }} Added subclasses of `PyProxy` for each mixin. These can be
  used to check whether a `PyProxy` supports a given set of methods with
  `instanceof` e.g., `x instanceof pyodide.ffi.PyDict`.
  {pr}`3523`

- {{ Enhancement }} Added `stdLibURL` parameter to `loadPyodide` allowing to customize
  the URL from which the Python standard library is loaded.
  {pr}`3670`

- {{ Enhancement }} Checking whether an object is an instance of a `PyProxy` now
  only recognizes a `PyProxy` generated from the same Python interpreter. This
  means that creating multiple interpreters and importing a `PyProxy` from one
  into another no longer causes a fatal error.
  {pr}`3545`

- {{ Enhancement }} `as_object_map` now accepts a keyword argument `hereditary`.
  If set to `True` and indexing the object returns a plain-old-object, then the
  return value will be automatically mapped in `as_object_map` as well.
  {pr}`3638`

- {{ Enhancement }} A `JsProxy` of a JavaScript error object can be directly
  thrown as Python exceptions. Previously Pyodide automatically wrapped them in
  a `JsException` but that is no longer needed -- now `JsException` inherits
  from both `JsProxy` and `Exception`.
  {pr}`3455`

- {{ Enhancement }} `runPython` and `runPythonAsync` now accept a `locals`
  argument.
  {pr}`3618`

- {{ Fix }} Calling `loadPyodide` repeatedly in Node no longer results in
  `MaxListenersExceededWarning`. Also, calling `loadPyodide` in Node v14 no
  longer changes unhandled rejections in promises.
  {pr}`3542`

- {{ Fix }} If the `locals` argument to `eval_code` or `eval_code_async` is
  `None` it now uses `locals=globals` as the documentation says.
  {pr}`3580`

### Python standard library

- {{ Breaking }} Unvendored `_pydecimal` and `pydoc_data` from the standard
  library. Now these modules need to be loaded with `pyodide.loadPackage` or
  `micropip.install`, or auto-loaded via imports in `pyodide.runPythonAsync`
  {pr}`3525`

- {{ Breaking }} Test files of stdlib `ctypes` and `unittest` are now moved to
  `test/ctypes` and `test/unittest` respectively. This change is adapted from
  [CPython 3.12](https://github.com/python/cpython/issues/93839).
  {pr}`3507`

### Deployment

- {{ Breaking }} Pyodide no longer uses Emscripten preload plugin, hence
  `pyodide.asm.data` is removed, in favor of `python_stdlib.zip`. This change
  normally shouldn't affect users, but if you were using this file in a
  bundler, you will need to remove it. {pr}`3584`

- {{ Breaking }} `pyodide_py.tar` file is removed. This change normally
  shouldn't affect users, but if you were using this file in a bundler,
  you will need to remove it.
  {pr}`3621`

- {{ Breaking }} Python standard libraries are now vendored in a zipfile:
  `/lib/python{version}.zip` in the in-browser MEMFS file system. If you need
  to access the standard library source code, you need to unpack the zip file.
  For example:
  `import shutil; shutil.unpack_archive('/lib/python311.zip', '/lib/python3.11', 'zip)`
  {pr}`3584`

- {{ Fix }} Improves the compression of wheel files with the JsDelivr CDN. For
  browsers that support the Brotli compression (most modern ones) this should
  result in a size reduction of 20-30%. Also most many `pyodide` CLI
  sub-commands now support `--compression-level` as an optional parameter.
  {pr}`3655`

- {{ Breaking }} Following libraries are now not linked to the Pyodide main module:
  `libgl`, `libal`, `libhtml5`. This normally shouldn't affect users, but if you
  are using these libraries in a package that are built out-of-tree, you will
  need to link them to the package manually.
  {pr}`3505`

### Python / JavaScript Foreign Function Interface

- {{ Fix }} PyProxies of Async iterators are now async iterable JavaScript
  objects. The code:

  ```javascript
  for await (let x of async_iterator_pyproxy) {
    // ...
  }
  ```

  would previously fail with `TypeError: async_iterator_pyproxy is not async
iterable`. (Python async _iterables_ that were not also iterators were already
  async iterable, the problem was only with Python objects that are both async
  _iterable_ and an async iterator.)
  {pr}`3708`

- {{ Enhancement }} A py-compiled build which has smaller and faster-to-load
  packages is now deployed under
  `https://cdn.jsdelivr.net/pyodide/v0.23.0/pyc/` (also for future
  versions). The exceptions obtained with this builds will not include code
  snippets however. {pr}`3701`

- {{ Breaking }} Removed support for calling functions from the root of `pyodide` package
  directly. This has been deprecated since v0.21.0. Now all functions are only available
  under submodules.
  {pr}`3677`

- {{ Breaking }} Removed support for passing the "message" argument to `PyProxy.destroy`
  in a positional argument. This has been deprecated since v0.22.0.
  {pr}`3677`

- {{ Enhancement }} Python does not allow reserved words to be used as attributes.
  For instance, `Array.from` is a `SyntaxError`. (JavaScript has a more robust
  parser which can handle this.) To handle this, if an attribute to a `JsProxy`
  consists of a Python reserved word followed by one or more underscores, we remove
  a single underscore from the end of the attribute. For instance, `Array.from_`
  would access `from` on the underlying JavaScript object, whereas `o.from__`
  accesses the `from_` attribute.
  {pr}`3617`

### Build System

- {{ Breaking }} When building meta-packages (`core` and `min-scipy-stack`),
  you must prefix `tag:` to the meta-package name. For example, to build the
  `core` meta-package, you must run `pyodide build-recipes tag:core`, or
  `PYODIDE_PACKAGES="tag:core" make`.
  {pr}`3444`

- {{ Enhancement}} Add `--build-dependencies` to `pyodide build` command
  to fetch and build dependencies of a package being built.
  Also adds `--skip-dependency` to ignore selected dependencies.
  {pr}`3310`

- {{ Enhancement}} Added `pyodide build` support for building a list of packages
  from a requirements.txt file with `pyodide build -r <requirements.txt>`. Also
  can output a list of chosen dependencies in the same format when building a
  package and dependencies using the `--output-lockfile <lockfile.txt>`
  argument. This enables repeatable builds of packages.
  {pr}`3469`

- {{ Enhancement }} Added `package/tag` key to the `meta.yaml` spec to group
  packages.
  {pr}`3444`

- {{ Enhancement }} `pyodide build-recipes` now autodetects the number of
  CPU cores in the system and uses them for parallel builds.
  {pr}`3559` {pr}`3598`

- {{ Fix }} Fixed pip install error when installing cross build environment.
  {pr}`3562`

- {{ Enhancement }} Response files are now correctly handled when
  calculating exported symbols.
  {pr}`3645`

- {{ Fix }} Fix occasional build failure when building rust packages.
  {pr}`3607`

- {{ Enhancement }} Improved logging in `pyodide-build` with rich.
  {pr}`3442`

- {{ Enhancement }} `pyodide build-recipes` now accepts `--no-deps` parameter, which skips
  building dependencies of the package. This replaces `pyodide-build buildpkg`.
  {pr}`3520`

- {{ Enhancement }} `pyodide build-recipes` now works out-of-tree.

### Pyodide CLI

- {{ Breaking }} Removed deprecated CLI entrypoints `pyodide-build buildall` which is
  replaced by `pyodide build-recipes`, and `pyodide-build mkpkg` which is
  replaced by `pyodide skeleton pypi` {pr}`3668`.

- {{ Feature }} Added `pyodide py-compile` CLI command that py compiles a wheel or a zip
  file, converting .py files to .pyc files. It can also be applied to a folder
  with wheels / zip files. If the input folder contains the
  `repodata.json` the paths and checksums it contains will also be updated
  {pr}`3253` {pr}`3700`

- {{ Feature }} Added `pyodide create-zipfile` CLI command that creates a zip file of a
  directory. This command is hidden by default since it is not intended for use
  by end users.
  {pr}`3411` {pr}`3463`

### REPL

- {{ Fix }} Non-breaking space characters are now automatically converted to
  regular spaces in pyodide REPL.
  {pr}`3558`

- {{ Enhancement }} Allow changing the build type used in the REPL by passing the
  `build` argument to the REPL URL. For instance,
  `https://pyodide.org/en/latest/console.html?build=debug` will load debug dev build.
  {pr}`3671`

### Packages

- New packages: fastparquet {pr}`3590`, cramjam {pr}`3590`, pynacl {pr}`3500`,
  pyxel {pr}`3508`.
  mypy {pr}`3504`, multidict {pr}`3581`, yarl {pr}`3702`, idna {pr}`3702`,
  cbor-diag {pr}`3581`.

- Upgraded to micropip 0.3.0 (see
  [changelog](https://github.com/pyodide/micropip/blob/main/CHANGELOG.md)
  {pr}`3709`

- Added experimental [support for SDL based packages](using-sdl) {pr}`3508`

- Upgraded packages: see the list of packages versions in this release in
  {ref}`packages-in-pyodide`.

### List of Contributors

Alexey Ignatiev, Andrea Giammarchi, Arpit, Christian Clauss, Deepak Cherian,
Eli Lamb, Feodor Fitsner, Gyeongjae Choi, Hood Chatham, Jeff Glass, Jo Bovy,
Joe Marshall, josephrocca, Loïc Estève, martinRenou, messense, Nicholas
Bollweg, Roman Yurchak, TheOnlyWayUp, Victor Blomqvist, Ye Joo Park

## Version 0.22.1

_January 25, 2023_

- {{ Breaking }} `setStdin` now accepts an extra `autoEOF` parameter. If `true`,
  it will insert an EOF automatically after each string or buffer. Defaults to
  `true`. This also affects the behavior of the `stdin` argument to
  `loadPyodide`.
  {pr}`3488`

- {{ Fix }} `from pyodide.ffi import *` doesn't raise an `ImportError` anymore.
  {pr}`3484`

- {{ Enhancement }} Pyodide displays a better message when someone calls posix
  `exit` or `os._exit`.
  {pr}`3496`

### Package Loading

- {{ Fix }} Fix incorrect error message when loading a package
  include in Pyodide fails.
  {pr}`3435`

### Build system

- {{ Fix }} Emscripten is no longer required to create a Pyodide virtual
  environment.
  {pr}`3485`

- {{ Fix }} Fixed a bug where `pyodide build` would fail on package that use
  CMake, when run multiple times.
  {pr}`3445`

- {{ Fix }} pyodide build: Don't pass the directory to the build backend args,
  only pass the arguments.
  {pr}`3490`

- {{ Fix }} `pyodide config` won't print extra messages anymore.
  {pr}`3483`

- {{ Fix }} Pass the same environment variables for out of tree builds as for in
  tree builds.
  {pr}`3495`

## Version 0.22.0

_January 3, 2023_

[See the release notes for a summary.](https://blog.pyodide.org/posts/0.22-release/)

### Deployment and testing

- {{ Breaking }} `pyodide-cdn2.iodide.io` is not available anymore. Please use
  `https://cdn.jsdelivr.net/pyodide` instead.
  {pr}`3150`.

- {{ Breaking }} We don't publish pre-built Pyodide docker images anymore. Note
  that `./run_docker --pre-built` was not working for a while and it was
  actually equivalent to `./run_docker`. If you need to build a single Python
  wheel out of tree, you can use the `pyodide build` command instead. See
  [our blog post](https://blog.pyodide.org/posts/0.21-release/#building-binary-wheels-for-pyodide)
  for more information.
  {pr}`3342`.

- {{ Enhancement }} The releases are now called `pyodide-{version}.tar.gz`
  rather than `pyodide-build-{version}.tar.gz`
  {pr}`2996`

- {{ Enhancement }} Added a new release file called
  `pyodide-core-{version}.tar.gz` intended for use in Node. It contains the
  files needed to start Pyodide and no additional packages.
  {pr}`2999`

- {{ Enhancement }} The full test suite is now run in Safari
  {pr}`2578`, {pr}`3095`.

- {{ Enhancement }} Added Gitpod configuration to the repository.
  {pr}`3201`

### Foreign function interface

#### JsProxy / JavaScript from Python

- {{ Enhancement }} Implemented `reverse`, `__reversed__`, `count`, `index`,
  `append`, and `pop` for `JsProxy` of Javascript arrays so that they implement
  the `collections.abc.MutableSequence` API.
  {pr}`2970`

- {{ Enhancement }} Implemented methods `keys`, `items`, `values`, `get`, `pop`,
  `setdefault`, `popitem`, `update`, and `clear` for `JsProxy` of map-like
  objects so that they implement the `collections.abc.MutableMapping` API.
  {pr}`3275`

- {{ Enhancement }} It's now possible to destructure a JavaScript array, map, or
  object returned by `as_object_map` with a `match` statement.
  {pr}`2906`

- {{ Enhancement }} Added `then`, `catch`, and `finally_` methods to the
  `Future`s used by Pyodide's event loop so they can be used like `Promise`s.
  {pr}`2997`

- {{ Enhancement }} `create_proxy` now takes an optional `roundtrip` parameter.
  If this is set to `True`, then when the proxy is converted back to Python, it
  is converted back to the same double proxy. This allows the proxy to be
  destroyed from Python even if no reference is retained.
  {pr}`3163`, {pr}`3369`

- {{ Enhancement }} A `JsProxy` of a function now has a `__get__` descriptor
  method, so it's possible to use a JavaScript function as a Python method. When
  the method is called, `this` will be a `PyProxy` pointing to the Python object
  the method is called on.
  {pr}`3130`

- {{ Enhancement }} A `JsProxy` now has an `as_object_map` method. This will
  treat the object as a mapping over its `ownKeys` so for instance:
  `run_js("({a:2, b:3})").as_object_map()["a"]` will return 2. These implement
  `collections.abc.MutableMapping`.
  {pr}`3273`, {pr}`3295`, {pr}`3297`

- {{ Enhancement }} Split up the `JsProxy` documentation class into several
  classes, e.g., `JsBuffer`, `JsPromise`, etc. Implemented `issubclass` and
  `isinstance` on the various synthetic and real `JsProxy` classes so that they
  behave the way one might naively expect them to (or at least closer to that
  than it was before).
  {pr}`3277`

- {{ Enhancement }} Added type parameters to many of the `JsProxy` subtypes.
  {pr}`3387`

- {{ Enhancement }} Added `JsGenerator` and `JsIterator` types to `pyodide.ffi`.
  Added `send` method to `JsIterator`s and `throw`, and `close` methods to
  `JsGenerator`s.
  {pr}`3294`

- {{ Enhancement }} It is now possible to use asynchronous JavaScript iterables,
  iterators and generators from Python. This includes support for `aiter` for
  async interables, `anext` and `asend` for async iterators, and `athrow` and
  `aclose` for async generators.
  {pr}`3285`, {pr}`3299`, {pr}`3339`

- {{ Enhancement }} JavaScript generators and async generators that are created
  from Python now are wrapped so that Python objects sent to them as arguments
  or from `.send` / `.asend` are kept alive until the generator is exhausted or
  `.close`d. This makes generators significantly more ergonomic to use, at the
  cost of making memory leaks more likely if the generator is never finalized.
  {pr}`3317`

- {{ Enhancement }} Added a mypy typeshed for some common functionality for the
  `js` module.
  {pr}`3298`

- {{ Enhancement }} mypy understands the types of more things now.
  {pr}`3385`

- {{ Fix }} Fixed bug in `split` argument of `pyodide.console.repr_shorten`.
  Added `shorten` function.
  {pr}`3178`

#### PyProxy / Using Python from JavaScript

- {{ Enhancement }} Added a type field to `PythonError` (e.g., a StopIteration
  error would have `e.type === "StopIteration"`)
  {pr}`3289`

- {{ Enhancement }} It is now possible to use asynchronous Python generators
  from JavaScript.
  {pr}`3290`

- {{ Enhancement }} PyProxies of synchronous and asynchronous Python generators
  now support `return` and `throw` APIs that behave like the ones on JavaScript
  generators.
  {pr}`3346`

- {{ Enhancement }} It is possible to make a `PyProxy` that takes `this` as the
  first argument using the `PyProxy.captureThis` method. The `create_proxy`
  method also has a `capture_this` argument which causes the `PyProxy` to
  receive `this` as the first argument if set to `True`
  {pr}`3103`, {pr}`3145`

### JavaScript API

- {{ Enhancement }} Users can do a static import of `pyodide/pyodide.asm.js` to
  avoid issues with dynamic imports. This allows the use of Pyodide with
  module-type service workers.
  {pr}`3070`

- {{ Enhancement }} Added a new API `pyodide.mountNativeFS` which mounts a
  {js:class}`FileSystemDirectoryHandle` into the Pyodide file system.
  {pr}`2987`

- {{ Enhancement }} `loadPyodide` has a new option called `args`. This list will
  be passed as command line arguments to the Python interpreter at start up.
  {pr}`3021`, {pr}`3282`

- Removed "Python initialization complete" message printed when loading is
  finished.
  {pr}`3247

- {{ Breaking }} The messageCallback and errorCallback argument to `loadPackage`
  and `loadPackagesFromImports` is now passed as named arguments. The old usage
  still works with a deprecation warning.
  {pr}`3149`

- {{ Enhancement }} `loadPackage` and `loadPackagesFromImports` now accepts a
  new option `checkIntegrity`. If set to False, integrity check for Python
  Packages will be disabled.

- {{ Enhancement }} Added APIs `pyodide.setStdin`, `pyodide.setStdout`,
  `pyodide.setStderr` for changing the stream handlers after loading Pyodide.
  Also added more careful control over whether `isatty` returns true or false on
  stdin, stdout, and stderr.
  {pr}`3268`

### Package Loading

- {{ Enhancement }} Pyodide now shows more helpful error messages when importing
  packages that are included in Pyodide fails.
  {pr}`3137`, {pr}`3263`

- {{ Fix }} Shared libraries with version suffixes are now handled correctly.
  {pr}`3154`

- {{ Breaking }} Unvendored the sqlite3 module from the standard library. Before
  `sqlite3` was included by default. Now it needs to be loaded with
  `pyodide.loadPackage` or `micropip.install`.
  {pr}`2946`

- {{ Breaking }} The Pyodide Python package is installed into `/lib/python3.10`
  rather than `/lib/python3.10/site-packages`.
  {pr}`3022`

- {{ Breaking }} The matplotlib HTML5 backends are now available as part of the
  [`matplotlib-pyodide`](https://github.com/pyodide/matplotlib-pyodide) package.
  If you use the default backend from Pyodide, no changes are necessary.
  However, if you previously specified the backend with `matplotlib.use`, the
  URL is now different. See [package
  readme](https://github.com/pyodide/matplotlib-pyodide) for more details.
  {pr}`3061`

- {{ Breaking }} The micropip package was moved to a separate repository
  [pyodide/micropip](https://github.com/pyodide/micropip). In addion to
  installing the version shipped with a given Pyodide release, you can also
  install a different micropip version from
  [PyPi](https://pypi.org/project/micropip/) with,

  ```
  await pyodide.loadPackage('packaging')
  await pyodide.loadPackage('<URL of the micropip wheel on PyPI>')
  ```

  from Javascript. From Python you can import the Javascript Pyodide package,

  ```
  import pyodide_js
  ```

  and call the same functions as above.
  {pr}`3122`

- {{ Enhancement }} The parsing and validation of `meta.yaml` according to the
  specification is now done more rigorously with Pydantic.
  {pr}`3079`

- {{ Breaking }} The `source/md5` checksum field is not longer supported in
  `meta.yaml` files, use `source/sha256` instead
  {pr}`3079`

- {{ Breaking }} `pyodide_build.io.parse_package_config` function is removed in
  favor of `pyodide_build.MetaConfig.from_yaml`
  {pr}`3079`

- {{ Fix }} `ctypes.util.find_library` will now search WASM modules from
  LD_LIBRARY_PATH.
  {pr}`3353`

### Build System

- {{ Enhancement }} Updated Emscripten to version 3.1.27
  {pr}`2958`, {pr}`2950`, {pr}`3027`, {pr}`3107`, {pr}`3148`, {pr}`3236`,
  {pr}`3239`, {pr}`3280`, {pr}`3314`

- {{ Enhancement }} Added `requirements/host` key to the `meta.yaml` spec to
  allow host dependencies that are required for building packages.
  {pr}`2132`

- {{ Enhancement }} Added `package/top-level` key to the `meta.yaml` spec to
  calculate top-level import names for the package. Previously `test/imports`
  key was used for this purpose.
  {pr}`3006`

- {{ Enhancement }} Added `build/vendor-sharedlib` key to the `meta.yaml` spec
  which vendors shared libraries into the wheel after building.
  {pr}`3234` {pr}`3264`

- {{ Enhancement }} Added `build/type` key to the `meta.yaml` spec which
  specifies the type of the package.
  {pr}`3238`

- {{ Enhancement }} Added `requirements/executable` key to the `meta.yaml` spec
  which specifies the list of executables required for building a package.
  {pr}`3300`

- {{ Breaking }} `build/library` and `build/sharedlibrary` key in the
  `meta.yaml` spec are removed. Use `build/type` instead.
  {pr}`3238`

- {{ Fix }} Fixed a bug that `backend-flags` propagated to dependencies.
  {pr}`3153`

- {{ Fix }} Fixed a bug that shared libraries are not copied into distribution
  directory when it is already built.
  {pr}`3212`

- {{ Enhancement }} Added a system for making Pyodide virtual environments. This
  is for testing out of tree builds. For more information, see [the
  documentation](building-packages-from-source).
  {pr}`2976`, {pr}`3039`, {pr}`3040`, {pr}`3044`, {pr}`3096`, {pr}`3098`,
  {pr}`3108`, {pr}`3109`, {pr}`3241`

- Added a new CLI command `pyodide skeleton` which creates a package build recipe.
  `pyodide-build mkpkg` will be replaced by `pyodide skeleton pypi`.
  {pr}`3175`

- Added a new CLI command `pyodide build-recipes` which build packages from
  recipe folder. It replaces `pyodide-build buildall`.
  {pr}`3196` {pr}`3279`

- Added a new CLI command `pyodide config` which shows config variables used in
  Pyodide.
  {pr}`3376`

- Added subcommands for `pyodide build` which builds packages from various sources.
  | command | result |
  |------------------------|-----------------------------------------|
  | `pyodide build pypi` | build or fetch a single package from pypi |
  | `pyodide build source` | build the current source folder (same as pyodide build) |
  | `pyodide build url` | build or fetch a package from a url either tgz, tar.gz zip or wheel |
  {pr}`3196`

### Packages

- New packages: pycryptodome {pr}`2965`, coverage-py {pr}`3053`, bcrypt
  {pr}`3125`, lightgbm {pr}`3138`, pyheif, pillow_heif, libheif, libde265
  {pr}`3161`, wordcloud {pr}`3173`, gdal, fiona, geopandas {pr}`3213`, the
  standard library \_hashlib module {pr}`3206` , pyinstrument {pr}`3258`, gensim
  {pr}`3326`, smart_open {pr}`3326`, pyodide-http {pr}`3355`.

- {{ Fix }} Scipy CSR data is now handled correctly in XGBoost.
  {pr}`3194`

- {{ Update }} Upgraded packages: SciPy 1.9.1 {pr}`3043`, pandas 1.5.0
  {pr}`3134`, numpy 1.23.3 {pr}`3284`, scikit-learn 1.1.3 {pr}`3324` as well as
  most of the other packages {pr}`3348` {pr}`3365`. See
  {ref}`packages-in-pyodide` for more details.

- {{ Fix }} Fix scipy handling of exceptions that are raised from C++ code.
  {pr}`3384`.

### List of Contributors

Aierie, dataxerik, David Lechner, Deepak Cherian, Filipe, Gyeongjae Choi, Hood
Chatham, H.Yamada, Jacques Boscq, Jeremy Tuloup, Joe Marshall, John Wason,
Loïc Estève, partev, Patrick Arminio, Péter Ferenc Gyarmati, Prete, Qijia
Liu, Roman Yurchak, ryanking13, skelsec, Starz0r, Will Lachance, YeonWoo, Yizhi
Liu

## Version 0.21.3

_September 15, 2022_

- {{ Fix }} When loading `sqlite3`, `loadPackage` no longer also loads `nltk`
  and `regex`.
  {issue}`3001`

- {{ Fix }} Packages are now loaded in a topologically sorted order regarding
  their dependencies.
  {pr}`3020`

- {{ Breaking }} Loading the `soupsieve` package will not automatically load
  `beautifulsoup4` together.
  {pr}`3020`

- {{ Fix }} Fix the incorrect package name `ruamel` to `ruamel.yaml`.
  {pr}`3036`

- {{ Fix }} `loadPyodide` will now raise error when the version of
  JavaScript and Python Pyodide package does not match.
  {pr}`3074`

- {{ Enhancement }} Pyodide now works with a content security policy that
  doesn't include `unsafe-eval`. It is still necessary to include
  `wasm-unsafe-eval` (and probably always will be). Since current Safari
  versions have no support for `wasm-unsafe-eval`, it is necessary to include
  `unsafe-eval` in order to work in Safari. This will likely be fixed in the
  next Safari release: https://bugs.webkit.org/show_bug.cgi?id=235408
  {pr}`3075`

- {{ Fix }} It works again to use `loadPyodide` with a relative URL as
  `indexURL` (this was a regression in v0.21.2).
  {pr}`3077`

- {{ Fix }} Add `url` to list of pollyfilled packages for webpack compatibility.
  {pr}`3080`

- {{ Fix }} Fixed warnings like
  `Critical dependency: the request of a dependency is an expression.`
  when using Pyodide with webpack.
  {pr}`3080`

- {{ Enhancement }} Add binary files to exports in JavaScript package
  {pr}`3085`.

- {{ Fix }} Source maps are included in the distribution again (reverting
  {pr}`3015` included in 0.21.2) and if there is a variable in top level scope
  called `__dirname` we use that for the `indexURL`.
  {pr}`3088`

- {{ Fix }} `PyProxy.apply` now correctly handles the case when something
  unexpected is passed as the second argument.
  {pr}`3101`

## Version 0.21.2

_August 29, 2022_

- {{ Fix }} The standard library packages `ssl` and `lzma` can now be installed
  with `pyodide.loadPackage("ssl")` or `micropip.install("ssl")` (previously
  they had a leading underscore and it was only possible to load them with
  `pyodide.loadPackage`).
  {issue}`3003`

- {{ Fix }} If a wheel path is passed to `pyodide.loadPackage`, it will now be
  resolved relative to `document.location` (in browser) or relative to the
  current working directory (in Node) rather than relative to `indexURL`.
  {pr}`3013`, {issue}`3011`

- {{ Fix }} Fixed a bug in Emscripten that caused Pyodide to fail in Jest.
  {pr}`3014`

- {{ Fix }} It now works to pass a relative url to `indexURL`. Also, the
  calculated index URL now works even if `node` is run with
  `--enable-source-maps`.
  {pr}`3015`

## Version 0.21.1

_August 22, 2022_

- New packages: the standard library lzma module {pr}`2939`

- {{ Enhancement }} Pyodide now shows more helpful error messages when importing
  unvendored or removed stdlib modules fails.
  {pr}`2973`

- {{ Breaking }} The default value of `fullStdLib` in `loadPyodide` has been
  changed to `false`. This means Pyodide now will not load some stdlib modules
  like distutils, ssl, and sqlite3 by default. See [Pyodide Python
  compatibility](https://pyodide.org/en/stable/usage/wasm-constraints.html) for
  detail. If `fullStdLib` is set to `true`, it will load all unvendored stdlib
  modules. However, setting `fullStdLib` to true will increase the initial
  Pyodide load time. So it is preferable to explicitly load the required module.
  {pr}`2998`

- {{ Enhancement }} `pyodide build` now checks that the correct version of the
  Emscripten compiler is used.
  {pr}`2975`, {pr}`2990`

- {{ Fix }} Pyodide works in Safari v14 again. It was broken in v0.21.0
  {pr}`2994`

## Version 0.21.0

_August 9, 2022_

[See the release notes for a summary.](https://blog.pyodide.org/posts/0.21-release/)

### Build system

- {{ Enhancement }} Emscripten was updated to Version 3.1.14
  {pr}`2775`, {pr}`2679`, {pr}`2672`

- {{ Fix }} Fix building on macOS {issue}`2360` {pr}`2554`

- {{ Enhancement }} Update Typescript target to ES2017 to generate more modern
  Javascript code.
  {pr}`2471`

- {{ Enhancement }} We now put our built files into the `dist` directory rather
  than the `build` directory. {pr}`2387`

- {{ Fix }} The build will error out earlier if `cmake` or `libtool` are not
  installed.
  {pr}`2423`

- {{ Enhancement }} The platform tags of wheels now include the Emscripten
  version in them. This should help ensure ABI compatibility if Emscripten
  wheels are distributed outside of the main Pyodide distribution.
  {pr}`2610`

- {{ Enhancement }} The build system now uses the sysconfigdata from the target
  Python rather than the host Python.
  {pr}`2516`

- {{ Enhancement }} Pyodide now builds with `-sWASM_BIGINT`.
  {pr}`2643`

- {{ Enhancement }} Added `cross-script` key to the `meta.yaml` spec to allow
  executing custom logic in the cross build environment.
  {pr}`2734`

### Pyodide Module and type conversions

- {{ API }} All functions were moved out of the root `pyodide` package into
  various submodules. For backwards compatibility, they will be available from
  the root package (raising a `FutureWarning`) until v0.23.0.
  {pr}`2787`, {pr}`2790`

- {{ Enhancement }} `loadPyodide` no longer uses any global state, so it can be
  used more than once in the same thread. This is recommended if a network
  request causes a loading failure, if there is a fatal error, if you damage the
  state of the runtime so badly that it is no longer usable, or for certain
  testing purposes. It is not recommended for creating multiple execution
  environments, for which you should use
  `pyodide.runPython(code, { globals : some_dict})`;
  {pr}`2391`

- {{ Enhancement }} `pyodide.unpackArchive` now accepts any `ArrayBufferView` or
  `ArrayBuffer` as first argument, rather than only a `Uint8Array`.
  {pr}`2451`

- {{ Feature }} Added `pyodide.code.run_js` API.
  {pr}`2426`

- {{ Fix }} BigInt's between 2^{32\*n - 1} and 2^{32\*n} no longer get
  translated to negative Python ints.
  {pr}`2484`

- {{ Fix }} Pyodide now correctly handles JavaScript objects with `null`
  constructor.
  {pr}`2520`

- {{ Fix }} Fix garbage collection of `once_callable` {pr}`2401`

- {{ Enhancement }} Added the `js_id` attribute to `JsProxy` to allow using
  JavaScript object identity as a dictionary key.
  {pr}`2515`

- {{ Fix }} Fixed a bug with `toJs` when used with recursive structures and the
  `dictConverter` argument.
  {pr}`2533`

- {{ Enhancement }} Added Python wrappers `set_timeout`, `clear_timeout`,
  `set_interval`, `clear_interval`, `add_event_listener` and
  `remove_event_listener` for the corresponding JavaScript functions.
  {pr}`2456`

- {{ Fix }} If a request fails due to CORS, `pyfetch` now raises an `OSError`
  not a `JSException`.
  {pr}`2598`

- {{ Enhancement }} Pyodide now directly exposes the Emscripten `PATH` and
  `ERRNO_CODES` APIs.
  {pr}`2582`

- {{ Fix }} The `bool` operator on a `JsProxy` now behaves more consistently: it
  returns `False` if JavaScript would say that `!!x` is `false`, or if `x` is an
  empty container. Otherwise it returns `True`.
  {pr}`2803`

- {{ Fix }} Fix `loadPyodide` errors for the Windows Node environment.
  {pr}`2888`

- {{ Enhancement }} Implemented slice subscripting, `+=`, and `extend` for
  `JsProxy` of Javascript arrays.
  {pr}`2907`

### REPL

- {{ Enhancement }} Add a spinner while the REPL is loading
  {pr}`2635`

- {{ Enhancement }} Cursor blinking in the REPL can be disabled by setting
  `noblink` in URL search params.
  {pr}`2666`

- {{ Fix }} Fix a REPL error in printing high-dimensional lists.
  {pr}`2517` {pr}`2919`

- {{ Fix }} Fix output bug with using `input()` on online console
  {pr}`2509`

### micropip and package loading

- {{ API }} `packages.json` which contains the dependency graph for packages
  was renamed to `repodata.json` to avoid confusion with `package.json` used
  in JavaScript packages.

- {{ Enhancement }} Added SHA-256 hash of package to entries in `repodata.json`
  {pr}`2455`

- {{ Enhancement }} Integrity of Pyodide packages is now verified before
  loading them. This is for now limited to browser environments.
  {pr}`2513`

- {{ Enhancement }} `micropip` supports loading wheels from the Emscripten file
  system using the `emfs:` protocol now.
  {pr}`2767`

- {{ Enhancement }} It is now possible to use an alternate `repodata.json`
  lockfile by passing the `lockFileURL` option to `loadPyodide`. This is
  particularly intended to be used with `micropip.freeze`.
  {pr}`2645`

- {{ Fix }} micropip now correctly handles package names that include dashes
  {pr}`2414`

- {{ Enhancement }} Allow passing `credentials` to `micropip.install()`
  {pr}`2458`

- {{ Enhancement }} {func}`micropip.install` now accepts a `deps` parameter.
  If set to `False`, micropip will not install dependencies of the package.
  {pr}`2433`

- {{ Fix }} micropip now correctly compares packages with prerelease version
  {pr}`2532`

- {{ Enhancement }} {func}`micropip.install` now accepts a `pre` parameter.
  If set to `True`, micropip will include pre-release and development versions.
  {pr}`2542`

- {{ Enhancement }} `micropip` was refactored to improve readability and ease of
  maintenance.
  {pr}`2561`, {pr}`2563`, {pr}`2564`, {pr}`2565`, {pr}`2568`

- {{ Enhancement }} Various error messages were fine tuned and improved.
  {pr}`2562`, {pr}`2558`

- {{ Enhancement }} `micropip` was adjusted to keep its state in the wheel
  `.dist-info` directories which improves consistenency with the Python standard
  library and other tools used to install packages.
  {pr}`2572`

- {{ Enhancement }} `micropip` can now be used to install Emscripten binary wheels.
  {pr}`2591`

- {{ Enhancement }} Added `micropip.freeze` to record the current set of loaded
  packages into a `repodata.json` file.
  {pr}`2581`

- {{ Fix }} `micropip.list` now works correctly when there are packages
  that are installed via `pyodide.loadPackage` from a custom URL.
  {pr}`2743`

- {{ Fix }} micropip now skips package versions which do not follow PEP440.
  {pr}`2754`

- {{ Fix }} `micropip` supports extra markers in packages correctly now.
  {pr}`2584`

### Packages

- {{ Enhancement }} Update sqlite version to latest stable release
  {pr}`2477` and {pr}`2518`

- {{ Enhancement }} Pillow now supports WEBP image format {pr}`2407`.

- {{ Enhancement }} Pillow and opencv-python now support the TIFF image format.
  {pr}`2762`

- Pandas is now compiled with `-Oz`, which significantly speeds up loading the library
  on Chrome {pr}`2457`

- New packages: opencv-python {pr}`2305`, ffmpeg {pr}`2305`, libwebp {pr}`2305`,
  h5py, pkgconfig and libhdf5 {pr}`2411`, bitarray {pr}`2459`, gsw {pr}`2511`,
  cftime {pr}`2504`, svgwrite, jsonschema, tskit {pr}`2506`, xarray {pr}`2538`,
  demes, libgsl, newick, ruamel, msprime {pr}`2548`, gmpy2 {pr}`2665`,
  xgboost {pr}`2537`, galpy {pr}`2676`, shapely, geos {pr}`2725`, suitesparse,
  sparseqr {pr}`2685`, libtiff {pr}`2762`, pytest-benchmark {pr}`2799`,
  termcolor {pr}`2809`, sqlite3, libproj, pyproj, certifi {pr}`2555`,
  rebound {pr}`2868`, reboundx {pr}`2909`, pyclipper {pr}`2886`,
  brotli {pr}`2925`, python-magic {pr}`2941`

### Miscellaneous

- {{ Fix }} We now tell packagers (e.g., Webpack) to ignore npm-specific imports
  when packing files for the browser.
  {pr}`2468`

- {{ Enhancement }} `run_in_pyodide` now has support for pytest assertion
  rewriting and decorators such as `pytest.mark.parametrize` and hypothesis.
  {pr}`2510`, {pr}`2541`

- {{ Breaking }} `pyodide_build.testing` is removed. `run_in_pyodide`
  decorator can now be accessed through
  [`pytest-pyodide`](https://github.com/pyodide/pytest-pyodide) package.
  {pr}`2418`

### List of contributors

Alexey Ignatiev, Andrey Smelter, andrzej, Antonio Cuni, Ben Jeffery, Brian
Benjamin Maranville, David Lechner, dragoncoder047, echorand (Amit Saha),
Filipe, Frank, Gyeongjae Choi, Hanno Rein, haoran1062, Henry Schreiner, Hood
Chatham, Jason Grout, jmdyck, Jo Bovy, John Wason, josephrocca, Kyle Cutler,
Lester Fan, Liumeo, lukemarsden, Mario Gersbach, Matt Toad, Michael Droettboom,
Michael Gilbert, Michael Neil, Mu-Tsun Tsai, Nicholas Bollweg, pysathq, Ricardo
Prins, Rob Gries, Roman Yurchak, Ryan May, Ryan Russell, stonebig, Szymswiat,
Tobias Megies, Vic Kumar, Victor, Wei Ji, Will Lachance

## Version 0.20.0

_April 9th, 2022_

[See the release notes for a summary.](https://blog.pyodide.org/posts/0.20-release/)

### CPython and stdlib

- {{ Update }} Pyodide now runs Python 3.10.2.
  {pr}`2225`

- {{ Enhancement }} All `ctypes` tests pass now except for
  `test_callback_too_many_args` (and we have a plan to fix
  `test_callback_too_many_args` upstream). `libffi-emscripten` now also passes
  all libffi tests.
  {pr}`2350`

### Packages

- {{Fix}} matplotlib now loads multiple fonts correctly {pr}`2271`

- New packages: boost-histogram {pr}`2174`, cryptography v3.3.2 {pr}`2263`, the
  standard library ssl module {pr}`2263`, python-solvespace v3.0.7,
  lazy-object-proxy {pr}`2320`.

- Many more scipy linking errors were fixed, mostly related to the Fortran f2c
  ABI for string arguments. There are still some fatal errors in the Scipy test
  suite, but none seem to be simple linker errors.
  {pr}`2289`

- Removed pyodide-interrupts. If you were using this for some reason, use
  `pyodide.setInterruptBuffer` instead.
  {pr}`2309`

- Most included packages were updated to the latest version. See
  {ref}`packages-in-pyodide` for a full list.

### Type translations

- {{Fix}} Python tracebacks now include Javascript frames when Python calls a
  Javascript function.
  {pr}`2123`

- {{Enhancement}} Added a `default_converter` argument to `JsProxy.to_py`
  and `pyodide.toPy` which is used to process any object that doesn't have
  a built-in conversion to Python. Also added a `default_converter` argument to
  `PyProxy.toJs` and `pyodide.ffi.to_js` to convert.
  {pr}`2170` and {pr}`2208`

- {{ Enhancement }} Async Python functions called from Javascript now have the
  resulting coroutine automatically scheduled. For instance, this makes it
  possible to use an async Python function as a Javascript event handler.
  {pr}`2319`

### Javascript package

- {{Enhancement}} It is no longer necessary to provide `indexURL` to
  `loadPyodide`.
  {pr}`2292`

- {{ Breaking }} The `globals` argument to `pyodide.runPython` and
  `pyodide.runPythonAsync` is now passed as a named argument. The old usage
  still works with a deprecation warning.
  {pr}`2300`

- {{Enhancement}} The Javascript package was migrated to Typescript.
  {pr}`2130` and {pr}`2133`

- {{Fix}} Fix importing pyodide with ESM syntax in a module type web worker.
  {pr}`2220`

- {{Enhancement}} When Pyodide is loaded as an ES6 module, no global
  `loadPyodide` variable is created (instead, it should be accessed as an
  attribute on the module).
  {pr}`2249`

- {{Fix}} The type `Py2JsResult` has been replaced with `any` which is more
  accurate. For backwards compatibility, we still export `Py2JsResult` as an
  alias for `any`.
  {pr}`2277`

- {{Fix}} Pyodide now loads correctly even if requirejs is included.
  {pr}`2283`

- {{ Enhancement }} Added robust handling for non-`Error` objects thrown by
  Javascript code. This mostly should never happen since well behaved Javascript
  code ought to throw errors. But it's better not to completely crash if it
  throws something else.
  {pr}`2294`

### pyodide_build

- {{Enhancement}} Pyodide now uses Python wheel files to distribute packages
  rather than the emscripten `file_packager.py` format.
  {pr}`2027`

- {{Enhancement}} Pyodide now uses `pypa/build` to build packages. We (mostly)
  use build isolation, so we can build packages that require conflicting
  versions of setuptools or alternative build backends.
  {pr}`2272`

- {{Enhancement}} Most pure Python packages were switched to use the wheels
  directly from PyPI rather than rebuilding them.
  {pr}`2126`

- {{Enhancement}} Added support for C++ exceptions in packages. Now C++
  extensions compiled and linked with `-fexceptions` can catch C++ exceptions.
  Furthermore, uncaught C++ exceptions will be formatted in a human-readable
  way.
  {pr}`2178`

- {{Breaking}} Removed the `skip-host` key from the `meta.yaml` format. If
  needed, install a host copy of the package with pip instead.
  {pr}`2256`

### Uncategorized

- {{ Enhancement }} The interrupt buffer can be used to raise all 64 signals
  now, not just `SIGINT`. Write a number between `1<= signum <= 64` into the
  interrupt buffer to trigger the corresponding signal. By default everything
  but `SIGINT` will be ignored. Any value written into the interrupt buffer
  outside of the range from 1 to 64 will be silently discarded.
  {pr}`2301`

- {{ Enhancement }} Updated to Emscripten 2.0.27.
  {pr}`2295`

- {{ Breaking }} The `extractDir` argument to `pyodide.unpackArchive` is now
  passed as a named argument. The old usage still works with a deprecation
  warning.
  {pr}`2300`

- {{ Enhancement }} Support ANSI escape codes in the Pyodide console.
  {pr}`2345`

- {{ Fix }} `pyodide_build` can now be installed in non-editable ways.
  {pr}`2351`

### List of contributors

Boris Feld, Christian Staudt, Gabriel Fougeron, Gyeongjae Choi, Henry Schreiner,
Hood Chatham, Jo Bovy, Karthikeyan Singaravelan, Leo Psidom, Liumeo, Luka
Mamukashvili, Madhur Tandon, Paul Korzhyk, Roman Yurchak, Seungmin Kim, Thorsten
Beier, Tom White, and Will Lachance

## Version 0.19.1

_February 19, 2022_

### Packages

- New packages: sqlalchemy {pr}`2112`, pydantic {pr}`2117`, wrapt {pr}`2165`

- {{ Update }} Upgraded packages: pyb2d (0.7.2), {pr}`2117`

- {{Fix}} A fatal error in `scipy.stats.binom.ppf` has been fixed.
  {pr}`2109`

- {{Fix}} Type signature mismatches in some numpy comparators have been fixed.
  {pr}`2110`

### Type translations

- {{Fix}} The "PyProxy has already been destroyed" error message has been
  improved with some context information.
  {pr}`2121`

### REPL

- {{Enhancement}} Pressing TAB in REPL no longer triggers completion when input
  is whitespace. {pr}`2125`

### List of contributors

Christian Staudt, Gyeongjae Choi, Hood Chatham, Liumeo, Paul Korzhyk, Roman
Yurchak, Seungmin Kim, Thorsten Beier

## Version 0.19.0

_January 10, 2021_

[See the release notes for a summary.](https://blog.pyodide.org/posts/0.19-release/)

### Python package

- {{Enhancement}} If `find_imports` is used on code that contains a syntax
  error, it will return an empty list instead of raising a `SyntaxError`.
  {pr}`1819`

- {{Enhancement}} Added the `pyodide.http.pyfetch` API which provides a
  convenience wrapper for the Javascript `fetch` API. The API returns a response
  object with various methods that convert the data into various types while
  minimizing the number of times the data is copied.
  {pr}`1865`

- {{Enhancement}} Added the `unpack_archive` API to the `pyodide.http.FetchResponse`
  object which treats the response body as an archive and uses `shutil` to
  unpack it. {pr}`1935`

- {{Fix}} The Pyodide event loop now works correctly with cancelled handles. In
  particular, `asyncio.wait_for` now functions as expected.
  {pr}`2022`

### JavaScript package

- {{Fix}} `loadPyodide` no longer fails in the
  presence of a user-defined global named `process`.
  {pr}`1849`

- {{Fix}} Various webpack buildtime and runtime compatibility issues were fixed.
  {pr}`1900`

- {{Enhancement}} Added the `pyodide.pyimport` API to import a Python module and
  return it as a `PyProxy`. Warning: this is different from the original
  `pyimport` API which was removed in this version.
  {pr}`1944`

- {{Enhancement}} Added the `pyodide.unpackArchive` API which unpacks an archive
  represented as an ArrayBuffer into the working directory. This is intended as
  a way to install packages from a local application.
  {pr}`1944`

- {{API}} `loadPyodide` now accepts a `homedir` parameter which sets home
  directory of Pyodide virtual file system.
  {pr}`1936`

- {{Breaking}} The default working directory(home directory) inside the Pyodide
  virtual file system has been changed from `/` to `/home/pyodide`. To get the
  previous behavior, you can
  - call `os.chdir("/")` in Python to change working directory or
  - call `loadPyodide` with the `homedir="/"`
    argument
    {pr}`1936`

### Python / JavaScript type conversions

- {{Breaking}} Updated the calling convention when a JavaScript function is
  called from Python to improve memory management of PyProxies. PyProxy
  arguments and return values are automatically destroyed when the function is
  finished.
  {pr}`1573`

- {{Enhancement}} Added `JsProxy.to_string`, `JsProxy.to_bytes`, and
  `JsProxy.to_memoryview` to allow for conversion of `TypedArray` to standard
  Python types without unneeded copies.
  {pr}`1864`

- {{Enhancement}} Added `JsProxy.to_file` and `JsProxy.from_file` to allow
  reading and writing Javascript buffers to files as a byte stream without
  unneeded copies.
  {pr}`1864`

- {{Fix}} It is now possible to destroy a borrowed attribute `PyProxy` of a
  `PyProxy` (as introduced by {pr}`1636`) before destroying the root `PyProxy`.
  {pr}`1854`

- {{Fix}} If `__iter__()` raises an error, it is now handled correctly by the
  `PyProxy[Symbol.iterator()]` method.
  {pr}`1871`

- {{Fix}} Borrowed attribute `PyProxy`s are no longer destroyed when the root
  `PyProxy` is garbage collected (because it was leaked). Doing so has no
  benefit to nonleaky code and turns some leaky code into broken code (see
  {issue}`1855` for an example).
  {pr}`1870`

- {{Fix}} Improved the way that `pyodide.globals.get("builtin_name")` works.
  Before we used `__main__.__dict__.update(builtins.__dict__)` which led to
  several undesirable effects such as `__name__` being equal to `"builtins"`.
  Now we use a proxy wrapper to replace `pyodide.globals.get` with a function
  that looks up the name on `builtins` if lookup on `globals` fails.
  {pr}`1905`

- {{Enhancement}} Coroutines have their memory managed in a more convenient way.
  In particular, now it is only necessary to either `await` the coroutine or
  call one of `.then`, `.except` or `.finally` to prevent a leak. It is no
  longer necessary to manually destroy the coroutine. Example: before:

```js
async function runPythonAsync(code, globals) {
  let coroutine = Module.pyodide_py.eval_code_async(code, globals);
  try {
    return await coroutine;
  } finally {
    coroutine.destroy();
  }
}
```

After:

```js
async function runPythonAsync(code, globals) {
  return await Module.pyodide_py.eval_code_async(code, globals);
}
```

{pr}`2030`

### pyodide-build

- {{API}} By default only a minimal set of packages is built. To build all
  packages set `PYODIDE_PACKAGES='*'` In addition, `make minimal` was removed,
  since it is now equivalent to `make` without extra arguments.
  {pr}`1801`

- {{Enhancement}} It is now possible to use `pyodide-build buildall` and
  `pyodide-build buildpkg` directly.
  {pr}`2063`

- {{Enhancement}} Added a `--force-rebuild` flag to `buildall` and `buildpkg`
  which rebuilds the package even if it looks like it doesn't need to be
  rebuilt. Added a `--continue` flag which keeps the same source tree for the
  package and can continue from the middle of a build.
  {pr}`2069`

- {{Enhancement}} Changes to environment variables in the build script are now
  seen in the compile and post build scripts.
  {pr}`1706`

- {{Fix}} Fix usability issues with `pyodide-build mkpkg` CLI.
  {pr}`1828`

- {{ Enhancement }} Better support for ccache when building Pyodide
  {pr}`1805`

- {{Fix}} Fix compile error `wasm-ld: error: unknown argument: --sort-common`
  and `wasm-ld: error: unknown argument: --as-needed` in ArchLinux.
  {pr}`1965`

### micropip

- {{Fix}} micropip now raises an error when installing a non-pure python wheel
  directly from a url.
  {pr}`1859`

- {{Enhancement}} {func}`micropip.install` now accepts a `keep_going` parameter.
  If set to `True`, micropip reports all identifiable dependencies that don't
  have pure Python wheels, instead of failing after processing the first one.
  {pr}`1976`

- {{Enhancement}} Added a new API {func}`micropip.list` which returns the list
  of installed packages by micropip.
  {pr}`2012`

### Packages

- {{ Enhancement }} Unit tests are now unvendored from Python packages and
  included in a separate package `<package name>-tests`. This results in a
  20% size reduction on average for packages that vendor tests (e.g. numpy,
  pandas, scipy).
  {pr}`1832`

- {{ Update }} Upgraded SciPy to 1.7.3. There are known issues with some SciPy
  components, the current status of the scipy test suite is
  [here](https://github.com/pyodide/pyodide/pull/2065#issuecomment-1004243045)
  {pr}`2065`

- {{ Fix }} The built-in pwd module of Python, which provides a Unix specific
  feature, is now unvendored.
  {pr}`1883`

- {{Fix}} pillow and imageio now correctly encode/decode grayscale and
  black-and-white JPEG images.
  {pr}`2028`

- {{Fix}} The numpy fft module now works correctly.
  {pr}`2028`

- New packages: logbook {pr}`1920`, pyb2d {pr}`1968`, and threadpoolctl (a
  dependency of scikit-learn) {pr}`2065`

- Upgraded packages: numpy (1.21.4) {pr}`1934`, scikit-learn (1.0.2) {pr}`2065`,
  scikit-image (0.19.1) {pr}`2005`, msgpack (1.0.3) {pr}`2071`, astropy (5.0.3)
  {pr}`2086`, statsmodels (0.13.1) {pr}`2073`, pillow (9.0.0) {pr}`2085`. This
  list is not exhaustive, refer to `packages.json` for the full list.

### Uncategorized

- {{ Enhancement }} `PyErr_CheckSignals` now works with the keyboard interrupt
  system so that cooperative C extensions can be interrupted. Also, added the
  `pyodide.checkInterrupt` function so Javascript code can opt to be
  interrupted.
  {pr}`1294`

- {{Fix}} The `_` variable is now set by the Pyodide repl just like it is set in
  the native Python repl.
  {pr}`1904`

- {{ Enhancement }} `pyodide-env` and `pyodide` Docker images are now available from both
  the [Docker Hub](https://hub.docker.com/repository/docker/pyodide/pyodide-env) and
  from the [Github Package registry](https://github.com/orgs/pyodide/packages). {pr}`1995`

- {{Fix}} The console now correctly handles it when an object's `__repr__` function raises an exception.
  {pr}`2021`

- {{ Enhancement }} Removed the `-s EMULATE_FUNCTION_POINTER_CASTS` flag,
  yielding large benefits in speed, stack usage, and code size.
  {pr}`2019`

### List of contributors

Alexey Ignatiev, Alex Hall, Bart Broere, Cyrille Bogaert, etienne, Grimmer,
Grimmer Kang, Gyeongjae Choi, Hao Zhang, Hood Chatham, Ian Clester, Jan Max
Meyer, LeoPsidom, Liumeo, Michael Christensen, Owen Ou, Roman Yurchak, Seungmin
Kim, Sylvain, Thorsten Beier, Wei Ouyang, Will Lachance

## Version 0.18.1

_September 16, 2021_

### Console

- {{Fix}} Ctrl+C handling in console now works correctly with multiline input.
  New behavior more closely approximates the behavior of the native Python
  console.
  {pr}`1790`

- {{Fix}} Fix the repr of Python objects (including lists and dicts) in console {pr}`1780`

- {{Fix}} The "long output truncated" message now appears on a separate line as intended.
  {pr}`1814`

- {{Fix}} The streams that are used to redirect stdin and stdout in the console now define
  `isatty` to return `True`. This fixes pytest.
  {pr}`1822`

### Python package

- {{Fix}} Avoid circular references when runsource raises SyntaxError
  {pr}`1758`

### JavaScript package

- {{Fix}} The `pyodide.setInterruptBuffer` command is now publicly exposed
  again, as it was in v0.17.0. {pr}`1797`

### Python / JavaScript type conversions

- {{Fix}} Conversion of very large strings from JavaScript to Python works
  again. {pr}`1806`

- {{Fix}} Fixed a use after free bug in the error handling code.
  {pr}`1816`

### Packages

- {{Fix}} pillow now correctly encodes/decodes RGB JPEG image format. {pr}`1818`

### Micellaneous

- {{Fix}} Patched emscripten to make the system calls to duplicate file
  descriptors closer to posix-compliant. In particular, this fixes the use of
  `dup` on pipes and temporary files, as needed by `pytest`.
  {pr}`1823`

## Version 0.18.0

_August 3rd, 2021_

### General

- {{ Update }} Pyodide now runs Python 3.9.5.
  {pr}`1637`

- {{ Enhancement }} Pyodide can experimentally be used in Node.js {pr}`1689`

- {{ Enhancement }} Pyodide now directly exposes the [Emscripten filesystem
  API](https://emscripten.org/docs/api_reference/Filesystem-API.html), allowing
  for direct manipulation of the in-memory filesystem
  {pr}`1692`

- {{ Enhancement }} Pyodide's support of [emscripten file
  systems](https://emscripten.org/docs/api_reference/Filesystem-API.html#file-systems)
  is expanded from the default `MEMFS` to include `IDBFS`, `NODEFS`, `PROXYFS`,
  and `WORKERFS`, allowing for custom persistence strategies depending on
  execution environment {pr}`1596`

- {{ API }} The `packages.json` schema for Pyodide was redesigned for better
  compatibility with conda. {pr}`1700`

- {{ API }} `run_docker` no longer binds any port to the docker image by default.
  {pr}`1750`

### Standard library

- {{ API }} The following standard library modules are now available as standalone packages
  - distlib

  They are loaded by default in `loadPyodide`, however this behavior
  can be disabled with the `fullStdLib` parameter set to `false`.
  All optional stdlib modules can then be loaded as needed with
  `pyodide.loadPackage`. {pr}`1543`

- {{ Enhancement }} The standard library module `audioop` is now included, making the `wave`,
  `sndhdr`, `aifc`, and `sunau` modules usable. {pr}`1623`

- {{ Enhancement }} Added support for `ctypes`.
  {pr}`1656`

### JavaScript package

- {{ Enhancement }} The Pyodide JavaScript package is released to npm under [npmjs.com/package/pyodide](https://www.npmjs.com/package/pyodide)
  {pr}`1762`
- {{ API }} `loadPyodide` no longer automatically
  stores the API into a global variable called `pyodide`. To get old behavior,
  say `globalThis.pyodide = await loadPyodide({...})`.
  {pr}`1597`
- {{ Enhancement }} `loadPyodide` now accepts callback functions for
  `stdin`, `stdout` and `stderr`
  {pr}`1728`
- {{ Enhancement }} Pyodide now ships with first party typescript types for the entire
  JavaScript API (though no typings are available for `PyProxy` fields).
  {pr}`1601`

- {{ Enhancement }} It is now possible to import `Comlink` objects into Pyodide after
  using `pyodide.registerComlink`
  {pr}`1642`

- {{ Enhancement }} If a Python error occurs in a reentrant `runPython` call, the error
  will be propagated into the outer `runPython` context as the original error
  type. This is particularly important if the error is a `KeyboardInterrupt`.
  {pr}`1447`

### Python package

- {{ Enhancement }} Added a new `pyodide.code.CodeRunner` API for finer control than
  `eval_code` and `eval_code_async`. Designed with
  the needs of REPL implementations in mind.
  {pr}`1563`

- {{ Enhancement }} Added `pyodide.console.Console` class closely based on the Python standard
  library `code.InteractiveConsole` but with support for top level await and
  stream redirection. Also added the subclass `pyodide.console.PyodideConsole` which
  automatically uses `pyodide.loadPackagesFromImports` on the code before running
  it.
  {pr}`1125`, {pr}`1155`, {pr}`1635`

- {{ Fix }} `pyodide.code.eval_code_async` no longer automatically awaits a returned
  coroutine or attempts to await a returned generator object (which triggered an
  error).
  {pr}`1563`

### Python / JavaScript type conversions

- {{ API }} `pyodide.runPythonAsync` no longer automatically calls
  `pyodide.loadPackagesFromImports`.
  {pr}`1538`.
- {{ Enhancement }} Added the `PyProxy.callKwargs` method to allow using
  Python functions with keyword arguments from JavaScript.
  {pr}`1539`
- {{ Enhancement }} Added the `PyProxy.copy` method.
  {pr}`1549` {pr}`1630`
- {{ API }} Updated the method resolution order on `PyProxy`. Performing a
  lookup on a `PyProxy` will prefer to pick a method from the `PyProxy` api, if
  no such method is found, it will use `getattr` on the proxied object.
  Prefixing a name with `$` forces `getattr`. For instance, `PyProxy.destroy`
  now always refers to the method that destroys the proxy, whereas
  `PyProxy.$destroy` refers to an attribute or method called `destroy` on the
  proxied object.
  {pr}`1604`
- {{ API }} It is now possible to use `Symbol` keys with PyProxies. These
  `Symbol` keys put markers on the PyProxy that can be used by external code.
  They will not currently be copied by `PyProxy.copy`.
  {pr}`1696`
- {{ Enhancement }} Memory management of `PyProxy` fields has been changed so
  that fields looked up on a `PyProxy` are "borrowed" and have their lifetime
  attached to the base `PyProxy`. This is intended to allow for more idiomatic
  usage.
  (See {issue}`1617`.) {pr}`1636`
- {{ API }} The depth argument to `toJs` is now passed as an option, so
  `toJs(n)` in v0.17 changed to `toJs({depth : n})`. Similarly, `pyodide.toPy`
  now takes `depth` as a named argument. Also `to_js` and `to_py` only take
  depth as a keyword argument.
  {pr}`1721`
- {{ API }} `PyProxy.toJs` and `pyodide.ffi.to_js` now
  take an option `pyproxies`, if a JavaScript Array is passed for this, then
  any proxies created during conversion will be placed into this array. This
  allows easy cleanup later. The `create_pyproxies` option can be used to
  disable creation of pyproxies during conversion (instead a `ConversionError`
  is raised). {pr}`1726`
- {{ API }} `toJs` and `to_js` now take an option `dict_converter` which will be
  called on a JavaScript iterable of two-element Arrays as the final step of
  converting dictionaries. For instance, pass `Object.fromEntries` to convert to
  an object or `Array.from` to convert to an array of pairs.
  {pr}`1742`

### pyodide-build

- {{ API }} pyodide-build is now an installable Python package, with an
  identically named CLI entrypoint that replaces `bin/pyodide` which is removed
  {pr}`1566`

### micropip

- {{ Fix }} micropip now correctly handles packages that have mixed case names.
  (See {issue}`1614`).
  {pr}`1615`
- {{ Enhancement }} micropip now resolves dependencies correctly for old
  versions of packages (it used to always use the dependencies from the most
  recent version, see {issue}`1619` and {issue}`1745`). micropip also will
  resolve dependencies for wheels loaded from custom urls.
  {pr}`1753`

### Packages

- {{ Enhancement }} matplotlib now comes with a new renderer based on the html5 canvas element. {pr}`1579`
  It is optional and the current default backend is still the agg backend compiled to wasm.
- {{ Enhancement }} Updated a number of packages included in Pyodide.

### List of contributors

Albertas Gimbutas, Andreas Klostermann, Arfy Slowy, daoxian,
Devin Neal, fuyutarow, Grimmer, Guido Zuidhof, Gyeongjae Choi, Hood
Chatham, Ian Clester, Itay Dafna, Jeremy Tuloup, jmsmdy, LinasNas, Madhur
Tandon, Michael Christensen, Nicholas Bollweg, Ondřej Staněk, Paul m. p. P,
Piet Brömmel, Roman Yurchak, stefnotch, Syrus Akbary, Teon L Brooks, Waldir

## Version 0.17.0

_April 21, 2021_

See the {ref}`0-17-0-release-notes` for more information.

### Improvements to package loading and dynamic linking

- {{ Enhancement }} Uses the emscripten preload plugin system to preload .so files in packages
- {{ Enhancement }} Support for shared library packages. This is used for CLAPACK which makes scipy a lot smaller.
  {pr}`1236`
- {{ Fix }} Pyodide and included packages can now be used with Safari v14+.
  Safari v13 has also been observed to work on some (but not all) devices.

### Python / JS type conversions

- {{ Feature }} A `JsProxy` of a JavaScript `Promise` or other awaitable object is now a
  Python awaitable.
  {pr}`880`
- {{ API }} Instead of automatically converting Python lists and dicts into
  JavaScript, they are now wrapped in `PyProxy`. Added a new `PyProxy.toJs`
  API to request the conversion behavior that used to be implicit.
  {pr}`1167`
- {{ API }} Added `JsProxy.to_py` API to convert a JavaScript object to Python.
  {pr}`1244`
- {{ Feature }} Flexible jsimports: it now possible to add custom Python
  "packages" backed by JavaScript code, like the `js` package. The `js` package
  is now implemented using this system.
  {pr}`1146`
- {{ Feature }} A `PyProxy` of a Python coroutine or awaitable is now an
  awaitable JavaScript object. Awaiting a coroutine will schedule it to run on
  the Python event loop using `asyncio.ensure_future`.
  {pr}`1170`
- {{ Enhancement }} Made `PyProxy` of an iterable Python object an iterable Js
  object: defined the `[Symbol.iterator]` method, can be used like `for(let x of proxy)`.
  Made a `PyProxy` of a Python iterator an iterator: `proxy.next()` is
  translated to `next(it)`. Made a `PyProxy` of a Python generator into a
  JavaScript generator: `proxy.next(val)` is translated to `gen.send(val)`.
  {pr}`1180`
- {{ API }} Updated `PyProxy` so that if the wrapped Python object supports `__getitem__`
  access, then the wrapper has `get`, `set`, `has`, and `delete` methods which do
  `obj[key]`, `obj[key] = val`, `key in obj` and `del obj[key]` respectively.
  {pr}`1175`
- {{ API }} The `pyodide.pyimport` function is deprecated in favor of using
  `pyodide.globals.get('key')`. {pr}`1367`
- {{ API }} Added `PyProxy.getBuffer` API to allow direct access to Python
  buffers as JavaScript TypedArrays.
  {pr}`1215`
- {{ API }} The innermost level of a buffer converted to JavaScript used to be a
  TypedArray if the buffer was contiguous and otherwise an Array. Now the
  innermost level will be a TypedArray unless the buffer format code is a '?' in
  which case it will be an Array of booleans, or if the format code is a "s" in
  which case the innermost level will be converted to a string.
  {pr}`1376`
- {{ Enhancement }} JavaScript `BigInt`s are converted into Python `int` and
  Python `int`s larger than 2^53 are converted into `BigInt`.
  {pr}`1407`
- {{ API }} Added `pyodide.isPyProxy` to test if an object is a `PyProxy`.
  {pr}`1456`
- {{ Enhancement }} `PyProxy` and `PyBuffer` objects are now garbage collected
  if the browser supports `FinalizationRegistry`.
  {pr}`1306`
- {{ Enhancement }} Automatic conversion of JavaScript functions to CPython
  calling conventions.
  {pr}`1051`, {pr}`1080`
- {{ Enhancement }} Automatic detection of fatal errors. In this case Pyodide
  will produce both a JavaScript and a Python stack trace with explicit
  instruction to open a bug report.
  pr`{1151}`, pr`{1390}`, pr`{1478}`.
- {{ Enhancement }} Systematic memory leak detection in the test suite and a
  large number of fixed to memory leaks.
  pr`{1340}`
- {{ Fix }} getattr and dir on JsProxy now report consistent results and include all
  names defined on the Python dictionary backing JsProxy.
  {pr}`1017`
- {{ Fix }} `JsProxy.__bool__` now produces more consistent results: both
  `bool(window)` and `bool(zero-arg-callback)` were `False` but now are `True`.
  Conversely, `bool(empty_js_set)` and `bool(empty_js_map)` were `True` but now
  are `False`.
  {pr}`1061`
- {{ Fix }} When calling a JavaScript function from Python without keyword
  arguments, Pyodide no longer passes a `PyProxy`-wrapped `NULL` pointer as the
  last argument. {pr}`1033`
- {{ Fix }} JsBoundMethod is now a subclass of JsProxy, which fixes nested
  attribute access and various other strange bugs.
  {pr}`1124`
- {{ Fix }} JavaScript functions imported like `from js import fetch` no longer
  trigger "invalid invocation" errors (issue {issue}`461`) and
  `js.fetch("some_url")` also works now (issue {issue}`768`).
  {pr}`1126`
- {{ Fix }} JavaScript bound method calls now work correctly with keyword arguments.
  {pr}`1138`
- {{ Fix }} JavaScript constructor calls now work correctly with keyword
  arguments.
  {pr}`1433`

### pyodide-py package

- {{ Feature }} Added a Python event loop to support asyncio by scheduling
  coroutines to run as jobs on the browser event loop. This event loop is
  available by default and automatically enabled by any relevant asyncio API,
  so for instance `asyncio.ensure_future` works without any configuration.
  {pr}`1158`
- {{ API }} Removed `as_nested_list` API in favor of `JsProxy.to_py`.
  {pr}`1345`

### pyodide-js

- {{ API }} Removed iodide-specific code in `pyodide.js`. This breaks compatibility with
  iodide.
  {pr}`878`, {pr}`981`
- {{ API }} Removed the `pyodide.autocomplete` API, use Jedi directly instead.
  {pr}`1066`
- {{ API }} Removed `pyodide.repr` API.
  {pr}`1067`
- {{ Fix }} If `messageCallback` and `errorCallback` are supplied to
  `pyodide.loadPackage`, `pyodide.runPythonAsync` and
  `pyodide.loadPackagesFromImport`, then the messages are no longer
  automatically logged to the console.
- {{ Feature }} `runPythonAsync` now runs the code with `eval_code_async`. In
  particular, it is possible to use top-level await inside of `runPythonAsync`.
- `eval_code` now accepts separate `globals` and `locals` parameters.
  {pr}`1083`
- Added the `pyodide.setInterruptBuffer` API. This can be used to set a
  `SharedArrayBuffer` to be the keyboard interrupt buffer. If Pyodide is running
  on a webworker, the main thread can signal to the webworker that it should
  raise a `KeyboardInterrupt` by writing to the interrupt buffer.
  {pr}`1148` and {pr}`1173`
- Changed the loading method: added an async function `loadPyodide` to load
  Pyodide to use instead of `languagePluginURL` and `languagePluginLoader`. The
  change is currently backwards compatible, but the old approach is deprecated.
  {pr}`1363`
- `runPythonAsync` now accepts `globals` parameter.
  {pr}`1914`

### micropip

- {{ Feature }} `micropip` now supports installing wheels from relative URLs.
  {pr}`872`
- {{ API }} `micropip.install` now returns a Python `Future` instead of a JavaScript `Promise`.
  {pr}`1324`
- {{ Fix }} `micropip.install` now interacts correctly with
  {js:func}`pyodide.loadPackage`.
  {pr}`1457`
- {{ Fix }} `micropip.install` now handles version constraints correctly
  even if there is a version of the package available from the Pyodide `indexURL`.

### Build system

- {{ Enhancement }} Updated to latest emscripten 2.0.13 with the upstream LLVM backend
  {pr}`1102`
- {{ API }} Use upstream `file_packager.py`, and stop checking package abi versions.
  The `PYODIDE_PACKAGE_ABI` environment variable is no longer used, but is
  still set as some packages use it to detect whether it is being built for
  Pyodide. This usage is deprecated, and a new environment variable `PYODIDE`
  is introduced for this purpose.

  As part of the change, Module.checkABI is no longer present.
  {pr}`991`

- uglifyjs and lessc no longer need to be installed in the system during build
  {pr}`878`.
- {{ Enhancement }} Reduce the size of the core Pyodide package
  {pr}`987`.
- {{ Enhancement }} Optionally to disable docker port binding
  {pr}`1423`.
- {{ Enhancement }} Run arbitrary command in docker
  {pr}`1424`
- Docker images for Pyodide are now accessible at
  [pyodide/pyodide-env](https://hub.docker.com/repository/docker/pyodide/pyodide-env)
  and
  [pyodide/pyodide](https://hub.docker.com/repository/docker/pyodide/pyodide).
- {{ Enhancement }} Option to run docker in non-interactive mode
  {pr}`1641`

### REPL

- {{ Fix }} In console.html: sync behavior, full stdout/stderr support, clean namespace,
  bigger font, correct result representation, clean traceback
  {pr}`1125` and {pr}`1141`
- {{ Fix }} Switched from ̀Jedi to rlcompleter for completion in
  `pyodide.console.InteractiveConsole` and so in `console.html`. This fixes
  some completion issues (see {issue}`821` and {issue}`1160`)
- {{ Enhancement }} Support top-level await in the console
  {pr}`1459`

### Packages

- six, jedi and parso are no longer vendored in the main Pyodide package, and
  need to be loaded explicitly
  {pr}`1010`, {pr}`987`.
- Updated packages {pr}`1021`, {pr}`1338`, {pr}`1460`.
- Added Plotly version 4.14.3 and retrying dependency
  {pr}`1419`

### List of contributors

(in alphabetic order)

Aditya Shankar, casatir, Dexter Chua, dmondev, Frederik Braun, Hood Chatham,
Jan Max Meyer, Jeremy Tuloup, joemarshall, leafjolt, Michael Greminger,
Mireille Raad, Ondřej Staněk, Paul m. p. P, rdb, Roman Yurchak, Rudolfs

## Version 0.16.1

_December 25, 2020_

Note: due to a CI deployment issue the 0.16.0 release was skipped and replaced
by 0.16.1 with identical contents.

- Pyodide files are distributed by [JsDelivr](https://www.jsdelivr.com/),
  `https://cdn.jsdelivr.net/pyodide/v0.16.1/full/pyodide.js`
  The previous CDN `pyodide-cdn2.iodide.io` still works and there
  are no plans for deprecating it. However please use
  JsDelivr as a more sustainable solution, including for earlier Pyodide
  versions.

### Python and the standard library

- Pyodide includes CPython 3.8.2
  {pr}`712`
- ENH Patches for the threading module were removed in all packages. Importing
  the module, and a subset of functionality (e.g. locks) works, while starting
  a new thread will produce an exception, as expected.
  {pr}`796`.
  See {issue}`237` for the current status of the threading support.
- ENH The multiprocessing module is now included, and will not fail at import,
  thus avoiding the necessity to patch included packages. Starting a new
  process will produce an exception due to the limitation of the WebAssembly VM
  with the following message: `Resource temporarily unavailable`
  {pr}`796`.

### Python / JS type conversions

- FIX Only call `Py_INCREF()` once when proxied by PyProxy
  {pr}`708`
- JavaScript exceptions can now be raised and caught in Python. They are
  wrapped in pyodide.JsException.
  {pr}`891`

### pyodide-py package and micropip

- The `pyodide.py` file was transformed to a pyodide-py package. The imports
  remain the same so this change is transparent to the users
  {pr}`909`.
- FIX Get last version from PyPI when installing a module via micropip
  {pr}`846`.
- Suppress REPL results returned by `pyodide.eval_code` by adding a semicolon
  {pr}`876`.
- Enable monkey patching of `eval_code` and `find_imports` to customize
  behavior of `runPython` and `runPythonAsync`
  {pr}`941`.

### Build system

- Updated docker image to Debian buster, resulting in smaller images.
  {pr}`815`
- Pre-built docker images are now available as
  [`iodide-project/pyodide`](https://hub.docker.com/r/iodide/pyodide)
  {pr}`787`
- Host Python is no longer compiled, reducing compilation time. This also
  implies that Python 3.8 is now required to build Pyodide. It can for instance
  be installed with conda.
  {pr}`830`
- FIX Infer package tarball directory from source URL
  {pr}`687`
- Updated to emscripten 1.38.44 and binaryen v86 (see related
  [commits](https://github.com/pyodide/pyodide/search?q=emscripten&type=commits))
- Updated default `--ldflags` argument to `pyodide_build` scripts to equal what
  Pyodide actually uses.
  {pr}`817`
- Replace C lz4 implementation with the (upstream) JavaScript implementation.
  {pr}`851`
- Pyodide deployment URL can now be specified with the `PYODIDE_BASE_URL`
  environment variable during build. The `pyodide_dev.js` is no longer
  distributed. To get an equivalent behavior with `pyodide.js`, set
  ```javascript
  window.languagePluginUrl = "./";
  ```
  before loading it.
  {pr}`855`
- Build runtime C libraries (e.g. libxml) via package build system with correct
  dependency resolution
  {pr}`927`
- Pyodide can now be built in a conda virtual environment
  {pr}`835`

### Other improvements

- Modify MEMFS timestamp handling to support better caching. This in
  particular allows to import newly created Python modules without invalidating
  import caches {pr}`893`

### Packages

- New packages: freesasa, lxml, python-sat, traits, astropy, pillow,
  scikit-image, imageio, numcodecs, msgpack, asciitree, zarr

  Note that due to the large size and the experimental state of the scipy
  package, packages that depend on scipy (including scikit-image, scikit-learn)
  will take longer to load, use a lot of memory and may experience failures.

- Updated packages: numpy 1.15.4, pandas 1.0.5, matplotlib 3.3.3 among others.
- New package
  [pyodide-interrupt](https://pypi.org/project/pyodide-interrupts/), useful for
  handling interrupts in Pyodide (see project description for details).

### Backward incompatible changes

- Dropped support for loading .wasm files with incorrect MIME type, following
  {pr}`851`

### List of contributors

abolger, Aditya Shankar, Akshay Philar, Alexey Ignatiev, Aray Karjauv, casatir,
chigozienri, Christian glacet, Dexter Chua, Frithjof, Hood Chatham, Jan Max
Meyer, Jay Harris, jcaesar, Joseph D. Long, Matthew Turk, Michael Greminger,
Michael Panchenko, mojighahar, Nicolas Ollinger, Ram Rachum, Roman Yurchak,
Sergio, Seungmin Kim, Shyam Saladi, smkm, Wei Ouyang

## Version 0.15.0

_May 19, 2020_

- Upgrades Pyodide to CPython 3.7.4.
- micropip no longer uses a CORS proxy to install pure Python packages from
  PyPI. Packages are now installed from PyPI directly.
- micropip can now be used from web workers.
- Adds support for installing pure Python wheels from arbitrary URLs with
  micropip.
- The CDN URL for Pyodide changed to
  https://pyodide-cdn2.iodide.io/v0.15.0/full/pyodide.js
  It now supports versioning and should provide faster downloads.
  The latest release can be accessed via
  https://pyodide-cdn2.iodide.io/latest/full/
- Adds `messageCallback` and `errorCallback` to
  `pyodide.loadPackage`.
- Reduces the initial memory footprint (`TOTAL_MEMORY`) from 1 GiB to 5 MiB.
  More memory will be allocated as needed.
- When building from source, only a subset of packages can be built by setting
  the `PYODIDE_PACKAGES` environment variable.
- New packages: future, autograd

## Version 0.14.3

_Dec 11, 2019_

- Convert JavaScript numbers containing integers, e.g. `3.0`, to a real Python
  long (e.g. `3`).
- Adds `__bool__` method to for `JsProxy` objects.
- Adds a JavaScript-side auto completion function for Iodide that uses jedi.
- New packages: nltk, jeudi, statsmodels, regex, cytoolz, xlrd, uncertainties

## Version 0.14.0

_Aug 14, 2019_

- The built-in `sqlite` and `bz2` modules of Python are now enabled.
- Adds support for auto-completion based on jedi when used in iodide

## Version 0.13.0

_May 31, 2019_

- Tagged versions of Pyodide are now deployed to Netlify.

## Version 0.12.0

_May 3, 2019_

**User improvements:**

- Packages with pure Python wheels can now be loaded directly from PyPI. See
  `micropip` for more information.

- Thanks to PEP 562, you can now `import js` from Python and use it to access
  anything in the global JavaScript namespace.

- Passing a Python object to JavaScript always creates the same object in
  JavaScript. This makes APIs like `removeEventListener` usable.

- Calling `dir()` in Python on a JavaScript proxy now works.

- Passing an `ArrayBuffer` from JavaScript to Python now correctly creates a
  `memoryview` object.

- Pyodide now works on Safari.

## Version 0.11.0

_Apr 12, 2019_

**User improvements:**

- Support for built-in modules:
  - `sqlite`, `crypt`

- New packages: `mne`

**Developer improvements:**

- The `mkpkg` command will now select an appropriate archive to use, rather
  than just using the first.

- The included version of emscripten has been upgraded to 1.38.30 (plus a
  bugfix).

- New packages: `jinja2`, `MarkupSafe`

## Version 0.10.0

_Mar 21, 2019_

**User improvements:**

- New packages: `html5lib`, `pygments`, `beautifulsoup4`, `soupsieve`,
  `docutils`, `bleach`, `mne`

**Developer improvements:**

- `console.html` provides a simple text-only interactive console to test local
  changes to Pyodide. The existing notebooks based on legacy versions of Iodide
  have been removed.

- The `run_docker` script can now be configured with environment variables.

```{eval-rst}
.. toctree::
   :hidden:

   deprecation-timeline.md
```
