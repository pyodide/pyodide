import pytest
from pytest_pyodide import run_in_pyodide


@run_in_pyodide
async def test_set_timeout_succeeded(selenium):
    success = False

    def foo():
        nonlocal success
        success = True

    import asyncio

    from pyodide.ffi.wrappers import set_timeout

    set_timeout(foo, 500)
    await asyncio.sleep(1)

    assert success


@run_in_pyodide
async def test_clear_timeout_succeeded(selenium):
    success = False

    def foo():
        nonlocal success
        success = True

    import asyncio

    from pyodide.ffi.wrappers import clear_timeout, set_timeout

    timeout_id = set_timeout(foo, 500)
    await asyncio.sleep(0.2)
    clear_timeout(timeout_id)

    assert not success


@run_in_pyodide
async def test_clear_timeout_destroyable_noop(selenium):
    success = False

    def foo():
        nonlocal success
        success = True

    import asyncio

    from pyodide.ffi.wrappers import clear_timeout, set_timeout

    timeout_id = set_timeout(foo, 500)
    await asyncio.sleep(1)
    # This shouldn't crash
    clear_timeout(timeout_id)

    assert success


@run_in_pyodide
async def test_start_multiple_timeouts_and_clear_one(selenium):
    success1 = False
    success2 = False
    success3 = False

    def foo1():
        nonlocal success1
        success1 = True

    def foo2():
        nonlocal success2
        success2 = True

    def foo3():
        nonlocal success3
        success3 = True

    import asyncio

    from pyodide.ffi.wrappers import clear_timeout, set_timeout

    timeout_id1 = set_timeout(foo1, 500)
    timeout_id2 = set_timeout(foo2, 500)
    set_timeout(foo3, 500)

    clear_timeout(timeout_id1)
    clear_timeout(timeout_id2)

    await asyncio.sleep(1)

    assert not success1
    assert not success2
    assert success3


@run_in_pyodide
async def test_set_interval_succeeded(selenium):
    num_times_ran = 0

    def foo():
        nonlocal num_times_ran
        num_times_ran += 1

    import asyncio

    from pyodide.ffi.wrappers import clear_interval, set_interval

    interval_id = set_interval(foo, 300)
    await asyncio.sleep(1)

    assert num_times_ran == 3

    clear_interval(interval_id)


@run_in_pyodide
async def test_clear_interval_succeeded(selenium):
    num_times_ran = 0

    def foo():
        nonlocal num_times_ran
        num_times_ran += 1

    import asyncio

    from pyodide.ffi.wrappers import clear_interval, set_interval

    interval_id = set_interval(foo, 500)
    await asyncio.sleep(0.2)
    clear_interval(interval_id)

    assert num_times_ran == 0


@run_in_pyodide
async def test_start_multiple_intervals_and_clear_one(selenium):
    num_times_ran_1 = 0
    num_times_ran_2 = 0
    num_times_ran_3 = 0

    def foo1():
        nonlocal num_times_ran_1
        num_times_ran_1 += 1

    def foo2():
        nonlocal num_times_ran_2
        num_times_ran_2 += 1

    def foo3():
        nonlocal num_times_ran_3
        num_times_ran_3 += 1

    import asyncio

    from pyodide.ffi.wrappers import clear_interval, set_interval

    interval_id1 = set_interval(foo1, 300)
    interval_id2 = set_interval(foo2, 300)
    interval_id3 = set_interval(foo3, 300)

    clear_interval(interval_id1)
    clear_interval(interval_id2)

    await asyncio.sleep(1)

    assert num_times_ran_1 == 0
    assert num_times_ran_2 == 0
    assert num_times_ran_3 == 3

    clear_interval(interval_id3)


@pytest.fixture
def create_dom_mock_code():
    return """
        class MockObject {
          constructor() {
            this.listeners = {};
          }
          addEventListener(event, handler) {
            const listeners = (this.listeners[event] ??= []);
            listeners.push(handler);
          }
          removeEventListener(event, handler) {
            const listeners = (this.listeners[event] ??= []);
            const idx = listeners.indexOf(handler);
            if (idx >= 0) {
              listeners.splice(idx, 1);
            }
          }
          triggerEvent(event) {
            const listeners = (this.listeners[event] ??= []);
            for (const handler of listeners) {
              handler({});
            }
          }
        }
        new MockObject();
        """


@run_in_pyodide
async def test_trigger_event_listener(selenium, create_dom_mock_code):
    from pyodide.code import run_js

    x = run_js(create_dom_mock_code)
    triggered = False

    def foo(obj):
        nonlocal triggered
        triggered = True

    from pyodide.ffi.wrappers import add_event_listener, remove_event_listener

    add_event_listener(x, "click", foo)
    x.triggerEvent("click")

    assert triggered

    remove_event_listener(x, "click", foo)


@run_in_pyodide
async def test_remove_event_listener(selenium, create_dom_mock_code):
    from pyodide.code import run_js

    x = run_js(create_dom_mock_code)
    triggered = False

    def foo(obj):
        nonlocal triggered
        triggered = True

    from pyodide.ffi.wrappers import add_event_listener, remove_event_listener

    add_event_listener(x, "click", foo)
    remove_event_listener(x, "click", foo)
    x.triggerEvent("click")
    assert not triggered


