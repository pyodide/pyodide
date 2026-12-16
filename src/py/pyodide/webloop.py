import asyncio
import contextvars
import inspect
import math
import os
import sys
import time
import traceback
import warnings
import weakref
from asyncio import Future, Task, sleep
from collections.abc import (
    AsyncGenerator,
    Awaitable,
    Callable,
    Coroutine,
    Iterator,
)
from contextlib import contextmanager
from functools import wraps
from typing import Any, TypeVar, overload

from .ffi import IN_PYODIDE, can_run_sync, create_once_callable, run_sync

if IN_PYODIDE:
    from pyodide_js._api import scheduleCallback

T = TypeVar("T")
S = TypeVar("S")

# setTimeout()'s max delay: a 32-bit signed int, in ms.
_MAX_TIMEOUT_MS = 2**31 - 1


class PyodideFuture(Future[T]):
    """A :py:class:`~asyncio.Future` with extra :js:meth:`~Promise.then`,
    :js:meth:`~Promise.catch`, and :js:meth:`finally_() <Promise.finally>` methods
    based on the Javascript promise API. :py:meth:`~asyncio.loop.create_future`
    returns these so in practice all futures encountered in Pyodide should be an
    instance of :py:class:`~pyodide.webloop.PyodideFuture`.
    """

    @overload
    def then(
        self,
        onfulfilled: None,
        onrejected: Callable[[BaseException], Awaitable[S]],
    ) -> "PyodideFuture[S]": ...

    @overload
    def then(
        self,
        onfulfilled: None,
        onrejected: Callable[[BaseException], S],
    ) -> "PyodideFuture[S]": ...

    @overload
    def then(
        self,
        onfulfilled: Callable[[T], Awaitable[S]],
        onrejected: Callable[[BaseException], Awaitable[S]] | None = None,
    ) -> "PyodideFuture[S]": ...

    @overload
    def then(
        self,
        onfulfilled: Callable[[T], S],
        onrejected: Callable[[BaseException], S] | None = None,
    ) -> "PyodideFuture[S]": ...

    def then(
        self,
        onfulfilled: Callable[[T], S | Awaitable[S]] | None,
        onrejected: Callable[[BaseException], S | Awaitable[S]] | None = None,
    ) -> "PyodideFuture[S]":
        """When the Future is done, either execute onfulfilled with the result
        or execute onrejected with the exception.

        Returns a new Future which will be marked done when either the
        onfulfilled or onrejected callback is completed. If the return value of
        the executed callback is awaitable it will be awaited repeatedly until a
        nonawaitable value is received. The returned Future will be resolved
        with that value. If an error is raised, the returned Future will be
        rejected with the error.

        Parameters
        ----------
        onfulfilled:
            A function called if the Future is fulfilled. This function receives
            one argument, the fulfillment value.

        onrejected:
            A function called if the Future is rejected. This function receives
            one argument, the rejection value.

        Returns
        -------
            A new future to be resolved when the original future is done and the
            appropriate callback is also done.
        """
        result: PyodideFuture[S] = PyodideFuture()

        onfulfilled_: Callable[[T], S | Awaitable[S]]
        onrejected_: Callable[[BaseException], S | Awaitable[S]]
        if onfulfilled:
            onfulfilled_ = onfulfilled
        else:

            def onfulfilled_(x):
                return x

        if onrejected:
            onrejected_ = onrejected
        else:

            def onrejected_(x):
                raise x

        async def callback(fut: Future[T]) -> None:
            if fut.cancelled():
                # Propagate cancellation rather than calling fut.exception(),
                # which would raise CancelledError and leave result pending.
                result.cancel()
                return
            e = fut.exception()
            try:
                if e:
                    r = onrejected_(e)
                else:
                    r = onfulfilled_(fut.result())
                while inspect.isawaitable(r):
                    r = await r
            except Exception as result_exception:
                result.set_exception(result_exception)
                return
            result.set_result(r)

        def wrapper(fut: Future[T]) -> None:
            asyncio.ensure_future(callback(fut))

        self.add_done_callback(wrapper)
        return result

    @overload
    def catch(
        self, onrejected: Callable[[BaseException], Awaitable[S]]
    ) -> "PyodideFuture[S]": ...

    @overload
    def catch(self, onrejected: Callable[[BaseException], S]) -> "PyodideFuture[S]": ...

    def catch(
        self, onrejected: Callable[[BaseException], object]
    ) -> "PyodideFuture[Any]":
        """Equivalent to ``then(None, onrejected)``"""
        return self.then(None, onrejected)

    def finally_(self, onfinally: Callable[[], Any]) -> "PyodideFuture[T]":
        """When the future is either resolved or rejected, call ``onfinally`` with
        no arguments.
        """
        result: PyodideFuture[T] = PyodideFuture()

        async def callback(fut: Future[T]) -> None:
            try:
                r = onfinally()
                while inspect.isawaitable(r):
                    r = await r
            except Exception as e:
                result.set_exception(e)
                return
            # Read the outcome only after onfinally ran: fut.exception() raises
            # if fut was cancelled, so check cancellation explicitly first.
            if fut.cancelled():
                result.cancel()
            elif (exc := fut.exception()) is not None:
                result.set_exception(exc)
            else:
                result.set_result(fut.result())

        def wrapper(fut: Future[T]) -> None:
            asyncio.ensure_future(callback(fut))

        self.add_done_callback(wrapper)
        return result


