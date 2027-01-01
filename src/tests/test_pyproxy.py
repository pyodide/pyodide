# See also test_typeconversions, and test_python.
import time

import pytest
from pytest_pyodide.decorator import run_in_pyodide


@run_in_pyodide
def test_pyproxy_class(selenium):
    from pyodide.code import run_js

    class Foo:
        bar = 42

        def get_value(self, value):
            return value * 64

    f = Foo()

    run_js(
        """
        (f) => {
            assert(() => f.type === "Foo");
            let f_get_value = f.get_value
            assert(() => f_get_value(2) === 128);
            f_get_value.destroy();
            assert(() => f.bar === 42);
            assert(() => 'bar' in f);
            f.baz = 32;
            assert(() => f.baz === 32);
        }
        """
    )(f)
    assert hasattr(f, "baz")
    f_props = run_js(
        """
        (f) => {
            let f_props = Object.getOwnPropertyNames(f);
            delete f.baz;
            return f_props;
        }
        """
    )(f)
    assert not hasattr(f, "baz")
    run_js(
        """
        (f) => {
            assert(() => f.toString().startsWith("<Foo"));
        }
        """
    )(f)

    assert {
        "__class__",
        "__delattr__",
        "__dict__",
        "__dir__",
        "__doc__",
        "__eq__",
        "__format__",
        "__ge__",
        "__getattribute__",
        "__gt__",
        "__hash__",
        "__init__",
        "__init_subclass__",
        "__le__",
        "__lt__",
        "__module__",
        "__ne__",
        "__new__",
        "__reduce__",
        "__reduce_ex__",
        "__repr__",
        "__setattr__",
        "__sizeof__",
        "__str__",
        "__subclasshook__",
        "__weakref__",
        "bar",
        "baz",
        "get_value",
    }.difference(f_props) == set()


@run_in_pyodide
def test_pyproxy_tostring(selenium):
    from pathlib import Path

    from pyodide.code import run_js
    from pyodide_js._api import setPyProxyToStringMethod

    pyproxy_to_string = run_js("(e) => e.toString()")

    p = Path("a/b/c")
    assert pyproxy_to_string(p) == str(p)
    setPyProxyToStringMethod(True)
    assert pyproxy_to_string(p) == repr(p)
    setPyProxyToStringMethod(False)
    assert pyproxy_to_string(p) == str(p)


def test_del_builtin(selenium):
    msg = "NameError"
    with pytest.raises(selenium.JavascriptException, match=msg):
        # can't del a builtin
        selenium.run("del open")
    # Can still get it even though we tried to del it.
    assert selenium.run_js(
        """
        let open = pyodide.globals.get("open");
        let result = !!open;
        open.destroy();
        return result;
        """
    )
    assert selenium.run_js("return pyodide.globals.get('__name__');") == "__main__"


def test_in_globals(selenium):
    selenium.run("yyyyy = 7")
    assert selenium.run_js(
        """
            let result = [];
            result.push(pyodide.globals.has("xxxxx"));
            result.push(pyodide.globals.has("yyyyy"));
            result.push(pyodide.globals.has("globals"));
            result.push(pyodide.globals.has("open"));
            return result;
            """
    ) == [False, True, True, True]


def test_pyproxy_copy(selenium):
    selenium.run_js(
        """
        let d = pyodide.runPython("list(range(10))")
        e = d.copy();
        d.destroy();
        assert(() => e.length === 10);
        e.destroy();
        """
    )


def test_pyproxy_is(selenium):
    selenium.run_js(
        """
        pyodide.runPython("a = object(); b = object()");
        let a1 = pyodide.globals.get("a");
        let a2 = pyodide.globals.get("a");
        let b = pyodide.globals.get("b");
        assert(() => a1.is(a2) === true);
        assert(() => a1.is(b) === false);
        assert(() => a1.is(null) === false);
        a2.destroy();
        assertThrows(() => a2.is(a1), "Error", "Object has already been destroyed");
        assertThrows(() => a1.is(a2), "Error", "Object has already been destroyed");
        a1.destroy();
        b.destroy();
        """
    )


@run_in_pyodide
def test_pyproxy_refcount(selenium):
    from pyodide.code import run_js

    run_js(
        """
        function getRefCount(){
            return pyodide.runPython("sys.getrefcount(pyfunc)");
        }
        self.jsfunc = function (f) { f(); };
        pyodide.runPython(`
            import sys
            from js import jsfunc

            def pyfunc(*args, **kwargs):
                print(*args, **kwargs)
        `);

        // the refcount should be 2 because:
        // 1. pyfunc exists
        // 2. pyfunc is referenced from the sys.getrefcount()-test below
        //
        // Each time jsfunc is called a new PyProxy to pyfunc is created. That
        // PyProxy is destroyed when the call finishes, so the calls to
        // jsfunc(pyfunc) do not change the reference count.

        assert(() => getRefCount() === 2);

        pyodide.runPython(`
            jsfunc(pyfunc)
        `);

        assert(() => getRefCount() === 2);

        pyodide.runPython(`
            jsfunc(pyfunc)
            jsfunc(pyfunc)
        `)
        assert(() => getRefCount() === 2);
        pyodide.runPython(`del jsfunc`)
        """
    )


@run_in_pyodide
def test_pyproxy_destroy(selenium):
    from pyodide.code import run_js

    class Foo:
        def get_value(self, value):
            return value * 64

    f = Foo()
    run_js(
        """
        (f) => {
            assert(()=> f.get_value(1) === 64);
            f.destroy();
            assertThrows(() => f.get_value(1), "Error", "already been destroyed");
        }
        """
    )(f)


@run_in_pyodide
def test_pyproxy_iter(selenium):
    from collections import ChainMap

    from pyodide.code import run_js

    def test_generator():
        yield from range(10)

    c = test_generator()
    ty, l = run_js("(c) => [c.type, [...c]]")(c)
    assert ty == "generator"
    assert l.to_py() == list(range(10))

    c = ChainMap({"a": 2, "b": 3})
    ty, l = run_js("(c) => [c.type, [...c]]")(c)
    assert ty == "ChainMap"
    assert set(l) == {"a", "b"}

    def test_generator2():
        acc = 0
        for i in range(10):
            r = yield acc
            acc += i * r

    c = test_generator2()

    result, result2 = run_js(
        """
        (c) => {
            let {done, value} = c.next();
            let result = [];
            while(!done){
                result.push(value);
                ({done, value} = c.next(value + 1));
            }

            function* test(){
                let acc = 0;
                for(let i=0; i < 10; i++){
                    let r = yield acc;
                    acc += i * r;
                }
            }
            c = test();
            ({done, value} = c.next());
            let result2 = [];
            while(!done){
                result2.push(value);
                ({done, value} = c.next(value + 1));
            }
            return [result, result2];
        }
        """
    )(c)
    assert result.to_py() == result2.to_py()


@run_in_pyodide
def test_pyproxy_iter_error(selenium):
    from pyodide.code import run_js

    class T:
        def __iter__(self):
            raise Exception("hi")

    t = T()
    run_js(
        """
        (t) => {
            assertThrows(() => t[Symbol.iterator](), "PythonError", "hi");
        }
        """
    )(t)


@run_in_pyodide
def test_pyproxy_iter_error2(selenium):
    from pyodide.code import run_js

    def g():
        yield 1
        yield 2
        raise Exception("hi")
        yield 3

    gen = g()
    run_js(
        """
        (gen) => {
            assert(() => gen.next().value === 1);
            assert(() => gen.next().value === 2);
            assertThrows(() => gen.next(), "PythonError", "hi");
        }
        """
    )(gen)


@run_in_pyodide
def test_pyproxy_iter_leak(selenium):
    from js import Map

    Map.new([(1, 2), (3, 4)])


def test_pyproxy_iter_throw(selenium):
    selenium.run_js(
        """
        const lst = pyodide.runPython("[1, 2, 3]");
        const it = lst[Symbol.iterator]();
        assert(() => it.next().value === 1);
        const err = new Error("stop");
        let caught;
        try {
            it.throw(err);
        } catch (e) {
            caught = e;
        }
        assert(() => caught === err);
        assert(() => !caught.pyodide_fatal_error);
        assert(() => pyodide.runPython("1 + 1") === 2);
        lst.destroy();

        pyodide.runPython(`
            import weakref

            class CustomIter:
                def __init__(self):
                    self.i = 0
                def __iter__(self):
                    return self
                def __next__(self):
                    self.i += 1
                    return self.i

            refs = []
            class CustomIterable:
                def __iter__(self):
                    it = CustomIter()
                    refs.append(weakref.ref(it))
                    return it

            iterable = CustomIterable()
        `);
        const iterable = pyodide.globals.get("iterable");
        const customIt = iterable[Symbol.iterator]();
        assert(() => customIt.next().value === 1);
        assert(() => pyodide.runPython("refs[0]() is not None"));
        const err2 = new Error("stop custom");
        let caught2;
        try {
            customIt.throw(err2);
        } catch (e) {
            caught2 = e;
        }
        assert(() => caught2 === err2);
        assert(() => !caught2.pyodide_fatal_error);
        assert(() => pyodide.runPython("1 + 1") === 2);
        assert(() => pyodide.runPython("refs[0]() is None"));
        iterable.destroy();
        """
    )


def test_pyproxy_get_buffer(selenium):
    selenium.run_js(
        """
        pyodide.runPython(`
            from sys import getrefcount
            z1 = memoryview(bytes(range(24))).cast("b", [8,3])
            z2 = z1[-1::-1]
        `);
        for(let x of ["z1", "z2"]){
            pyodide.runPython(`assert getrefcount(${x}) == 2`);
            let proxy = pyodide.globals.get(x);
            pyodide.runPython(`assert getrefcount(${x}) == 3`);
            let z = proxy.getBuffer();
            pyodide.runPython(`assert getrefcount(${x}) == 4`);
            proxy.destroy();
            pyodide.runPython(`assert getrefcount(${x}) == 3`);
            for(let idx1 = 0; idx1 < 8; idx1++) {
                for(let idx2 = 0; idx2 < 3; idx2++){
                    let v1 = z.data[z.offset + z.strides[0] * idx1 + z.strides[1] * idx2];
                    let v2 = pyodide.runPython(`repr(${x}[${idx1}, ${idx2}])`);
                    if(v1.toString() !== v2){
                        throw new Error(`Discrepancy ${x}[${idx1}, ${idx2}]: ${v1} != ${v2}`);
                    }
                }
            }
            z.release();
            pyodide.runPython(`print("${x}", getrefcount(${x}))`);
            pyodide.runPython(`assert getrefcount(${x}) == 2`);
        }
        """
    )