@run_in_pyodide
async def test_trigger_some_of_multiple_event_listeners(selenium, create_dom_mock_code):
    from pyodide.code import run_js

    x = run_js(create_dom_mock_code)
    triggered1 = False
    triggered2 = False
    triggered3 = False

    def foo1(obj):
        nonlocal triggered1
        triggered1 = True

    def foo2(obj):
        nonlocal triggered2
        triggered2 = True

    def foo3(obj):
        nonlocal triggered3
        triggered3 = True

    from pyodide.ffi.wrappers import add_event_listener, remove_event_listener

    add_event_listener(x, "click", foo1)
    add_event_listener(x, "click", foo2)
    add_event_listener(x, "click", foo3)

    remove_event_listener(x, "click", foo1)
    x.triggerEvent("click")

    assert not triggered1
    assert triggered2
    assert triggered3

    remove_event_listener(x, "click", foo2)
    remove_event_listener(x, "click", foo3)


@run_in_pyodide
async def test_remove_event_listener_twice(selenium, create_dom_mock_code):
    from pytest import raises

    from pyodide.code import run_js

    x = run_js(create_dom_mock_code)
    triggered = False

    def foo(obj):
        nonlocal triggered
        triggered = True

    from pyodide.ffi.wrappers import add_event_listener, remove_event_listener

    add_event_listener(x, "click", foo)
    remove_event_listener(x, "click", foo)

    with raises(KeyError):
        remove_event_listener(x, "click", foo)


@run_in_pyodide
async def test_nonexistant_remove_event_listener(selenium, create_dom_mock_code):
    from pytest import raises

    from pyodide.code import run_js

    x = run_js(create_dom_mock_code)
    triggered = False

    def foo(obj):
        nonlocal triggered
        triggered = True

    from pyodide.ffi.wrappers import remove_event_listener

    with raises(KeyError):
        remove_event_listener(x, "click", foo)


@run_in_pyodide
async def test_event_listener_kwargs_forwarding(selenium):
    from pyodide.code import run_js
    from pyodide.ffi.wrappers import add_event_listener, remove_event_listener

    x = run_js(
        """
        class MockTarget {
          constructor() {
            this.added = [];
            this.removed = [];
          }
          addEventListener(event, handler, options) {
            this.added.push({ event, handler, options });
          }
          removeEventListener(event, handler, options) {
            this.removed.push({ event, handler, options });
          }
        }
        new MockTarget();
        """
    )

    def foo(e):
        pass

    add_event_listener(x, "click", foo, once=True, passive=True)
    added_opts = x.added[0].options
    assert added_opts.once is True
    assert added_opts.passive is True
    assert not hasattr(added_opts, "options")

    remove_event_listener(x, "click", foo)
    assert x.removed[0].options.capture is False

    add_event_listener(x, "click", foo, capture=True)
    assert x.added[1].options.capture is True
    remove_event_listener(x, "click", foo, capture=True)
    assert x.removed[1].options.capture is True


@pytest.mark.xfail_browsers(node="No Event in node")
@run_in_pyodide
async def test_event_listener_once(selenium):
    from pytest import raises

    from js import Event, EventTarget  # type: ignore[attr-defined]
    from pyodide.ffi.wrappers import (
        EVENT_LISTENERS,
        add_event_listener,
        remove_event_listener,
    )

    target = EventTarget.new()
    calls = 0

    def foo(e):
        nonlocal calls
        calls += 1

    # Fires only once and cleans up EVENT_LISTENERS
    add_event_listener(target, "click", foo, once=True)
    key = (target.js_id, "click", foo, False)
    assert key in EVENT_LISTENERS

    target.dispatchEvent(Event.new("click"))
    target.dispatchEvent(Event.new("click"))
    assert calls == 1
    assert key not in EVENT_LISTENERS

    with raises(KeyError):
        remove_event_listener(target, "click", foo)

    # Can also be removed via remove_event_listener before firing
    add_event_listener(target, "click", foo, once=True)
    assert key in EVENT_LISTENERS
    remove_event_listener(target, "click", foo)
    assert key not in EVENT_LISTENERS

    target.dispatchEvent(Event.new("click"))
    assert calls == 1

    # once=True combined with capture=True
    add_event_listener(target, "click", foo, once=True, capture=True)
    cap_key = (target.js_id, "click", foo, True)
    assert cap_key in EVENT_LISTENERS
    target.dispatchEvent(Event.new("click"))
    assert calls == 2
    assert cap_key not in EVENT_LISTENERS


@pytest.mark.xfail_browsers(node="No Event in node")
@run_in_pyodide
async def test_event_listener_capture(selenium):
    from js import Event, EventTarget  # type: ignore[attr-defined]
    from pyodide.ffi.wrappers import add_event_listener, remove_event_listener

    target = EventTarget.new()
    calls = 0

    def foo(e):
        nonlocal calls
        calls += 1

    add_event_listener(target, "click", foo)
    add_event_listener(target, "click", foo, capture=True)

    target.dispatchEvent(Event.new("click"))
    assert calls == 2

    remove_event_listener(target, "click", foo, capture=True)
    target.dispatchEvent(Event.new("click"))
    assert calls == 3

    remove_event_listener(target, "click", foo)
    target.dispatchEvent(Event.new("click"))
    assert calls == 3
