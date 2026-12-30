import json
import re
import shutil
from pathlib import Path

import pytest
from pytest_pyodide import run_in_pyodide

from conftest import DIST_PATH, only_node


def get_micropip_wheel() -> Path:
    return list(DIST_PATH.glob("micropip*.whl"))[0]


def get_dummy_nonpure_wheel() -> Path:
    return list(DIST_PATH.glob("test_dummy_nonpure-*.whl"))[0]


@pytest.mark.skip_refcount_check
def test_load_from_url(selenium_standalone_refresh, httpserver):
    selenium = selenium_standalone_refresh

    micropip_path = get_micropip_wheel()
    micropip_data = micropip_path.read_bytes()
    httpserver.expect_oneshot_request(f"/{micropip_path.name}").respond_with_data(
        micropip_data,
        content_type="application/zip",
        headers={"Access-Control-Allow-Origin": "*"},
        status=200,
    )

    selenium.load_package(f"{httpserver.url_for(f'/{micropip_path.name}')}")

    assert "Loading micropip" in selenium.logs
    assert "Loaded micropip" in selenium.logs

    selenium.run(
        """
        import micropip
        """
    )


def test_load_relative_url(selenium_standalone_noload, httpserver, tmp_path):
    """
    Calling load_package with a relative URL should load the package relative to the base URL of the page.
    """
    selenium = selenium_standalone_noload
    micropip_wheel = get_micropip_wheel()

    dummy_html = f"""
<html>
<body>
<script src="{selenium.base_url}/pyodide.js"></script>
</body>
</html>
    """

    if selenium.browser != "node":
        httpserver.expect_oneshot_request("/test_temp.html").respond_with_data(
            dummy_html,
            content_type="text/html",
            headers={"Access-Control-Allow-Origin": "*"},
            status=200,
        )

        httpserver.expect_oneshot_request(f"/{micropip_wheel.name}").respond_with_data(
            micropip_wheel.read_bytes(),
            content_type="application/zip",
            headers={"Access-Control-Allow-Origin": "*"},
            status=200,
        )

        url = httpserver.url_for("/test_temp.html")
        selenium.goto(url)
    else:
        shutil.copy(micropip_wheel, tmp_path / micropip_wheel.name)

    selenium.load_pyodide()
    selenium.initialize_pyodide()
    selenium.save_state()
    selenium.restore_state()
    if selenium.browser == "node":
        selenium.run_js(f"process.chdir('{tmp_path.resolve()}')")

    selenium.load_package(micropip_wheel.name)
    selenium.run(
        "import micropip; from pyodide_js import loadedPackages; print(loadedPackages.micropip)"
    )


def test_list_loaded_urls(selenium_standalone_refresh):
    selenium = selenium_standalone_refresh

    selenium.load_package("micropip")
    assert "micropip" in selenium.run_js("return Object.keys(pyodide.loadedPackages)")
    assert (
        selenium.run_js("return pyodide.loadedPackages['micropip']")
        == "default channel"
    )


def test_uri_mismatch(selenium_standalone_refresh):
    selenium_standalone_refresh.load_package("micropip")
    with pytest.raises(
        RuntimeError, match="URI mismatch, attempting to load package micropip"
    ):
        selenium_standalone_refresh.load_package(
            "http://some_url/micropip-3.0.6-py3-none-any.whl"
        )


def test_invalid_package_name(selenium):
    with pytest.raises(
        RuntimeError,
        match=r"'wrong name\+\$' is not a valid package name or URL",
    ):
        selenium.load_package("wrong name+$")
    with pytest.raises(
        RuntimeError,
        match="'tcp://some_url' is not a valid package name or URL",
    ):
        selenium.load_package("tcp://some_url")


def test_load_package_return(selenium_standalone_refresh):
    selenium = selenium_standalone_refresh
    package = selenium.run_js("return await pyodide.loadPackage('micropip')")

    assert package[0]["name"] == "micropip"
    assert package[0]["packageType"] == "package"


def test_load_package_return_from_url(
    selenium_standalone_refresh,
):
    selenium = selenium_standalone_refresh
    micropip_wheel_name = get_micropip_wheel().name
    package = selenium.run_js(
        f"return await pyodide.loadPackage('{selenium.base_url}/{micropip_wheel_name}')"
    )

    assert package[0]["name"] == "micropip"
    assert package[0]["packageType"] == "package"
    assert package[0]["fileName"] == micropip_wheel_name


@pytest.mark.skip_refcount_check
@pytest.mark.parametrize(
    "packages", [["micropip", "pytest"], ["pluggy", "pytest"]], ids="-".join
)
def test_load_packages_multiple(selenium_standalone_refresh, packages):
    selenium = selenium_standalone_refresh
    selenium.load_package(packages)
    selenium.run(f"import {packages[0]}")
    selenium.run(f"import {packages[1]}")
    # The log must show that each package is loaded exactly once,
    # including when one package is a dependency of the other
    # ('pytest' and 'pluggy')
    cnt: dict[str, int] = {}
    for log in selenium.logs.splitlines():
        if log.startswith("Loaded"):
            for package in packages:
                if package in log:
                    cnt[package] = cnt.get(package, 0) + 1

    for package in packages:
        assert cnt.get(package, 0) == 1, (
            f"Package {package} was loaded {cnt.get(package, 0)} times"
        )


@pytest.mark.skip_refcount_check
@pytest.mark.parametrize(
    "packages", [["micropip", "pytest"], ["pluggy", "pytest"]], ids="-".join
)
def test_load_packages_sequential(selenium_standalone_refresh, packages):
    selenium = selenium_standalone_refresh
    promises = ",".join(f'pyodide.loadPackage("{x}")' for x in packages)
    selenium.run_js(f"return await Promise.all([{promises}])")
    selenium.run(f"import {packages[0]}")
    selenium.run(f"import {packages[1]}")
    # The log must show that each package is loaded exactly once,
    # including when one package is a dependency of the other
    # ('pytest' and 'pluggy')
    cnt: dict[str, int] = {}
    for log in selenium.logs.splitlines():
        if log.startswith("Loaded"):
            for package in packages:
                if package in log:
                    cnt[package] = cnt.get(package, 0) + 1

    for package in packages:
        assert cnt.get(package, 0) == 1, (
            f"Package {package} was loaded {cnt.get(package, 0)} times"
        )


@pytest.mark.skip_refcount_check
def test_load_handle_failure(selenium_standalone_refresh):
    selenium = selenium_standalone_refresh
    selenium.load_package("micropip")
    selenium.run("import micropip")
    with pytest.raises(RuntimeError, match="No known package with name 'micropip2'"):
        selenium.load_package("micropip2")
    assert "Loaded micropip" in selenium.logs