@pytest.mark.xfail_browsers(safari="No support for Symbol.dispose yet")
def test_pyproxy_get_buffer_dispose(selenium):
    selenium.run_js(
        """
        pyodide.runPython(`
            from sys import getrefcount
            z1 = memoryview(bytes(range(24))).cast("b", [8,3])
            z2 = z1[-1::-1]
        `);
        for (let x of ["z1", "z2"]) {
            pyodide.runPython(`assert getrefcount(${x}) == 2`);
            {
                using proxy = pyodide.globals.get(x);
                pyodide.runPython(`assert getrefcount(${x}) == 3`);
                using z = proxy.getBuffer();
                pyodide.runPython(`assert getrefcount(${x}) == 4`);
                for (let idx1 = 0; idx1 < 8; idx1++) {
                    for (let idx2 = 0; idx2 < 3; idx2++) {
                        let v1 = z.data[z.offset + z.strides[0] * idx1 + z.strides[1] * idx2];
                        let v2 = pyodide.runPython(`repr(${x}[${idx1}, ${idx2}])`);
                        if(v1.toString() !== v2){
                            throw new Error(`Discrepancy ${x}[${idx1}, ${idx2}]: ${v1} != ${v2}`);
                        }
                    }
                }
            }
            pyodide.runPython(`print("${x}", getrefcount(${x}))`);
            pyodide.runPython(`assert getrefcount(${x}) == 2`);
        }
        """
    )


@run_in_pyodide
def test_get_empty_buffer(selenium):
    """Previously empty buffers would raise alignment errors

    This is because when Python makes an empty buffer, apparently the pointer
    field is allowed to contain random garbage, which in particular won't be aligned.
    """
    from array import array

    from pyodide.code import run_js

    a = array("Q")
    run_js(
        """
        (a) => {
            let b = a.getBuffer();
            b.release();
        }
        """
    )(a)


@pytest.mark.parametrize(
    "array_type",
    [
        ["i8", "Int8Array", "b"],
        ["u8", "Uint8Array", "B"],
        ["u8clamped", "Uint8ClampedArray", "B"],
        ["i16", "Int16Array", "h"],
        ["u16", "Uint16Array", "H"],
        ["i32", "Int32Array", "i"],
        ["u32", "Uint32Array", "I"],
        ["i64", "BigInt64Array", "q"],
        ["u64", "BigUint64Array", "Q"],
        ["f16", "Float16Array", "e"],
        ["f32", "Float32Array", "f"],
        ["f64", "Float64Array", "d"],
    ],
)
@run_in_pyodide
def test_pyproxy_get_buffer_type_argument(selenium, array_type):
    from pyodide.code import run_js

    a = bytes(range(256))
    assert run_js("(a) => a instanceof pyodide.ffi.PyBuffer")(a)
    mv = memoryview(a)
    ty, array_ty, fmt = array_type
    check, result = run_js(
        f"""
        (a) => {{
            let buf = a.getBuffer({ty!r});
            assert(() => buf instanceof pyodide.ffi.PyBufferView);
            let check = (buf.data.constructor.name === {array_ty!r});
            let result = Array.from(buf.data);
            if(typeof result[0] === "bigint"){{
                result = result.map(x => x.toString(16));
            }}
            buf.release();
            return [check, result];
        }}
        """
    )(a)
    assert check
    result = result.to_py()
    if fmt.lower() == "q":
        assert result == [hex(x).replace("0x", "") for x in list(mv.cast(fmt))]
    elif fmt in {"e", "d", "f"}:
        from math import isclose, isnan

        for x, y in zip(result, list(mv.cast(fmt)), strict=False):  # pyrefly: ignore[no-matching-overload]
            if x and y and not (isnan(x) or isnan(y)):
                assert isclose(x, y)
    else:
        assert result == list(mv.cast(fmt))


@run_in_pyodide
def test_pyproxy_mixins1(selenium):
    from pyodide.code import run_js
    from pyodide.ffi import to_js

    class NoImpls:
        pass

    class Await:
        def __await__(self):
            return iter([])

    class Iter:
        def __iter__(self):
            return iter([])

    class Next:
        def __next__(self):
            pass

    class AwaitIter(Await, Iter):
        pass

    class AwaitNext(Await, Next):
        pass

    py_proxies = {
        "noimpls": NoImpls(),
        "awaitable": Await(),
        "iterable": Iter(),
        "iterator": Next(),
        "awaititerable": AwaitIter(),
        "awaititerator": AwaitNext(),
    }
    js_proxies = to_js(py_proxies)
    result = run_js(
        """
        (name_proxy) => {
            let result = {};
            for(let [name, x] of Object.entries(name_proxy)){
                let impls = {};
                for (let [name, key] of [
                    ["then", "then"],
                    ["catch", "catch"],
                    ["finally_", "finally"],
                    ["iterable", Symbol.iterator],
                    ["iterator", "next"],
                ]){
                    impls[name] = key in x;
                }
                for (let name of ["PyAwaitable", "PyIterable", "PyIterator"]){
                    impls[name] = x instanceof pyodide.ffi[name];
                }
                result[name] = impls;
                assert(() => !("asJsJson" in x));
                x.destroy();
            }
            return result;
        }
        """
    )(js_proxies)
    assert result.to_py() == dict(
        noimpls=dict(
            then=False,
            catch=False,
            finally_=False,
            iterable=False,
            iterator=False,
        )
        | dict(PyAwaitable=False, PyIterable=False, PyIterator=False),
        awaitable=dict(
            then=True, catch=True, finally_=True, iterable=False, iterator=False
        )
        | dict(PyAwaitable=True, PyIterable=False, PyIterator=False),
        iterable=dict(
            then=False, catch=False, finally_=False, iterable=True, iterator=False
        )
        | dict(PyAwaitable=False, PyIterable=True, PyIterator=False),
        iterator=dict(
            then=False, catch=False, finally_=False, iterable=True, iterator=True
        )
        | dict(PyAwaitable=False, PyIterable=True, PyIterator=True),
        awaititerable=dict(
            then=True, catch=True, finally_=True, iterable=True, iterator=False
        )
        | dict(PyAwaitable=True, PyIterable=True, PyIterator=False),
        awaititerator=dict(
            then=True, catch=True, finally_=True, iterable=True, iterator=True
        )
        | dict(PyAwaitable=True, PyIterable=True, PyIterator=True),
    )


def test_pyproxy_mixins2(selenium):
    selenium.run_js(
        """
        let d = pyodide.runPython("{}");
        assert(() => !("prototype" in d));
        assert(() => !("caller" in d));
        assert(() => !("name" in d));
        assert(() => "length" in d);
        assert(() => d instanceof pyodide.ffi.PyDict);
        assert(() => d instanceof pyodide.ffi.PyProxyWithLength);
        assert(() => d instanceof pyodide.ffi.PyProxyWithHas);
        assert(() => d instanceof pyodide.ffi.PyProxyWithGet);
        assert(() => d instanceof pyodide.ffi.PyProxyWithSet);
        assert(() => "prototype" in d.__getitem__);
        assert(() => d.__getitem__.prototype === undefined);
        assert(() => !("length" in d.__getitem__));
        assert(() => !("name" in d.__getitem__));
        assert(() => d.$get.type === "builtin_function_or_method");
        assert(() => d.get.type === undefined);
        assert(() => d.set.type === undefined);
        assert(() => "asJsJson" in d);
        d.destroy();
    """
    )


@run_in_pyodide
def test_pyproxy_mixins31(selenium):
    from pyodide.code import run_js
    from pyodide.ffi import to_js

    class Test:
        prototype: int
        name: int
        length: int

    test_class_and_instance = to_js([Test, Test()])

    run_js(
        """
        "use strict";
        ([Test, t]) => {
            assert(() => Test.prototype === undefined);
            assert(() => !("name" in Test));
            assert(() => !("length" in Test));

            assert(() => !("prototype" in t));
            assert(() => !("caller" in t));
            assert(() => !("name" in t));
            assert(() => !("length" in t));

            Test.prototype = 7;
            Test.name = 7;
            Test.length = 7;
        }
        """
    )(test_class_and_instance)

    assert Test.prototype == 7
    assert Test.name == 7
    assert Test.length == 7

    run_js(
        """
        "use strict";
        ([Test, t]) => {
            assertThrows(() => delete Test.prototype, "TypeError", "");
            delete Test.name;
            delete Test.length;
        }
        """
    )(test_class_and_instance)

    assert Test.prototype == 7
    assert not hasattr(Test, "name")
    assert not hasattr(Test, "length")

    run_js(
        """
        "use strict";
        ([Test, t]) => {
            Test.$a = 7;
            Object.defineProperty(Test, "a", {
                get(){ return Test.$a + 1; },
                set(v) {
                    Test.$a = v;
                }
            });
        }
        """
    )(test_class_and_instance)

    assert Test.a == 7  # pyrefly: ignore[missing-attribute]

    run_js(
        """
        "use strict";
        ([Test, t]) => {
            assert(() => Test.a === 8);
            Test.a = 9;
            assert(() => Test.a === 10);
        }
        """
    )(test_class_and_instance)

    assert Test.a == 9

    run_js(
        """
        "use strict";
        ([Test, t]) => {
            assertThrows(() => delete Test.a, "TypeError", "");
            Object.defineProperty(Test, "b", {
                get(){ return Test.$a + 2; },
            });
            assert(() => Test.b === 11);
            assertThrows(() => Test.b = 7,"TypeError", "");
            assertThrows(() => delete Test.b, "TypeError", "");
            Test.destroy();
            t.destroy();
        }
        """
    )(test_class_and_instance)


