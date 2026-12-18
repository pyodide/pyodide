"""tests of the OPFS_WORKER_FS filesystem, which is only available in Web Workers

These tests are kept separate from test_filesystem.py because webworker tests
cannot be mixed with non-webworker tests in Safari.
"""

import pytest

from conftest import only_chrome, package_is_built


@pytest.fixture
def live_opfs_worker(selenium_webworker_standalone):
    selenium = selenium_webworker_standalone
    if selenium.browser == "node" or not selenium.run_js(
        "return typeof WebAssembly.Suspending === 'function' && "
        "typeof navigator?.storage?.getDirectory === 'function';"
    ):
        pytest.skip("requires OPFS and JSPI in a browser worker")
    return selenium


@pytest.mark.requires_dynamic_linking
def test_live_opfs_namespace(live_opfs_worker):
    assert (
        live_opfs_worker.run_webworker(
            """
        import errno
        import os
        from pathlib import Path
        from js import Object, navigator, pyodide

        root = await navigator.storage.getDirectory()
        live = Object.new()
        live.live = True
        await pyodide.mountOPFS('/live', live)
        # A file created outside Pyodide after mount is discoverable by listdir,
        # stat and ordinary Python open().
        create = Object.new()
        create.create = True
        external = await root.getFileHandle('live-external.txt', create)
        writer = await external.createWritable()
        await writer.write('browser')
        await writer.close()
        base = Path('/live')
        assert 'live-external.txt' in os.listdir(base)
        external_path = base / 'live-external.txt'
        assert external_path.stat().st_size == 7
        assert external_path.read_text() == 'browser'

        folder = base / 'live-candidate'
        folder.mkdir()
        path = folder / 'data.txt'
        with path.open('xb') as stream:
            stream.write(b'abcdef')
            copy = os.dup(stream.fileno())
        os.write(copy, b'g')
        os.fsync(copy)
        os.close(copy)
        assert path.stat().st_size == 7
        try:
            path.open('xb')
        except FileExistsError:
            pass
        else:
            raise AssertionError('exclusive open replaced an existing file')
        with path.open('r+b') as stream:
            stream.seek(2)
            stream.write(b'XY')
            stream.truncate(6)
        assert path.read_bytes() == b'abXYef'
        os.truncate(path, 4)

        folder_fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
        try:
            name = 'π-file.txt'
            fd = os.open(name, os.O_CREAT | os.O_WRONLY | os.O_EXCL, 0o600, dir_fd=folder_fd)
            try:
                assert os.write(fd, b'relative') == 8
            finally:
                os.close(fd)
            assert os.stat(name, dir_fd=folder_fd).st_size == 8
            os.unlink(name, dir_fd=folder_fd)
        finally:
            os.close(folder_fd)

        special = folder / '__proto__'
        special.write_bytes(b'valid OPFS name')
        assert special.read_bytes() == b'valid OPFS name'
        special.unlink()

        remote_dir = await root.getDirectoryHandle('live-candidate')
        remote_file = await remote_dir.getFileHandle('data.txt')
        assert await (await remote_file.getFile()).text() == 'abXY'
        for operation in (
            lambda: os.stat(f'{path}/'),
            lambda: os.unlink(f'{path}/'),
            lambda: os.stat(path / 'child'),
            lambda: os.rename(path, f'{folder}/missing/'),
        ):
            try:
                operation()
            except NotADirectoryError:
                pass
            else:
                raise AssertionError('file path was treated as a directory')
        assert path.read_bytes() == b'abXY'
        outside = Path('/tmp/live-opfs-outside.txt')
        outside.write_text('local')
        for source, destination in ((path, Path('/tmp/exported')), (outside, folder / 'imported')):
            try:
                source.rename(destination)
            except OSError as exc:
                assert exc.errno == errno.EXDEV
            else:
                raise AssertionError('rename moved a file across filesystem boundaries')
            assert source.exists()
            assert not destination.exists()
        outside.unlink()

        os.chdir(folder)
        try:
            os.open('', os.O_RDONLY)
        except FileNotFoundError:
            pass
        else:
            raise AssertionError('empty path opened the current directory')
        finally:
            os.chdir('/')

        try:
            folder.rmdir()
        except OSError as exc:
            assert exc.errno == errno.ENOTEMPTY
        else:
            raise AssertionError('rmdir removed a populated directory')

        target = folder / 'renamed.txt'
        try:
            path.rename(target)
        except OSError as exc:
            assert exc.errno == errno.ENOTSUP
            assert not target.exists()
            assert path.read_bytes() == b'abXY'
            path.unlink()
        else:
            assert not path.exists()
            assert target.read_bytes() == b'abXY'
            target.unlink()
        folder.rmdir()
        external_path.unlink()
        assert 'live-external.txt' not in os.listdir(base)
        'ok'
        """
        )
        == "ok"
    )


