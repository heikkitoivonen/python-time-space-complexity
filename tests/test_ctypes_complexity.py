"""Tests for docs/stdlib/ctypes.md.

The page prices what `ctypes` itself adds to a C call or a C object: argument
conversion, caches, and copies between C memory and Python objects. Almost all
of it is settled by observation - identity for the caches, a counting
`from_param` for per-argument conversion, mutation through one object seen
from another for sharing - and the copies by traced allocation, which
separates an O(1) view from an O(n) copy by orders of magnitude. Only the
structure-layout bound needs a stopwatch.

Measurement scope:

* Caches are identity checks: `lib.name`, `cdll.<name>`, `c_int * n`,
  `ARRAY()`, `POINTER()` and `CFUNCTYPE()` return the same object twice;
  `lib['name']`, `LoadLibrary()` and `PYFUNCTYPE()` return a new one. Array
  types of 10 and 10,000,000 elements are both built with a traced peak under
  20 KB, where an instance of the larger one peaks over 10 MB.
* Per-argument conversion is a `from_param` counter on a prototype of 1, 4
  and 16 arguments: exactly one call per argument per call, on each of two
  calls. Setting `argtypes` is shown to inspect every entry by placing the
  one without `from_param` sixth. `errcheck` records one result per call.
* `c_char_p(bytes)` keeps the same `bytes` object and its construction peak
  stays under 2 KB for a 1,000,000-byte value; `c_wchar_p(str)` and
  `c_wchar_p.from_param(str)` both peak over 1 MB for a 1,000,000-character
  string, `from_param()` on each of two passes, and under 20 KB for 10
  characters, while `from_param()` of a
  1,000,000-character unicode buffer peaks under 20 KB. `.value` returns an equal but
  new object, with a peak that grows more than 100x from 1,000 to 1,000,000
  bytes; `string_at()` and `.raw` the same.
* Sharing is mutation through one object observed from the other:
  `from_buffer()`, `memoryview_at()` (3.14+), `from_address()`, `cast()`, a
  pointer's `contents`, and array or structure fields and elements; copies
  are the same mutation not observed, for `from_buffer_copy()` and for a
  structure assigned into an array element or a structure field. The
  view-returning operations peak under 20 KB over a 10,000,000-byte object,
  `from_buffer_copy()` over 10 MB. `pointer()`, `cast()` and `c_char_p()`
  record what they keep alive in `_objects`.
* `memmove()` and `memset()` over 10,000,000 bytes peak under 20 KB.
* `resize()` grows `sizeof()` and preserves the old bytes, leaves `len()`
  alone, and raises `ValueError` below the type's size.
* Definition time, with the collector paused, at 64 and 4,096 `c_int`
  fields: the 64x step predicts x64 if linear and x4,096 if quadratic.
  Names have a fixed width of 4,096 ASCII characters, prepared outside the
  timer, to make format copying dominate per-field setup before 3.14.
  `Structure` is asserted over x512 before 3.14 and under x512 from 3.14;
  `Union` stays under x512 on every version. The threshold is eight times
  the linear prediction and one eighth of the quadratic prediction.
  On aarch64, `Structure` gives x4,724 on 3.11.17 and x117 on 3.14.7;
  `Union` gives x17 and x39 on those versions.
  The pre-3.14 cost is each field re-copying
  the growing buffer-format string (CPython 3.11 Modules/_ctypes/stgdict.c).
  Name width is held fixed, not measured as an independent dimension. The
  definition's space is its f `CField` descriptors, one per field, asserted by count.
* An anonymous member of 100 fields is asserted to give the outer structure
  a descriptor for each of them.
* `SetPointerType()` completes an incomplete pointer to a self-referencing
  structure; on 3.13 and 3.14 it is asserted to warn `DeprecationWarning`,
  and from 3.15 to be absent.
* `byref()` is asserted to return something that is not a `_Pointer`, and
  the byte-order classes by the bytes they produce. `CField` attributes
  (3.14+), `_align_` (3.13+), `c_time_t` (3.12+)
  and the complex types (3.14+) are guarded on `sys.version_info` or
  `hasattr`.
* A call's n term is traced allocation at two sizes 1,000x apart, peaking
  over the larger size and over 100x the smaller peak: a `c_char_p` and a
  `c_wchar_p` result of 1,000 and 1,000,000 characters, returned by
  `strchr()` and `wcschr()`; a `str` of those lengths passed to `wcslen()`
  without `argtypes`; and an array of those sizes that a `paramflags`
  prototype over `memset()` creates as its output parameter. A structure of
  100 and 100,000 bytes passed by value to a callback peaks over 190,000
  bytes at the larger size, the call's copy and the callback's, and a write
  to the one received leaves the original alone. A callback given a
  1,000,000-character buffer as `c_char_p` or `c_wchar_p` builds the string,
  where `from_param()` of the buffer peaks under 20 KB.
* `_CFuncPtr.__call__()` returns what the call does. `bool()` is false for a
  prototype instance built without arguments and true for a callback and a
  library function; `repr()` is the type name and `id()` of the object; its
  buffer is `sizeof(c_void_p)` bytes holding the C function's address.
* `find_library()` is observed, on Linux, to start at least one subprocess
  per call and to start them again on the second call with the same name.
  `dllist()` (3.14+) is asserted to list the C library on Linux.
* The dunder rows are observations. `CDLL.__getattr__` and
  `LibraryLoader.__getitem__` are seen storing what they build in the
  library's or loader's `__dict__`. `repr()` of a `c_char_p` and a
  `c_wchar_p` over a 100,000-character string is the type and address,
  peaking under 2 KB; `py_object.__repr__` calls a counting `__repr__` once.
  `bool()` is false for `c_int(0)` and a NULL `c_char_p` and true for
  `c_double(-0.0)` and `c_char_p(b"")`. `__ctypes_from_outparam__()` returns
  the value of a `c_int` and a `c_char_p`, and the object itself for a
  `c_int` subclass, a structure, an array and a pointer; a `paramflags`
  prototype over `modf()` calls a counting override once for its one output
  parameter. For each of the 13 byte-order types the interpreter has, the
  native-order twin is the type itself and the other has the same `_type_`
  and size and, for the integer and float types, the bytes of `1` reversed;
  `c_bool` has no twins before 3.14, and a `c_bool` field in a structure of
  the non-native order raises `TypeError` before 3.14 and stores one byte
  from 3.14. `LibraryLoader`, `Array` and, from 3.14, `py_object`
  subscript to a `types.GenericAlias`.
* Array slice assignment writes in place, raises `ValueError` for a
  sequence of another length, and peaks under 20 KB for a 1,000,000-element
  `c_int` slice from a list; a 1,000-element `c_char_p` slice keeps the
  very `bytes` objects it was given in `_objects`. Storing a `str` in a
  `c_wchar_p` field, element or slice, or through a pointer, peaks over 1 MB
  for 1,000,000 characters and under 20 KB for 10, and reads back equal;
  reading one from a field, an element or through a pointer peaks the same
  way, and two reads of the 1,000,000-character string give two objects. A
  pointer slice raises `ValueError` without a stop, is a list, `bytes` or
  `str` by element type, and peaks over 1 MB for a 1,000,000-byte read.
  Deleting an array item, a pointer item and a field raises `TypeError`;
  `bool()` of a NULL pointer is false. `CField.__repr__` ends with the type,
  an offset of 8 and a size of 1 for a `c_byte` after a `c_double`; on the
  class, `__get__` returns the descriptor.
* `__reduce__()` returns the type, the instance `__dict__` itself and the
  bytes; its peak is over 1 MB for a 1,000,000-byte array and over 100x the
  peak for a 1,000-byte one. `copy.copy()`, `copy.deepcopy()` and a pickle
  round trip of a structure each carry its fields and an instance attribute,
  live at another address, and take a write the original does not see.
  `pickle.dumps()` and `copy.copy()` raise `ValueError` for a pointer,
  a function pointer, `c_char_p`, `c_wchar_p`, `c_void_p`, `py_object`, a structure with a
  `c_char_p` field, a union with a `c_void_p` field and an array of
  `c_char_p`. `__setstate__()` on a `c_int` laid over a larger `bytearray`
  keeps the object's address, leaves the four bytes after it zero when given
  four more, keeps an existing attribute and adds the new one; over
  10,000,000 bytes it peaks under 20 KB. `hash()` raises `TypeError` for a
  simple value, a structure, an array, a pointer and a function pointer; a `c_int` subclass that
  defines `__hash__` hashes.
* `memoryview()` of a simple value, an array, a structure and a union is
  writable, as long as the object, and a write through it is seen at the
  object's address; a view of a 10,000,000-byte array peaks under 20 KB. A
  pointer's view is `sizeof(c_void_p)` bytes holding the target's address.
  From 3.12, a write through `__buffer__(0)`, on those four, on a pointer
  and on a function pointer, is seen at the object's address; on 3.11, `Structure` has no
  `__buffer__` and `memoryview()` still works.
* `get_errno()` reads the errno a `use_errno=True` call to `close(-1)` left,
  and `set_errno()` returns the previous value.
* Every fenced Python block runs in its own subprocess with warnings as
  errors, and a mutated assertion in one of them is asserted to fail.

Not settled here:

* The dynamic loader's cost in `CDLL()`, `in_dll()` and first attribute
  access, and the cost of the C function a call reaches, are outside every
  bound by definition.
* O(t) for `find_library()` is read from Lib/ctypes/util.py: it reads each
  helper program's whole output and runs one regex over it. The output size
  is not varied. O(d) for `dllist()` is read from the same file: one callback
  per library that `dl_iterate_phdr` reports.
* That `PyDLL` functions keep the GIL, and `CDLL` functions release it, is
  read from the function flags in Lib/ctypes/__init__.py; no test observes
  the GIL. A `PyDLL` call to `PyErr_SetString` is asserted to raise.
* The n term of a call for a structure returned by value is read from
  `GetResult` in Modules/_ctypes/callproc.c. An argument is priced as the
  value it converts to: `ConvParam` there follows a chain of objects whose
  `_as_parameter_` is another such object, one step each, and no chain is
  measured.
* That a callback costs one Python call per invocation from C is the
  structure of the thunk; the example asserts qsort sorts through it, not how
  many comparisons a particular libc makes.
* On Windows, a COM method object (a prototype built from a vtable index)
  has a `repr()` that gives its offset too and is always true
  (`PyCFuncPtr_repr` and `PyCFuncPtr_bool` in Modules/_ctypes/_ctypes.c).
* Windows-only rows. The tests for `windll` and `WinDLL` caching,
  `WINFUNCTYPE` caching, `set_last_error`, `WinError` and `FormatError` are
  guarded on `sys.platform == "win32"` and skip on every run this project
  performs. `OleDLL`, `oledll`, `HRESULT`, `GetLastError`,
  `get_last_error`, `COMError`, `CopyComPointer`, `DllCanUnloadNow`,
  `DllGetClassObject` and `util.find_msvcrt` are priced from the official
  documentation and Lib/ctypes/__init__.py. None of these rows is verified
  here.
* `ctypes.wintypes` imports on every platform, so its rows run everywhere:
  each structure is a `Structure` subclass whose instance is zero-filled and
  `sizeof()` its type, each `LP`/`P` name is the cached `POINTER()` of its
  `_type_`, `VARIANT_BOOL` is a two-byte simple type distinct from `c_short`
  whose `repr()` shows its value, and `RGB(1, 2, 3)` is `0x030201`. The
  field widths are the platform's, so sizes are not asserted.
* `ctypes.macholib` is the macOS library-search helper behind
  `find_library()` there, not a documented API, and `ctypes.util.test` is a
  self-test; neither is priced.
* That `CField.__get__` and `__set__` on an instance are the field read and
  write the `s.field` row prices is the descriptor protocol; they are not
  timed apart from it. The instance `__dict__` in `__reduce__()` is a
  reference, so its entries are priced by `copy` and `pickle`, not here; the
  O(1) per entry of `__setstate__()` is `PyDict_Update`. The O(n) time of
  array slice assignment is the per-element loop in `Array_ass_subscript`
  (Modules/_ctypes/_ctypes.c), and of a pointer slice either that loop or
  one bulk copy for a contiguous character slice, in `Pointer_subscript`;
  only their space is measured. That names count as O(1) is the page's cost
  model; no name length is varied.
* Dimensions held fixed: element types beyond `c_int`, `c_char` and
  `c_uint8`; bit fields; `_pack_` and `_layout_` values; nested structure
  depth; callback argument counts beyond 16.
"""