@pytest.mark.parametrize("configurable", [False, True])
@pytest.mark.parametrize("writable", [False, True])
def test_pyproxy_mixins32(selenium, configurable, writable):
    # Probably should get rid of this...
    match selenium.browser:
        case "node" | "chrome":
            template = "'{}' on proxy: trap returned falsish for property 'x'"
            setText = template.format("set")
            deleteText = template.format("deleteProperty")
        case "firefox":
            template = "proxy {} handler returned false"
            setText = template.format("set")
            deleteText = template.format("deleteProperty")
        case "safari":
            setText = "Proxy object's 'set' trap returned falsy value for property 'x'"
            deleteText = "Unable to delete property."

    selenium.run_js(
        f"""
        "use strict";
        const configurable = !!{int(configurable)};
        const writable = !!{int(writable)};
        """
        """
        const d = pyodide.runPython("{}");
        Object.defineProperty(d, "x", {
            value: 9,
            configurable,
            writable,
        });
        assert(() => d.x === 9);
        if(writable) {
            d.x = 10;
            assert(() => d.x === 10);
        } else {
            assertThrows(() => d.x = 10, "TypeError", "%s");
        }
        if(configurable) {
            delete d.x;
            assert(() => d.x === undefined);
        } else {
            assertThrows(() => delete d.x, "TypeError", "%s");
        }
        d.destroy();
        """ % (setText, deleteText)
    )


@run_in_pyodide
def test_pyproxy_mixins41(selenium):
    from pyodide.code import run_js
    from pyodide.ffi import to_js

    class Test:
        caller = "fifty"
        prototype = "prototype"
        name = "me"
        length = 7

        def __call__(self, x):
            return x + 1

    test_objects = to_js([Test, Test()])

    run_js(
        """
        ([Test, t]) => {
            assert(() => Test.$prototype === "prototype");
            assert(() => Test.prototype === "prototype");
            assert(() => Test.name==="me");
            assert(() => Test.length === 7);

            assert(() => t.caller === "fifty");
            assert(() => "prototype" in t);
            assert(() => t.prototype === "prototype");
            assert(() => t.name==="me");
            assert(() => t.length === 7);
            assert(() => t(7) === 8);
            Test.destroy();
            t.destroy();
        }
        """
    )(test_objects)


@run_in_pyodide
def test_pyproxy_mixins42(selenium):
    from pyodide.code import run_js

    class Test:
        def __call__(self, x):
            return x + 1

    t = Test()

    run_js(
        """
        (t) => {
            assert(() => "prototype" in t);
            assert(() => t.prototype === undefined);
            t.destroy();
        }
        """
    )(t)


@run_in_pyodide
def test_pyproxy_mixins5(selenium):
    from pyodide.code import run_js
    from pyodide.ffi import to_js

    class Test:
        def __len__(self):
            return 9

    test_objects = to_js([Test, Test()])

    run_js("""
        "use strict";
        ([Test, t]) => {
            assert(() => !("length" in Test));
            assert(() => t.length === 9);
            assert(() => t instanceof pyodide.ffi.PyProxyWithLength);
            assert(() => !("asJsJson" in t));
            assertThrows(() => {t.length = 10}, "TypeError", "");
            assert(() => t.length === 9);

            // For some reason, this is the normal behavior for a JS getter:
            // delete just does nothing...
            delete t.length;
            assert(() => t.length === 9);

            Test.destroy();
            t.destroy();
        }
    """)(test_objects)


def test_pyproxy_mixins6(selenium):
    selenium.run_js(
        """
        let l = pyodide.runPython(`
            l = [5, 6, 7] ; l
        `);
        assert(() => l.get.type === undefined);
        assert(() => l.get(1) === 6);
        assert(() => l.length === 3);
        assert(() => l instanceof pyodide.ffi.PyProxyWithLength);
        assert(() => l instanceof pyodide.ffi.PyProxyWithHas);
        assert(() => l instanceof pyodide.ffi.PyProxyWithGet);
        assert(() => l instanceof pyodide.ffi.PyProxyWithSet);
        assert(() => "asJsJson" in l);
        l.set(0, 80);
        pyodide.runPython(`
            assert l[0] == 80
        `);
        l.delete(1);
        pyodide.runPython(`
            assert len(l) == 2 and l[1] == 7
        `);
        assert(() => l.length === 2 && l.get(1) === 7);
        l.destroy();
        """
    )


@pytest.mark.skip_pyproxy_check
def test_pyproxy_gc(selenium):
    if not hasattr(selenium, "collect_garbage"):
        pytest.skip("No gc exposed")

    # Two ways to trigger garbage collection in Chrome:
    # 1. options.add_argument("--js-flags=--expose-gc") in conftest, and use
    #    gc() in javascript.
    # 2. selenium.driver.execute_cdp_cmd("HeapProfiler.collectGarbage", {})
    #
    # Unclear how to trigger gc in Firefox. Possible to do this by navigating to
    # "about:memory" and then triggering a button press to the "GC" button, but
    # that seems too annoying.

    selenium.run_js(
        """
        self.x = new FinalizationRegistry((val) => { self.val = val; });
        x.register({}, 77);
        gc();
        """
    )
    time.sleep(0.1)
    selenium.run_js(
        """
        gc();
        """
    )
    assert selenium.run_js("return self.val;") == 77

    selenium.run_js(
        """
        self.res = new Map();

        let d = pyodide.runPython(`
            from js import res
            def get_ref_count(x):
                res[x] = sys.getrefcount(d)
                return res[x]

            import sys
            class Test:
                def __del__(self):
                    res["destructor_ran"] = True

                def get(self):
                    return 7

            d = Test()
            get_ref_count(0)
            d
        `);
        let get_ref_count = pyodide.globals.get("get_ref_count");
        get_ref_count(1);
        d.get();
        get_ref_count(2);
        d.get();
        d.destroy()
        """
    )
    selenium.collect_garbage()

    selenium.run(
        """
        get_ref_count(3)
        del d
        """
    )
    selenium.collect_garbage()
    a = selenium.run_js("return Array.from(res.entries());")
    assert dict(a) == {0: 2, 1: 3, 2: 4, 3: 2, "destructor_ran": True}


@pytest.mark.skip_pyproxy_check
def test_pyproxy_gc_destroy(selenium):
    if not hasattr(selenium, "collect_garbage"):
        pytest.skip("No gc exposed")

    selenium.run_js(
        """
        self.res = new Map();
        let d = pyodide.runPython(`
            from js import res
            def get_ref_count(x):
                res[x] = sys.getrefcount(d)
                return res[x]
            import sys
            class Test:
                def __del__(self):
                    res["destructor_ran"] = True

                def get(self):
                    return 7

            d = Test()
            get_ref_count(0)
            d
        `);
        let get_ref_count = pyodide.globals.get("get_ref_count");
        get_ref_count(1);
        d.get();
        get_ref_count(2);
        d.get();
        get_ref_count(3);
        delete d;
        get_ref_count.destroy();
        """
    )
    selenium.collect_garbage()
    selenium.collect_garbage()
    selenium.run(
        """
        get_ref_count(4)
        del d
        """
    )
    a = selenium.run_js("return Array.from(res.entries());")
    assert dict(a) == {
        0: 2,
        1: 3,
        2: 4,
        3: 4,
        4: 2,
        "destructor_ran": True,
    }


@run_in_pyodide
def test_topy_shared_ref_refcount(selenium):
    # See: https://github.com/pyodide/pyodide/issues/5598
    # Tests if toPy properly handles shared references
    # without messing up with the refcount
    from pyodide.code import run_js

    def check(obj):
        import sys

        # All three elements should be the same object
        assert obj[0] is obj[1] is obj[2]
        # refcount should be at least 4:
        #   1 for obj[0], 1 for obj[1], 1 for obj[2], 1 for the arg
        rc = sys.getrefcount(obj[0])
        assert rc >= 4, f"refcount too low: {rc}"

    # Test with shared object literal
    obj = run_js(
        """
        const shared = { x: 1 };
        const obj = [shared, shared, shared];
        const pyObj = pyodide.toPy(obj);
        pyObj;
        """
    )
    check(obj)


def test_pyproxy_implicit_copy(selenium):
    result = selenium.run_js(
        """
        let result = [];
        let a = pyodide.runPython(`d = { 1 : 2}; d`);
        let b = pyodide.runPython(`d`);
        result.push(a.get(1));
        result.push(b.get(1));
        a.destroy();
        b.destroy();
        return result;
        """
    )
    assert result[0] == 2
    assert result[1] == 2


@pytest.mark.skip_pyproxy_check
def test_errors(selenium):
    selenium.run_js(
        r"""
        const origDebug = pyodide.setDebug(true);
        try {
            const t = pyodide.runPython(`
                from pyodide.ffi import to_js
                def te(self, *args, **kwargs):
                    raise Exception(repr(args))
                class Temp:
                    __getattr__ = te
                    __setattr__ = te
                    __delattr__ = te
                    __dir__ = te
                    __call__ = te
                    __getitem__ = te
                    __setitem__ = te
                    __delitem__ = te
                    __iter__ = te
                    __len__ = te
                    __contains__ = te
                    __await__ = te
                    __repr__ = te
                to_js(Temp())
                Temp()
            `);
            assertThrows(() => t.x, "PythonError", "");
            try {
                t.x;
            } catch(e){
                assert(() => e instanceof pyodide.ffi.PythonError);
            }
            assertThrows(() => t.x = 2, "PythonError", "");
            assertThrows(() => delete t.x, "PythonError", "");
            assertThrows(() => Object.getOwnPropertyNames(t), "PythonError", "");
            assertThrows(() => t(), "PythonError", "");
            assertThrows(() => t.get(1), "PythonError", "");
            assertThrows(() => t.set(1, 2), "PythonError", "");
            assertThrows(() => t.delete(1), "PythonError", "");
            assertThrows(() => t.has(1), "PythonError", "");
            assertThrows(() => t.length, "PythonError", "");
            assertThrows(() => t.toString(), "PythonError", "");
            assertThrows(() => Array.from(t), "PythonError", "");
            await assertThrowsAsync(async () => await t, "PythonError", "");
            t.destroy();
            assertThrows(() => t.type, "Error",
                "Object has already been destroyed\n" +
                'The object was of type "Temp" and an error was raised when trying to generate its repr'
            );
        } finally {
            pyodide.setDebug(origDebug);
        }
        """
    )


