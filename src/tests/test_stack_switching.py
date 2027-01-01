import pytest
from pytest_pyodide import run_in_pyodide

from conftest import requires_jspi

STACK_CHECK_JS = """
return pyodide._module.stackSave();
"""

STACK_CHECK_AFTER_JS = """
let lastStack = Infinity;
let curStack = pyodide._module.stackSave();
pyodide.runPython("def nothing(): pass");
// Reset stack address
await pyodide.globals.nothing.callPromising();
return pyodide._module.stackSave();
"""


@pytest.fixture(autouse=True)
def assert_no_stack_leak(request):
    selenium = (
        request.getfixturevalue("selenium")
        if "selenium" in request.fixturenames
        else None
    )
    if selenium is None:
        yield
        return
    if selenium.browser == "safari":
        yield
        return
    before = selenium.run_js(STACK_CHECK_JS)
    yield
    after = selenium.run_js(STACK_CHECK_AFTER_JS)
    assert before == after, (
        f"stack pointer leak: before={before} after={after} diff={before - after} bytes"
    )


@requires_jspi
@run_in_pyodide
def test_syncify_awaitable_types_accept(selenium):
    from asyncio import create_task, gather, sleep

    from js import sleep as js_sleep
    from pyodide.code import run_js
    from pyodide.ffi import run_sync

    async def test():
        await sleep(0.1)
        return 7

    assert run_sync(test()) == 7
    assert run_sync(create_task(test())) == 7
    run_sync(sleep(0.1))
    run_sync(js_sleep(100))
    res = run_sync(gather(test(), sleep(0.1), js_sleep(100), js_sleep(100)))
    assert list(res) == [7, None, None, None]
    p = run_js("[sleep(100)]")[0]
    run_sync(p)


@requires_jspi
@run_in_pyodide
def test_syncify_awaitable_type_errors(selenium):
    import pytest

    from pyodide.ffi import run_sync

    with pytest.raises(TypeError):
        run_sync(1)  # pyrefly: ignore[bad-argument-type]
    with pytest.raises(TypeError):
        run_sync(None)  # pyrefly: ignore[bad-argument-type]
    with pytest.raises(TypeError):
        run_sync([1, 2, 3])  # pyrefly: ignore[bad-argument-type]
    with pytest.raises(TypeError):
        run_sync(iter([1, 2, 3]))  # pyrefly: ignore[bad-argument-type]

    def f():
        yield 1
        yield 2
        yield 3

    with pytest.raises(TypeError):
        run_sync(f())


@pytest.mark.xfail_browsers(node="Scopes don't work as needed")
def test_syncify_not_supported(selenium_standalone_noload):
    selenium = selenium_standalone_noload
    selenium.run_js(
        """
        // Ensure that it's not supported by deleting WebAssembly.Suspender.
        // Do it from a page script: Firefox runs WebDriver scripts in a
        // sandbox with its own copy of the JS builtins.
        const script = document.createElement("script");
        script.textContent =
          "delete WebAssembly.Suspender; delete WebAssembly.Suspending;";
        document.head.appendChild(script);
        let pyodide = await loadPyodide({});
        await assertThrowsAsync(
          async () => await pyodide._api.pyodide_code.eval_code.callPromising("1+1"),
          "Error",
          "WebAssembly stack switching not supported in this JavaScript runtime"
        );
        await assertThrows(
          () => pyodide.runPython(`
            from pyodide.ffi import run_sync
            run_sync(1)
          `),
          "PythonError",
          "RuntimeError: WebAssembly stack switching not supported in this JavaScript runtime"
        );
        """
    )


@requires_jspi
@run_in_pyodide
def test_syncify1(selenium):
    from pyodide.code import run_js
    from pyodide.ffi import run_sync

    test = run_js(
        """
        (async function test() {
            await sleep(1000);
            return 7;
        })
        """
    )
    assert run_sync(test()) == 7


@requires_jspi
@run_in_pyodide(packages=["pytest"])
def test_syncify2(selenium):
    import importlib.metadata

    import pytest

    from pyodide.ffi import run_sync
    from pyodide_js import loadPackage

    with pytest.raises(ModuleNotFoundError):
        importlib.metadata.version("micropip")

    run_sync(loadPackage("micropip"))

    assert importlib.metadata.version("micropip")


@requires_jspi
@run_in_pyodide(packages=["pytest"])
def test_syncify_error(selenium):
    import pytest

    from pyodide.code import run_js
    from pyodide.ffi import JsException, run_sync

    asyncThrow = run_js(
        """
        (async function asyncThrow(){
            throw new Error("hi");
        })
        """
    )

    with pytest.raises(JsException, match="hi"):
        run_sync(asyncThrow())


@requires_jspi
def test_syncify_concurrent_rejections(selenium):
    res = selenium.run_js(
        """
        const ns = pyodide.toPy({});
        pyodide.runPython(`
            import asyncio
            from pyodide.ffi import run_sync

            class SyncFuture(asyncio.Future):
                def __init__(self):
                    super().__init__()
                    self._cbs = []
                def add_done_callback(self, fn, *, context=None):
                    self._cbs.append(fn)
                def set_exception(self, exc):
                    super().set_exception(exc)
                    for fn in self._cbs:
                        fn(self)

            f1, f2 = SyncFuture(), SyncFuture()
            def wait(f):
                try:
                    run_sync(f)
                except Exception as e:
                    return f"{type(e).__name__}: {e}"
            def reject_both():
                f1.set_exception(ValueError("err1"))
                f2.set_exception(TypeError("err2"))
            def ready():
                return len(f1._cbs) == 1 and len(f2._cbs) == 1
        `, { globals: ns });
        const [wait, f1, f2, rejectBoth, ready] = [
            "wait",
            "f1",
            "f2",
            "reject_both",
            "ready",
        ].map((k) => ns.get(k));
        try {
            const t1 = wait.callPromising(f1);
            const t2 = wait.callPromising(f2);
            while (!ready()) {
                await new Promise((r) => setTimeout(r, 0));
            }
            rejectBoth();
            return await Promise.all([t1, t2]);
        } finally {
            for (const p of [wait, f1, f2, rejectBoth, ready, ns]) {
                p.destroy();
            }
        }
        """
    )
    assert "ValueError: err1" in res[0] and "RuntimeError" not in res[0]
    assert "TypeError: err2" in res[1] and "RuntimeError" not in res[1]


@requires_jspi
def test_syncify_falsy_rejections(selenium):
    res = selenium.run_js(
        """
        const run = pyodide.runPython(`
            import asyncio
            from pyodide.ffi import JsException, run_sync
            def _run():
                try:
                    run_sync(asyncio.Future())
                except Exception as e:
                    return f"{type(e).__name__}: {e}"
            _run
        `);
        const sample = pyodide.runPython("import asyncio; asyncio.Future()");
        const proto = Object.getPrototypeOf(sample);
        sample.destroy();
        const origThen = proto.then;
        // Override PyAwaitable.then to deliver raw falsy JS rejections to JsvPromise_Syncify.
        const values = [null, undefined, 0, -0, "", false, NaN, 0n];
        try {
            const out = [];
            for (const v of values) {
                proto.then = (ok, err) => Promise.reject(v).then(ok, err);
                out.push(await run.callPromising());
            }
            return out;
        } finally {
            proto.then = origThen;
            run.destroy();
        }
        """
    )
    assert all(r.startswith("JsException:") for r in res), res


@requires_jspi
@run_in_pyodide
def test_syncify_null(selenium):
    from pyodide.code import run_js
    from pyodide.ffi import jsnull, run_sync

    asyncNull = run_js(
        """
        (async function asyncThrow(){
            await sleep(50);
            return null;
        })
        """
    )
    assert run_sync(asyncNull()) is jsnull


@requires_jspi
@pytest.mark.parametrize("debug", [False, True])
def test_syncify_no_suspender(selenium, debug):
    # In debug mode, destroying the temporary proxy used to call repr() while
    # the RuntimeError was set, which lost it and raised a SystemError instead.
    orig = selenium.run_js(f"return pyodide.setDebug({str(debug).lower()});")
    try:
        _check_syncify_no_suspender(selenium)
    finally:
        selenium.run_js(f"pyodide.setDebug({str(orig).lower()});")


