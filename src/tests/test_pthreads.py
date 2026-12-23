"""Tests for the experimental pthreads build (PYODIDE_PTHREADS=1 make).

See docs/development/pthreads-prototype.md. Skipped for the default build.

The test body runs on the main thread, which blocks in join(). A thread past
the preallocated pool (-sPTHREAD_POOL_SIZE=8) only starts when the main thread
returns to the event loop, so the tests stay below the pool size.
"""

import pytest
from pytest_pyodide import run_in_pyodide

from conftest import PYODIDE_PTHREADS, requires_jspi

pytestmark = pytest.mark.skipif(
    not PYODIDE_PTHREADS, reason="needs a PYODIDE_PTHREADS=1 build"
)


@run_in_pyodide
def test_pthreads_enabled(selenium):
    import sys

    assert sys._emscripten_info.pthreads  # type: ignore[attr-defined]


@run_in_pyodide
def test_thread_start_join(selenium):
    import threading

    idents = []
    t = threading.Thread(target=lambda: idents.append(threading.get_ident()))
    t.start()
    t.join()
    assert len(idents) == 1
    assert idents[0] != threading.get_ident()


@run_in_pyodide
def test_lock_contention(selenium):
    import threading

    lock = threading.Lock()
    count = 0

    def work():
        nonlocal count
        for _ in range(20_000):
            with lock:
                count += 1

    threads = [threading.Thread(target=work) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert count == 80_000


@run_in_pyodide
def test_thread_pool_executor(selenium):
    import threading
    from concurrent.futures import ThreadPoolExecutor

    def work(n):
        return n * n, threading.get_ident()

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(work, range(40)))
    assert [r[0] for r in results] == [n * n for n in range(40)]
    assert threading.get_ident() not in {r[1] for r in results}


@run_in_pyodide
def test_queue_and_thread_local(selenium):
    import queue
    import threading

    tasks: queue.Queue[int | None] = queue.Queue()
    done: queue.Queue[tuple[int, int]] = queue.Queue()
    local = threading.local()

    def worker():
        local.total = 0
        while (item := tasks.get()) is not None:
            local.total += item
        done.put((threading.get_ident(), local.total))

    threads = [threading.Thread(target=worker) for _ in range(3)]
    for t in threads:
        t.start()
    for i in range(300):
        tasks.put(i)
    for _ in threads:
        tasks.put(None)
    for t in threads:
        t.join()
    totals = [done.get_nowait() for _ in threads]
    assert sum(total for _, total in totals) == sum(range(300))
    assert not hasattr(local, "total")


@run_in_pyodide
def test_exception_in_thread(selenium):
    import threading

    seen = []
    orig = threading.excepthook
    threading.excepthook = lambda args: seen.append(args.exc_type)
    try:
        t = threading.Thread(target=lambda: 1 / 0)
        t.start()
        t.join()
    finally:
        threading.excepthook = orig
    assert seen == [ZeroDivisionError]


@run_in_pyodide
def test_call_trampoline_in_thread(selenium):
    """C functions of every calling convention work on a spawned thread.

    Calls with METH_NOARGS, METH_O, METH_VARARGS | METH_KEYWORDS and getset
    descriptors go through the Emscripten call trampoline, which needs a table
    entry in every thread.
    """
    import threading

    def work():
        d = dict(a=1)
        return (
            "abc".upper(),  # METH_NOARGS
            len([1, 2, 3]),  # METH_O
            d.get("a"),  # METH_FASTCALL
            int.__new__(int, "7"),  # tp_new, METH_VARARGS | METH_KEYWORDS
            (3 + 4j).imag,  # member descriptor
            work.__name__,  # getset descriptor
            sorted([3, 1, 2], key=lambda x: -x),
        )

    result = []
    t = threading.Thread(target=lambda: result.append(work()))
    t.start()
    t.join()
    assert result == [work()]


@requires_jspi
@run_in_pyodide
def test_stack_switch_through_call_trampoline(selenium):
    """JSPI can suspend through a trampolined C call on the main thread.

    This fails with the JS fallback trampoline, because JSPI cannot suspend
    through a JS frame.
    """
    from js import sleep
    from pyodide.ffi import run_sync

    def gen():
        for i in range(3):
            run_sync(sleep(1))
            yield i

    result: list[int] = []
    result.extend(gen())  # list.extend is METH_O
    assert result == [0, 1, 2]