@pytest.mark.skip_refcount_check
def test_load_failure_retry(selenium_standalone_refresh):
    """Check that loadPackage rejects and a failed package can be retried."""
    selenium = selenium_standalone_refresh
    result = selenium.run_js(
        """
        const packageData = pyodide._api.lockfile_packages["iniconfig"];
        const originalFileName = packageData.file_name;
        packageData.file_name = "/nonexistent/iniconfig.whl";
        try {
            await pyodide.loadPackage(["iniconfig", "micropip"]);
        } catch (error) {
            return [
                error.name,
                error.message,
                error.errors.length,
                error.errors[0].message,
                "iniconfig" in pyodide.loadedPackages,
                "micropip" in pyodide.loadedPackages,
            ];
        } finally {
            packageData.file_name = originalFileName;
        }
        throw new Error("loadPackage unexpectedly resolved");
        """
    )

    error_name, message, cause_count, cause_message, failed, loaded = result
    assert error_name == "AggregateError"
    assert message.startswith("Failed to load iniconfig:")
    assert cause_count == 1
    assert cause_message in message
    assert not failed
    assert loaded

    selenium.load_package("iniconfig")
    selenium.run("import iniconfig")
    assert selenium.run_js('return "iniconfig" in pyodide.loadedPackages;')


def test_load_twice(selenium_standalone_refresh):
    selenium_standalone_refresh.load_package("micropip")
    selenium_standalone_refresh.load_package("micropip")
    assert "No new packages to load" in selenium_standalone_refresh.logs


def test_load_twice_different_source(selenium_standalone_refresh):
    with pytest.raises(
        RuntimeError,
        match="Loading same package micropip from https://bar/micropip-2021.3-py3-none-any.whl and https://foo/micropip-2021.3-py3-none-any.whl",
    ):
        selenium_standalone_refresh.load_package(
            [
                "https://foo/micropip-2021.3-py3-none-any.whl",
                "https://bar/micropip-2021.3-py3-none-any.whl",
            ]
        )


def test_load_twice_same_source(selenium_standalone_refresh):
    # The fake URL can't be fetched, so loading fails; we only check that no
    # "same package" conflict is reported for identical sources.
    with pytest.raises(RuntimeError) as excinfo:
        selenium_standalone_refresh.load_package(
            [
                "https://foo/micropip-2021.3-py3-none-any.whl",
                "https://foo/micropip-2021.3-py3-none-any.whl",
            ]
        )
    assert "Loading same package micropip" not in str(excinfo.value)


def test_js_load_package_from_python(selenium_standalone_refresh):
    selenium = selenium_standalone_refresh
    to_load = ["micropip"]
    selenium.run_js(
        f"""
        await pyodide.runPythonAsync(`
            from pyodide_js import loadPackage
            await loadPackage({to_load!r})
            del loadPackage
        `);
        """
    )
    assert f"Loaded {to_load[0]}" in selenium.logs
    assert selenium.run_js("return Object.keys(pyodide.loadedPackages)") == to_load


@pytest.mark.parametrize(
    "pkg",
    ["test-dummy-unNormalized", "test-dummy-unnormalized", "test-dummy_unNormalized"],
)
def test_load_package_mixed_case(selenium_standalone_refresh, pkg):
    selenium_standalone_refresh.run_js(
        f"""
        await pyodide.loadPackage("{pkg}");
        pyodide.runPython(`
            import dummy_unnormalized
        `)
        """
    )


@pytest.mark.skip_refcount_check
@pytest.mark.parametrize(
    "pkg",
    ["test-dummy-unNormalized", "test-dummy-unnormalized", "test-dummy_unNormalized"],
)
def test_install_mixed_case_micropip(selenium_standalone_refresh, pkg):
    selenium_standalone_refresh.run_js(
        f"""
        await pyodide.loadPackage("micropip");
        await pyodide.runPythonAsync(`
            import micropip
            await micropip.install("{pkg}")
            import dummy_unnormalized
        `);
        """
    )


@pytest.mark.requires_dynamic_linking
def test_unvendoring(selenium_standalone_refresh):
    selenium = selenium_standalone_refresh
    selenium.run_js(
        """
        await pyodide.loadPackage("test-dummy-unvendoring");
        pyodide.runPython(`
            import dummy_unvendoring
            from pathlib import Path
            test_path = Path(dummy_unvendoring.__file__).parent / "test_dummy_unvendoring.py"
            assert not test_path.exists()
        `);
        """
    )

    selenium.run_js(
        """
        await pyodide.loadPackage("test-dummy-unvendoring-tests");
        pyodide.runPython(`
            assert test_path.exists()
        `);
        """
    )

    assert selenium.run_js(
        """
        return pyodide._api.lockfile_packages['test-dummy-unvendoring'].unvendored_tests;
        """
    )


def test_install_archive(selenium):
    test_dir = Path(__file__).parent
    # TODO: first argument actually works as a path due to implementation,
    # maybe it can be proposed to typeshed?
    shutil.make_archive(
        str(test_dir / "test_pkg"), "gztar", root_dir=test_dir, base_dir="test_pkg"
    )
    build_test_pkg = DIST_PATH / "test_pkg.tar.gz"
    if not build_test_pkg.exists():
        build_test_pkg.symlink_to((test_dir / "test_pkg.tar.gz").absolute())
    try:
        for fmt_name in ["gztar", "tar.gz", "tgz", ".tar.gz", ".tgz"]:
            selenium.run_js(
                f"""
                let resp = await fetch("test_pkg.tar.gz");
                let buf = await resp.arrayBuffer();
                pyodide.unpackArchive(buf, {fmt_name!r});
                """
            )
            selenium.run_js(
                """
                let test_pkg = pyodide.pyimport("test_pkg");
                let some_module = pyodide.pyimport("test_pkg.some_module");
                try {
                    assert(() => test_pkg.test1(5) === 26);
                    assert(() => some_module.test1(5) === 26);
                    assert(() => some_module.test2(5) === 24);
                } finally {
                    test_pkg.destroy();
                    some_module.destroy();
                    pyodide.runPython(`
                        import shutil
                        shutil.rmtree("test_pkg")
                    `)
                }
                """
            )
    finally:
        (DIST_PATH / "test_pkg.tar.gz").unlink(missing_ok=True)
        (test_dir / "test_pkg.tar.gz").unlink(missing_ok=True)


@pytest.mark.requires_dynamic_linking
def test_load_bad_so_file(selenium_standalone_refresh):
    selenium = selenium_standalone_refresh
    # If we load a bad so file, it will raise with a message
    with pytest.raises(
        selenium.JavascriptException, match="Failed to load dynamic library /a.so"
    ):
        selenium.run_js(
            """
            pyodide.FS.writeFile("/a.so", new Uint8Array(4))
            await pyodide._api.loadDynlib("/a.so");
            """
        )


