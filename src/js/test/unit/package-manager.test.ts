import assert from "node:assert/strict";
import { afterEach, beforeEach, describe, it } from "node:test";
import { calculateInstallBaseUrl } from "../../compat";
import { PackageManager, toStringArray } from "../../load-package.ts";
import { genMockAPI, genMockModule } from "./test-helper.ts";

describe("PackageManager", () => {
  it("should initialize with API and Module", () => {
    const mockApi = genMockAPI();
    const mockMod = genMockModule();
    const _ = new PackageManager(mockApi, mockMod);
  });
});

describe("logStdout and logStderr", () => {
  it("Should use console.log and console.error if no logger is provided", (t) => {
    const mockApi = genMockAPI();
    const mockMod = genMockModule();

    const pm = new PackageManager(mockApi, mockMod);

    const logSpy = t.mock.method(pm, "stdout");
    const errorSpy = t.mock.method(pm, "stderr");

    pm.logStdout("stdout");
    pm.logStderr("stderr");

    assert.equal(logSpy.mock.callCount(), 1);
    assert.equal(errorSpy.mock.callCount(), 1);
    assert.equal(logSpy.mock.calls[0].arguments[0], "stdout");
    assert.equal(errorSpy.mock.calls[0].arguments[0], "stderr");
  });
});

describe("toStringArray", () => {
  it("Should convert string to array of strings", () => {
    assert.deepEqual(toStringArray("hello"), ["hello"]);
  });

  it("Should return the array if it is already an array", () => {
    assert.deepEqual(toStringArray(["hello", "world"]), ["hello", "world"]);
  });

  it("Should convert PyProxy to array of strings", () => {
    // TODO: use real PyProxy
    const pyProxyMock = {
      toJs: () => ["hello", "world"],
    };

    assert.deepEqual(toStringArray(pyProxyMock), ["hello", "world"]);
  });
});

describe("getLoadedPackageChannel", () => {
  it("Should return the loaded package from loadedPackages obj", () => {
    const mockApi = genMockAPI();
    const mockMod = genMockModule();

    const pm = new PackageManager(mockApi, mockMod);
    pm.loadedPackages = {
      package: "channel",
    };

    const loadedPackage = pm.getLoadedPackageChannel("package");
    assert.equal(loadedPackage, "channel");

    const notLoadedPackage = pm.getLoadedPackageChannel("notLoadedPackage");
    assert.equal(notLoadedPackage, null);
  });

  describe("streamReady and flushing buffers", () => {
    it("Should flush stdout and stderr buffers when stream is ready", (t) => {
      const mockApi = genMockAPI();
      const mockMod = genMockModule();

      const logStdoutSpy = t.mock.method(mockMod, "_print_stdout");
      const logStderrSpy = t.mock.method(mockMod, "_print_stderr");

      const pm = new PackageManager(mockApi, mockMod);
      pm.logStdout("stdout message");
      pm.logStderr("stderr message");

      // not called yet, buffers should not be flushed
      assert.equal(logStdoutSpy.mock.callCount(), 0);
      assert.equal(logStderrSpy.mock.callCount(), 0);

      pm.flushBuffers();

      // now buffers should be flushed
      assert.equal(logStdoutSpy.mock.callCount(), 1);
      assert.equal(logStderrSpy.mock.callCount(), 1);
    });
  });
});

describe("calculateInstallBaseUrl", () => {
  let originalLocation: any;

  beforeEach(() => {
    // Store original location
    originalLocation = globalThis.location;
  });

  afterEach(() => {
    // Restore original location
    if (originalLocation) {
      globalThis.location = originalLocation;
    } else {
      delete (globalThis as any).location;
    }
  });

  it("Should extract base URL from absolute HTTP URL", () => {
    const result = calculateInstallBaseUrl(
      "https://cdn.example.com/pyodide/pyodide-lock.json",
    );
    assert.equal(result, "https://cdn.example.com/pyodide/");
  });

  it("Should extract base URL from file URL", () => {
    const result = calculateInstallBaseUrl(
      "file:///tmp/pyodide/pyodide-lock.json",
    );
    assert.equal(result, "file:///tmp/pyodide/");
  });

  it("Should extract base URL from relative URL with path", () => {
    const result = calculateInstallBaseUrl("./pyodide/pyodide-lock.json");
    assert.equal(result, "./pyodide/");
  });

  it("Should extract base URL from relative URL with parent directory", () => {
    const result = calculateInstallBaseUrl("../pyodide/pyodide-lock.json");
    assert.equal(result, "../pyodide/");
  });

  it("Should handle URL with no path component", () => {
    const result = calculateInstallBaseUrl("pyodide-lock.json");
    assert.equal(result, ".");
  });

  it("Should handle empty string", () => {
    const result = calculateInstallBaseUrl("");
    assert.equal(result, ".");
  });

  it("Should fallback to location when URL has no slash", () => {
    // Mock browser location
    (globalThis as any).location = {
      toString: () => "https://example.com/app/",
    };

    const result = calculateInstallBaseUrl("pyodide-lock.json");
    assert.equal(result, "https://example.com/app/");
  });

  it("Should fallback to location when URL is empty", () => {
    // Mock browser location
    (globalThis as any).location = {
      toString: () => "https://example.com/app/",
    };

    const result = calculateInstallBaseUrl("");
    assert.equal(result, "https://example.com/app/");
  });

  it("Should fallback to '.' when no location available", () => {
    // Remove location to simulate environment without location
    delete (globalThis as any).location;

    const result = calculateInstallBaseUrl("pyodide-lock.json");
    assert.equal(result, ".");
  });

  it("Should handle URL with query parameters", () => {
    const result = calculateInstallBaseUrl(
      "https://cdn.example.com/pyodide/pyodide-lock.json?v=1.0",
    );
    assert.equal(result, "https://cdn.example.com/pyodide/");
  });

  it("Should handle URL with hash fragment", () => {
    const result = calculateInstallBaseUrl(
      "https://cdn.example.com/pyodide/pyodide-lock.json#section",
    );
    assert.equal(result, "https://cdn.example.com/pyodide/");
  });

  it("Should handle URL with both query parameters and hash", () => {
    const result = calculateInstallBaseUrl(
      "https://cdn.example.com/pyodide/pyodide-lock.json?v=1.0#section",
    );
    assert.equal(result, "https://cdn.example.com/pyodide/");
  });

  it("Should handle URL with username and password", () => {
    const result = calculateInstallBaseUrl(
      "https://user:pass@cdn.example.com/pyodide/pyodide-lock.json",
    );
    assert.equal(result, "https://user:pass@cdn.example.com/pyodide/");
  });
});

