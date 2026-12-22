import io
import json
import sys
import tarfile
from pathlib import Path

import pytest

from pyodide_build.xbuildenv_releases import CrossBuildEnvMetaSpec

sys.path.append(str(Path(__file__).parents[1]))
from update_cross_build_releases import (
    add_version,
    parse_env_var,
    read_makefile_envs_from_archive,
    validate_version,
)


def test_add_version():
    metadata = CrossBuildEnvMetaSpec.from_json(
        """
{
    "releases": {
        "0.17.0": {
            "version": "0.17.0",
            "url": "https://example.com/xbuildenv-0.17.0.tar.gz",
            "sha256": "1234567890abcdef",
            "python_version": "3.8.10",
            "emscripten_version": "2.0.10",
            "min_pyodide_build_version": "0.17.0",
            "max_pyodide_build_version": "0.17.0"
        },
        "0.16.0": {
            "version": "0.16.0",
            "url": "https://example.com/xbuildenv-0.16.0.tar.gz",
            "sha256": "abcdef1234567890",
            "python_version": "3.8.10",
            "emscripten_version": "2.0.10",
            "min_pyodide_build_version": "0.16.0",
            "max_pyodide_build_version": "0.16.0"
        }
    }
}
        """.strip()
    )

    new_metadata_raw = add_version(
        metadata.to_json(),
        "0.18.0",
        "https://example.com/xbuildenv-0.18.0.tar.gz",
        "abcdef1234567890",
    )

    new_metadata = CrossBuildEnvMetaSpec.from_json(new_metadata_raw)
    assert new_metadata.releases["0.18.0"].version == "0.18.0"
    assert (
        new_metadata.releases["0.18.0"].url
        == "https://example.com/xbuildenv-0.18.0.tar.gz"
    )
    assert new_metadata.releases["0.18.0"].sha256 == "abcdef1234567890"

    # Check that the new release is first in the list
    assert list(new_metadata.releases.keys())[0] == "0.18.0"
    assert list(new_metadata.releases.keys())[1] == "0.17.0"
    assert list(new_metadata.releases.keys())[2] == "0.16.0"

    new_metadata_raw = add_version(
        metadata.to_json(),
        "0.16.1",
        "https://example.com/xbuildenv-0.16.1.tar.gz",
        "abcdef1234567890",
    )

    new_metadata = CrossBuildEnvMetaSpec.from_json(new_metadata_raw)
    assert new_metadata.releases["0.16.1"].version == "0.16.1"
    assert (
        new_metadata.releases["0.16.1"].url
        == "https://example.com/xbuildenv-0.16.1.tar.gz"
    )
    assert new_metadata.releases["0.16.1"].sha256 == "abcdef1234567890"

    assert list(new_metadata.releases.keys())[0] == "0.17.0"
    assert list(new_metadata.releases.keys())[1] == "0.16.1"
    assert list(new_metadata.releases.keys())[2] == "0.16.0"

    new_metadata_raw = add_version(
        metadata.to_json(),
        "0.17.0a1",
        "https://example.com/xbuildenv-0.17.0a1.tar.gz",
        "abcdef1234567890",
    )

    new_metadata = CrossBuildEnvMetaSpec.from_json(new_metadata_raw)
    assert new_metadata.releases["0.17.0a1"].version == "0.17.0a1"
    assert (
        new_metadata.releases["0.17.0a1"].url
        == "https://example.com/xbuildenv-0.17.0a1.tar.gz"
    )
    assert new_metadata.releases["0.17.0a1"].sha256 == "abcdef1234567890"

    assert list(new_metadata.releases.keys())[0] == "0.17.0"
    assert list(new_metadata.releases.keys())[1] == "0.17.0a1"
    assert list(new_metadata.releases.keys())[2] == "0.16.0"