@pytest.mark.requires_dynamic_linking
def test_import_bad_so_file(selenium_standalone_refresh):
    selenium = selenium_standalone_refresh
    # A shared library compiled on demand is only rejected once the import
    # machinery dlopen()s it, so the linker error surfaces as an ImportError
    # rather than through loadPackage. A plain `.so` is one of the extension
    # suffixes CPython recognizes, which avoids hardcoding the platform tag.
    selenium.run_js(
        """
        pyodide.FS.writeFile(
            pyodide._api.sitepackages + "/bad_ext.so", new Uint8Array(4),
        );
        """
    )

    @run_in_pyodide
    def _run(selenium):
        import pytest

        with pytest.raises(ImportError, match="bad_ext"):
            import bad_ext  # noqa: F401

    _run(selenium)


def _install_dummy_nonpure_js(request_url: str, wheel_name: str) -> str:
    return f"""
        const resp = await fetch("{request_url}");
        const data = new Uint8Array(await resp.arrayBuffer());
        await pyodide._api.install(
            data, "{wheel_name}", pyodide._api.sitepackages,
        );
        const isCompiled = () => Object.keys(
            pyodide._module.LDSO.loadedLibsByName,
        ).some((name) => name.includes("dummy_nonpure"));
        const beforeImport = isCompiled();
        pyodide.runPython("import dummy_nonpure");
        return [beforeImport, isCompiled()];
    """


@pytest.fixture
def dummy_nonpure_url(httpserver):
    wheel = get_dummy_nonpure_wheel()
    httpserver.expect_oneshot_request("/" + wheel.name).respond_with_data(
        wheel.read_bytes(),
        content_type="application/zip",
        headers={"Access-Control-Allow-Origin": "*"},
        status=200,
    )
    return httpserver.url_for("/" + wheel.name), wheel.name


@pytest.mark.requires_dynamic_linking
def test_shared_library_loading_on_demand(
    selenium_standalone_refresh, dummy_nonpure_url
):
    selenium = selenium_standalone_refresh
    request_url, wheel_name = dummy_nonpure_url

    before_import, after_import = selenium.run_js(
        _install_dummy_nonpure_js(request_url, wheel_name)
    )

    assert not before_import, "small shared library should not be compiled at install"
    assert after_import, "importing should compile the shared library"


@pytest.mark.requires_dynamic_linking
def test_shared_library_loading_eager(selenium_standalone_noload, dummy_nonpure_url):
    selenium = selenium_standalone_noload
    request_url, wheel_name = dummy_nonpure_url

    selenium.run_js(
        """pyodide = await loadPyodide({sharedLibraryPreloadThreshold: 0});"""
    )
    before_import, after_import = selenium.run_js(
        _install_dummy_nonpure_js(request_url, wheel_name)
    )

    assert before_import, "eager loading should compile the shared library at install"
    assert after_import


@pytest.mark.requires_dynamic_linking
def test_load_dlerror(selenium_standalone_refresh):
    selenium = selenium_standalone_refresh
    so_file_with_link_error = (
        Path(__file__).parent / "test_data" / "dlerror_test" / "main_func.so"
    )
    data = so_file_with_link_error.read_bytes()
    selenium.run(
        f"""
        import pathlib
        pathlib.Path("/a.so").write_bytes({data!r})
        """
    )
    with pytest.raises(
        selenium.JavascriptException,
        match='Failed to find dynamic library "libside.so"',
    ):
        selenium.run_js(
            """
            await pyodide._api.loadDynlib("/a.so");
            """
        )


def test_should_load_dynlib():
    import sysconfig

    from pyodide._package_loader import should_load_dynlib

    ext_suffix = sysconfig.get_config_var("EXT_SUFFIX")
    assert ext_suffix
    should_load = [
        "a.so",
        "a.so.1.2.3",
        "a/b.so",
        "b/b.so",
        "a/b/c/d.so",
        "a/b/c/d.abi3.so",
        "x.abi3.so",
        "a.b.c.so",
        "a-weird-name.stuff-with-dashes.so",
        f"x.{ext_suffix}",
    ]
    should_not_load = [
        "a",
        "a.py",
        "a.txt",
        "a/b.txt",
        "a/b.py",
        "b/a.py",
        "q.cpython-38-x86_64-linux-gnu.so",
        "q.cpython-38-x86_64-linux-gnu.so",
        "q" + ext_suffix.replace("cpython", "pypy"),
        "q.cpython-32mu.so",
        "x.so.a.b.c",
    ]
    for file in should_load:
        assert should_load_dynlib(file)
    for file in should_not_load:
        assert not should_load_dynlib(file)


def test_get_dynlibs():
    import tarfile
    from tempfile import NamedTemporaryFile
    from zipfile import ZipFile

    from pyodide._package_loader import get_dynlibs

    files = [
        "a",
        "a.so",
        "a.py",
        "a.txt",
        "a/b.so",
        "a/b.txt",
        "a/b.py",
        "b/a.py",
        "b/b.so",
        "a/b/c/d.so",
    ]
    so_files = sorted("/p/" + f for f in files if f.endswith(".so"))
    with NamedTemporaryFile(suffix=".bz") as t:
        x = tarfile.open(mode="x:bz2", fileobj=t)
        for file in files:
            x.addfile(tarfile.TarInfo(file))
        x.close()
        t.flush()
        assert sorted(get_dynlibs(t, ".bz", Path("/p"))) == so_files
    with NamedTemporaryFile(suffix=".zip") as t:
        x2 = ZipFile(t, mode="w")
        for file in files:
            x2.writestr(file, "")
        x2.close()
        t.flush()
        assert sorted(get_dynlibs(t, ".zip", Path("/p"))) == so_files


def test_find_wheel_metadata_dir():
    from tempfile import NamedTemporaryFile
    from zipfile import ZipFile

    from pyodide._package_loader import find_wheel_metadata_dir

    with NamedTemporaryFile(suffix=".whl") as t:
        z = ZipFile(t, mode="w")
        z.writestr("a.dist-info/METADATA", "")
        z.writestr("b.some-info/METADATA", "")

        z.close()
        t.flush()

        assert find_wheel_metadata_dir(z, ".dist-info") == "a.dist-info"
        assert find_wheel_metadata_dir(z, ".some-info") == "b.some-info"
        assert find_wheel_metadata_dir(z, ".not-exist") is None


