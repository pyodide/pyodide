#ifndef ERROR_HANDLING_H
#define ERROR_HANDLING_H
// clang-format off
#include "Python.h"
// clang-format on
#include "jslib.h"
#include <emscripten.h>
#define likely(x) __builtin_expect((x), 1)
#define unlikely(x) __builtin_expect((x), 0)

int
error_handling_init(PyObject* core_module);

extern PyObject* internal_error;

// If we are in the test suite, ensure that the current test fails.
void
fail_test();

/**
 * Raised when conversion between JavaScript and Python fails.
 */
extern PyObject* conversion_error;

/**
 * Wrap the current Python exception in a JavaScript Error and return the
 * result. Usually we use pythonexc2js instead, but for futures and for some
 * internal error messages it's useful to have this separate.
 */
JsVal
wrap_exception();

/**
 * Convert the active Python exception into a JavaScript Error object, print
 * an appropriate message to the console and throw the error.
 */
void _Py_NO_RETURN
pythonexc2js();

// Used by LOG_EM_JS_ERROR (behind DEBUG_F flag)
void
console_error(char* msg);

// Right now this is dead code (probably), please don't remove it.
// Intended for debugging purposes.
void
console_error_obj(JsVal obj);

/**
 * EM_JS Wrappers
 * Wrap EM_JS so that it produces functions that follow the Python return
 * conventions. We catch javascript errors and proxy them and use
 * `PyErr_SetObject` to hand them off to python. We need two variants, one
 * for functions that return pointers / references (return 0)
 * the other for functions that return numbers (return -1).
 *
 * WARNING: These wrappers around EM_JS cause macros in body to be expanded,
 * where this would be prevented by the ordinary EM_JS macro.
 * This causes trouble with true and false.
 * In types.h we provide nonstandard definitions:
 * false ==> (!!0)
 * true ==> (!!1)
 * These work as expected in both C and javascript.
 *
 * Note: this change in expansion behavior is unavoidable unless we copy the
 * definition of macro EM_JS into our code due to limitations of the C macro
 * engine. It is useful to be able to use macros in the EM_JS, but it might lead
 * to some unpleasant surprises down the road...
 */

// clang-format off
#ifdef DEBUG_F
// Yes, the "do {} while(0)" trick solves the same problem in the same way in
// javascript!
#define LOG_EM_JS_ERROR(__funcname__, err)                                              \
  do {                                                                                  \
    console.error(                                                                      \
      `EM_JS raised exception on line __LINE__ in func __funcname__ in file __FILE__`); \
    console.error("Error was:", err);                                                   \
  } while (0)
#else
#define LOG_EM_JS_ERROR(__funcname__, err)
#endif

#ifdef DEBUG_F
#define IF_DEBUG(arg) arg
#else
#define IF_DEBUG(arg)
#endif

// The JS side of the FFI (hiwire, API, ...) only exists on the main thread. In
// a pthreads build, fail with a Python exception on other threads.
#ifdef __EMSCRIPTEN_SHARED_MEMORY__
#define EM_JS_MAIN_THREAD_ONLY(sentinel)                                       \
  if (ENVIRONMENT_IS_PTHREAD) {                                                \
    _set_wrong_thread_error();                                                 \
    return sentinel;                                                           \
  }
#define EM_JS_MAIN_THREAD_ONLY_NOERR(sentinel)                                 \
  if (ENVIRONMENT_IS_PTHREAD) {                                                \
    return sentinel;                                                           \
  }
#else
#define EM_JS_MAIN_THREAD_ONLY(sentinel)
#define EM_JS_MAIN_THREAD_ONLY_NOERR(sentinel)
#endif

// Need an extra layer to expand LOG_EM_JS_ERROR.
#define EM_JS_MACROS(ret, func_name, args, body...)                            \
  EM_JS(ret, func_name, args, body)

#define EM_JS_UNCHECKED(ret, func_name, args, body...)                         \
  EM_JS(ret, func_name, args, body)

#define WARN_UNUSED __attribute__((warn_unused_result))

#define EM_JS_REF(ret, func_name, args, body...)                               \
  EM_JS_MACROS(ret WARN_UNUSED, func_name, args, {                             \
    EM_JS_MAIN_THREAD_ONLY(0)                                                  \
    try    /* intentionally no braces, body already has them */                \
      body /* <== body of func */                                              \
    catch (e) {                                                                \
        LOG_EM_JS_ERROR(func_name, e);                                         \
        Module.handle_js_error(e);                                             \
        return 0;                                                              \
    }                                                                          \
    errNoRet();                                                                \
  })

#define EM_JS_VAL(ret, func_name, args, body...)                               \
  EM_JS_MACROS(ret WARN_UNUSED, func_name, args, {                             \
    EM_JS_MAIN_THREAD_ONLY(_Jsv_GetError_import())                             \
    try    /* intentionally no braces, body already has them */                \
      body /* <== body of func */                                              \
    catch (e) {                                                                \
        LOG_EM_JS_ERROR(func_name, e);                                         \
        Module.handle_js_error(e);                                             \
        return Module.error;                                                           \
    }                                                                          \
    errNoRet();                                                                \
  })

#define EM_JS_NUM(ret, func_name, args, body...)                               \
  EM_JS_MACROS(ret WARN_UNUSED, func_name, args, {                             \
    EM_JS_MAIN_THREAD_ONLY(-1)                                                 \
    try    /* intentionally no braces, body already has them */                \
      body /* <== body of func */                                              \
    catch (e) {                                                                \
        LOG_EM_JS_ERROR(func_name, e);                                         \
        Module.handle_js_error(e);                                             \
        return -1;                                                             \
    }                                                                          \
    return 0;  /* some of these were void */                                   \
  })

