import pytest
from pytest_pyodide.decorator import run_in_pyodide


def run_with_resolve(selenium, code):
    selenium.run_js(
        f"""
        try {{
            let promise = new Promise((resolve) => self.resolve = resolve);
            pyodide.runPython({code!r});
            await promise;
        }} finally {{
            delete self.resolve;
        }}
        """
    )


def test_asyncio_sleep(selenium):
    # test asyncio.sleep
    run_with_resolve(
        selenium,
        """
        import asyncio
        from js import resolve
        async def sleep_task():
            print('start sleeping for 1s')
            await asyncio.sleep(1)
            print('sleeping done')
            resolve()
        asyncio.ensure_future(sleep_task())
        None
        """,
    )


def test_asyncio_sleep_overflowing_delay(selenium):
    @run_in_pyodide
    async def test(selenium):
        import asyncio

        import pytest

        task = asyncio.ensure_future(asyncio.sleep(1e9))
        await asyncio.sleep(0.1)
        assert not task.done()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    test(selenium)
    assert "TimeoutOverflowWarning" not in selenium.logs


@run_in_pyodide
async def test_call_later_skips_scheduling_for_infinite_delay(selenium):
    import asyncio
    import math

    from pyodide import webloop

    scheduled = []
    orig_scheduleCallback = webloop.scheduleCallback  # type: ignore[attr-defined]
    webloop.scheduleCallback = lambda cb, ms: scheduled.append(ms)  # type: ignore[attr-defined]
    try:
        loop = asyncio.get_event_loop()
        # math.inf must never be scheduled; a finite overflow still clamps.
        h = loop.call_later(math.inf, lambda: None)
        assert scheduled == []
        assert not h.cancelled()

        loop.call_later(1e9, lambda: None)
        assert scheduled == [webloop._MAX_TIMEOUT_MS]
    finally:
        webloop.scheduleCallback = orig_scheduleCallback  # type: ignore[attr-defined]


@run_in_pyodide
async def test_call_later_negative_delay(selenium):
    import asyncio

    loop = asyncio.get_event_loop()
    fut = loop.create_future()
    loop.call_later(-1, fut.set_result, "later")
    assert await fut == "later"

    fut = loop.create_future()
    loop.call_at(loop.time() - 1, fut.set_result, "at")
    assert await fut == "at"


def test_cancel_handle(selenium_standalone_refresh):
    selenium_standalone_refresh.run_js(
        """
        await pyodide.runPythonAsync(`
            import asyncio
            loop = asyncio.get_event_loop()
            exc = []
            def exception_handler(loop, context):
                exc.append(context)
            loop.set_exception_handler(exception_handler)
            try:
                await asyncio.wait_for(asyncio.sleep(1), 2)
            finally:
                loop.set_exception_handler(None)
            assert not exc
        `);
        """
    )


@run_in_pyodide
async def test_new_event_loop_does_not_replace_running_loop(selenium_standalone):
    import asyncio

    startup_loop = asyncio.get_event_loop()
    running_at_start = asyncio.events._get_running_loop()

    assert running_at_start is startup_loop

    new_loop = asyncio.new_event_loop()
    running_after_new = asyncio.events._get_running_loop()

    assert new_loop is not startup_loop
    assert running_after_new is startup_loop
    assert asyncio.get_event_loop() is startup_loop

    new_loop.close()

    assert asyncio.events._get_running_loop() is startup_loop
    assert asyncio.get_event_loop() is startup_loop


def test_cancel_unhandled(selenium):
    @run_in_pyodide
    async def test(selenium):
        import asyncio

        loop = asyncio.get_running_loop()

        async def f():
            await asyncio.sleep(1)

        t = loop.create_task(f())
        print("done:", t.done())
        print("cancel:", t.cancel())
        await asyncio.sleep(2)

    test(selenium)
    assert "CancelledError" not in selenium.logs