def test_wheel_dist_info_dir():
    from tempfile import NamedTemporaryFile
    from zipfile import ZipFile

    from pyodide._package_loader import UnsupportedWheel, wheel_dist_info_dir

    with NamedTemporaryFile(suffix=".whl") as t:
        z = ZipFile(t, mode="w")
        z.writestr("b.some-info/METADATA", "")

        z.close()
        t.flush()

        with pytest.raises(
            UnsupportedWheel, match=".dist-info directory not found in wheel"
        ):
            wheel_dist_info_dir(z, "pkg-name")

    with NamedTemporaryFile(suffix=".whl") as t:
        z = ZipFile(t, mode="w")
        z.writestr("pkg_name.dist-info/METADATA", "")
        z.writestr("b.some-info/METADATA", "")

        z.close()
        t.flush()

        assert wheel_dist_info_dir(z, "pkg_name") == "pkg_name.dist-info"
        assert wheel_dist_info_dir(z, "pkg-name") == "pkg_name.dist-info"

        with pytest.raises(UnsupportedWheel, match="does not start with 'not-package'"):
            wheel_dist_info_dir(z, "not-package")


def test_wheel_data_file_dir():
    from tempfile import NamedTemporaryFile
    from zipfile import ZipFile

    from pyodide._package_loader import wheel_data_file_dir

    with NamedTemporaryFile(suffix=".whl") as t:
        z = ZipFile(t, mode="w")
        z.writestr("anythingelse", "")

        z.close()
        t.flush()

        assert wheel_data_file_dir(z, "pkg_name") is None

    with NamedTemporaryFile(suffix=".whl") as t:
        z = ZipFile(t, mode="w")
        z.writestr("pkg_name.data/etc/hostname", "")
        z.writestr("pkg_name.data/etc/hosts", "")

        z.close()
        t.flush()

        assert wheel_data_file_dir(z, "pkg_name") == "pkg_name.data"
        assert wheel_data_file_dir(z, "pkg-name") == "pkg_name.data"

        assert wheel_data_file_dir(z, "not-package") is None


class DummyDistribution:
    def __init__(
        self,
        name: str,
        source: str | None = None,
        direct_url: dict[str, str] | None = None,
        installer: str | None = None,
        version: str = "0.0.1",
    ):
        self.name = name
        self.version = version
        direct_url_json = json.dumps(direct_url) if direct_url else None
        self._files: dict[str, str | None] = {
            "PYODIDE_SOURCE": source,
            "direct_url.json": direct_url_json,
            "INSTALLER": installer,
        }

    @property
    def dist_info_name(self):
        # https://packaging.python.org/en/latest/specifications/name-normalization/#normalization
        normalized_name = re.sub(r"[-_.]+", "-", self.name).lower()
        return f"{normalized_name}-{self.version}.dist-info"

    def write(self, base_dir: Path) -> None:
        dist_info_dir = base_dir / self.dist_info_name
        dist_info_dir.mkdir(exist_ok=True)
        for key, value in self._files.items():
            if value is not None:
                (dist_info_dir / key).write_text(value)
        with (dist_info_dir / "METADATA").open("w") as f:
            # fmt: off
            f.write(
                "Metadata-Version: 2.1\n"
                f"Name: {self.name}\n"
                f"Version: {self.version}\n"
            )
            # fmt: on

    def __repr__(self):
        return self.name


result_dist_pairs = [
    ("default channel", DummyDistribution("A", source="pyodide")),
    (
        "default channel",
        DummyDistribution(
            "B",
            source="pyodide",
            direct_url={"url": "http://some.pkg.src/a/b/c.whl"},
            installer="pip",
        ),
    ),
    (
        "http://some.pkg.src/a/b/c.whl",
        DummyDistribution("C", source="http://some.pkg.src/a/b/c.whl"),
    ),
    (
        "http://some.pkg.src/a/b/c.whl",
        DummyDistribution(
            "D",
            source="http://some.pkg.src/a/b/c.whl",
            direct_url={"url": "http://a.b.c/x/y/z.whl"},
            installer="pip",
        ),
    ),
    (
        "http://a.b.c/x/y/z.whl",
        DummyDistribution(
            "E", direct_url={"url": "http://a.b.c/x/y/z.whl"}, installer="pip"
        ),
    ),
    ("pip (index unknown)", DummyDistribution("F", installer="pip")),
    ("other (index unknown)", DummyDistribution("G", installer="other")),
    ("Unknown", DummyDistribution("H-H")),
]


@pytest.mark.parametrize("result,dist", result_dist_pairs)
def test_get_dist_source(result, dist, tmp_path):
    from pyodide._package_loader import get_dist_source

    dist.write(tmp_path)

    assert (dist.name, result) == get_dist_source(tmp_path / dist.dist_info_name)


def test_init_loaded_packages(monkeypatch, tmp_path):
    from pyodide import _package_loader

    class loadedPackagesCls:
        pass

    loadedPackages = loadedPackagesCls()
    monkeypatch.setattr(_package_loader, "SITE_PACKAGES", tmp_path)
    monkeypatch.setattr(_package_loader, "loadedPackages", loadedPackages)
    dists = [dist for [_, dist] in result_dist_pairs]
    for dist in dists:
        dist.write(tmp_path)
    _package_loader.init_loaded_packages()

    for [result, dist] in result_dist_pairs:
        assert hasattr(loadedPackages, dist.name)
        assert getattr(loadedPackages, dist.name) == result


@pytest.mark.xfail_browsers(
    node="Absolute URLs in the lock file file_name are resolved as local paths in node"
)
@pytest.mark.skip_refcount_check
@pytest.mark.skip_pyproxy_check
@pytest.mark.requires_dynamic_linking
def test_custom_lockfile(selenium_standalone_noload):
    selenium = selenium_standalone_noload
    lock = selenium.run_js(
        """
        let pyodide = await loadPyodide({packages: ["micropip"]});
        await pyodide.loadPackage("micropip")
        return pyodide.runPythonAsync(`
            import micropip
            await micropip.install("hypothesis==6.47.3")
            micropip.freeze()
        `);
        """
    )
    custom_lockfile = DIST_PATH / "custom_lockfile.json"
    custom_lockfile.write_text(lock)

    try:
        assert (
            selenium.run_js(
                """
                let pyodide = await loadPyodide({lockFileURL: "custom_lockfile.json", packages: ["hypothesis"] });
                return pyodide.runPython("import hypothesis; hypothesis.__version__")
                """
            )
            == "6.47.3"
        )
    finally:
        custom_lockfile.unlink()


@pytest.mark.xfail_browsers(node="No localStorage in node")
@pytest.mark.skip_refcount_check
@pytest.mark.skip_pyproxy_check
@pytest.mark.requires_dynamic_linking
def test_custom_lockfile_from_indexedDB(selenium_standalone_noload):
    selenium = selenium_standalone_noload
    lock = selenium.run_js(
        """
        let pyodide = await loadPyodide({packages: ["micropip"]});
        await pyodide.loadPackage("micropip")
        return pyodide.runPython(`
            import micropip
            micropip.freeze()
        `);
        """
    )

    selenium.run_js(
        f"""
        localStorage.setItem("pyodide-lock.json", {json.dumps(lock)});
        """
    )

    selenium.run_js(
        """
        lockfile = localStorage.getItem("pyodide-lock.json");
        lockfileURL = URL.createObjectURL(new Blob([lockfile], {type: "application/json"}));

        let pyodide2 = await loadPyodide({
            lockFileURL: lockfileURL,
            packages: ["micropip"],
        });

        await pyodide2.runPython(`import micropip`)
        """
    )


