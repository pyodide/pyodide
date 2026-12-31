# The nightly cross-build environments repository runs this script with
# `uv run`, without a Pyodide development environment.
# /// script
# dependencies = ["packaging", "pyodide-build", "requests"]
# ///

import argparse
import hashlib
import os
import shutil
import tempfile
from collections.abc import Callable, Generator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import requests
from packaging.version import Version

from pyodide_build.xbuildenv_releases import (
    CrossBuildEnvMetaSpec,
    CrossBuildEnvReleaseSpec,
)

# Pyodide build version that is compatible with the latest cross-build environment
# Note for maintainers: update this value when there are breaking changes in the cross-build environment
MIN_COMPATIBLE_PYODIDE_BUILD_VERSION = "0.26.0"


def nightly_sort_key(version: str) -> tuple[int, str]:
    # A nightly version is a date with an optional suffix, such as
    # 20260723-abi_2026_5, which packaging cannot parse.
    date = version[:8]
    return (int(date) if date.isdigit() else 0, version)


@dataclass(frozen=True)
class Channel:
    """Where a set of cross-build environments is released and recorded."""

    repo: str
    url: str
    debug_url: str
    metadata_dir: Path
    metadata_file: str
    debug_metadata_file: str
    sort_key: Callable[[str], Any]


# v2 extends v1 by adding published_at. v1 is frozen.
STABLE = Channel(
    repo="pyodide/pyodide",
    url="https://github.com/pyodide/pyodide/releases/download/{version}/xbuildenv-{version}.tar.gz",
    debug_url="https://github.com/pyodide/pyodide/releases/download/{version}/xbuildenv-debug-{version}.tar.gz",
    metadata_dir=Path(__file__).parents[1] / "metadata",
    metadata_file="pyodide-cross-build-environments-v2.json",
    debug_metadata_file="pyodide-cross-build-environments-debug-v2.json",
    sort_key=Version,
)

NIGHTLY = Channel(
    repo="pyodide/pyodide-build-environment-nightly",
    url="https://github.com/pyodide/pyodide-build-environment-nightly/releases/download/{version}/xbuildenv.tar.bz2",
    debug_url="https://github.com/pyodide/pyodide-build-environment-nightly/releases/download/{version}/xbuildenv-debug.tar.bz2",
    metadata_dir=Path(),
    metadata_file="nightly-cross-build-environments-release.json",
    debug_metadata_file="nightly-cross-build-environments-debug.json",
    sort_key=nightly_sort_key,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser("Update cross-build environments files")
    parser.add_argument("version", help="version of the cross-build environment")
    parser.add_argument(
        "--nightly",
        action="store_true",
        help="update the metadata of a nightly release in pyodide-build-environment-nightly",
    )
    parser.add_argument(
        "--metadata-dir",
        type=Path,
        help=(
            "directory that holds the metadata files (default: metadata/ in this "
            "repository, or the current directory with --nightly)"
        ),
    )

    return parser.parse_args()


def get_archive(url: str) -> bytes | None:
    resp = requests.get(url)
    if resp.status_code == 404:
        return None
    resp.raise_for_status()

    return resp.content


# If you want to test this locally, you can set a short-lived token
# with GITHUB_TOKEN=$(gh auth token --scopes repo) to avoid hitting the rate limit.
def get_published_at(repo: str, version: str) -> str:
    url = f"https://api.github.com/repos/{repo}/releases/tags/{version}"
    headers = {}
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    resp = requests.get(url, headers=headers)
    resp.raise_for_status()
    return resp.json()["published_at"]


def parse_env_var(content: str, var_name: str) -> str:
    # A very dummy parser for env vars.
    for line in content.splitlines():
        if line.startswith(f"export {var_name}"):
            return line.split("=")[1].strip()

    return ""


@contextmanager
def extract_archive(archive: bytes, filename: str) -> Generator[Path]:
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_dir_path = Path(tmp_dir)
        archive_path = tmp_dir_path / filename
        archive_path.write_bytes(archive)

        # Extract the archive
        shutil.unpack_archive(str(archive_path), extract_dir=tmp_dir)

        yield tmp_dir_path


def add_version(
    raw_metadata: str,
    version: str,
    url: str,
    digest: str,
    python_version: str | None = None,
    emscripten_version: str | None = None,
    published_at: str | None = None,
    min_pyodide_build_version: str | None = None,
    max_pyodide_build_version: str | None = None,
    sort_key: Callable[[str], Any] = Version,
) -> str:
    metadata = CrossBuildEnvMetaSpec.from_json(raw_metadata)
    new_release = CrossBuildEnvReleaseSpec(
        version=version,
        url=url,
        sha256=digest,
        python_version=python_version or "FIXME",
        emscripten_version=emscripten_version or "FIXME",
        published_at=published_at or "",
        min_pyodide_build_version=min_pyodide_build_version or "FIXME",
        # Max version is optional, and maintainers should update it when needed.
        max_pyodide_build_version=max_pyodide_build_version or None,
    )

    metadata.releases[version] = new_release

    # Sort releases in reverse order
    metadata.releases = dict(
        sorted(metadata.releases.items(), reverse=True, key=lambda x: sort_key(x[0]))
    )
    return metadata.to_json()


def main():
    args = parse_args()

    channel = NIGHTLY if args.nightly else STABLE
    metadata_dir = args.metadata_dir or channel.metadata_dir
    metadata_file = metadata_dir / channel.metadata_file
    debug_metadata_file = metadata_dir / channel.debug_metadata_file

    version = args.version
    full_url = channel.url.format(version=version)

    content = get_archive(full_url)
    if content is None:
        raise RuntimeError(f"Release tarball not found: {full_url}")
    digest = hashlib.sha256(content).hexdigest()

    with extract_archive(content, Path(full_url).name) as extracted:
        makefile_path = extracted / "xbuildenv" / "pyodide-root" / "Makefile.envs"
        makefile_content = makefile_path.read_text()
        python_version = parse_env_var(makefile_content, "PYVERSION")
        emscripten_version = parse_env_var(
            makefile_content, "PYODIDE_EMSCRIPTEN_VERSION"
        )

    published_at = get_published_at(channel.repo, version)

    common_args = dict(
        version=version,
        python_version=python_version,
        emscripten_version=emscripten_version,
        published_at=published_at,
        min_pyodide_build_version=MIN_COMPATIBLE_PYODIDE_BUILD_VERSION,
        sort_key=channel.sort_key,
    )

    new_metadata = add_version(
        metadata_file.read_text(), url=full_url, digest=digest, **common_args
    )
    metadata_file.write_text(new_metadata + "\n")

    # Also update the debug metadata if a debug xbuildenv was published for this release.
    debug_url = channel.debug_url.format(version=version)
    debug_content = get_archive(debug_url)
    if debug_content is not None:
        # I'm unsure if this sanity check is best placed here, or in the
        # CircleCI config, or if we should not have it at all altogether
        if len(debug_content) <= len(content):
            raise RuntimeError(
                f"The debug xbuildenv ({len(debug_content):,} bytes) is not larger than "
                f"release xbuildenv ({len(content):,} bytes). The debug build "
                f"(PYODIDE_DEBUG=1) should always produce a larger archive"
            )
        debug_digest = hashlib.sha256(debug_content).hexdigest()
        new_debug_metadata = add_version(
            debug_metadata_file.read_text(),
            url=debug_url,
            digest=debug_digest,
            **common_args,
        )
        debug_metadata_file.write_text(new_debug_metadata + "\n")
    else:
        print(f"No debug xbuildenv found for {version}, skipping debug metadata update")


if __name__ == "__main__":
    main()