def test_return_result(selenium):
    # test return result
    run_with_resolve(
        selenium,
        """
        from js import resolve
        async def foo(arg):
            return arg

        def check_result(fut):
            result = fut.result()
            if result == 998:
                resolve()
            else:
                raise Exception(f"Unexpected result {result!r}")
        import asyncio
        fut = asyncio.ensure_future(foo(998))
        fut.add_done_callback(check_result)

        """,
    )


def test_capture_exception(selenium):
    run_with_resolve(
        selenium,
        """
        from unittest import TestCase
        raises = TestCase().assertRaises
        from js import resolve
        class MyException(Exception):
            pass
        async def foo(arg):
            raise MyException('oops')

        def capture_exception(fut):
            with raises(MyException):
                fut.result()
            resolve()
        import asyncio
        fut = asyncio.ensure_future(foo(998))
        fut.add_done_callback(capture_exception)
        """,
    )


def test_await_js_promise(selenium):
    run_with_resolve(
        selenium,
        """
        from js import fetch, resolve
        async def fetch_task():
            print('fetching data...')
            result = await fetch('console.html')
            resolve()
        import asyncio
        asyncio.ensure_future(fetch_task())
        None
        """,
    )


def test_call_soon(selenium):
    run_with_resolve(
        selenium,
        """
        from js import resolve
        def foo(arg):
            if arg == 'bar':
                resolve()
            else:
                raise Exception("Expected arg == 'bar'...")
        import asyncio
        asyncio.get_event_loop().call_soon(foo, 'bar')
        None
        """,
    )


def test_contextvars(selenium):
    run_with_resolve(
        selenium,
        """
        from js import resolve
        import contextvars
        request_id = contextvars.ContextVar('Id of request.')
        request_id.set(123)
        ctx = contextvars.copy_context()
        request_id.set(456)
        def func_ctx():
            if request_id.get() == 123:
                resolve()
            else:
                raise Exception(f"Expected request_id.get() == '123', got {request_id.get()!r}")
        import asyncio
        asyncio.get_event_loop().call_soon(func_ctx, context=ctx)
        None
        """,
    )


def test_asyncio_exception(selenium):
    run_with_resolve(
        selenium,
        """
        from unittest import TestCase
        raises = TestCase().assertRaises
        from js import resolve
        async def dummy_task():
            raise ValueError("oops!")
        async def capture_exception():
            with raises(ValueError):
                await dummy_task()
            resolve()
        import asyncio
        asyncio.ensure_future(capture_exception())
        None
        """,
    )


@pytest.mark.skip_pyproxy_check
def test_run_in_executor(selenium):
    # If run_in_executor tries to actually use ThreadPoolExecutor, it will throw
    # an error since we can't start threads
    selenium.run_js(
        """
        pyodide.runPythonAsync(`
            from concurrent.futures import ThreadPoolExecutor
            import asyncio
            def f():
                return 5
            result = await asyncio.get_event_loop().run_in_executor(ThreadPoolExecutor(), f)
            assert result == 5
        `);
        """
    )


def test_webloop_exception_handler(selenium_standalone_refresh):
    selenium = selenium_standalone_refresh
    selenium.run_async(
        """
        import asyncio
        async def test():
            raise Exception("test")
        asyncio.ensure_future(test())
        await asyncio.sleep(0.2)
        """
    )
    assert "Unhandled exception in event loop" in selenium.logs
    assert "Exception: test" in selenium.logs
    try:
        selenium.run_js(
            """
            pyodide.runPython(`
                import asyncio
                loop = asyncio.get_event_loop()
                exc = []
                def exception_handler(loop, context):
                    exc.append(context)
                loop.set_exception_handler(exception_handler)

                async def test():
                    raise Exception("blah")
                asyncio.ensure_future(test());
                1
            `);
            await sleep(100)
            pyodide.runPython(`
                assert exc[0]["exception"].args[0] == "blah"
            `)
            """
        )
    finally:
        selenium.run("loop.set_exception_handler(None)")