def _check_syncify_no_suspender(selenium):
    selenium.run_js(
        """
        await pyodide.loadPackage("pytest");
        pyodide.runPython(`
            from pyodide.code import run_js
            from pyodide.ffi import run_sync
            import pytest

            test = run_js(
                '''
                (async function test() {
                    await sleep(1000);
                    return 7;
                })
                '''
            )
            with pytest.raises(RuntimeError, match="Cannot stack switch"):
                run_sync(test())
            del test
        `);
        """
    )


@pytest.mark.requires_dynamic_linking
@requires_jspi
@run_in_pyodide(packages=["test-fpcast"])
def test_syncify_getset(selenium):
    from pyodide.code import run_js
    from pyodide.ffi import run_sync

    test = run_js(
        """
        (async function test() {
            await sleep(1000);
            return 7;
        })
        """
    )
    x = []

    def wrapper():
        x.append(run_sync(test()))

    import fpcast_test

    t = fpcast_test.TestType()
    t.getset_jspi_test = wrapper
    t.getset_jspi_test  # noqa: B018
    t.getset_jspi_test = None
    assert x == [7, 7]


@requires_jspi
@pytest.mark.requires_dynamic_linking
@run_in_pyodide
def test_syncify_ctypes_closure(selenium):
    from ctypes import (
        POINTER,
        PYFUNCTYPE,
        Structure,
        byref,
        c_char_p,
        c_int,
        py_object,
        pythonapi,
    )

    from pyodide.code import run_js
    from pyodide.ffi import run_sync

    test = run_js(
        """
        (async function test() {
            await sleep(1000);
            return 7;
        })
        """
    )

    PyCFunction = PYFUNCTYPE(py_object, py_object, py_object)

    class PyMethodDef(Structure):
        _fields_ = [
            ("ml_name", c_char_p),
            ("ml_meth", PyCFunction),
            ("ml_flags", c_int),
            ("ml_doc", c_char_p),
        ]

    @PyCFunction
    def wrapper(self, arg):
        return run_sync(test())

    METH_O = 0x0008
    method_def = PyMethodDef(b"wrapper", wrapper, METH_O, None)
    pythonapi.PyCFunction_NewEx.argtypes = [POINTER(PyMethodDef), py_object, py_object]
    pythonapi.PyCFunction_NewEx.restype = py_object
    func = pythonapi.PyCFunction_NewEx(byref(method_def), None, None)
    assert func(None) == 7


@requires_jspi
@pytest.mark.requires_dynamic_linking
@pytest.mark.skip(reason="ffi_call() in libffi does not work with JSPI yet")
@run_in_pyodide
def test_syncify_ctypes_call(selenium):
    from pyodide.code import run_js
    from pyodide.ffi import run_sync

    test = run_js(
        """
        (async function test() {
            await sleep(1000);
            return 7;
        })
        """
    )

    def wrapper():
        return run_sync(test())

    from ctypes import py_object, pythonapi

    pythonapi.PyObject_CallNoArgs.argtypes = [py_object]
    pythonapi.PyObject_CallNoArgs.restype = py_object
    assert pythonapi.PyObject_CallNoArgs(wrapper) == 7


@requires_jspi
@pytest.mark.requires_dynamic_linking
@pytest.mark.xfail(reason="Requires wasm replacement for stub trampolines")
def test_cpp_exceptions_and_syncify(selenium):
    assert (
        selenium.run_js(
            """
            ptr = pyodide.runPython(`
                from pyodide.ffi import run_sync
                from pyodide.code import run_js
                temp = run_js(
                    '''
                    (async function temp() {
                        await sleep(100);
                        return 9;
                    })
                    '''
                )

                def f():
                    try:
                        return run_sync(temp())
                    except Exception as e:
                        print(e)
                        return -1
                id(f)
            `);

            await pyodide.loadPackage("test-cpp-exceptions")
            const Module = pyodide._module;
            const catchlibPath = pyodide.runPython(`
                import cpp_exceptions_test._catch
                cpp_exceptions_test._catch.__file__
            `);
            const catchlib = pyodide._module.LDSO.loadedLibsByName[catchlibPath].exports;
            async function t(x){
                Module.validSuspender.value = true;
                const ptr = await Module.createPromising(catchlib.promising_catch_call_pyobj)(x);
                Module.validSuspender.value = false;
                const res = Module.UTF8ToString(ptr);
                Module._free(ptr);
                return res;
            }
            return await t(ptr)
            """
        )
        == "result was: 9"
    )


@requires_jspi
def test_two_way_transfer(selenium):
    res = selenium.run_js(
        """
        const waiting = {};
        let onWait;
        function wait(n) {
            return new Promise((resolve) => {
                waiting[n] = resolve;
                onWait?.();
            });
        }
        async function untilWaiting(n) {
            while (!waiting[n]) {
                await new Promise((resolve) => (onWait = resolve));
            }
        }

        pyodide.runPython(`
            from pyodide.ffi import run_sync
            l = []
            def f(n, wait):
                for i in range(3):
                    run_sync(wait(n))
                    l.append([n, i])
        `);
        const f = pyodide.globals.get("f");
        const done = Promise.all([
            f.callPromising("a", wait),
            f.callPromising("b", wait),
        ]);
        const remaining = { a: 3, b: 3 };
        for (const n of ["a", "b", "a", "a", "b", "b"]) {
            await untilWaiting(n);
            const resolve = waiting[n];
            delete waiting[n];
            resolve();
            remaining[n]--;
            if (remaining[n] > 0) {
                // Wait until it ran up to the next run_sync()
                await untilWaiting(n);
            }
        }
        await done;
        f.destroy();
        const l = pyodide.globals.get("l");
        const res = l.toJs();
        l.destroy();
        return res;
        """
    )
    assert res == [
        ["a", 0],
        ["b", 0],
        ["a", 1],
        ["a", 2],
        ["b", 1],
        ["b", 2],
    ]


@requires_jspi
def test_sync_async_mix(selenium):
    res = selenium.run_js(
        """
        pyodide.runPython(`
            from pyodide.ffi import run_sync
            from js import sleep

            l = [];
            async def a(t):
                await sleep(t)
                l.append(["a", t])

            def b(t):
                run_sync(sleep(t))
                l.append(["b", t])
        `);
        const a = pyodide.globals.get("a");
        const b = pyodide.globals.get("b");
        const l = pyodide.globals.get("l");

        await Promise.all([
            b.callPromising(300),
            b.callPromising(200),
            b.callPromising(250),
            a(220),
            a(150),
            a(270)
        ]);
        const res = l.toJs();
        for(let p of [a, b, l]) {
            p.destroy();
        }
        return res;
        """
    )
    assert res == [
        ["a", 150],
        ["b", 200],
        ["a", 220],
        ["b", 250],
        ["a", 270],
        ["b", 300],
    ]


@requires_jspi
def test_nested_syncify(selenium):
    res = selenium.run_js(
        """
        async function f1() {
            await sleep(30);
            return await g1.callPromising();
        }
        async function f2() {
            await sleep(30);
            return await g2.callPromising();
        }
        async function getStuff() {
            await sleep(30);
            return "gotStuff";
        }
        pyodide.globals.set("f1", f1);
        pyodide.globals.set("f2", f2);
        pyodide.globals.set("getStuff", getStuff);

        pyodide.runPython(`
            from pyodide.ffi import run_sync
            from js import sleep
            def g():
                run_sync(sleep(25))
                return run_sync(f1())

            def g1():
                run_sync(sleep(25))
                return run_sync(f2())

            def g2():
                run_sync(sleep(25))
                return run_sync(getStuff())
        `);
        const l = pyodide.runPython("l = []; l")
        const g = pyodide.globals.get("g");
        const g1 = pyodide.globals.get("g1");
        const g2 = pyodide.globals.get("g2");
        const p = [];
        p.push(g.callPromising().then((res) => l.append(res)));
        p.push(pyodide.runPythonAsync(`
            from js import sleep
            for i in range(20):
                run_sync(sleep(9))
                l.append(i)
        `));
        await Promise.all(p);
        const res = l.toJs();
        for(let p of [l, g, g1, g2]) {
            p.destroy()
        }
        return res;
        """
    )
    assert "gotStuff" in res
    del res[res.index("gotStuff")]
    assert res == list(range(20))