@pytest.mark.skip_pyproxy_check
def test_nogil(selenium):
    selenium.run_js(
        r"""
        let t = pyodide.runPython(`
            def te(self, *args, **kwargs):
                raise Exception(repr(args))
            class Temp:
                __getattr__ = te
                __setattr__ = te
                __delattr__ = te
                __dir__ = te
                __call__ = te
                __getitem__ = te
                __setitem__ = te
                __delitem__ = te
                __iter__ = te
                __len__ = te
                __contains__ = te
                __await__ = te
                __repr__ = te
            Temp()
        `);
        // release GIL
        const tstate = pyodide._module._PyEval_SaveThread();

        try {
            assertThrows(() => t.x, "NoGilError", "");
            try {
                t.x;
            } catch(e){
                assert(() => e instanceof pyodide._api.NoGilError);
            }
            assertThrows(() => t.x = 2, "NoGilError", "");
            assertThrows(() => delete t.x, "NoGilError", "");
            assertThrows(() => Object.getOwnPropertyNames(t), "NoGilError", "");
            assertThrows(() => t(), "NoGilError", "");
            assertThrows(() => t.get(1), "NoGilError", "");
            assertThrows(() => t.set(1, 2), "NoGilError", "");
            assertThrows(() => t.delete(1), "NoGilError", "");
            assertThrows(() => t.has(1), "NoGilError", "");
            assertThrows(() => t.length, "NoGilError", "");
            assertThrows(() => t.toString(), "NoGilError", "");
            assertThrows(() => Array.from(t), "NoGilError", "");
            await assertThrowsAsync(async () => await t, "NoGilError", "");
            assertThrows(() => t.destroy(), "NoGilError", "");
        } finally {
            // acquire GIL
            pyodide._module._PyEval_RestoreThread(tstate)

        }
        """
    )


@pytest.mark.skip_pyproxy_check
def test_fatal_error(selenium_standalone_refresh):
    """Inject fatal errors in all the reasonable entrypoints"""
    selenium_standalone_refresh.run_js(
        """
        let fatal_error = false;
        let old_fatal_error = pyodide._api.fatal_error;
        pyodide._api.fatal_error = (e) => {
            fatal_error = true;
            throw e;
        }
        try {
            function expect_fatal(func){
                fatal_error = false;
                try {
                    func();
                } catch(e) {
                    // pass
                } finally {
                    if(!fatal_error){
                        throw new Error(`No fatal error occurred: ${func.toString().slice(6)}`);
                    }
                }
            }
            let t = pyodide.runPython(`
                from _pyodide_core import trigger_fatal_error
                def tfe(*args, **kwargs):
                    trigger_fatal_error()
                class Temp:
                    __getattr__ = tfe
                    __setattr__ = tfe
                    __delattr__ = tfe
                    __dir__ = tfe
                    __call__ = tfe
                    __getitem__ = tfe
                    __setitem__ = tfe
                    __delitem__ = tfe
                    __iter__ = tfe
                    __len__ = tfe
                    __contains__ = tfe
                    __await__ = tfe
                    __repr__ = tfe
                    __del__ = tfe
                Temp()
            `);
            expect_fatal(() => "x" in t);
            expect_fatal(() => t.x);
            expect_fatal(() => t.x = 2);
            expect_fatal(() => delete t.x);
            expect_fatal(() => Object.getOwnPropertyNames(t));
            expect_fatal(() => t());
            expect_fatal(() => t.get(1));
            expect_fatal(() => t.set(1, 2));
            expect_fatal(() => t.delete(1));
            expect_fatal(() => t.has(1));
            expect_fatal(() => t.length);
            expect_fatal(() => t.toString());
            expect_fatal(() => Array.from(t));
            t.destroy();
            /*
            // FIXME: Test `memory access out of bounds` error.
            //        Testing this causes trouble on Chrome 97.0.4692.99 / ChromeDriver 97.0.4692.71.
            //        (See: https://github.com/pyodide/pyodide/pull/2152)
            a = pyodide.runPython(`
                from array import array
                array("I", [1,2,3,4])
            `);
            b = a.getBuffer();
            b._view_ptr = 1e10;
            expect_fatal(() => b.release());
            */
        } finally {
            pyodide._api.fatal_error = old_fatal_error;
        }
        """
    )


@run_in_pyodide(packages=["pytest"])
def test_pyproxy_call(selenium):
    import pytest

    from pyodide.code import run_js
    from pyodide.ffi import JsException, to_js

    def f(x=2, y=3):
        return to_js([x, y])

    def assert_call(s, val):
        res = run_js(f"(f) => {s}")(f)
        assert res.to_py() == val

    assert_call("f()", [2, 3])
    assert_call("f(7)", [7, 3])
    assert_call("f(7, -1)", [7, -1])

    assert_call("f.callKwargs({})", [2, 3])
    assert_call("f.callKwargs(7, {})", [7, 3])
    assert_call("f.callKwargs(7, -1, {})", [7, -1])
    assert_call("f.callKwargs({ y : 4 })", [2, 4])
    assert_call("f.callKwargs({ y : 4, x : 9 })", [9, 4])
    assert_call("f.callKwargs(8, { y : 4 })", [8, 4])

    msg = "TypeError: callKwargs requires at least one argument"
    with pytest.raises(JsException, match=msg):
        run_js("(f) => f.callKwargs()")(f)

    msg = "TypeError: callKwargs requires at least one argument"
    with pytest.raises(JsException, match=msg):
        run_js("(f) => f.callKwargs()")(f)

    msg = r"test_pyproxy_call\.<locals>\.f\(\) got an unexpected keyword argument 'z'"
    with pytest.raises(TypeError, match=msg):
        run_js("(f) => f.callKwargs({z : 6})")(f)

    msg = r"test_pyproxy_call\.\<locals\>\.f\(\) got multiple values for argument 'x'"
    with pytest.raises(TypeError, match=msg):
        run_js("(f) => f.callKwargs(76, {x : 6})")(f)

    run_js("(f) => f.destroy()")(f)


def test_pyproxy_call_relaxed(selenium):
    selenium.run_js(
        """
        pyodide.runPython(`
            from pyodide.ffi import to_js
            def f(x=2, y=3):
                return to_js([x, y])
        `);
        self.f = pyodide.globals.get("f");
        """
    )

    def assert_call(s, val):
        res = selenium.run_js(f"return {s};")
        assert res == val

    assert_call("f.callRelaxed()", [2, 3])
    assert_call("f.callRelaxed(1)", [1, 3])
    assert_call("f.callRelaxed(1, 2)", [1, 2])
    assert_call("f.callRelaxed(1, 2, 3)", [1, 2])
    assert_call("f.callRelaxed(1, 2, 3, 4)", [1, 2])
    selenium.run_js("f.destroy()")


def test_pyproxy_call_with_options(selenium):
    selenium.run_js(
        """
        pyodide.runPython(`
            from pyodide.ffi import to_js
            def f(x=2, y=3):
                return to_js([x, y])
        `);
        self.f = pyodide.globals.get("f");
        """
    )

    def assert_call(s, val):
        res = selenium.run_js(f"return {s};")
        assert res == val

    assert_call("f.callWithOptions({})", [2, 3])
    assert_call("f.callWithOptions({}, 7)", [7, 3])
    assert_call("f.callWithOptions({}, 7, 9)", [7, 9])
    msg = r"TypeError: f\(\) takes from 0 to 2 positional arguments but 3 were given"
    with pytest.raises(selenium.JavascriptException, match=msg):
        selenium.run_js("f.callWithOptions({}, 7, 9, 10)")

    assert_call("f.callWithOptions({relaxed: true})", [2, 3])
    assert_call("f.callWithOptions({relaxed: true}, 7)", [7, 3])
    assert_call("f.callWithOptions({relaxed: true}, 7, 9)", [7, 9])
    assert_call("f.callWithOptions({relaxed: true}, 7, 9, 10)", [7, 9])

    msg = "callWithOptions with 'kwargs: true' requires at least one argument"
    with pytest.raises(selenium.JavascriptException, match=msg):
        selenium.run_js("f.callWithOptions({kwargs: true})")

    msg = "callWithOptions with 'kwargs: true' requires at least one argument"
    with pytest.raises(selenium.JavascriptException, match=msg):
        selenium.run_js("f.callWithOptions({kwargs: true, relaxed: true})")

    msg = "kwargs argument is not an object"
    with pytest.raises(selenium.JavascriptException, match=msg):
        selenium.run_js("f.callWithOptions({kwargs: true}, 7, 9, 10)")

    msg = "kwargs argument is not an object"
    with pytest.raises(selenium.JavascriptException, match=msg):
        selenium.run_js("f.callWithOptions({kwargs: true, relaxed: true}, 7, 9, 10)")

    msg = r"TypeError: f\(\) takes from 0 to 2 positional arguments but 3 were given"
    with pytest.raises(selenium.JavascriptException, match=msg):
        selenium.run_js("f.callWithOptions({kwargs: true}, 7, 9, 10, {})")

    assert_call(
        "f.callWithOptions({kwargs: true, relaxed: true}, 7, 9, 10, {})", [7, 9]
    )

    assert_call("f.callWithOptions({kwargs: true}, {x: 9})", [9, 3])
    assert_call("f.callWithOptions({kwargs: true, relaxed: true}, {x: 9})", [9, 3])
    selenium.run_js("f.destroy()")


def test_pyproxy_borrow(selenium):
    selenium.run_js(
        """
        let t = pyodide.runPython(`
            class Tinner:
                def f(self):
                    return 7
            class Touter:
                T = Tinner()
            Touter
        `);
        assert(() => t.T.f() === 7);
        let T = t.T;
        let Tcopy = T.copy();
        assert(() => T.f() === 7);
        assert(() => Tcopy.f() === 7);
        t.destroy();
        assert(() => Tcopy.f() === 7);
        assertThrows(() => T.f(), "Error", "automatically destroyed in the process of destroying the proxy it was borrowed from");
        Tcopy.destroy();
        """
    )


def test_coroutine_scheduling(selenium):
    selenium.run_js(
        """
        let f = pyodide.runPython(`
            x = 0
            async def f():
                global x
                print('hi!')
                x += 1
            f
        `);
        setTimeout(f, 100);
        await sleep(200);
        assert(() => pyodide.globals.get('x') === 1);
        f.destroy();
        """
    )