from __future__ import annotations

import copy
import ctypes
import ctypes.util
import ctypes.wintypes
import gc
import os
import pathlib
import pickle
import re
import subprocess
import sys
import textwrap
import time
import tracemalloc
import types
from collections.abc import Callable
from typing import Any

import pytest

PAGE = pathlib.Path(__file__).parent.parent / "docs" / "stdlib" / "ctypes.md"
EXPECTED_BLOCKS = 12

POSIX = pytest.mark.skipif(sys.platform == "win32", reason="CDLL(None) is Unix-only")
LINUX = pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Linux libc and ldconfig")
WINDOWS = pytest.mark.skipif(sys.platform != "win32", reason="Windows-only API")


def best_ns(func: Callable[[], Any], repeats: int = 5) -> float:
    """Fastest of `repeats` runs, in nanoseconds, with the collector paused."""
    best: float | None = None
    for _ in range(repeats):
        gc.collect()
        gc.disable()
        try:
            start = time.perf_counter_ns()
            func()
            elapsed = time.perf_counter_ns() - start
        finally:
            gc.enable()
        best = elapsed if best is None else min(best, elapsed)
    assert best is not None
    return best


def peak_bytes(func: Callable[[], Any]) -> int:
    """Peak traced allocation while func runs."""
    tracemalloc.start()
    try:
        func()
        return tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()


def libc() -> ctypes.CDLL:
    return ctypes.CDLL(None)


class Tracked(ctypes.c_int):
    """A `c_int` whose `from_param` records every conversion."""

    conversions: list[Any] = []

    @classmethod
    def from_param(cls, value: Any) -> ctypes.c_int:
        cls.conversions.append(value)
        return ctypes.c_int(value)


@POSIX
class TestLibrariesAndFunctionsAreCachedByAttribute:
    """`cdll.<name>` and `lib.name` cache; `LoadLibrary()` and `lib['name']`
    build a new object every time."""

    def test_attribute_access_caches_the_function(self) -> None:
        lib = libc()

        assert lib.strlen is lib.strlen

    def test_indexing_builds_a_new_function_each_time(self) -> None:
        lib = libc()

        assert lib["strlen"] is not lib["strlen"]
        assert lib["strlen"].__name__ == "strlen"

    @LINUX
    def test_the_loader_caches_by_attribute_and_indexing(self) -> None:
        loader = ctypes.LibraryLoader(ctypes.CDLL)

        first = loader["libc.so.6"]

        assert loader["libc.so.6"] is first
        assert getattr(loader, "libc.so.6") is first

    @LINUX
    def test_load_library_builds_a_new_one_each_time(self) -> None:
        assert ctypes.cdll.LoadLibrary("libc.so.6") is not ctypes.cdll.LoadLibrary("libc.so.6")

    def test_indexed_functions_keep_their_own_argtypes(self) -> None:
        lib = libc()
        first, second = lib["labs"], lib["labs"]

        first.argtypes = [ctypes.c_long]

        assert second.argtypes is None

    def test_handle_and_name(self) -> None:
        lib = libc()

        assert lib._name is None  # noqa: SLF001
        assert isinstance(lib._handle, int)  # noqa: SLF001

    def test_pythonapi_is_a_pydll(self) -> None:
        function = ctypes.pythonapi.PyLong_FromLong
        function.argtypes = [ctypes.c_long]
        function.restype = ctypes.py_object

        assert isinstance(ctypes.pythonapi, ctypes.PyDLL)
        assert function(12345) == 12345

    def test_a_pydll_raises_the_pending_exception(self) -> None:
        function = ctypes.pythonapi.PyErr_SetString
        function.argtypes = [ctypes.py_object, ctypes.c_char_p]
        function.restype = None

        with pytest.raises(ValueError, match="boom"):
            function(ValueError, b"boom")

    def test_the_mode_flags(self) -> None:
        assert ctypes.DEFAULT_MODE in (ctypes.RTLD_LOCAL, ctypes.RTLD_GLOBAL)
        assert ctypes.RTLD_LOCAL != ctypes.RTLD_GLOBAL


@LINUX
class TestFindLibraryRunsProgramsEveryCall:
    """`find_library(name)` | O(t): it runs helper programs and caches nothing."""

    def test_each_call_starts_a_subprocess(self, monkeypatch: pytest.MonkeyPatch) -> None:
        started: list[Any] = []
        original = subprocess.Popen

        class CountingPopen(original):  # type: ignore[misc, valid-type]
            def __init__(self, *args: Any, **kwargs: Any) -> None:
                started.append(args[0] if args else kwargs.get("args"))
                super().__init__(*args, **kwargs)

        monkeypatch.setattr(subprocess, "Popen", CountingPopen)

        first = ctypes.util.find_library("c")
        after_first = len(started)
        second = ctypes.util.find_library("c")

        assert first == second
        assert after_first >= 1
        assert len(started) > after_first, "the second call started no process"

    @pytest.mark.skipif(sys.version_info < (3, 14), reason="added in 3.14")
    def test_dllist_lists_the_loaded_libraries(self) -> None:
        libraries = ctypes.util.dllist()  # type: ignore[attr-defined]

        assert isinstance(libraries, list)
        assert any("libc" in os.path.basename(name) for name in libraries)


class TestConversionIsPerArgumentPerCall:
    """Calling a foreign function | O(a): each `argtypes` entry's
    `from_param()` runs once on its argument at every call."""

    @pytest.fixture(autouse=True)
    def _clear(self) -> None:
        Tracked.conversions.clear()

    @pytest.mark.parametrize("arity", [1, 4, 16])
    def test_one_conversion_per_argument_per_call(self, arity: int) -> None:
        prototype = ctypes.CFUNCTYPE(ctypes.c_int, *[Tracked] * arity)
        function = prototype(lambda *args: len(args))

        assert function(*range(arity)) == arity
        assert len(Tracked.conversions) == arity
        function(*range(arity))
        assert len(Tracked.conversions) == 2 * arity

    @POSIX
    def test_setting_argtypes_inspects_every_entry(self) -> None:
        class NoConversion:
            pass

        function = libc()["labs"]

        with pytest.raises(TypeError, match="item 6"):
            function.argtypes = [ctypes.c_long] * 5 + [NoConversion]  # type: ignore[assignment]

    @POSIX
    def test_errcheck_runs_once_per_call(self) -> None:
        seen: list[int] = []
        function = libc()["labs"]
        function.argtypes = [ctypes.c_long]
        function.restype = ctypes.c_long

        def check(result: Any, func: Any, args: Any) -> Any:
            seen.append(result)
            return result

        function.errcheck = check  # type: ignore[assignment]

        assert function(-1) == 1
        function(-2)

        assert seen == [1, 2]

    @POSIX
    def test_restype_none_is_void(self) -> None:
        function = libc()["srand"]
        function.restype = None

        assert function(1) is None

    @POSIX
    def test_an_unconvertible_argument_raises_argument_error(self) -> None:
        function = libc()["labs"]
        function.argtypes = [ctypes.c_long]

        with pytest.raises(ctypes.ArgumentError, match="argument 1"):
            function("x")