@pytest.mark.requires_dynamic_linking
def test_live_opfs_conflicts_and_reopen(live_opfs_worker):
    assert (
        live_opfs_worker.run_webworker(
            """
        import errno
        import os
        from pathlib import Path
        from js import Function, Object, navigator, pyodide

        opts = Object.new()
        opts.live = True
        await pyodide.mountOPFS('/live', opts)
        base = Path('/live')
        path = base / 'live-contention.txt'
        path.write_text('original')
        root = await navigator.storage.getDirectory()
        file = await root.getFileHandle(path.name)
        lock = await file.createSyncAccessHandle()
        try:
            try:
                path.write_text('discarded')
            except OSError as exc:
                assert exc.errno in (errno.EBUSY, errno.EIO)
            else:
                raise AssertionError('another handle already owns the file')
            assert (base / 'live-independent.txt').write_text('independent') == 11
        finally:
            lock.close()
        assert path.read_text() == 'original'
        inject = Function('''
          const proto = FileSystemSyncAccessHandle.prototype;
          const original = proto.write;
          proto.write = () => { throw new DOMException('injected', 'QuotaExceededError'); };
          return () => { proto.write = original; };
        ''')
        restore = inject()
        try:
            with path.open('r+b', buffering=0) as stream:
                try:
                    stream.write(b'x')
                except OSError as exc:
                    assert exc.errno == errno.ENOSPC
                else:
                    raise AssertionError('injected write failure was ignored')
        finally:
            restore()
        assert path.read_text() == 'original'
        with path.open('r') as stream:
            try:
                path.unlink()
            except OSError as exc:
                assert exc.errno == errno.EBUSY
            else:
                raise AssertionError('unlink invalidated a live descriptor')
            assert stream.read() == 'original'
        os.chdir(base)
        with open(path.name, 'a') as stream:
            stream.write(' after close')
        assert path.read_text() == 'original after close'
        os.chdir('/')
        pyodide.FS.unmount('/live')
        assert not path.exists()
        await pyodide.mountOPFS('/live', opts)
        assert path.read_text() == 'original after close'
        path.unlink()
        (base / 'live-independent.txt').unlink()
        'ok'
        """
        )
        == "ok"
    )


@pytest.mark.requires_dynamic_linking
def test_live_opfs_lazy_handles_and_large_file(live_opfs_worker):
    result = live_opfs_worker.run_webworker(
        """
        import os
        from pathlib import Path
        from js import Object, navigator, pyodide

        options = Object.new()
        options.create = True
        root = await navigator.storage.getDirectory()
        other_file = await root.getFileHandle('live-locked.bin', options)
        locked = await other_file.createSyncAccessHandle()
        try:
            options.live = True
            await pyodide.mountOPFS('/live', options)
            base = Path('/live')
            assert 'live-locked.bin' in os.listdir(base)
            large = base / 'live-sparse.bin'
            size = 64 * 1024 * 1024
            initial_heap = pyodide._module.HEAPU8.length
            with large.open('xb') as stream:
                stream.seek(size - 1)
                stream.write(b'Z')
            assert large.stat().st_size == size
            with large.open('rb') as stream:
                assert stream.seek(-2, os.SEEK_END) == size - 2
                assert stream.read() == b'\\x00Z'
            assert pyodide._module.HEAPU8.length - initial_heap < size // 2
            large.unlink()
        finally:
            locked.close()
            await root.removeEntry('live-locked.bin')
        'ok'
        """
    )
    assert result == "ok"