def test_add_version_full():
    metadata = CrossBuildEnvMetaSpec.from_json(
        """
{
    "releases": {
        "0.17.0": {
            "version": "0.17.0",
            "url": "https://example.com/xbuildenv-0.17.0.tar.gz",
            "sha256": "1234567890abcdef",
            "python_version": "3.8.10",
            "emscripten_version": "2.0.10",
            "min_pyodide_build_version": "0.17.0",
            "max_pyodide_build_version": "0.17.0"
        },
        "0.16.0": {
            "version": "0.16.0",
            "url": "https://example.com/xbuildenv-0.16.0.tar.gz",
            "sha256": "abcdef1234567890",
            "python_version": "3.8.10",
            "emscripten_version": "2.0.10",
            "min_pyodide_build_version": "0.16.0",
            "max_pyodide_build_version": "0.16.0"
        }
    }
}
        """.strip()
    )

    new_metadata_raw = add_version(
        metadata.to_json(),
        "0.18.0",
        "https://example.com/xbuildenv-0.18.0.tar.gz",
        "abcdef1234567890",
        python_version="3.8.11",
        emscripten_version="2.0.11",
        min_pyodide_build_version="0.18.0",
        max_pyodide_build_version="0.18.0",
    )

    new_metadata = CrossBuildEnvMetaSpec.from_json(new_metadata_raw)
    assert new_metadata.releases["0.18.0"].version == "0.18.0"
    assert (
        new_metadata.releases["0.18.0"].url
        == "https://example.com/xbuildenv-0.18.0.tar.gz"
    )
    assert new_metadata.releases["0.18.0"].sha256 == "abcdef1234567890"
    assert new_metadata.releases["0.18.0"].python_version == "3.8.11"
    assert new_metadata.releases["0.18.0"].emscripten_version == "2.0.11"
    assert new_metadata.releases["0.18.0"].min_pyodide_build_version == "0.18.0"
    assert new_metadata.releases["0.18.0"].max_pyodide_build_version == "0.18.0"


def test_exclude_none():
    metadata = CrossBuildEnvMetaSpec.from_json(
        """
{
    "releases": {
        "0.17.0": {
            "version": "0.17.0",
            "url": "https://example.com/xbuildenv-0.17.0.tar.gz",
            "sha256": "1234567890abcdef",
            "python_version": "3.8.10",
            "emscripten_version": "2.0.10"
        }
    }
}
        """.strip()
    )

    new_metadata_raw = add_version(
        metadata.to_json(),
        "0.18.0",
        "https://example.com/xbuildenv-0.18.0.tar.gz",
        "abcdef1234567890",
    )

    metadata = json.loads(new_metadata_raw)
    assert "releases" in metadata
    assert "0.17.0" in metadata["releases"]
    assert "python_version" in metadata["releases"]["0.17.0"]
    # unspecified fields should be excluded
    assert "min_pyodide_build_version" not in metadata["releases"]["0.17.0"]


def test_parse_env_var():
    testdata = """
export PYVERSION ?= 3.45.67
export PYODIDE_EMSCRIPTEN_VERSION ?= 1.23.45
export SOMETHING_ELSE ?= hello
"""

    assert parse_env_var(testdata, "PYVERSION") == "3.45.67"
    assert parse_env_var(testdata, "PYODIDE_EMSCRIPTEN_VERSION") == "1.23.45"
    assert parse_env_var(testdata, "SOMETHING_ELSE") == "hello"


@pytest.mark.parametrize(
    "ver", ["0.29.5", "314.0.8", "315.0.0a3", "315.0.0b1", "315.0.0rc2"]
)
def test_validate_version_valid(ver):
    assert validate_version(ver) == ver


@pytest.mark.parametrize(
    "bad_ver",
    [
        "v314.0.8",
        "../314.0.8",
        "314.0.8/../../evil",
        "--help",
        "314.0.8 @someone",
        "314.0.8.dev0",
        "",
    ],
)
def test_validate_version_invalid(bad_ver):
    with pytest.raises(ValueError, match="Invalid release version format"):
        validate_version(bad_ver)


def _make_tar_gz(entries: list[tuple[str, bytes | None, str | None]]) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        for name, data, linkname in entries:
            info = tarfile.TarInfo(name=name)
            if linkname is not None:
                info.type = tarfile.SYMTYPE
                info.linkname = linkname
                tf.addfile(info)
            else:
                assert data is not None
                info.size = len(data)
                tf.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def test_read_makefile_envs_from_archive():
    archive = _make_tar_gz(
        [
            (
                "./xbuildenv/pyodide-root/Makefile.envs",
                b"export PYVERSION ?= 3.14.2\nexport PYODIDE_EMSCRIPTEN_VERSION ?= 5.0.3\n",
                None,
            )
        ]
    )
    content = read_makefile_envs_from_archive(archive)
    assert parse_env_var(content, "PYVERSION") == "3.14.2"
    assert parse_env_var(content, "PYODIDE_EMSCRIPTEN_VERSION") == "5.0.3"


def test_read_makefile_envs_rejects_symlink():
    archive = _make_tar_gz(
        [("xbuildenv/pyodide-root/Makefile.envs", None, "/etc/passwd")]
    )
    with pytest.raises(RuntimeError, match="not found in cross-build archive"):
        read_makefile_envs_from_archive(archive)
