"""Tests for the Pyodide command-line runner (dist/python) and pyodide venv.

These tests start the CLI in subprocesses and do not need a pytest-pyodide
runtime. They are marked with ``cmdline_runner`` and only run when that marker
is selected explicitly. CI runs them on Linux, macOS and Windows::

    pytest src/tests/test_cmdline_runner.py -m cmdline_runner
"""

import os
import re
import shutil
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from textwrap import dedent
from typing import TYPE_CHECKING, Any

import pytest

import pyodide
from pyodide_build.build_env import (
    emscripten_version,
    get_build_environment_vars,
    get_pyodide_root,
)
from pyodide_build.xbuildenv import CrossBuildEnvManager

pytestmark = pytest.mark.cmdline_runner

IS_WIN = sys.platform == "win32"

PYVERSION = get_build_environment_vars(get_pyodide_root())["PYVERSION"]

pyodide_root = get_pyodide_root()


@pytest.fixture(autouse=True)
def no_color(monkeypatch):
    """Disable colored output in the CLI subprocesses so output can be compared
    as plain text. CI sets FORCE_COLOR, which pip and Python tracebacks honor."""
    for var in ["FORCE_COLOR", "CLICOLOR_FORCE", "PY_COLORS"]:
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("NO_COLOR", "1")
    monkeypatch.setenv("PYTHON_COLORS", "0")


# Known failures on Windows.
# TODO: fix these and remove the markers.
xfail_win_multiline_c = pytest.mark.xfail(
    IS_WIN, reason="cmd.exe cannot pass newlines in arguments through python.bat"
)
xfail_win_dash_m_pip = pytest.mark.xfail(
    IS_WIN, reason="python.bat's -m pip redirect is broken on Windows"
)
xfail_win_pip_conf = pytest.mark.xfail(
    IS_WIN,
    reason="pyodide-build writes pip.conf, but pip reads pip.ini on Windows, "
    "so find-links to dist is ignored",
)
xfail_win_makefile_envs = pytest.mark.xfail(
    IS_WIN,
    reason="pyodide-build's Makefile.envs parser for Windows drops "
    "intermediate variables such as CPYTHONROOT",
)
xfail_win_sys_platform_markers = pytest.mark.xfail(
    IS_WIN,
    reason="pip evaluates environment markers for the host platform on Windows",
)
xfail_win_file_url = pytest.mark.xfail(
    IS_WIN, reason='"file:" + a Windows path is not a valid file URL'
)


def interpreter_path(dist: Path) -> Path:
    """The Pyodide interpreter in a dist directory.

    On Windows this is the python.exe launcher, which is also what uv uses.
    """
    return dist / ("python.exe" if IS_WIN else "python")


script_path = interpreter_path(pyodide_root / "dist")


def venv_bin(venv: Path) -> Path:
    return venv / ("Scripts" if IS_WIN else "bin")


def venv_exe(venv: Path, name: str) -> Path:
    """Resolve a command in the venv the way an activated shell would.

    For example, ``python`` resolves to ``Scripts\\python.bat`` on Windows.
    """
    exe = shutil.which(name, path=str(venv_bin(venv)))
    assert exe is not None, f"{name} not found in {venv_bin(venv)}"
    return Path(exe)


def venv_env(venv: Path) -> dict[str, str]:
    """Environment equivalent to activating the venv.

    On Windows the CLI uses VIRTUAL_ENV to find site-packages.
    """
    env = os.environ.copy()
    env["VIRTUAL_ENV"] = str(venv.absolute())
    env["PATH"] = os.pathsep.join([str(venv_bin(venv).absolute()), env["PATH"]])
    return env


def run_in_venv(venv: Path, name: str, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [venv_exe(venv, name), *args],
        capture_output=True,
        encoding="utf8",
        check=False,
        env=venv_env(venv),
    )


def site_packages(venv: Path) -> Path:
    if IS_WIN:
        return venv / "Lib" / "site-packages"
    python = f"python{sys.version_info.major}.{sys.version_info.minor}"
    return venv / "lib" / python / "site-packages"


@contextmanager
def venv_ctxmgr(path):
    if TYPE_CHECKING:
        create_pyodide_venv: Any = None
    else:
        from pyodide_build.out_of_tree.venv import create_pyodide_venv

    create_pyodide_venv(path)
    try:
        yield path
    finally:
        shutil.rmtree(path, ignore_errors=True)