def test_pyproxy_apply(selenium):
    # Try to match behavior of real .apply
    selenium.run_js(
        """
        pyodide.runPython(`
            from pyodide.ffi import to_js
            def f(*args):
                return to_js(args)
        `);
        let fpy = pyodide.globals.get("f");
        let fjs = function(...args){ return args; };
        let examples = [
            undefined,
            null,
            {},
            {0:1, 1:7, 2: -3},
            { *[Symbol.iterator](){yield 3; yield 5; yield 7;} },
            {0:1, 1:7, 2: -3, length: 2},
            [1,7,9,5],
            function(a,b,c){},
        ];
        for(let input of examples){
            assert(() => JSON.stringify(fpy.apply(undefined, input)) === JSON.stringify(fjs.apply(undefined, input)));
        }

        for(let error_input of [1, "abc", 1n, Symbol.iterator, true]) {
            assertThrows(() => fjs.apply(undefined, error_input), "TypeError", "");
            assertThrows(() => fpy.apply(undefined, error_input), "TypeError", "");
        }

        fpy.destroy();
        """
    )


def test_pyproxy_this1(selenium):
    selenium.run_js(
        """
        let f = pyodide.runPython(`
            x = 0
            def f(self, x):
                return getattr(self, x)
            f
        `);

        let x = {};
        x.f = f.captureThis();
        x.a = 7;
        assert(() => x.f("a") === 7 );
        f.destroy();
        """
    )


def test_pyproxy_this2(selenium):
    selenium.run_js(
        """
        let g = pyodide.runPython(`
            x = 0
            from pyodide.ffi import to_js
            def f(*args):
                return to_js(args)
            f
        `);

        let f = g.captureThis();
        let fjs = function(...args){return [this, ...args];};

        let f1 = f.bind(1);
        let fjs1 = fjs.bind(1);
        assert(() => JSON.stringify(f1(2, 3, 4)) === JSON.stringify(fjs1(2, 3, 4)));

        let f2 = f1.bind(2);
        let fjs2 = fjs1.bind(2);
        assert(() => JSON.stringify(f2(2, 3, 4)) === JSON.stringify(fjs2(2, 3, 4)));
        let f3 = f.bind(2);
        let fjs3 = fjs.bind(2);
        assert(() => JSON.stringify(f3(2, 3, 4)) === JSON.stringify(fjs3(2, 3, 4)));

        let gjs = function(...args){return [...args];};

        let g1 = g.bind(1, 2, 3, 4);
        let gjs1 = gjs.bind(1, 2, 3, 4);

        let g2 = g1.bind(5, 6, 7, 8);
        let gjs2 = gjs1.bind(5, 6, 7, 8);

        let g3 = g2.captureThis();

        assert(() => JSON.stringify(g1(-1, -2, -3, -4)) === JSON.stringify(gjs1(-1, -2, -3, -4)));
        assert(() => JSON.stringify(g2(-1, -2, -3, -4)) === JSON.stringify(gjs2(-1, -2, -3, -4)));
        assert(() => JSON.stringify(g3(-1, -2, -3, -4)) === JSON.stringify([1, 2, 3, 4, 6, 7, 8, -1, -2, -3, -4]));
        g.destroy();
        """
    )


@run_in_pyodide
async def test_async_iter1(selenium):
    from pyodide.code import run_js

    class Gen:
        async def __aiter__(self):
            yield 1
            yield 2

    g = Gen()

    p = run_js(
        """
        async (g) => {
            assert(() => g instanceof pyodide.ffi.PyAsyncIterable);
            let r = [];
            for await (let a of g) {
                r.push(a);
            }
            return r;
        }
    """
    )(g)

    assert (await p).to_py() == [1, 2]


@run_in_pyodide
async def test_async_iter2(selenium):
    from pyodide.code import run_js

    class Gen:
        def __init__(self):
            self.i = 0

        def __aiter__(self):
            return self

        async def __anext__(self):
            self.i += 1
            if self.i > 2:
                raise StopAsyncIteration
            return self.i

    g = Gen()

    p = run_js(
        """
        async (g) => {
            assert(() => g instanceof pyodide.ffi.PyAsyncIterable);
            let r = [];
            for await (let a of g) {
                r.push(a);
            }
            return r;
        }
    """
    )(g)

    assert (await p).to_py() == [1, 2]


@run_in_pyodide
def test_gen(selenium):
    from pyodide.code import run_js

    def g():
        n = 0
        for _ in range(3):
            n = yield n + 2

    p = run_js(
        """
        (g) => {
            assert(() => g instanceof pyodide.ffi.PyGenerator);
            assert(() => g instanceof pyodide.ffi.PyIterable);
            assert(() => g instanceof pyodide.ffi.PyIterator);
            assert(() => !(g instanceof pyodide.ffi.PyAsyncGenerator));
            let r = [];
            r.push(g.next());
            r.push(g.next(3));
            r.push(g.next(4));
            r.push(g.next(5));
            return r;
        }
    """
    )(g())

    assert p.to_py() == [
        {"done": False, "value": 2},
        {"done": False, "value": 5},
        {"done": False, "value": 6},
        {"done": True, "value": None},
    ]


@run_in_pyodide
def test_gen_return(selenium):
    from pyodide.code import run_js

    def g1():
        yield 1
        yield 2

    p = run_js(
        """
        (g) => {
            let r = [];
            r.push(g.next());
            r.push(g.return(5));
            return r;
        }
    """
    )(g1())
    assert p.to_py() == [{"done": False, "value": 1}, {"done": True, "value": 5}]

    def g2():
        try:
            yield 1
            yield 2
        finally:
            yield 3  # noqa: B901
            return 5  # pyrefly: ignore[invalid-syntax]  # noqa: B012, B901

    p = run_js(
        """
        (g) => {
            let r = [];
            r.push(g.next());
            r.push(g.return(5));
            r.push(g.next());
            return r;
        }
    """
    )(g2())
    assert p.to_py() == [
        {"done": False, "value": 1},
        {"done": False, "value": 3},
        {"done": True, "value": 5},
    ]

    def g3():
        try:
            yield 1
            yield 2
        finally:
            return 3  # pyrefly: ignore[invalid-syntax]  # noqa: B901, B012

    p = run_js(
        """
        (g) => {
            let r = [];
            r.push(g.next());
            r.push(g.return(5));
            return r;
        }
    """
    )(g3())
    assert p.to_py() == [{"done": False, "value": 1}, {"done": True, "value": 3}]


@run_in_pyodide
def test_gen_throw(selenium):
    import pytest

    from pyodide.code import run_js
    from pyodide.ffi import JsException

    def g1():
        yield 1
        yield 2

    p = run_js(
        """
        (g) => {
            g.next();
            g.throw(new TypeError('hi'));
        }
    """
    )
    with pytest.raises(JsException, match="hi"):
        p(g1())

    def g2():
        try:
            yield 1
            yield 2
        finally:
            yield 3
            return 5  # pyrefly: ignore[invalid-syntax]  # noqa: B901, B012

    p = run_js(
        """
        (g) => {
            let r = [];
            r.push(g.next());
            r.push(g.throw(new TypeError('hi')));
            r.push(g.next());
            return r;
        }
    """
    )(g2())
    assert p.to_py() == [
        {"done": False, "value": 1},
        {"done": False, "value": 3},
        {"done": True, "value": 5},
    ]

    def g3():
        try:
            yield 1
            yield 2
        finally:
            return 3  # pyrefly: ignore[invalid-syntax]  # noqa: B901, B012

    p = run_js(
        """
        (g) => {
            let r = [];
            r.push(g.next());
            r.push(g.throw(new TypeError('hi')));
            return r;
        }
    """
    )(g3())
    assert p.to_py() == [{"done": False, "value": 1}, {"done": True, "value": 3}]


@run_in_pyodide
async def test_async_gen1(selenium):
    from pyodide.code import run_js

    async def g():
        n = 0
        for _ in range(3):
            n = yield n + 2

    p = run_js(
        """
        async (g) => {
            assert(() => g instanceof pyodide.ffi.PyAsyncGenerator);
            assert(() => g instanceof pyodide.ffi.PyAsyncIterable);
            assert(() => g instanceof pyodide.ffi.PyAsyncIterator);
            assert(() => !(g instanceof pyodide.ffi.PyGenerator));
            let r = [];
            r.push(await g.next());
            r.push(await g.next(3));
            r.push(await g.next(4));
            r.push(await g.next(5));
            return r;
        }
    """
    )(g())

    assert (await p).to_py() == [
        {"done": False, "value": 2},
        {"done": False, "value": 5},
        {"done": False, "value": 6},
        {"done": True, "value": None},
    ]


@run_in_pyodide
async def test_async_gen2(selenium):
    from pyodide.code import run_js

    async def g():
        for n in range(3):
            yield n

    p = run_js(
        """
        async (g) => {
            let result = [];
            for await (let x of g){
                result.push(x);
            }
            return result;
        }
    """
    )(g())
    assert (await p).to_py() == [0, 1, 2]


@run_in_pyodide
async def test_async_gen_return(selenium):
    from pyodide.code import run_js

    async def g1():
        yield 1
        yield 2

    p = await run_js(
        """
        async (g) => {
            let r = [];
            r.push(await g.next());
            r.push(await g.return(5));
            return r;
        }
    """
    )(g1())
    assert p.to_py() == [{"done": False, "value": 1}, {"done": True, "value": 5}]

    async def g2():
        try:
            yield 1
            yield 2
        finally:
            yield 3  # noqa: B901
            return  # pyrefly: ignore[invalid-syntax]  # noqa: B012, B901

    p = await run_js(
        """
        async (g) => {
            let r = [];
            r.push(await g.next());
            r.push(await g.return(5));
            r.push(await g.next());
            return r;
        }
    """
    )(g2())
    assert p.to_py() == [
        {"done": False, "value": 1},
        {"done": False, "value": 3},
        {"done": True, "value": None},
    ]

    async def g3():
        try:
            yield 1
            yield 2
        finally:
            return  # pyrefly: ignore[invalid-syntax]  # noqa: B901, B012

    p = await run_js(
        """
        async (g) => {
            let r = [];
            r.push(await g.next());
            r.push(await g.return(5));
            return r;
        }
    """
    )(g3())
    assert p.to_py() == [{"done": False, "value": 1}, {"done": True, "value": None}]