@pytest.mark.requires_dynamic_linking
def test_live_opfs_native_wheels(live_opfs_worker):
    if not package_is_built("numpy"):
        pytest.skip("NumPy wheel unavailable")
    assert (
        live_opfs_worker.run_webworker(
            """
        import sqlite3
        from pathlib import Path
        from js import Object, pyodide

        await pyodide.loadPackage('numpy')
        import numpy as np

        opts = Object.new()
        opts.live = True
        await pyodide.mountOPFS('/live', opts)
        base = Path('/live')
        raw = base / 'live-array.bin'
        data = np.arange(32, dtype=np.int32)
        data.tofile(raw)
        assert raw.stat().st_size == 128
        np.testing.assert_array_equal(np.fromfile(raw, dtype=np.int32), data)

        database = base / 'live-records.sqlite3'
        connection = sqlite3.connect(database)
        with connection:
            connection.execute('create table records (name text)')
            connection.execute("insert into records values ('saved')")
        connection.close()
        connection = sqlite3.connect(database)
        assert connection.execute('select name from records').fetchone() == ('saved',)
        connection.close()
        raw.unlink()
        database.unlink()
        'ok'
        """
        )
        == "ok"
    )


@pytest.mark.requires_dynamic_linking
def test_live_opfs_rejects_missing_jspi(live_opfs_worker):
    assert (
        live_opfs_worker.run_js(
            """
        const source = `
            self.onmessage = async ({ data }) => {
                try {
                    for (const key of ['Suspending', 'promising', 'Function']) {
                        delete WebAssembly[key];
                    }
                    const { loadPyodide } = await import(data);
                    const pyodide = await loadPyodide();
                    let rejected = false;
                    try {
                        await pyodide.mountOPFS('/unsupported', { live: true });
                    } catch (error) {
                        rejected = error.message === 'Live OPFS requires JSPI';
                    }
                    self.postMessage(rejected && pyodide.runPython('6 * 7') === 42);
                } catch (error) {
                    self.postMessage(String(error));
                }
            };
        `;
        const url = URL.createObjectURL(new Blob([source], { type: 'text/javascript' }));
        const worker = new Worker(url, { type: 'module' });
        try {
            return await new Promise((resolve, reject) => {
                worker.onmessage = ({ data }) => data === true ? resolve(data) : reject(data);
                worker.onerror = ({ message }) => reject(message);
                worker.postMessage(new URL('pyodide.mjs', location.href).href);
            });
        } finally {
            worker.terminate();
            URL.revokeObjectURL(url);
        }
        """
        )
        is True
    )