@pytest.fixture(scope="module")
def venv():
    path = Path(".venv-pyodide-tmp-test")
    with venv_ctxmgr(path) as venv:
        yield venv


def install_pkg(venv, pkgname):
    return run_in_venv(
        venv,
        "pip",
        "install",
        pkgname,
        "--disable-pip-version-check",
    )


def uninstall_pkg(venv, pkgname):
    return run_in_venv(
        venv,
        "pip",
        "uninstall",
        pkgname,
        "--disable-pip-version-check",
        "-y",
    )


def check_installed_packages(venv, pkgs):
    sp = site_packages(venv)
    not_found = [
        pkg for pkg in pkgs if not next(sp.glob(pkg + "*" + ".dist-info"), None)
    ]
    assert not_found == []


def clean_pkg_install_stdout(stdout: str) -> str:
    # delete lines indicating whether package was downloaded or used from cache
    # since these don't reproduce.
    # Normalize Windows paths (e.g. "Processing .\\dist\\...")
    stdout = stdout.replace("\\", "/")
    stdout = re.sub(r"^  .*?\n", "", stdout, flags=re.MULTILINE)
    stdout = re.sub(r"^\[notice\].*?\n", "", stdout, flags=re.MULTILINE)
    stdout = re.sub(r"^.*cached.*?\n", "", stdout, flags=re.MULTILINE)
    stdout = re.sub(r"^.*Downloading.*?\n", "", stdout, flags=re.MULTILINE)
    # Remove version numbers
    stdout = re.sub(r"(?<=[<>=_-])[\d+](\.?_?[\d+])*", "*", stdout)
    stdout = re.sub(r" (?:[A-Za-z]:)?/[a-zA-Z0-9/_.-]*/dist", " .../dist", stdout)
    stdout = re.sub(r"cp[0-9]*", "cpxxx", stdout)

    return stdout.strip()


@pytest.fixture
def uv() -> str:
    """Path to the uv binary of the uv package.

    Fails rather than skips when uv is missing, so that the uv tests don't
    silently stop running in CI.
    """
    try:
        from uv import find_uv_bin
    except ImportError:
        pytest.fail("uv is not installed. Run `pip install uv` to run the uv tests.")
    return find_uv_bin()


def uv_env(uv: str) -> dict[str, str]:
    """Environment for running uv with the Pyodide interpreter."""
    # uv sets UV for the interpreters it runs, which makes the CLI report
    # host paths in sys.executable and friends.
    return os.environ | {"UV": uv, "UV_PYTHON_DOWNLOADS": "never"}


def run_uv(uv: str, *args: str | Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [uv, *args],
        capture_output=True,
        encoding="utf8",
        check=False,
        env=uv_env(uv),
    )


def assert_host_path_exists(name: str, path: str) -> None:
    assert os.path.isabs(path), f"{name} should be an absolute path, got {path!r}"
    assert os.path.exists(path), f"{name} does not exist: {path!r}"


@pytest.fixture(params=["tmp_path", "pyodide_root"])
def uv_venv_path(request, tmp_path):
    if request.param == "tmp_path":
        yield tmp_path / ".venv-uv"
        return
    path = pyodide_root / ".venv-uv-tmp-test"
    shutil.rmtree(path, ignore_errors=True)
    try:
        yield path
    finally:
        shutil.rmtree(path, ignore_errors=True)


def test_python_version():
    result = subprocess.run(
        [script_path, "-V"], capture_output=True, encoding="utf8", check=False
    )
    assert result.returncode == 0
    assert result.stdout.strip() == "Python " + PYVERSION
    assert result.stderr == ""


def test_dash_c():
    result = subprocess.run(
        [
            script_path,
            "-c",
            "from pyodide import __version__; print(__version__)",
        ],
        capture_output=True,
        encoding="utf8",
        check=False,
    )
    assert result.returncode == 0
    assert result.stdout.strip() == pyodide.__version__
    assert result.stderr == ""


@xfail_win_multiline_c
def test_ensure_future():
    result = subprocess.run(
        [
            script_path,
            "-c",
            """\
import asyncio
async def test():
    await asyncio.sleep(0.5)
    print("done")
asyncio.ensure_future(test())
""",
        ],
        capture_output=True,
        encoding="utf8",
        check=False,
    )
    assert result.returncode == 0
    assert result.stderr == ""
    assert result.stdout.strip() == "done"