@requires_jspi
@run_in_pyodide
async def test_promise_methods(selenium):
    from asyncio import sleep

    from pyodide.code import run_js
    from pyodide.ffi import run_sync

    async_pass = run_js(
        """
        (async function() {
            return 7;
        })
        """
    )

    async_raise = run_js(
        """
        (async function() {
            throw new Error("oops!");
        })
        """
    )

    def f(*args):
        print("will sleep")
        run_sync(sleep(0.1))
        print("have slept")

    await async_pass().then(f, f)
    await async_raise().then(f, f)
    await async_pass().finally_(f)


@requires_jspi
def test_throw_from_switcher(selenium):
    """
    This used to fail because because a()'s error status got stolen by b(). This
    happens because the promising function is a separate task from the js code
    in callPyObjectSuspending, so the sequence of events goes:

    - enter main task,
        - enter callPyObjectSuspending(a)
            - enter promisingApply(a)
            - sets error flag and returns NULL
        - queue continue callPyObjectSuspending(a) in event loop
          now looks like [main task, continue callPyObjectSuspending(a)]

        - enter b()
            - enter Python
            - returns 7 with error state still set
        - rejects with "SystemError: <function b at 0x1140f20> returned a result with an exception set"
    - queue continue main() in event loop
    - continue callPyObjectSuspending(a)
        - pythonexc2js called attempting to read error flag set by promisingApply(a), fails with
          PythonError: TypeError: Pyodide internal error: no exception type or value

    The solution: at the end of `_pyproxy_apply_promising` we move the error
    flag into errStatus argument. In callPyObjectSuspending when we're ready we
    move the error back from the errorStatus variable into the error flag before
    calling `pythonexc2js()`
    """
    selenium.run_js(
        """
        pyodide.runPython(`
            def a():
                raise Exception("hi")
            def b():
                return 7;
        `);
        const a = pyodide.globals.get("a");
        const b = pyodide.globals.get("b");
        const p = a.callPromising();
        assert(() => b() === 7);
        await assertThrowsAsync(async () => await p, "PythonError", "Exception: hi");
        a.destroy();
        b.destroy();
        """
    )


@requires_jspi
def test_switch_from_except_block(selenium):
    """Test for issue #4566"""
    result = selenium.run_js(
        """
        const result = [];
        pyodide.globals.set("result", result);
        pyodide.runPython(`
            from pyodide.ffi import run_sync, to_js
            import sys
            from js import sleep

            def pe(s):
                result.push(to_js([s, repr(sys.exception())]))

            def g(n):
                pe(f"{n}0")
                try:
                    raise Exception(n)
                except:
                    pe(f"{n}1")
                    run_sync(sleep(10))
                    pe(f"{n}2")
                pe(f"{n}3")
        `);
        const pe = pyodide.globals.get("pe");
        const g = pyodide.globals.get("g");
        const g1 = g.callPromising("a");
        const g2 = g.callPromising("b");
        await pe.callPromising('tt');
        await g1;
        await g2;
        pyodide.globals.delete("result");
        pe.destroy();
        g.destroy();
        return result;
        """
    )
    assert result == [
        ["a0", "None"],
        ["a1", "Exception('a')"],
        ["b0", "None"],
        ["b1", "Exception('b')"],
        ["tt", "None"],
        ["a2", "Exception('a')"],
        ["a3", "None"],
        ["b2", "Exception('b')"],
        ["b3", "None"],
    ]


# Start with just a no-op script
LEAK_SCRIPT1 = """
def test(n):
    pass
"""

LEAK_SCRIPT2 = """
from pyodide.ffi import run_sync
from js import sleep

def test(n):
    run_sync(sleep(1))
"""

LEAK_SCRIPT3 = """
from pyodide.ffi import run_sync
from asyncio import sleep as py_sleep, ensure_future

async def sleep(x):
    await py_sleep(x/1000)

def test(n):
    run_sync(ensure_future(sleep(1)))
"""

LEAK_SCRIPT4 = """
from pyodide.ffi import run_sync
from asyncio import sleep as py_sleep

async def sleep(x):
    await py_sleep(x/1000)

def test(n):
    run_sync(sleep(1))
"""


@pytest.mark.xfail_browsers(safari="requires jspi")
@pytest.mark.parametrize(
    "script", [LEAK_SCRIPT1, LEAK_SCRIPT2, LEAK_SCRIPT3, LEAK_SCRIPT4]
)
def test_memory_leak(selenium, script):
    length_change = selenium.run_js(
        f"""
        pyodide.runPython(`{script}`);
        """
        """
        const t = pyodide.globals.get("test");
        for (let i = 0; i < 1; i++) {
            let p = [];
            // warm up first to avoid edge problems
            for (let i = 0; i < 200; i++) {
                p.push(t.callPromising(1));
            }
            await Promise.all(p);
        }
        const startLength = pyodide._module.HEAP32.length;
        for (let i = 0; i < 10; i++) {
            p = [];
            for (let i = 0; i < 200; i++) {
                p.push(t.callPromising(1));
            }
            await Promise.all(p);
        }
        t.destroy();
        return pyodide._module.HEAP32.length - startLength;
        """
    )
    assert length_change == 0


@requires_jspi
@run_in_pyodide
def test_run_until_complete(selenium):
    from asyncio import create_task, gather, get_event_loop, sleep

    from js import sleep as js_sleep
    from pyodide.code import run_js

    loop = get_event_loop()

    async def test():
        await sleep(0.1)
        return 7

    assert loop.run_until_complete(test()) == 7
    assert loop.run_until_complete(create_task(test())) == 7
    loop.run_until_complete(sleep(0.1))
    loop.run_until_complete(js_sleep(100))
    res = loop.run_until_complete(
        gather(test(), sleep(0.1), js_sleep(100), js_sleep(100))
    )
    assert list(res) == [7, None, None, None]
    p = run_js("[sleep(100).then(() => 99)]")[0]
    assert loop.run_until_complete(p) == 99


@requires_jspi
@run_in_pyodide
def test_asyncio_runner(selenium):
    """asyncio.Runner works inside a running WebLoop, like asyncio.run().

    pytest-asyncio >= 1.0 drives every test through asyncio.Runner.
    """
    import asyncio
    import contextvars

    from js import sleep as js_sleep

    outer_loop = asyncio.get_running_loop()
    var = contextvars.ContextVar("var", default="unset")
    log = []

    async def background():
        try:
            await asyncio.sleep(10)
        except asyncio.CancelledError:
            log.append("cancelled")
            raise

    async def first():
        assert asyncio.get_running_loop() is not outer_loop
        asyncio.create_task(background())
        var.set("set in first")
        await asyncio.sleep(0.01)
        await js_sleep(10)
        return 1

    async def second():
        # Each run() shares the runner's context
        return var.get()

    async def fail():
        await asyncio.sleep(0)
        raise ValueError("oops")

    with asyncio.Runner() as runner:
        assert runner.run(first()) == 1
        assert runner.run(second()) == "set in first"
        try:
            runner.run(fail())
        except ValueError as e:
            assert str(e) == "oops"
        else:
            raise AssertionError("expected ValueError")
        assert asyncio._get_running_loop() is outer_loop
        assert log == []
    # close() cancels the tasks left on the runner's loop
    assert log == ["cancelled"]
    assert asyncio._get_running_loop() is outer_loop
    assert asyncio.get_event_loop() is outer_loop
    assert var.get() == "unset"


@requires_jspi
@run_in_pyodide
def test_asyncio_run_loop_factory(selenium):
    import asyncio

    from pyodide.webloop import WebLoop

    outer_loop = asyncio.get_running_loop()
    loops = []

    def loop_factory():
        loop = WebLoop()
        loops.append(loop)
        return loop

    async def main():
        await asyncio.sleep(0)
        return asyncio.get_running_loop()

    assert asyncio.run(main(), loop_factory=loop_factory) is loops[0]
    assert asyncio._get_running_loop() is outer_loop