class Small(ctypes.Structure):
    _fields_ = [("data", ctypes.c_char * 100)]


class Large(ctypes.Structure):
    _fields_ = [("data", ctypes.c_char * 100_000)]


class TestACallCopiesWhatItPassesByValue:
    """`func(*args)` | O(a + n): n is the bytes of a structure passed by value,
    a string result, or an output parameter the call creates; a callback
    converts its own arguments the same way."""

    @staticmethod
    def _assert_grows(small: Callable[[], Any], large: Callable[[], Any], size: int) -> None:
        small()
        peaks = [peak_bytes(small), peak_bytes(large)]

        assert peaks[1] > size, f"peaks: {peaks}"
        assert peaks[1] > 100 * peaks[0], f"1,000x the bytes: {peaks}"

    @POSIX
    @pytest.mark.parametrize(
        ("name", "restype", "make"),
        [
            ("strchr", ctypes.c_char_p, lambda n: ctypes.create_string_buffer(b"x" * n)),
            ("wcschr", ctypes.c_wchar_p, lambda n: ctypes.create_unicode_buffer("x" * n)),
        ],
    )
    def test_a_string_result_is_converted(
        self, name: str, restype: Any, make: Callable[[int], Any]
    ) -> None:
        find = libc()[name]
        find.argtypes = [ctypes.c_void_p, ctypes.c_int]
        find.restype = restype
        small, large = make(1_000), make(1_000_000)

        assert find(large, ord("x")) == large.value
        self._assert_grows(lambda: find(small, ord("x")), lambda: find(large, ord("x")), 1_000_000)

    @POSIX
    def test_an_untyped_str_argument_is_converted(self) -> None:
        wcslen = libc()["wcslen"]
        wcslen.restype = ctypes.c_size_t
        small, large = "x" * 1_000, "x" * 1_000_000

        assert wcslen(large) == 1_000_000
        self._assert_grows(lambda: wcslen(small), lambda: wcslen(large), 1_000_000)

    @POSIX
    def test_an_output_parameter_is_created_by_the_call(self) -> None:
        def call(size: int) -> Callable[[], Any]:
            kind = ctypes.c_char * size
            prototype = ctypes.CFUNCTYPE(
                ctypes.c_void_p, ctypes.POINTER(kind), ctypes.c_int, ctypes.c_size_t
            )
            memset = prototype(("memset", libc()), ((2, "out"), (1, "byte"), (1, "count")))
            created = memset(ord("z"), 3)
            assert isinstance(created, kind)
            assert created.raw[:4] == b"zzz\x00"
            assert memset(ord("z"), 3) is not created
            return lambda: memset(ord("z"), 3)

        self._assert_grows(call(1_000), call(1_000_000), 1_000_000)

    @pytest.mark.parametrize(
        ("kind", "make"),
        [
            (ctypes.c_char_p, lambda n: ctypes.create_string_buffer(b"x" * n)),
            (ctypes.c_wchar_p, lambda n: ctypes.create_unicode_buffer("x" * n)),
        ],
    )
    def test_a_callback_converts_a_string_argument(
        self, kind: Any, make: Callable[[int], Any]
    ) -> None:
        buffer = make(1_000_000)
        received: list[Any] = []
        callback = ctypes.CFUNCTYPE(None, kind)(received.append)

        shared = peak_bytes(lambda: kind.from_param(buffer))
        peak = peak_bytes(lambda: callback(buffer))

        assert received == [buffer.value]
        assert shared < 20_000, f"from_param(buffer) peaked at {shared}"
        assert peak > 1_000_000, f"the callback peaked at {peak}"

    def test_the_call_and_the_callback_each_copy_a_structure(self) -> None:
        peaks = []
        for kind in (Small, Large):
            received: list[Any] = []
            callback = ctypes.CFUNCTYPE(None, kind)(received.append)
            value = kind(b"abc")
            callback(value)
            received.clear()
            peaks.append(peak_bytes(lambda f=callback, v=value: f(v)))
            assert received[0].data == b"abc"
            received[0].data = b"xyz"
            assert value.data == b"abc"

        assert peaks[1] > 190_000, f"two copies of 100,000 bytes peaked at {peaks[1]}"
        assert peaks[1] > 100 * peaks[0], f"1,000x the bytes: {peaks}"


class TestFunctionPointerDunders:
    """`_CFuncPtr.__call__`, `__bool__`, `__repr__` and its buffer."""

    def test_call_is_the_call(self) -> None:
        function = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_int)(lambda x: x + 1)

        assert function.__call__(2) == function(2) == 3

    def test_bool_is_a_null_check(self) -> None:
        prototype = ctypes.CFUNCTYPE(ctypes.c_int)

        assert prototype(lambda: 0)
        assert not prototype()

    @POSIX
    def test_a_library_function_is_true(self) -> None:
        assert libc().labs

    def test_the_repr_gives_the_type_and_the_object_address(self) -> None:
        function = ctypes.CFUNCTYPE(ctypes.c_int)(lambda: 0)
        shown = re.fullmatch(r"<CFunctionType object at (?:0x)?([0-9A-Fa-f]+)>", repr(function))

        assert shown is not None, repr(function)
        assert int(shown[1], 16) == id(function)
        assert id(function) != ctypes.cast(function, ctypes.c_void_p).value

    def test_the_view_is_the_pointer_not_the_function(self) -> None:
        function = ctypes.CFUNCTYPE(ctypes.c_int)(lambda: 0)
        view = memoryview(function)

        address = ctypes.cast(function, ctypes.c_void_p).value
        assert view.nbytes == ctypes.sizeof(ctypes.c_void_p)
        assert int.from_bytes(view.tobytes(), sys.byteorder) == address


class TestPrototypeCaching:
    """`CFUNCTYPE` is cached by signature; `PYFUNCTYPE` builds a new class."""

    def test_cfunctype_returns_the_same_class(self) -> None:
        assert ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_int) is ctypes.CFUNCTYPE(
            ctypes.c_int, ctypes.c_int
        )

    def test_the_flags_are_part_of_the_key(self) -> None:
        plain = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_int)
        with_errno = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_int, use_errno=True)

        assert plain is not with_errno

    def test_pyfunctype_returns_a_new_class(self) -> None:
        assert ctypes.PYFUNCTYPE(ctypes.c_int) is not ctypes.PYFUNCTYPE(ctypes.c_int)

    def test_a_callback_calls_python(self) -> None:
        calls: list[int] = []
        callback = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_int)(lambda x: calls.append(x) or x)

        assert callback(3) == 3
        assert calls == [3]


class TestStringsCopyOrShare:
    """`c_char_p(bytes)` shares; `c_wchar_p(str)` converts; `.value`,
    `string_at()` and `.raw` build a new object of the bytes they read."""

    def test_c_char_p_keeps_the_bytes_object(self) -> None:
        data = b"x" * 1_000_000

        holder: list[ctypes.c_char_p] = []
        peak = peak_bytes(lambda: holder.append(ctypes.c_char_p(data)))

        assert holder[0]._objects is data  # type: ignore[attr-defined]  # noqa: SLF001
        assert peak < 2_000, f"c_char_p of 1 MB of bytes allocated {peak} bytes"

    def test_c_wchar_p_converts_the_str(self) -> None:
        peaks = [peak_bytes(lambda s=s: ctypes.c_wchar_p(s)) for s in ("x" * 10, "x" * 1_000_000)]

        assert peaks[0] < 20_000
        assert peaks[1] > 1_000_000, f"c_wchar_p peaks: {peaks}"

    def test_a_str_argument_is_converted_at_every_pass(self) -> None:
        text = "x" * 1_000_000

        peaks = [peak_bytes(lambda: ctypes.c_wchar_p.from_param(text)) for _ in range(2)]
        short = peak_bytes(lambda: ctypes.c_wchar_p.from_param("x" * 10))

        assert min(peaks) > 1_000_000, f"from_param(str) peaked at {peaks}"
        assert short < 20_000, f"from_param of 10 characters peaked at {short}"

    @pytest.mark.parametrize(
        "read",
        [
            lambda buffer: ctypes.c_char_p(ctypes.addressof(buffer)).value,
            lambda buffer: ctypes.string_at(buffer),
            lambda buffer: buffer.raw,
            lambda buffer: buffer.value,
        ],
        ids=["c_char_p.value", "string_at", "raw", "value"],
    )
    def test_reading_back_copies_what_it_reads(self, read: Callable[[Any], bytes]) -> None:
        peaks = []
        for size in (1_000, 1_000_000):
            buffer = ctypes.create_string_buffer(b"x" * size)
            assert read(buffer)[:size] == b"x" * size
            peaks.append(peak_bytes(lambda b=buffer: read(b)))

        assert peaks[1] > peaks[0] * 100, f"1,000x the bytes: {peaks}"

    def test_a_unicode_buffer_passes_as_c_wchar_p_without_converting(self) -> None:
        buffer = ctypes.create_unicode_buffer("x" * 1_000_000)

        peak = peak_bytes(lambda: ctypes.c_wchar_p.from_param(buffer))

        assert peak < 20_000, f"from_param(unicode buffer) peaked at {peak}"

    def test_value_is_a_new_object(self) -> None:
        data = b"hello"

        assert ctypes.c_char_p(data).value == data
        assert ctypes.c_char_p(data).value is not data

    def test_value_stops_at_the_nul_and_raw_does_not(self) -> None:
        buffer = ctypes.create_string_buffer(b"ab\x00cd")

        assert buffer.value == b"ab"
        assert buffer.raw == b"ab\x00cd\x00"
        assert ctypes.string_at(buffer) == b"ab"
        assert ctypes.string_at(buffer, 5) == b"ab\x00cd"

    def test_wide_strings(self) -> None:
        buffer = ctypes.create_unicode_buffer("hé")

        assert buffer.value == "hé"
        assert ctypes.wstring_at(buffer) == "hé"
        assert ctypes.c_wchar_p("hé").value == "hé"