def test_custom_lockfile_different_dir(
    selenium_standalone_noload, tmp_path, httpserver
):
    selenium = selenium_standalone_noload

    orig_lockfile = DIST_PATH / "pyodide-lock.json"
    custom_lockfile_name = "custom-lockfile.json"

    test_file_name = "dummy_pkg-0.1.0-py3-none-any.whl"
    test_file_path = Path(__file__).parent / "wheels" / test_file_name

    lockfile_content = json.loads(orig_lockfile.read_text())
    lockfile_content["packages"] = {
        "dummy-pkg": {
            "name": "dummy_pkg",
            "version": "0.1.0",
            "unvendor_tests": False,
            "sha256": "22fc6330153be71220aea157ab135c53c7d34ff1a6d1d1a4705c95eef1a6f262",
            "depends": [],
            "file_name": test_file_name,
            "install_dir": "site",
            "package_type": "package",
            "imports": [],
        }
    }

    custom_lockfile_content = json.dumps(lockfile_content)
    test_file_data = test_file_path.read_bytes()

    # Setup httpserver to serve lockfile and wheel file
    httpserver.expect_oneshot_request(f"/{custom_lockfile_name}").respond_with_data(
        custom_lockfile_content.encode(),
        content_type="application/json",
        headers={"Access-Control-Allow-Origin": "*"},
        status=200,
    )
    httpserver.expect_oneshot_request(f"/{test_file_name}").respond_with_data(
        test_file_data,
        content_type="application/zip",
        headers={"Access-Control-Allow-Origin": "*"},
        status=200,
    )

    if selenium.browser == "node":
        lockfile_url = f"{(tmp_path / custom_lockfile_name).resolve()}"
        # For node, we still need to write the file locally
        (tmp_path / custom_lockfile_name).write_text(custom_lockfile_content)
        shutil.copy(test_file_path, tmp_path / test_file_name)
    else:
        lockfile_url = httpserver.url_for(f"/{custom_lockfile_name}")

    selenium.run_js(
        f"""
        let pyodide = await loadPyodide({{lockFileURL: {lockfile_url!r} }});
        await pyodide.loadPackage("dummy_pkg", {{ checkIntegrity: false }});
        return pyodide.runPython("import dummy_pkg")
        """
    )


def test_lock_file_contents_error(selenium_standalone_noload):
    selenium = selenium_standalone_noload
    message = "Error: Can't pass both lockFileContents and lockFileURL"
    with pytest.raises(selenium.JavascriptException, match=message):
        selenium.run_js(
            """
            await loadPyodide({
                lockFileContents: "x",
                lockFileURL: "y"
            });
            """
        )


@pytest.mark.xfail_browsers(node="Node reads the lockfile from the file system")
def test_lock_file_request_failed(selenium_standalone_noload, httpserver):
    # An error page must not be parsed as the lockfile: loadPyodide rejects
    # naming the file and the status, as loadBinaryFile does.
    selenium = selenium_standalone_noload
    httpserver.expect_oneshot_request("/pyodide-lock.json").respond_with_data(
        "Service Unavailable",
        headers={"Access-Control-Allow-Origin": "*"},
        status=503,
    )
    lockfile_url = httpserver.url_for("/pyodide-lock.json")
    message = re.escape(f"Failed to load '{lockfile_url}': request failed (503).")
    with pytest.raises(selenium.JavascriptException, match=message):
        selenium.run_js(f"await loadPyodide({{lockFileURL: {lockfile_url!r}}});")


@pytest.mark.xfail_browsers(node="Node reads the lockfile from the file system")
def test_lock_file_not_json(selenium_standalone_noload, httpserver):
    # A page served in the lock file's place (by a misconfigured host or a
    # proxy) is not parsed into a bare SyntaxError: loadPyodide rejects
    # naming the file.
    selenium = selenium_standalone_noload
    httpserver.expect_oneshot_request("/pyodide-lock.json").respond_with_data(
        "<!doctype html><title>Not the lock file</title>",
        content_type="text/html",
        headers={"Access-Control-Allow-Origin": "*"},
        status=200,
    )
    lockfile_url = httpserver.url_for("/pyodide-lock.json")
    message = re.escape(f"Failed to load '{lockfile_url}': not valid JSON.")
    with pytest.raises(selenium.JavascriptException, match=message):
        selenium.run_js(f"await loadPyodide({{lockFileURL: {lockfile_url!r}}});")


def test_lock_file_contents_relative_file_name(selenium_standalone_noload, tmp_path):
    selenium = selenium_standalone_noload
    orig_lockfile = DIST_PATH / "pyodide-lock.json"
    test_file_name = "dummy_pkg-0.1.0-py3-none-any.whl"
    lockfile_content = json.loads(orig_lockfile.read_text())
    lockfile_content["packages"] = {
        "dummy-pkg": {
            "name": "dummy_pkg",
            "version": "0.1.0",
            "unvendor_tests": False,
            "sha256": "22fc6330153be71220aea157ab135c53c7d34ff1a6d1d1a4705c95eef1a6f262",
            "depends": [],
            "file_name": test_file_name,
            "install_dir": "site",
            "package_type": "package",
            "imports": [],
        }
    }
    message = 'Lock file file_name for package "dummy_pkg" is relative path "dummy_pkg-0.1.0-py3-none-any.whl" but no packageBaseUrl provided'
    content = json.dumps(lockfile_content)
    with pytest.raises(
        selenium.JavascriptException,
        match="AggregateError: Failed to load dummy_pkg",
    ):
        selenium.run_js(
            """
            const py = await loadPyodide({
                lockFileContents: %s,
            });
            await py.loadPackage("dummy_pkg");
            """
            % content
        )
    assert message in selenium.logs