@requires_jspi
def test_asyncio_runner_interleaved(selenium):
    """Several asyncio.Runners suspended at the same time.

    The running loop is part of the per-task state saved when stack switching.
    It used to be shared, so the loop installed by the last callback that ran
    leaked into whatever ran next: a call entering from JavaScript picked up
    another Runner's loop as its running loop, and a task created by
    runPythonAsync landed on a Runner's loop and was cancelled when that Runner
    closed.
    """
    result = selenium.run_js(
        """
        pyodide.runPython(`
            import asyncio

            main_loop = asyncio.get_event_loop()
            log = []

            def name(loop):
                if loop is None:
                    return "None"
                if loop is main_loop:
                    return "main"
                return getattr(loop, "_tag", "other")

            def call(tag, ms):
                log.append(f"{tag} enter {name(asyncio._get_running_loop())}")

                async def inner():
                    asyncio.get_running_loop()._tag = f"runner{tag}"
                    await asyncio.sleep(ms / 1000)
                    return name(asyncio.get_running_loop())

                with asyncio.Runner() as runner:
                    inner_loop = runner.run(inner())
                    log.append(f"{tag} inner {inner_loop}")
                    log.append(f"{tag} run {name(asyncio._get_running_loop())}")
                log.append(f"{tag} close {name(asyncio._get_running_loop())}")

            async def plain_task():
                log.append(f"task enter {name(asyncio._get_running_loop())}")
                await asyncio.sleep(0.05)
                log.append(f"task exit {name(asyncio._get_running_loop())}")
        `);
        const call = pyodide.globals.get("call");
        try {
            // Call 1 suspends, then call 2 enters and suspends, then call 1
            // resumes while call 2 is still running.
            const p1 = call.callPromising(1, 30);
            await sleep(5);
            const p2 = call.callPromising(2, 80);
            const p3 = pyodide.runPythonAsync("await plain_task()");
            await Promise.all([p1, p2, p3]);
            await sleep(20);
            const log = pyodide.runPython(`
                log.append(f"end {name(asyncio._get_running_loop())}")
                log
            `);
            const result = log.toJs();
            log.destroy();
            return result;
        } finally {
            call.destroy();
        }
        """
    )
    assert sorted(result) == sorted(
        [
            "1 enter main",
            "2 enter main",
            "task enter main",
            "1 inner runner1",
            "1 run main",
            "1 close main",
            "task exit main",
            "2 inner runner2",
            "2 run main",
            "2 close main",
            "end main",
        ]
    )


@requires_jspi
def test_asyncio_runner_interleaved_close(selenium):
    """A Runner's close() must not be affected by another Runner closing.

    Runner.close() calls loop.run_until_complete(loop.shutdown_asyncgens()).
    WebLoop.run_until_complete() has to schedule that coroutine on the loop it
    was called on. If it lands on whichever loop is the current event loop, it
    can end up on another Runner's loop and get cancelled when that Runner
    closes, which makes close() raise CancelledError.
    """
    result = selenium.run_js(
        """
        pyodide.runPython(`
            import asyncio
            from js import sleep as js_sleep

            log = []
            # Keep the generators alive so they are closed by
            # shutdown_asyncgens() and not by the garbage collector.
            agens = []

            async def agen():
                try:
                    yield 1
                    yield 2
                finally:
                    # Slow cleanup, so that shutdown_asyncgens() is still
                    # running when the other Runner closes.
                    await asyncio.sleep(0.1)

            async def inner(ms, leave_agen):
                if leave_agen:
                    g = agen()
                    agens.append(g)
                    # Left unfinished, closed by shutdown_asyncgens()
                    await g.__anext__()
                await js_sleep(ms)

            def call(tag, ms, leave_agen):
                try:
                    with asyncio.Runner() as runner:
                        runner.run(inner(ms, leave_agen))
                except BaseException as e:
                    log.append(f"{tag} {type(e).__name__}")
                else:
                    log.append(f"{tag} ok")
        `);
        const call = pyodide.globals.get("call");
        try {
            // Runner 1 starts closing at ~30ms and takes 100ms to close its
            // async generator. Runner 2 closes at ~85ms, in the middle of that.
            const p1 = call.callPromising(1, 30, true);
            await sleep(5);
            const p2 = call.callPromising(2, 80, false);
            await Promise.all([p1, p2]);
            const log = pyodide.runPython("log");
            const result = log.toJs();
            log.destroy();
            return result;
        } finally {
            call.destroy();
        }
        """
    )
    assert sorted(result) == ["1 ok", "2 ok"]


@requires_jspi
def test_asyncio_runner_interleaved_asyncgens(selenium):
    """An async generator is tracked by the loop that iterates it.

    The async generator hooks are part of the per-task state saved when stack
    switching. They used to be shared, so the loop that started last owned them
    and a Runner's async generators could end up tracked by another Runner's
    loop, which meant close() did not close them.
    """
    result = selenium.run_js(
        """
        pyodide.runPython(`
            import asyncio
            from js import sleep as js_sleep

            log = []
            # Keep the generators alive so they are closed by
            # shutdown_asyncgens() and not by the garbage collector.
            agens = []

            async def agen(tag):
                try:
                    yield 1
                    yield 2
                finally:
                    log.append(f"{tag} agen closed")

            async def inner(tag, before_ms, after_ms):
                await js_sleep(before_ms)
                g = agen(tag)
                agens.append(g)
                # Left unfinished, closed by shutdown_asyncgens()
                await g.__anext__()
                tracked = g in asyncio.get_running_loop()._asyncgens
                log.append(f"{tag} agen tracked by own loop {tracked}")
                await js_sleep(after_ms)

            def call(tag, before_ms, after_ms):
                with asyncio.Runner() as runner:
                    runner.run(inner(tag, before_ms, after_ms))
                log.append(f"{tag} closed")
        `);
        const call = pyodide.globals.get("call");
        try {
            // Runner 1 makes its async generator after Runner 2's loop has
            // started, and closes before Runner 2 does.
            const p1 = call.callPromising(1, 20, 10);
            await sleep(5);
            const p2 = call.callPromising(2, 0, 80);
            await Promise.all([p1, p2]);
            const log = pyodide.runPython("log");
            const result = log.toJs();
            log.destroy();
            return result;
        } finally {
            call.destroy();
        }
        """
    )
    assert result == [
        "2 agen tracked by own loop True",
        "1 agen tracked by own loop True",
        "1 agen closed",
        "1 closed",
        "2 agen closed",
        "2 closed",
    ]


@requires_jspi
@run_in_pyodide
def test_asyncio_runner_closes_loop(selenium):
    """Once a Runner is closed, its loop stops running callbacks and the main
    loop is unaffected."""
    import asyncio
    import time
    import warnings

    main_loop = asyncio.get_running_loop()
    log: list[str] = []

    async def agen():
        yield 1
        yield 2

    async def start_agen():
        g = agen()
        await g.__anext__()
        return g

    async def inner():
        loop = asyncio.get_running_loop()
        loop.call_later(0.02, log.append, "call_later")
        return loop

    with asyncio.Runner() as runner:
        runner_loop = runner.run(inner())
    assert runner_loop.is_closed()
    time.sleep(0.1)
    assert log == []

    # The main loop got its async generator hooks back
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        g = main_loop.run_until_complete(start_agen())
    assert g in main_loop._asyncgens  # pyrefly: ignore[missing-attribute]
    assert g not in runner_loop._asyncgens
    main_loop.run_until_complete(g.aclose())


@requires_jspi
def test_running_loop_does_not_leak_from_callbacks(selenium):
    """The loop a WebLoop installs while it runs a callback stays inside that
    callback. Code that JavaScript calls afterwards sees the main loop, not the
    loop whose callback happened to run last."""
    result = selenium.run_js(
        """
        pyodide.runPython(`
            import asyncio
            from pyodide.webloop import WebLoop

            main_loop = asyncio.get_event_loop()
            other_loop = WebLoop()

            async def on_other_loop():
                assert asyncio.get_running_loop() is other_loop
                await asyncio.sleep(0)

            def run_other():
                other_loop.run_until_complete(other_loop.create_task(on_other_loop()))
        `);
        const runOther = pyodide.globals.get("run_other");
        try {
            await runOther.callPromising();
            return pyodide.runPython(`
                running = asyncio._get_running_loop()
                "main" if running is main_loop else "other" if running is other_loop else repr(running)
            `);
        } finally {
            runOther.destroy();
        }
        """
    )
    assert result == "main"