class TestSimpleTypes:
    """Simple types are O(1) values; the fixed-width names are aliases."""

    def test_fixed_widths_have_their_width(self) -> None:
        signed = [ctypes.c_byte, ctypes.c_short, ctypes.c_int, ctypes.c_long, ctypes.c_longlong]
        unsigned = [
            ctypes.c_ubyte,
            ctypes.c_ushort,
            ctypes.c_uint,
            ctypes.c_ulong,
            ctypes.c_ulonglong,
        ]
        for kinds, candidates in [
            ((ctypes.c_int8, ctypes.c_int16, ctypes.c_int32, ctypes.c_int64), signed),
            ((ctypes.c_uint8, ctypes.c_uint16, ctypes.c_uint32, ctypes.c_uint64), unsigned),
        ]:
            for kind, size in zip(kinds, (1, 2, 4, 8), strict=True):
                assert ctypes.sizeof(kind) == size
                assert any(kind is candidate for candidate in candidates), kind

    def test_aliases(self) -> None:
        assert ctypes.c_voidp is ctypes.c_void_p
        assert ctypes.c_buffer(b"ab", 4).raw == ctypes.create_string_buffer(b"ab", 4).raw
        assert ctypes.sizeof(ctypes.c_size_t) == ctypes.sizeof(ctypes.c_void_p)
        assert ctypes.sizeof(ctypes.c_ssize_t) == ctypes.sizeof(ctypes.c_void_p)

    def test_values_round_trip(self) -> None:
        number = ctypes.c_int(42)
        number.value = 100

        assert number.value == 100
        assert ctypes.c_double(1.5).value == 1.5
        assert ctypes.c_bool(True).value is True
        assert ctypes.c_char(b"A").value == b"A"
        assert ctypes.c_wchar("é").value == "é"
        assert ctypes.c_double._type_ == "d"  # noqa: SLF001

    def test_py_object_holds_the_object(self) -> None:
        item = object()

        assert ctypes.py_object(item).value is item

    @pytest.mark.skipif(sys.version_info < (3, 12), reason="added in 3.12")
    def test_time_t(self) -> None:
        assert ctypes.sizeof(ctypes.c_time_t) == ctypes.SIZEOF_TIME_T  # type: ignore[attr-defined]

    @pytest.mark.skipif(
        not hasattr(ctypes, "c_double_complex"), reason="3.14+ with libffi complex support"
    )
    def test_complex_types(self) -> None:
        assert ctypes.c_double_complex(1 + 2j).value == 1 + 2j  # type: ignore[attr-defined]
        assert ctypes.c_float_complex(1 + 2j).value == 1 + 2j  # type: ignore[attr-defined]
        assert ctypes.c_longdouble_complex(1 + 2j).value == 1 + 2j  # type: ignore[attr-defined]


class TestArrayTypesAreCachedAndInstancesZeroFilled:
    """`c_int * length` | O(1), cached; an instance is O(n), zero-filled."""

    def test_the_array_type_is_cached(self) -> None:
        kind = ctypes.c_int * 5

        assert ctypes.c_int * 5 is kind
        assert ctypes.ARRAY(ctypes.c_int, 5) is kind  # type: ignore[arg-type]
        assert issubclass(kind, ctypes.Array)
        assert kind._length_ == 5  # noqa: SLF001
        assert kind._type_ is ctypes.c_int  # noqa: SLF001

    def test_the_type_costs_nothing_the_instance_costs_its_bytes(self) -> None:
        small = peak_bytes(lambda: ctypes.c_char * 11)
        large_type = peak_bytes(lambda: ctypes.c_char * 10_000_001)
        kind = ctypes.c_char * 10_000_001
        instance = peak_bytes(kind)

        assert small < 20_000 and large_type < 20_000, (small, large_type)
        assert instance > 10_000_000, f"a 10 MB array instance peaked at {instance}"

    def test_instances_are_zero_filled(self) -> None:
        values = (ctypes.c_int * 5)(10, 20)

        assert list(values) == [10, 20, 0, 0, 0]
        assert bytes(ctypes.create_string_buffer(8)) == b"\x00" * 8

    def test_slices_are_lists_or_bytes(self) -> None:
        assert (ctypes.c_int * 4)(1, 2, 3, 4)[1:3] == [2, 3]
        assert ctypes.create_string_buffer(b"abcd")[1:3] == b"bc"

    def test_create_string_buffer_leaves_room_for_the_nul(self) -> None:
        assert ctypes.sizeof(ctypes.create_string_buffer(b"abc")) == 4
        assert ctypes.sizeof(ctypes.create_string_buffer(b"abc", 10)) == 10
        assert len(ctypes.create_unicode_buffer(7)) == 7


class TestResize:
    """`resize(obj, size)`: grows the memory, keeps the contents, leaves
    `len()` alone, and cannot shrink below the type's size."""

    def test_it_grows_and_keeps_the_contents(self) -> None:
        buffer = ctypes.create_string_buffer(b"abc")

        ctypes.resize(buffer, 1_000)

        assert ctypes.sizeof(buffer) == 1_000
        assert len(buffer) == 4
        assert ctypes.string_at(buffer, 3) == b"abc"

    def test_it_cannot_shrink_below_the_type(self) -> None:
        buffer = ctypes.create_string_buffer(8)

        with pytest.raises(ValueError, match="minimum size"):
            ctypes.resize(buffer, 4)


class Point(ctypes.Structure):
    _fields_ = [("x", ctypes.c_int), ("y", ctypes.c_int)]


class TestStructures:
    """Definition is O(f²) before 3.14 and O(f) from 3.14; an instance is
    O(n); a field is O(1) and an aggregate field is a view."""

    @staticmethod
    def define(fields: list[tuple[str, Any]]) -> type:
        return type("S", (ctypes.Structure,), {"_fields_": fields})

    def test_every_field_gets_a_descriptor(self) -> None:
        kind = self.define([(f"f{index}", ctypes.c_int) for index in range(1_000)])

        descriptors = [getattr(kind, f"f{index}") for index in range(1_000)]

        assert len({id(d) for d in descriptors}) == 1_000
        assert descriptors[999].offset == 999 * ctypes.sizeof(ctypes.c_int)

    @staticmethod
    def definition_ns(base: type, fields: int) -> float:
        names = [(f"f{index:04095d}", ctypes.c_int) for index in range(fields)]
        return best_ns(lambda: type("S", (base,), {"_fields_": names}), repeats=3)

    @classmethod
    def growth(cls, base: type) -> tuple[float, list[float]]:
        """64x the fields: x64 if linear, x4,096 if quadratic."""
        durations = [cls.definition_ns(base, fields) for fields in (64, 4_096)]
        return durations[1] / durations[0], durations

    @pytest.mark.timing
    def test_structure_definition_is_quadratic_before_314_and_linear_after(self) -> None:
        ratio, durations = self.growth(ctypes.Structure)

        if sys.version_info >= (3, 14):
            assert ratio < 512, f"64/4,096 fields: {durations} ns, ratio {ratio}"
        else:
            assert ratio > 512, f"64/4,096 fields: {durations} ns, ratio {ratio}"

    @pytest.mark.timing
    def test_union_definition_is_linear_in_fields(self) -> None:
        ratio, durations = self.growth(ctypes.Union)

        assert ratio < 512, f"64/4,096 fields: {durations} ns, ratio {ratio}"

    def test_an_instance_is_zero_filled_and_costs_its_bytes(self) -> None:
        big = self.define([("data", ctypes.c_char * 10_000_000)])
        small = self.define([("data", ctypes.c_char * 10)])

        assert bytes(small()) == b"\x00" * 10
        assert peak_bytes(big) > 10_000_000
        assert peak_bytes(small) < 20_000

    def test_arguments_fill_fields_in_order(self) -> None:
        point = Point(3, y=4)

        assert (point.x, point.y) == (3, 4)

    def test_an_array_field_is_a_view(self) -> None:
        kind = self.define([("data", ctypes.c_int * 2_500_000)])
        instance = kind()

        views: list[Any] = []
        peak = peak_bytes(lambda: views.append(instance.data))
        views[0][0] = 7

        assert instance.data[0] == 7
        assert views[0]._b_base_ is instance  # noqa: SLF001
        assert peak < 20_000, f"reading a 10 MB array field allocated {peak} bytes"

    def test_a_char_array_field_reads_as_bytes(self) -> None:
        kind = self.define([("name", ctypes.c_char * 8)])
        instance = kind(b"abc")

        assert instance.name == b"abc"
        assert isinstance(instance.name, bytes)

    def test_assigning_an_aggregate_copies_it(self) -> None:
        points = (Point * 2)()
        source = Point(1, 2)
        holder = self.define([("point", Point)])()

        points[0] = source
        holder.point = source
        source.x = 9

        assert points[0].x == 1
        assert holder.point.x == 1

    def test_array_elements_of_structures_are_views(self) -> None:
        points = (Point * 3)()

        element = points[1]
        element.x = 5

        assert points[1].x == 5
        assert element._b_base_ is points  # noqa: SLF001
        assert points._b_needsfree_ == 1  # noqa: SLF001
        assert element._b_needsfree_ == 0  # noqa: SLF001

    def test_a_union_puts_every_field_at_offset_zero(self) -> None:
        class Either(ctypes.Union):
            _fields_ = [("small", ctypes.c_uint8), ("large", ctypes.c_uint64)]

        class Padded(ctypes.Union):
            _fields_ = [("text", ctypes.c_char * 9), ("number", ctypes.c_uint64)]

        either = Either(large=0x0102)

        assert Either.small.offset == Either.large.offset == 0
        assert ctypes.sizeof(Padded) >= 9
        assert ctypes.sizeof(Padded) % ctypes.alignment(ctypes.c_uint64) == 0
        assert either.small == (0x02 if sys.byteorder == "little" else 0x00)

    def test_an_anonymous_member_adds_a_descriptor_per_field(self) -> None:
        inner = self.define([(f"f{index}", ctypes.c_int) for index in range(100)])

        class Outer(ctypes.Structure):
            _fields_ = [("inner", inner)]
            _anonymous_ = ("inner",)

        assert all(hasattr(Outer, f"f{index}") for index in range(100))
        assert not hasattr(Point, "f0")

    def test_anonymous_fields_are_reached_directly(self) -> None:
        class Outer(ctypes.Structure):
            _fields_ = [("inner", Point), ("z", ctypes.c_int)]
            _anonymous_ = ("inner",)

        outer = Outer(Point(1, 2), 3)

        assert (outer.x, outer.y, outer.z) == (1, 2, 3)

    @pytest.mark.skipif(sys.version_info < (3, 13), reason="added in 3.13")
    def test_align_raises_the_alignment(self) -> None:
        class Aligned(ctypes.Structure):
            _fields_ = [("x", ctypes.c_int)]
            _align_ = 16

        assert ctypes.alignment(Aligned) == 16

    @pytest.mark.skipif(sys.version_info < (3, 14), reason="added in 3.14")
    def test_cfield_attributes(self) -> None:
        field = Point.y

        assert isinstance(field, ctypes.CField)  # type: ignore[attr-defined]
        assert (field.name, field.type) == ("y", ctypes.c_int)  # type: ignore[attr-defined]
        assert field.byte_offset == field.offset == 4  # type: ignore[attr-defined]
        assert field.byte_size == field.size == 4  # type: ignore[attr-defined]
        assert (field.bit_offset, field.bit_size) == (0, 32)  # type: ignore[attr-defined]
        assert not field.is_bitfield and not field.is_anonymous  # type: ignore[attr-defined]


