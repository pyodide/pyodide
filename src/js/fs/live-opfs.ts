import type { PyodideModule } from "../types";

// Keep in sync with src/core/opfs_syscalls.c.
enum Operation {
  Open,
  Stat,
  Readdir,
  Mkdir,
  Remove,
  Rename,
  Truncate,
}

const O_CREAT = 64;
const O_EXCL = 128;
const O_TRUNC = 512;
const O_DIRECTORY = 0o200000;
const AT_FDCWD = -100;
const AT_REMOVEDIR = 512;
const S_IFREG = 0o100000;
const S_IFDIR = 0o040000;
const NAMESPACE_LOCK = "pyodide:live-opfs";

interface SyncAccessHandle {
  close(): void;
  flush(): void;
  getSize(): number;
  read(buffer: ArrayBufferView, options: { at: number }): number;
  write(buffer: ArrayBufferView, options: { at: number }): number;
  truncate(size: number): void;
}

type FileHandle = FileSystemFileHandle & {
  createSyncAccessHandle(): Promise<SyncAccessHandle>;
};

type DirectoryHandle = FileSystemDirectoryHandle & {
  entries(): AsyncIterableIterator<[string, FileSystemHandle]>;
};

type Mount = {
  path: string;
  root: DirectoryHandle;
  node: any;
};

type State = {
  size: number;
  modified: number;
  access?: SyncAccessHandle;
  references: number;
};

/**
 * @private
 */