@pytest.mark.asyncio
async def test_pyodide_future():
    import asyncio

    from pyodide.webloop import PyodideFuture

    fut: PyodideFuture[int]

    fut = PyodideFuture()
    increment = lambda x: x + 1
    tostring = repr

    def raises(x):
        raise Exception(x)

    rf = fut.then(increment).then(increment)
    fut.set_result(5)
    assert await rf == 7

    e = Exception("oops")
    fut = PyodideFuture()
    rf = fut.then(increment, tostring)
    fut.set_exception(e)
    assert await rf == repr(e)

    e = Exception("oops")
    fut = PyodideFuture()
    rf = fut.catch(tostring)
    fut.set_exception(e)
    assert await rf == repr(e)

    async def f(x):
        await asyncio.sleep(0.1)
        return x + 1

    fut = PyodideFuture()
    rf = fut.then(f)

    fut.set_result(6)
    assert await rf == 7

    fut = PyodideFuture()
    rf = fut.then(raises)
    fut.set_result(6)
    try:
        await rf
    except Exception:
        pass
    assert repr(rf.exception()) == repr(Exception(6))

    x = 0

    def incx():
        nonlocal x
        x += 1

    fut = PyodideFuture()
    rf = fut.then(increment).then(increment).finally_(incx).finally_(incx)
    assert x == 0
    fut.set_result(5)
    await rf
    assert x == 2

    fut = PyodideFuture()
    rf = fut.then(increment).then(increment).finally_(incx).finally_(incx)
    fut.set_exception(e)
    try:
        await rf
    except Exception:
        pass
    assert x == 4

    async def f1(x):
        if x == 0:
            return 7
        await asyncio.sleep(0.1)
        return f1(x - 1)

    fut = PyodideFuture()
    rf = fut.then(f1)
    fut.set_result(3)
    assert await rf == 7

    async def f2():
        await asyncio.sleep(0.1)
        raise e

    fut = PyodideFuture()
    rf = fut.finally_(f2)
    fut.set_result(3)
    try:
        await rf
    except Exception:
        pass
    assert rf.exception() == e

    fut = PyodideFuture()
    rf = fut.finally_(f2)
    fut.set_exception(Exception("oops!"))
    try:
        await rf
    except Exception:
        pass
    assert rf.exception() == e

    # Cancelling the source future must propagate to chained futures rather
    # than leaving them pending forever (gh-XXXX).
    fut = PyodideFuture()
    rf = fut.then(increment)
    fut.cancel()
    with pytest.raises(asyncio.CancelledError):
        await rf

    ran = 0

    def incran():
        nonlocal ran
        ran += 1

    fut = PyodideFuture()
    rf = fut.finally_(incran)
    fut.cancel()
    with pytest.raises(asyncio.CancelledError):
        await rf
    # finally_ still runs on cancellation, then propagates the cancellation.
    assert ran == 1


@run_in_pyodide
async def test_pyodide_future2(selenium):
    from js import fetch
    from pyodide.ffi import JsFetchResponse, JsProxy

    async def get_json(x: JsFetchResponse) -> JsProxy:
        return await x.json()

    def get_name(x: JsProxy) -> str:
        return x.info.name  # type:ignore[attr-defined]

    url = "https://pypi.org/pypi/pytest/json"
    b = fetch(url).then(get_json)
    name = await b.then(get_name)
    assert name == "pytest"