class TestByteOrder:
    """The endian variants store fields in a fixed byte order."""

    def test_big_endian_structure(self) -> None:
        class Header(ctypes.BigEndianStructure):
            _fields_ = [("magic", ctypes.c_uint16), ("length", ctypes.c_uint16)]

        header = Header(0x0102, 5)

        assert bytes(header) == b"\x01\x02\x00\x05"
        assert header.length == 5

    def test_little_endian_structure(self) -> None:
        class Header(ctypes.LittleEndianStructure):
            _fields_ = [("magic", ctypes.c_uint16)]

        assert bytes(Header(0x0102)) == b"\x02\x01"

    def test_endian_unions(self) -> None:
        class Big(ctypes.BigEndianUnion):
            _fields_ = [("value", ctypes.c_uint16)]

        class Little(ctypes.LittleEndianUnion):
            _fields_ = [("value", ctypes.c_uint16)]

        assert bytes(Big(0x0102)) == b"\x01\x02"
        assert bytes(Little(0x0102)) == b"\x02\x01"


class TestPointers:
    """`POINTER` is cached; `pointer`, `cast` and `contents` share memory and
    keep their target alive; `byref` builds no pointer."""

    def test_pointer_types_are_cached(self) -> None:
        assert ctypes.POINTER(ctypes.c_int) is ctypes.POINTER(ctypes.c_int)
        assert ctypes.POINTER(ctypes.c_int)._type_ is ctypes.c_int  # type: ignore[misc]  # noqa: SLF001

    def test_pointer_writes_through_and_keeps_the_target(self) -> None:
        value = ctypes.c_int(42)
        pointer = ctypes.pointer(value)

        pointer.contents.value = 100
        pointer[0] += 1

        assert value.value == 101
        assert value in pointer._objects.values()  # type: ignore[union-attr]  # noqa: SLF001

    def test_contents_is_a_new_object_over_the_same_memory(self) -> None:
        value = ctypes.c_int(1)
        pointer = ctypes.pointer(value)

        assert pointer.contents is not pointer.contents
        assert ctypes.addressof(pointer.contents) == ctypes.addressof(value)

    def test_byref_builds_no_pointer(self) -> None:
        reference = ctypes.byref(ctypes.c_int(1))

        assert not isinstance(reference, ctypes._Pointer)  # noqa: SLF001

    def test_cast_shares_the_address_and_keeps_the_source(self) -> None:
        value = ctypes.c_int(0x01020304)
        pointer = ctypes.pointer(value)

        as_bytes = ctypes.cast(pointer, ctypes.POINTER(ctypes.c_ubyte))

        assert ctypes.addressof(as_bytes.contents) == ctypes.addressof(value)
        assert pointer in as_bytes._objects.values()  # type: ignore[union-attr]  # noqa: SLF001

    def test_sizes_and_alignment(self) -> None:
        assert ctypes.sizeof(ctypes.c_int * 10) == 10 * ctypes.sizeof(ctypes.c_int)
        assert ctypes.alignment(ctypes.c_double) == ctypes.sizeof(ctypes.c_double)


class TestSharingAndCopying:
    """`from_buffer`, `from_address`, `memoryview_at` share; the `_copy`
    form and `string_at` copy; `memmove` and `memset` allocate nothing."""

    SIZE = 10_000_000

    def test_from_buffer_shares(self) -> None:
        raw = bytearray(self.SIZE)
        kind = ctypes.c_uint8 * self.SIZE

        holder: list[Any] = []
        peak = peak_bytes(lambda: holder.append(kind.from_buffer(raw)))
        raw[0] = 9

        assert holder[0][0] == 9
        assert holder[0]._objects is not None  # noqa: SLF001
        assert peak < 20_000, f"from_buffer over 10 MB allocated {peak}"

    def test_from_buffer_copy_copies(self) -> None:
        raw = bytearray(self.SIZE)
        kind = ctypes.c_uint8 * self.SIZE

        holder: list[Any] = []
        peak = peak_bytes(lambda: holder.append(kind.from_buffer_copy(raw)))
        raw[0] = 9

        assert holder[0][0] == 0
        assert peak > self.SIZE

    def test_from_address_shares(self) -> None:
        value = ctypes.c_int(5)

        alias = ctypes.c_int.from_address(ctypes.addressof(value))
        alias.value = 6

        assert value.value == 6

    @POSIX
    def test_in_dll_reads_the_library_variable(self) -> None:
        exception = ctypes.py_object.in_dll(ctypes.pythonapi, "PyExc_ValueError")

        assert exception.value is ValueError

    @pytest.mark.skipif(sys.version_info < (3, 14), reason="added in 3.14")
    def test_memoryview_at_shares(self) -> None:
        buffer = ctypes.create_string_buffer(self.SIZE)

        views: list[memoryview] = []
        peak = peak_bytes(
            lambda: views.append(ctypes.memoryview_at(buffer, self.SIZE))  # type: ignore[attr-defined]
        )
        views[0][0] = ord("Z")

        assert buffer.raw[0:1] == b"Z"
        assert peak < 20_000, f"memoryview_at over 10 MB allocated {peak}"

        readonly = ctypes.memoryview_at(buffer, 4, readonly=True)  # type: ignore[attr-defined]
        assert readonly.readonly

    def test_memmove_and_memset_allocate_nothing(self) -> None:
        source = ctypes.create_string_buffer(b"a" * (self.SIZE - 1))
        target = ctypes.create_string_buffer(self.SIZE)

        moved = peak_bytes(lambda: ctypes.memmove(target, source, self.SIZE))
        assert target.raw[:3] == b"aaa"
        filled = peak_bytes(lambda: ctypes.memset(target, ord("z"), self.SIZE))
        assert target.raw[-3:] == b"zzz"

        assert moved < 20_000 and filled < 20_000, (moved, filled)


@POSIX
class TestErrno:
    """`get_errno()` reads the copy saved after a `use_errno=True` call, and
    `set_errno()` returns the previous value."""

    def test_errno_is_captured_after_the_call(self) -> None:
        lib = ctypes.CDLL(None, use_errno=True)
        ctypes.set_errno(0)

        assert lib.close(-1) == -1
        assert ctypes.get_errno() != 0

    def test_set_errno_returns_the_old_value(self) -> None:
        ctypes.set_errno(7)

        assert ctypes.set_errno(0) == 7
        assert ctypes.get_errno() == 0


