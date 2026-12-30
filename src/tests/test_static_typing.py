# The assert_type() calls below are checked when the tests run, through
# assert_no_error(), so linting this file does not check them again. The ignore
# has to be file-level: a comment on the line itself would be copied into the
# snippet by getsource() and hide the failure from the test as well.
# pyrefly: ignore-errors[assert-type]
import subprocess
import sys
from inspect import getsource
from pathlib import Path
from textwrap import dedent
from typing import TypeVar, assert_type

from pytest import mark, raises


def _pyrefly_check(source: str) -> tuple[str, str, int]:
    path = str(Path(__file__).parent.parent.parent / "pyproject.toml")
    result = subprocess.run(
        [sys.executable, "-m", "pyrefly", "snippet", "-", "--config", path],
        input=source,
        capture_output=True,
        text=True,
        check=False,
    )
    return result.stdout, result.stderr, result.returncode


def assert_no_error(source: str) -> None:
    stdout, stderr, exit_status = _pyrefly_check(
        f"from typing import *\n\n{dedent(source)}"
    )
    assert exit_status == 0, stdout + stderr


def test_self():
    with raises(AssertionError, match="bad-assignment"):
        assert_no_error("a: str = 123")


def test_create_proxy():
    def _():
        from pyodide.ffi import create_proxy

        a: int = 2
        assert_type(create_proxy(a).unwrap(), int)

    assert_no_error(getsource(_))


def test_generic():
    def _():
        from pyodide.ffi import JsDoubleProxy, JsPromise

        def _(a: JsPromise[int]) -> None:
            assert_type(a.then(str), JsPromise[str])

        def _(b: JsDoubleProxy[str]) -> None:
            assert_type(b.unwrap(), str)

    assert_no_error(getsource(_))


def test_callable_generic():
    def _():
        from pyodide.ffi import create_once_callable, create_proxy

        T = TypeVar("T", int, float, str)

        def f(x: T) -> T:
            return x * 2

        assert_type(create_once_callable(f)(2), int)
        assert_type(create_proxy(f)(""), str)

    assert_no_error(getsource(_))


# TODO: remove the xfail when https://github.com/pyrefly-org/pyrefly/issues/5667 is fixed
@mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="pyrefly drops the type variables of a generic function that is wrapped in a generic class",
)
def test_decorator_usage():
    def _():
        from pyodide.ffi import create_once_callable

        T = TypeVar("T")

        @create_once_callable
        def f(x: T) -> list[T]:
            return [x]

        assert_type(f((int(input()), input())), list[tuple[int, str]])

    assert_no_error(getsource(_))