@requires_jspi
def test_can_run_sync(selenium):
    results = selenium.run_js(
        """
        const results = [];
        pyodide.globals.set("results", results);
        pyodide.runPython(`
            from pyodide.ffi import can_run_sync, to_js
            from pyodide.code import run_js
            def expect(n, val):
                results.append(to_js([n, can_run_sync(), val]))
        `)


        pyodide.runPython(`expect(0, False)`);

        await pyodide.runPythonAsync(`expect(1, True)`);

        pyodide.runPython(`
            def fsync():
               expect(2, False)
        `);
        const fsync = pyodide.globals.get("fsync");
        fsync();
        fsync.destroy();

        pyodide.runPython(`
            def fsync():
                expect(3, True)

            async def fasync():
                fsync()
                expect(4, True)
        `);
        const fasync = pyodide.globals.get("fasync");
        await fasync();
        fasync.destroy();

        await pyodide.runPythonAsync(`
            def fsync():
                expect(5, False)

            run_js("(f) => f()")(fsync)
        `);

        await pyodide.runPythonAsync(`
            def fsync():
                expect(6, True)

            async def fasync():
                fsync()
                expect(7, True)

            await run_js("(f) => f()")(fasync)
        `);

        await pyodide.runPythonAsync(`
            run_js("(x) => Array.from(x)")([])
            expect(8, True)
        `);

        return results;
        """
    )
    assert len(results) == 9
    for idx, [i, res, expected] in enumerate(results):
        assert idx == i
        assert res == expected


@requires_jspi
def test_async_promising_sync_error(selenium):
    import pytest

    with pytest.raises(selenium.JavascriptException, match="division by zero"):
        selenium.run_js(
            """
            const test = pyodide.runPython(`
                def test():
                    1/0

                test
            `)

            try {
                await test.callPromising();
            } finally {
                test.destroy();
            }
            """
        )
    # In bad cases, the previous exception was a fatal error but we didn't
    # notice. Check that no fatal error occurred by running Python.
    selenium.run("")


@requires_jspi
def test_async_promising_async_error(selenium):
    import pytest

    with pytest.raises(selenium.JavascriptException, match="division by zero"):
        selenium.run_js(
            """
            const test = pyodide.runPython(`
                async def test():
                    1/0

                test
            `)

            try {
                await test.callPromising();
            } finally {
                test.destroy();
            }
            """
        )
    # In bad cases, the previous exception was a fatal error but we didn't
    # notice. Check that no fatal error occurred by running Python.
    selenium.run("")


@pytest.mark.skip_refcount_check
@requires_jspi
def test_return_promising_no_crash(selenium):
    """This used to fatally fail.

    The fix was to incref ptrobj before await Module.promisingApply(...), so
    presumably the crash involved the pointer to g getting freed out from
    underneath? I'm honestly not sure how it worked.
    """
    selenium.run_js(
        """
        self.f = function f() {
            return task.callPromising();
        };
        pyodide.runPython(`
            from asyncio import sleep
            from pyodide.ffi import run_sync

            def task():
                run_sync(sleep(1))

            def g():
                from js import f
                return f()
        `);
        const task = pyodide.globals.get("task");
        const g = pyodide.globals.get("g");
        await Promise.all([g(), g()]);
        g.destroy();
        task.destroy();
        """
    )


# The following tests cover the thread state ownership model described at the
# top of src/core/stack_switching/pystate.c. A promising task owns a thread
# state of its own for its whole lifetime.

SUSPEND_ON_PROMISE_SETUP = """
    pyodide.runPython(`
        from pyodide.ffi import run_sync

        def suspend_on(p, before=None, after=None):
            if before is not None:
                before()
            run_sync(p)
            if after is not None:
                return after()
    `);
    // Start a promising call that suspends until we resolve the returned
    // trigger. Waits until the task has really suspended before returning.
    const suspend_on = pyodide.globals.get("suspend_on");
    async function startSuspendedTask(before, after) {
        let resolve;
        const p = new Promise((res) => { resolve = res; });
        const done = suspend_on.callPromising(p, before, after);
        // callPromising yields to the event loop before it even enters Python, so
        // we have to wait for the task to actually reach run_sync().
        await new Promise((res) => setTimeout(res, 50));
        return { resolve, done };
    }
"""


@requires_jspi
def test_contextvars_ambient_context_survives_switch(selenium):
    """The context of the event loop turn must not be carried off by a task.

    Previously the suspending task took the caller's thread state with it and
    handed the caller a brand new one, so top level code lost its contextvars for
    the duration of the switch.
    """
    result = selenium.run_js(
        """
        pyodide.runPython(`
            import contextvars
            cvar = contextvars.ContextVar("cvar", default="<lost>")
            cvar.set("TOP-LEVEL")
            observe = lambda: cvar.get()
            copied = lambda: contextvars.copy_context().get(cvar, "<absent>")
        `);
        """
        + SUSPEND_ON_PROMISE_SETUP
        + """
        const observe = pyodide.globals.get("observe");
        const copied = pyodide.globals.get("copied");
        const out = { before: observe() };
        const task = await startSuspendedTask();
        out.during = observe();
        out.duringCopyContext = copied();
        task.resolve();
        await task.done;
        out.after = observe();
        suspend_on.destroy();
        observe.destroy();
        copied.destroy();
        return out;
        """
    )
    assert result == {
        "before": "TOP-LEVEL",
        "during": "TOP-LEVEL",
        "duringCopyContext": "TOP-LEVEL",
        "after": "TOP-LEVEL",
    }


@requires_jspi
def test_contextvars_survive_interleaved_switches(selenium):
    """Stack switches are not properly nested.

    Resume A, finish A, then resume B. Previously each resume destroyed whichever
    thread state happened to be current, so the event loop's thread state ended up
    recycled and top level contextvars and threading.local() state were lost.
    """
    result = selenium.run_js(
        """
        pyodide.runPython(`
            import contextvars, threading
            cvar = contextvars.ContextVar("cvar", default="<lost>")
            cvar.set("TOP-LEVEL")
            tls = threading.local()
            tls.value = "TOP-LEVEL-TLS"
            def observe():
                return [cvar.get(), getattr(tls, "value", "<lost>")]
        `);
        """
        + SUSPEND_ON_PROMISE_SETUP
        + """
        const observe = pyodide.globals.get("observe");
        const a = await startSuspendedTask();
        const b = await startSuspendedTask();
        // Deliberately not LIFO.
        a.resolve();
        await a.done;
        b.resolve();
        await b.done;
        const observed = observe();
        const out = observed.toJs();
        observed.destroy();
        suspend_on.destroy();
        observe.destroy();
        return out;
        """
    )
    assert result == ["TOP-LEVEL", "TOP-LEVEL-TLS"]


@requires_jspi
def test_contextvars_task_writes_are_isolated(selenium):
    """A task inherits a *copy* of its caller's context, like asyncio.Task does.

    So it can read what the caller set, but its own writes don't leak back out to
    the caller or into any later task. Previously a task's writes leaked out
    through the recycled thread state and showed up in a completely unrelated
    stack switch.
    """
    result = selenium.run_js(
        """
        pyodide.runPython(`
            import contextvars
            cvar = contextvars.ContextVar("cvar", default="<default>")
            cvar.set("CALLER")
            observe = lambda: cvar.get()
            def poison():
                cvar.set("TASK-ONLY")
        `);
        """
        + SUSPEND_ON_PROMISE_SETUP
        + """
        const observe = pyodide.globals.get("observe");
        const poison = pyodide.globals.get("poison");
        const out = {};
        // A task that reads the caller's context, then overwrites it and keeps the
        // value set across a suspension.
        let task = await startSuspendedTask(poison, observe);
        task.resolve();
        out.insideTask = await task.done;
        out.callerAfterTask = observe();
        // A second, unrelated task must not see the first task's write.
        task = await startSuspendedTask(undefined, observe);
        task.resolve();
        out.insideLaterTask = await task.done;
        suspend_on.destroy();
        observe.destroy();
        poison.destroy();
        return out;
        """
    )
    assert result == {
        "insideTask": "TASK-ONLY",
        "callerAfterTask": "CALLER",
        "insideLaterTask": "CALLER",
    }