// If there is a Js error, catch it and return false.
#define EM_JS_BOOL(ret, func_name, args, body...)                              \
  EM_JS_MACROS(ret WARN_UNUSED, func_name, args, {                             \
    EM_JS_MAIN_THREAD_ONLY_NOERR(false)                                        \
    try    /* intentionally no braces, body already has them */                \
      body /* <== body of func */                                              \
    catch (e) {                                                                \
        LOG_EM_JS_ERROR(func_name, e);                                         \
        return false;                                                          \
    }                                                                          \
  })

// clang-format on

/**
 * Failure Macros
 * These macros are intended to help make error handling as uniform and
 * unobtrusive as possible. The EM_JS wrappers above make it so that the
 * EM_JS calls behave just like Python API calls when it comes to errors
 * So these can be used equally well for both cases.
 *
 * These all return the error sentinel directly, so any function that uses them
 * must begin with a FAIL_RETURN_VALUE(sentinel) statement (which declares
 * `fail_return` and the `success` flag). Resource cleanup is handled by _Defer
 * blocks, which run on every return.
 *
 * We define a feature flag "DEBUG_F" that will use "console.error" to
 * report a message whenever these functions exit with error. This should
 * particularly help to track down problems when C code fails to handle
 * the error generated.
 *
 * FAIL() -- set success = false and return fail_return (also logs with
 *           console.error if DEBUG_F is enabled)
 * FAIL_IF_NULL(ref) -- FAIL() if ref == NULL
 * FAIL_IF_MINUS_ONE(num) -- FAIL() if num == -1
 * FAIL_IF_ERR_OCCURRED() -- FAIL() if PyErr_Occurred()
 */

/**
 * Failure apparatus.
 *
 * Error handling returns directly rather than jumping to a cleanup label. Use
 * `FAIL_RETURN_VALUE(val)` as the first statement of the function body (before
 * any DECLARE_PY_OBJECT / _Defer): it declares `fail_return` (the error
 * sentinel returned by FAIL) and a `success` flag (starts true, set false by
 * FAIL) that deferred cleanup blocks can branch on. Resource cleanup must be
 * handled by _Defer blocks, which run on every return (including the early
 * returns performed by FAIL).
 *
 * FAIL() -- set success = false and return the error sentinel `fail_return`.
 * FAIL_IF_NULL(ref) -- FAIL() if ref == NULL
 * FAIL_IF_MINUS_ONE(num) -- FAIL() if num == -1
 * FAIL_IF_NONZERO(num) -- FAIL() if num != 0
 * FAIL_IF_ERR_OCCURRED() -- FAIL() if PyErr_Occurred()
 * FAIL_IF_JS_ERROR(ref) -- FAIL() if the value is a JS error sentinel
 */
// Note: uses (!!1)/(!!0) rather than true/false because some files (e.g.
// jslib.c) intentionally #undef true/false to use them as JS identifiers.
#define FAIL_RETURN_VALUE(val)                                                 \
  __auto_type fail_return = (val);                                             \
  bool __attribute__((unused)) success = (!!1)

#ifdef DEBUG_F
#define FAIL()                                                                 \
  do {                                                                         \
    char* msg;                                                                 \
    asprintf(&msg,                                                             \
             "Raised exception on line %d in func %s, file %s\n",              \
             __LINE__,                                                         \
             __func__,                                                         \
             __FILE__);                                                        \
    console_error(msg);                                                        \
    free(msg);                                                                 \
    success = (!!0);                                                           \
    return fail_return;                                                        \
  } while (0)
#else
#define FAIL()                                                                 \
  do {                                                                         \
    success = (!!0);                                                           \
    return fail_return;                                                        \
  } while (0)
#endif

#define FAIL_IF_NULL(ref)                                                      \
  do {                                                                         \
    if (unlikely((ref) == NULL)) {                                             \
      FAIL();                                                                  \
    }                                                                          \
  } while (0)

#define FAIL_IF_JS_ERROR(ref)                                                  \
  do {                                                                         \
    if (unlikely(JsvError_Check(ref))) {                                       \
      FAIL();                                                                  \
    }                                                                          \
  } while (0)

#define FAIL_IF_MINUS_ONE(num)                                                 \
  do {                                                                         \
    if (unlikely((num) == -1)) {                                               \
      FAIL();                                                                  \
    }                                                                          \
  } while (0)

#define FAIL_IF_NONZERO(num)                                                   \
  do {                                                                         \
    if (unlikely((num) != 0)) {                                                \
      FAIL();                                                                  \
    }                                                                          \
  } while (0)

#define FAIL_IF_ERR_OCCURRED()                                                 \
  do {                                                                         \
    if (unlikely(PyErr_Occurred() != NULL)) {                                  \
      FAIL();                                                                  \
    }                                                                          \
  } while (0)

#define DECLARE_PY_OBJECT(x)                                                   \
  PyObject* x = NULL;                                                          \
  _Defer                                                                       \
  {                                                                            \
    Py_CLEAR(x);                                                               \
  }

// Register cleanup that only runs on the failure path (i.e. when FAIL() was
// hit and `success` is false). Place it after declaring the variables it
// references. Usage: ON_FAIL({ Py_CLEAR(result); });
#define ON_FAIL(...)                                                           \
  _Defer                                                                       \
  {                                                                            \
    if (!success) {                                                            \
      __VA_ARGS__                                                              \
    }                                                                          \
  }

#endif // ERROR_HANDLING_H