def test_lockfilecontents_package_base_url(
    selenium_standalone_noload, tmp_path, httpserver
):
    selenium = selenium_standalone_noload
    orig_lockfile = DIST_PATH / "pyodide-lock.json"
    test_file_name = "dummy_pkg-0.1.0-py3-none-any.whl"
    test_file_path = Path(__file__).parent / "wheels" / test_file_name

    lockfile_content = json.loads(orig_lockfile.read_text())
    lockfile_content["packages"] = {
        "dummy-pkg": {
            "name": "dummy_pkg",
            "version": "0.1.0",
            "unvendor_tests": False,
            "sha256": "22fc6330153be71220aea157ab135c53c7d34ff1a6d1d1a4705c95eef1a6f262",
            "depends": [],
            "file_name": test_file_name,
            "install_dir": "site",
            "package_type": "package",
            "imports": [],
        }
    }
    lockfile_content_json = json.dumps(lockfile_content)
    test_file_data = test_file_path.read_bytes()

    # Setup httpserver to serve the wheel file
    httpserver.expect_oneshot_request(f"/{test_file_name}").respond_with_data(
        test_file_data,
        content_type="application/zip",
        headers={"Access-Control-Allow-Origin": "*"},
        status=200,
    )

    if selenium.browser == "node":
        base_url = str(tmp_path)
        # For node, we still need to copy the file locally
        shutil.copy(test_file_path, tmp_path / test_file_name)
    else:
        base_url = f"http://{httpserver.host}:{httpserver.port}"

    selenium.run_js(
        f"""
        let pyodide = await loadPyodide({{lockFileContents: {lockfile_content_json!r}, packageBaseUrl: {base_url!r} }});
        await pyodide.loadPackage("dummy_pkg", {{ checkIntegrity: false }});
        return pyodide.runPython("import dummy_pkg")
        """
    )


@only_node
@pytest.mark.parametrize("status", [200, 404])
def test_lockfile_absolute_url_node(
    selenium_standalone_noload, tmp_path, httpserver, status
):
    selenium = selenium_standalone_noload
    cache = tmp_path / "cache"
    wheel = get_micropip_wheel()
    path = f"/wheels/{wheel.name}"
    httpserver.expect_oneshot_request(path).respond_with_data(
        wheel.read_bytes() if status == 200 else b"", status=status
    )
    lock = json.loads((DIST_PATH / "pyodide-lock.json").read_text())
    lock["packages"]["micropip"]["file_name"] = httpserver.url_for(path)

    # A failed absolute URL must not be retried against the package mirror.
    script = f"""
        const py = await loadPyodide({{
            lockFileContents: {json.dumps(lock)!r},
            packageCacheDir: {str(cache)!r},
            packageBaseUrl: {httpserver.url_for("/mirror/")!r},
        }});
        await py.loadPackage("micropip");
        py.runPython("import micropip");
    """
    if status == 200:
        selenium.run_js(script)
    else:
        with pytest.raises(
            selenium.JavascriptException, match="Failed to load micropip"
        ):
            selenium.run_js(script)
    assert [request.path for request, _ in httpserver.log] == [path]
    assert not cache.exists()


def test_lockfilecontents_absolute_file_name(
    selenium_standalone_noload, tmp_path, httpserver
):
    selenium = selenium_standalone_noload
    orig_lockfile = DIST_PATH / "pyodide-lock.json"
    test_file_name = "dummy_pkg-0.1.0-py3-none-any.whl"
    test_file_path = Path(__file__).parent / "wheels" / test_file_name

    dummy_pkg = {
        "name": "dummy_pkg",
        "version": "0.1.0",
        "unvendor_tests": False,
        "sha256": "22fc6330153be71220aea157ab135c53c7d34ff1a6d1d1a4705c95eef1a6f262",
        "depends": [],
        "install_dir": "site",
        "package_type": "package",
        "imports": [],
    }

    test_file_data = test_file_path.read_bytes()

    # Setup httpserver to serve the wheel file
    httpserver.expect_oneshot_request(f"/{test_file_name}").respond_with_data(
        test_file_data,
        content_type="application/zip",
        headers={"Access-Control-Allow-Origin": "*"},
        status=200,
    )

    if selenium.browser == "node":
        base_url = str(tmp_path / test_file_name)
        # For node, we still need to copy the file locally
        shutil.copy(test_file_path, tmp_path / test_file_name)
    else:
        base_url = httpserver.url_for(f"/{test_file_name}")

    dummy_pkg["file_name"] = base_url

    lockfile_content = json.loads(orig_lockfile.read_text())
    lockfile_content["packages"] = {"dummy-pkg": dummy_pkg}
    lockfile_content_json = json.dumps(lockfile_content)

    selenium.run_js(
        f"""
        let pyodide = await loadPyodide({{lockFileContents: {lockfile_content_json!r} }});
        await pyodide.loadPackage("dummy_pkg", {{ checkIntegrity: false }});
        return pyodide.runPython("import dummy_pkg")
        """
    )


@pytest.mark.parametrize(
    "load_name, normalized_name, real_name",
    [
        (
            "test-dummy-unNormalized",
            "test-dummy-unnormalized",
            "test-dummy-unNormalized",
        ),
        (
            "test-dummy_unnormalized",
            "test-dummy-unnormalized",
            "test-dummy-unNormalized",
        ),
    ],
)
@pytest.mark.requires_dynamic_linking  # only required for fpcast-test
def test_normalized_name(
    selenium_standalone_refresh, load_name, normalized_name, real_name
):
    selenium = selenium_standalone_refresh

    selenium.run_js(
        f"""
        const msgs = [];
        await pyodide.loadPackage(
            "{load_name}",
            {{
                messageCallback: (msg) => msgs.push(msg),
            }}
        )

        const loaded = Object.keys(pyodide.loadedPackages);
        assert(() => loaded.includes("{real_name}"));

        const loadStartMsgs = msgs.filter((msg) => msg.startsWith("Loading"));
        const loadEndMsgs = msgs.filter((msg) => msg.startsWith("Loaded"));

        assert(() => loadStartMsgs.some((msg) => msg.includes("{real_name}")));
        assert(() => loadEndMsgs.some((msg) => msg.includes("{real_name}")));
        """
    )


def test_data_files_support(selenium_standalone_refresh, httpserver):
    selenium = selenium_standalone_refresh

    test_file_name = "dummy_pkg-0.1.0-py3-none-any.whl"
    test_file_path = Path(__file__).parent / "wheels" / test_file_name
    test_file_data = test_file_path.read_bytes()

    httpserver.expect_oneshot_request("/" + test_file_name).respond_with_data(
        test_file_data,
        content_type="application/zip",
        headers={"Access-Control-Allow-Origin": "*"},
        status=200,
    )
    request_url = httpserver.url_for("/" + test_file_name)

    selenium.run_js(
        f"""
        await pyodide.loadPackage("{request_url}");
        """
    )

    @run_in_pyodide
    def _run(selenium):
        import sys
        from pathlib import Path

        import dummy_pkg

        assert dummy_pkg

        assert (Path(sys.prefix) / "share" / "datafile").is_file(), "datafile not found"
        assert (Path(sys.prefix) / "etc" / "datafile2").is_file(), "datafile2 not found"

    _run(selenium)


