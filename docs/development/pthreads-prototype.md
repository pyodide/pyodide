---
orphan: true
---

(pthreads-prototype)=

# Experimental pthreads build (prototype)

This branch has an opt-in build of Pyodide with CPython threads (pthreads). It
examines Emscripten's support for pthreads together with dynamic linking (see
issue [#237](https://github.com/pyodide/pyodide/issues/237)). It is a
prototype: the ABI is not stable and CI does not test it.

## Build

```sh
PYODIDE_PTHREADS=1 make all-but-packages
PYODIDE_PTHREADS=1 PYODIDE_PACKAGES="tag:pytest,tag:pyodide.test,!test-rust-abi,!test-rust-panic" make -C packages
```

All changes are behind `PYODIDE_PTHREADS`, so the default build does not
change. The flag does these things:

- It adds `-pthread` to `CFLAGS_BASE` and `LDFLAGS_BASE`. pyodide-build reads
  these variables, so package side modules need no other configuration.
- It passes `--enable-wasm-pthreads --with-pymalloc` to CPython's configure.
- It builds the `_interpreters`, `_interpchannels` and `_interpqueues` modules
  (`cpython/Setup.local.pthreads`).
- It builds sqlite threadsafe and adds `-pthread` to each vendored static
  library. wasm-ld refuses `--shared-memory` if an object does not have the
  atomics and bulk-memory features.
- It links the main module with
  `-sPTHREAD_POOL_SIZE=8 -sPTHREAD_POOL_SIZE_STRICT=0`.

Do not use `make all`. It builds `dist/snapshot.bin`, and memory snapshots do
not work with shared memory.

## Test

```sh
PYODIDE_PTHREADS=1 pytest src/tests/test_pthreads.py --runtime node
PYODIDE_PTHREADS=1 pytest src/tests/test_core_python.py --runtime node \
    -m long_running -k "thread or interp or concurrent_futures"

# Browser: SharedArrayBuffer needs cross-origin isolation.
python tools/serve_coi.py 8000 --directory dist
```

With `PYODIDE_PTHREADS=1`, `conftest.py` serves the COOP/COEP headers and does
not use memory snapshots.

## Results

Python 3.14.2, Emscripten 5.0.3, Node 24, December 2026.

| Check | Result |
| --- | --- |
| `src/tests/test_pthreads.py` (17 tests) | pass |
| Threads: start, join, locks, `queue`, `threading.local`, `ThreadPoolExecutor` | pass |
| C calls through the call trampoline in a thread | pass |
| JSPI stack switch through a trampolined C call (`run_sync` in a generator that `list.extend` consumes) | pass |
| Import (dlopen) of an extension module in a thread, and on the main thread while a thread runs | pass |
| FFI use in a thread | `RuntimeError`, no crash |
| Subinterpreters: `concurrent.interpreters`, `InterpreterPoolExecutor` | pass |
| CPython tests: `test_thread`, `test_threading`, `test_threading_local`, `test_threadedtempfile`, `test_thread_local_bytecode`, `test_importlib.test_threaded_import`, `test_queue`, `test_sched`, `test_concurrent_futures.*`, `test__interpreters`, `test__interpchannels`, `test_crossinterp`, `test_interpreters.test_lifecycle`, `test_interpreters.test_stress` | pass (21 modules) |
| Headless Chrome 159, cross-origin isolated: threads, trampolined calls, FFI guard, `InterpreterPoolExecutor` | pass |

Expected failures in the CPython tests (see `src/tests/python_tests.yaml`):

- Tests that block on a read from `os.pipe()`. The read does not block on
  Emscripten.
- `test_interpreters.test_api`, `test_channels` and `test_queues`. The test
  helper of Python 3.14 expects `EBADF == 9`. It is 8 on Emscripten.
- `test_threadsignals` and one `test_threading` test. There is no
  `signal.alarm` and no signal that interrupts `sleep()`.

The other tests in `src/tests` pass in Node, except the tests that assume a
build with no threads. The numpy checks of the first prototype (dlopen in a
thread, matmul on 12 threads) were not done again. The TLS tests in `test_python_socket.py` need
the `ssl` package, which was not built.

## Python code on more than one core

Threads share one GIL, so they do not run Python code in parallel. Each
subinterpreter has its own GIL. `InterpreterPoolExecutor` thus runs pure
Python code on more than one core in a build with the GIL.

Time for 4 calls of a pure Python loop (2 million iterations each), Node 24:

| | Python 3.14.2 | Python 3.15.2 |
| --- | --- | --- |
| 1 call on the main thread | 0.16 s | 0.14 s |
| `ThreadPoolExecutor(4)`, 4 calls | 0.67 s | 0.64 s |
| `InterpreterPoolExecutor(4)`, 4 calls | 0.17 s | 0.16 s |

The same check in headless Chrome 159 gives 0.59 s for threads and 0.13 s for
interpreters with Python 3.14.2 (0.54 s and 0.15 s with Python 3.15.2).

The allocator is important here. The default Pyodide build uses
`--without-pymalloc`, so all object allocations go to the system malloc, which
has one global lock in a pthreads build. With that allocator, the 4
interpreters need 2.7 s (4 times slower than 1 core). pymalloc keeps its state
in each interpreter and needs no lock. CPython's mimalloc
(`PYTHONMALLOC=mimalloc`) gives the same speed, but `test_threading` then hangs
in the pytest driver on Python 3.14, so the build uses pymalloc.

The FFI modules (`_pyodide_core`, `js`, `pyodide_js`) use single-phase
initialization, so only the main interpreter can import them.

## Rules for code that uses threads

- Only the main thread can use JavaScript objects. On other threads, FFI calls
  raise `RuntimeError`.
- The pool has 8 threads. A thread past the pool starts only when the main
  thread goes back to the event loop.
- Emscripten sends `poll()`, `select()` and other blocking system calls from a
  thread to the main thread as asynchronous work. They complete only when the
  main thread goes back to the event loop. If the main thread waits for that
  thread (`join()`, `future.result()`), the two threads deadlock. `poll()`
  with no file descriptors and no timeout is the exception: it does not go to
  the main thread, because the `selectors` module calls it at import.
- In a browser, do not block the main thread for long.

## Problems found and their fixes

1. **CPython's wasm-gc call trampoline does not work with pthreads**
   (`cpython/patches/0013-Make-the-wasm-gc-call-trampoline-work-with-pthreads.patch`).
   Python 3.15.2 has the same code, so the patch is necessary there too. It is
   a candidate for upstream CPython. There are two problems:
   - The trampoline module imports `env.memory` as a memory that is not
     shared, so its instantiation fails in a shared-memory build.
   - The trampoline is put in the function table with `addFunction` on the
     main thread and its index is kept in `_PyRuntime`. Each pthread has its
     own `WebAssembly.Table`, and Emscripten copies only the entries of
     dynamic libraries to the other tables. The first C call on a new thread
     then fails with "table index is out of bounds". The main thread reports
     only `Error: unwind`.

   The fix: in a shared-memory build, `_PyRuntime` holds the table index of a
   C function of the main module. This index is the same on all threads. The
   first call on each thread instantiates the trampoline module and puts it
   in that table slot of the thread. The trampoline module is compiled with
   shared memory.

   The first prototype used the JS trampoline when the memory was shared.
   That made each trampolined call go from wasm to JS and back, and JSPI
   cannot switch stacks through JS frames. For 900 000 trampolined calls
   (`str.upper`, `list.copy`, `abs`) the time went from 63 ms to 38 ms, on the
   main thread and on a spawned thread.

2. **hiwire is per thread.** hiwire keeps JS values in an `externref` table,
   and each thread has its own table. A `hiwire_get` on a spawned thread
   trapped, and the main thread then failed with `Error: unwind`. Now the
   `EM_JS_*` wrappers in `error_handling.h` and linker-wrapped `hiwire_get`,
   `hiwire_pop` and `hiwire_decref` set a `RuntimeError` on other threads. A
   decref from another thread (a `JsProxy` that a thread releases) goes to the
   main thread as an asynchronous call. The `Jsv*` sentinels in
   `libjsverror.js` now work on pthreads, because C code must be able to
   recognize the error value there.

3. **`TextDecoder.decode()` refuses a view of shared memory in browsers.** The
   ASCII fast path of `python2js` used it, so each conversion of a string of
   64 or more characters failed in Chrome (Node accepts shared views). In
   pthreads builds the fast path decodes a copy.

4. **One global malloc lock.** See "Python code on more than one core".

5. **`poll()` from a thread while the main thread waits.** See "Rules for
   code that uses threads".

6. **`loadPyodide({ maxMemoryBytes })` made a memory that is not shared.** The
   JS bundle now has a `SHARED_MEMORY` build constant.

7. **Pyodide's injected JS runs in each pthread worker.** The tail of
   `pyodide_pre.gen.dat` (`pre.js`, `stack_switching.out.js`,
   `pyodide_js_init()`) runs when the module is evaluated. That includes
   pthread workers, where `Module.API` does not exist. The recipe defines
   `IS_PYODIDE_PTHREAD` and does not call `pyodide_js_init()` on workers.

8. **`JSEvents` needs native code from `libhtml5` with pthreads**
   (`_emscripten_run_callback_on_thread`). `AUTO_NATIVE_LIBRARIES=0` keeps it
   out of the link, and `-lhtml5` with `MAIN_MODULE=1` adds unwanted
   dependencies. The Makefile compiles only `system/lib/html5/callback.c`.

9. **`embuilder build libgl --pthreads` is gone** in Emscripten 5. The
   multithreaded variant is the target `libGL-mt-getprocaddr`.

10. **Memory snapshots do not work with shared memory.** The snapshot code
   copies `Module.HEAP8`. The conftest does not use snapshots with
   `PYODIDE_PTHREADS=1`.

## Python 3.15 and Emscripten 6.0.5

The local branch `pthreads-prototype-315` has the same changes on top of
`abi_2026_5` (Python 3.15.2, Emscripten 6.0.5). All checks above pass there
(17 tests, 24 CPython test modules, headless Chrome). Differences:

- Emscripten 6.0.5 needs one more patch
  (`emsdk/patches/0009-Do-not-export-HEAP-views-at-module-scope.patch`). With
  `EXPORT_ALL`, the generated JS has `Module['HEAP8'] = HEAP8;` at module
  scope. With pthreads and memory growth this reads the memory before a worker
  has it, so all workers fail at startup.
- `poll()` with a zero timeout from a thread completes while the main thread
  waits. `select()` does not.
- Emscripten 6.0.5 supports OpenMP, but only with pthreads.

Python 3.15 did not remove a need for one of the fixes above. Subinterpreters
(PEP 734) are in Python 3.14 too.

### Free-threaded build

CPython 3.15.2 with `--enable-wasm-pthreads --disable-gil` builds for
Emscripten with only the trampoline patch (not a Pyodide build; run with
Node). A pure Python loop on N threads gives a throughput of 2.1x with 2
threads, 3.3x with 4 and 4.8x with 8. `test_thread` passes. `test_threading`
stops with a wasm trap in `_PyMem_MiMalloc` ("operation does not support
unaligned accesses") in `SubinterpThreadingTests.test_threads_join`.

A free-threaded Pyodide needs more than this: a second ABI (`cp315t`) for all
packages, and FFI code (hiwire, proxies, the JS side) that does not rely on
the GIL.

## Upstream issues

- [emscripten#26913](https://github.com/emscripten-core/emscripten/issues/26913)
  (`_emscripten_dlsync_threads` deadlock, a regression in 5.0.7): not seen
  with 5.0.3 or 6.0.5. The dlopen tests in `test_pthreads.py` are the check.
- [emscripten#26227](https://github.com/emscripten-core/emscripten/issues/26227)
  (deadlock when a library is opened again): not seen.

## Known gaps

- **FFI from threads.** The FFI is safe now, but it works only on the main
  thread. A design that sends FFI calls to the main thread is the largest
  open item.
- **Shared memory and browser APIs.** Some browser APIs refuse views of
  shared memory. Only the string conversion is fixed. Buffers that go to JS
  as views of the wasm memory can have the same problem.
- **ABI.** `-pthread` changes the ABI, so all package wheels must be built
  again. A release needs a second ABI tag and build matrix.
- **Deployment.** Cross-origin isolation (COOP/COEP) is necessary. Hosts
  without these headers and CDN loads without CORP/CORS do not work.
- **`node -e`.** Node started with `--input-type=module -e` cannot start the
  pthread workers, because they inherit `--input-type`. Run a file.
- **mimalloc.** CPython's mimalloc is not reliable on Emscripten (see above).
  The free-threaded build needs it.
- `PYODIDE_SYMBOLS=1` with pthreads did not boot in the first prototype (not
  checked again). Use `EXTRA_LDFLAGS=-g2`.
- Not examined: memory growth while a worker holds a view, Firefox, Safari,
  file system access from threads under load.
