/**
 * Serialize the Emscripten file system so that it can be stored in a memory
 * snapshot and put back when the snapshot is restored.
 *
 * @private
 */

const O_CREAT = 0o100;
const O_EXCL = 0o200;
const O_TRUNC = 0o1000;

type DirEntry = [path: string, mode: number, mtime: number];
type FileEntry = [
  path: string,
  mode: number,
  mtime: number,
  offset: number,
  size: number,
];
type LinkEntry = [path: string, mode: number, mtime: number, target: string];
type StreamEntry = [fd: number, path: string, flags: number, position: number];

/**
 * The JSON-serializable description of the file system. File contents are
 * stored separately, each ``FileEntry`` has an offset into that data.
 * @hidden
 */
export type FSSnapshotIndex = {
  entries: (DirEntry | FileEntry | LinkEntry)[];
  streams: StreamEntry[];
  cwd: string;
};

// These are set up by FS.staticInit() in every instance.
const SKIPPED_DIRECTORIES = ["/dev", "/proc"];

/**
 * Serialize the in-memory file system and the open file descriptors.
 *
 * Directories where another file system is mounted (NODEFS, IDBFS, a native
 * file system, ...) are stored as empty directories. Whoever restores the
 * snapshot has to mount them again.
 *
 * @returns The index and the list of file contents. The offsets in the index
 * assume that the chunks are concatenated in order.
 * @private
 */
export function serializeFS(FS: any): {
  index: FSSnapshotIndex;
  chunks: Uint8Array[];
  size: number;
} {
  const entries: FSSnapshotIndex["entries"] = [];
  const chunks: Uint8Array[] = [];
  let size = 0;
  const root = FS.lookupPath("/").node;

  function walk(dir: any, dirPath: string) {
    for (const [name, node] of Object.entries<any>(dir.contents)) {
      const path = `${dirPath}/${name}`;
      if (SKIPPED_DIRECTORIES.includes(path)) {
        continue;
      }
      if (node.mounted) {
        entries.push([path, node.mode, node.mtime]);
      } else if (FS.isDir(node.mode)) {
        entries.push([path, node.mode, node.mtime]);
        walk(node, path);
      } else if (FS.isFile(node.mode)) {
        const data: Uint8Array = node.contents.subarray(0, node.usedBytes);
        entries.push([path, node.mode, node.mtime, size, data.length]);
        chunks.push(data);
        size += data.length;
      } else if (FS.isLink(node.mode)) {
        entries.push([path, node.mode, node.mtime, node.link]);
      } else {
        throw new Error(`Cannot serialize special file '${path}'`);
      }
    }
  }
  walk(root, "");

  const streams: StreamEntry[] = [];
  for (const stream of FS.streams) {
    // stdin, stdout, and stderr are set up again by initializeStreams().
    if (!stream || stream.fd <= 2) {
      continue;
    }
    const { fd, path, flags, position, node } = stream;
    let reachable = false;
    try {
      reachable = FS.lookupPath(path).node === node;
    } catch (e) {}
    // We can only reopen regular files that still exist in the part of the
    // file system that we serialized.
    if (
      !reachable ||
      node.mount !== root.mount ||
      !FS.isFile(node.mode) ||
      SKIPPED_DIRECTORIES.some((dir) => path.startsWith(dir + "/"))
    ) {
      throw new Error(
        `Cannot serialize open file descriptor ${fd} ('${path}')`,
      );
    }
    streams.push([fd, path, flags, position]);
  }

  return { index: { entries, streams, cwd: FS.cwd() }, chunks, size };
}

/**
 * Put the file system back.
 *
 * @param data The file contents. The files are views into this buffer, so the
 * caller must not use it for anything else afterwards.
 * @private
 */
export function restoreFS(
  FS: any,
  index: FSSnapshotIndex,
  data: Uint8Array,
): void {
  const { entries, streams, cwd } = index;
  for (const entry of entries) {
    const [path, mode] = entry;
    if (FS.isDir(mode)) {
      FS.mkdirTree(path);
    } else if (FS.isLink(mode)) {
      FS.symlink((entry as LinkEntry)[3], path);
    } else {
      const [, , , offset, size] = entry as FileEntry;
      FS.writeFile(path, data.subarray(offset, offset + size), {
        canOwn: true,
      });
    }
  }
  // Creating a file updates the mtime of its directory so we have to fix them
  // in a second pass. The import system uses directory mtimes to invalidate
  // its caches and file mtimes to validate .pyc files.
  for (const [path, mode, mtime] of entries) {
    if (FS.isLink(mode) || FS.lookupPath(path).node.mounted) {
      continue;
    }
    FS.chmod(path, mode);
    FS.utime(path, mtime, mtime);
  }
  for (const [fd, path, flags, position] of streams) {
    const stream = FS.open(path, flags & ~(O_CREAT | O_EXCL | O_TRUNC));
    FS.llseek(stream, position, 0);
    if (stream.fd !== fd) {
      FS.dupStream(stream, fd);
      FS.close(stream);
    }
  }
  FS.chdir(cwd);
}
