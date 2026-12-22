#!/usr/bin/env bash

# get the absolute path of the root folder
# shellcheck disable=SC2164
ROOT=$(cd -- "$(dirname "${BASH_SOURCE[0]}")" >/dev/null 2>&1 ; pwd -P)

# When this script is run via make, PYODIDE_EMSCRIPTEN_VERSION is already
# exported from Makefile.envs; otherwise fall back to reading it from
# Makefile.envs directly.
if [ -z "$PYODIDE_EMSCRIPTEN_VERSION" ]; then
  PYODIDE_EMSCRIPTEN_VERSION=$(sed -n 's/^export PYODIDE_EMSCRIPTEN_VERSION ?= //p' "$ROOT/Makefile.envs")
fi
PYODIDE_EMSDK_DIR="$ROOT/emsdk/emsdk-$PYODIDE_EMSCRIPTEN_VERSION"

# emsdk_env.sh is fairly noisy, and suppress error message if the file doesn't
# exist yet (i.e. before building emsdk)
# shellcheck source=/dev/null
source "$PYODIDE_EMSDK_DIR/emsdk_env.sh" 2> /dev/null || true
export PATH="$ROOT/node_modules/.bin/:$PATH:$ROOT/packages/.artifacts/bin/"
EMCC_PATH=$(which emcc.py 2>/dev/null || echo ".")
EM_DIR=$(dirname "$EMCC_PATH")
export EM_DIR

if command -v ccache >/dev/null 2>&1; then
  export EM_COMPILER_WRAPPER="${EM_COMPILER_WRAPPER-ccache}"
fi