def test_install_api(selenium_standalone_refresh, httpserver):
    selenium = selenium_standalone_refresh

    test_file_name = "dummy_pkg-0.1.0-py3-none-any.whl"
    test_file_path = Path(__file__).parent / "wheels" / test_file_name
    test_file_data = test_file_path.read_bytes()
    install_dir = "/random_install_dir"

    httpserver.expect_oneshot_request("/" + test_file_name).respond_with_data(
        test_file_data,
        content_type="application/zip",
        headers={"Access-Control-Allow-Origin": "*"},
        status=200,
    )
    request_url = httpserver.url_for("/" + test_file_name)

    selenium.run_js(
        f"""
        wheelData = await fetch("{request_url}");
        wheelDataArr = new Uint8Array(await wheelData.arrayBuffer());
        await pyodide._api.install(
          wheelDataArr,
          "{test_file_name}",
          "{install_dir}",
          new Map([["INSTALLER", "pytest"]])
        );
        """
    )

    @run_in_pyodide
    def _run(selenium, pkg_dir):
        import pathlib

        d = pathlib.Path(pkg_dir)
        assert d.is_dir(), f"Directory {d} not found"
        assert (d / "dummy_pkg-0.1.0.dist-info").is_dir(), (
            "dist-info directory not found"
        )
        assert (d / "dummy_pkg-0.1.0.dist-info" / "INSTALLER").is_file(), (
            "INSTALLER file not found"
        )
        assert (d / "dummy_pkg").is_dir(), "package directory not found"

    _run(selenium, install_dir)


def test_load_package_stream(selenium_standalone_refresh, httpserver):
    selenium = selenium_standalone_refresh

    test_file_name = "dummy_pkg-0.1.0-py3-none-any.whl"
    test_file_path = Path(__file__).parent / "wheels" / test_file_name
    test_file_data = test_file_path.read_bytes()

    httpserver.expect_oneshot_request("/" + test_file_name).respond_with_data(
        test_file_data,
        content_type="application/zip",
        headers={"Access-Control-Allow-Origin": "*"},
        status=200,
    )

    url = httpserver.url_for("/" + test_file_name)

    selenium.run_js(
        """
        const logs = [];
        const stdout = (msg) => { logs.push(msg); };
        pyodide.setStdout({ batched: stdout });
        await pyodide.loadPackage("%s");
        assert(() => logs.length > 0);
        assert(() => logs[0].startsWith("Loading dummy_pkg"));
        assert(() => logs[1].startsWith("Loaded dummy_pkg"));
    """
        % url
    )


@pytest.mark.skip_refcount_check
def test_load_package_stream_and_callback(selenium_standalone_refresh, httpserver):
    # messageCallback and errorCallback should still take precedence over stdout stream
    selenium = selenium_standalone_refresh

    micropip_path = get_micropip_wheel()

    httpserver.expect_oneshot_request("/" + micropip_path.name).respond_with_data(
        micropip_path.read_bytes(),
        content_type="application/zip",
        headers={"Access-Control-Allow-Origin": "*"},
        status=200,
    )

    url = httpserver.url_for("/" + micropip_path.name)

    selenium.run_js(
        """
        const logs = [];
        const stdout = (msg) => { logs.push(msg); };
        pyodide.setStdout({ batched: stdout });
        await pyodide.loadPackage(["micropip", "%s"], { messageCallback: (msg) => logs.push(msg), errorCallback: (err) => logs.push(err) });
        console.log(logs);
        assert(() => logs.length > 0);
        assert(() => logs[0].startsWith("Loading same package micropip from"));
        assert(() => logs[1].startsWith("Loading micropip"));
        assert(() => logs[2].startsWith("Loaded micropip"));
    """
        % url
    )


@pytest.mark.skip_refcount_check
def test_load_package_concurrent_callbacks(selenium_standalone_refresh):
    selenium = selenium_standalone_refresh
    selenium.run_js(
        """
        const cb1 = [];
        const cb2 = [];
        await Promise.all([
            pyodide.loadPackage("micropip", { messageCallback: (m) => cb1.push(m) }),
            pyodide.loadPackage("iniconfig", { messageCallback: (m) => cb2.push(m) }),
        ]);

        assert(() => cb1.length > 0);
        assert(() => cb2.length > 0);
        assert(() => cb1.some((m) => m.includes("Loading micropip")));
        assert(() => cb1.some((m) => m.includes("Loaded micropip")));
        assert(() => !cb1.some((m) => m.includes("iniconfig")));
        assert(() => cb2.some((m) => m.includes("Loading iniconfig")));
        assert(() => cb2.some((m) => m.includes("Loaded iniconfig")));
        assert(() => !cb2.some((m) => m.includes("micropip")));

        const count1 = cb1.length;
        const count2 = cb2.length;
        await pyodide.loadPackage("pluggy");
        assert(() => cb1.length === count1);
        assert(() => cb2.length === count2);
        """
    )


@pytest.mark.skip_refcount_check
def test_micropip_list_pyodide_package(selenium_standalone_refresh):
    selenium = selenium_standalone_refresh
    selenium.load_package("micropip")
    selenium.run_js(
        """
        await pyodide.runPythonAsync(`
            import micropip
            await micropip.install(
                "test-dummy"
            );
        `);
        """
    )
    selenium.run_js(
        """
        await pyodide.runPythonAsync(`
            import micropip
            pkgs = micropip.list()
            assert "test-dummy" in pkgs
            assert pkgs["test-dummy"].source.lower() == "pyodide"
        `);
        """
    )


@pytest.mark.skip_refcount_check
def test_micropip_list_loaded_from_js(selenium_standalone_refresh):
    selenium = selenium_standalone_refresh
    selenium.load_package("micropip")
    selenium.run_js(
        """
        await pyodide.loadPackage("test-dummy");
        await pyodide.runPythonAsync(`
            import micropip
            pkgs = micropip.list()
            assert "test-dummy" in pkgs
            assert pkgs["test-dummy"].source.lower() == "pyodide"
        `);
        """
    )


@pytest.mark.skip_refcount_check
def test_micropip_install_non_normalized_package(selenium_standalone_refresh):
    selenium = selenium_standalone_refresh
    selenium.load_package("micropip")
    selenium.run_async(
        """
        import micropip
        await micropip.install("test-dummy-unNormalized")
        import dummy_unnormalized
        """
    )


@only_node
def test_package_cache_dir(selenium_standalone_noload, tmp_path):
    selenium = selenium_standalone_noload
    package_cache_dir = tmp_path / "package_cache"
    package_cache_dir.mkdir()

    # copy one package in the distribution to the package cache dir
    dummy_wheel = DIST_PATH / "test_dummy-1.0.0-py2.py3-none-any.whl"
    shutil.copy(
        dummy_wheel,
        package_cache_dir / dummy_wheel.name,
    )

    selenium.run_js(
        f"""
        pyodide = await loadPyodide({{"packageCacheDir": "{package_cache_dir}"}});
        """
    )

    selenium.run_js(
        """
        await pyodide.loadPackage("test-dummy");
        return pyodide.runPython("import dummy");
        """
    )

    assert "Loaded test-dummy" in selenium.logs
    # should not fallback to the cdn as the wheel is already in the package cache dir
    assert "caching the wheel" not in selenium.logs