@run_in_pyodide
async def test_async_gen_throw(selenium):
    import pytest

    from pyodide.code import run_js
    from pyodide.ffi import JsException

    async def g1():
        yield 1
        yield 2

    p = run_js(
        """
        async (g) => {
            await g.next();
            await g.throw(new TypeError('hi'));
        }
    """
    )
    with pytest.raises(JsException, match="hi"):
        await p(g1())

    async def g2():
        try:
            yield 1
            yield 2
        finally:
            yield 3
            return  # pyrefly: ignore[invalid-syntax]  # noqa: B901, B012

    p = await run_js(
        """
        async (g) => {
            let r = [];
            r.push(await g.next());
            r.push(await g.throw(new TypeError('hi')));
            r.push(await g.next());
            return r;
        }
    """
    )(g2())
    assert p.to_py() == [
        {"done": False, "value": 1},
        {"done": False, "value": 3},
        {"done": True, "value": None},
    ]

    async def g3():
        try:
            yield 1
            yield 2
        finally:
            return  # pyrefly: ignore[invalid-syntax]  # noqa: B901, B012

    p = await run_js(
        """
        async (g) => {
            let r = [];
            r.push(await g.next());
            r.push(await g.throw(new TypeError('hi')));
            return r;
        }
    """
    )(g3())
    assert p.to_py() == [{"done": False, "value": 1}, {"done": True, "value": None}]


@run_in_pyodide
def test_roundtrip_no_destroy(selenium):
    from pyodide.code import run_js
    from pyodide.ffi import create_proxy
    from pyodide_js._api import pyproxyIsAlive as isalive

    p = create_proxy({1: 2})
    run_js("(x) => x")(p)
    assert isalive(p)
    run_js(
        """
        (p) => {
            p.destroy({destroyRoundtrip : false});
        }
        """
    )(p)
    assert isalive(p)
    run_js(
        """
        (p) => {
            p.destroy({destroyRoundtrip : true});
        }
        """
    )(p)
    assert not isalive(p)
    p = create_proxy({1: 2})
    run_js(
        """
        (p) => {
            p.destroy();
        }
        """
    )(p)
    assert not isalive(p)


@run_in_pyodide
async def test_multiple_interpreters(selenium):
    from js import loadPyodide  # pyrefly: ignore[missing-module-attribute]

    py2 = await loadPyodide()
    d1 = {"a": 2}
    d2 = py2.runPython(str(d1))
    assert d2.toJs().to_py() == d1


@run_in_pyodide
def test_pyproxy_of_list_index(selenium):
    from pyodide.code import run_js

    pylist = [9, 8, 7]
    jslist = run_js(
        """
        (p) => {
            return [p[0], p[1], p[2]]
        }
        """
    )(pylist)
    assert jslist.to_py() == pylist


@run_in_pyodide
def test_pyproxy_of_list_join(selenium):
    from pyodide.code import run_js
    from pyodide.ffi import to_js

    a = ["Wind", "Water", "Fire"]
    ajs = to_js(a)
    func = run_js("((a, k) => a.join(k))")

    assert func(a, None) == func(ajs, None)
    assert func(a, ", ") == func(ajs, ", ")
    assert func(a, " ") == func(ajs, " ")


@run_in_pyodide
def test_pyproxy_of_list_slice(selenium):
    from pyodide.code import run_js
    from pyodide.ffi import to_js

    a = ["ant", "bison", "camel", "duck", "elephant"]
    ajs = to_js(a)

    func_strs = [
        "a.slice(2)",
        "a.slice(2, 4)",
        "a.slice(1, 5)",
        "a.slice(-2)",
        "a.slice(2, -1)",
        "a.slice()",
    ]
    for func_str in func_strs:
        func = run_js(f"(a) => {func_str}")
        assert func(a).to_py() == func(ajs).to_py()


@run_in_pyodide
def test_pyproxy_of_list_indexOf(selenium):
    from pyodide.code import run_js
    from pyodide.ffi import to_js

    a = ["ant", "bison", "camel", "duck", "bison"]
    ajs = to_js(a)

    func_strs = [
        "beasts.indexOf('bison')",
        "beasts.indexOf('bison', 2)",
        "beasts.indexOf('bison', -4)",
        "beasts.indexOf('bison', 3)",
        "beasts.indexOf('giraffe')",
    ]
    for func_str in func_strs:
        func = run_js(f"(beasts) => {func_str}")
        assert func(a) == func(ajs)


@run_in_pyodide
def test_pyproxy_of_list_lastIndexOf(selenium):
    from pyodide.code import run_js
    from pyodide.ffi import to_js

    a = ["ant", "bison", "camel", "duck", "bison"]
    ajs = to_js(a)

    func_strs = [
        "beasts.lastIndexOf('bison')",
        "beasts.lastIndexOf('bison', 2)",
        "beasts.lastIndexOf('bison', -4)",
        "beasts.lastIndexOf('bison', 3)",
        "beasts.lastIndexOf('giraffe')",
    ]
    for func_str in func_strs:
        func = run_js(f"(beasts) => {func_str}")
        assert func(a) == func(ajs)


@run_in_pyodide
def test_pyproxy_of_list_forEach(selenium):
    from pyodide.code import run_js
    from pyodide.ffi import to_js

    a = ["a", "b", "c"]
    ajs = to_js(a)

    func = run_js(
        """
        ((a) => {
            let s = "";
            a.forEach((elt, idx, list) => {
                s += "::";
                s += idx;
                s += elt;
                s += this[elt];
            },
                {a: 6, b: 9, c: 22}
            );
            return s;
        })
        """
    )

    assert func(a) == func(ajs)


@run_in_pyodide
def test_pyproxy_of_list_map(selenium):
    from pyodide.code import run_js
    from pyodide.ffi import to_js

    a = ["a", "b", "c"]
    ajs = to_js(a)
    func = run_js(
        """
        (a) => a.map(
            function (elt, idx, list){
                return [elt, idx, this[elt]]
            },
            {a: 6, b: 9, c: 22}
        )
        """
    )
    assert func(a).to_py() == func(ajs).to_py()


@run_in_pyodide
def test_pyproxy_of_list_filter(selenium):
    from pyodide.code import run_js
    from pyodide.ffi import to_js

    a = list(range(20, 0, -2))
    ajs = to_js(a)
    func = run_js(
        """
        (a) => a.filter(
            function (elt, idx){
                return elt + idx > 12
            }
        )
        """
    )
    assert func(a).to_py() == func(ajs).to_py()


@run_in_pyodide
def test_pyproxy_of_list_reduce(selenium):
    from pyodide.code import run_js
    from pyodide.ffi import to_js

    a = list(range(20, 0, -2))
    ajs = to_js(a)
    func = run_js(
        """
        (a) => a.reduce((l, r) => l + 2*r)
        """
    )
    assert func(a) == func(ajs)


@run_in_pyodide
def test_pyproxy_of_list_reduceRight(selenium):
    from pyodide.code import run_js
    from pyodide.ffi import to_js

    a = list(range(20, 0, -2))
    ajs = to_js(a)
    func = run_js(
        """
        (a) => a.reduceRight((l, r) => l + 2*r)
        """
    )
    assert func(a) == func(ajs)


@run_in_pyodide
def test_pyproxy_of_list_some(selenium):
    from pyodide.code import run_js
    from pyodide.ffi import to_js

    func = run_js("(a) => a.some((element, idx) => (element + idx) % 2 === 0)")
    for a in [
        [1, 2, 3, 4, 5],
        [2, 3, 4, 5],
        [1, 3, 5],
        [1, 4, 5],
        [4, 5],
    ]:
        assert func(a) == func(to_js(a))


@run_in_pyodide
def test_pyproxy_of_list_every(selenium):
    from pyodide.code import run_js
    from pyodide.ffi import to_js

    func = run_js("(a) => a.every((element, idx) => (element + idx) % 2 === 0)")
    for a in [
        [1, 2, 3, 4, 5],
        [2, 3, 4, 5],
        [1, 3, 5],
        [1, 4, 5],
        [4, 5],
    ]:
        assert func(a) == func(to_js(a))


@run_in_pyodide
def test_pyproxy_of_list_at(selenium):
    from pyodide.code import run_js
    from pyodide.ffi import to_js

    a = [5, 12, 8, 130, 44]
    ajs = to_js(a)

    func = run_js("(a, idx) => a.at(idx)")
    for idx in [2, 3, 4, -2, -3, -4, 5, 7, -7]:
        assert func(a, idx) == func(ajs, idx)


@run_in_pyodide
def test_pyproxy_of_list_concat(selenium):
    from pyodide.code import run_js
    from pyodide.ffi import to_js

    a = [[5, 12, 8], [130, 44], [6, 7, 7]]
    ajs = to_js(a)

    func = run_js("(a, b, c) => a.concat(b, c)")
    assert func(*a).to_py() == func(*ajs).to_py()


@run_in_pyodide
def test_pyproxy_of_list_includes(selenium):
    from pyodide.code import run_js
    from pyodide.ffi import to_js

    a = [5, 12, 8, 130, 44, 6, 7, 7]
    ajs = to_js(a)

    func = run_js("(a, n) => a.includes(n)")
    for n in range(4, 10):
        assert func(a, n) == func(ajs, n)


@run_in_pyodide
def test_pyproxy_of_list_entries(selenium):
    from pyodide.code import run_js
    from pyodide.ffi import to_js

    a = [5, 12, 8, 130, 44, 6, 7, 7]
    ajs = to_js(a)

    func = run_js("(a, k) => Array.from(a[k]())")
    for k in ["entries", "keys", "values"]:
        assert func(a, k).to_py() == func(ajs, k).to_py()


@run_in_pyodide
def test_pyproxy_of_list_find(selenium):
    from pyodide.code import run_js
    from pyodide.ffi import to_js

    a = [5, 12, 8, 130, 44, 6, 7, 7]
    ajs = to_js(a)

    func = run_js("(a, k) => a[k](element => element > 10)")
    for k in ["find", "findIndex"]:
        assert func(a, k) == func(ajs, k)


