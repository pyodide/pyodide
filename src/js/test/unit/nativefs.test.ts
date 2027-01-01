import assert from "node:assert/strict";
import fs from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { describe, it } from "node:test";
import { initializeNativeFS } from "../../nativefs.ts";

describe("NativeFS", () => {
  it("syncs nested files when resolve returns null", async (t) => {
    const mountpoint = fs.mkdtempSync(path.join(tmpdir(), "nativefs-"));
    t.after(() => fs.rmSync(mountpoint, { recursive: true }));

    let contents = "original";
    const file = {
      kind: "file",
      name: "item",
      getFile: async () => new File([contents], "item", { lastModified: 1000 }),
      createWritable: async () => ({
        write: async (data: Uint8Array) => {
          contents = new TextDecoder().decode(data);
        },
        close: async () => {},
      }),
    };
    const folder = {
      kind: "directory",
      name: "nested",
      values: () => [file],
      getFileHandle: async (name: string) => {
        assert.equal(name, file.name);
        return file;
      },
    };
    const root = { values: () => [folder], resolve: async () => null };
    const mount = { mountpoint, opts: { fileSystemHandle: root } };

    const FS = {
      filesystems: {
        MEMFS: { getFileDataAsTypedArray: (node: any) => node.contents },
      },
      readdir: fs.readdirSync,
      stat: fs.statSync,
      isDir: (mode: number) => (mode & 0o170000) === 0o040000,
      isFile: (mode: number) => (mode & 0o170000) === 0o100000,
      mkdirTree: fs.mkdirSync,
      writeFile: fs.writeFileSync,
      chmod: fs.chmodSync,
      utime: fs.utimesSync,
      lookupPath: (p: string) => ({ node: { contents: fs.readFileSync(p) } }),
    };
    initializeNativeFS({ FS, PATH: { ...path, join2: path.join } } as any);
    const native = (FS.filesystems as any).NATIVEFS_ASYNC;
    const localPath = path.join(mountpoint, "nested", "item");
    await native.syncfs(mount, true, assert.ifError);
    assert.equal(fs.readFileSync(localPath, "utf8"), "original");

    fs.writeFileSync(localPath, "edited");
    await native.syncfs(mount, false, assert.ifError);
    assert.equal(contents, "edited");
  });
});
