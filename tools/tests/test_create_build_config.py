import json
import shutil
import sys
from pathlib import Path
from textwrap import dedent

import pytest

sys.path.append(str(Path(__file__).parents[1]))
from common import get_makefile_envs
from create_build_config import (
    PYODIDE_ROOT,
    ROOT_PLACEHOLDER,
    SCHEMA_VERSION,
    get_build_config,
    write_build_config,
)

pytestmark = pytest.mark.skipif(shutil.which("make") is None, reason="requires make")


def test_get_build_config(tmp_path):
    makefile_envs = tmp_path / "Makefile.envs"
    makefile_envs.write_text(
        dedent(
            """\
            export VERSION ?= 1.2.3
            export ROOT_DIR=$(PYODIDE_ROOT)/sub
            export MULTILINE=\\
            \ta \\
            \tb
            NOT_EXPORTED=1
            export USES_NOT_EXPORTED=$(NOT_EXPORTED)
            ifdef ENABLE_FEATURE
            \texport FEATURE=1
            endif
            export HOSTPYTHON=/usr/bin/python3

            .output_vars:
            \tset
            """
        )
    )

    config = get_build_config(makefile_envs)

    assert config == {
        "schema_version": SCHEMA_VERSION,
        "variables": {
            "MULTILINE": "a b",
            "ROOT_DIR": f"{ROOT_PLACEHOLDER}/sub",
            "USES_NOT_EXPORTED": "1",
            "VERSION": "1.2.3",
        },
    }


def test_get_build_config_ignores_environment(tmp_path, monkeypatch):
    makefile_envs = tmp_path / "Makefile.envs"
    makefile_envs.write_text(
        dedent(
            """\
            export VERSION ?= 1.2.3
            ifdef ENABLE_FEATURE
            \texport FEATURE=1
            endif
            """
        )
    )
    monkeypatch.setenv("VERSION", "4.5.6")
    monkeypatch.setenv("ENABLE_FEATURE", "1")

    config = get_build_config(makefile_envs)

    assert config["variables"] == {"VERSION": "1.2.3"}


def test_get_build_config_error(tmp_path):
    makefile_envs = tmp_path / "Makefile.envs"
    makefile_envs.write_text("$(error broken)\n")

    with pytest.raises(RuntimeError, match="broken"):
        get_build_config(makefile_envs)


def test_build_config_matches_makefile_envs(tmp_path):
    """The JSON has the same values as evaluating Makefile.envs with make."""
    output = tmp_path / "build-config.json"
    write_build_config(output)

    variables = json.loads(output.read_text())["variables"]
    makefile_envs = get_makefile_envs()

    for name in [
        "PYVERSION",
        "PYMAJOR",
        "PYMINOR",
        "PYODIDE_VERSION",
        "PYODIDE_ABI_VERSION",
        "PYODIDE_EMSCRIPTEN_VERSION",
        "PLATFORM_TRIPLET",
        "SYSCONFIG_NAME",
        "PYTHONINCLUDE",
        "CPYTHONINSTALL",
        "SYSCONFIGDATA_DIR",
        "TARGETINSTALLDIR",
        "PIP_CONSTRAINT",
        "CFLAGS_BASE",
        "LDFLAGS_BASE",
        "RUST_TOOLCHAIN",
    ]:
        value = variables[name].replace(ROOT_PLACEHOLDER, str(PYODIDE_ROOT))
        assert value == makefile_envs[name], name

    for value in variables.values():
        assert str(PYODIDE_ROOT) not in value
    assert "PYODIDE_ROOT" not in variables
    assert "HOSTPYTHON" not in variables
