import assert from "node:assert/strict";
import { afterEach, describe, it } from "node:test";

import { getGlobalRuntimeEnv } from "../../environments";

describe("getGlobalRuntimeEnv", () => {
  const proc = process as any;
  const originalBrowser = proc.browser;

  afterEach(() => {
    if (originalBrowser === undefined) {
      delete proc.browser;
    } else {
      proc.browser = originalBrowser;
    }
  });

  it("detects Node when process.browser is undefined", () => {
    delete proc.browser;
    const env = getGlobalRuntimeEnv();
    assert.equal(env.IN_NODE, true);
    assert.equal(env.IN_BROWSER, false);
  });

  // webpack defines process.browser as false in server bundles (#3893)
  it("detects Node when process.browser is false", () => {
    proc.browser = false;
    const env = getGlobalRuntimeEnv();
    assert.equal(env.IN_NODE, true);
    assert.equal(env.IN_BROWSER, false);
  });

  it("does not detect Node when process.browser is true", () => {
    proc.browser = true;
    assert.throws(
      () => getGlobalRuntimeEnv(),
      /Cannot determine runtime environment/,
    );
  });
});