export function initializeLiveOPFS(module: PyodideModule) {
  const FS = module.FS;
  const MEMFS = FS.filesystems.MEMFS;
  const PATH = module.PATH;
  const errno = () => module.ERRNO_CODES;
  const mounts = new Map<string, Mount>();
  const fileStates = new WeakMap<object, State>();
  const mountedType = {
    mount: (mount: any) => MEMFS.mount(mount),
    syncfs: MEMFS.syncfs,
  };

  function fail(code: string): never {
    throw new FS.ErrnoError(errno()[code]);
  }

  function errnoFor(error: unknown) {
    if (error instanceof FS.ErrnoError) return error.errno;
    if (!(error instanceof DOMException)) throw error;
    const codes: Record<string, string> = {
      NotFoundError: "ENOENT",
      TypeMismatchError: "ENOTDIR",
      InvalidModificationError: "ENOTEMPTY",
      NoModificationAllowedError: "EBUSY",
      QuotaExceededError: "ENOSPC",
      NotAllowedError: "EACCES",
      SecurityError: "EACCES",
      NotSupportedError: "ENOTSUP",
      AbortError: "EINTR",
    };
    return errno()[codes[error.name] ?? "EIO"];
  }

  function state(node: any) {
    return fileStates.get(node)!;
  }

  function fileIO<T>(operation: () => T): T {
    try {
      return operation();
    } catch (error) {
      if (error instanceof DOMException) {
        throw new FS.ErrnoError(errnoFor(error));
      }
      throw error;
    }
  }

  function access(node: any) {
    return state(node).access ?? fail("EBADF");
  }

  const fileOps = {
    getattr(node: any) {
      const attr = MEMFS.node_ops.getattr(node);
      const file = state(node);
      attr.size = fileIO(() => file.access?.getSize()) ?? file.size;
      attr.blocks = Math.ceil(attr.size / attr.blksize);
      attr.mtime = new Date(file.modified);
      return attr;
    },
    setattr(node: any, attr: any) {
      if (attr.size !== undefined) {
        fileIO(() => access(node).truncate(attr.size));
        state(node).modified = Date.now();
        attr = { ...attr };
        delete attr.size;
      }
      MEMFS.node_ops.setattr(node, attr);
    },
  };

  const fileStream = {
    open(stream: any) {
      access(stream.node);
      state(stream.node).references++;
    },
    dup(stream: any) {
      state(stream.node).references++;
    },
    close(stream: any) {
      const file = state(stream.node);
      if (--file.references === 0) closeFile(file);
    },
    llseek(stream: any, offset: number, whence: number) {
      const base =
        whence === 0
          ? 0
          : whence === 1
            ? stream.position
            : fileIO(() => access(stream.node).getSize());
      const position = base + offset;
      if (position < 0) fail("EINVAL");
      return position;
    },
    read(
      stream: any,
      buffer: Uint8Array,
      offset: number,
      length: number,
      at: number,
    ) {
      return fileIO(() =>
        access(stream.node).read(buffer.subarray(offset, offset + length), {
          at,
        }),
      );
    },
    write(
      stream: any,
      buffer: Uint8Array,
      offset: number,
      length: number,
      at: number,
    ) {
      const file = state(stream.node);
      const count = fileIO(() =>
        access(stream.node).write(buffer.subarray(offset, offset + length), {
          at,
        }),
      );
      if (count) file.modified = Date.now();
      return count;
    },
    fsync(stream: any) {
      fileIO(() => access(stream.node).flush());
      return 0;
    },
  };

  const denyMutation = () => fail("ENOTSUP");
  const directoryOps = {
    getattr: MEMFS.node_ops.getattr,
    setattr: MEMFS.node_ops.setattr,
    readdir: MEMFS.node_ops.readdir,
    lookup: MEMFS.node_ops.lookup,
    mknod: denyMutation,
    rename: denyMutation,
    unlink: denyMutation,
    rmdir: denyMutation,
    symlink: denyMutation,
  };

  function closeFile(file: State) {
    const handle = file.access;
    if (!handle) return;
    try {
      file.size = fileIO(() => handle.getSize());
      fileIO(() => handle.flush());
    } finally {
      file.access = undefined;
      handle.close();
    }
  }

  function removeNode(parent: any, name: string) {
    const node = parent.contents[name];
    if (!node) return;
    if (FS.isDir(node.mode)) {
      for (const child of Object.keys(node.contents)) removeNode(node, child);
    }
    delete parent.contents[name];
    (FS as any).destroyNode(node);
  }

  function placeNode(
    parent: any,
    name: string,
    directory: boolean,
    mode = 0o777,
  ) {
    let node = parent.contents[name];
    if (node && FS.isDir(node.mode) !== directory) {
      removeNode(parent, name);
      node = undefined;
    }
    if (node) return node;
    node = MEMFS.createNode(
      parent,
      name,
      (directory ? S_IFDIR : S_IFREG) | mode,
      0,
    );
    if (directory) {
      node.contents = Object.create(null);
      node.node_ops = directoryOps;
    } else {
      fileStates.set(node, { size: 0, modified: 0, references: 0 });
      node.node_ops = fileOps;
      node.stream_ops = fileStream;
    }
    return node;
  }

  function mount(path: string, root: FileSystemDirectoryHandle) {
    const normalized = PATH.normalize(path).replace(/\/$/, "");
    if (!normalized.startsWith("/") || normalized.length < 2) fail("EINVAL");
    const node = FS.mount(mountedType, {}, normalized);
    node.contents = Object.create(null);
    node.node_ops = directoryOps;
    mounts.set(normalized, {
      path: normalized,
      root: root as DirectoryHandle,
      node,
    });
  }

  function pathAt(fd: number, ptr: number) {
    const path = ptr ? module.UTF8ToString(ptr) : "";
    if (ptr && !path) return undefined;
    if (path.startsWith("/")) return PATH.normalize(path);
    const stream =
      fd === AT_FDCWD
        ? undefined
        : (FS.getStream(fd) as unknown as { path: string } | null);
    const base = fd === AT_FDCWD ? FS.cwd() : stream?.path;
    if (!base) return undefined;
    return PATH.normalize(path ? `${base}/${path}` : base);
  }

  function findMount(path: string | undefined) {
    if (!path) return undefined;
    let found: Mount | undefined;
    for (const mount of mounts.values()) {
      if (path !== mount.path && !path.startsWith(`${mount.path}/`)) continue;
      // A mount may be removed using the standard JS filesystem API.
      const options = { follow_mount: false, noent_okay: true };
      const mounted = FS.lookupPath(mount.path, options).node;
      if (!mounted || mounted.mounted?.root !== mount.node) {
        mounts.delete(mount.path);
        continue;
      }
      if (!found || mount.path.length > found.path.length) found = mount;
    }
    return found;
  }

  async function parentAt(mount: Mount, path: string) {
    const segments = path
      .replace(/\/$/, "")
      .slice(mount.path.length + 1)
      .split("/");
    const name = segments.pop()!;
    let handle = mount.root;
    let node = mount.node;
    for (const segment of segments) {
      try {
        handle = (await handle.getDirectoryHandle(segment)) as DirectoryHandle;
      } catch (error) {
        if (error instanceof DOMException && error.name === "NotFoundError") {
          removeNode(node, segment);
        }
        throw error;
      }
      node = placeNode(node, segment, true);
    }
    return { handle, node, name };
  }

  async function lookup(parent: Awaited<ReturnType<typeof parentAt>>) {
    const { handle, node, name } = parent;
    if (!name) return { handle, node };
    let entry: FileSystemHandle;
    try {
      entry = await handle.getFileHandle(name);
    } catch (error) {
      if (!(error instanceof DOMException)) throw error;
      if (error.name === "NotFoundError") {
        removeNode(node, name);
        return undefined;
      }
      if (error.name !== "TypeMismatchError") throw error;
      entry = await handle.getDirectoryHandle(name);
    }
    return {
      handle: entry as DirectoryHandle | FileHandle,
      node: placeNode(node, name, entry.kind === "directory"),
    };
  }

  async function setMetadata(node: any, handle: FileHandle) {
    const file = state(node);
    if (file.access) return;
    const info = await handle.getFile();
    file.size = info.size;
    file.modified = info.lastModified;
  }

  async function execute(
    mount: Mount,
    path: string,
    destination: string | undefined,
    op: Operation,
    flags: number,
    mode: number,
  ) {
    const parent = await parentAt(mount, path);
    const item = await lookup(parent);
    if (op === Operation.Open) {
      if (item && flags & O_CREAT && flags & O_EXCL) fail("EEXIST");
      if (item?.handle.kind === "directory")
        return FS.open(path, flags, mode).fd;
      if (path.endsWith("/")) fail(item ? "ENOTDIR" : "ENOENT");
      if (flags & O_DIRECTORY) fail(item ? "ENOTDIR" : "ENOENT");
      if (!item && !(flags & O_CREAT)) fail("ENOENT");
      const handle =
        item?.handle ??
        (await parent.handle.getFileHandle(parent.name, { create: true }));
      const node = item?.node ?? placeNode(parent.node, parent.name, false);
      const file = state(node);
      file.access ??= await (handle as FileHandle).createSyncAccessHandle();
      try {
        const stream = FS.open(
          node,
          flags & ~(O_CREAT | O_EXCL | (item ? 0 : O_TRUNC)),
          mode,
        );
        if (!item) FS.chmod(node, mode);
        return stream.fd;
      } finally {
        if (!file.references) closeFile(file);
      }
    }
    if (op === Operation.Mkdir) {
      if (item) fail("EEXIST");
      await parent.handle.getDirectoryHandle(parent.name, { create: true });
      placeNode(parent.node, parent.name, true, mode);
      return 0;
    }
    if (!item) fail("ENOENT");
    const directory = item.handle.kind === "directory";
    if (!directory && path.endsWith("/")) fail("ENOTDIR");
    if (op === Operation.Stat) {
      if (!directory) await setMetadata(item.node, item.handle as FileHandle);
      return 0;
    }
    if (op === Operation.Readdir) {
      if (!directory) fail("ENOTDIR");
      const seen = new Set<string>();
      for await (const [name, entry] of (
        item.handle as DirectoryHandle
      ).entries()) {
        seen.add(name);
        placeNode(item.node, name, entry.kind === "directory");
      }
      for (const name of Object.keys(item.node.contents)) {
        if (!seen.has(name)) removeNode(item.node, name);
      }
      return 0;
    }
    if (op === Operation.Truncate) {
      if (directory) fail("EISDIR");
      const size = mode * 0x1_0000_0000 + (flags >>> 0);
      if (size < 0 || !Number.isSafeInteger(size)) fail("EINVAL");
      const file = state(item.node);
      if (file.access) {
        file.access.truncate(size);
      } else {
        const handle = await (
          item.handle as FileHandle
        ).createSyncAccessHandle();
        try {
          handle.truncate(size);
          handle.flush();
          file.size = size;
        } finally {
          handle.close();
        }
      }
      file.modified = Date.now();
      return 0;
    }
    if (!parent.name) fail("EBUSY");
    if (!directory && state(item.node).references) fail("EBUSY");
    if (op === Operation.Remove) {
      if (flags !== 0 && flags !== AT_REMOVEDIR) fail("EINVAL");
      if (directory !== (flags === AT_REMOVEDIR))
        fail(directory ? "EISDIR" : "ENOTDIR");
      await parent.handle.removeEntry(parent.name);
      removeNode(parent.node, parent.name);
      return 0;
    }
    if (op === Operation.Rename) {
      if (!destination || findMount(destination) !== mount) fail("EXDEV");
      if (!directory && destination.endsWith("/")) fail("ENOTDIR");
      if (path === destination) return 0;
      const target = await parentAt(mount, destination);
      if (!target.name) fail("EBUSY");
      const handle = item.handle as FileSystemHandle & {
        move?: (
          parent: FileSystemDirectoryHandle,
          name: string,
        ) => Promise<void>;
      };
      if (!handle.move) fail("ENOTSUP");
      const existing = await lookup(target);
      if (existing && existing.handle.kind !== handle.kind)
        fail(directory ? "ENOTDIR" : "EISDIR");
      if (existing?.handle.kind === "file" && state(existing.node).references)
        fail("EBUSY");
      await handle.move(target.handle, target.name);
      removeNode(parent.node, parent.name);
      removeNode(target.node, target.name);
      return 0;
    }
    fail("ENOTSUP");
  }

  return {
    mount,
    get unsupported() {
      return errno().ENOTSUP;
    },
    select(
      fd: number,
      ptr: number,
      destfd: number,
      dest: number,
      op: Operation,
    ) {
      if (!mounts.size) return false;
      return Boolean(
        findMount(pathAt(fd, ptr)) ||
          (op === Operation.Rename && findMount(pathAt(destfd, dest))),
      );
    },
    async run(
      fd: number,
      ptr: number,
      destfd: number,
      dest: number,
      op: Operation,
      flags: number,
      mode: number,
    ) {
      const path = pathAt(fd, ptr);
      const mount = findMount(path);
      if (!path || !mount) return -errno().EXDEV;
      try {
        const destination = dest ? pathAt(destfd, dest) : undefined;
        const operation = () =>
          execute(mount, path, destination, op, flags, mode);
        if (
          (op === Operation.Open && flags & O_CREAT) ||
          op === Operation.Mkdir ||
          op === Operation.Remove ||
          op === Operation.Rename
        ) {
          // OPFS getFileHandle({ create: true }) also succeeds for an existing
          // file. Serialize lookup and creation across live mounts of the same
          // origin, including mounts at different paths in different workers.
          return await navigator.locks.request(NAMESPACE_LOCK, operation);
        }
        return await operation();
      } catch (error) {
        return -errnoFor(error);
      }
    },
  };
}
