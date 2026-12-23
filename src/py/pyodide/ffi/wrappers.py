from collections.abc import Callable
from typing import Any, Protocol, cast

from . import (
    IN_PYODIDE,
    JsCallableDoubleProxy,
    JsDomElement,
    JsProxy,
    JsWeakRef,
    create_once_callable,
    create_proxy,
)

if IN_PYODIDE:
    from js import clearInterval, clearTimeout, setInterval, setTimeout


class Destroyable(Protocol):
    """:meta private:"""

    def destroy(self):
        pass


# An object with a no-op destroy method so we can do
#
# TIMEOUTS.pop(id, DUMMY_DESTROYABLE).destroy()
#
# and either it gets a real object and calls the real destroy method or it gets
# the fake which does nothing. This is to handle the case where clear_timeout is
# called after the timeout executes.
class DUMMY_DESTROYABLE:
    @staticmethod
    def destroy():
        pass


EVENT_LISTENERS: dict[
    tuple[int, str, Callable[[Any], None], bool],
    JsWeakRef[JsCallableDoubleProxy[[Any], None]],
] = {}


def add_event_listener(
    elt: JsDomElement,
    event: str,
    listener: Callable[[Any], None],
    *,
    once: bool = False,
    capture: bool = False,
    **kwargs: Any,
) -> None:
    """Wrapper for JavaScript's
    :js:meth:`~EventTarget.addEventListener` which automatically manages the lifetime of a
    JsProxy corresponding to the ``listener`` parameter.

    Parameters
    ----------
    elt:
        The DOM element to attach the listener to.

    event:
        The event type to respond to.

    listener:
        A callable to call when the named event type occurs. The ``listener`` will be
        passed the corresponding Event object from JavaScript.

    once:
        If ``True``, the listener is automatically removed after being invoked once.

    capture:
        If ``True``, events of this type will be dispatched to the registered
        ``listener`` before being dispatched to any ``EventTarget`` beneath it in
        the DOM tree.

    kwargs:
        Additional keyword arguments are passed along as the ``options`` object to
        :js:meth:`~EventTarget.addEventListener` (for example, ``passive=True`` or
        ``signal=...``).
    """
    key = (elt.js_id, event, listener, bool(capture))
    weak_proxy: JsWeakRef[JsCallableDoubleProxy[[Any], None]]
    callback: Callable[[Any], None]
    if once:

        def wrapper(e: Any, /) -> None:
            if EVENT_LISTENERS.get(key) is weak_proxy:
                del EVENT_LISTENERS[key]
            try:
                listener(e)
            finally:
                if (p := weak_proxy.deref()) is not None:
                    p.destroy()

        callback = wrapper
    else:
        callback = listener
    proxy = create_proxy(callback)
    # Use weakref so the proxy can be freed if DOM element is removed.
    weak_proxy = proxy.to_weakref()
    if once:
        kwargs["once"] = True
    if capture:
        kwargs["capture"] = True
    try:
        elt.addEventListener(event, cast(Callable[[Any], None], proxy), **kwargs)
    except BaseException:
        proxy.destroy()
        raise
    EVENT_LISTENERS[key] = weak_proxy


def remove_event_listener(
    elt: JsDomElement,
    event: str,
    listener: Callable[[Any], None],
    *,
    capture: bool = False,
    **kwargs: Any,
) -> None:
    """Wrapper for JavaScript's
    :js:meth:`~EventTarget.removeEventListener` which automatically manages the
    lifetime of a JsProxy corresponding to the ``listener`` parameter.

    Parameters
    ----------
    elt:
        The DOM element that the listener is already attached to.

    event:
        The event type to remove the listener from.

    listener:
        The callable to remove.

    capture:
        Whether the listener to be removed was registered as a capturing listener.

    kwargs:
        Additional keyword arguments are passed along as the ``options`` object to
        :js:meth:`~EventTarget.removeEventListener`.
    """
    proxy = EVENT_LISTENERS.pop((elt.js_id, event, listener, bool(capture))).deref()
    if proxy is None:
        return
    if capture:
        kwargs["capture"] = True
    elt.removeEventListener(event, cast(Callable[[Any], None], proxy), **kwargs)
    proxy.destroy()


TIMEOUTS: dict[int, Destroyable] = {}


def set_timeout(callback: Callable[[], None], timeout: int) -> int | JsProxy:
    """Wrapper for JavaScript's :js:func:`setTimeout` which
    automatically manages the lifetime of a JsProxy corresponding to the
    callback param.
    """
    id = -1

    def wrapper():
        nonlocal id
        callback()
        TIMEOUTS.pop(id, None)

    callable = create_once_callable(wrapper)
    timeout_retval: int | JsProxy = setTimeout(callable, timeout)
    id = timeout_retval if isinstance(timeout_retval, int) else timeout_retval.js_id
    TIMEOUTS[id] = callable
    return timeout_retval


def clear_timeout(timeout_retval: int | JsProxy) -> None:
    """Wrapper for JavaScript's :js:func:`clearTimeout` which
    automatically manages the lifetime of a JsProxy corresponding to the
    ``callback`` parameter.
    """
    clearTimeout(timeout_retval)
    id = timeout_retval if isinstance(timeout_retval, int) else timeout_retval.js_id
    TIMEOUTS.pop(id, DUMMY_DESTROYABLE).destroy()


INTERVAL_CALLBACKS: dict[int, Destroyable] = {}


def set_interval(callback: Callable[[], None], interval: int) -> int | JsProxy:
    """Wrapper for JavaScript's :js:func:`setInterval` which
    automatically manages the lifetime of a JsProxy corresponding to the
    ``callback`` parameter.
    """
    proxy = create_proxy(callback)
    interval_retval = setInterval(cast(Callable[[], None], proxy), interval)
    id = interval_retval if isinstance(interval_retval, int) else interval_retval.js_id
    INTERVAL_CALLBACKS[id] = proxy
    return interval_retval


def clear_interval(interval_retval: int | JsProxy) -> None:
    """Wrapper for JavaScript's :js:func:`clearInterval`
    which automatically manages the lifetime of a JsProxy corresponding to
    the ``callback`` parameter.
    """
    clearInterval(interval_retval)
    id = interval_retval if isinstance(interval_retval, int) else interval_retval.js_id
    INTERVAL_CALLBACKS.pop(id, DUMMY_DESTROYABLE).destroy()


__all__ = [
    "add_event_listener",
    "remove_event_listener",
    "set_timeout",
    "clear_timeout",
    "set_interval",
    "clear_interval",
]