@pytest.mark.requires_dynamic_linking
@run_in_pyodide(packages=["test-buffer"])
def test_import_extension_module_in_thread(selenium_standalone):
    """dlopen on a spawned thread, then use the module from the main thread."""
    import sys
    import threading

    assert "buffer_test" not in sys.modules
    errors = []

    def work():
        try:
            from buffer_test import ZeroDBuffer

            buf = ZeroDBuffer("B", bytes([130]))
            assert memoryview(buf).tobytes() == bytes([130])
        except Exception as e:
            errors.append(e)

    t = threading.Thread(target=work)
    t.start()
    t.join()
    assert not errors

    from buffer_test import ZeroDBuffer

    buf = ZeroDBuffer("B", bytes([131]))
    assert memoryview(buf).tobytes() == bytes([131])


@pytest.mark.requires_dynamic_linking
@run_in_pyodide(packages=["test-buffer"])
def test_import_extension_module_while_thread_runs(selenium_standalone):
    """dlopen on the main thread while another thread runs Python code.

    The running thread has to load the library into its own table too.
    """
    import sys
    import threading

    assert "buffer_test" not in sys.modules
    started = threading.Event()
    stop = threading.Event()
    results = []

    def work():
        started.set()
        n = 0
        while not stop.is_set():
            n += 1
        # The module was loaded by the main thread while this thread ran.
        buf = sys.modules["buffer_test"].ZeroDBuffer("B", bytes([132]))
        results.append(memoryview(buf).tobytes())

    t = threading.Thread(target=work)
    t.start()
    started.wait()
    import buffer_test  # noqa: F401

    stop.set()
    t.join()
    assert results == [bytes([132])]


def test_long_ascii_string_to_js(selenium):
    """Browsers refuse TextDecoder.decode() on a view of shared memory."""
    assert selenium.run_js("return pyodide.runPython(`'a' * 100`);") == "a" * 100


@run_in_pyodide
def test_poll_in_thread_while_main_thread_blocks(selenium):
    """The selectors module calls poll() with no fds when it is imported."""
    import select
    import threading

    results = []
    t = threading.Thread(
        target=lambda: results.append(select.poll().poll(0)), daemon=True
    )
    t.start()
    t.join(10)
    assert results == [[]]


@run_in_pyodide
def test_ffi_from_thread_raises(selenium):
    """The JS side of the FFI only exists on the main thread."""
    import threading

    import js

    errors = []

    def work():
        try:
            js.eval("1 + 1")
        except RuntimeError as e:
            errors.append(str(e))

    t = threading.Thread(target=work)
    t.start()
    t.join()
    assert errors == ["JavaScript objects can only be used from the main thread"]
    # The main thread is not affected.
    assert js.eval("1 + 1") == 2


@run_in_pyodide
def test_interpreter_pool_executor(selenium):
    """Each worker is a thread with its own interpreter and its own GIL."""
    import hashlib
    from concurrent.futures import InterpreterPoolExecutor

    def work(n):
        import hashlib

        return hashlib.sha256(bytes(n)).hexdigest()

    with InterpreterPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(work, range(4)))
    assert results == [hashlib.sha256(bytes(n)).hexdigest() for n in range(4)]


@run_in_pyodide
def test_subinterpreter_queue(selenium):
    from concurrent import interpreters

    queue = interpreters.create_queue()
    interp = interpreters.create()
    interp.prepare_main(queue=queue)
    t = interp.call_in_thread(exec, "queue.put(sum(range(1000)))")
    t.join()
    assert queue.get(timeout=10) == 499500
    interp.close()


@run_in_pyodide
def test_subinterpreter_threads(selenium):
    from concurrent import interpreters

    def work():
        import threading

        out = []
        threads = [
            threading.Thread(target=lambda i=i: out.append(i * i)) for i in range(4)
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        return sorted(out)

    interp = interpreters.create()
    assert interp.call(work) == [0, 1, 4, 9]
    interp.close()


@run_in_pyodide
def test_subinterpreter_cannot_use_ffi(selenium):
    """The FFI modules are single-phase init: only the main interpreter."""
    from concurrent import interpreters

    import pytest

    interp = interpreters.create()
    with pytest.raises(interpreters.ExecutionFailed, match="subinterpreters"):
        interp.exec("import _pyodide_core")
    interp.close()