@pytest.mark.requires_dynamic_linking
def test_live_opfs_parallel_workers(live_opfs_worker):
    assert (
        live_opfs_worker.run_js(
            """
        const source = `
            let startup;
            self.onmessage = async ({ data, ports: [port] }) => {
                try {
                    startup ??= (async () => {
                        const { loadPyodide } = await import(data.loader);
                        const pyodide = await loadPyodide();
                        await pyodide.mountOPFS('/live', { live: true });
                        if (data.alias) await pyodide.mountOPFS('/alias', { live: true });
                        return pyodide;
                    })();
                    const pyodide = await startup;
                    const value = data.synchronous
                        ? pyodide.runPython(data.code)
                        : await pyodide.runPythonAsync(data.code);
                    port.postMessage({ value });
                } catch (error) {
                    port.postMessage({ error: String(error) });
                }
            };
        `;
        const url = URL.createObjectURL(new Blob([source], { type: 'text/javascript' }));
        const first = new Worker(url, { type: 'module' });
        const second = new Worker(url, { type: 'module' });
        const loader = new URL('pyodide.mjs', location.href).href;
        const run = (worker, code, synchronous = false) => new Promise((resolve, reject) => {
            const channel = new MessageChannel();
            channel.port1.onmessage = ({ data }) => {
                channel.port1.close();
                if (data.error) reject(data.error);
                else resolve(data.value);
            };
            worker.postMessage(
                { loader, code, synchronous, alias: worker === second },
                [channel.port2],
            );
        });
        try {
            await Promise.all([run(second, 'None'), run(first, `
import errno
from pathlib import Path
assert Path('/tmp').is_dir()
try:
    Path('/live').stat()
except OSError as exc:
    assert exc.errno == errno.ENOTSUP
else:
    raise AssertionError('live OPFS accepted a synchronous syscall without JSPI')
`, true)]);
            const create = (path) => `
try:
    with open('${path}/parallel-create.txt', 'x') as stream:
        stream.write('${path}')
except FileExistsError:
    result = 'exists'
else:
    result = '${path}'
result
            `;
            let attempts;
            // Queue both workers before either can look up the filename.
            await navigator.locks.request('pyodide:live-opfs', async () => {
                attempts = Promise.all([
                    run(first, create('/live')),
                    run(second, create('/alias')),
                ]);
                for (let retry = 0; retry < 100; retry++) {
                    const { pending } = await navigator.locks.query();
                    if (pending.filter(lock => lock.name === 'pyodide:live-opfs').length === 2) return;
                    await new Promise(resolve => setTimeout(resolve, 20));
                }
                throw new Error('Both workers must queue for the same namespace lock');
            });
            const results = await attempts;
            const winner = results.find(result => result !== 'exists');
            if (results.filter(result => result === 'exists').length !== 1) return false;
            const contents = await run(first, `
from pathlib import Path
path = Path('/live/parallel-create.txt')
contents = path.read_text()
path.unlink()
contents
            `);
            if (contents !== winner) return false;

            const [shared, independent] = await Promise.all([
                run(first, `
import os
held = open('/live/parallel-shared.txt', 'w')
held.write('protected')
held.flush()
os.fsync(held.fileno())
'held'
                `),
                run(second, `
from pathlib import Path
Path('/live/parallel-independent.txt').write_text('other')
                `),
            ]);
            if (shared !== 'held' || independent !== 5) return false;
            const blocked = await run(second, `
import errno
try:
    Path('/live/parallel-shared.txt').write_text('overwritten')
except OSError as exc:
    assert exc.errno in (errno.EBUSY, errno.EIO)
else:
    raise AssertionError('the first worker still holds the access handle')
'blocked'
            `);
            if (blocked !== 'blocked') return false;
            first.terminate();
            return await run(second, `
import asyncio
path = Path('/live/parallel-shared.txt')
for _ in range(50):
    try:
        assert path.read_text() == 'protected'
        break
    except OSError as exc:
        if exc.errno not in (errno.EBUSY, errno.EIO):
            raise
        await asyncio.sleep(0.05)
else:
    raise AssertionError('worker termination did not release the access handle')
path.unlink()
Path('/live/parallel-independent.txt').unlink()
True
            `);
        } finally {
            first.terminate();
            second.terminate();
            URL.revokeObjectURL(url);
        }
        """
        )
        is True
    )


@pytest.mark.requires_dynamic_linking
@only_chrome
def test_opfs_basic(request, selenium_webworker_standalone):
    # OPFS is only accessible in dedicated Web Worker contexts so we use
    # selenium_webworker_standalone. FileSystemSyncAccessHandle is only
    # available in workers.

    if request.config.option.runner == "playwright":
        pytest.xfail("Playwright doesn't support file system access APIs")

    selenium = selenium_webworker_standalone

    # SetUp: create test files in OPFS from the main thread.
    # OPFS is origin-scoped so the worker will see these files.
    selenium.run_js(
        """
        const root = await navigator.storage.getDirectory();
        const testDir = await root.getDirectoryHandle('opfs_test', {create: true });
        const fileHandle = await testDir.getFileHandle('test_read', {create: true});
        const writable = await fileHandle.createWritable();
        await writable.write("hello_read");
        await writable.close();
        """
    )

    # Mount OPFS in the worker and read the file
    result = selenium.run_webworker(
        """
        from js import pyodide
        await pyodide.mountOPFS("/mnt/opfs")

        import os
        import pathlib

        # Read
        assert "opfs_test" in os.listdir("/mnt/opfs"), str(os.listdir("/mnt/opfs"))
        assert "test_read" in os.listdir("/mnt/opfs/opfs_test")

        content = pathlib.Path("/mnt/opfs/opfs_test/test_read").read_text()
        assert content == "hello_read", content

        # Size check
        size = os.path.getsize("/mnt/opfs/opfs_test/test_read")
        assert size == len("hello_read"), size

        "ok"
        """
    )

    assert result == "ok"

    # Verify from main thread: file should still exist in OPFS
    entries = selenium.run_js(
        """
        const root = await navigator.storage.getDirectory();
        const testDir = await root.getDirectoryHandle('opfs_test');
        const result = {};
        for await (const [key, value] of testDir.entries()) {
            result[key] = value;
        }
        return result;
        """
    )
    assert "test_read" in entries


