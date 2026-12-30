#include "hiwire/hiwire.h"
#include "error_handling.h"
#include <emscripten.h>

// clang-format off
EM_JS_MACROS(void, hiwire_invalid_ref_js, (int type, JsRef ref), {
  API.fail_test = true;
  if (type === HIWIRE_FAIL_GET && !ref) {
    // hiwire_get on NULL.
    // This might have happened because the error indicator is set. Let's
    // check.
    if (_PyErr_Occurred()) {
      // This will lead to a more helpful error message.
      const e = _wrap_exception();
      console.error(
        "Pyodide internal error: Argument to hiwire_get is falsy. This was " +
        "probably because the Python error indicator was set when get_value was " +
        "called. The Python error that caused this was:",
        e
      );
      throw e;
    } else {
      const msg = (
          "Pyodide internal error: Argument to hiwire_get is falsy (but error " +
          "indicator is not set)."
      );
      console.error(msg);
      throw new Error(msg);
    }
  }
  const typestr = {
    [HIWIRE_FAIL_GET]: "get",
    [HIWIRE_FAIL_INCREF]: "incref",
    [HIWIRE_FAIL_DECREF]: "decref",
  }[type];
  const msg = (
    `hiwire_${typestr} on invalid reference ${ref}. This is most likely due ` +
    "to use after free. It may also be due to memory corruption."
  );
  console.error(msg);
  throw new Error(msg);
});
// clang-format on

// Called by libhiwire if an invalid ID is dereferenced.
void
hiwire_invalid_ref(int type, JsRef ref)
{
  hiwire_invalid_ref_js(type, ref);
}

#ifdef __EMSCRIPTEN_SHARED_MEMORY__
#include <emscripten/proxying.h>
#include <emscripten/threading.h>

// hiwire keeps the JS values in a WebAssembly.Table. Every thread has its own
// instance of the table and only the main thread's instance has the values, so
// these functions trap on other threads. In pthreads builds, the linker sends
// calls from other objects to the wrappers below (-Wl,--wrap).

JsVal
__real_hiwire_get(JsRef ref);
JsVal
__real_hiwire_pop(JsRef ref);
void
__real_hiwire_decref(JsRef ref);

static void
decref_on_main_thread(void* ref)
{
  __real_hiwire_decref((JsRef)ref);
}

// Other threads get a null value. The EM_JS function that receives it sets a
// Python exception, see EM_JS_MAIN_THREAD_ONLY.
JsVal
__wrap_hiwire_get(JsRef ref)
{
  if (!emscripten_is_main_runtime_thread()) {
    return __builtin_wasm_ref_null_extern();
  }
  return __real_hiwire_get(ref);
}

// A thread can drop the last reference to a JsProxy. The main thread has to
// remove the value from its table.
void
__wrap_hiwire_decref(JsRef ref)
{
  if (!emscripten_is_main_runtime_thread()) {
    emscripten_proxy_async(emscripten_proxy_get_system_queue(),
                           emscripten_main_runtime_thread_id(),
                           decref_on_main_thread,
                           (void*)ref);
    return;
  }
  __real_hiwire_decref(ref);
}

JsVal
__wrap_hiwire_pop(JsRef ref)
{
  if (!emscripten_is_main_runtime_thread()) {
    __wrap_hiwire_decref(ref);
    return __builtin_wasm_ref_null_extern();
  }
  return __real_hiwire_pop(ref);
}
#endif