@xfail_win_multiline_c
def test_flush_on_exit():
    result = subprocess.run(
        [
            script_path,
            "-c",
            """\
print("a", end="")
print("b", end="")
print("c", end="")
""",
        ],
        capture_output=True,
        encoding="utf8",
        check=False,
    )
    assert result.returncode == 0
    assert result.stderr == ""
    assert result.stdout.strip() == "abc"


def test_dash_m():
    result = subprocess.run(
        [script_path, "-m", "platform"],
        capture_output=True,
        encoding="utf8",
        check=False,
    )
    assert result.returncode == 0
    assert result.stderr == ""
    assert result.stdout.strip() == f"Emscripten-{emscripten_version()}-wasm32-32bit"


@xfail_win_dash_m_pip
def test_dash_m_pip(monkeypatch, tmp_path):
    result = subprocess.run(
        [script_path, "-m", "pip", "install", "pytest"],
        capture_output=True,
        encoding="utf8",
        check=False,
    )
    assert result.returncode == 1
    assert (
        result.stderr.strip() == "Cannot find pyodide pip. Make a pyodide venv first?"
    )


def test_invalid_cmdline_option():
    result = subprocess.run(
        [script_path, "-c"], capture_output=True, encoding="utf8", check=False
    )
    assert result.returncode != 0
    assert result.stdout == ""
    assert (
        re.sub(r"usage: \S*python(\.exe)? ", "usage: <...>/python ", result.stderr)
        == """\
Argument expected for the -c option
usage: <...>/python [option] ... [-c cmd | -m mod | file | -] [arg] ...
Try `python -h' for more information.
"""
    )


def test_extra_mounts(tmp_path, monkeypatch):
    dir_a = tmp_path / "a"
    dir_b = tmp_path / "b"
    dir_a.mkdir()
    dir_b.mkdir()

    tmp_path_a = dir_a / "script.py"
    tmp_path_b = dir_b / "script.py"
    tmp_path_a.write_text("print('hello 1')")
    tmp_path_b.write_text("print('hello 2')")
    monkeypatch.setenv("_PYODIDE_EXTRA_MOUNTS", f"{dir_a}:{dir_b}")
    result = subprocess.run(
        [script_path, tmp_path_a], capture_output=True, encoding="utf8", check=False
    )
    assert result.returncode == 0
    assert result.stdout == "hello 1\n"
    assert result.stderr == ""
    result = subprocess.run(
        [script_path, tmp_path_b], capture_output=True, encoding="utf8", check=False
    )
    assert result.returncode == 0
    assert result.stdout == "hello 2\n"
    assert result.stderr == ""


def test_venv_success_log(capsys):
    with venv_ctxmgr(Path(".venv-pyodide-tmp-test")):
        msgs = [
            "Creating Pyodide virtualenv at .venv-pyodide-tmp-test",
            "... Configuring virtualenv",
            "... Installing standard library",
            "Successfully created Pyodide virtual environment!",
        ]
    captured = capsys.readouterr()
    assert [l.strip() for l in captured.out.splitlines()] == msgs
    assert captured.err == ""


def test_venv_version(venv):
    result = run_in_venv(venv, "python", "--version")
    assert result.returncode == 0
    assert result.stdout.strip() == "Python " + PYVERSION
    assert result.stderr == ""


def test_venv_pyodide_version(venv):
    result = run_in_venv(
        venv,
        "python",
        "-c",
        "from pyodide import __version__; print(__version__)",
    )
    assert result.returncode == 0
    assert result.stdout.strip() == pyodide.__version__
    assert result.stderr == ""


def test_clean_pkg_install_stdout():
    assert (
        clean_pkg_install_stdout(
            """\
Looking in links: /src/dist
Processing ./dist/regex-2.0-cp310-cp310-emscripten_3_1_20_wasm32.whl
Installing collected packages: regex
Successfully installed regex-2.0

[notice] A new release of pip available: 22.1.2 -> 22.2.2
[notice] To update, run: /root/repo/.venv-pyodide-tmp-test/bin/python3.10-host -m pip install --upgrade pip
"""
        )
        == """\
Looking in links: .../dist
Processing ./dist/regex-*-cpxxx-cpxxx-emscripten_*_wasm32.whl
Installing collected packages: regex
Successfully installed regex-*\
"""
    )