@run_in_pyodide
async def test_pyodide_task(selenium):
    from asyncio import Future, ensure_future, sleep

    async def taskify(fut):
        return await fut

    def do_the_thing():
        d = dict(
            did_onresolve=None,
            did_onreject=None,
            did_onfinally=False,
        )
        f: Future[int] = Future()
        t = ensure_future(taskify(f))
        t.then(
            lambda v: d.update(did_onresolve=v), lambda e: d.update(did_onreject=e)
        ).finally_(lambda: d.update(did_onfinally=True))
        return f, d

    f, d = do_the_thing()
    f.set_result(7)
    await sleep(0.1)
    assert d == dict(
        did_onresolve=7,
        did_onreject=None,
        did_onfinally=True,
    )

    f, d = do_the_thing()
    e = Exception("Oops!")
    f.set_exception(e)
    assert d == dict(
        did_onresolve=None,
        did_onreject=None,
        did_onfinally=False,
    )
    await sleep(0.1)
    assert d == dict(
        did_onresolve=None,
        did_onreject=e,
        did_onfinally=True,
    )


@run_in_pyodide
async def test_inprogress(selenium):
    import asyncio

    from pyodide.webloop import WebLoop

    loop: WebLoop = asyncio.get_event_loop()  # type: ignore[assignment]
    loop._in_progress = 0

    ran_no_in_progress_handler = False

    def _no_in_progress_handler():
        nonlocal ran_no_in_progress_handler
        ran_no_in_progress_handler = True

    ran_keyboard_interrupt_handler = False

    def _keyboard_interrupt_handler():
        print("_keyboard_interrupt_handler")
        nonlocal ran_keyboard_interrupt_handler
        ran_keyboard_interrupt_handler = True

    system_exit_code = None

    def _system_exit_handler(exit_code):
        nonlocal system_exit_code
        system_exit_code = exit_code

    try:
        loop._no_in_progress_handler = _no_in_progress_handler
        loop._keyboard_interrupt_handler = _keyboard_interrupt_handler
        loop._system_exit_handler = _system_exit_handler

        fut = loop.create_future()

        async def temp():
            await fut

        fut2 = asyncio.ensure_future(temp())
        await asyncio.sleep(0)
        assert loop._in_progress == 2
        fut.set_result(0)
        await fut2

        assert loop._in_progress == 0
        assert ran_no_in_progress_handler
        assert not ran_keyboard_interrupt_handler
        assert not system_exit_code

        ran_no_in_progress_handler = False

        fut = loop.create_future()

        async def temp():
            await fut

        fut2 = asyncio.ensure_future(temp())
        assert loop._in_progress == 2
        fut.set_exception(KeyboardInterrupt())
        try:
            await fut2
        except KeyboardInterrupt:
            pass

        assert loop._in_progress == 0
        assert ran_no_in_progress_handler
        assert ran_keyboard_interrupt_handler
        assert not system_exit_code  # type: ignore[unreachable]

        ran_no_in_progress_handler = False
        ran_keyboard_interrupt_handler = False

        fut = loop.create_future()

        async def temp():
            await fut

        fut2 = asyncio.ensure_future(temp())
        assert loop._in_progress == 2
        fut.set_exception(SystemExit(2))
        try:
            await fut2
        except SystemExit:
            pass
        assert loop._in_progress == 0
        assert ran_no_in_progress_handler
        assert not ran_keyboard_interrupt_handler
        assert system_exit_code == 2

        ran_no_in_progress_handler = False
        system_exit_code = None

    finally:
        loop._in_progress = 1
        loop._no_in_progress_handler = None
        loop._keyboard_interrupt_handler = None
        loop._system_exit_handler = None


@run_in_pyodide
async def test_zero_timeout(selenium):
    import asyncio
    import time

    now = time.time()

    for _ in range(1000):
        await asyncio.sleep(0)

    done = time.time()
    elapsed = done - now

    # Very rough check, we hope it's less than 4s (1000 * 4ms [setTimeout delay in most browsers])
    assert elapsed < 4, f"elapsed: {elapsed}s"


