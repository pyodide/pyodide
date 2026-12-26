from collections import OrderedDict
from collections.abc import Callable
from functools import wraps
from inspect import Parameter, Signature, signature
from threading import RLock
from types import MethodType
from typing import Any, ParamSpec, TypeVar
from weakref import ReferenceType, ref

from _pyodide._base import (
    CodeRunner,
    eval_code,
    eval_code_async,
    find_imports,
    should_quiet,
)


def run_js(code: str, /) -> Any:
    """
    A wrapper for the :js:func:`eval` function.

    Runs ``code`` as a Javascript code string and returns the result. Unlike
    :js:func:`eval`, if ``code`` is not a string we raise a :py:exc:`TypeError`.
    """
    from js import eval as eval_

    if not isinstance(code, str):
        raise TypeError(
            f"argument should have type 'string' not type '{type(code).__name__}'"
        )
    return eval_(code)


def _relaxed_call_sig(func: Callable[..., Any]) -> Signature | None:
    try:
        sig = signature(func)
    except (TypeError, ValueError):
        return None
    new_params = list(sig.parameters.values())
    idx: int | None = -1
    for idx, param in enumerate(new_params):
        if param.kind in (Parameter.KEYWORD_ONLY, Parameter.VAR_KEYWORD):
            break
        if param.kind == Parameter.VAR_POSITIONAL:
            idx = None
            break
    else:
        idx += 1  # type: ignore[operator]
    if idx is not None:
        new_params.insert(idx, Parameter("__var_positional", Parameter.VAR_POSITIONAL))

    for param in new_params:
        if param.kind == Parameter.VAR_KEYWORD:
            break
    else:
        new_params.append(Parameter("__var_keyword", Parameter.VAR_KEYWORD))
    new_sig = sig.replace(parameters=new_params)
    return new_sig


_signature_cache: OrderedDict[
    tuple[int, bool], tuple[ReferenceType[Callable[..., Any]], Signature | None]
] = OrderedDict()
_signature_cache_lock = RLock()


def _relaxed_call_sig_cached(func: Callable[..., Any]) -> Signature | None:
    # Attribute access creates a new bound method on each lookup.
    target = func.__func__ if isinstance(func, MethodType) else func
    key = (id(target), target is not func)
    with _signature_cache_lock:
        entry = _signature_cache.get(key)
        if entry is not None and entry[0]() is target:
            _signature_cache.move_to_end(key)
            return entry[1]

    # A signature can itself retain objects, e.g. a partial's keyword defaults.
    def discard(dead: ReferenceType[Callable[..., Any]]) -> None:
        with _signature_cache_lock:
            entry = _signature_cache.get(key)
            if entry is not None and entry[0] is dead:
                del _signature_cache[key]

    try:
        weak_target = ref(target, discard)
    except TypeError:
        # Some callables do not support weak references.
        return _relaxed_call_sig(func)

    sig = _relaxed_call_sig(func)
    with _signature_cache_lock:
        _signature_cache[key] = (weak_target, sig)
        if len(_signature_cache) > 128:
            _signature_cache.popitem(last=False)
    return sig


def _do_call(
    func: Callable[..., Any], sig: Signature, args: Any, kwargs: dict[str, Any]
) -> Any:
    bound = sig.bind(*args, **kwargs)
    bound.arguments.pop("__var_positional", None)
    bound.arguments.pop("__var_keyword", None)
    return func(*bound.args, **bound.kwargs)


Param = ParamSpec("Param")
Param2 = ParamSpec("Param2")
RetType = TypeVar("RetType")


def relaxed_wrap(func: Callable[Param, RetType]) -> Callable[..., RetType]:
    """Decorator which creates a function that ignores extra arguments

    If extra positional or keyword arguments are provided they will be
    discarded.
    """
    sig = _relaxed_call_sig(func)
    if sig is None:
        raise TypeError("Cannot wrap function")
    else:
        sig2 = sig

    @wraps(func)
    def wrapper(*args: Param.args, **kwargs: Param.kwargs) -> RetType:
        return _do_call(func, sig2, args, kwargs)

    return wrapper


def relaxed_call(func: Callable[..., RetType], *args: Any, **kwargs: Any) -> RetType:
    """Call the function ignoring extra arguments

    If extra positional or keyword arguments are provided they will be
    discarded.
    """
    sig = _relaxed_call_sig_cached(func)
    if sig is None:
        return func(*args, **kwargs)
    return _do_call(func, sig, args, kwargs)


__all__ = [
    "CodeRunner",
    "eval_code",
    "eval_code_async",
    "find_imports",
    "should_quiet",
    "run_js",
    "relaxed_wrap",
    "relaxed_call",
]