@pytest.mark.requires_dynamic_linking
@only_chrome
def test_opfs_readdir(request, selenium_webworker_standalone):
    if request.config.option.runner == "playwright":
        pytest.xfail("Playwright doesn't support file system access APIs")

    selenium = selenium_webworker_standalone

    # Setup: create nested directory structure in OPFS
    # /opfs_readdir_test/
    #   ├── a.txt
    #   ├── b.txt
    #   └── nested/
    #       └── c.txt
    selenium.run_js(
        """
        const root = await navigator.storage.getDirectory();
        const testDir = await root.getDirectoryHandle('opfs_readdir_test', {create: true});

        for (const name of ['a.txt', 'b.txt']) {
            const fileHandle = await testDir.getFileHandle(name, {create: true});
            const writable = await fileHandle.createWritable();
            await writable.write(`content of ${name}`);
            await writable.close();
        }

        const nestedDir = await testDir.getDirectoryHandle('nested', {create: true});
        const nestedFileHandle = await nestedDir.getFileHandle('c.txt', {create: true});
        const nestedWritable = await nestedFileHandle.createWritable();
        await nestedWritable.write("content of c.txt");
        await nestedWritable.close();
        """
    )

    result = selenium.run_webworker(
        """
        from js import pyodide
        await pyodide.mountOPFS("/mnt/opfs")

        import os

        # readdir - top level
        top = sorted(os.listdir("/mnt/opfs/opfs_readdir_test"))
        assert top == ["a.txt", "b.txt", "nested"], top

        # readdir - nested
        nested = sorted(os.listdir("/mnt/opfs/opfs_readdir_test/nested"))
        assert nested == ["c.txt"], nested

        # os.walk
        walked = []
        for dirpath, dirnames, filenames in os.walk("/mnt/opfs/opfs_readdir_test"):
            walked.append((dirpath, sorted(dirnames), sorted(filenames)))

        # os.path.isfile / isdir
        assert os.path.isfile("/mnt/opfs/opfs_readdir_test/a.txt")
        assert os.path.isfile("/mnt/opfs/opfs_readdir_test/b.txt")
        assert os.path.isfile("/mnt/opfs/opfs_readdir_test/nested/c.txt")
        assert not os.path.isfile("/mnt/opfs/opfs_readdir_test/nested")
        assert os.path.isdir("/mnt/opfs/opfs_readdir_test/nested")
        assert os.path.isdir("/mnt/opfs/opfs_readdir_test")
        assert not os.path.isdir("/mnt/opfs/opfs_readdir_test/a.txt")

        # Non-existent paths
        assert not os.path.exists("/mnt/opfs/opfs_readdir_test/nonexistent.txt")

        "ok"
        """
    )
    assert result == "ok"


@pytest.mark.requires_dynamic_linking
@only_chrome
def test_opfs_write(request, selenium_webworker_standalone):
    if request.config.option.runner == "playwright":
        pytest.xfail("Playwright doesn't support file system access APIs")

    selenium = selenium_webworker_standalone

    # Setup: create files in OPFS from the main thread. Sync handles are only
    # pre-created for files that exist at mount time (see src/js/fs/opfs.ts),
    # so every file written below must already exist in OPFS.
    selenium.run_js(
        """
        const root = await navigator.storage.getDirectory();
        const testDir = await root.getDirectoryHandle('opfs_write_test', {create: true});
        const files = {
            'overwrite.txt': 'original content',
            'append.txt': 'hello',
            'truncate.txt': '0123456789',
            'seek_write.bin': '0123456789',
        };
        for (const [name, content] of Object.entries(files)) {
            const fileHandle = await testDir.getFileHandle(name, {create: true});
            const writable = await fileHandle.createWritable();
            await writable.write(content);
            await writable.close();
        }
        """
    )

    result = selenium.run_webworker(
        """
        from js import pyodide
        await pyodide.mountOPFS("/mnt/opfs")

        import os
        from pathlib import Path

        base = Path("/mnt/opfs/opfs_write_test")

        # Overwrite: opening with "w" truncates the existing contents
        p = base / "overwrite.txt"
        p.write_text("new")
        assert p.read_text() == "new", p.read_text()
        assert os.path.getsize(p) == len("new"), os.path.getsize(p)

        # Append
        p = base / "append.txt"
        with open(p, "a") as f:
            f.write(" world")
        assert p.read_text() == "hello world", p.read_text()
        assert os.path.getsize(p) == len("hello world"), os.path.getsize(p)

        # Truncate by path and by file descriptor
        p = base / "truncate.txt"
        os.truncate(p, 4)
        assert p.read_text() == "0123", p.read_text()
        with open(p, "r+") as f:
            f.truncate(2)
        assert p.read_text() == "01", p.read_text()
        assert os.path.getsize(p) == 2, os.path.getsize(p)

        # Write in place at an offset without changing the rest of the file
        p = base / "seek_write.bin"
        with open(p, "r+b") as f:
            f.seek(4)
            f.write(b"XY")
        assert p.read_bytes() == b"0123XY6789", p.read_bytes()
        assert os.path.getsize(p) == 10, os.path.getsize(p)

        "ok"
        """
    )
    assert result == "ok"