@run_in_pyodide
async def test_create_task_context(selenium):
    import asyncio as aio
    from contextvars import ContextVar, copy_context

    cvar = ContextVar("test_create_task_context", default=0)
    cvar.set(1)
    ctx_with_1 = copy_context()
    cvar.set(2)

    async def get_cvar() -> int:
        return cvar.get()

    assert await get_cvar() == 2  # Sanity check

    task = aio.create_task(get_cvar(), context=ctx_with_1)
    assert await task == 1


@run_in_pyodide
async def test_shutdown_closes_gens(selenium):
    """shutdown_asyncgens() closes all active async generators."""
    import asyncio

    loop = asyncio.get_running_loop()

    closed = set()

    async def ag(name):
        try:
            yield name
        finally:
            closed.add(name)

    g1 = ag("g1")
    g2 = ag("g2")
    assert await g1.__anext__() == "g1"
    assert await g2.__anext__() == "g2"
    assert closed == set()

    await loop.shutdown_asyncgens()
    assert closed == {"g1", "g2"}


@run_in_pyodide
async def test_shutdown_idempotent(selenium):
    """Multiple shutdown_asyncgens() calls are safe and do nothing after first call."""
    import asyncio

    loop = asyncio.get_running_loop()

    closed = []

    async def ag(name):
        try:
            yield name
        finally:
            closed.append(name)

    g = ag("g")
    assert await g.__anext__() == "g"

    await loop.shutdown_asyncgens()
    assert closed == ["g"]

    await loop.shutdown_asyncgens()
    assert closed == ["g"]


@run_in_pyodide
async def test_shutdown_with_cancelled_tasks(selenium):
    """Async generators in cancelled tasks are finalized by shutdown_asyncgens."""
    import asyncio

    loop = asyncio.get_running_loop()

    finalized_gens = set()

    async def ag(name):
        try:
            await asyncio.sleep(10)
            yield
        finally:
            finalized_gens.add(name)

    async def run_ag(name):
        async for _ in ag(name):
            pass

    task1 = loop.create_task(run_ag("g1"))
    task2 = loop.create_task(run_ag("g2"))

    await asyncio.sleep(0)

    task1.cancel()
    task2.cancel()

    assert finalized_gens == set(), "Generator was finalized prematurely."

    await loop.shutdown_asyncgens()

    assert finalized_gens == {"g1", "g2"}, (
        "Not all generators in cancelled tasks were finalized."
    )


@run_in_pyodide
async def test_warning_after_shutdown(selenium):
    """Creating generators after shutdown emits ResourceWarning."""
    import asyncio
    import warnings

    loop = asyncio.get_running_loop()

    await loop.shutdown_asyncgens()

    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always", ResourceWarning)

        async def ag():
            yield 1

        g = ag()
        await g.__anext__()
        await g.aclose()

    assert any(issubclass(warn.category, ResourceWarning) for warn in w)


@run_in_pyodide
async def test_create_task_with_task_factory(selenium):
    import asyncio

    loop = asyncio.get_event_loop()
    calls = []

    def factory(loop, coro, **kwargs):
        calls.append(kwargs)
        return asyncio.Task(coro, loop=loop, **kwargs)

    async def f():
        return 7

    loop.set_task_factory(factory)
    try:
        task = loop.create_task(f(), name="my task")
        assert await task == 7
        assert task.get_name() == "my task"
        assert calls == [{"name": "my task"}]
    finally:
        loop.set_task_factory(None)


@run_in_pyodide
async def test_eager_task_factory(selenium):
    import asyncio

    loop = asyncio.get_event_loop()
    started = []

    async def f():
        started.append(True)
        return 7

    loop.set_task_factory(asyncio.eager_task_factory)
    try:
        task = loop.create_task(f(), name="eager")
        # An eager task starts running in create_task
        assert started == [True]
        assert await task == 7
        assert task.get_name() == "eager"
    finally:
        loop.set_task_factory(None)


@run_in_pyodide
async def test_create_task_eager_start(selenium):
    import asyncio

    loop = asyncio.get_event_loop()
    started = []

    async def f():
        started.append(True)
        return 7

    task = loop.create_task(f(), eager_start=True)
    # An eager task starts running in create_task
    assert started == [True]
    assert await task == 7