@requires_jspi
def test_contextvars_released_after_task(selenium):
    """A recycled thread state must not pin the context it used to hold."""
    alive = selenium.run_js(
        """
        pyodide.runPython(`
            import contextvars, gc, weakref
            cvar = contextvars.ContextVar("cvar", default=None)
            ref = None
            class Big:
                pass
            def poison():
                global ref
                o = Big()
                ref = weakref.ref(o)
                cvar.set(o)
            def still_alive():
                gc.collect()
                return ref() is not None
        `);
        """
        + SUSPEND_ON_PROMISE_SETUP
        + """
        const poison = pyodide.globals.get("poison");
        const still_alive = pyodide.globals.get("still_alive");
        let task = await startSuspendedTask(poison);
        task.resolve();
        await task.done;
        // Churn some tasks
        for (let i = 0; i < 15; i++) {
            task = await startSuspendedTask();
            task.resolve();
            await task.done;
        }
        const out = still_alive();
        suspend_on.destroy();
        poison.destroy();
        still_alive.destroy();
        return out;
        """
    )
    assert alive is False


@requires_jspi
@run_in_pyodide
async def test_contextvars_concurrent_tasks(selenium):
    """Concurrent coroutines that syncify in the middle must not see each other's
    contextvars, and tasks they spawn must inherit the right context."""
    import asyncio
    import contextvars

    from js import sleep as js_sleep
    from pyodide.ffi import run_sync

    request_id = contextvars.ContextVar("request_id", default="<none>")

    async def handle(rid, delay):
        request_id.set(rid)
        run_sync(js_sleep(delay))
        assert request_id.get() == rid, f"after run_sync: {request_id.get()}"

        async def child():
            return request_id.get()

        assert await asyncio.ensure_future(child()) == rid
        return request_id.get()

    # B finishes its switch before A does, so the two switches interleave.
    assert list(await asyncio.gather(handle("REQ-A", 60), handle("REQ-B", 20))) == [
        "REQ-A",
        "REQ-B",
    ]
    assert request_id.get() == "<none>"


@requires_jspi
@run_in_pyodide
def test_asyncio_running_loop_in_task(selenium):
    """The running event loop lives on the thread state, so a task with a thread
    state of its own has to inherit it from its caller."""
    import asyncio

    from pyodide.code import run_js

    loop = asyncio.get_event_loop()

    async def test():
        assert asyncio.get_running_loop() is loop
        p = run_js("[sleep(50).then(() => 11)]")[0]
        from pyodide.ffi import run_sync

        assert run_sync(p) == 11
        assert asyncio.get_running_loop() is loop
        return 5

    assert loop.run_until_complete(test()) == 5


@requires_jspi
def test_task_does_not_invent_a_running_loop(selenium):
    """A task inherits the loop that is really running, not get_event_loop().

    The running loop is recorded on the thread state, so a task has to inherit
    it from its caller. We used to fetch it with asyncio.get_event_loop(), which
    falls back to the thread's *current* loop when nothing is running, and then
    registered whatever came back as the running loop on the task. That made
    asyncio.get_running_loop() incorrectly report a loop that was not running.
    """
    result = selenium.run_js(
        """
        pyodide.runPython(`
            import asyncio

            def report():
                try:
                    return type(asyncio.get_running_loop()).__name__
                except RuntimeError as e:
                    return f"RuntimeError: {e}"
        `);
        const report = pyodide.globals.get("report");
        try {
            // WebLoop registers itself as the running loop when it is
            // constructed. Take it back off, so that there is a current event
            // loop for get_event_loop() to fall back to but nothing running.
            const hadRunningLoop = pyodide.runPython(`
                _saved_loop = asyncio._get_running_loop()
                asyncio._set_running_loop(None)
                _saved_loop is not None
            `);
            const clearedOnMain = pyodide.runPython("report()");
            const inTask = await report.callPromising();
            const fallbackLoop = pyodide.runPython(
                "type(asyncio.get_event_loop()).__name__"
            );
            return { hadRunningLoop, clearedOnMain, inTask, fallbackLoop };
        } finally {
            pyodide.runPython(`
                if "_saved_loop" in globals():
                    asyncio._set_running_loop(_saved_loop)
                    del _saved_loop
            `);
            report.destroy();
        }
        """
    )
    # Preconditions: there was a running loop to remove, removing it worked, and
    # get_event_loop() still has something to fall back to.
    assert result["hadRunningLoop"]
    assert result["clearedOnMain"] == "RuntimeError: no running event loop"
    assert result["fallbackLoop"] == "WebLoop"
    # The task must report the same thing its caller would, not the fallback.
    assert result["inTask"] == "RuntimeError: no running event loop"


@requires_jspi
def test_contextvars_three_interleaved_tasks(selenium):
    """Three tasks, each suspending twice, resumed in an order unrelated to the
    order they suspended in.

    Each task must keep seeing its own contextvar value across both of its
    suspensions, must have inherited the caller's value on entry, and must not
    disturb the caller's value or each other's.
    """
    result = selenium.run_js(
        """
        pyodide.runPython(`
            import contextvars
            from pyodide.ffi import run_sync
            cvar = contextvars.ContextVar("cvar", default="<unset>")
            cvar.set("ROOT")

            def task(name, first, second):
                inherited = cvar.get()
                cvar.set(name)
                run_sync(first)
                after_first = cvar.get()
                run_sync(second)
                return [inherited, after_first, cvar.get()]

            observe = lambda: cvar.get()
        `);
        const task = pyodide.globals.get("task");
        const observe = pyodide.globals.get("observe");
        const tick = () => new Promise((res) => setTimeout(res, 50));

        // Start a task and wait for it to reach its first run_sync().
        const started = {};
        function start(name) {
            let first, second;
            const p1 = new Promise((res) => { first = res; });
            const p2 = new Promise((res) => { second = res; });
            const done = task.callPromising(name, p1, p2);
            started[name] = { first, second, done };
        }
        start("A");
        start("B");
        start("C");
        await tick();
        const duringAll = observe();

        // Release the first suspension in a different order than they started.
        started.C.first();
        await tick();
        started.A.first();
        await tick();
        started.B.first();
        await tick();
        const duringSecond = observe();

        // And the second suspension in yet another order.
        started.B.second();
        started.C.second();
        started.A.second();
        const out = {};
        for (const name of ["A", "B", "C"]) {
            const res = await started[name].done;
            out[name] = res.toJs();
            res.destroy();
        }
        out.duringAll = duringAll;
        out.duringSecond = duringSecond;
        out.atEnd = observe();
        task.destroy();
        observe.destroy();
        return out;
        """
    )
    assert result == {
        # Each task inherits ROOT, then only ever sees its own value.
        "A": ["ROOT", "A", "A"],
        "B": ["ROOT", "B", "B"],
        "C": ["ROOT", "C", "C"],
        # The event loop turn keeps its own context the whole way through.
        "duringAll": "ROOT",
        "duringSecond": "ROOT",
        "atEnd": "ROOT",
    }