@xfail_win_pip_conf
def test_pip_install_from_pypi_nodeps(venv):
    """pure Python package with no dependencies from pypi"""
    result = install_pkg(venv, "more-itertools")
    assert result.returncode == 0
    assert (
        clean_pkg_install_stdout(result.stdout)
        == dedent(
            """
            Looking in links: .../dist
            Collecting more-itertools
            Installing collected packages: more-itertools
            Successfully installed more-itertools-*
            """
        ).strip()
    )

    result = run_in_venv(
        venv,
        "python",
        "-c",
        dedent(
            """
                from more_itertools import chunked
                iterable = range(9)
                print(list(chunked(iterable, 3)))
                """
        ),
    )
    assert result.returncode == 0
    assert result.stdout == str([[0, 1, 2], [3, 4, 5], [6, 7, 8]]) + "\n"


def test_pip_install_from_pypi_deps(venv):
    """pure Python package with dependencies from pypi"""
    result = install_pkg(venv, "requests==2.28.1")
    assert result.returncode == 0
    check_installed_packages(
        venv, ["certifi", "charset_normalizer", "idna", "requests", "urllib3"]
    )


@xfail_win_pip_conf
def test_pip_install_impure(venv):
    """impure python package from pypi"""
    result = install_pkg(venv, "psutil")
    assert result.returncode != 0
    assert clean_pkg_install_stdout(result.stdout) == "Looking in links: .../dist"
    assert (
        result.stderr.strip()
        == dedent(
            """
            ERROR: Could not find a version that satisfies the requirement psutil (from versions: none)
            ERROR: No matching distribution found for psutil
            """
        ).strip()
    )


@pytest.mark.skipif(IS_WIN, reason="checks the shebang of a Unix script")
def test_pip_install_executable(venv):
    """impure python package from pypi"""
    result = install_pkg(venv, "pytest")
    assert result.returncode == 0
    pytest_script = (venv_bin(venv) / "pytest").read_text()
    python = str((venv_bin(venv) / "python").absolute())
    lines = pytest_script.splitlines()
    if lines[0] == "#!/bin/sh":
        # pip >= 26.3 (distlib 0.4.4) can't point a shebang at bin/python
        # because it is a shell script, so it emits a /bin/sh exec wrapper.
        assert lines[1].startswith(f"'''exec' {python} ")
    else:
        assert lines[0] == "#!" + python


def test_pip_install_deps_impure(venv):
    """pure python package from pypi that depends on impure package"""
    result = install_pkg(venv, "psutil-extra")
    assert result.returncode != 0


@xfail_win_pip_conf
def test_pip_install_from_pyodide(venv):
    """impure Python package built with Pyodide"""
    result = install_pkg(venv, "test-dummy-nonpure")
    assert result.returncode == 0
    assert (
        clean_pkg_install_stdout(result.stdout)
        == dedent(
            """
            Looking in links: .../dist
            Processing ./dist/test_dummy_nonpure-*-cpxxx-cpxxx-pyemscripten_*_wasm32.whl
            Installing collected packages: test-dummy-nonpure
            Successfully installed test-dummy-nonpure-*
            """
        ).strip()
    )

    result = run_in_venv(
        venv,
        "python",
        "-c",
        dedent(
            r"""
                import dummy_nonpure
                print(dummy_nonpure.dummy())
                """
        ),
    )
    assert result.returncode == 0
    assert result.stdout == "dummy\n"
    result = uninstall_pkg(venv, "test-dummy-nonpure")
    assert result.returncode == 0