describe("loadPackage", () => {
  it("Should reject a requirement specifier with a clear error", async () => {
    const pm = new PackageManager(genMockAPI(), genMockModule());
    await assert.rejects(
      () => pm.loadPackage(["jsonpointer==3.0.0"]),
      /micropip\.install\(\) handles requirement specifiers/,
    );
  });

  it("Should isolate messageCallback and errorCallback across concurrent calls", async (t) => {
    const mockApi = genMockAPI();
    const makePkg = (name: string) => ({
      name,
      version: "1.0.0",
      file_name: `${name}-1.0.0-py3-none-any.whl`,
      install_dir: "site" as const,
      sha256: "",
      package_type: "package" as const,
      imports: [name],
      depends: [],
    });
    mockApi.lockfile_packages = {
      pkga: makePkg("pkgA"),
      pkgb: makePkg("pkgB"),
      pkgc: makePkg("pkgC"),
      faila: makePkg("failA"),
      failb: makePkg("failB"),
      failc: makePkg("failC"),
    };
    mockApi.bootstrapFinalizedPromise = Promise.resolve();
    mockApi.importlib = { invalidate_caches: () => {} };

    const pm = new PackageManager(mockApi, genMockModule());
    const defaultLogs: string[] = [];
    const defaultErrors: string[] = [];
    t.mock.method(pm, "logStdout", (msg: string) => defaultLogs.push(msg));
    t.mock.method(pm, "logStderr", (msg: string) => defaultErrors.push(msg));
    t.mock.method(
      pm as any,
      "downloadAndInstall",
      async (
        pkg: any,
        _toLoad: any,
        loaded: Set<any>,
        failed: Map<string, Error>,
      ) => {
        await new Promise((resolve) => setTimeout(resolve, 10));
        if (pkg.name.startsWith("fail")) {
          failed.set(pkg.name, new Error(`boom ${pkg.name}`));
          return;
        }
        loaded.add(pkg.packageData);
        pm.loadedPackages[pkg.name] = pkg.channel;
      },
    );

    const logs1: string[] = [];
    const logs2: string[] = [];
    await Promise.all([
      pm.loadPackage("pkgA", { messageCallback: (m) => logs1.push(m) }),
      pm.loadPackage("pkgB", { messageCallback: (m) => logs2.push(m) }),
    ]);

    assert.deepEqual(logs1, ["Loading pkgA", "Loaded pkgA"]);
    assert.deepEqual(logs2, ["Loading pkgB", "Loaded pkgB"]);
    assert.deepEqual(defaultLogs, []);

    await pm.loadPackage("pkgC");
    assert.deepEqual(logs1, ["Loading pkgA", "Loaded pkgA"]);
    assert.deepEqual(logs2, ["Loading pkgB", "Loaded pkgB"]);
    assert.deepEqual(defaultLogs, ["Loading pkgC", "Loaded pkgC"]);

    const errs1: string[] = [];
    const errs2: string[] = [];
    await Promise.allSettled([
      pm.loadPackage("failA", {
        messageCallback: () => {},
        errorCallback: (m) => errs1.push(m),
      }),
      pm.loadPackage("failB", {
        messageCallback: () => {},
        errorCallback: (m) => errs2.push(m),
      }),
    ]);

    assert.deepEqual(errs1, [
      "The following error occurred while loading failA:",
      "boom failA",
    ]);
    assert.deepEqual(errs2, [
      "The following error occurred while loading failB:",
      "boom failB",
    ]);
    assert.deepEqual(defaultErrors, []);

    await assert.rejects(() =>
      pm.loadPackage("failC", { messageCallback: () => {} }),
    );
    assert.equal(errs1.length, 2);
    assert.equal(errs2.length, 2);
    assert.deepEqual(defaultErrors, [
      "The following error occurred while loading failC:",
      "boom failC",
    ]);
  });
});