@requires_jspi
def test_contextvars_task_spawned_from_running_task(selenium):
    """Two parent tasks that each re-enter Python from JS while running.

    A1 suspends, B1 suspends, A1 resumes and calls out to JS which uses
    callPromising() to call back into Python and start A2 (without awaiting it),
    A1 suspends again, A2 starts and suspends. Same for B1/B2. Then they exit in
    the order A1, B1, A2, B2, i.e. the parents finish before their children and
    nothing unwinds in the order it was created.

    Note that A2 inherits the event loop turn's context, not A1's, even though
    A1 is what triggered it. It means callPromising() behaves like "spawn on the
    event loop" rather than like loop.call_soon(), which captures the caller's
    context.
    """
    order, results, observations = selenium.run_js(
        """
        const results = [];
        const observations = {};
        pyodide.globals.set("results", results);
        pyodide.runPython(`
            import contextvars
            from pyodide.ffi import run_sync, to_js
            cvar = contextvars.ContextVar("cvar", default="<unset>")
            cvar.set("ROOT")

            def parent(name, first, second, spawn):
                inherited = cvar.get()
                cvar.set(name)
                run_sync(first)
                # Re-enter Python from JS while we are running. This returns a
                # pending promise; we deliberately don't wait for the child.
                spawn()
                mid = cvar.get()
                run_sync(second)
                results.append(to_js([name, inherited, mid, cvar.get()]))
                return name

            def child(name, only):
                inherited = cvar.get()
                cvar.set(name)
                run_sync(only)
                results.append(to_js([name, inherited, cvar.get()]))
                return name

            observe = lambda: cvar.get()
        `);
        const parent = pyodide.globals.get("parent");
        const child = pyodide.globals.get("child");
        const observe = pyodide.globals.get("observe");
        const tick = () => new Promise((res) => setTimeout(res, 50));

        function trigger() {
            let release;
            const promise = new Promise((res) => { release = res; });
            return { promise, release };
        }
        const a1 = { first: trigger(), second: trigger() };
        const b1 = { first: trigger(), second: trigger() };
        const a2 = trigger();
        const b2 = trigger();

        const order = [];
        const children = {};
        // Handed to Python and called from inside the running parent.
        function spawn(name, t) {
            return () => {
                children[name] = child.callPromising(name, t.promise);
            };
        }

        const a1done = parent.callPromising(
            "A1", a1.first.promise, a1.second.promise, spawn("A2", a2));
        await tick();
        const b1done = parent.callPromising(
            "B1", b1.first.promise, b1.second.promise, spawn("B2", b2));
        await tick();
        observations.a1AndB1Suspended = observe();

        // A1 resumes, spawns A2, suspends again; then A2 starts and suspends.
        a1.first.release();
        await tick();
        // Same for B1/B2.
        b1.first.release();
        await tick();
        observations.allFourSuspended = observe();

        // Exit A1, B1, A2, B2 -- parents before children.
        a1.second.release();
        order.push(await a1done);
        await tick();
        observations.afterA1AndNothingElse = observe();

        b1.second.release();
        order.push(await b1done);
        await tick();
        observations.afterBothParents = observe();

        a2.release();
        order.push(await children.A2);
        await tick();
        observations.afterA2 = observe();

        b2.release();
        order.push(await children.B2);
        await tick();
        observations.atEnd = observe();

        parent.destroy();
        child.destroy();
        observe.destroy();
        return [order, results, observations];
        """
    )
    assert order == ["A1", "B1", "A2", "B2"]
    # [name, context inherited on entry, ...context seen after each suspension]
    assert sorted(results) == [
        ["A1", "ROOT", "A1", "A1"],
        ["A2", "ROOT", "A2"],
        ["B1", "ROOT", "B1", "B1"],
        ["B2", "ROOT", "B2"],
    ]
    # The event loop turn keeps its own context no matter how the four tasks
    # interleave, including after some of them have exited.
    assert observations == {
        "a1AndB1Suspended": "ROOT",
        "allFourSuspended": "ROOT",
        "afterA1AndNothingElse": "ROOT",
        "afterBothParents": "ROOT",
        "afterA2": "ROOT",
        "atEnd": "ROOT",
    }


@requires_jspi
def test_threading_local_shared_with_tasks(selenium):
    """threading.local() is shared with calls that stack switch.

    There is only one thread. threading.get_ident() and
    threading.current_thread() report the same thing inside a call that stack
    switches as they do outside one, so threading.local() has to agree with
    them. That needs doing explicitly: each call runs on a thread state of its
    own and threading.local() storage is keyed on the thread state (via
    tstate->threading_local_key) rather than living in the thread dict.
    """
    ident_match, seen, top_level = selenium.run_js(
        """
        pyodide.runPython(`
            import threading
            from pyodide.ffi import run_sync
            loc = threading.local()
            loc.v = "TOP"
            top_ident = threading.get_ident()

            def task(name, p):
                before = getattr(loc, "v", "<unset>")
                loc.v = name
                run_sync(p)
                return [before, threading.get_ident() == top_ident]
        `);
        const task = pyodide.globals.get("task");
        const seen = [];
        let identMatch = true;
        // Run the calls one after another, so each one starts after the
        // previous one has finished and released its thread state.
        for (const name of ["A", "B"]) {
            let release;
            const promise = new Promise((res) => { release = res; });
            const done = task.callPromising(name, promise);
            await new Promise((res) => setTimeout(res, 20));
            release();
            const res = await done;
            seen.push(res.get(0));
            identMatch = identMatch && res.get(1);
            res.destroy();
        }
        task.destroy();
        return [identMatch, seen, pyodide.runPython(`loc.v`)];
        """
    )
    # The calls really are on the thread they claim to be on.
    assert ident_match
    # Each call sees what the previous writer left, whether that was top level
    # or another call...
    assert seen == ["TOP", "A"]
    # ...and top level sees what the calls wrote.
    assert top_level == "B"


@requires_jspi
def test_task_inherits_asyncgen_hooks(selenium):
    """sys.set_asyncgen_hooks() applies inside promising tasks.

    The hooks are recorded on the thread state, and a task runs on a thread
    state of its own, so it has to inherit them from its caller. Otherwise an
    async generator created inside a task is never handed to the hook that is
    supposed to arrange for it to be closed.
    """
    seen = selenium.run_js(
        """
        pyodide.runPython(`
            import sys
            from pyodide.ffi import run_sync

            seen = []

            async def agen():
                yield 1

            def drive():
                # Start the async generator on this thread state. The firstiter
                # hook fires on the first __anext__().
                g = agen()
                try:
                    g.__anext__().send(None)
                except StopIteration:
                    pass

            def task(p):
                # Suspend and resume first, so we also cover the hooks
                # surviving a round trip through the event loop.
                run_sync(p)
                drive()
                return seen

            sys.set_asyncgen_hooks(
                firstiter=lambda ag: seen.append(ag.__name__),
                finalizer=lambda ag: None,
            )
        `);
        const task = pyodide.globals.get("task");
        let release;
        const promise = new Promise((res) => { release = res; });
        const done = task.callPromising(promise);
        await new Promise((res) => setTimeout(res, 20));
        release();
        const res = await done;
        const out = res.toJs();
        res.destroy();
        task.destroy();
        return out;
        """
    )
    assert seen == ["agen"]


@requires_jspi
@pytest.mark.parametrize("hook", ["trace", "profile"])
def test_task_inherits_trace_and_profile_hooks(selenium, hook):
    """settrace() and setprofile() callbacks should fire in promising tasks"""
    result = selenium.run_js(
        f'const hookName = "{hook}";\n'
        """
        pyodide.runPython(`
            import sys
            from pyodide.ffi import run_sync

            calls = []

            def hook(frame, event, arg):
                # Only trace call events
                if event == "call":
                    calls.append(frame.f_code.co_name)
                return None

            def inside_task():
                return 1

            def after_removal():
                return 1

            def task(p):
                # Suspend and resume before doing any work to ensure that the
                # hook survives a round trip through the event loop
                run_sync(p)
                inside_task()

            def install(name):
                getattr(sys, "set" + name)(hook)

            def remove(name):
                getattr(sys, "set" + name)(None)
        `);
        const task = pyodide.globals.get("task");
        const install = pyodide.globals.get("install");
        const remove = pyodide.globals.get("remove");
        try {
            install(hookName);
            const {promise, resolve} = Promise.withResolvers();
            const done = task.callPromising(promise);
            await sleep(20);
            resolve();
            await done;
            const sawInsideTask = pyodide.runPython("'inside_task' in calls");
            remove(hookName);
            pyodide.runPython("calls.clear()");
            pyodide.runPython("after_removal()");
            const sawAfterRemoval = pyodide.runPython("'after_removal' in calls");
            return { sawInsideTask, sawAfterRemoval };
        } finally {
            remove(hookName);
            task.destroy();
            install.destroy();
            remove.destroy();
        }
        """
    )
    assert result["sawInsideTask"]
    assert not result["sawAfterRemoval"]


