from collections.abc import Callable
from functools import lru_cache, wraps
from inspect import Parameter, Signature, signature
from types import MethodType
from typing import Any, ParamSpec, TypeVar
from weakref import ref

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


class _IdentityKey:
    """A weak cache key that works even for unhashable callables."""

    __slots__ = ("_id", "ref")

    def __init__(self, func: Callable[..., Any]):
        self._id = id(func)
        self.ref = ref(func)

    def __hash__(self) -> int:
        return self._id

    def __eq__(self, other: object) -> bool:
        # An id can be reused after the original callable dies.
        if not isinstance(other, _IdentityKey):
            return NotImplemented
        func = self.ref()
        return self is other or (func is not None and func is other.ref())


@lru_cache
def _relaxed_call_sig_cached(key: _IdentityKey, bound: bool) -> Signature | None:
    func = key.ref()
    assert func is not None  # relaxed_call still holds the callable
    if bound:
        # Let inspect.signature apply the usual bound-method rules without
        # retaining the instance or sharing the unbound function's signature.
        func = MethodType(func, object())
    return _relaxed_call_sig(func)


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
    # Attribute access creates a fresh bound method on each lookup.
    target = func.__func__ if isinstance(func, MethodType) else func
    try:
        key = _IdentityKey(target)
    except TypeError:
        # Some callables do not support weak references.
        sig = _relaxed_call_sig(func)
    else:
        sig = _relaxed_call_sig_cached(key, target is not func)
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