def test_cannot_block_does_not_run_coroutine(selenium):
    """If run_until_complete(), asyncio.run() or asyncio.Runner.run() cannot
    block, they raise and do not leave the coroutine running in the background.

    A synchronous call from JavaScript can never stack switch, so this covers
    runtimes with and without JSPI.
    """
    result = selenium.run_js(
        """
        pyodide.runPython(`
            import asyncio

            ran = []
            raised = []
            coros = []

            async def main(name):
                ran.append(name)

            def attempt(name, f):
                coro = main(name)
                coros.append(coro)
                try:
                    f(coro)
                except RuntimeError:
                    raised.append(name)

            attempt(
                "run_until_complete",
                lambda coro: asyncio.get_event_loop().run_until_complete(coro),
            )
            attempt("run", lambda coro: asyncio.run(coro))
            attempt(
                "run with loop_factory",
                lambda coro: asyncio.run(coro, loop_factory=asyncio.new_event_loop),
            )
            attempt("Runner.run", lambda coro: asyncio.Runner().run(coro))
        `);
        await sleep(50);
        const res = pyodide.runPython(`
            # Avoid "coroutine was never awaited" warnings
            for coro in coros:
                coro.close()
            [ran, raised]
        `);
        const result = res.toJs();
        res.destroy();
        return result;
        """
    )
    assert result == [
        [],
        ["run_until_complete", "run", "run with loop_factory", "Runner.run"],
    ]


def test_callback_restores_running_loop(selenium):
    """A loop is the running loop and has its async generator hooks installed
    only while it runs a callback. Afterwards the main loop is back in place
    and there are no async generator hooks, like before anything ran."""
    result = selenium.run_js(
        """
        pyodide.runPython(`
            import asyncio
            import sys

            main_loop = asyncio.get_event_loop()
            other_loop = asyncio.new_event_loop()
            hooks_before = sys.get_asyncgen_hooks()
            during = []

            def callback(loop):
                during.append(asyncio._get_running_loop() is loop)
                during.append(
                    sys.get_asyncgen_hooks().firstiter
                    == loop._asyncgen_firstiter_hook
                )

            handles = [
                other_loop.call_soon(callback, other_loop),
                main_loop.call_soon(callback, main_loop),
            ]
        `);
        await sleep(50);
        const res = pyodide.runPython(`
            [
                during,
                asyncio._get_running_loop() is main_loop,
                list(hooks_before),
                list(sys.get_asyncgen_hooks()),
            ]
        `);
        const result = res.toJs();
        res.destroy();
        return result;
        """
    )
    assert result == [[True, True, True, True], True, [None, None], [None, None]]


@run_in_pyodide
async def test_close(selenium):
    import asyncio

    import pytest

    main_loop = asyncio.get_running_loop()
    loop = asyncio.new_event_loop()
    ran = []

    async def coro():
        ran.append("task")

    assert not loop.is_closed()
    loop.call_soon(ran.append, "call_soon")
    loop.call_later(0.01, ran.append, "call_later")
    loop.close()
    assert loop.is_closed()

    # A closed loop refuses new work...
    with pytest.raises(RuntimeError, match="Event loop is closed"):
        loop.call_soon(ran.append, "call_soon after close")
    c = coro()
    with pytest.raises(RuntimeError, match="Event loop is closed"):
        loop.create_task(c)
    with pytest.raises(RuntimeError, match="Event loop is closed"):
        loop.run_until_complete(c)
    c.close()

    # ...and drops the callbacks that it had not run yet.
    await asyncio.sleep(0.05)
    assert ran == []

    # The loop that Pyodide starts with ignores close()
    main_loop.close()
    assert not main_loop.is_closed()
    assert await main_loop.create_task(asyncio.sleep(0, "still running"))
