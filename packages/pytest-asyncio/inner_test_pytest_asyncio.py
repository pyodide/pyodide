# mypy: disable-error-code="no-untyped-def"

"""Taken from test_simple.py in pytest-asyncio"""

import asyncio
import contextvars
from textwrap import dedent

import pytest
import pytest_asyncio
from pytest import Pytester

pytest_plugins = "pytester"


async def async_coro():
    await asyncio.sleep(0)
    return "ok"


@pytest.mark.asyncio
async def test_asyncio_marker():
    """Test the asyncio pytest marker."""
    await asyncio.sleep(0)


def test_asyncio_marker_compatibility_with_xfail(pytester: Pytester):
    pytester.makepyfile(
        dedent(
            """\
                import pytest

                pytest_plugins = "pytest_asyncio"


                @pytest.mark.xfail(reason="need a failure", strict=True)
                @pytest.mark.asyncio
                async def test_asyncio_marker_fail():
                    raise AssertionError
            """
        )
    )
    result = pytester.runpytest("--asyncio-mode=strict")
    result.assert_outcomes(xfailed=1)


@pytest.mark.asyncio
async def test_asyncio_marker_with_default_param(a_param=None):
    """Test the asyncio pytest marker."""
    await asyncio.sleep(0)


# The tests below are not from pytest-asyncio. It runs async tests and async
# fixtures with asyncio.Runner.run(), which has to work while the WebLoop is
# running.

var = contextvars.ContextVar("var", default="unset")
events: list[str] = []


@pytest_asyncio.fixture
async def async_fixture():
    await asyncio.sleep(0)
    var.set("set in fixture")
    loop = asyncio.get_running_loop()
    future = loop.create_future()
    loop.call_soon(future.set_result, "value")
    return loop, future


@pytest_asyncio.fixture
async def async_gen_fixture():
    events.append("setup")
    await asyncio.sleep(0)
    yield asyncio.get_running_loop()
    await asyncio.sleep(0)
    events.append("teardown")


@pytest.mark.asyncio
async def test_async_fixture(async_fixture):
    loop, future = async_fixture
    # The test runs on the same loop as its fixtures, so it can await a future
    # that a fixture made.
    assert asyncio.get_running_loop() is loop
    assert await future == "value"
    # Context variables set in an async fixture are visible in the test
    assert var.get() == "set in fixture"


@pytest.mark.asyncio
async def test_async_gen_fixture(async_gen_fixture):
    await asyncio.sleep(0)
    assert asyncio.get_running_loop() is async_gen_fixture
    assert events == ["setup"]


def test_async_gen_fixture_teardown():
    """The async generator fixture of the previous test was finalized."""
    assert events == ["setup", "teardown"]
    assert var.get() == "unset"
