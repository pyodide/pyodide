#!/usr/bin/env python3
"""
Export the variables of Makefile.envs as a JSON file.

pyodide-build reads the build configuration of a cross-build environment from
Makefile.envs, which requires running ``make`` (or a fallback parser on Windows
where make is not available). This script evaluates Makefile.envs once, when
the cross-build environment is created, and stores the resolved values as JSON
so that consumers can read them without make.

Paths under PYODIDE_ROOT are stored with a ``$(PYODIDE_ROOT)`` placeholder,
since the cross-build environment is installed to a different location than
the one it was created in.
"""

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

PYODIDE_ROOT = Path(__file__).parents[1]

SCHEMA_VERSION = 1

ROOT_PLACEHOLDER = "$(PYODIDE_ROOT)"

# Stand-in for PYODIDE_ROOT while evaluating Makefile.envs, replaced with
# ROOT_PLACEHOLDER in the output.
_ROOT_SENTINEL = "/__pyodide_root_placeholder__"

_DUMP_TARGET = ".dump_build_config"

# Variables that are not part of the build configuration: they depend on the
# machine the cross-build environment was created on, or are only used to run
# the build of Pyodide itself.
_EXCLUDED_VARS = {
    "BASH_ENV",
    "HOSTPYTHON",
    "HOSTPYTHONROOT",
    "MAKEFLAGS",
}

# A rule that prints, as JSON, the exported variables that are defined in the
# makefile (as opposed to the environment or the command line). Variables that
# are not exported are not in the environment of the recipe and are skipped.
# Note: We know that this rule is horrible, and any fix to make it more readable would be welcomed.
#       Anyways, this is used only to generate the JSON file so nobody cares as long as it prints the correct JSON...
_DUMP_RULE = (
    "{target}: ; "
    '@"{python}" -c \'import json, os, sys; '
    "print(json.dumps({{n: os.environ[n] for n in sys.argv[1:] if n in os.environ}}))' "
    "$(foreach v,$(.VARIABLES),$(if $(filter file,$(origin $(v))),$(v)))"
)


def get_build_config(
    makefile_envs: Path = PYODIDE_ROOT / "Makefile.envs",
) -> dict[str, Any]:
    """
    Evaluate makefile_envs and return the variables it exports.

    The evaluation does not inherit the caller's environment, so the result is
    the default configuration regardless of variables such as PYODIDE_DEBUG or
    PYVERSION that may be set in the shell.
    """
    base_env = {"PATH": os.environ.get("PATH", ""), "PYODIDE_ROOT": _ROOT_SENTINEL}
    dump_rule = _DUMP_RULE.format(target=_DUMP_TARGET, python=sys.executable)
    # Pass the rule as a second makefile rather than with `make --eval`, which
    # is not supported by make 3.81 that macOS ships.
    with tempfile.TemporaryDirectory() as tmpdir:
        dump_makefile = Path(tmpdir) / "dump.mk"
        dump_makefile.write_text(dump_rule + "\n")
        result = subprocess.run(
            [
                "make",
                "--no-print-directory",
                "-f",
                str(makefile_envs),
                "-f",
                str(dump_makefile),
                # Don't source pyodide_env.sh, it modifies the environment
                # according to the local emsdk installation.
                "BASH_ENV=",
                _DUMP_TARGET,
            ],
            capture_output=True,
            text=True,
            env=base_env,
            check=False,
        )
    if result.returncode != 0:
        raise RuntimeError(
            f"Failed to load environment variables from {makefile_envs}:\n{result.stderr}"
        )

    environ = json.loads(result.stdout)
    variables = {
        name: value.replace(_ROOT_SENTINEL, ROOT_PLACEHOLDER).strip()
        for name, value in sorted(environ.items())
        if name not in _EXCLUDED_VARS
    }
    return {"schema_version": SCHEMA_VERSION, "variables": variables}


def write_build_config(
    output: Path, makefile_envs: Path = PYODIDE_ROOT / "Makefile.envs"
) -> None:
    config = get_build_config(makefile_envs)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(config, indent=2) + "\n")


def parse_args():
    parser = argparse.ArgumentParser(
        description="Export the variables of Makefile.envs as a JSON file."
    )
    parser.add_argument("output", type=Path, help="path to the output JSON file")
    parser.add_argument(
        "--makefile-envs",
        type=Path,
        default=PYODIDE_ROOT / "Makefile.envs",
        help="path to Makefile.envs (default: %(default)s)",
    )
    return parser.parse_args()


def main():
    args = parse_args()
    write_build_config(args.output, args.makefile_envs)
    print(f"Build configuration written to {args.output}")


if __name__ == "__main__":
    main()