@run_in_pyodide
def test_pyproxy_of_list_sort(selenium):
    # from
    # https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/Array/sort#creating_displaying_and_sorting_an_array
    # Yes, JavaScript sort is weird.
    from pyodide.code import run_js

    stringArray = ["Blue", "Humpback", "Beluga"]
    numberArray = [40, None, 1, 5, 200]
    numericStringArray = ["80", "9", "700"]
    mixedNumericArray = ["80", "9", "700", 40, 1, 5, 200]

    run_js("globalThis.compareNumbers = (a, b) => a - b")

    assert run_js("((a) => a.join())")(stringArray) == "Blue,Humpback,Beluga"
    assert run_js("((a) => a.sort())")(stringArray) is stringArray
    assert stringArray == ["Beluga", "Blue", "Humpback"]

    assert run_js("((a) => a.join())")(numberArray) == "40,,1,5,200"
    assert run_js("((a) => a.sort())")(numberArray) == [1, 200, 40, 5, None]
    assert run_js("((a) => a.sort(compareNumbers))")(numberArray) == [
        1,
        5,
        40,
        200,
        None,
    ]

    assert run_js("((a) => a.join())")(numericStringArray) == "80,9,700"
    assert run_js("((a) => a.sort())")(numericStringArray) == ["700", "80", "9"]
    assert run_js("((a) => a.sort(compareNumbers))")(numericStringArray) == [
        "9",
        "80",
        "700",
    ]

    assert run_js("((a) => a.join())")(mixedNumericArray) == "80,9,700,40,1,5,200"
    assert run_js("((a) => a.sort())")(mixedNumericArray) == [
        1,
        200,
        40,
        5,
        "700",
        "80",
        "9",
    ]
    assert run_js("((a) => a.sort(compareNumbers))")(mixedNumericArray) == [
        1,
        5,
        "9",
        40,
        "80",
        200,
        "700",
    ]


@run_in_pyodide
def test_pyproxy_of_list_reverse(selenium):
    from pyodide.code import run_js
    from pyodide.ffi import to_js

    a = [3, 2, 4, 1, 5]
    ajs = to_js(a)

    func = run_js("((a) => a.reverse())")
    assert func(a) is a
    func(ajs)
    assert ajs.to_py() == a


@pytest.mark.parametrize(
    "func",
    [
        'splice(2, 0, "drum")',
        'splice(2, 0, "drum", "guitar")',
        "splice(3, 1)",
        'splice(2, 1, "trumpet")',
        'splice(0, 2, "parrot", "anemone", "blue")',
        "splice(2, 2)",
        "splice(-2, 1)",
        "splice(2)",
        "splice()",
    ],
)
@run_in_pyodide
def test_pyproxy_of_list_splice(selenium, func):
    from pyodide.code import run_js
    from pyodide.ffi import to_js

    a = ["angel", "clown", "mandarin", "sturgeon"]
    ajs = to_js(a)

    func = run_js(f"((a) => a.{func})")
    assert func(a).to_py() == func(ajs).to_py()
    assert a == ajs.to_py()


@run_in_pyodide
def test_pyproxy_of_list_push(selenium):
    from pyodide.code import run_js
    from pyodide.ffi import to_js

    a = [4, 5, 6]
    ajs = to_js(a)

    func = run_js("(a) => a.push(1, 2, 3)")
    assert func(a) == func(ajs)
    assert ajs.to_py() == a

    a = [4, 5, 6]
    ajs = to_js(a)
    func = run_js(
        """
        (a) => {
            a.push(1);
            a.push(2);
            return a.push(3);
        }
        """
    )
    assert func(a) == func(ajs)
    assert ajs.to_py() == a


@run_in_pyodide
def test_pyproxy_of_list_pop(selenium):
    from pyodide.code import run_js
    from pyodide.ffi import to_js

    func = run_js("((a) => a.pop())")

    for a in [
        [],
        ["broccoli", "cauliflower", "cabbage", "kale", "tomato"],
    ]:
        ajs = to_js(a)
        assert func(a) == func(ajs)
        assert ajs.to_py() == a


@run_in_pyodide
def test_pyproxy_of_list_shift(selenium):
    from pyodide.code import run_js
    from pyodide.ffi import to_js

    a = ["Andrew", "Tyrone", "Paul", "Maria", "Gayatri"]
    ajs = to_js(a)

    func = run_js(
        """
        (a) => {
            let result = [];
            while (typeof (i = a.shift()) !== "undefined") {
                result.push(i);
            }
            return result;
        }
        """
    )
    assert func(a).to_py() == func(ajs).to_py()
    assert a == []
    assert ajs.to_py() == []


@run_in_pyodide
def test_pyproxy_of_list_unshift(selenium):
    from pyodide.code import run_js
    from pyodide.ffi import to_js

    a = [4, 5, 6]
    ajs = to_js(a)

    func = run_js("(a) => a.unshift(1, 2, 3)")
    assert func(a) == func(ajs)
    assert ajs.to_py() == a

    a = [4, 5, 6]
    ajs = to_js(a)
    func = run_js(
        """
        (a) => {
            a.unshift(1);
            a.unshift(2);
            return a.unshift(3);
        }
        """
    )
    assert func(a) == func(ajs)
    assert ajs.to_py() == a


@pytest.mark.parametrize(
    "func",
    [
        "copyWithin(-2)",
        "copyWithin(0, 3)",
        "copyWithin(0, 3, 4)",
        "copyWithin(-2, -3, -1)",
    ],
)
@run_in_pyodide
def test_pyproxy_of_list_copyWithin(selenium, func):
    from pyodide.code import run_js
    from pyodide.ffi import to_js

    a = ["a", "b", "c", "d", "e"]
    ajs = to_js(a)
    func = run_js(f"(a) => a.{func}")
    assert func(a) is a
    func(ajs)
    assert a == ajs.to_py()


@pytest.mark.parametrize(
    "func",
    [
        "fill(0, 2, 4)",
        "fill(5, 1)",
        "fill(6)",
    ],
)
@run_in_pyodide
def test_pyproxy_of_list_fill(selenium, func):
    from pyodide.code import run_js
    from pyodide.ffi import to_js

    a = ["a", "b", "c", "d", "e"]
    ajs = to_js(a)
    func = run_js(f"(a) => a.{func}")
    assert func(a) is a
    func(ajs)
    assert a == ajs.to_py()


def test_pyproxy_instanceof_function(selenium):
    weird_function_shim = ""
    if selenium.browser in ["firefox", "node"]:
        # A hack to make the test work: In node and firefox this test fails. But
        # I can't reproduce the failure in a normal browser / outside of the
        # test suite. The trouble seems to be that the value of
        # `globalThis.Function` changes its identity from when we define
        # `PyProxyFunction` to when we execute this test. So we store `Function`
        # on `pyodide._api.tests` so we can retrieve the original value of it
        # for the test. This is nonsense but because the failure only occurs in
        # the test suite and not in real life I guess it's okay????
        # Also, no clue how node and firefox are affected but not Chrome.
        weird_function_shim = "let Function = pyodide._api.tests.Function;"

    selenium.run_js(
        f"""
        {weird_function_shim}
        """
        """
        const pyFunc_0 = pyodide.runPython(`
            lambda: print("zero")
        `);

        const pyFunc_1 = pyodide.runPython(`
            def foo():
                print("two")
            foo
        `);

        const pyFunc_2 = pyodide.runPython(`
            class A():
                def a(self):
                    print("three") # method from class
            A.a
        `);

        const pyFunc_3 = pyodide.runPython(`
            class B():
                def __call__(self):
                    print("five (B as a callable instance)")

            b = B()
            b
        `);

        assert(() => pyFunc_0 instanceof Function);
        assert(() => pyFunc_0 instanceof pyodide.ffi.PyProxy);
        assert(() => pyFunc_0 instanceof pyodide.ffi.PyCallable);

        assert(() => pyFunc_1 instanceof Function);
        assert(() => pyFunc_1 instanceof pyodide.ffi.PyProxy);
        assert(() => pyFunc_1 instanceof pyodide.ffi.PyCallable);

        assert(() => pyFunc_2 instanceof Function);
        assert(() => pyFunc_2 instanceof pyodide.ffi.PyProxy);
        assert(() => pyFunc_2 instanceof pyodide.ffi.PyCallable);

        assert(() => pyFunc_3 instanceof Function);
        assert(() => pyFunc_3 instanceof pyodide.ffi.PyProxy);
        assert(() => pyFunc_3 instanceof pyodide.ffi.PyCallable);

        d = pyodide.runPython("{}");
        assert(() => !(d instanceof Function));
        assert(() => !(d instanceof pyodide.ffi.PyCallable));
        assert(() => d instanceof pyodide.ffi.PyProxy);
        assert(() => d instanceof pyFunc_0.constructor);
        assert(() => pyFunc_0 instanceof d.constructor);

        for(const p of [pyFunc_0, pyFunc_1, pyFunc_2, pyFunc_3, d])  {
            p.destroy();
        }
        """
    )


def test_pyproxy_callable_prototype(selenium):
    result = selenium.run_js(
        """
        const o = pyodide.runPython("lambda:None");
        const res = Object.fromEntries(Reflect.ownKeys(Function.prototype).map(k => [k.toString(), k in o]));
        o.destroy();
        return res;
        """
    )
    subdict = {
        "length": False,
        "name": False,
        "arguments": False,
        "caller": False,
        "apply": True,
        "bind": True,
        "call": True,
        "Symbol(Symbol.hasInstance)": True,
    }
    filtered_result = {k: v for (k, v) in result.items() if k in subdict}
    assert filtered_result == subdict