class TestSetPointerType:
    """`SetPointerType(pointer, cls)` completes an incomplete pointer type,
    is deprecated from 3.13 and removed in 3.15."""

    @staticmethod
    def incomplete(name: str) -> Any:
        if sys.version_info >= (3, 14):
            return type(f"LP_{name}", (ctypes._Pointer,), {})  # noqa: SLF001
        return ctypes.POINTER(name)  # type: ignore[arg-type]

    @staticmethod
    def complete(pointer: Any) -> type:
        class Node(ctypes.Structure):
            _fields_ = [("value", ctypes.c_int), ("next", pointer)]

        ctypes.SetPointerType(pointer, Node)
        return Node

    @pytest.mark.skipif(sys.version_info >= (3, 13), reason="deprecated from 3.13")
    def test_it_completes_the_type(self) -> None:
        pointer = self.incomplete("NodeA")

        node = self.complete(pointer)

        assert pointer._type_ is node  # noqa: SLF001

    @pytest.mark.skipif(
        not (3, 13) <= sys.version_info < (3, 15), reason="deprecated on 3.13 and 3.14"
    )
    def test_it_warns_and_completes_the_type(self) -> None:
        pointer = self.incomplete("NodeB")

        with pytest.warns(DeprecationWarning, match="SetPointerType"):
            node = self.complete(pointer)

        assert pointer._type_ is node  # noqa: SLF001

    @pytest.mark.skipif(sys.version_info < (3, 15), reason="removed in 3.15")
    def test_it_is_removed_in_315(self) -> None:
        assert not hasattr(ctypes, "SetPointerType")


class TestLoaderAndLibraryDunders:
    """`LibraryLoader.__getattr__`/`__getitem__` share one cache, and
    `CDLL.__getattr__` caches the function it builds on the library; the
    subscript and `repr()` rows are O(1) values."""

    @POSIX
    def test_attribute_access_stores_the_function_on_the_library(self) -> None:
        lib = libc()

        assert "strlen" not in vars(lib)
        function = lib.strlen

        assert vars(lib)["strlen"] is function

    @LINUX
    def test_loader_indexing_stores_the_library_on_the_loader(self) -> None:
        loader = ctypes.LibraryLoader(ctypes.CDLL)

        library = loader["libc.so.6"]

        assert vars(loader)["libc.so.6"] is library
        assert getattr(loader, "libc.so.6") is library

    def test_the_loader_is_subscriptable_for_annotations(self) -> None:
        alias = ctypes.LibraryLoader[ctypes.CDLL]

        assert isinstance(alias, types.GenericAlias)
        assert alias.__origin__ is ctypes.LibraryLoader

    @POSIX
    def test_the_repr_names_the_library_and_its_handle(self) -> None:
        lib = libc()

        assert repr(lib).startswith("<CDLL 'None', handle ")
        assert f"{lib._handle:x}" in repr(lib)  # noqa: SLF001


BYTE_ORDER_TYPES = [
    "c_short",
    "c_ushort",
    "c_int",
    "c_uint",
    "c_long",
    "c_ulong",
    "c_longlong",
    "c_ulonglong",
    "c_float",
    "c_double",
    pytest.param(
        "c_bool",
        marks=pytest.mark.skipif(sys.version_info < (3, 14), reason="added in 3.14"),
    ),
    # 3.14+ where libffi supports C complex types; absent types are not parametrized.
    *(name for name in ("c_float_complex", "c_double_complex") if hasattr(ctypes, name)),
]


class TestSimpleTypeDunders:
    """`repr()`, `bool()` and `__ctypes_from_outparam__()` on simple types,
    and the byte-order twins `__ctype_be__` and `__ctype_le__`."""

    def test_repr_shows_the_value(self) -> None:
        class Derived(ctypes.c_int):
            pass

        # c_int is c_long where the two are one size, as on Windows
        assert repr(ctypes.c_int(42)) == f"{ctypes.c_int.__name__}(42)"
        assert repr(ctypes.c_double(1.5)) == "c_double(1.5)"
        assert re.fullmatch(r"<.*Derived object at 0x[0-9A-Fa-f]+>", repr(Derived(42)))

    @pytest.mark.parametrize("kind", [ctypes.c_char_p, ctypes.c_wchar_p])
    def test_a_string_pointer_repr_shows_the_address_not_the_string(self, kind: Any) -> None:
        text = "x" * 100_000
        pointer = kind(text.encode() if kind is ctypes.c_char_p else text)
        address = ctypes.c_void_p.from_buffer(pointer).value

        assert repr(pointer) == f"{kind.__name__}({address})"

        held: list[str] = []
        peak = peak_bytes(lambda: held.append(repr(pointer)))
        assert peak < 2_000, f"repr() of a 100,000-character string pointer peaked at {peak}"

    def test_py_object_repr_calls_repr_on_the_object(self) -> None:
        calls: list[int] = []

        class Counted:
            def __repr__(self) -> str:
                calls.append(1)
                return "counted"

        assert repr(ctypes.py_object(Counted())) == "py_object(counted)"
        assert calls == [1]
        assert repr(ctypes.py_object()) == "py_object(<NULL>)"

    @pytest.mark.skipif(sys.version_info < (3, 14), reason="added in 3.14")
    def test_py_object_is_subscriptable_from_314(self) -> None:
        alias = ctypes.py_object[int]  # type: ignore[misc]

        assert isinstance(alias, types.GenericAlias)
        assert alias.__origin__ is ctypes.py_object

    @pytest.mark.skipif(sys.version_info >= (3, 14), reason="subscriptable from 3.14")
    def test_py_object_is_not_subscriptable_before_314(self) -> None:
        with pytest.raises(TypeError):
            ctypes.py_object[int]  # type: ignore[misc]

    def test_bool_tests_the_bytes(self) -> None:
        assert not ctypes.c_int(0)
        assert ctypes.c_int(7)
        assert ctypes.c_double(-0.0), "c_double(-0.0) has its sign bit set"
        assert not -0.0
        assert ctypes.c_char_p(b""), "a non-NULL c_char_p is true at b''"
        assert not ctypes.c_char_p()

    def test_from_outparam_returns_the_value_or_the_object(self) -> None:
        class Derived(ctypes.c_int):
            pass

        derived = Derived(3)

        assert ctypes.c_int(5).__ctypes_from_outparam__() == 5
        assert ctypes.c_char_p(b"abc").__ctypes_from_outparam__() == b"abc"
        assert derived.__ctypes_from_outparam__() is derived

    @POSIX
    def test_a_call_converts_each_output_parameter_with_it(self) -> None:
        conversions: list[float] = []

        class Counted(ctypes.c_double):
            def __ctypes_from_outparam__(self) -> float:
                conversions.append(self.value)
                return self.value

        prototype = ctypes.CFUNCTYPE(ctypes.c_double, ctypes.c_double, ctypes.POINTER(Counted))
        modf = prototype(("modf", libc()), ((1, "x"), (2, "whole")))

        assert modf(2.5) == 2.0
        assert conversions == [2.0]

    @pytest.mark.parametrize("name", BYTE_ORDER_TYPES)
    def test_one_twin_is_the_type_and_the_other_is_swapped(self, name: str) -> None:
        kind = getattr(ctypes, name)
        native = "__ctype_le__" if sys.byteorder == "little" else "__ctype_be__"
        foreign = "__ctype_be__" if native == "__ctype_le__" else "__ctype_le__"
        swapped = getattr(kind, foreign)

        assert getattr(kind, native) is kind
        assert swapped is not kind
        assert swapped._type_ == kind._type_  # noqa: SLF001
        assert ctypes.sizeof(swapped) == ctypes.sizeof(kind)
        if name not in {"c_bool", "c_float_complex", "c_double_complex"}:
            assert bytes(swapped(1)) == bytes(kind(1))[::-1]

    @staticmethod
    def foreign_structure() -> type:
        return (
            ctypes.BigEndianStructure if sys.byteorder == "little" else ctypes.LittleEndianStructure
        )

    @pytest.mark.skipif(sys.version_info >= (3, 14), reason="added in 3.14")
    def test_bool_has_no_twins_before_314(self) -> None:
        assert not hasattr(ctypes.c_bool, "__ctype_be__")
        assert not hasattr(ctypes.c_bool, "__ctype_le__")

    @pytest.mark.skipif(sys.version_info < (3, 14), reason="added in 3.14")
    def test_a_bool_field_takes_the_foreign_byte_order_from_314(self) -> None:
        kind: Any = type("S", (self.foreign_structure(),), {"_fields_": [("flag", ctypes.c_bool)]})

        assert bytes(kind(True)) == b"\x01"

    @pytest.mark.skipif(sys.version_info >= (3, 14), reason="supported from 3.14")
    def test_a_bool_field_of_the_foreign_byte_order_raises_before_314(self) -> None:
        with pytest.raises(TypeError, match="other endian"):
            type("S", (self.foreign_structure(),), {"_fields_": [("flag", ctypes.c_bool)]})


class TestArrayDunders:
    """`Array.__setitem__` with a slice, `__delitem__`, `__len__` and
    `__class_getitem__`."""

    def test_slice_assignment_writes_in_place(self) -> None:
        values = (ctypes.c_int * 5)()

        values[1:4] = [7, 8, 9]

        assert list(values) == [0, 7, 8, 9, 0]

    def test_slice_assignment_needs_the_slice_length(self) -> None:
        values = (ctypes.c_int * 5)()

        with pytest.raises(ValueError, match="same size"):
            values[1:4] = [7]

    def test_slice_assignment_allocates_nothing_in_the_slice(self) -> None:
        size = 1_000_000
        values = (ctypes.c_int * size)()
        source = [2_000] * size

        def assign() -> None:
            values[:] = source

        peak = peak_bytes(assign)

        assert values[size - 1] == 2_000
        assert peak < 20_000, f"assigning a 1,000,000-element slice peaked at {peak}"

    def test_slice_assignment_keeps_a_reference_per_pointer_element(self) -> None:
        pointers = (ctypes.c_char_p * 1_000)()
        texts = [b"%d" % number for number in range(1_000)]

        pointers[:] = texts
        kept = pointers._objects.values()  # type: ignore[union-attr]  # noqa: SLF001

        assert sorted(map(id, kept)) == sorted(map(id, texts))
        assert pointers[999] == b"999"

    def test_deleting_an_item_raises(self) -> None:
        values = (ctypes.c_int * 3)()

        with pytest.raises(TypeError, match="does not support item deletion"):
            del values[0]  # type: ignore[index]

    def test_len_is_the_length(self) -> None:
        kind = ctypes.c_int * 7

        assert len(kind()) == 7 == kind._length_  # noqa: SLF001

    def test_the_class_is_subscriptable_for_annotations(self) -> None:
        alias = ctypes.Array[ctypes.c_int]

        assert isinstance(alias, types.GenericAlias)
        assert alias.__origin__ is ctypes.Array