@xfail_win_file_url
def test_package_index(tmp_path):
    """Test that installing packages from the python package index works as
    expected."""
    path = Path(tmp_path)
    version = "0.26.0"  # just need some version that already exists + contains pyodide-lock.json

    mgr = CrossBuildEnvManager(path)
    mgr.install(version, force_install=True)

    env_path = mgr.symlink_dir.resolve()

    pip_opts = [
        "--index-url",
        "file:" + str((env_path / "xbuildenv/pyodide-root/package_index").resolve()),
        "--platform=pyodide_2024_0_wasm32",
        "--only-binary=:all:",
        "--python-version=312",
        "-t",
        str(path / "temp_lib"),
    ]
    to_install = [
        "numpy",
        "sharedlib-test-py",
        "micropip",
        "attrs",
    ]
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "install",
            *pip_opts,
            *to_install,
        ],
        capture_output=True,
        encoding="utf8",
        check=False,
    )

    assert result.returncode == 0
    stdout = re.sub(r"(?<=[<>=-])([\d+]\.?)+", "*", result.stdout)
    assert (
        "Successfully installed attrs-* micropip-* numpy-* packaging-* sharedlib-test-py-*"
        in stdout.strip().rsplit("\n", 1)[-1]
    )


@xfail_win_makefile_envs
def test_xbuildenv_runner_works(tmp_path):
    result = subprocess.run(
        [
            sys.executable,
            pyodide_root / "tools" / "create_xbuildenv.py",
            tmp_path,
            "--skip-missing-files",
        ],
        text=True,
        check=False,
    )
    assert result.returncode == 0

    xbuildenv_python = interpreter_path(tmp_path / "xbuildenv/pyodide-root/dist")
    result = subprocess.run(
        [xbuildenv_python, "-c", "print('hello!')"],
        text=True,
        check=False,
        capture_output=True,
    )
    assert result.returncode == 0
    assert result.stdout == "hello!\n"


def test_sys_exit(venv):
    result = run_in_venv(venv, "python", "-c", "import sys; sys.exit(0)")
    assert result.returncode == 0
    assert result.stdout == ""
    assert result.stderr == ""
    result = run_in_venv(venv, "python", "-c", "import sys; sys.exit(12)")
    assert result.returncode == 12
    assert result.stdout == ""
    assert result.stderr == ""


def test_os_exit_in_atexit():
    result = subprocess.run(
        [script_path, "-c", "import atexit, os; atexit.register(os._exit, 12)"],
        capture_output=True,
        encoding="utf8",
        check=False,
    )
    assert result.returncode == 12
    assert result.stdout == ""
    assert result.stderr == ""


@xfail_win_multiline_c
def test_atexit_after_exception():
    result = subprocess.run(
        [
            script_path,
            "-c",
            """\
import atexit
atexit.register(print, "atexit ran")
print("not flushed yet", end=" ")
raise ValueError("oops")
""",
        ],
        capture_output=True,
        encoding="utf8",
        check=False,
    )
    assert result.returncode == 1
    assert result.stdout == "not flushed yet atexit ran\n"
    assert result.stderr.strip().endswith("ValueError: oops")


@xfail_win_multiline_c
def test_os_exit_in_atexit_after_exception():
    result = subprocess.run(
        [
            script_path,
            "-c",
            """\
import atexit, os
atexit.register(os._exit, 12)
raise ValueError("oops")
""",
        ],
        capture_output=True,
        encoding="utf8",
        check=False,
    )
    assert result.returncode == 12
    assert result.stdout == ""
    assert result.stderr.strip().endswith("ValueError: oops")


OS_EXIT_IN_ASYNCIO_RUN = """\
import asyncio, os
async def main():
    await asyncio.sleep(0.01)
    os._exit(12)
asyncio.run(main())
"""

OS_EXIT_IN_TASK = """\
import asyncio, os
async def main():
    await asyncio.sleep(0.01)
    os._exit(12)
asyncio.ensure_future(main())
"""

# The object is in a reference cycle, so it is only collected at exit.
OS_EXIT_IN_FINALIZER = """\
import os
class A:
    def __del__(self, _exit=os._exit):
        _exit(12)
a = A()
a.cycle = a
del a
"""


@pytest.mark.parametrize(
    "code",
    [OS_EXIT_IN_ASYNCIO_RUN, OS_EXIT_IN_TASK, OS_EXIT_IN_FINALIZER],
    ids=["asyncio_run", "task", "finalizer"],
)
@xfail_win_multiline_c
def test_os_exit_outside_main(code):
    result = subprocess.run(
        [script_path, "-c", code],
        capture_output=True,
        encoding="utf8",
        check=False,
    )
    assert result.returncode == 12
    assert result.stdout == ""
    assert result.stderr == ""