@only_node
def test_micropip_freeze_with_package_cache_dir(selenium_standalone_noload, tmp_path):
    selenium = selenium_standalone_noload
    package_cache_dir = tmp_path / "package_cache"
    package_cache_dir.mkdir()

    micropip_path = get_micropip_wheel()
    shutil.copy(
        micropip_path,
        package_cache_dir / micropip_path.name,
    )

    selenium.run_js(
        f"""
        pyodide = await loadPyodide({{"packageCacheDir": "{package_cache_dir}"}});
        """
    )

    freezed_lockfile = selenium.run_js(
        """
        await pyodide.loadPackage("micropip");
        return pyodide.runPython("import micropip; micropip.freeze()");
        """
    )

    assert "Loaded micropip" in selenium.logs
    # should not fallback to the cdn as the wheel is already in the package cache dir
    assert "caching the wheel" not in selenium.logs

    lockfile_content = json.loads(freezed_lockfile)
    assert lockfile_content["packages"]["micropip"]["file_name"] == str(
        package_cache_dir / micropip_path.name
    )


@only_node
def test_package_manager_urls_node(selenium_standalone_noload, tmp_path):
    selenium = selenium_standalone_noload

    def with_slash(path: str | Path) -> str:
        return str(path).rstrip("/") + "/"

    version = selenium.run_js(
        """
        pyodide = await loadPyodide();
        return pyodide._api.version;
        """
    )
    jsdelivr_url = f"https://cdn.jsdelivr.net/pyodide/v{version}/full/"

    # no option
    selenium.run_js(
        f"""
        pyodide = await loadPyodide();
        assert(() => pyodide._api.packageManager.cdnURL === `{jsdelivr_url}`);
        assert(() => pyodide._api.packageManager.installBaseUrl === '{with_slash(DIST_PATH)}');
        """
    )

    # with packageCacheDir
    selenium.run_js(
        f"""
        pyodide = await loadPyodide({{"packageCacheDir": "{tmp_path}"}});
        assert(() => pyodide._api.packageManager.cdnURL === `{jsdelivr_url}`);
        assert(() => pyodide._api.packageManager.installBaseUrl === '{with_slash(tmp_path)}');
        """
    )

    # with lockfileURL
    lockfile_url = with_slash(tmp_path) + "pyodide-lock.json"
    shutil.copy(DIST_PATH / "pyodide-lock.json", lockfile_url)
    selenium.run_js(
        f"""
        pyodide = await loadPyodide({{"lockFileURL": "{lockfile_url}"}});
        assert(() => pyodide._api.packageManager.cdnURL === `{jsdelivr_url}`);
        assert(() => pyodide._api.packageManager.installBaseUrl === '{with_slash(tmp_path)}');
        """
    )

    # with lockfileContents
    lockfile_contents = (DIST_PATH / "pyodide-lock.json").read_text()
    selenium.run_js(
        f"""
        pyodide = await loadPyodide({{"lockFileContents": '{lockfile_contents}'}});
        assert(() => pyodide._api.packageManager.cdnURL === `{jsdelivr_url}`);
        assert(() => pyodide._api.packageManager.installBaseUrl === undefined);
        """
    )

    # with lockfileContents and packageBaseUrl
    # cdn url should be replaced to the packageBaseUrl if packageBaseUrl is provided
    lockfile_contents = (DIST_PATH / "pyodide-lock.json").read_text()
    selenium.run_js(
        f"""
        pyodide = await loadPyodide({{"lockFileContents": '{lockfile_contents}', "packageBaseUrl": "{tmp_path}"}});
        assert(() => pyodide._api.packageManager.cdnURL === `{with_slash(tmp_path)}`);
        assert(() => pyodide._api.packageManager.installBaseUrl === '{with_slash(tmp_path)}');
        """
    )

    # with lockfileURL and packageCacheDir
    package_cache_dir = tmp_path / "package_cache"
    package_cache_dir.mkdir()
    selenium.run_js(
        f"""
        pyodide = await loadPyodide({{"lockFileURL": "{lockfile_url}", "packageCacheDir": "{package_cache_dir}"}});
        assert(() => pyodide._api.packageManager.cdnURL === `{jsdelivr_url}`);
        assert(() => pyodide._api.packageManager.installBaseUrl === '{with_slash(package_cache_dir)}');
        """
    )


@pytest.mark.xfail_browsers(node="no node")
def test_package_manager_urls_browsers(selenium_standalone_noload, httpserver):
    selenium = selenium_standalone_noload
    base_url = selenium.base_url

    def with_slash(path: str | Path) -> str:
        return str(path).rstrip("/") + "/"

    # no option
    selenium.run_js(
        f"""
        pyodide = await loadPyodide();
        assert(() => pyodide._api.packageManager.installBaseUrl === '{with_slash(base_url)}');
        """
    )

    # with lockfileURL
    httpserver.expect_oneshot_request(
        "/pyodide-lock.json",
    ).respond_with_data(
        (DIST_PATH / "pyodide-lock.json").read_text(),
        content_type="application/json",
        headers={"Access-Control-Allow-Origin": "*"},
        status=200,
    )
    lockfile_url = httpserver.url_for("/pyodide-lock.json")
    lockfile_base = lockfile_url.rsplit("/", 1)[0]
    selenium.run_js(
        f"""
        pyodide = await loadPyodide({{"lockFileURL": "{lockfile_url}"}});
        assert(() => pyodide._api.packageManager.installBaseUrl === '{with_slash(lockfile_base)}');
        """
    )

    # with lockfileContents
    lockfile_contents = (DIST_PATH / "pyodide-lock.json").read_text()
    selenium.run_js(
        f"""
        pyodide = await loadPyodide({{"lockFileContents": '{lockfile_contents}'}});
        assert(() => pyodide._api.packageManager.installBaseUrl === undefined);
        """
    )

    # with lockfileContents and packageBaseUrl
    # cdn url should be replaced to the packageBaseUrl if packageBaseUrl is provided
    lockfile_contents = (DIST_PATH / "pyodide-lock.json").read_text()
    base_url = "http://example.com/pyodide"
    selenium.run_js(
        f"""
        pyodide = await loadPyodide({{"lockFileContents": '{lockfile_contents}', "packageBaseUrl": "{base_url}"}});
        assert(() => pyodide._api.packageManager.installBaseUrl === '{with_slash(base_url)}');
        """
    )