class WideHolder(ctypes.Structure):
    _fields_ = [("text", ctypes.c_wchar_p)]


def _store_in_field(text: str) -> Any:
    holder = WideHolder()
    holder.text = text
    return holder


def _store_in_element(text: str) -> Any:
    texts = (ctypes.c_wchar_p * 1)()
    texts[0] = text
    return texts


def _store_in_slice(text: str) -> Any:
    texts = (ctypes.c_wchar_p * 1)()
    texts[0:1] = [text]
    return texts


def _store_through_a_pointer(text: str) -> Any:
    texts = (ctypes.c_wchar_p * 1)()
    ctypes.cast(texts, ctypes.POINTER(ctypes.c_wchar_p))[0] = text
    return texts


class TestStoringAStrAsCWcharPConverts:
    """A `str` stored in a `c_wchar_p` field, element or slice, or through a
    pointer, is converted into a new buffer, and reading one back from a
    field, an element or `ptr[i]` converts it to `str`: O(n) in the string
    either way. Two reads of the 1,000,000-character string give two objects."""

    @pytest.mark.parametrize(
        "store", [_store_in_field, _store_in_element, _store_in_slice, _store_through_a_pointer]
    )
    def test_the_store_peaks_with_the_string(self, store: Callable[[str], Any]) -> None:
        short, long = "x" * 10, "x" * 1_000_000
        kept: list[Any] = []

        short_peak = peak_bytes(lambda: kept.append(store(short)))
        long_peak = peak_bytes(lambda: kept.append(store(long)))

        assert long_peak > 1_000_000, long_peak
        assert short_peak < 20_000, short_peak
        assert ctypes.c_wchar_p.from_buffer(kept[0]).value == short
        assert ctypes.c_wchar_p.from_buffer(kept[1]).value == long

    @pytest.mark.parametrize(
        "read",
        [
            lambda holder: holder.text,
            lambda holder: (ctypes.c_wchar_p * 1).from_buffer(holder)[0],
            lambda holder: ctypes.cast(ctypes.pointer(holder), ctypes.POINTER(ctypes.c_wchar_p))[0],
        ],
    )
    def test_a_read_converts_the_string(self, read: Callable[[Any], str]) -> None:
        short, long = _store_in_field("x" * 10), _store_in_field("x" * 1_000_000)
        held: list[str] = []

        short_peak = peak_bytes(lambda: held.append(read(short)))
        long_peak = peak_bytes(lambda: held.append(read(long)))

        assert held == ["x" * 10, "x" * 1_000_000]
        assert read(long) is not held[1], "the conversion was cached"
        assert long_peak > 1_000_000, long_peak
        assert short_peak < 20_000, short_peak


class TestPointerDunders:
    """`_Pointer` slicing needs a stop, deletion raises, and `bool()` is a
    NULL check."""

    def test_a_slice_needs_a_stop(self) -> None:
        pointer = ctypes.pointer(ctypes.c_int(1))

        with pytest.raises(ValueError, match="stop is required"):
            pointer[:]

    def test_a_slice_is_a_list_or_bytes_or_str(self) -> None:
        numbers = (ctypes.c_int * 4)(1, 2, 3, 4)
        chars = ctypes.create_string_buffer(b"abcd")
        wide = ctypes.create_unicode_buffer("abcd")

        assert ctypes.cast(numbers, ctypes.POINTER(ctypes.c_int))[1:3] == [2, 3]
        assert type(ctypes.cast(chars, ctypes.POINTER(ctypes.c_char))[1:3]) is bytes
        assert ctypes.cast(chars, ctypes.POINTER(ctypes.c_char))[1:3] == b"bc"
        assert ctypes.cast(wide, ctypes.POINTER(ctypes.c_wchar))[1:3] == "bc"

    def test_a_slice_copies_what_it_reads(self) -> None:
        size = 1_000_000
        chars = ctypes.create_string_buffer(size)
        pointer = ctypes.cast(chars, ctypes.POINTER(ctypes.c_char))

        held: list[Any] = []
        peak = peak_bytes(lambda: held.append(pointer[0:size]))

        assert len(held[0]) == size
        assert peak > size, f"a 1,000,000-byte pointer slice peaked at {peak}"

    def test_deleting_an_item_raises(self) -> None:
        pointer = ctypes.pointer(ctypes.c_int(1))

        with pytest.raises(TypeError, match="does not support item deletion"):
            del pointer[0]  # type: ignore[index]

    def test_bool_is_a_null_check(self) -> None:
        assert ctypes.pointer(ctypes.c_int(0))
        assert not ctypes.POINTER(ctypes.c_int)()


class TestFieldDescriptorDunders:
    """`CField.__get__` returns the descriptor on the class, `__delete__`
    raises, and `__repr__` gives the type, offset and size."""

    def test_the_class_attribute_is_the_descriptor(self) -> None:
        field = vars(Point)["y"]

        assert Point.y is field
        assert field.__get__(None, Point) is field

    def test_deleting_a_field_raises(self) -> None:
        point = Point(1, 2)

        with pytest.raises(TypeError, match="can't delete attribute"):
            del point.x  # type: ignore[attr-defined]

    def test_the_repr_gives_type_offset_and_size(self) -> None:
        class Mixed(ctypes.Structure):
            _fields_ = [("wide", ctypes.c_double), ("narrow", ctypes.c_byte)]

        offset = ctypes.sizeof(ctypes.c_double)

        assert re.search(rf"type=c_byte, ofs={offset}, size=1>$", repr(Mixed.narrow))


class Holder(ctypes.Structure):
    _fields_ = [("text", ctypes.c_char_p)]


class HolderUnion(ctypes.Union):
    _fields_ = [("address", ctypes.c_void_p), ("number", ctypes.c_int)]


ADDRESS_HOLDERS: list[Callable[[], Any]] = [
    lambda: ctypes.pointer(ctypes.c_int(1)),
    lambda: ctypes.CFUNCTYPE(ctypes.c_int)(lambda: 0),
    lambda: ctypes.c_char_p(b"abc"),
    lambda: ctypes.c_wchar_p("abc"),
    lambda: ctypes.c_void_p(1),
    lambda: ctypes.py_object(1),
    Holder,
    HolderUnion,
    lambda: (ctypes.c_char_p * 2)(),
]


class TestCopyingAndPickling:
    """`_CData.__reduce__` copies the bytes and refuses anything holding an
    address; `__setstate__` fills an object in place; instances are
    unhashable unless a subclass defines `__hash__`;
    `__ctypes_from_outparam__` returns the object."""

    def test_reduce_copies_the_bytes(self) -> None:
        values: Any = (ctypes.c_uint8 * 4)(1, 2, 3, 4)
        values.label = "four"

        _, (kind, (state, data)) = values.__reduce__()

        assert kind is type(values)
        assert state is vars(values)
        assert data == b"\x01\x02\x03\x04"

    def test_reduce_peaks_at_the_object_size(self) -> None:
        small = (ctypes.c_char * 1_000)()
        large = (ctypes.c_char * 1_000_000)()

        small_peak = peak_bytes(small.__reduce__)
        large_peak = peak_bytes(large.__reduce__)

        assert large_peak > 1_000_000, large_peak
        assert large_peak > 100 * small_peak, (small_peak, large_peak)

    def test_copies_and_pickles_are_independent(self) -> None:
        point: Any = Point(1, 2)
        point.label = "origin"

        duplicates = [copy.copy(point), copy.deepcopy(point), pickle.loads(pickle.dumps(point))]
        for duplicate in duplicates:
            assert (duplicate.x, duplicate.y, duplicate.label) == (1, 2, "origin")
            assert ctypes.addressof(duplicate) != ctypes.addressof(point)
            duplicate.x = 9
            assert (point.x, duplicate.x) == (1, 9)

    @pytest.mark.parametrize("build", ADDRESS_HOLDERS)
    def test_anything_holding_an_address_refuses(self, build: Callable[[], Any]) -> None:
        holder = build()

        for attempt in (pickle.dumps, copy.copy):
            with pytest.raises(ValueError, match="pointers cannot be pickled"):
                attempt(holder)

    def test_setstate_fills_the_object_in_place_up_to_its_size(self) -> None:
        size = ctypes.sizeof(ctypes.c_int)
        memory = bytearray(size + 4)
        number: Any = ctypes.c_int.from_buffer(memory)
        number.kept = "kept"
        address = ctypes.addressof(number)

        number.__setstate__({"tag": "set"}, bytes(ctypes.c_int(5)) + b"\xff" * 4)

        assert ctypes.addressof(number) == address
        assert number.value == 5
        assert memory[size:] == b"\x00" * 4, "wrote past the object"
        assert (number.kept, number.tag) == ("kept", "set")

    def test_setstate_allocates_nothing_for_its_bytes(self) -> None:
        size = 10_000_000
        values: Any = (ctypes.c_char * size)()
        data = b"z" * size

        peak = peak_bytes(lambda: values.__setstate__({}, data))

        assert values[size - 1] == b"z"
        assert peak < 20_000, f"__setstate__ of 10 MB peaked at {peak}"

    @pytest.mark.parametrize(
        "build",
        [
            ctypes.c_int,
            Point,
            lambda: (ctypes.c_int * 2)(),
            lambda: ctypes.pointer(ctypes.c_int()),
            lambda: ctypes.CFUNCTYPE(ctypes.c_int)(),
        ],
    )
    def test_no_instance_is_hashable(self, build: Callable[[], Any]) -> None:
        with pytest.raises(TypeError, match="unhashable"):
            hash(build())

    def test_a_subclass_may_define_a_hash(self) -> None:
        class Hashable(ctypes.c_int):
            def __hash__(self) -> int:
                return self.value

        assert hash(Hashable(7)) == 7

    @pytest.mark.parametrize(
        "build", [Point, lambda: (ctypes.c_int * 2)(), lambda: ctypes.pointer(ctypes.c_int())]
    )
    def test_from_outparam_returns_an_aggregate_itself(self, build: Callable[[], Any]) -> None:
        instance = build()

        assert instance.__ctypes_from_outparam__() is instance