@xfail_win_pip_conf
def test_cpp_exceptions(venv):
    result = install_pkg(venv, "test-cpp-exceptions2")
    print(result.stdout)
    print(result.stderr)
    assert result.returncode == 0
    result = run_in_venv(venv, "python", "-c", "import cpp_exceptions_test2")
    print(result.stdout)
    print(result.stderr)
    assert result.returncode == 1
    assert "ImportError: oops" in result.stderr


@xfail_win_sys_platform_markers
def test_pip_install_sys_platform_condition_skipped(venv):
    """impure Python package built with Pyodide"""
    result = install_pkg(venv, "test-dummy-nonpure; sys_platform != 'emscripten'")
    assert result.returncode == 0
    ignoring = """Ignoring test-dummy-nonpure: markers 'sys_platform != "emscripten"' don't match your environment"""
    assert ignoring in result.stdout


@xfail_win_sys_platform_markers
def test_pip_install_sys_platform_condition_kept(venv):
    """impure Python package built with Pyodide"""
    result = install_pkg(venv, "test-dummy-nonpure; sys_platform == 'emscripten'")
    assert result.returncode == 0
    assert (
        clean_pkg_install_stdout(result.stdout)
        == dedent(
            """
            Looking in links: .../dist
            Processing ./dist/test_dummy_nonpure-*-cpxxx-cpxxx-pyemscripten_*_wasm32.whl
            Installing collected packages: test-dummy-nonpure
            Successfully installed test-dummy-nonpure-*
            """
        ).strip()
    )

    result = run_in_venv(
        venv,
        "python",
        "-c",
        dedent(
            r"""
                import dummy_nonpure
                print(dummy_nonpure.dummy())
                """
        ),
    )
    assert result.returncode == 0
    assert result.stdout == "dummy\n"
    result = uninstall_pkg(venv, "test-dummy-nonpure")
    assert result.returncode == 0


@xfail_win_dash_m_pip
@xfail_win_pip_conf
def test_dash_m_pip_venv(venv):
    result = run_in_venv(venv, "python", "-m", "pip", "install", "test-dummy-nonpure")
    assert result.returncode == 0
    assert (
        clean_pkg_install_stdout(result.stdout)
        == dedent(
            """
            Looking in links: .../dist
            Processing ./dist/test_dummy_nonpure-*-cpxxx-cpxxx-pyemscripten_*_wasm32.whl
            Installing collected packages: test-dummy-nonpure
            Successfully installed test-dummy-nonpure-*
            """
        ).strip()
    )


def test_asyncio_run():
    result = subprocess.run(
        [
            script_path,
            "-c",
            "from asyncio import run, sleep; run(sleep(0.1)); print('hi')",
        ],
        capture_output=True,
        encoding="utf8",
        check=False,
    )
    assert result.returncode == 0
    assert result.stdout.strip() == "hi"
    assert result.stderr == ""


def test_uv_sys_executable(uv, tmp_path):
    """When run by uv, sys.executable and sys._base_executable must be host
    paths that exist.
    """
    script = tmp_path / "print_executables.py"
    script.write_text(
        "import sys\nprint(sys.executable)\nprint(sys._base_executable)\n"
    )
    result = subprocess.run(
        [script_path, script],
        capture_output=True,
        encoding="utf8",
        check=False,
        env=uv_env(uv),
    )
    assert result.returncode == 0, result.stderr
    executable, base_executable = result.stdout.splitlines()
    assert_host_path_exists("sys.executable", executable)
    assert_host_path_exists("sys._base_executable", base_executable)


def test_uv_venv(uv, uv_venv_path):
    """Create a venv with uv from the Pyodide interpreter and install a
    package into it."""
    venv = uv_venv_path
    result = run_uv(uv, "venv", "--python", script_path, venv)
    assert result.returncode == 0, result.stderr

    cfg = {}
    for line in (venv / "pyvenv.cfg").read_text().splitlines():
        key, sep, value = line.partition("=")
        if sep:
            cfg[key.strip()] = value.strip()
    assert_host_path_exists("home in pyvenv.cfg", cfg["home"])

    venv_python = venv_exe(venv, "python")
    result = run_uv(uv, "pip", "install", "--python", venv_python, "six")
    assert result.returncode == 0, result.stderr

    result = run_in_venv(venv, "python", "-c", "import six; print(six.__name__)")
    assert result.returncode == 0, result.stderr
    assert result.stdout == "six\n"
