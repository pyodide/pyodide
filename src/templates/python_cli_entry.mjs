import { loadPyodide } from "./pyodide.mjs";
import { existsSync, readdirSync, statSync } from "fs";
import { dirname, join } from "path";

/**
 * Convert an ordinary Windows absolute drive path to its mounted Emscripten
 * path.
 *
 * For example, "C:\path\to\file" becomes "/c/path/to/file".
 */
function windowsPathToUnix(path) {
  if (process.platform !== "win32") {
    return path;
  }

  const match = /^([A-Za-z]):[\\/]/.exec(path);
  if (!match) {
    return path;
  }

  return `/${match[1].toLowerCase()}${path.slice(2).replace(/[\\/]+/g, "/")}`;
}

/**
 * Inverse of windowsPathToUnix: convert a mounted Emscripten drive path back
 * to a native Windows path.
 *
 * For example, "/c/path/to/file" becomes "C:\path\to\file". Other paths are
 * returned unchanged.
 */
function unixPathToWindows(path) {
  if (process.platform !== "win32") {
    return path;
  }

  const match = /^\/([a-z])(?:\/|$)/.exec(path);
  if (!match) {
    return path;
  }

  const rest = path.slice(2).replace(/\//g, "\\");
  return `${match[1].toUpperCase()}:${rest || "\\"}`;
}

/**
 * Return native Windows drive roots referenced by paths and their Emscripten
 * mount points.
 *
 * On Windows, readdirSync("/") only returns the directory under the working drive (e.g. C:\)
 * Since the working directory may differ from the directory that this script is executed from (== python is executed from),
 * we need to mount the other drives as well.
 */
function windowsDriveMounts() {
  const candidatePaths = getWindowsPathCandidates();
  const drives = new Set();
  for (const path of candidatePaths) {
    const match = /^([A-Za-z]):[\\/]/.exec(path);
    if (match) {
      drives.add(match[1].toUpperCase());
    }
  }

  return [...drives]
    .sort()
    .filter((drive) => {
      const root = `${drive}:\\`;
      return isAccessibleDriveRoot(root);
    })
    .map((drive) => {
      const root = `${drive}:\\`;
      return { root, mountpoint: `/${drive.toLowerCase()}` };
    });
}

function isAccessibleDriveRoot(root) {
  try {
    return statSync(root).isDirectory();
  } catch {
    // Unavailable or inaccessible drive roots cannot be mounted.
    return false;
  }
}

/**
 * Determine which native top level directories to mount into the Emscripten
 * file system.
 *
 * This is a bit brittle, if the machine has a top level directory with certain
 * names it is possible this could break. The most surprising one here is tmp, I
 * am not sure why but if we link tmp then the process silently fails.
 */
function dirsToMount() {
  if (process.platform === "win32") {
    return windowsDriveMounts();
  }

  const filteredDirs = new Set([
    // Unix
    "dev",
    "lib",
    "proc",
  ]);

  return readdirSync("/")
    .filter((dir) => !filteredDirs.has(dir))
    .filter((dir) => !dir.startsWith("$")) // System directories in Windows, such as $Recycle.Bin
    .filter((dir) => {
      // Use stat to confirm this entry is a directory.
      try {
        const st = statSync("/" + dir);
        return st.isDirectory();
      } catch (e) {
        return false;
      }
    })
    .map((dir) => ({ root: "/" + dir, mountpoint: "/" + dir }));
}

/**
 * Escape backslashes in a Windows path for use in Python strings.
 */
function escapeWindowsPath(path) {
  if (process.platform === "win32") {
    return path.replace(/\\/g, "\\\\");
  }
  return path;
}

const thisProgramFlag = "--this-program=";
const thisProgramIndex = process.argv.findIndex((x) =>
  x.startsWith(thisProgramFlag),
);
const args = process.argv.slice(thisProgramIndex + 1).map(windowsPathToUnix);
const _sysExecutable = process.argv[thisProgramIndex].slice(
  thisProgramFlag.length,
);

/**
 * Return the virtual environment that Python is run from, if any.
 *
 * VIRTUAL_ENV is set when the venv is activated. Otherwise, on Windows, a venv
 * created by uv has a trampoline at venv\Scripts\python.exe that runs this
 * interpreter and sets __PYVENV_LAUNCHER__ to its own path, like CPython's venv
 * launcher. CPython's getpath only reads it on Windows and macOS, so detect the
 * venv here.
 */
function getVirtualEnv() {
  if (process.env.VIRTUAL_ENV) {
    return process.env.VIRTUAL_ENV;
  }
  const launcher = process.env.__PYVENV_LAUNCHER__;
  if (process.platform !== "win32" || !launcher) {
    return undefined;
  }
  const venv = dirname(dirname(launcher));
  return existsSync(join(venv, "pyvenv.cfg")) ? venv : undefined;
}
const virtualEnv = getVirtualEnv();

/**
 * Return the paths to mount into the Emscripten file system.
 * This is used only on Windows to determine which drives to mount.
 *
 * Alternatively, we can loop through all drives A-Z and check if they exist,
 * but that introduces additional overhead. For now, we'll just use the paths
 * that are passed to the script.
 */
function getWindowsPathCandidates() {
  const pythonPath = process.env.PYTHONPATH?.split(";") ?? [];
  return [
    process.cwd(),
    _sysExecutable,
    ...process.argv.slice(thisProgramIndex + 1),
    virtualEnv,
    ...pythonPath,
    // uv runs its interpreter query script from its cache directory, which
    // may be on a different drive (by default %LOCALAPPDATA%\uv\cache).
    // WindowsToLinuxPathFinder maps the native path in sys.path to the mount.
    ...(process.env.UV !== undefined
      ? [process.env.UV_CACHE_DIR, process.env.LOCALAPPDATA]
      : []),
  ];
}

function fsInit(FS) {
  const mounts = dirsToMount();
  for (const mount of mounts) {
    FS.mkdirTree(mount.mountpoint);
    FS.mount(FS.filesystems.NODEFS, { root: mount.root }, mount.mountpoint);
  }
}

function patchPlatformForUv(py) {
  // UV uses sysconfig configs to determine platform details when installing
  // packages through `uv pip`. When running on Windows, we need to patch
  // sysconfig to return the correct values for a Windows platform.
  if (process.platform !== "win32" || process.env.UV === undefined) {
    return;
  }

  const virtualEnvPrefix = virtualEnv || "/";
  const baseExecutable = unixPathToWindows(
    py.runPython("import sys; sys._base_executable"),
  );
  py.runPython(
    `
    import sys
    import sysconfig
    import os, ntpath, posixpath
    sys.prefix = "${escapeWindowsPath(virtualEnvPrefix)}"
    sys.executable = "${escapeWindowsPath(_sysExecutable)}"
    sys._base_executable = "${escapeWindowsPath(baseExecutable)}"
    sysconfig._INSTALL_SCHEMES['venv'] = sysconfig._INSTALL_SCHEMES['nt_venv']
    def _abspath(path):
      """uv tries to call abspath on a windows path, make it work"""
      if ntpath.isabs(path):
        return path
      elif posixpath.isabs(path):  # we cannot use posixpath.abspath directly here because it ends up infinite recursion
        return path
      else:
        return posixpath.abspath(path)
    os.path.abspath = _abspath
    `,
  );
}

function calculateSysPath(py) {
  // On windows, packages are installed in a different location (Lib\\site-packages)
  // compared to other platforms (lib/pythonX.Y/site-packages).
  // In this case, Python will not be able to setup the sys.path correctly by itself,
  // so we need to manually add the site-packages path to sys.path.
  if (process.platform === "win32") {
    const virtualEnvPrefix = virtualEnv;
    if (!virtualEnvPrefix) {
      return;
    }

    const sitePackagesPath = `${virtualEnvPrefix}\\Lib\\site-packages`;
    // check if the path exists
    const stat = statSync(sitePackagesPath);
    if (!stat.isDirectory()) {
      return;
    }

    py.runPython(
      `
      import sys
      site_packages_path = "${windowsPathToUnix(sitePackagesPath)}"
      if site_packages_path not in sys.path:
          sys.path.append(site_packages_path)
      `,
    );
  }
}

async function main() {
  let py;
  try {
    py = await loadPyodide({
      args,
      _sysExecutable,
      env: Object.assign(
        {
          PYTHONINSPECT: "",
          // In Windows, passing _sysExecutable doesn't seem to set sys.executable to python.bat
          // since the python.bat batch file is not a real executable that Python interpreter can inspect.
          // Therefore, we force set PYTHONEXECUTABLE here to ensure sys.executable is correct.
          PYTHONEXECUTABLE: windowsPathToUnix(_sysExecutable),
        },
        process.env,
        { HOME: windowsPathToUnix(process.cwd()) },
      ),
      fsInit,
    });
  } catch (e) {
    if (e.constructor.name !== "ExitStatus") {
      throw e;
    }
    // If the user passed `--help`, `--version`, or a set of command line
    // arguments that is invalid in some way, we will exit here.
    process.exit(e.status);
  }
  py.setStdout();
  py.setStderr();

  // os._exit() called from the event loop or from a finalizer doesn't reach
  // us as an ExitStatus.
  py._api.on_exit = (e) => process.exit(e.status);

  try {
    await py.useNodeSockFS();
  } catch (e) {
    console.warn("Failed to initialize socket support");
  }

  let sideGlobals = py.runPython("{}");
  function handleExit(code) {
    if (code === undefined) {
      code = 0;
    }

    // Workaround: some native extensions don't implement
    // tp_traverse, so Py_FinalizeEx may destroy type objects before their
    // instances, crashing on stale function pointers in Wasm.
    // Force-clearing modules and running GC here while types are still alive to
    // avoid fatal errors during finalization.
    // See:
    //   1. https://pyo3.rs/v0.24.2/class/protocols.html#garbage-collector-integration
    //   2. tp_traverse: https://docs.python.org/3/c-api/typeobj.html#c.PyTypeObject.tp_traverse
    //   3. https://github.com/pyodide/pyodide/issues/6234
    try {
      py.runPython("import sys, gc; sys.modules.clear(); gc.collect()");
    } catch (e) {
      // Best-effort — proceed to finalization even if this fails.
    }
    try {
      if (py._module._Py_FinalizeEx() < 0) {
        code = 120;
      }
    } catch (e) {
      if (e.constructor.name === "ExitStatus") {
        // An atexit handler called os._exit().
        process.exit(e.status);
      }
      // During interpreter finalization, Python modules are being torn down.
      // If a remaining live object triggers an error, we try to format it via sys.excepthook.
      // However when there is a fatal error that we cannot process (e.g. function signature mismatch)
      // excephook itself will fail and we cannot recover.
      //
      // Catch that here and print whatever we can extract so the real
      // exception type and message are visible.
      console.error("Error during interpreter finalization:");
      console.error(e);
      code = 120;
    }
    // It's important to call `process.exit` immediately after
    // `_Py_FinalizeEx` because otherwise any asynchronous tasks still
    // scheduled will segfault.
    process.exit(code);
  }
  sideGlobals.set("handleExit", handleExit);

  py.runPython(
    `
    from pyodide._package_loader import SITE_PACKAGES, should_load_dynlib
    from pyodide.ffi import to_js
    import re
    dynlibs_to_load = to_js([
        str(path) for path in SITE_PACKAGES.glob("**/*.so*")
        if should_load_dynlib(path)
    ])
    `,
    { globals: sideGlobals },
  );
  const dynlibs = sideGlobals.get("dynlibs_to_load");
  for (const dynlib of dynlibs) {
    try {
      await py._module.API.loadDynlib(dynlib);
    } catch (e) {
      console.error("Failed to load lib ", dynlib);
      console.error(e);
    }
  }

  patchPlatformForUv(py);
  calculateSysPath(py);

  py.runPython(
    `
    import asyncio
    # Keep the event loop alive until all tasks are finished, or SystemExit or
    # KeyboardInterupt is raised.
    loop = asyncio.get_event_loop()
    # Make sure we don't run _no_in_progress_handler before we finish _run_main.
    loop._in_progress += 1
    loop._no_in_progress_handler = handleExit
    loop._system_exit_handler = handleExit
    loop._keyboard_interrupt_handler = lambda: handleExit(130)
    `,
    { globals: sideGlobals },
  );

  let errcode;
  try {
    if (py._module.jspiSupported) {
      errcode = await py._module.promisingRunMain();
    } else {
      errcode = py._module._run_main();
    }
  } catch (e) {
    if (e.constructor.name === "ExitStatus") {
      process.exit(e.status);
    }
    py._api.fatal_error(e);
  }
  if (errcode) {
    // Finalize like CPython does, so that atexit handlers run and stdout is
    // flushed. We don't wait for pending tasks here.
    handleExit(errcode);
  }
  py.runPython("loop._decrement_in_progress()", { globals: sideGlobals });
}
main().catch((e) => {
  console.error(e);
  process.exit(1);
});