@pytest.mark.skip_pyproxy_check
def test_automatic_coroutine_scheduling(selenium):
    res = selenium.run_js(
        """
        function d(x) {
            if(x && x.destroy) {
                x.destroy();
            }
        }

        d(pyodide.runPython(`
            l = []
            async def f(n):
                l.append(n)

            def g(n):
                return f(n)

            async def h(n):
                return f(n)

            f(1)
        `));
        const f = pyodide.globals.get("f");
        const g = pyodide.globals.get("g");
        const h = pyodide.globals.get("h");
        f(3);
        d(pyodide.runPython("f(2)"));
        pyodide.runPythonAsync("f(4)");
        d(g(5));
        h(6);
        const l = pyodide.globals.get("l");
        // Wait for the automatically-scheduled coroutines to run. In Node the
        // webloop schedules callbacks with setImmediate (check phase) while the
        // test harness `sleep` uses setTimeout (timers phase), so the two can
        // race under load. Poll a bounded number of event-loop turns until the
        // expected results have been collected instead of assuming a fixed
        // number of turns is enough.
        for (let i = 0; i < 100 && l.length < 3; i++) {
            await sleep(0);
        }
        const res = l.toJs();
        for(let p of [f, g, l]) {
            p.destroy();
        }
        return res;
        """
    )
    assert res == [3, 4, 6]


@run_in_pyodide
def test_stringify_sequence(selenium):
    from json import loads

    from js import JSON

    l = [1, 2, 3]

    assert loads(JSON.stringify(l)) == l  # pyrefly: ignore[bad-argument-type]
    assert loads(JSON.stringify(tuple(l))) == l  # pyrefly: ignore[bad-argument-type]


@run_in_pyodide
def test_as_json_adaptor_heritability1(selenium):
    from pyodide.code import run_js

    o = [1, 2, {"a": 3, "b": {"c": 4, "d": [1, {"c": 2}]}}]

    f = run_js(
        """
        (o, l) =>  {
            const o2 = o.asJsJson();
            return l.reduce((x, y) => x[y], o2);
        }
        """
    )

    assert f(o, [0]) == 1
    assert f(o, [1]) == 2
    assert f(o, [2, "a"]) == 3
    assert f(o, [2, "b", "c"]) == 4
    assert f(o, [2, "b", "d", 0]) == 1
    assert f(o, [2, "b", "d", 1, "c"]) == 2


@run_in_pyodide
def test_as_json_adaptor_heritability2(selenium):
    from pyodide.code import run_js

    class T1:
        a = {"x": 2}

    class T2:
        a = {"x": 2}

        def __getitem__(self, key):
            return {"y": 3}

    o = [T1(), T2()]

    f = run_js(
        """
        (o) => {
            const x = o.asJsJson();
            const x0 = x[0];
            const x1 = x[1];
            const x1a = x1.a;
            return pyodide.toPy({
                x0,
                x1,
                xflags: x.$$flags,
                x0flags: x0.$$flags,
                x1flags: x1.$$flags,
                x0a: x0.a,
                x1a,
                x1ay: x1a.y,
            });
        }
        """
    )
    res = f(o)
    assert res["xflags"] & (1 << 16) != 0
    assert res["x0flags"] & (1 << 15) == 0
    assert res["x1flags"] & (1 << 15) != 0
    assert res["x0a"] == {"x": 2}
    assert res["x1a"] == {"y": 3}
    assert res["x1ay"] == 3


@run_in_pyodide
def test_as_json_adaptor_ownkeys(selenium):
    from pyodide.code import run_js

    o = {"c": 7, "x": 99, "z": 29}
    f = run_js("(o) => Reflect.ownKeys(o.asJsJson())")
    assert set(f(o)) == set(o.keys())

    d = {
        1: "int",
        "1": "string",
        2: "int",
        "3": "string",
        "items": "some value",
        "$dollar": 8,
        "$$dollar": 9,
        (1, 2, 3): 12,
    }
    assert set(f(d)) == {"$$dollar", "$dollar", "1", "2", "3", "items"}


@run_in_pyodide
def test_as_json_adaptor_get(selenium):
    from pyodide.code import run_js

    o = {0: "a", "1": "b", "3c": 4}

    assert run_js("(o) => o.asJsJson()['']")(o) is None

    assert run_js("(o) => o.asJsJson()[0]")(o) == "a"
    assert run_js("(o) => o.asJsJson()['0']")(o) == "a"
    assert run_js("(o) => o.asJsJson().get(0)")(o) == "a"
    assert run_js("(o) => o.asJsJson().get('0')")(o) is None

    assert run_js("(o) => o.asJsJson()[1]")(o) == "b"
    assert run_js("(o) => o.asJsJson()['1']")(o) == "b"
    assert run_js("(o) => o.asJsJson().get(1)")(o) is None
    assert run_js("(o) => o.asJsJson().get('1')")(o) == "b"

    assert run_js("(o) => o.asJsJson()['3c']")(o) == 4


@run_in_pyodide
def test_as_json_adaptor_set(selenium):
    from pyodide.code import run_js

    o = {}

    run_js(
        """
        (o) => {
            x = o.asJsJson();
            x.a = 1;
            x[2] = 3;
            x["4"] = 5;
            x.b5 = "c";
            x[""] = 6;
            assert(() => (typeof x[0] == "undefined"));
        }
        """
    )(o)

    assert o == {"a": 1, 2: 3, 4: 5, "b5": "c", "": 6}
    assert "2" not in o
    assert "4" not in o


@pytest.mark.parametrize(
    "o",
    [
        [7],
        [[7]],
        {"c": 7},
        {"c": [7]},
        [1, {"c": 2}],
        [1, 2, {"a": 3, "b": {"c": 4, "d": [1, {"c": 2}]}}],
    ],
)
@run_in_pyodide
def test_as_json_adaptor_stringify(selenium, o):
    from json import loads

    from pyodide.code import run_js

    f = run_js("(o) => JSON.stringify(o.asJsJson())")
    assert loads(f(o)) == o


@run_in_pyodide
def test_pyproxy_dict(selenium):
    from pyodide.code import run_js

    get = run_js("(d, key) => d[key]")
    d = {
        1: "int",
        "1": "string",
        2: "int",
        "3": "string",
        "items": "some value",
        "$dollar": 8,
        "$$dollar": 9,
        (1, 2, 3): 12,
    }
    assert get(d, 1) == "string"
    assert get(d, 2) == "int"
    assert len(list(get(d, "items")())) == 8
    assert get(d, "$dollar") == 8
    assert get(d, "$$dollar") == 9
    run_js("(d) => console.log(Reflect.ownKeys(d))")(d)
    keys = set(
        run_js("(d) => Reflect.ownKeys(d).filter(x => typeof x !== 'symbol')")(d)
    )
    assert keys >= {"1", "2", "keys", "values", "items", "$dollar", "$$dollar"}
    set_ = run_js("(d, key, value) => d[key] = value")
    assert set_(d, 1, 7)
    assert d["1"] == 7
    assert d[1] == "int"
    assert set_(d, 2, 99)
    assert d[2] == 99
    assert "2" not in d
    assert set_(d, 3, 27)
    assert d["3"] == 27
    assert 3 not in d
    delete = run_js("(d, key, value) => delete d[key]")
    assert delete(d, 1)
    assert 1 in d
    assert "1" not in d
    assert delete(d, 1)
    assert 1 not in d
    assert "1" not in d
    delete(d, 1)
    delete(d, 2)
    assert 2 not in d
    delete(d, 3)
    assert "3" not in d


@pytest.mark.xfail_browsers(safari="No support for Symbol.dispose yet")
def test_pyproxy_using(selenium):
    selenium.run_js(
        """
        function f() {
            using x = pyodide.runPython("{'a': 2}");
            assert(() => x.a == 2);
        }
        f();
        """
    )


@run_in_pyodide
def test_pyproxy_flags_after_type_modified(selenium):
    # The flags of a PyProxy are cached per type. Make sure that the cache is
    # invalidated when the class or one of its bases is modified.
    from pyodide.code import run_js

    has_length = run_js("(p) => p instanceof pyodide.ffi.PyProxyWithLength")

    class A:
        pass

    class B(A):
        pass

    assert not has_length(A())
    assert not has_length(B())

    A.__len__ = lambda self: 3
    assert has_length(A())
    assert has_length(B())

    del A.__len__
    assert not has_length(A())
    assert not has_length(B())


@run_in_pyodide
def test_pyproxy_mutable_sequence_instanceof(selenium):
    from collections.abc import MutableSequence, Sequence

    from pyodide.code import run_js

    is_sequence = run_js("(p) => p instanceof pyodide.ffi.PySequence")
    is_mutable_sequence = run_js("(p) => p instanceof pyodide.ffi.PyMutableSequence")

    # A list is a mutable sequence
    assert is_sequence([1, 2])
    assert is_mutable_sequence([1, 2])

    # A tuple and a range are immutable sequences
    for seq in [(1, 2), range(2)]:
        assert isinstance(seq, Sequence)
        assert not isinstance(seq, MutableSequence)
        assert is_sequence(seq)
        assert not is_mutable_sequence(seq)

    # Not a sequence
    assert not is_sequence({1: 2})
    assert not is_mutable_sequence({1: 2})


@run_in_pyodide
def test_pyproxy_instanceof_revoked_proxy(selenium):
    # `instanceof` on a revoked Proxy throws by default, but PyProxy's
    # Symbol.hasInstance returns false, like the other PyProxy classes.
    from pyodide.code import run_js

    assert run_js(
        """
        const p = Proxy.revocable({}, {});
        p.revoke();
        [
            p.proxy instanceof pyodide.ffi.PyProxy,
            p.proxy instanceof pyodide.ffi.PySequence,
        ]
        """
    ).to_py() == [False, False]


@run_in_pyodide
def test_pyproxy_attrs_many_names(selenium):
    # PyProxy caches the Python strings for attribute names up to a limit.
    # Check that attribute access still works for names beyond that limit.
    from types import SimpleNamespace

    from pyodide.code import run_js

    names = [f"attr_{i}" for i in range(2000)] + ["ünïcödé", "名前", "😀"]
    o = SimpleNamespace(**{name: i for i, name in enumerate(names)})
    values = run_js(
        """
        (o, names) => {
            const values = [];
            for (let round = 0; round < 2; round++) {
                for (const name of names) {
                    values.push(name in o, o[name]);
                }
            }
            for (const name of names) {
                o[name] = name;
            }
            for (const name of names.slice(0, 1000)) {
                delete o[name];
            }
            return values;
        }
        """
    )(o, names)
    expected = [x for i in range(len(names)) for x in (True, i)]
    assert values.to_py() == expected * 2
    for name in names[:1000]:
        assert not hasattr(o, name)
    for name in names[1000:]:
        assert getattr(o, name) == name
