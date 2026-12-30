import json
import sys
from pathlib import Path

import pytest

sys.path.append(str(Path(__file__).parents[1]))
from create_xbuildenv import (
    _check_unisolated_packages_match_dist,
    _summarize,
    create,
)


def _write_lockfile(pyodide_root: Path, versions: dict[str, str]) -> None:
    lockfile = pyodide_root / "dist" / "pyodide-lock.json"
    lockfile.parent.mkdir(parents=True, exist_ok=True)
    lockfile.write_text(
        json.dumps(
            {
                "packages": {
                    name: {"name": name, "version": version}
                    for name, version in versions.items()
                }
            }
        )
    )


def test_check_unisolated_packages_match_dist(tmp_path):
    _write_lockfile(tmp_path, {"numpy": "2.4.3", "scipy": "1.17.0"})

    _check_unisolated_packages_match_dist(
        tmp_path, {"numpy": "2.4.3", "scipy": "1.17.0"}
    )


def test_check_unisolated_packages_mismatched(tmp_path):
    # What ENABLE_PREBUILT_PACKAGES=1 produces when pyodide-recipes don't match
    # this repo
    _write_lockfile(tmp_path, {"numpy": "2.4.3", "scipy": "1.18.0"})

    with pytest.raises(ValueError, match="do not match the distribution"):
        _check_unisolated_packages_match_dist(
            tmp_path, {"numpy": "2.4.3", "scipy": "1.17.0"}
        )


def test_check_unisolated_packages_normalizes_names(tmp_path):
    _write_lockfile(tmp_path, {"ruamel.yaml": "0.18.6"})

    _check_unisolated_packages_match_dist(tmp_path, {"ruamel-yaml": "0.18.6"})


def test_check_unisolated_packages_missing_is_not_fatal(tmp_path, caplog):
    # A subset build egitimately omits packages.
    _write_lockfile(tmp_path, {"numpy": "2.4.3"})

    _check_unisolated_packages_match_dist(
        tmp_path, {"numpy": "2.4.3", "scipy": "1.17.0"}
    )

    assert "scipy" in caplog.text


def test_check_unisolated_packages_no_lockfile(tmp_path):
    with pytest.raises(FileNotFoundError):
        _check_unisolated_packages_match_dist(tmp_path, {"numpy": "2.4.3"})

    _check_unisolated_packages_match_dist(
        tmp_path, {"numpy": "2.4.3"}, skip_missing_files=True
    )


def test_summarize(tmp_path):
    xbuildenv = tmp_path / "xbuildenv"
    lockfile = xbuildenv / "pyodide-root" / "dist" / "pyodide-lock.json"
    lockfile.parent.mkdir(parents=True)
    lockfile.write_text(
        json.dumps(
            {
                "packages": {
                    "openblas": {
                        "name": "openblas",
                        "version": "0.3.26",
                        "sha256": "bbbb",
                        "package_type": "shared_library",
                    },
                    "micropip": {
                        "name": "micropip",
                        "version": "0.11.0",
                        "sha256": "aaaa",
                        "package_type": "package",
                    },
                }
            }
        )
    )
    static_lib = xbuildenv / "site-packages-extras" / "scipy" / "libsf_error_state.a"
    static_lib.parent.mkdir(parents=True)
    static_lib.touch()

    summary = _summarize(
        xbuildenv,
        {"scipy": "1.18.1", "numpy": "2.5.4"},
        python_version="3.14.2",
        emscripten_version="5.0.3",
    )

    assert "| Python version | `3.14.2` |" in summary
    assert "| Emscripten version | `5.0.3` |" in summary
    assert "| numpy | `2.5.4` |\n| scipy | `1.18.1` |" in summary
    assert (
        "## Pyodide runtime packages\n\n"
        "| Package | Version | SHA-256 |\n"
        "| --- | --- | --- |\n"
        "| micropip | `0.11.0` | `aaaa` |\n"
    ) in summary
    assert (
        "## Pyodide runtime shared libraries\n\n"
        "| Library | Version | SHA-256 |\n"
        "| --- | --- | --- |\n"
        "| openblas | `0.3.26` | `bbbb` |\n"
    ) in summary
    assert (
        "## Static libraries\n\n| Library |\n| --- |\n| sf_error_state |\n" in summary
    )


def test_xbuildenv_create(selenium, tmp_path):
    envpath = Path(tmp_path) / ".xbuildenv"
    root = Path(__file__).parents[2]

    create(envpath, root, skip_missing_files=True)

    assert (envpath / "xbuildenv").exists()
    assert (envpath / "xbuildenv" / "pyodide-root").is_dir()
    assert (envpath / "xbuildenv" / "site-packages-extras").is_dir()
    assert (envpath / "xbuildenv" / "requirements.txt").exists()
    assert (envpath / "xbuildenv" / "pyodide-root" / "build-config.json").exists()

    # pkg-config files for Python must be shipped and relocatable
    pc_files = list((envpath / "xbuildenv").glob("pyodide-root/**/pkgconfig/*.pc"))
    assert {f.name for f in pc_files} >= {
        "python3.pc",
        "python3-embed.pc",
    }
    for pc_file in pc_files:
        assert pc_file.name.startswith("python")
        content = pc_file.read_text()
        assert "prefix=${pcfiledir}/../..\n" in content
        assert str(root) not in content

    # Test that the pins in requirements.txt exactly match the versions of the
    # xbuild packages in our recipes.
    from pyodide_build.recipe.loader import load_all_recipes

    expected = {
        name: config.package.version
        for name, config in load_all_recipes(root / "packages").items()
        if config.build.cross_build_env
    }
    requirements = (envpath / "xbuildenv" / "requirements.txt").read_text()
    pins = dict(line.split("==", 1) for line in requirements.split() if "==" in line)
    assert pins == expected

    # ...and the versions we actually ship, which may come from pyodide-recipes
    lockfile = envpath / "xbuildenv" / "pyodide-root" / "dist" / "pyodide-lock.json"
    shipped = json.loads(lockfile.read_text())["packages"]
    for name, version in pins.items():
        if name in shipped:
            assert shipped[name]["version"] == version