@pytest.mark.requires_dynamic_linking
@only_chrome
def test_opfs_large_file(request, selenium_webworker_standalone):
    # Verify that reading a large file from OPFS does not consume
    # memory proportional to the file size, unlike MEMFS-based approaches.
    # This is the key property that OPFS_WORKER_FS is designed to provide.

    if request.config.option.runner == "playwright":
        pytest.xfail("Playwright doesn't support file system access APIs")

    selenium = selenium_webworker_standalone

    # Setup: create a 10MB file in OPFS with a known pattern
    selenium.run_js(
        """
        const root = await navigator.storage.getDirectory();
        const testDir = await root.getDirectoryHandle('opfs_large_file_test', {create: true});
        const fileHandle = await testDir.getFileHandle('large_file.bin', {create: true});
        const writable = await fileHandle.createWritable();

        const chunk = new Uint8Array(1024 * 1024); // 1MB chunk
        for (let i = 0; i < chunk.length; i++) {
            chunk[i] = i % 256; // Fill with a known pattern
        }
        for (let i = 0; i < 10; i++) {
            await writable.write(chunk);
        }
        await writable.close();
        """
    )

    result = selenium.run_webworker(
        """
        from js import pyodide

        # Measure WASM heap size before mounting OPFS
        initial_heap_size = pyodide._module.HEAPU8.length

        await pyodide.mountOPFS("/mnt/opfs")

        import os
        FILE_SIZE = 10 * 1024 * 1024  # 10MB
        path = "/mnt/opfs/opfs_large_file_test/large_file.bin"

        # Verify file size is reported correctly (from OPFS, not MEMFS buffer)
        size = os.path.getsize(path)
        assert size == FILE_SIZE, f"Expected file size {FILE_SIZE}, got {size}"

        # Random access - read a small chunk from the middle of the file.
        # Should succeed without loading the whole file into memory.
        with open(path, "rb") as f:
            f.seek(5 * 1024 * 1024)  # Seek to the middle of the file
            chunk = f.read(1024)  # Read 1KB
            assert len(chunk) == 1024, f"Expected to read 1024 bytes, got {len(chunk)}"
            # Verify pattern: byte at position N should be (N % 256)
            for i in range(len(chunk)):
                expected_byte = ((5 * 1024 * 1024) + i) % 256
                assert chunk[i] == expected_byte, (
                    f"Byte {i} mismatch: expected {expected_byte}, got {chunk[i]}"
                )

        # Measure WASM heap size after reading from OPFS
        final_heap_size = pyodide._module.HEAPU8.length
        growth = final_heap_size - initial_heap_size

        # A MEMFS-based implementation would grow by the full file size.
        # With direct OPFS I/O via FileSystemSyncAccessHandle, file contents
        # never enter WASM memory, so growth should be bounded by:
        #   - WASM memory page granularity (64 KiB)
        #   - Python/runtime incidental allocations
        #   - The 1024-byte read buffer
        # 512 KiB gives headroom for these while still detecting regressions
        # where file data leaks into MEMFS (which would be ~10 MB here).
        assert growth < 512 * 1024, (
            f"Memory grew by {growth} bytes for a {FILE_SIZE} byte file; "
            f"expected << {FILE_SIZE}. A MEMFS-based implementation would "
            f"have grown by ~{FILE_SIZE} bytes."
        )

        from pyodide.ffi import to_js
        from js import Object
        to_js({"size": size, "growth": growth}, dict_converter=Object.fromEntries)
        """
    )
    assert result["size"] == 10 * 1024 * 1024