class PyodideTask(Task[T], PyodideFuture[T]):
    """Inherits from both :py:class:`~asyncio.Task` and
    :py:class:`~pyodide.webloop.PyodideFuture`

    Instantiation is discouraged unless you are writing your own event loop.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._num_done_callbacks = 0

    def add_done_callback(self, cb, *, context=None):
        res = super().add_done_callback(cb, context=context)
        self._num_done_callbacks += 1
        return res


class WebLoop(asyncio.AbstractEventLoop):
    """A custom event loop for use in Pyodide.

    Schedules tasks on the browser event loop. It cannot be stopped, the only
    lifecycle management it does is :py:meth:`~asyncio.loop.close`.

    :py:meth:`~asyncio.loop.run_forever` and
    :py:meth:`~asyncio.loop.run_until_complete` cannot block like a normal event
    loop would because we only have one thread so blocking would stall the
    browser event loop and prevent anything from ever happening.

    We defer all work to the browser event loop using the :js:func:`setTimeout`
    function. To ensure that this event loop doesn't stall out UI and other
    browser handling, we want to make sure that each task is scheduled on the
    browser event loop as a task not as a microtask. ``setTimeout(callback, 0)``
    enqueues the callback as a task so it works well for our purposes.

    See the Python :external:doc:`library/asyncio-eventloop` documentation.
    """

    def __init__(self):
        self._task_factory = None
        self._exception_handler = None
        self._current_handle = None
        self._in_progress = 0
        self._no_in_progress_handler = None
        self._keyboard_interrupt_handler = None
        self._system_exit_handler = None
        # Debug mode is currently no-op (actual asyncio debug features not implemented)
        self._debug = sys.flags.dev_mode or (
            not sys.flags.ignore_environment
            and bool(os.environ.get("PYTHONASYNCIODEBUG"))
        )
        self._closed = False
        # Whether close() is ignored, see close().
        self._ignore_close = False
        self._asyncgens: weakref.WeakSet[AsyncGenerator[Any, Any]] = weakref.WeakSet()
        self._asyncgens_shutdown_called: bool = False

    def get_debug(self):
        """Return the debug mode of the event loop."""
        return self._debug

    def set_debug(self, enabled: bool) -> None:
        """Set the debug mode of the event loop."""
        self._debug = enabled

    #
    # Async generator lifecycle management
    #

    def _asyncgen_firstiter_hook(self, agen: AsyncGenerator[Any, Any]) -> None:
        """Called when an async generator starts iteration.
        Tracks new async generators and issues warnings if they're created
        after shutdown_asyncgens() has been called.
        """
        if self._asyncgens_shutdown_called:
            warnings.warn(
                f"asynchronous generator {agen!r} was scheduled after "
                f"loop.shutdown_asyncgens() call",
                ResourceWarning,
                source=self,
                stacklevel=2,
            )

        self._asyncgens.add(agen)

    def _asyncgen_finalizer_hook(self, agen: AsyncGenerator[Any, Any]) -> None:
        """Called when an async generator is being finalized.
        Removes the generator from tracking and schedules its cleanup.
        """
        self._asyncgens.discard(agen)

        if not self.is_closed():
            self.call_soon(asyncio.ensure_future, agen.aclose())

    def _install_running_loop(self) -> tuple[Any, Any] | None:
        """Make ourselves the running loop and install our async generator
        hooks.

        Several WebLoops can be alive at once (for instance every
        asyncio.Runner makes a loop of its own). asyncio's enter_task()
        requires the loop running a task's callbacks to be the running loop,
        and an async generator has to be tracked by the loop that iterates it,
        so we claim both every time we dispatch a handle and hand them back
        afterwards.

        Returns the state to pass to _restore_running_loop(), or None if we
        were the running loop already.
        """
        old_loop = asyncio._get_running_loop()
        if old_loop is self:
            return None
        old_hooks = sys.get_asyncgen_hooks()
        asyncio._set_running_loop(self)
        self._install_asyncgen_hooks()
        return old_loop, old_hooks

    @staticmethod
    def _restore_running_loop(state: tuple[Any, Any]) -> None:
        """Undo _install_running_loop()."""
        old_loop, old_hooks = state
        asyncio._set_running_loop(old_loop)
        sys.set_asyncgen_hooks(*old_hooks)

    def _install_asyncgen_hooks(self) -> None:
        """Install our async generator hooks."""
        sys.set_asyncgen_hooks(
            firstiter=self._asyncgen_firstiter_hook,
            finalizer=self._asyncgen_finalizer_hook,
        )

    async def shutdown_asyncgens(self) -> None:
        """Shutdown all active async generators.

        This closes all tracked async generators and prevents new ones from being created.
        """
        self._asyncgens_shutdown_called = True

        closing_asyncgens = list(self._asyncgens)
        self._asyncgens.clear()

        if not closing_asyncgens:
            return

        results = await asyncio.gather(
            *[ag.aclose() for ag in closing_asyncgens], return_exceptions=True
        )

        for result, agen in zip(results, closing_asyncgens, strict=False):
            if isinstance(result, Exception):
                self.call_exception_handler(
                    {
                        "message": (
                            f"an error occurred during closing of "
                            f"asynchronous generator {agen!r}"
                        ),
                        "exception": result,
                        "asyncgen": agen,
                    }
                )

    async def shutdown_default_executor(self, timeout=None):
        """Schedule the shutdown of the default executor.

        This is a no-op since WebLoop doesn't use thread executors.
        """
        pass

    #
    # Lifecycle methods: the only lifecycle management we do is closing
    #

    def is_running(self) -> bool:
        """Returns ``True`` if the event loop is running.

        Always returns ``True`` because a WebLoop cannot be stopped.
        """
        return True

    def is_closed(self) -> bool:
        """Returns ``True`` if the event loop was closed."""
        return self._closed

    def close(self) -> None:
        """Close the event loop.

        The event loop that Pyodide starts with ignores this, since it has to
        keep running for as long as the interpreter does. Any other loop, for
        instance one made by :py:func:`asyncio.new_event_loop` or
        :py:class:`asyncio.Runner`, discards the callbacks that it has not run
        yet and refuses to schedule new ones.
        """
        if self._ignore_close:
            return
        self._closed = True

    def _check_closed(self):
        if self._closed:
            raise RuntimeError("Event loop is closed")

    def run_forever(self):
        """Run the event loop forever. Does nothing in this implementation.

        We cannot block like a normal event loop would
        because we only have one thread so blocking would stall the browser event loop
        and prevent anything from ever happening.
        """
        pass

    def run_until_complete(self, future):
        """Run until future is done.

        If the argument is a coroutine, it is wrapped in a Task.

        The native event loop `run_until_complete` blocks until evaluation of the
        future is complete and then returns the result of the future.
        Since we cannot block, we just ensure that the future is scheduled and
        return the future. This makes this method a bit useless. Instead, use
        `future.add_done_callback(do_something_with_result)` or:
        ```python
        async def wrapper():
            result = await future
            do_something_with_result(result)
        ```
        """
        from pyodide_js._api import config

        self._check_closed()
        new_task = False
        if asyncio.iscoroutine(future):
            # Schedule the coroutine on this loop. Otherwise it would end up on
            # the current event loop, which is not necessarily us.
            future = self.create_task(future)
            new_task = True
        if not config.enableRunUntilComplete:
            return future
        try:
            return run_sync(future)
        except BaseException:
            # If we failed to block, for instance because stack switching is
            # not possible here, don't leave the task that we made running in
            # the background.
            if new_task and not future.done():
                future.cancel()
                # The caller has no access to the task, so it is not their
                # mistake if the loop is closed before the task gets to finish.
                future._log_destroy_pending = False
            raise

    def stop(self):
        """Stop the event loop as soon as reasonable.

        This is a no-op in WebLoop since it runs forever on the browser event loop.
        """
        pass

    #
    # Scheduling methods: use browser.setTimeout to schedule tasks on the browser event loop.
    #

    def _timer_handle_cancelled(self, handle):
        """Notification that a TimerHandle has been cancelled.

        This is a no-op since we use browser setTimeout which handles
        cancellation automatically.
        """
        pass

    def call_soon(  # type: ignore[override]
        self,
        callback: Callable[..., Any],
        *args: Any,
        context: contextvars.Context | None = None,
    ) -> asyncio.Handle:
        """Arrange for a callback to be called as soon as possible.

        Any positional arguments after the callback will be passed to
        the callback when it is called.

        This schedules the callback on the browser event loop using ``setTimeout(callback, 0)``.
        """
        delay = 0
        return self.call_later(delay, callback, *args, context=context)

    def call_soon_threadsafe(  # type: ignore[override]
        self,
        callback: Callable[..., Any],
        *args: Any,
        context: contextvars.Context | None = None,
    ) -> asyncio.Handle:
        """Like ``call_soon()``, but thread-safe.

        We have no threads so everything is "thread safe", and we just use ``call_soon``.
        """
        return self.call_soon(callback, *args, context=context)

    def call_later(  # type: ignore[override]
        self,
        delay: float,
        callback: Callable[..., Any],
        *args: Any,
        context: contextvars.Context | None = None,
    ) -> asyncio.Handle:
        """Arrange for a callback to be called at a given time.

        Return a Handle: an opaque object with a cancel() method that
        can be used to cancel the call.

        The delay can be an int or float, expressed in seconds.  It is
        always relative to the current time.

        Each callback will be called exactly once.  If two callbacks
        are scheduled for exactly the same time, it undefined which
        will be called first.

        Any positional arguments after the callback will be passed to
        the callback when it is called.

        This uses `setTimeout(callback, delay)`
        """
        self._check_closed()
        # Like CPython's asyncio, a delay in the past runs the callback as soon as possible
        delay = max(delay, 0)
        h = asyncio.Handle(callback, args, self, context=context)
        if delay == math.inf:
            return h

        def run_handle():
            if h.cancelled() or self._closed:
                return
            state = self._install_running_loop()
            try:
                h._run()
            except SystemExit as e:
                if self._system_exit_handler:
                    self._system_exit_handler(e.code)
                else:
                    raise
            except KeyboardInterrupt:
                if self._keyboard_interrupt_handler:
                    self._keyboard_interrupt_handler()
                else:
                    raise
            finally:
                if state is not None:
                    self._restore_running_loop(state)

        scheduleCallback(
            create_once_callable(run_handle, _may_syncify=True),
            min(delay * 1000, _MAX_TIMEOUT_MS),
        )

        return h

    def _decrement_in_progress(self, fut=None):
        if (
            fut
            and getattr(fut, "_num_done_callbacks", None) == 1
            and not fut.cancelled()
            and (exc := fut.exception())
        ):
            # Only callback is this one, let's say it's an unhandled exception
            self.call_exception_handler({"exception": exc})
        self._in_progress -= 1
        if self._no_in_progress_handler and self._in_progress == 0:
            self._no_in_progress_handler()

    def call_at(  # type: ignore[override]
        self,
        when: float,
        callback: Callable[..., Any],
        *args: Any,
        context: contextvars.Context | None = None,
    ) -> asyncio.Handle:
        """Like ``call_later()``, but uses an absolute time.

        Absolute time corresponds to the event loop's ``time()`` method.

        This uses ``setTimeout(callback, when - cur_time)``
        """
        cur_time = self.time()
        delay = when - cur_time
        return self.call_later(delay, callback, *args, context=context)

    def run_in_executor(self, executor, func, *args):  # type: ignore[override]
        """Arrange for func to be called in the specified executor.

        This is normally supposed to run func(*args) in a separate process or
        thread and signal back to our event loop when it is done. It's possible
        to make the executor, but if we actually try to submit any functions to
        it, it will try to create a thread and throw an error. Best we can do is
        to run func(args) in this thread and stick the result into a future.
        """
        fut = self.create_future()
        try:
            fut.set_result(func(*args))
        except BaseException as e:
            fut.set_exception(e)
        return fut

    def set_default_executor(self, executor):
        """Set the default executor.

        This is a no-op since WebLoop doesn't use thread executors.
        All functions are executed in the main thread via run_in_executor.
        """
        pass

    def create_future(self) -> asyncio.Future[Any]:
        """Create a Future object attached to the loop."""
        self._in_progress += 1
        fut: PyodideFuture[Any] = PyodideFuture(loop=self)
        fut.add_done_callback(self._decrement_in_progress)
        return fut

    #
    # The remaining methods are copied directly from BaseEventLoop
    #

    def time(self) -> float:
        """Return the time according to the event loop's clock.

        This is a float expressed in seconds since an epoch, but the
        epoch, precision, accuracy and drift are unspecified and may
        differ per event loop.

        Copied from ``BaseEventLoop.time``
        """
        return time.monotonic()

    def create_task(self, coro: Coroutine[Any, Any, T], **kwargs: Any) -> Task[T]:
        """Schedule a coroutine object.

        Return a task object.

        Copied from ``BaseEventLoop.create_task``
        """
        self._check_closed()
        if self._task_factory is None:
            task: PyodideTask[T] = PyodideTask(coro, loop=self, **kwargs)
            if task._source_traceback:  # type: ignore[attr-defined]
                # Added comment:
                # this only happens if get_debug() returns True.
                # In that case, remove create_task from _source_traceback.
                del task._source_traceback[-1]  # type: ignore[attr-defined]
        else:
            task = self._task_factory(self, coro, **kwargs)

        self._in_progress += 1
        task.add_done_callback(self._decrement_in_progress)
        try:
            return task
        finally:
            # gh-128552: prevent a refcycle of
            # task.exception().__traceback__->BaseEventLoop.create_task->task
            del task

    def set_task_factory(self, factory):
        """Set a task factory that will be used by loop.create_task().

        If factory is None the default task factory will be set.

        If factory is a callable, it should have a signature matching
        '(loop, coro)', where 'loop' will be a reference to the active
        event loop, 'coro' will be a coroutine object.  The callable
        must return a Future.

        Copied from ``BaseEventLoop.set_task_factory``
        """
        if factory is not None and not callable(factory):
            raise TypeError("task factory must be a callable or None")
        self._task_factory = factory

    def get_task_factory(self):
        """Return a task factory, or None if the default one is in use.

        Copied from ``BaseEventLoop.get_task_factory``
        """
        return self._task_factory

    def get_exception_handler(self):
        """Return an exception handler, or None if the default one is in use."""
        return self._exception_handler

    def set_exception_handler(self, handler):
        """Set handler as the new event loop exception handler.

        If handler is None, the default exception handler will be set.

        If handler is a callable object, it should have a signature matching
        '(loop, context)', where 'loop' will be a reference to the active event
        loop, 'context' will be a dict object (see `call_exception_handler()`
        documentation for details about context).
        """
        if handler is not None and not callable(handler):
            raise TypeError(f"A callable object or None is expected, got {handler!r}")
        self._exception_handler = handler

    def default_exception_handler(self, context):
        """Default exception handler.

        This is called when an exception occurs and no exception handler is set,
        and can be called by a custom exception handler that wants to defer to
        the default behavior. This default handler logs the error message and
        other context-dependent information.


        In debug mode, a truncated stack trace is also appended showing where
        the given object (e.g. a handle or future or task) was created, if any.
        The context parameter has the same meaning as in
        `call_exception_handler()`.
        """
        message = context.get("message")
        if not message:
            message = "Unhandled exception in event loop"

        if (
            "source_traceback" not in context
            and self._current_handle is not None
            and self._current_handle._source_traceback
        ):
            context["handle_traceback"] = self._current_handle._source_traceback

        log_lines = [message]
        for key in sorted(context):
            if key in {"message", "exception"}:
                continue
            value = context[key]
            if key == "source_traceback":
                tb = "".join(traceback.format_list(value))
                value = "Object created at (most recent call last):\n"
                value += tb.rstrip()
            elif key == "handle_traceback":
                tb = "".join(traceback.format_list(value))
                value = "Handle created at (most recent call last):\n"
                value += tb.rstrip()
            else:
                value = repr(value)
            log_lines.append(f"{key}: {value}")

        if exception := context.get("exception"):
            log_lines += traceback.format_exception(exception)
        print("\n".join(log_lines), file=sys.stderr)

    def call_exception_handler(self, context):
        """Call the current event loop's exception handler.
        The context argument is a dict containing the following keys:
        - 'message': Error message;
        - 'exception' (optional): Exception object;
        - 'future' (optional): Future instance;
        - 'task' (optional): Task instance;
        - 'handle' (optional): Handle instance;
        - 'protocol' (optional): Protocol instance;
        - 'transport' (optional): Transport instance;
        - 'socket' (optional): Socket instance;
        - 'asyncgen' (optional): Asynchronous generator that caused
                                 the exception.
        New keys maybe introduced in the future.
        Note: do not overload this method in an event loop subclass.
        For custom exception handling, use the
        `set_exception_handler()` method.
        """
        if self._exception_handler is None:
            try:
                self.default_exception_handler(context)
            except (SystemExit, KeyboardInterrupt):
                raise
            except BaseException:
                # Second protection layer for unexpected errors
                # in the default implementation, as well as for subclassed
                # event loops with overloaded "default_exception_handler".
                print("Exception in default exception handler", file=sys.stderr)
                traceback.print_exc()
        else:
            try:
                self._exception_handler(self, context)
            except (SystemExit, KeyboardInterrupt):
                raise
            except BaseException as exc:
                # Exception in the user set custom exception handler.
                try:
                    # Let's try default handler.
                    self.default_exception_handler(
                        {
                            "message": "Unhandled error in exception handler",
                            "exception": exc,
                            "context": context,
                        }
                    )
                except (SystemExit, KeyboardInterrupt):
                    raise
                except BaseException:
                    # Guard 'default_exception_handler' in case it is
                    # overloaded.
                    print(
                        "Exception in default exception handler "
                        "while handling an unexpected error "
                        "in custom exception handler",
                        file=sys.stderr,
                    )
                    traceback.print_exc()

    #
    # File descriptor readiness methods - Not available in browser environments
    #

    def add_reader(self, fd, callback, *args):  # type: ignore[override]
        """Register a reader callback for a file descriptor (unsupported on WebLoop)."""
        raise NotImplementedError(
            "add_reader() is not available in browser environments due to lack of POSIX file descriptors."
        )

    def add_writer(self, fd, callback, *args):  # type: ignore[override]
        """Register a writer callback for a file descriptor (unsupported on WebLoop)."""
        raise NotImplementedError(
            "add_writer() is not available in browser environments due to lack of POSIX file descriptors."
        )

    def remove_reader(self, fd):
        """Remove a reader callback for a file descriptor (unsupported on WebLoop)."""
        raise NotImplementedError(
            "remove_reader() is not available in browser environments due to lack of POSIX file descriptors."
        )

    def remove_writer(self, fd):
        """Remove a writer callback for a file descriptor (unsupported on WebLoop)."""
        raise NotImplementedError(
            "remove_writer() is not available in browser environments due to lack of POSIX file descriptors."
        )

    #
    # Pipes & zero-copy file transfer methods — not available in browser environments
    #

    async def connect_read_pipe(self, protocol_factory, pipe):
        """Connect a read pipe to the event loop (unsupported on WebLoop)."""
        raise NotImplementedError(
            "connect_read_pipe() is not available in browser environments due to absence of OS pipes."
        )

    async def connect_write_pipe(self, protocol_factory, pipe):
        """Connect a write pipe to the event loop (unsupported on WebLoop)."""
        raise NotImplementedError(
            "connect_write_pipe() is not available in browser environments due to absence of OS pipes."
        )

    async def sendfile(self, transport, file, offset=0, count=None, *, fallback=True):
        """Send a file over a transport (unsupported on WebLoop)."""
        raise NotImplementedError(
            "sendfile() is not available in browser environments due to missing OS file descriptors and zero-copy facilities."
        )

    #
    # High-level networking (TCP/UDP/DNS/TLS) methods
    #

    async def getaddrinfo(self, host, port, *, family=0, type=0, proto=0, flags=0):
        """Asynchronous version of socket.getaddrinfo()."""
        import socket

        return await self.run_in_executor(
            None, socket.getaddrinfo, host, port, family, type, proto, flags
        )

    async def getnameinfo(self, sockaddr, flags=0):
        """Asynchronous version of socket.getnameinfo()."""
        import socket

        return await self.run_in_executor(None, socket.getnameinfo, sockaddr, flags)

    async def _construct_socket(
        self,
        host,
        port,
        *,
        family=0,
        proto=0,
        flags=0,
        all_errors=False,
    ):
        """Resolve address and create a connected socket."""
        import socket

        infos = await self.getaddrinfo(
            host,
            port,
            family=family,
            type=socket.SOCK_STREAM,
            proto=proto,
            flags=flags,
        )
        if not infos:
            raise OSError("getaddrinfo() returned empty list")

        exceptions: list[Exception] = []
        sock = None
        for af, socktype, sproto, _canonname, sa in infos:
            try:
                sock = socket.socket(af, socktype, sproto)
                sock.setblocking(False)
                await self.sock_connect(sock, sa)
                break
            except OSError as exc:
                if sock is not None:
                    sock.close()
                    sock = None
                exceptions.append(exc)
        else:
            if all_errors:
                raise ExceptionGroup("create_connection failed", exceptions)

            raise exceptions[-1]

        return sock

    async def create_connection(
        self,
        protocol_factory,
        host=None,
        port=None,
        *,
        ssl=None,
        family=0,
        proto=0,
        flags=0,
        sock=None,
        local_addr=None,
        server_hostname=None,
        ssl_handshake_timeout=None,
        ssl_shutdown_timeout=None,
        happy_eyeballs_delay=None,
        interleave=None,
        all_errors=False,
    ):
        """Open a streaming transport connection to a given address.

        Supports SSL/TLS is not implemented yet
        """
        import socket

        if ssl is not None:
            raise NotImplementedError(
                "SSL/TLS via create_connection is not yet supported"
            )

        if sock is None and (host is None or port is None):
            raise ValueError("host and port must be specified if sock is not provided")
        elif sock is not None and (host is not None or port is not None):
            raise ValueError("host/port and sock can not be specified at the same time")
        elif sock is not None:
            if sock.type != socket.SOCK_STREAM:
                raise ValueError(f"A Stream Socket was expected, got {sock!r}")
        else:  # host + port is passed, construct socket from it
            sock = await self._construct_socket(
                host,
                port,
                family=family,
                proto=proto,
                flags=flags,
                all_errors=all_errors,
            )

        sock.setblocking(False)

        protocol = protocol_factory()

        # waiter is used to ensure the transport is fully initialized before returning
        # See https://github.com/python/cpython/blob/abd5246305655fc09e4e3c668c8ca09a1b0fc638/Lib/asyncio/selector_events.py#L927
        # for a similar pattern in CPython
        waiter = self.create_future()

        from pyodide._nodesock_transport import NodeSocketTransport

        transport = NodeSocketTransport(self, sock, protocol, waiter)

        try:
            await waiter
        except BaseException:
            transport.close()
            raise

        return transport, protocol

    async def create_server(self, protocol_factory, host=None, port=None, **kwargs):
        """Create a TCP server (unsupported on WebLoop)."""
        raise NotImplementedError(
            "create_server() is not available in browser environments due to restricted raw socket access."
        )

    async def create_unix_connection(self, protocol_factory, path=None, **kwargs):
        """Open a connection to a UNIX domain socket (unsupported on WebLoop)."""
        raise NotImplementedError(
            "create_unix_connection() is not available in browser environments due to absence of Unix domain sockets."
        )

    async def create_unix_server(self, protocol_factory, path=None, **kwargs):
        """Create a UNIX domain socket server (unsupported on WebLoop)."""
        raise NotImplementedError(
            "create_unix_server() is not available in browser environments due to absence of Unix domain sockets."
        )

    async def connect_accepted_socket(self, protocol_factory, sock, **kwargs):
        """Wrap an already accepted socket into a transport and protocol pair (unsupported on WebLoop)."""
        raise NotImplementedError(
            "connect_accepted_socket() is not available in browser environments due to restricted raw socket access."
        )

    async def create_datagram_endpoint(self, protocol_factory, **kwargs):  # type: ignore[override]
        """Create a datagram (UDP) connection (unsupported on WebLoop)."""
        raise NotImplementedError(
            "create_datagram_endpoint() is not available in browser environments due to restricted raw socket access."
        )

    async def start_tls(self, transport, protocol, sslcontext, **kwargs):
        """Upgrade an existing connection to TLS (unsupported on WebLoop)."""
        raise NotImplementedError(
            "start_tls() is not available in browser environments due to lack of low-level TLS controls."
        )

    # Low-level socket operations methods
    #
    # sock_connect, sock_recv, sock_recv_into, and sock_sendall delegate to
    # JS-level async helpers exposed by NodeSockFS.

    async def sock_recv(self, sock, nbytes):
        """Receive up to *nbytes* from the socket."""
        try:
            from pyodide_js._api import _nodeSock
        except ImportError:
            raise NotImplementedError(
                "sock_recv() is not available in browser environments due to restricted raw socket access."
            ) from None
        result = await _nodeSock.recv(sock.fileno(), nbytes)
        return bytes(result)

    async def sock_recv_into(self, sock, buf):
        """Receive data from the socket into *buf*."""
        data = await self.sock_recv(sock, len(buf))
        n = len(data)
        buf[:n] = data
        return n

    async def sock_recvfrom(self, sock, bufsize):
        """Receive a datagram up to bufsize (unsupported on WebLoop)."""
        raise NotImplementedError(
            "sock_recvfrom() is not available in browser environments due to restricted raw socket access."
        )

    async def sock_recvfrom_into(self, sock, buf, nbytes=0):
        """Receive a datagram into buf (unsupported on WebLoop)."""
        raise NotImplementedError(
            "sock_recvfrom_into() is not available in browser environments due to restricted raw socket access."
        )

    async def sock_sendall(self, sock, data):
        """Send all *data* to the socket."""
        from pyodide.ffi import create_proxy

        try:
            from pyodide_js._api import _nodeSock
        except ImportError:
            raise NotImplementedError(
                "sock_sendall() is not available in browser environments due to restricted raw socket access."
            ) from None

        data_proxy = create_proxy(data)
        await _nodeSock.send(sock.fileno(), data_proxy)
        data_proxy.destroy()

    async def sock_sendto(self, sock, data, address):
        """Send a datagram to address (unsupported on WebLoop)."""
        raise NotImplementedError(
            "sock_sendto() is not available in browser environments due to restricted raw socket access."
        )

    async def sock_connect(self, sock, address):
        """Connect the socket to a remote *address*."""
        try:
            from pyodide_js._api import _nodeSock
        except ImportError:
            raise NotImplementedError(
                "sock_connect() is not available in browser environments due to restricted raw socket access."
            ) from None
        host, port = address[0], address[1]
        await _nodeSock.connect(sock.fileno(), host, port)

    async def sock_accept(self, sock):
        """Accept a connection (unsupported on WebLoop)."""
        raise NotImplementedError(
            "sock_accept() is not available in browser environments due to restricted raw socket access."
        )

    async def sock_sendfile(self, sock, file, offset=0, count=None, *, fallback=None):
        """Send a file (uses os.sendfile if possible) (unsupported on WebLoop)."""
        raise NotImplementedError(
            "sock_sendfile() is not available in browser environments due to missing OS file descriptors and zero-copy facilities."
        )

    #
    # Subprocess methods — not available in browser environments
    #

    async def subprocess_shell(self, protocol_factory, cmd, **kwargs):
        """Create a subprocess from string args (unsupported on WebLoop)."""
        raise NotImplementedError(
            "subprocess_shell() is not available in browser environments due to absence of OS process APIs."
        )

    async def subprocess_exec(self, protocol_factory, *args, **kwargs):
        """Run a subprocess from a shell command line (unsupported on WebLoop)."""
        raise NotImplementedError(
            "subprocess_exec() is not available in browser environments due to absence of OS process APIs."
        )

    #
    # Signals methods — not available in browser environments
    #

    def add_signal_handler(self, sig, callback, *args):  # type: ignore[override]
        """Set callback as the handler for the given signal (unsupported on WebLoop)."""
        raise NotImplementedError(
            "add_signal_handler() is not available in browser environments due to lack of POSIX signals."
        )

    def remove_signal_handler(self, sig):
        """Remove the handler for the given signal (unsupported on WebLoop)."""
        raise NotImplementedError(
            "remove_signal_handler() is not available in browser environments due to lack of POSIX signals."
        )


# TODO: asyncio's policy system is deprecated as of Python 3.14
# we need to find an alternative way to set the event loop for pyodide
class WebLoopPolicy(asyncio.DefaultEventLoopPolicy):  # type: ignore[name-defined]
    """
    A simple event loop policy for managing :py:class:`WebLoop`-based event loops.
    """

    def __init__(self):
        self._default_loop: WebLoop | None = None

    def get_event_loop(self) -> WebLoop:
        """Get the current event loop"""
        if self._default_loop is not None:
            return self._default_loop
        self._default_loop = self.new_event_loop()
        return self._default_loop

    def new_event_loop(self) -> WebLoop:
        """Create a new event loop"""
        return WebLoop()

    def set_event_loop(self, loop: Any) -> None:
        """Set the current event loop"""
        self._default_loop = loop


@contextmanager
def _hide_running_webloop() -> Iterator[None]:
    """Pretend that no event loop is running while the body executes.

    A WebLoop is always registered as the running loop, so asyncio's entry
    points that refuse to start inside a running loop (``asyncio.run()`` and
    ``asyncio.Runner``) would never work. When ``run_until_complete()`` can
    block via stack switching, starting a nested loop is fine, so we take the
    WebLoop off for the duration of the call and put it back afterwards.

    The running loop is part of the state that is saved and restored when stack
    switching, so nothing else gets to see it missing while we are suspended.
    """
    from pyodide_js._api import config

    loop = asyncio.events._get_running_loop()
    if not (config.enableRunUntilComplete and isinstance(loop, WebLoop)):
        yield
        return
    asyncio.events._set_running_loop(None)
    try:
        yield
    finally:
        asyncio.events._set_running_loop(loop)


_orig_run = asyncio.run
_orig_runner_run = asyncio.Runner.run
_orig_runner_close = asyncio.Runner.close
_orig_sleep = time.sleep


@wraps(_orig_run)
def _run(main, *, debug=None, loop_factory=None):
    from pyodide_js._api import config

    if loop_factory is None and config.enableRunUntilComplete:
        loop = asyncio.events._get_running_loop()
        if isinstance(loop, WebLoop):
            return loop.run_until_complete(main)
    if not can_run_sync():
        # See _runner_run()
        return _orig_run(main, debug=debug, loop_factory=loop_factory)
    with _hide_running_webloop():
        return _orig_run(main, debug=debug, loop_factory=loop_factory)


@wraps(_orig_runner_run)
def _runner_run(self, coro, *, context=None):
    if not can_run_sync():
        # We can't block, so leave the running loop in place and let asyncio
        # complain about it. It does that before it schedules coro, which
        # would otherwise carry on in the background after run() has raised.
        return _orig_runner_run(self, coro, context=context)
    with _hide_running_webloop():
        return _orig_runner_run(self, coro, context=context)


@wraps(_orig_runner_close)
def _runner_close(self):
    # close() drives the runner's loop to cancel leftover tasks. While doing
    # so, asyncio.gather() picks up the running loop, which must not be the
    # outer WebLoop.
    with _hide_running_webloop():
        return _orig_runner_close(self)


@wraps(_orig_sleep)
def _sleep(t):
    if can_run_sync():
        run_sync(sleep(t))
    else:
        _orig_sleep(t)


def _initialize_event_loop():
    if not IN_PYODIDE:
        return

    asyncio.run = _run
    asyncio.Runner.run = _runner_run  # type: ignore[method-assign]
    asyncio.Runner.close = _runner_close  # type: ignore[method-assign]
    time.sleep = _sleep
    policy = WebLoopPolicy()
    asyncio.set_event_loop_policy(policy)
    loop = policy.get_event_loop()
    # Outside of the callbacks of other loops, the loop that we start with is
    # always the running loop and has its async generator hooks installed.
    loop._ignore_close = True
    asyncio._set_running_loop(loop)
    loop._install_asyncgen_hooks()


__all__ = ["WebLoop", "WebLoopPolicy", "PyodideFuture", "PyodideTask"]