BUFFER_EXPORTERS: list[Callable[[], Any]] = [
    lambda: ctypes.c_int(1),
    lambda: (ctypes.c_int * 4)(),
    lambda: Point(1, 2),
    lambda: HolderUnion(),
]


class TestBufferExport:
    """`memoryview(obj)` shares the object's bytes; a pointer's view is the
    pointer itself; `__buffer__` is spelled out from 3.12."""

    @pytest.mark.parametrize("build", BUFFER_EXPORTERS)
    def test_the_view_shares_the_bytes(self, build: Callable[[], Any]) -> None:
        instance = build()
        view = memoryview(instance).cast("B")

        view[0] ^= 0xFF

        assert view.nbytes == ctypes.sizeof(instance)
        assert not view.readonly
        assert bytes(instance)[0] == view[0]
        assert ctypes.string_at(ctypes.addressof(instance), 1)[0] == view[0]

    def test_a_pointer_view_is_the_pointer_not_its_target(self) -> None:
        target = (ctypes.c_int * 100)()
        pointer = ctypes.cast(target, ctypes.POINTER(ctypes.c_int))
        view = memoryview(pointer)

        assert view.nbytes == ctypes.sizeof(ctypes.c_void_p)
        assert int.from_bytes(view.tobytes(), sys.byteorder) == ctypes.addressof(target)

    def test_the_view_allocates_nothing_for_its_bytes(self) -> None:
        values = (ctypes.c_char * 10_000_000)()

        views: list[memoryview] = []
        peak = peak_bytes(lambda: views.append(memoryview(values)))

        assert views[0].nbytes == 10_000_000
        assert peak < 20_000, f"a view of 10 MB peaked at {peak}"

    @pytest.mark.skipif(sys.version_info < (3, 12), reason="added in 3.12")
    @pytest.mark.parametrize(
        "build",
        [
            *BUFFER_EXPORTERS,
            lambda: ctypes.pointer(ctypes.c_int()),
            lambda: ctypes.CFUNCTYPE(ctypes.c_int)(),
        ],
    )
    def test_buffer_returns_a_shared_writable_view(self, build: Callable[[], Any]) -> None:
        instance = build()

        view = instance.__buffer__(0).cast("B")
        view[0] ^= 0xFF

        assert not view.readonly
        assert view.nbytes == ctypes.sizeof(instance)
        assert ctypes.string_at(ctypes.addressof(instance), 1)[0] == view[0]

    @pytest.mark.skipif(sys.version_info >= (3, 12), reason="spelled out from 3.12")
    def test_buffer_is_not_spelled_out_before_312(self) -> None:
        assert not hasattr(ctypes.Structure, "__buffer__")
        assert memoryview(Point(1, 2)).nbytes == ctypes.sizeof(Point)


@WINDOWS
class TestWindowsOnly:
    """The Windows rows. They skip everywhere this project runs."""

    def test_windll_caches_and_windll_functions_cache(self) -> None:
        kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]

        assert ctypes.windll.kernel32 is kernel32  # type: ignore[attr-defined]
        assert kernel32.GetTickCount is kernel32.GetTickCount
        assert isinstance(kernel32, ctypes.WinDLL)  # type: ignore[attr-defined]

    def test_winfunctype_is_cached(self) -> None:
        winfunctype = ctypes.WINFUNCTYPE  # type: ignore[attr-defined]

        assert winfunctype(ctypes.c_int) is winfunctype(ctypes.c_int)

    def test_last_error(self) -> None:
        ctypes.set_last_error(5)  # type: ignore[attr-defined]

        assert ctypes.set_last_error(0) == 5  # type: ignore[attr-defined]
        assert isinstance(ctypes.WinError(5), OSError)  # type: ignore[attr-defined]
        assert ctypes.FormatError(5)  # type: ignore[attr-defined]


WINTYPES_STRUCTURES = [
    "FILETIME",
    "MSG",
    "POINT",
    "RECT",
    "SIZE",
    "SMALL_RECT",
    "WIN32_FIND_DATAA",
    "WIN32_FIND_DATAW",
]
WINTYPES_POINTERS = [
    "LPBOOL",
    "LPBYTE",
    "LPCOLORREF",
    "LPFILETIME",
    "LPHANDLE",
    "LPINT",
    "LPMSG",
    "LPPOINT",
    "LPRECT",
    "LPSIZE",
    "LPUINT",
    "LPWIN32_FIND_DATAA",
    "LPWIN32_FIND_DATAW",
    "LPWORD",
    "PCHAR",
    "PFLOAT",
    "PSHORT",
    "PSMALL_RECT",
    "PWCHAR",
]


class TestWintypes:
    """The `wintypes` rows: fixed structures, cached pointer types, one simple
    type of its own and an O(1) packing function."""

    @pytest.mark.parametrize("name", WINTYPES_STRUCTURES)
    def test_structures_are_fixed_and_zero_filled(self, name: str) -> None:
        kind = getattr(ctypes.wintypes, name)
        instance = kind()

        assert issubclass(kind, ctypes.Structure)
        assert ctypes.sizeof(instance) == ctypes.sizeof(kind) > 0
        assert bytes(instance) == b"\x00" * ctypes.sizeof(kind)

    @pytest.mark.parametrize("name", WINTYPES_POINTERS)
    def test_pointer_names_are_the_cached_pointer_types(self, name: str) -> None:
        kind = getattr(ctypes.wintypes, name)

        assert kind is ctypes.POINTER(kind._type_)

    def test_variant_bool_is_its_own_two_byte_type(self) -> None:
        variant_bool = ctypes.wintypes.VARIANT_BOOL

        assert variant_bool is not ctypes.c_short
        assert ctypes.sizeof(variant_bool) == 2
        assert variant_bool(True).value is True

    def test_variant_bool_repr_shows_the_value(self) -> None:
        assert repr(ctypes.wintypes.VARIANT_BOOL(True)) == "VARIANT_BOOL(True)"

    def test_rgb_packs_three_bytes(self) -> None:
        assert ctypes.wintypes.RGB(1, 2, 3) == 0x030201


def _blocks() -> list[tuple[int, str]]:
    """Every fenced python block on the page, with its 1-based line number."""
    lines = PAGE.read_text(encoding="utf-8").splitlines()
    found: list[tuple[int, str]] = []
    index = 0
    while index < len(lines):
        if re.match(r"^\s*```python\s*$", lines[index]):
            start = index + 1
            end = start
            while not re.match(r"^\s*```\s*$", lines[end]):
                end += 1
            found.append((start + 1, textwrap.dedent("\n".join(lines[start:end]))))
            index = end
        index += 1
    return found


def _run_block(source: str, cwd: pathlib.Path) -> subprocess.CompletedProcess[str]:
    script = cwd / "block.py"
    script.write_text(source, encoding="utf-8")
    return subprocess.run(
        [sys.executable, "-W", "error", str(script)],
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=120,
        stdin=subprocess.DEVNULL,
        check=False,
    )


@POSIX
class TestDocumentedExamples:
    """Each block runs in its own subprocess, with warnings as errors, and
    asserts its own result. The blocks load the C library with `CDLL(None)`,
    so they run on Unix only."""

    def test_the_page_has_the_expected_blocks(self) -> None:
        assert len(_blocks()) == EXPECTED_BLOCKS

    def test_every_block_runs(self, tmp_path: pathlib.Path) -> None:
        failures: list[str] = []
        ran = 0
        for line, source in _blocks():
            ran += 1
            workdir = tmp_path / f"block{line}"
            workdir.mkdir()
            result = _run_block(source, workdir)
            if result.returncode != 0:
                failures.append(f"{PAGE.name}:{line}\n{result.stderr.strip()}")

        assert ran == EXPECTED_BLOCKS
        assert not failures, "\n\n".join(failures)

    def test_the_runner_notices_a_broken_assertion(self, tmp_path: pathlib.Path) -> None:
        line, source = next((n, s) for n, s in _blocks() if "assert shared[0] == 9" in s)
        mutated = source.replace("assert shared[0] == 9", "assert shared[0] == 0", 1)

        assert mutated != source, f"the mutation matched nothing in {PAGE.name}:{line}"
        assert _run_block(mutated, tmp_path).returncode != 0