@requires_jspi
def test_new_event_loop_inside_task(selenium):
    """A call that stack switches can create and drive its own event loop.

    WebLoop.__init__ registers itself as the running loop, which records it on
    the current thread state. A call runs on a thread state of its own, so a
    loop built there used to be registered only on a thread state that goes
    away when the call finishes. Its handles run on the event loop's thread
    state, where asyncio's enter_task() then refused to step the task with
    "loop ... is not the running loop", and the call hung forever. This is what
    pytest-asyncio does for every async test.
    """
    result = selenium.run_js(
        """
        pyodide.runPython(`
            import asyncio

            async def coro():
                await asyncio.sleep(0)
                return "ok"

            def task():
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                try:
                    return loop.run_until_complete(coro())
                finally:
                    loop.close()
        `);
        const task = pyodide.globals.get("task");
        const result = await Promise.race([
            task.callPromising(),
            new Promise((res) => setTimeout(() => res("<hung>"), 10000)),
        ]);
        task.destroy();
        return result;
        """
    )
    assert result == "ok"


@requires_jspi
def test_signal_handler_runs_inside_promising_task(selenium):
    """A signal detected by task bytecode runs its handler on that task."""
    result = selenium.run_js(
        """
        const M = pyodide._module;
        const SIGXCPU = 24;
        const signalAddress = M.__Py_emscripten_signal_in_memory >> 2;
        const clockAddress = M.__Py_emscripten_signal_clock >> 2;
        const oldClock = M.HEAP32[clockAddress];

        function deliverSignalNow() {
            M.HEAP32[signalAddress] = SIGXCPU;
            M.HEAP32[clockAddress] = 0;
        }

        pyodide.runPython(`
            import signal

            signal_hits = []
            old_sigxcpu_handler = signal.signal(
                signal.SIGXCPU, lambda signum, frame: signal_hits.append(signum)
            )

            def spin_until_signal(iterations):
                for iteration in range(iterations):
                    if signal_hits:
                        break
                return len(signal_hits), iteration
        `);
        const spin = pyodide.globals.get("spin_until_signal");
        try {
            pyodide.runPython("signal_hits.clear()")
            deliverSignalNow();
            const mainResult = spin(200000);
            const [mainHits, mainIteration] = mainResult.toJs();
            mainResult.destroy();

            pyodide.runPython("signal_hits.clear()")
            deliverSignalNow();
            const taskResult = await spin.callPromising(200000);
            const [taskHits, taskIteration] = taskResult.toJs();
            taskResult.destroy();

            // If the task missed the signal, this call on main_tstate dispatches
            // the stale pending signal before evaluating len(signal_hits).
            const hitsAfterTask = pyodide.runPython("len(signal_hits)");
            return {
                mainHits,
                mainIteration,
                taskHits,
                taskIteration,
                hitsAfterTask,
            };
        } finally {
            M.HEAP32[signalAddress] = 0;
            M.HEAP32[clockAddress] = oldClock;
            spin.destroy();
            pyodide.runPython(
                "_ = signal.signal(signal.SIGXCPU, old_sigxcpu_handler)"
            );
        }
        """
    )
    assert result["mainHits"] == 1
    assert result["mainIteration"] < 100
    assert result["taskHits"] == 1, (
        "signal handler did not run inside the promising task: "
        f"loop stopped at {result['taskIteration']}; "
        f"hits after restoring main_tstate: {result['hitsAfterTask']}"
    )
    assert result["taskIteration"] < 100
    assert result["hitsAfterTask"] == 1


@requires_jspi
def test_gc_with_evicted_suspended_task(selenium):
    """Walking every thread state's frames must not touch a suspended task's
    evicted argument stack.

    Regression test for https://github.com/pyodide/pyodide/issues/6464.

    Each time C calls into Python, _PyEval_EvalFrameDefault links an entry frame
    that lives on the wasm argument stack into the thread state's frame chain.
    When a task suspends, another task can take over its part of the argument
    stack, in which case StackState evicts the data to a copy. The incremental
    gc walks the frames of every thread state and used to follow the suspended
    task's chain into the overwritten memory.

    `first` suspends, `second` is placed directly below it and suspends deep in
    a chain of entry frames, then `first` resumes which evicts `second`. What
    ends up in second's old memory depends on the stack layout, so rather than
    hoping for a crash we fill the region with 0xff bytes. With the bug, the
    collector follows second's chain to its entry frame, which now consists
    entirely of 0xffffffff, and traps with a memory access out of bounds.
    """
    result = selenium.run_js(
        """
        const M = pyodide._module;
        pyodide.runPython(`
            import gc
            from pyodide.ffi import run_sync

            # __getattr__ is called from C, so each level puts an entry frame
            # on the argument stack.
            def nested(depth, then):
                if depth == 0:
                    return then()
                cls = type("G", (), {"__getattr__": lambda self, name: nested(depth - 1, then)})
                return getattr(cls(), "x")

            def first(p, corrupt):
                run_sync(p)
                corrupt()
                gc.collect(1)
                return "first done"

            def second(p, probe):
                def suspend():
                    probe()
                    return run_sync(p)
                return nested(4, suspend)
        `);
        const first = pyodide.globals.get("first");
        const second = pyodide.globals.get("second");
        const tick = () => new Promise((res) => setTimeout(res, 20));
        // Stack pointer just before second suspends. All of second's entry
        // frames are above this.
        let secondSp;
        const probe = () => { secondSp = M.stackSave(); };
        const corrupt = () => {
            // second has been evicted so nothing below first's current stack
            // pointer is live. Everything between here and secondSp used to be
            // second's data.
            const sp = M.stackSave();
            if (!(secondSp < sp)) {
                throw new Error(`unexpected stack layout: ${secondSp} >= ${sp}`);
            }
            M.HEAPU8.fill(0xff, secondSp, sp);
        };
        try {
            let releaseFirst, releaseSecond;
            const p1 = new Promise((res) => { releaseFirst = res; });
            const p2 = new Promise((res) => { releaseSecond = res; });
            const firstDone = first.callPromising(p1, corrupt);
            await tick();
            const secondDone = second.callPromising(p2, probe);
            await tick();
            releaseFirst();
            const firstResult = await firstDone;
            releaseSecond("second done");
            const secondResult = await secondDone;
            return { firstResult, secondResult };
        } finally {
            first.destroy();
            second.destroy();
        }
        """
    )
    assert result == {"firstResult": "first done", "secondResult": "second done"}


@requires_jspi
def test_trashcan_depth_survives_stack_switching(selenium):
    """Suspended deallocations must not share trashcan depth with other tasks."""
    result = selenium.run_js(
        """
        pyodide.runPython(`
            from weakref import ref
            from pyodide.ffi import run_sync

            class Node:
                __slots__ = ("next", "__weakref__")

                def __init__(self, next_node):
                    self.next = next_node

            def release_chain():
                head = Node(None)
                tail = ref(head)
                for _ in range(10_000):
                    head = Node(head)
                del head
                return tail() is None

            def pause_in_dealloc(gate, notify):
                resumed = False

                class Pausing:
                    def __del__(self):
                        nonlocal resumed
                        notify()
                        run_sync(gate)
                        resumed = True

                obj = Pausing()
                del obj
                assert resumed
                return release_chain()
        `);

        const pause = pyodide.globals.get("pause_in_dealloc");
        const releaseChain = pyodide.globals.get("release_chain");
        let resume, notify;

        const gate = new Promise((resolve) => { resume = resolve; });
        const entered = new Promise((resolve) => { notify = resolve; });
        const done = pause.callPromising(gate, notify);

        try {
            await Promise.race([
                entered,
                done.then(() => {
                    throw new Error("Task finished without suspending");
                }),
            ]);

            const ambient = releaseChain();
            const otherTask = await releaseChain.callPromising();

            resume();
            const resumed = await done;

            return { ambient, otherTask, resumed };
        } finally {
            resume();
            await done.catch(() => {});
            pause.destroy();
            releaseChain.destroy();
        }
        """
    )
    assert result == {
        "ambient": True,
        "otherTask": True,
        "resumed": True,
    }
