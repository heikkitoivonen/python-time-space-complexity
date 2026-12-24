"""Tests for docs/stdlib/types.md.

The page prices the module's utilities and constructors; the type names are
attribute reads. Most claims are settled by observation - identity shows what
is shared rather than copied, a counting `__eq__` or a counting mapping shows
how much work a comparison or a forwarded lookup does, and recorded events
show the order `new_class()` runs its steps in. Growth is settled by traced
allocation, which separates the shapes by orders of magnitude, and by timing
only where allocation cannot separate them.

Measurement scope:

* The type names are asserted to be `type()` of an ordinary object each, and
  the two documented aliases to be the same object. `UnionType` is asserted to
  be `typing.Union` on 3.14+ and not before, and `CapsuleType` the type of
  `_socket.CAPI` on 3.13+.
* `FrameLocalsProxyType` (3.15+) is the type of a function frame's
  `f_locals`; a write through it reaches the local variable, and an
  `exec`'d module-level frame's `f_locals` is the globals `dict` itself.
* `LazyImportType` (3.15+) is the type of what an import named in
  `__lazy_modules__` binds, observed through the namespace `dict`, with no
  `find_spec` call on a recording meta path finder. `resolve()` makes one
  search the first time and none the second, returns the same module both
  times, and leaves the proxy bound; a global read of the name then rebinds
  it to the module. Both names are asserted absent before 3.15. Only a
  plain `import` proxy is resolved; a `lazy from` proxy, whose `resolve()`
  also reads one attribute, is not.
* `isinstance(obj, types.FunctionType)` is timed on an instance whose MRO has
  3,001 entries against a plain `object()`; the deep miss costs more than 5x
  (x45 on 3.14, x43 on 3.11 locally).
* `FunctionType()` is asserted to share its code, globals, defaults and
  closure by identity, and to peak under 2 KB with 20,000 closure cells; a
  timing test puts 20,000 cells over 10x one cell (x157 on 3.14).
  `MethodType` binds by identity; `ModuleType()` leaves `sys.modules` alone
  and holds the five module dunders only; `TracebackType()` links onto the
  traceback it is given; `GenericAlias()` keeps a 100,000-element argument
  tuple by identity and peaks under 1 KB.
* `SimpleNamespace(**kwargs)` peaks over 100x higher for 100,000 entries than
  for 10, and a later change to the source dict does not reach it. On 3.13+
  the positional form peaks over 1 MB for a 100,000-entry dict, so it copies
  even a dict, and `copy.replace()` leaves the original alone and peaks over
  100x higher for 100,000 entries than for 10, and for 100,000 changes than
  for 10. `vars(ns)` is
  `ns.__dict__` by identity and peaks under 1 KB over 100,000 entries.
  Equality of two 10,000-entry namespaces makes exactly 10,000 value
  comparisons and peaks under 1 KB; `repr()` calls each value's `repr()` once.
* `MappingProxyType()` peaks under 1 KB over 100,000 entries, as do its
  `keys()`, `values()`, `items()`, `iter()` and `reversed()`; the views are
  asserted live by a later insertion. Over a counting mapping, `proxy[key]`,
  `key in proxy` and `len(proxy)` make one call each. `copy()` is a `dict`
  peaking over 1 MB for 100,000 entries; `|` is a `dict` on either side, and
  its peak grows over 100x when either operand grows from 10 to 100,000
  entries. `|=` raises `TypeError`, and a list or a tuple is rejected.
  Equality with a 10,000-entry dict makes exactly 10,000 value comparisons.
* `new_class()` is observed to call `__prepare__`, the body and the
  metaclass once each, in that order, with the prepared namespace, and to
  store `__orig_bases__` only when `resolve_bases()` changed the bases. Its
  peak grows more than 20x from 10 to 10,000 namespace entries. A direct
  `type()` call with the same base is observed to pick the same metaclass
  without calling its `__prepare__`, and to reject a `list[int]` base.
  `prepare_class()` peaks under 2 KB over 100,000 bases and a timing test
  puts 100x the bases over 20x the time (x93 on 3.14); it is asserted to copy
  `kwds`, drop the metaclass from the copy, pick the most derived metaclass
  and raise on a conflict. `resolve_bases()` returns a 100,000-base tuple by
  identity yet peaks over 500 KB, and calls each `__mro_entries__` once with
  the whole tuple. Timing tests put 30,000 bases that each expand to two, and
  30,000 that each resolve to none, over 100x the time of 1,000 (x372 to x447
  locally on 3.11 and 3.14), where a linear pass would give 30x and a
  quadratic one 900x. `get_original_bases()` returns the stored
  tuple by identity on 3.12+.
* `coroutine()` returns a generator function itself with a new, flagged code
  object, a coroutine function itself with its code untouched, and wraps
  anything else. Its peak for a 10,000-statement generator function is over
  100x that for a 10-statement one (327 KB against 522 bytes on 3.14).
  `DynamicClassAttribute` is observed to answer from `fget` on an
  instance and from the metaclass's `__getattr__` on the class, and to
  return itself on the class when the getter is abstract; each of get, set
  and delete is one call, or `AttributeError` without a function for it.
* Ordering is settled for every type that refuses it by calling the four
  methods, which return `NotImplemented`, and `<`, which raises. A namespace
  and a proxy are only asserted to raise: before 3.15 their methods can raise
  themselves, from the dict comparison they pass on to. A cell's six
  comparisons are its contents': `==` makes one comparison.
* A proxy `==` 20,000 entries peaks under 2 KB against a dict, an
  `OrderedDict`, another proxy and, on 3.15+, a `frozendict`; against `5`, an
  empty `Counter` and a `defaultdict` it peaks over 200 KB on 3.15+ and
  under 2 KB before. A proxy's hash is a dict subclass's own from 3.12.
* `FrameLocalsProxyType` operations are run on 3.13+ through `f_locals`.
  100x the variables (50 to 5,000) cost over 8x for a lookup of the last or
  a missing name, `len()`, an assignment and a `pop()`. 16x the variables
  (1,000 to 16,000) cost over 45x for `dict()`, `copy()`, `|` on either side,
  `== {}` and `repr()`, where a linear pass would give 16x. `iter()` peaks
  over 40x higher for 10,000 variables than for 10. A replaced value outlives
  its replacement on 3.14+ only, and there a write after 5,000 of them peaks
  over 40 KB, against under 2 KB after one; on 3.13 both are under 2 KB.
* Bound methods of a class whose `__eq__` raises and whose hash is `None`
  compare equal and hash alike; their `repr()` holds the instance's
  5,000-character one, where a C method of a 5,000-item list stays under 200.
* The descriptors' type check is timed with 2,000 classes ahead of the
  descriptor's own in the MRO against an exact match, for nine operations,
  each over 4x (x7 to x23 locally); `ClassMethodDescriptorType.__call__` is not timed.
* 100x the statements (100 to 10,000) cost over 15x to hash or compare a code
  object again; comparing and `replace()` peak
  over 20x higher, and hashing under 1 KB. 200x the lines (50 to 10,000) cost
  over 10x for `repr(frame)`, `f_lineno` and `tb_lineno`.
* Aliases and unions are priced by counting comparisons and hashes of their
  arguments. Joining unions of 40 and 50 members makes 2,000 comparisons
  before 3.14 and none from it, and subscripting a 40-member union 780 and
  none; hashing a union or an alias again rehashes every argument before 3.14
  and none from it. 4,000 distinct type variables take over 4x the time to
  collect that 4,000 arguments naming one do, which is the p of O(a*p).
* Every fenced Python block runs in its own subprocess, and a mutated
  assertion in one of them is asserted to fail.

Not settled here:

* The O(1) type-name rows are attribute reads; nothing is measured.
* `new_class()` is varied in namespace entries only, not in bases. That the
  body, the metaclass and the MRO cost what they cost in a `class` statement
  is read from Lib/types.py, which runs the same resolve, prepare, body and
  metaclass steps as `builtins.__build_class__`.
* Class keyword arguments, key hashing and key and value comparison counting
  as O(1) are cost-model assumptions; the equality tests count comparisons,
  not their cost. That `resolve_bases()` stays linear when every
  `__mro_entries__` returns exactly one base is read from Lib/types.py, where
  an equal-length slice assignment moves nothing; it is not timed.
* Average-case O(1) for namespace attribute access and proxy lookups is the
  dict's; it is not timed here. `coroutine()` is measured in space only.
* What a called function, a descriptor's getter or setter, a caller's
  `__repr__()` or a generator body costs is that code's; the tests observe
  that it runs, once, and not its cost. Unhashable union members, which are
  compared pairwise on every version, are outside the page's bounds.
* That substituting a type variable searches the variables found, the second
  source of the p in O(a*p), is read from Objects/genericaliasobject.c. The
  depth of nesting is fixed at one or two levels; each further level searches
  for, and renders, the levels inside it again.
* On 3.12+ the attribute methods most of these types had of their own on 3.11
  are `object`'s; both make the same lookup.
* `DynamicClassAttribute.getter()`, `.setter()` and `.deleter()` and
  `FunctionType`'s `kwdefaults` argument (3.13+) are not on the page. Nor are
  the other attributes and methods of the objects the type names describe -
  code, frame, generator and coroutine members - which the API audit lists
  for classification only.
"""

from __future__ import annotations

import abc
import collections
import copy
import functools
import gc
import operator
import pathlib
import pickle
import re
import subprocess
import sys
import textwrap
import time
import tracemalloc
import types
import typing
import weakref
from collections.abc import Callable, Iterator, Mapping
from typing import Any

import pytest

PAGE = pathlib.Path(__file__).parent.parent / "docs" / "stdlib" / "types.md"
EXPECTED_BLOCKS = 8


def best_ns(func: Callable[[], Any], repeats: int = 7, inner: int = 1) -> float:
    """Fastest of `repeats` runs, in nanoseconds per call."""
    best: float | None = None
    for _ in range(repeats):
        start = time.perf_counter_ns()
        for _ in range(inner):
            func()
        elapsed = (time.perf_counter_ns() - start) / inner
        best = elapsed if best is None else min(best, elapsed)
    assert best is not None
    return best


def peak_bytes(func: Callable[[], Any]) -> int:
    """Peak traced allocation while func runs, with the collector held off."""
    gc.collect()
    collecting = gc.isenabled()
    gc.disable()
    tracemalloc.start()
    try:
        func()
        return tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
        if collecting:
            gc.enable()


class CountingEq:
    """A value that counts how often it is compared for equality."""

    compared = 0

    def __init__(self, value: int) -> None:
        self.value = value

    def __eq__(self, other: object) -> bool:
        CountingEq.compared += 1
        return isinstance(other, CountingEq) and other.value == self.value

    def __hash__(self) -> int:
        return hash(self.value)


class CountingMapping(Mapping[str, int]):
    """A mapping that records every protocol call made on it."""

    def __init__(self, data: dict[str, int]) -> None:
        self._data = data
        self.calls: list[str] = []

    def __getitem__(self, key: str) -> int:
        self.calls.append("getitem")
        return self._data[key]

    def __contains__(self, key: object) -> bool:
        self.calls.append("contains")
        return key in self._data

    def __len__(self) -> int:
        self.calls.append("len")
        return len(self._data)

    def __iter__(self) -> Iterator[str]:
        self.calls.append("iter")
        return iter(self._data)


def entries(count: int) -> dict[str, int]:
    return {f"k{index}": index for index in range(count)}


class TestTypeNames:
    """Type names | O(1) | O(1): each name is the type an ordinary object
    already has, and the documented aliases are the same object."""

    def test_each_name_is_the_type_of_its_object(self) -> None:
        def plain() -> None:
            pass

        def generator() -> Iterator[int]:
            yield 1

        async def coroutine_function() -> None:
            pass

        async def async_generator() -> typing.AsyncIterator[int]:
            yield 1

        class Slotted:
            __slots__ = ("field",)

            def method(self) -> None:
                pass

        coroutine = coroutine_function()
        try:
            pairs: list[tuple[Any, Any]] = [
                (plain, types.FunctionType),
                (plain.__code__, types.CodeType),
                (Slotted().method, types.MethodType),
                (generator(), types.GeneratorType),
                (coroutine, types.CoroutineType),
                (async_generator(), types.AsyncGeneratorType),
                (len, types.BuiltinFunctionType),
                ([].append, types.BuiltinMethodType),
                (object.__init__, types.WrapperDescriptorType),
                (object().__str__, types.MethodWrapperType),
                (str.join, types.MethodDescriptorType),
                (dict.__dict__["fromkeys"], types.ClassMethodDescriptorType),
                (types.FunctionType.__code__, types.GetSetDescriptorType),
                (Slotted.__dict__["field"], types.MemberDescriptorType),
                (sys, types.ModuleType),
                (sys._getframe(), types.FrameType),  # noqa: SLF001
                (None, types.NoneType),
                (..., types.EllipsisType),
                (NotImplemented, types.NotImplementedType),
                (list[int], types.GenericAlias),
                (int | str, types.UnionType),
            ]
            for obj, expected in pairs:
                assert type(obj) is expected, (obj, expected)
        finally:
            coroutine.close()

    def test_cell_and_traceback_types(self) -> None:
        value = 1

        def closure() -> int:
            return value

        assert closure.__closure__ is not None
        assert type(closure.__closure__[0]) is types.CellType
        try:
            raise ValueError
        except ValueError as error:
            assert type(error.__traceback__) is types.TracebackType

    def test_the_documented_aliases_are_one_type(self) -> None:
        assert types.LambdaType is types.FunctionType
        assert types.BuiltinMethodType is types.BuiltinFunctionType

    def test_a_c_function_is_not_a_function_type(self) -> None:
        assert callable(len)
        assert not isinstance(len, types.FunctionType)

    @pytest.mark.skipif(sys.version_info < (3, 13), reason="added in 3.13")
    def test_capsule_type(self) -> None:
        import _socket

        assert isinstance(_socket.CAPI, types.CapsuleType)  # type: ignore[attr-defined]

    @pytest.mark.skipif(sys.version_info < (3, 15), reason="added in 3.15")
    def test_frame_locals_proxy_type_writes_through(self) -> None:
        def body() -> int:
            value = 1
            proxy = sys._getframe().f_locals  # noqa: SLF001
            assert type(proxy) is types.FrameLocalsProxyType  # type: ignore[attr-defined]
            proxy["value"] = 2
            return value

        namespace: dict[str, Any] = {"sys": sys}
        exec("module_locals = sys._getframe().f_locals", namespace)  # noqa: S102

        assert body() == 2
        assert namespace["module_locals"] is namespace

    @pytest.mark.skipif(sys.version_info < (3, 15), reason="added in 3.15")
    def test_lazy_import_type_resolves_once_and_leaves_the_binding(
        self, tmp_path: pathlib.Path
    ) -> None:
        (tmp_path / "types_lazy_probe.py").write_text("VALUE = 1\n", encoding="utf-8")
        searched: list[str] = []

        class Recorder:
            def find_spec(self, name: str, path: object = None, target: object = None) -> None:
                searched.append(name)

        recorder = Recorder()
        sys.path.insert(0, str(tmp_path))
        sys.meta_path.insert(0, recorder)  # type: ignore[arg-type]
        try:
            app: dict[str, Any] = {"__name__": "types_lazy_app"}
            exec("__lazy_modules__ = ['types_lazy_probe']\nimport types_lazy_probe\n", app)  # noqa: S102
            proxy = app["types_lazy_probe"]
            assert type(proxy) is types.LazyImportType  # type: ignore[attr-defined]
            assert searched == []

            first, second = proxy.resolve(), proxy.resolve()

            assert first is second and first.VALUE == 1
            assert searched == ["types_lazy_probe"]
            assert app["types_lazy_probe"] is proxy
            exec("seen = types_lazy_probe", app)  # noqa: S102
            assert app["types_lazy_probe"] is first and app["seen"] is first
        finally:
            sys.meta_path.remove(recorder)  # type: ignore[arg-type]
            sys.path.remove(str(tmp_path))
            sys.modules.pop("types_lazy_probe", None)

    @pytest.mark.skipif(sys.version_info >= (3, 15), reason="added in 3.15")
    def test_the_315_types_are_absent_before(self) -> None:
        assert not hasattr(types, "FrameLocalsProxyType")
        assert not hasattr(types, "LazyImportType")

    @pytest.mark.skipif(sys.version_info < (3, 14), reason="changed in 3.14")
    def test_union_type_is_typing_union_from_314(self) -> None:
        assert types.UnionType is typing.Union  # type: ignore[comparison-overlap]
        assert isinstance(typing.Union[int, str], types.UnionType)  # noqa: UP007

    @pytest.mark.skipif(sys.version_info >= (3, 14), reason="changed in 3.14")
    def test_union_type_is_its_own_type_before_314(self) -> None:
        assert types.UnionType is not typing.Union  # type: ignore[comparison-overlap]
        assert not isinstance(typing.Union[int, str], types.UnionType)  # noqa: UP007


class TestIsinstanceWalksTheMro:
    """`isinstance(obj, types.X)` | O(d) | O(1): an exact type match is one
    comparison; otherwise the check walks `type(obj).__mro__`."""

    @staticmethod
    def chain(depth: int) -> object:
        cls: type = object
        for index in range(depth):
            cls = type(f"C{index}", (cls,), {})
        return cls()

    @pytest.mark.timing
    def test_a_miss_costs_the_mro_length(self) -> None:
        deep = self.chain(3_000)
        shallow = object()
        assert len(type(deep).__mro__) == 3_001

        deep_ns = best_ns(lambda: isinstance(deep, types.FunctionType), inner=2_000)
        shallow_ns = best_ns(lambda: isinstance(shallow, types.FunctionType), inner=2_000)
        ratio = deep_ns / shallow_ns

        assert ratio > 5, f"3,001-entry MRO against 1: {deep_ns:.0f}ns vs {shallow_ns:.0f}ns"


class TestConstructors:
    """`FunctionType` | O(c) | O(1), and `MethodType`, `ModuleType`,
    `TracebackType`, `GenericAlias` | O(1) | O(1): each keeps references to
    what it is given rather than copying it."""

    @staticmethod
    def closure_of(cells: int) -> types.FunctionType:
        names = [f"v{index}" for index in range(cells)]
        source = (
            "def outer():\n"
            + "".join(f"    {name} = 1\n" for name in names)
            + "    def inner():\n"
            + f"        return ({', '.join(names)},)\n"
            + "    return inner\n"
        )
        namespace: dict[str, Any] = {}
        exec(source, namespace)  # noqa: S102
        inner = namespace["outer"]()
        assert len(inner.__closure__) == cells
        return inner

    def test_a_function_shares_code_globals_defaults_and_closure(self) -> None:
        inner = self.closure_of(3)
        defaults = (1, 2)

        clone = types.FunctionType(
            inner.__code__, inner.__globals__, "clone", defaults, inner.__closure__
        )

        assert clone.__code__ is inner.__code__
        assert clone.__globals__ is inner.__globals__
        assert clone.__defaults__ is defaults
        assert clone.__closure__ is inner.__closure__
        assert clone.__name__ == "clone"

    def test_a_function_allocates_nothing_for_its_closure(self) -> None:
        inner = self.closure_of(20_000)
        build = types.FunctionType
        build(inner.__code__, {}, None, None, inner.__closure__)

        peak = peak_bytes(lambda: build(inner.__code__, {}, None, None, inner.__closure__))

        assert peak < 2_000, f"a 20,000-cell function allocated {peak} bytes"

    @pytest.mark.timing
    def test_each_closure_cell_is_checked(self) -> None:
        wide = self.closure_of(20_000)
        narrow = self.closure_of(1)
        build = types.FunctionType

        wide_ns = best_ns(lambda: build(wide.__code__, {}, None, None, wide.__closure__), inner=20)
        narrow_ns = best_ns(
            lambda: build(narrow.__code__, {}, None, None, narrow.__closure__), inner=20
        )
        ratio = wide_ns / narrow_ns

        assert ratio > 10, f"20,000 cells against 1: {wide_ns:.0f}ns vs {narrow_ns:.0f}ns"

    def test_a_method_binds_without_copying(self) -> None:
        def describe(self: object) -> object:
            return self

        target = object()
        bound = types.MethodType(describe, target)

        assert bound.__func__ is describe
        assert bound.__self__ is target
        assert bound() is target

    def test_a_module_is_empty_and_unregistered(self) -> None:
        name = "_types_page_probe"
        assert name not in sys.modules

        module = types.ModuleType(name, "doc")

        assert name not in sys.modules
        assert set(vars(module)) == {"__name__", "__doc__", "__package__", "__loader__", "__spec__"}
        assert module.__doc__ == "doc"

    def test_a_traceback_links_onto_the_chain_it_is_given(self) -> None:
        try:
            raise ValueError
        except ValueError as error:
            existing = error.__traceback__
        assert existing is not None

        linked = types.TracebackType(
            existing, existing.tb_frame, existing.tb_lasti, existing.tb_lineno
        )

        assert linked.tb_next is existing

    def test_a_generic_alias_keeps_its_argument_tuple(self) -> None:
        arguments = (int,) * 100_000

        alias = types.GenericAlias(tuple, arguments)
        peak = peak_bytes(lambda: types.GenericAlias(tuple, arguments))

        assert alias.__args__ is arguments
        assert peak < 1_000, f"a 100,000-argument alias allocated {peak} bytes"


class TestSimpleNamespace:
    """`SimpleNamespace` | O(n) | O(n) to build, O(1) per attribute, and
    `vars(ns)` | O(1) | O(1): it returns the namespace's own dict."""

    def test_construction_copies_the_entries(self) -> None:
        source = {"a": 1}

        namespace = types.SimpleNamespace(**source)
        source["a"] = 2

        assert namespace.a == 1

    def test_construction_space_grows_with_the_entries(self) -> None:
        small, large = entries(10), entries(100_000)

        small_peak = peak_bytes(lambda: types.SimpleNamespace(**small))
        large_peak = peak_bytes(lambda: types.SimpleNamespace(**large))

        assert large_peak > 1_000_000, f"100,000 entries peaked at {large_peak} bytes"
        assert large_peak > small_peak * 100, (small_peak, large_peak)

    @pytest.mark.skipif(sys.version_info < (3, 13), reason="added in 3.13")
    def test_the_positional_form_copies_even_a_dict(self) -> None:
        source = entries(100_000)

        namespace = types.SimpleNamespace(source)  # type: ignore[call-arg]
        peak = peak_bytes(lambda: types.SimpleNamespace(source))  # type: ignore[call-arg]

        assert vars(namespace) is not source
        assert vars(namespace) == source
        assert peak > 1_000_000, f"a 100,000-entry dict argument peaked at {peak} bytes"
        assert types.SimpleNamespace([("a", 1)], b=2) == types.SimpleNamespace(a=1, b=2)  # type: ignore[call-arg]

    def test_vars_is_the_namespace_s_own_dict(self) -> None:
        namespace = types.SimpleNamespace(**entries(100_000))

        peak = peak_bytes(lambda: vars(namespace))

        assert vars(namespace) is namespace.__dict__
        assert peak < 1_000, f"vars() of 100,000 entries allocated {peak} bytes"
        vars(namespace)["added"] = 1
        assert namespace.added == 1

    def test_attributes_are_set_read_and_deleted(self) -> None:
        namespace = types.SimpleNamespace(a=1)

        namespace.b = 2
        del namespace.a

        assert vars(namespace) == {"b": 2}

    def test_equality_compares_each_value_and_allocates_nothing(self) -> None:
        count = 10_000
        left = types.SimpleNamespace(**{f"k{i}": CountingEq(i) for i in range(count)})
        right = types.SimpleNamespace(**{f"k{i}": CountingEq(i) for i in range(count)})
        CountingEq.compared = 0

        assert left == right
        assert CountingEq.compared == count
        assert peak_bytes(lambda: left == right) < 1_000

    def test_a_namespace_never_equals_a_dict_of_its_entries(self) -> None:
        assert types.SimpleNamespace(a=1) != {"a": 1}
        assert {"a": 1} != types.SimpleNamespace(a=1)

    def test_repr_renders_every_entry(self) -> None:
        calls: list[int] = []

        class Recorded:
            def __repr__(self) -> str:
                calls.append(1)
                return "r"

        namespace = types.SimpleNamespace(**{f"k{i}": Recorded() for i in range(1_000)})

        text = repr(namespace)

        assert len(calls) == 1_000
        assert text.startswith("namespace(k0=r, k1=r")

    @pytest.mark.skipif(sys.version_info < (3, 13), reason="added in 3.13")
    def test_copy_replace_builds_a_new_namespace(self) -> None:
        small = types.SimpleNamespace(**entries(10))
        large = types.SimpleNamespace(**entries(100_000))
        replace = copy.replace  # type: ignore[attr-defined]

        changed = replace(large, k0=-1, extra=1)
        small_peak = peak_bytes(lambda: replace(small, k0=-1))
        large_peak = peak_bytes(lambda: replace(large, k0=-1))

        assert changed is not large and large.k0 == 0
        assert changed.k0 == -1 and changed.extra == 1
        assert large_peak > small_peak * 100, (small_peak, large_peak)

    @pytest.mark.skipif(sys.version_info < (3, 13), reason="added in 3.13")
    def test_copy_replace_space_grows_with_the_changes(self) -> None:
        base = types.SimpleNamespace(**entries(10))
        few = {f"new{i}": i for i in range(10)}
        many = {f"new{i}": i for i in range(100_000)}
        replace = copy.replace  # type: ignore[attr-defined]

        few_peak = peak_bytes(lambda: replace(base, **few))
        many_peak = peak_bytes(lambda: replace(base, **many))

        assert len(vars(replace(base, **many))) == 100_010
        assert many_peak > few_peak * 100, (few_peak, many_peak)


class TestMappingProxyIsAView:
    """`MappingProxyType(mapping)` | O(1) | O(1): no copy, later changes show
    through; lookups are forwarded, and only `copy()` and `|` build a dict."""

    def test_construction_copies_nothing(self) -> None:
        data = entries(100_000)

        peak = peak_bytes(lambda: types.MappingProxyType(data))

        assert peak < 1_000, f"wrapping 100,000 entries allocated {peak} bytes"

    def test_later_changes_show_through(self) -> None:
        data = {"a": 1}
        proxy = types.MappingProxyType(data)

        data["b"] = 2

        assert proxy["b"] == 2
        assert len(proxy) == 2
        assert list(reversed(proxy)) == ["b", "a"]

    def test_a_list_or_tuple_is_rejected(self) -> None:
        for bad in ([("a", 1)], (("a", 1),)):
            with pytest.raises(TypeError, match="must be a mapping"):
                types.MappingProxyType(bad)  # type: ignore[arg-type]

    def test_each_lookup_is_one_call_on_the_mapping(self) -> None:
        mapping = CountingMapping({"a": 1})
        proxy = types.MappingProxyType(mapping)

        assert proxy["a"] == 1
        assert "a" in proxy
        assert len(proxy) == 1

        assert mapping.calls == ["getitem", "contains", "len"]

    def test_get_does_not_raise(self) -> None:
        proxy = types.MappingProxyType({"a": 1})

        assert proxy.get("a") == 1
        assert proxy.get("z") is None
        assert proxy.get("z", 0) == 0

    def test_views_are_the_mapping_s_own(self) -> None:
        data = entries(100_000)
        proxy = types.MappingProxyType(data)

        keys = proxy.keys()
        values, items = proxy.values(), proxy.items()
        peaks = [peak_bytes(method) for method in (proxy.keys, proxy.values, proxy.items)]
        data["added"] = -1

        assert "added" in keys and -1 in values and ("added", -1) in items
        assert type(keys) is type(data.keys())
        assert max(peaks) < 1_000, f"views of 100,000 entries allocated {peaks} bytes"

    def test_iteration_holds_no_copy(self) -> None:
        data = entries(100_000)
        proxy = types.MappingProxyType(data)

        peaks = [peak_bytes(lambda: iter(proxy)), peak_bytes(lambda: reversed(proxy))]

        assert max(peaks) < 1_000, peaks
        assert sum(1 for _ in proxy) == len(data)

    def test_copy_is_a_writable_dict(self) -> None:
        data = entries(100_000)
        proxy = types.MappingProxyType(data)

        snapshot = proxy.copy()
        peak = peak_bytes(proxy.copy)
        snapshot["added"] = 1

        assert type(snapshot) is dict
        assert "added" not in proxy
        assert peak > 1_000_000, f"copying 100,000 entries peaked at {peak} bytes"

    def test_union_builds_a_new_dict_on_either_side(self) -> None:
        proxy = types.MappingProxyType({"a": 1})

        assert type(proxy | {"b": 2}) is dict
        assert type({"b": 2} | proxy) is dict
        assert proxy | {"a": 2} == {"a": 2}
        assert "b" not in proxy

    def test_in_place_union_raises(self) -> None:
        proxy = types.MappingProxyType({"a": 1})

        with pytest.raises(TypeError, match="use '\\|' instead"):
            proxy |= {"b": 2}  # type: ignore[misc]

    def test_union_space_grows_with_both_operands(self) -> None:
        small, large = entries(10), entries(100_000)
        small_proxy, large_proxy = types.MappingProxyType(small), types.MappingProxyType(large)

        peaks = {
            "small|small": peak_bytes(lambda: small_proxy | small),
            "large|small": peak_bytes(lambda: large_proxy | small),
            "small|large": peak_bytes(lambda: small_proxy | large),
        }

        assert peaks["large|small"] > peaks["small|small"] * 100, peaks
        assert peaks["small|large"] > peaks["small|small"] * 100, peaks

    def test_equality_is_the_mapping_s_and_allocates_nothing(self) -> None:
        count = 10_000
        left = types.MappingProxyType({f"k{i}": CountingEq(i) for i in range(count)})
        right = {f"k{i}": CountingEq(i) for i in range(count)}
        CountingEq.compared = 0

        assert left == right
        assert CountingEq.compared == count
        assert peak_bytes(lambda: left == right) < 1_000


class TestDynamicClassCreation:
    """`new_class` | O(b + n), `prepare_class` | O(b) | O(1), `resolve_bases` |
    O(b) | O(b), and `get_original_bases` | O(1) | O(1)."""

    def test_new_class_runs_the_body_once_on_the_prepared_namespace(self) -> None:
        events: list[str] = []

        class Recorder(dict[str, Any]):
            pass

        class Meta(type):
            @classmethod
            def __prepare__(mcs, name: str, bases: tuple[type, ...], **kwds: Any) -> Recorder:
                events.append(f"prepare {sorted(kwds)}")
                return Recorder()

            def __new__(
                mcs, name: str, bases: tuple[type, ...], ns: dict[str, Any], **kwds: Any
            ) -> Meta:
                assert type(ns) is Recorder
                events.append("new")
                return super().__new__(mcs, name, bases, dict(ns))

            def __init__(cls, *args: Any, **kwds: Any) -> None:
                super().__init__(*args)

        def body(ns: dict[str, Any]) -> None:
            assert type(ns) is Recorder
            events.append("body")
            ns["x"] = 1

        created = types.new_class("Built", (), {"metaclass": Meta, "flag": True}, body)

        assert events == ["prepare ['flag']", "body", "new"]
        assert created.x == 1  # type: ignore[attr-defined]

    def test_new_class_resolves_aliases_and_keeps_the_originals(self) -> None:
        resolved = types.new_class("Scores", (list[int],))
        plain = types.new_class("Plain", (int,))

        assert resolved.__bases__ == (list,)
        assert resolved.__dict__["__orig_bases__"] == (list[int],)
        assert "__orig_bases__" not in plain.__dict__

    def test_type_rejects_an_alias_base(self) -> None:
        with pytest.raises(TypeError, match="new_class"):
            type("Scores", (list[int],), {})

    def test_type_skips_prepare_where_new_class_calls_it(self) -> None:
        prepared: list[str] = []

        class Meta(type):
            @classmethod
            def __prepare__(mcs, name: str, bases: tuple[type, ...], **kwds: Any) -> dict[str, Any]:
                prepared.append(name)
                return {}

        base = Meta("Base", (), {})
        prepared.clear()

        direct = type("Direct", (base,), {})
        built = types.new_class("Built", (base,))

        assert type(direct) is Meta and type(built) is Meta
        assert prepared == ["Built"]

    def test_new_class_space_grows_with_the_namespace(self) -> None:
        def build(size: int) -> Callable[[], type]:
            names = [f"a{index}" for index in range(size)]
            return lambda: types.new_class(
                "Wide", (), None, lambda ns: ns.update(dict.fromkeys(names))
            )

        small, large = build(10), build(10_000)
        small()  # warm
        large()

        peaks = [peak_bytes(small), peak_bytes(large)]

        assert peaks[1] > peaks[0] * 20, f"10 against 10,000 namespace entries: {peaks}"

    def test_prepare_class_copies_kwds_and_pops_the_metaclass(self) -> None:
        kwds = {"metaclass": type, "flag": True}

        meta, namespace, rest = types.prepare_class("X", (), kwds)

        assert meta is type and namespace == {}
        assert rest == {"flag": True}
        assert kwds == {"metaclass": type, "flag": True}

    def test_prepare_class_picks_the_most_derived_metaclass(self) -> None:
        class Meta(type):
            pass

        class Base(metaclass=Meta):
            pass

        class Other(type):
            pass

        class Unrelated(metaclass=Other):
            pass

        assert types.prepare_class("X", (Base,))[0] is Meta
        assert types.prepare_class("X", (Base,), {"metaclass": type})[0] is Meta
        with pytest.raises(TypeError, match="metaclass conflict"):
            types.prepare_class("X", (Base, Unrelated))

    def test_prepare_class_allocates_nothing_per_base(self) -> None:
        bases = (object,) * 100_000
        types.prepare_class("X", bases)

        peak = peak_bytes(lambda: types.prepare_class("X", bases))

        assert peak < 2_000, f"100,000 bases allocated {peak} bytes"

    @pytest.mark.timing
    def test_prepare_class_visits_each_base(self) -> None:
        few, many = (object,) * 1_000, (object,) * 100_000

        few_ns = best_ns(lambda: types.prepare_class("X", few), inner=3)
        many_ns = best_ns(lambda: types.prepare_class("X", many), inner=3)
        ratio = many_ns / few_ns

        assert ratio > 20, f"100x the bases cost x{ratio:.1f} ({few_ns:.0f}ns to {many_ns:.0f}ns)"

    def test_resolve_bases_returns_the_same_tuple_when_nothing_changes(self) -> None:
        bases = (int,) * 100_000

        peak = peak_bytes(lambda: types.resolve_bases(bases))

        assert types.resolve_bases(bases) is bases
        assert peak > 500_000, f"100,000 bases peaked at {peak} bytes; the row claims O(b)"

    def test_resolve_bases_calls_each_mro_entries_once_with_all_bases(self) -> None:
        seen: list[tuple[object, ...]] = []

        class Entry:
            def __mro_entries__(self, bases: tuple[object, ...]) -> tuple[type, ...]:
                seen.append(bases)
                return (int, str)

        first, second = Entry(), Entry()
        bases = (first, float, second)

        assert types.resolve_bases(bases) == (int, str, float, int, str)
        assert seen == [bases, bases]

    @pytest.mark.timing
    @pytest.mark.parametrize("replacement", [(int, str), ()], ids=["two", "none"])
    def test_each_base_not_replaced_by_one_costs_another_pass(
        self, replacement: tuple[type, ...]
    ) -> None:
        class Entry:
            def __mro_entries__(self, bases: tuple[object, ...]) -> tuple[type, ...]:
                return replacement

        few = tuple(Entry() for _ in range(1_000))
        many = tuple(Entry() for _ in range(30_000))

        assert len(types.resolve_bases(many)) == 30_000 * len(replacement)
        few_ns = best_ns(lambda: types.resolve_bases(few), repeats=3)
        many_ns = best_ns(lambda: types.resolve_bases(many), repeats=3)
        ratio = many_ns / few_ns

        assert ratio > 100, f"30x the replaced bases cost x{ratio:.0f}; linear would be x30"

    @pytest.mark.skipif(sys.version_info < (3, 12), reason="added in 3.12")
    def test_get_original_bases_returns_the_stored_tuple(self) -> None:
        resolved = types.new_class("Scores", (list[int],))
        get_original_bases = types.get_original_bases  # type: ignore[attr-defined]

        assert get_original_bases(resolved) is resolved.__dict__["__orig_bases__"]
        assert get_original_bases(int) is int.__bases__
        with pytest.raises(TypeError, match="Expected an instance of type"):
            get_original_bases(1)


class TestCoroutineAdapters:
    """`coroutine(gen_func)` | O(k) | O(k): the same function comes back with a
    flagged copy of its code; `DynamicClassAttribute` | O(1) | O(1)."""

    @staticmethod
    def generator_function(statements: int) -> types.FunctionType:
        source = (
            "def generate():\n"
            + "".join(f"    x{index} = {index}\n" for index in range(statements))
            + "    yield 1\n"
        )
        namespace: dict[str, Any] = {}
        exec(source, namespace)  # noqa: S102
        return namespace["generate"]

    def test_a_generator_function_comes_back_itself_with_new_code(self) -> None:
        function = self.generator_function(3)
        original = function.__code__

        marked = types.coroutine(function)

        assert marked is function
        assert function.__code__ is not original
        assert function.__code__.co_flags & 0x100  # CO_ITERABLE_COROUTINE

    def test_a_coroutine_function_comes_back_unchanged(self) -> None:
        async def native() -> None:
            pass

        code = native.__code__

        assert types.coroutine(native) is native
        assert native.__code__ is code

    def test_any_other_callable_is_wrapped(self) -> None:
        def factory() -> Iterator[int]:
            return iter([])

        wrapped = types.coroutine(factory)

        assert wrapped is not factory
        assert wrapped.__wrapped__ is factory  # type: ignore[attr-defined]

    def test_the_space_follows_the_code_size(self) -> None:
        def peak_for(statements: int) -> int:
            functions = iter([self.generator_function(statements) for _ in range(3)])
            types.coroutine(next(functions))  # warm
            return peak_bytes(lambda: types.coroutine(next(functions)))

        small, large = peak_for(10), peak_for(10_000)

        assert large > small * 100, f"10 against 10,000 statements: {small}, {large}"

    def test_dynamic_class_attribute_routes_class_access(self) -> None:
        class Meta(type):
            def __getattr__(cls, name: str) -> str:
                return f"class {name}"

        class Holder(metaclass=Meta):
            @types.DynamicClassAttribute
            def value(self) -> str:
                return "instance"

        assert Holder().value == "instance"
        assert Holder.value == "class value"  # type: ignore[attr-defined]

    def test_an_abstract_getter_returns_the_descriptor_on_the_class(self) -> None:
        @abc.abstractmethod
        def value(self: object) -> str:
            return "instance"

        descriptor = types.DynamicClassAttribute(value)

        class Holder:
            attribute = descriptor

        assert Holder.attribute is descriptor


ORDERINGS = ("__lt__", "__le__", "__gt__", "__ge__")


class CountingArgument:
    """A generic argument that counts the comparisons and hashes made of it."""

    compared = 0
    hashed = 0

    def __init__(self, value: int) -> None:
        self.value = value

    def __eq__(self, other: object) -> bool:
        CountingArgument.compared += 1
        return isinstance(other, CountingArgument) and other.value == self.value

    def __hash__(self) -> int:
        CountingArgument.hashed += 1
        return hash(self.value)

    @classmethod
    def reset(cls) -> None:
        cls.compared = cls.hashed = 0


def assert_unordered(left: Any, right: Any) -> None:
    """The four ordering methods decline, and `<` raises."""
    for name in ORDERINGS:
        assert getattr(type(left), name)(left, right) is NotImplemented, (left, name)
    with pytest.raises(TypeError, match="not supported between"):
        operator.lt(left, right)


def function_of(statements: int, tail: str = "return None") -> types.FunctionType:
    """A function taking `use`, with one local variable per statement."""
    source = (
        "def body(use=None):\n"
        + "".join(f"    v{index} = {index + 2_000}\n" for index in range(statements))
        + f"    {tail}\n"
    )
    namespace: dict[str, Any] = {"sys": sys}
    exec(source, namespace)  # noqa: S102
    return namespace["body"]


def with_frame(variables: int, use: Callable[[types.FrameType], Any]) -> Any:
    """Call `use` with the live frame of a function that has `variables` locals."""
    return function_of(variables, "return use(sys._getframe())")(use)


class TestSimpleNamespaceDunders:
    """Attribute access is one dict operation, ordering is refused, and
    `__reduce__()` | O(1) | O(1) hands over the namespace's own dict."""

    def test_the_attribute_methods_work_on_the_dict(self) -> None:
        namespace: Any = types.SimpleNamespace(a=1)

        types.SimpleNamespace.__setattr__(namespace, "b", 2)
        types.SimpleNamespace.__delattr__(namespace, "a")

        assert types.SimpleNamespace.__getattribute__(namespace, "b") == 2
        assert vars(namespace) == {"b": 2}

    def test_ordering_is_refused(self) -> None:
        left: Any = types.SimpleNamespace(a=1)
        right: Any = types.SimpleNamespace(a=2)

        for compare in (operator.lt, operator.le, operator.gt, operator.ge):
            with pytest.raises(TypeError, match="not supported between"):
                compare(left, right)

    def test_inequality_compares_each_value(self) -> None:
        left = types.SimpleNamespace(**{f"k{i}": CountingEq(i) for i in range(1_000)})
        right = types.SimpleNamespace(**{f"k{i}": CountingEq(i) for i in range(1_000)})
        CountingEq.compared = 0

        assert not left != right
        assert CountingEq.compared == 1_000

    def test_reduce_hands_over_the_namespace_s_own_dict(self) -> None:
        namespace = types.SimpleNamespace(a=1)

        kind, arguments, state = namespace.__reduce__()  # type: ignore[misc]

        assert kind is types.SimpleNamespace and arguments == ()
        assert state is vars(namespace)
        assert pickle.loads(pickle.dumps(namespace)) == namespace  # noqa: S301

    @pytest.mark.skipif(sys.version_info < (3, 13), reason="version: added in 3.13")
    def test_dunder_replace_is_copy_replace(self) -> None:
        namespace: Any = types.SimpleNamespace(a=1, b=2)

        assert namespace.__replace__(b=3) == types.SimpleNamespace(a=1, b=3)
        assert namespace.b == 2


class TestMappingProxyDunders:
    """Every method is the mapping's, except that ordering and `|=` are refused
    and that from 3.15 `==` first copies the dict for most other types."""

    @pytest.fixture
    def proxy(self) -> Any:
        return types.MappingProxyType({"a": 1, "b": 2})

    def test_the_forwarding_methods(self, proxy: Any) -> None:
        kind: Any = types.MappingProxyType

        assert kind.__getitem__(proxy, "a") == 1
        assert kind.__contains__(proxy, "b") and not kind.__contains__(proxy, "c")
        assert kind.__len__(proxy) == 2
        assert type(kind.__iter__(proxy)) is type(iter({}))
        assert type(kind.__reversed__(proxy)) is type(reversed({}))
        assert kind.__or__(proxy, {"c": 3}) == {"a": 1, "b": 2, "c": 3}
        assert list(kind.__ror__(proxy, {"c": 3})) == ["c", "a", "b"]
        assert kind.__eq__(proxy, {"a": 1, "b": 2}) is True
        assert kind.__ne__(proxy, {"a": 1, "b": 2}) is False
        with pytest.raises(TypeError, match="use '\\|' instead"):
            kind.__ior__(proxy, {})

    def test_ordering_raises_for_a_dict(self, proxy: Any) -> None:
        others: list[Any] = [{"a": 1}, proxy]
        for other in others:
            for compare in (operator.lt, operator.le, operator.gt, operator.ge):
                with pytest.raises(TypeError, match="not supported between"):
                    compare(proxy, other)

    def test_ordering_never_copies_the_dict(self) -> None:
        proxy: Any = types.MappingProxyType(entries(20_000))

        def refused() -> None:
            with pytest.raises(TypeError, match="not supported between"):
                operator.lt(proxy, 5)

        refused()
        assert peak_bytes(refused) < 20_000

    def test_equality_copies_the_dict_from_315_for_other_types(self) -> None:
        data = entries(20_000)
        proxy = types.MappingProxyType(data)
        shared: list[Any] = [
            {},
            dict(data),
            types.MappingProxyType(dict(data)),
            collections.OrderedDict(data),
        ]
        copied: list[Any] = [5, collections.Counter(), collections.defaultdict(int, data)]
        if sys.version_info >= (3, 15):
            shared.append(frozendict(data))  # type: ignore[name-defined]  # noqa: F821

        for other in shared:
            peak = peak_bytes(lambda other=other: proxy == other)
            assert peak < 2_000, f"== {type(other).__name__} allocated {peak} bytes"
        for other in copied:
            peak = peak_bytes(lambda other=other: proxy == other)
            if sys.version_info >= (3, 15):
                assert peak > 200_000, f"== {type(other).__name__} allocated {peak} bytes"
            else:
                assert peak < 2_000, f"== {type(other).__name__} allocated {peak} bytes"

    def test_a_proxy_over_a_dict_is_unhashable(self, proxy: Any) -> None:
        with pytest.raises(TypeError, match="unhashable type"):
            hash(proxy)

    def test_the_hash_is_the_mapping_s_from_312(self) -> None:
        class Hashable(dict[str, int]):
            def __hash__(self) -> int:  # type: ignore[override]
                return 1_234

        proxy = types.MappingProxyType(Hashable(a=1))

        if sys.version_info >= (3, 12):
            assert hash(proxy) == 1_234
            assert {proxy: "found"}[proxy] == "found"
        else:
            with pytest.raises(TypeError, match="unhashable type"):
                hash(proxy)

    def test_repr_wraps_the_mapping_s_and_str_does_not(self) -> None:
        calls: list[int] = []

        class Recorded:
            def __repr__(self) -> str:
                calls.append(1)
                return "r"

        proxy = types.MappingProxyType({index: Recorded() for index in range(1_000)})

        assert repr(proxy).startswith("mappingproxy({0: r, 1: r")
        assert len(calls) == 1_000
        assert str(proxy).startswith("{0: r, 1: r")
        assert len(calls) == 2_000

    def test_the_mapping_s_other_methods_are_not_passed_on(self) -> None:
        proxy: Any = types.MappingProxyType(collections.OrderedDict(a=1))

        assert proxy.__getattribute__("get")("a") == 1
        assert not hasattr(proxy, "move_to_end")

    def test_subscription_is_a_generic_alias(self) -> None:
        assert type(types.MappingProxyType[str, int]) is types.GenericAlias


@pytest.mark.skipif(sys.version_info < (3, 13), reason="version: f_locals is a dict before 3.13")
class TestFrameLocalsProxy:
    """A name is found by scanning the frame's variables, O(v), so whatever
    looks up every name, `dict(proxy)` among them, is O(v**2)."""

    def test_a_missing_or_present_name_is_found_by_type_and_value(self) -> None:
        def use(frame: types.FrameType) -> None:
            proxy: Any = frame.f_locals

            assert proxy["v0"] == 2_000 and proxy.__getitem__("v1") == 2_001
            assert "v2" in proxy and not proxy.__contains__("v3")
            assert proxy.get("v3") is None and proxy.get("v3", 5) == 5
            with pytest.raises(KeyError):
                proxy["v3"]

        with_frame(3, use)

    @pytest.mark.timing
    def test_a_lookup_and_a_count_scan_the_variables(self) -> None:
        def measure(variables: int) -> dict[str, float]:
            last = f"v{variables - 1}"

            def use(frame: types.FrameType) -> dict[str, float]:
                proxy: Any = frame.f_locals
                return {
                    "getitem": best_ns(lambda: proxy[last], inner=20),
                    "contains": best_ns(lambda: "absent" in proxy, inner=20),
                    "len": best_ns(lambda: len(proxy), inner=20),
                    "set": best_ns(lambda: proxy.__setitem__(last, None), inner=20),
                    "del": best_ns(lambda: proxy.pop("absent", None), inner=20),
                }

            return with_frame(variables, use)

        few, many = measure(50), measure(5_000)

        for name, few_ns in few.items():
            ratio = many[name] / few_ns
            assert ratio > 8, f"{name}: 100x the variables cost x{ratio:.1f}"

    def test_iteration_builds_a_list(self) -> None:
        def use(frame: types.FrameType) -> int:
            proxy: Any = frame.f_locals
            views = (proxy.keys(), proxy.values(), proxy.items(), reversed(proxy))

            assert all(type(view) is list for view in views)
            assert next(iter(proxy)) == "use" and views[3] == views[0][::-1]
            proxy["added"] = 1
            assert "added" not in views[0]
            return peak_bytes(lambda: iter(proxy))

        few, many = with_frame(10, use), with_frame(10_000, use)

        assert many > few * 40 and many > 50_000, (few, many)

    @pytest.mark.timing
    def test_copying_looks_every_name_up(self) -> None:
        def measure(variables: int) -> dict[str, float]:
            def use(frame: types.FrameType) -> dict[str, float]:
                proxy: Any = frame.f_locals
                return {
                    "dict": best_ns(lambda: dict(proxy), repeats=3),
                    "copy": best_ns(proxy.copy, repeats=3),
                    "or": best_ns(lambda: proxy | {}, repeats=3),
                    "ror": best_ns(lambda: {} | proxy, repeats=3),
                    "eq": best_ns(lambda: proxy == {}, repeats=3),
                    "repr": best_ns(lambda: repr(proxy), repeats=3),
                }

            return with_frame(variables, use)

        few, many = measure(1_000), measure(16_000)

        for name, few_ns in few.items():
            ratio = many[name] / few_ns
            assert ratio > 45, f"{name}: 16x the variables cost x{ratio:.0f}; linear is x16"

    def test_a_write_changes_the_variable_and_only_an_added_name_is_deleted(self) -> None:
        def body() -> tuple[int, int]:
            value, other = 1, 2
            proxy: Any = sys._getframe().f_locals  # noqa: SLF001
            proxy.__setitem__("value", 3)
            proxy |= {"other": 4, "extra": 5}
            proxy.update({"another": 6})

            assert proxy.setdefault("value", 9) == 3
            assert sys._getframe().f_locals["extra"] == 5  # noqa: SLF001
            del proxy["extra"]
            assert proxy.pop("another") == 6
            assert "extra" not in proxy and "another" not in proxy
            with pytest.raises(ValueError, match="cannot remove local variables"):
                del proxy["value"]
            with pytest.raises(ValueError, match="cannot remove local variables"):
                proxy.pop("value")
            return value, other

        assert body() == (3, 4)

    def test_len_counts_the_variables_that_have_a_value(self) -> None:
        def body() -> tuple[int, int]:
            value, before = 1, 0
            proxy = sys._getframe().f_locals  # noqa: SLF001
            before = len(proxy)
            del value
            return before, proxy.__len__()

        assert body() == (3, 2)

    def test_a_replaced_value_is_kept_and_recopied_from_314(self) -> None:
        class Value:
            pass

        def body() -> tuple[bool, int, int]:
            value: object = Value()
            replaced = weakref.ref(value)
            proxy = sys._getframe().f_locals  # noqa: SLF001
            proxy["value"] = Value()
            kept = replaced() is not None
            early = peak_bytes(lambda: proxy.__setitem__("value", Value()))
            for _ in range(5_000):
                proxy["value"] = Value()
            later = peak_bytes(lambda: proxy.__setitem__("value", Value()))
            return kept, early, later

        kept, early, later = body()

        assert early < 2_000
        if sys.version_info >= (3, 14):
            assert kept and later > 40_000, f"a write after 5,000 allocated {later} bytes"
        else:
            assert not kept and later < 2_000, f"a write after 5,000 allocated {later} bytes"

    def test_union_takes_a_dict_or_a_proxy_and_gives_a_dict(self) -> None:
        def use(frame: types.FrameType) -> None:
            proxy: Any = frame.f_locals

            for merged in (proxy | {"x": 1}, {"x": 1} | proxy, proxy.copy(), proxy | proxy):
                assert type(merged) is dict and merged["v0"] == 2_000
            assert proxy.__ror__({"x": 1}) == {"x": 1} | proxy
            for name in ("__or__", "__ior__"):
                assert getattr(proxy, name)([]) is NotImplemented

        with_frame(1, use)

    def test_two_proxies_are_equal_for_one_frame(self) -> None:
        def body() -> types.FrameType:
            value = 1  # noqa: F841
            return sys._getframe()  # noqa: SLF001

        frame = body()
        proxy: Any = frame.f_locals
        other: Any = body().f_locals

        assert dict(proxy) == dict(other)
        assert proxy is not frame.f_locals
        assert proxy == frame.f_locals and not proxy != frame.f_locals
        assert proxy != other
        assert proxy.__eq__(5) is NotImplemented and proxy.__ne__(5) is NotImplemented
        assert proxy == {"value": 1}

    def test_ordering_raises(self) -> None:
        def use(frame: types.FrameType) -> None:
            proxy: Any = frame.f_locals

            assert_unordered(proxy, frame.f_locals)
            for name in ORDERINGS:
                with pytest.raises(TypeError, match="between instances of 'dict' and 'dict'"):
                    getattr(proxy, name)({})

        with_frame(1, use)

    def test_repr_is_the_dict_s(self) -> None:
        def body() -> str:
            value = 1  # noqa: F841
            return repr(sys._getframe().f_locals)  # noqa: SLF001

        assert body() == "{'value': 1}"


class Method:
    """An unhashable class with a long `repr()`, whose `==` must not be called."""

    __hash__ = None  # type: ignore[assignment]

    def __eq__(self, other: object) -> bool:
        raise AssertionError("the instance was compared")

    def __repr__(self) -> str:
        return "x" * 5_000

    def method(self) -> Method:
        return self


class TestCallables:
    """Functions and bound methods compare by identity of what they bind; a
    bound method's `repr()` holds its instance's."""

    def test_calls_go_through(self) -> None:
        instance = Method()
        cases: list[tuple[Any, tuple[Any, ...], Any]] = [
            (Method.method, (instance,), instance),
            (instance.method, (), instance),
            (len, ("ab",), 2),
            ("ab".__len__, (), 2),
        ]

        for callable_, arguments, expected in cases:
            result = type(callable_).__call__(callable_, *arguments)
            assert result is expected

    def test_a_function_binds_a_new_method_each_time(self) -> None:
        instance = Method()
        function: Any = Method.__dict__["method"]

        first, second = function.__get__(instance, Method), function.__get__(instance, Method)

        assert type(first) is types.MethodType and first is not second
        assert function.__get__(None, Method) is function

    def test_a_method_on_a_class_is_not_bound_again(self) -> None:
        bound: Any = Method().method

        class Holder:
            stored = bound

        assert Holder().stored is bound
        if sys.version_info >= (3, 13):
            assert types.MethodType.__get__(bound, Holder(), Holder) is bound  # type: ignore[attr-defined]
        else:
            assert "__get__" not in vars(types.MethodType)

    def test_equality_ignores_the_instance_s_own(self) -> None:
        first: Any = Method()
        second: Any = Method()

        assert first.method == first.method and not first.method != first.method
        assert first.method != second.method
        assert hash(first.method) == hash(first.method)

    def test_equality_of_the_c_methods(self) -> None:
        first: list[int] = []
        second: list[int] = []

        for name in ("append", "__len__"):
            one, again, other = getattr(first, name), getattr(first, name), getattr(second, name)
            assert one is not again and one == again and hash(one) == hash(again)
            kind: Any = type(one)
            assert one != other and kind.__ne__(one, other) is True

    def test_a_function_equals_only_itself(self) -> None:
        def make() -> Callable[[], None]:
            return lambda: None

        first, second = make(), make()

        assert first == first and first != second  # noqa: PLR0124
        assert first.__code__ is second.__code__

    def test_ordering_is_refused(self) -> None:
        def plain() -> None:
            pass

        for callable_ in (plain, Method().method, len, [].__len__):
            assert_unordered(callable_, callable_)

    def test_a_bound_method_s_repr_contains_the_instance_s(self) -> None:
        def plain() -> None:
            pass

        assert "x" * 5_000 in repr(Method().method)
        big = list(range(5_000))
        for callable_ in (plain, big.append, big.__len__, len):
            assert len(repr(callable_)) < 200

    def test_a_method_reads_its_function_s_attributes_and_stores_none(self) -> None:
        def tagged(self: object) -> None:
            pass

        tagged.tag = 1  # type: ignore[attr-defined]
        bound: Any = types.MethodType(tagged, 5)

        assert bound.__getattribute__("tag") == 1
        with pytest.raises(AttributeError):
            bound.tag = 2
        with pytest.raises(AttributeError):
            del bound.tag
        assert bound.__func__.tag == 1

    @pytest.mark.skipif(
        sys.version_info < (3, 14), reason="version: annotations are lazy from 3.14"
    )
    def test_the_first_read_of_annotations_evaluates_them(self) -> None:
        evaluated: list[int] = []
        namespace: dict[str, Any] = {"note": lambda: evaluated.append(1) or int}
        source = compile("def f(x: note()): pass", "a.py", "exec", dont_inherit=True)
        exec(source, namespace)  # noqa: S102

        assert evaluated == []
        assert namespace["f"].__annotations__ == {"x": int} and evaluated == [1]
        assert namespace["f"].__annotations__ == {"x": int} and evaluated == [1]

    def test_reduce_names_the_instance_and_the_method(self) -> None:
        instance: list[int] = [1]
        bound = Method().method

        for method, owner, name in (
            (instance.append, instance, "append"),
            (instance.__len__, instance, "__len__"),
            (bound, bound.__self__, "method"),
        ):
            function, arguments = method.__reduce__()  # type: ignore[misc]
            assert function is getattr
            assert arguments[0] is owner and arguments[1] == name
        assert len.__reduce__() == "len"


class TestDescriptors:
    """`__call__`, `__get__`, `__set__` and `__delete__` | O(d) | O(1): each
    checks the instance's type, walking its MRO when it is not an exact match."""

    @staticmethod
    def far_subclasses(depth: int, bases: tuple[type, ...]) -> list[Any]:
        """A subclass of each base that has `depth` classes before it in its MRO."""
        filler: type = object
        for index in range(depth):
            filler = type(f"D{index}", (filler,), {"__slots__": ()})
        found = [type(f"Far{base.__name__}", (filler, base), {"__slots__": ()}) for base in bases]
        for cls, base in zip(found, bases, strict=True):
            assert cls.__mro__.index(base) == depth + 1
        return found

    @pytest.mark.timing
    def test_the_type_check_walks_the_mro(self) -> None:
        class Slotted:
            __slots__ = ("field",)

        deep_list, deep_slotted, deep_dict, deep_exception = self.far_subclasses(
            2_000, (list, Slotted, dict, BaseException)
        )
        member: Any = Slotted.__dict__["field"]
        getset: Any = BaseException.__dict__["__traceback__"]
        fromkeys: Any = dict.__dict__["fromkeys"]
        near, far = Slotted(), deep_slotted()
        near.field = far.field = 1  # type: ignore[attr-defined]
        error, deep_error = BaseException(), deep_exception()
        items, deep_items = [1], deep_list([1])
        count: Any = list.count
        length: Any = list.__len__

        def cases(slot: Any, sequence: Any, exc: Any, cls: Any) -> dict[str, Callable[[], Any]]:
            return {
                "member get": lambda: member.__get__(slot),
                "member set": lambda: member.__set__(slot, 1),
                "getset get": lambda: getset.__get__(exc),
                "getset set": lambda: getset.__set__(exc, None),
                "method get": lambda: count.__get__(sequence),
                "method call": lambda: count(sequence, 1),
                "wrapper get": lambda: length.__get__(sequence),
                "wrapper call": lambda: length(sequence),
                "classmethod get": lambda: fromkeys.__get__(None, cls),
            }

        shallow = cases(near, items, error, dict)
        deep = cases(far, deep_items, deep_error, deep_dict)

        for name in shallow:
            deep_ns = best_ns(deep[name], inner=1_000)
            shallow_ns = best_ns(shallow[name], inner=1_000)
            ratio = deep_ns / shallow_ns
            assert ratio > 4, f"{name}: 2,000 levels cost x{ratio:.1f}"

    def test_the_wrong_type_is_refused(self) -> None:
        fromkeys: Any = dict.__dict__["fromkeys"]
        code: Any = types.FunctionType.__dict__["__code__"]
        module: Any = types.FunctionType.__dict__["__globals__"]

        assert fromkeys(dict, "ab") == {"a": None, "b": None}
        for refused in (
            lambda: str.join(5, []),  # type: ignore[arg-type]
            lambda: str.__len__(5),  # type: ignore[arg-type]
            lambda: fromkeys(int, "ab"),
            lambda: str.join.__get__(5),  # type: ignore[attr-defined]
            lambda: str.__len__.__get__(5),
            lambda: code.__get__(5),
            lambda: module.__get__(5),
            lambda: code.__set__(5, None),
            lambda: module.__delete__(5),
        ):
            with pytest.raises(TypeError):
                refused()

    def test_binding_builds_a_method_and_class_access_does_not(self) -> None:
        join: Any = str.join
        length: Any = str.__len__
        fromkeys: Any = dict.__dict__["fromkeys"]

        assert type(join.__get__("-")) is types.BuiltinFunctionType
        assert type(length.__get__("-")) is types.MethodWrapperType
        assert join.__get__(None, str) is join and length.__get__(None, str) is length
        assert fromkeys.__get__(None, dict).__self__ is dict
        member: Any = types.FunctionType.__dict__["__globals__"]
        getset: Any = types.FunctionType.__dict__["__code__"]
        for descriptor in (member, getset):
            assert descriptor.__get__(None, types.FunctionType) is descriptor

    def test_slots_are_member_descriptors(self) -> None:
        class Slotted:
            __slots__ = ("field",)

        member: Any = Slotted.__dict__["field"]
        instance: Any = Slotted()

        assert type(member) is types.MemberDescriptorType
        member.__set__(instance, 1)
        assert instance.field == 1 and member.__get__(instance) == 1
        member.__delete__(instance)
        assert not hasattr(instance, "field")

    def test_a_read_only_attribute_refuses_a_value(self) -> None:
        def plain() -> None:
            pass

        for owner, name, instance in (
            (types.FunctionType, "__globals__", plain),
            (types.GeneratorType, "gi_running", (_ for _ in ())),
        ):
            descriptor = owner.__dict__[name]
            with pytest.raises(AttributeError):
                descriptor.__set__(instance, {})
            with pytest.raises(AttributeError):
                descriptor.__delete__(instance)

    def test_reduce_names_the_class_and_the_attribute(self) -> None:
        member: Any = types.FunctionType.__dict__["__globals__"]

        assert str.join.__reduce__() == (getattr, (str, "join"))
        assert str.__len__.__reduce__() == (getattr, (str, "__len__"))
        assert member.__reduce__() == (getattr, (types.FunctionType, "__globals__"))
        for refused in (dict.__dict__["fromkeys"], types.FunctionType.__dict__["__code__"]):
            with pytest.raises(TypeError, match="cannot pickle"):
                pickle.dumps(refused)

    def test_repr_and_attributes(self) -> None:
        for descriptor, name in (
            (str.join, "join"),
            (str.__len__, "__len__"),
            (dict.__dict__["fromkeys"], "fromkeys"),
            (types.FunctionType.__dict__["__code__"], "__code__"),
            (types.FunctionType.__dict__["__globals__"], "__globals__"),
        ):
            assert f"'{name}' of '" in repr(descriptor)
            assert descriptor.__getattribute__("__name__") == name


class TestDynamicClassAttributeDunders:
    """Plus one call of the getter, setter or deleter, or `AttributeError`."""

    def test_each_operation_is_one_call(self) -> None:
        calls: list[str] = []

        class Holder:
            full = types.DynamicClassAttribute(
                lambda self: calls.append("get"),
                lambda self, value: calls.append("set"),
                lambda self: calls.append("delete"),
            )
            empty = types.DynamicClassAttribute(None, doc="nothing")

        holder: Any = Holder()
        assert holder.full is None
        holder.full = 1
        del holder.full

        assert calls == ["get", "set", "delete"]
        with pytest.raises(AttributeError):
            getattr(holder, "empty")  # noqa: B009
        with pytest.raises(AttributeError):
            holder.empty = 1
        with pytest.raises(AttributeError):
            del holder.empty


class TestGenerators:
    """`__next__` runs the body to its next `yield`; `__iter__`, `__aiter__`,
    `__await__` and `__anext__` run none of it."""

    def test_next_runs_to_the_next_yield(self) -> None:
        events: list[int] = []

        def generate() -> Iterator[int]:
            events.append(1)
            yield 1
            events.append(2)
            yield 2

        generator = generate()

        assert iter(generator) is generator and events == []
        assert next(generator) == 1 and events == [1]
        assert generator.__next__() == 2 and events == [1, 2]

    def test_awaiting_objects_run_nothing(self) -> None:
        events: list[int] = []

        async def coroutine() -> int:
            events.append(1)
            return 5

        async def generate() -> typing.AsyncIterator[int]:
            events.append(2)
            yield 6

        first, agen = coroutine(), generate()
        waiting = first.__await__()
        step: Any = agen.__anext__()

        assert aiter(agen) is agen and events == []
        with pytest.raises(StopIteration) as stopped:
            next(waiting)
        assert stopped.value.value == 5 and events == [1]
        with pytest.raises(StopIteration) as stopped:
            step.send(None)
        assert stopped.value.value == 6 and events == [1, 2]
        with pytest.raises(StopIteration):
            agen.aclose().send(None)  # type: ignore[attr-defined]

    def test_the_last_reference_closes_a_suspended_body(self) -> None:
        events: list[str] = []

        def generate() -> Iterator[int]:
            try:
                yield 1
            finally:
                events.append("closed")

        started = generate()
        next(started)
        unstarted = generate()

        del unstarted
        assert events == []
        del started
        assert events == ["closed"]

    def test_the_event_loop_s_hook_takes_an_async_generator(self) -> None:
        events: list[str] = []
        handed: list[Any] = []

        async def generate() -> typing.AsyncIterator[int]:
            try:
                yield 1
            finally:
                events.append("closed")

        hooks = sys.get_asyncgen_hooks()
        sys.set_asyncgen_hooks(firstiter=None, finalizer=handed.append)
        try:
            agen: Any = generate()
            with pytest.raises(StopIteration):
                agen.__anext__().send(None)
            del agen
            assert len(handed) == 1 and events == []
            with pytest.raises(StopIteration):
                handed[0].aclose().send(None)
            assert events == ["closed"]
        finally:
            sys.set_asyncgen_hooks(*hooks)

    def test_getsizeof_counts_slots_and_not_values(self) -> None:
        def sized(variables: int, value: str) -> int:
            source = (
                "def generate():\n"
                + "".join(f"    v{index} = {value}\n" for index in range(variables))
                + "    yield 1\n"
            )
            namespace: dict[str, Any] = {}
            exec(source, namespace)  # noqa: S102
            generator = namespace["generate"]()
            next(generator)
            return sys.getsizeof(generator)

        assert sized(100, "None") > sized(10, "None")
        assert sized(10, "bytes(100_000)") - sized(10, "None") < 200

    def test_repr_and_subscription(self) -> None:
        def generate() -> Iterator[int]:
            yield 1

        async def agenerate() -> typing.AsyncIterator[int]:
            yield 1

        async def coroutine() -> None:
            pass

        coro = coroutine()
        try:
            for obj, text in (
                (generate(), "<generator object "),
                (coro, "<coroutine object "),
                (agenerate(), "<async_generator object "),
            ):
                assert repr(obj).startswith(text)
                assert obj.__getattribute__("__name__") == obj.__name__  # type: ignore[attr-defined]
        finally:
            coro.close()
        kinds: list[Any] = [types.GeneratorType, types.CoroutineType]
        assert type(types.AsyncGeneratorType.__class_getitem__(int)) is types.GenericAlias
        for kind in kinds:
            if sys.version_info >= (3, 13):
                assert type(kind[int, None, None]) is types.GenericAlias
            else:
                assert not hasattr(kind, "__class_getitem__")


class TestModules:
    """Attribute access is one dict operation; `__dir__()` | O(n) | O(n)."""

    def test_attributes_live_in_the_module_s_dict(self) -> None:
        module: Any = types.ModuleType("probe")

        types.ModuleType.__setattr__(module, "a", 1)
        assert vars(module)["a"] == 1
        assert types.ModuleType.__getattribute__(module, "a") == 1
        types.ModuleType.__delattr__(module, "a")

        assert "a" not in vars(module)

    def test_a_missing_name_calls_the_module_s_getattr(self) -> None:
        asked: list[str] = []
        module: Any = types.ModuleType("probe")
        module.present = 1
        module.__getattr__ = lambda name: asked.append(name) or "made"

        assert module.present == 1 and asked == []
        assert module.absent == "made" and asked == ["absent"]

    @pytest.mark.skipif(sys.version_info < (3, 15), reason="version: added in 3.15")
    def test_reading_a_lazily_imported_name_imports_it(self) -> None:
        name = "antigravity_free_probe"
        module: Any = types.ModuleType("probe")
        source = types.ModuleType(name)
        exec(f"__lazy_modules__ = ['{name}']\nimport {name}\n", vars(module))  # noqa: S102
        lazy = vars(module)[name]
        assert type(lazy) is types.LazyImportType  # type: ignore[attr-defined]

        sys.modules[name] = source
        try:
            assert getattr(module, name) is source
        finally:
            del sys.modules[name]

    def test_dir_lists_the_names_unsorted(self) -> None:
        module: Any = types.ModuleType("probe")
        module.z = module.a = 1

        names = module.__dir__()
        assert type(names) is list and names == list(vars(module))
        assert names != sorted(names) and dir(module) == sorted(names)

        module.__dir__ = lambda: ["only"]
        assert types.ModuleType.__dir__(module) == ["only"]

    def test_dir_space_grows_with_the_names(self) -> None:
        small, large = types.ModuleType("small"), types.ModuleType("large")
        vars(small).update(entries(100))
        vars(large).update(entries(10_000))

        peaks = [peak_bytes(small.__dir__), peak_bytes(large.__dir__)]

        assert peaks[1] > peaks[0] * 20, peaks

    def test_repr_shows_the_name_and_the_origin(self) -> None:
        module = types.ModuleType("probe")
        vars(module).update(entries(10_000))

        assert repr(module) == "<module 'probe'>"
        assert "types.py" in repr(types) or "frozen" in repr(types)


class TestCodeCellsAndFrames:
    """Comparing, hashing and replacing a code object | O(k); a cell compares
    its contents; a frame's `repr()` scans the line table, O(k)."""

    @staticmethod
    def code_of(statements: int) -> types.CodeType:
        return function_of(statements).__code__

    @pytest.mark.timing
    def test_hash_and_equality_grow_with_the_code(self) -> None:
        small, small_twin = self.code_of(100), self.code_of(100)
        large, large_twin = self.code_of(10_000), self.code_of(10_000)
        assert small is not small_twin and small == small_twin and large == large_twin
        assert hash(small) == hash(small_twin) and hash(large) == hash(large_twin)

        for name, few, many in (
            ("hash", lambda: hash(small), lambda: hash(large)),
            ("==", lambda: small == small_twin, lambda: large == large_twin),
        ):
            ratio = best_ns(many, inner=5) / best_ns(few, inner=5)
            assert ratio > 15, f"{name}: 100x the statements cost x{ratio:.1f}"

    def test_equality_allocates_with_the_code_and_the_hash_does_not(self) -> None:
        small, small_twin = self.code_of(100), self.code_of(100)
        large, large_twin = self.code_of(10_000), self.code_of(10_000)
        assert hash(large) == hash(large_twin) and hash(small) == hash(small_twin)
        assert small == small_twin and large == large_twin

        peaks = [peak_bytes(lambda: small == small_twin), peak_bytes(lambda: large == large_twin)]

        assert peaks[1] > peaks[0] * 20, peaks
        assert peak_bytes(lambda: hash(large)) < 1_000

    def test_equality_reads_lines_and_nested_code_but_not_the_file(self) -> None:
        def build(source: str, filename: str = "a.py") -> types.CodeType:
            return compile(source, filename, "exec")

        source = "def f():\n    return 1_001\n"

        assert build(source) == build(source, "b.py")
        assert hash(build(source)) == hash(build(source, "b.py"))
        assert build(source) != build("\n" + source)
        assert build(source) != build(source.replace("1_001", "1_002"))
        assert_unordered(build(source), build(source))

    def test_replace_builds_a_new_code_object(self) -> None:
        small, large = self.code_of(100), self.code_of(10_000)

        assert large.replace(co_name="other").co_name == "other"
        peaks = [
            peak_bytes(lambda: small.replace(co_name="other")),
            peak_bytes(lambda: large.replace(co_name="other")),
        ]

        assert peaks[1] > peaks[0] * 20, peaks
        if sys.version_info >= (3, 13):
            replace = copy.replace  # type: ignore[attr-defined]
            assert replace(large, co_name="other") == large.replace(co_name="other")
        else:
            assert not hasattr(large, "__replace__")

    def test_a_cell_compares_its_contents(self) -> None:
        cell = types.CellType
        left, right = cell(CountingEq(1)), cell(CountingEq(1))
        CountingEq.compared = 0

        assert left == right
        assert CountingEq.compared == 1
        one: Any = cell(1)
        two: Any = cell(2)
        empty: Any = cell()
        assert one != two and one < two and one <= two and two > one and two >= one
        assert empty < one and empty == cell()

    def test_reprs_of_code_and_cells_leave_contents_out(self) -> None:
        class Loud:
            def __repr__(self) -> str:
                raise AssertionError("the content was rendered")

        assert " Loud object at " in repr(types.CellType(Loud()))
        assert len(repr(self.code_of(10_000))) < 200

    @pytest.mark.timing
    def test_a_line_number_is_found_by_scanning(self) -> None:
        def measure(statements: int) -> dict[str, float]:
            def use(frame: types.FrameType) -> dict[str, float]:
                trace = types.TracebackType(None, frame, frame.f_lasti, -1)
                assert trace.tb_lineno == frame.f_lineno == statements + 2
                return {
                    "repr": best_ns(lambda: repr(frame), inner=20),
                    "f_lineno": best_ns(lambda: frame.f_lineno, inner=20),
                    "tb_lineno": best_ns(lambda: trace.tb_lineno, inner=20),
                }

            return with_frame(statements, use)

        few, many = measure(50), measure(10_000)

        for name, few_ns in few.items():
            ratio = many[name] / few_ns
            assert ratio > 10, f"{name}: 200x the lines cost x{ratio:.1f}"

    def test_getsizeof_leaves_out_what_is_referred_to(self) -> None:
        small = compile("x = 'a'", "a.py", "exec")
        large = compile(f"x = '{'a' * 100_000}'", "a.py", "exec")

        assert sys.getsizeof(small) == sys.getsizeof(large)
        assert sys.getsizeof(self.code_of(1_000)) > sys.getsizeof(self.code_of(10)) * 10

        def frame_size(value: object) -> int:
            return sys.getsizeof(sys._getframe())  # noqa: SLF001

        assert frame_size(None) == frame_size(bytes(100_000))

    def test_a_traceback_lists_four_names(self) -> None:
        try:
            raise ValueError
        except ValueError as error:
            trace = error.__traceback__

        assert sorted(trace.__dir__()) == ["tb_frame", "tb_lasti", "tb_lineno", "tb_next"]

    def test_a_trace_function_is_stored(self) -> None:
        def body() -> types.FrameType:
            return sys._getframe()  # noqa: SLF001

        frame = body()

        def trace(*args: Any) -> None:
            pass

        types.FrameType.__setattr__(frame, "f_trace", trace)
        assert types.FrameType.__getattribute__(frame, "f_trace") is trace
        types.FrameType.__delattr__(frame, "f_trace")
        assert frame.f_trace is None

    @pytest.mark.skipif(sys.version_info >= (3, 13), reason="version: a proxy from 3.13")
    def test_f_locals_refreshes_a_dict_before_313(self) -> None:
        def body() -> None:
            value = 1
            frame = sys._getframe()  # noqa: SLF001
            snapshot = frame.f_locals
            assert type(snapshot) is dict and snapshot["value"] == 1
            value = 2  # noqa: F841
            assert snapshot["value"] == 1
            assert frame.f_locals is snapshot and snapshot["value"] == 2

        body()


class TestGenericAliases:
    """An alias hashes, compares and substitutes its arguments, and hands
    everything else to its origin."""

    @staticmethod
    def alias_of(count: int, start: int = 0) -> Any:
        arguments = tuple(CountingArgument(start + index) for index in range(count))
        return types.GenericAlias(tuple, arguments)

    def test_equality_compares_each_argument(self) -> None:
        left, right = self.alias_of(1_000), self.alias_of(1_000)
        CountingArgument.reset()

        assert left == right
        assert CountingArgument.compared == 1_000
        assert not left != right
        assert left != types.GenericAlias(list, right.__args__)
        assert peak_bytes(lambda: left == right) < 1_000

    def test_the_hash_reaches_nested_arguments_and_is_kept_from_314(self) -> None:
        alias = types.GenericAlias(dict, (int, self.alias_of(500)))
        CountingArgument.reset()

        first = hash(alias)
        assert CountingArgument.hashed == 500
        assert hash(alias) == first

        assert CountingArgument.hashed == (500 if sys.version_info >= (3, 14) else 1_000)
        with pytest.raises(TypeError, match="unhashable"):
            hash(types.GenericAlias(list, ([],)))

    def test_subscription_replaces_the_type_variables(self) -> None:
        key, value = typing.TypeVar("key"), typing.TypeVar("value")
        alias: Any = types.GenericAlias(dict, (key, types.GenericAlias(list, (value,))))

        assert alias[str, int] == dict[str, list[int]]
        with pytest.raises(TypeError, match="not a generic class"):
            list[int][str]  # type: ignore[index]

    @pytest.mark.timing
    def test_each_type_variable_is_searched_for_among_those_found(self) -> None:
        count = 4_000
        distinct = tuple(typing.TypeVar(f"T{index}") for index in range(count))
        repeated = (distinct[0],) * count

        many_ns = best_ns(lambda: types.GenericAlias(tuple, distinct).__parameters__, repeats=3)
        one_ns = best_ns(lambda: types.GenericAlias(tuple, repeated).__parameters__, repeats=3)
        ratio = many_ns / one_ns

        assert ratio > 4, f"{count} type variables against 1 in {count} arguments: x{ratio:.1f}"

    def test_the_type_variables_are_collected_once(self) -> None:
        distinct = tuple(typing.TypeVar(f"T{index}") for index in range(1_000))
        members = [types.GenericAlias(list, (variable,)) for variable in distinct]
        union: Any = functools.reduce(operator.or_, members)
        alias = types.GenericAlias(tuple, distinct)

        for generic in (alias, union):
            first = generic.__parameters__
            assert first == distinct and generic.__parameters__ is first

    def test_calling_builds_the_origin_and_records_the_alias(self) -> None:
        class Box:
            pass

        alias: Any = types.GenericAlias(Box, (int,))

        assert type(alias()) is Box and alias().__orig_class__ is alias
        assert type(alias).__call__(alias).__orig_class__ is alias
        assert list[int]("ab") == ["a", "b"]  # type: ignore[arg-type]

    def test_attributes_come_from_the_origin(self) -> None:
        alias: Any = list[int]

        assert alias.append is list.append
        assert types.GenericAlias.__getattribute__(alias, "append") is list.append
        assert types.GenericAlias.__getattribute__(alias, "__origin__") is list
        assert set(dir(list)) < set(dir(alias))
        assert "__args__" in types.GenericAlias.__dir__(alias)

    def test_isinstance_and_issubclass_are_refused(self) -> None:
        alias: Any = list[int]
        kind: Any = types.GenericAlias

        for refused in (
            lambda: isinstance([], alias),
            lambda: issubclass(list, alias),
            lambda: kind.__instancecheck__(alias, []),
            lambda: kind.__subclasscheck__(alias, list),
        ):
            with pytest.raises(TypeError, match="cannot be a parameterized generic"):
                refused()

    def test_iterating_yields_the_unpacked_alias_once(self) -> None:
        alias: Any = types.GenericAlias(tuple, (int,) * 1_000)
        kind: Any = types.GenericAlias

        (unpacked,) = kind.__iter__(alias)

        assert unpacked.__unpacked__ is True and unpacked.__args__ is alias.__args__

    def test_mro_entries_and_reduce_hand_over_what_is_stored(self) -> None:
        alias: Any = types.GenericAlias(list, (int, str))

        assert alias.__mro_entries__(()) == (list,)
        kind, (origin, arguments) = alias.__reduce__()
        assert kind is types.GenericAlias and origin is list and arguments is alias.__args__

    def test_repr_renders_each_argument(self) -> None:
        assert repr(types.GenericAlias(tuple, (int,) * 3)) == "tuple[int, int, int]"
        assert repr(int | None) == "int | None"

    def test_ordering_is_refused(self) -> None:
        assert_unordered(list[int], list[str])
        assert_unordered(int | str, int | None)


class TestUnions:
    """`X | Y` | O(u) from 3.14, O(u**2) before: before it, each member of one
    operand is compared with each member of the other."""

    @staticmethod
    def union_of(count: int, start: int = 0) -> Any:
        members = [
            types.GenericAlias(list, (CountingArgument(start + index),)) for index in range(count)
        ]
        return functools.reduce(operator.or_, members)

    def test_joining_compares_every_pair_only_before_314(self) -> None:
        left, right = self.union_of(40), self.union_of(50, start=1_000)
        CountingArgument.reset()

        joined = left | right

        assert len(joined.__args__) == 90
        assert CountingArgument.compared == (0 if sys.version_info >= (3, 14) else 2_000)

    def test_adding_one_member_makes_at_most_one_pass(self) -> None:
        union, extra = self.union_of(200), types.GenericAlias(list, (CountingArgument(5_000),))
        CountingArgument.reset()

        assert len((union | extra).__args__) == 201
        assert CountingArgument.compared <= 200
        assert CountingArgument.hashed <= 201

    def test_duplicates_are_dropped_and_the_methods_agree(self) -> None:
        union: Any = int | str
        union_type: Any = type(union)
        alias: Any = list[int]

        assert (union | int).__args__ == (int, str)
        assert union_type.__or__(union, bytes) == int | str | bytes
        assert union_type.__ror__(union, bytes).__args__ == (bytes, int, str)
        assert (bytes | union).__args__ == (bytes, int, str)
        kind: Any = types.GenericAlias
        assert kind.__or__(alias, str) == list[int] | str
        assert kind.__ror__(alias, str).__args__ == (str, list[int])
        assert union.__getattribute__("__args__") == (int, str)

    def test_equality_ignores_order_and_compares_each_member(self) -> None:
        left = self.union_of(300)
        right = functools.reduce(operator.or_, reversed(self.union_of(300).__args__))
        CountingArgument.reset()

        assert left == right and not left != right
        assert CountingArgument.compared == 600
        peak = peak_bytes(lambda: left == right)
        if sys.version_info >= (3, 14):
            assert peak < 1_000, f"comparing 300 members allocated {peak} bytes"
        else:
            assert peak > 10_000, f"comparing 300 members allocated {peak} bytes"

    def test_the_hash_is_kept_from_314(self) -> None:
        union = self.union_of(300)
        first = hash(union)
        CountingArgument.reset()

        assert hash(union) == first
        assert CountingArgument.hashed == (0 if sys.version_info >= (3, 14) else 300)
        peak = peak_bytes(lambda: hash(union))
        if sys.version_info >= (3, 14):
            assert peak < 1_000, f"hashing 300 members again allocated {peak} bytes"
        else:
            assert peak > 10_000, f"hashing 300 members again allocated {peak} bytes"

    def test_subscription_rebuilds_the_union(self) -> None:
        variable = typing.TypeVar("variable")
        members = [
            types.GenericAlias(dict, (variable, CountingArgument(index))) for index in range(40)
        ]
        union: Any = functools.reduce(operator.or_, members)
        CountingArgument.reset()

        replaced = union[int]

        assert len(replaced.__args__) == 40 and replaced.__args__[0].__args__[0] is int
        assert CountingArgument.compared == (0 if sys.version_info >= (3, 14) else 40 * 39 // 2)

    def test_subscription_drops_duplicates(self) -> None:
        variable: Any = typing.TypeVar("variable")
        union: Any = list[variable] | list[int]

        assert union[int] == list[int]


class TestSingletons:
    """`None`, `...` and `NotImplemented`: fixed answers, O(1)."""

    def test_none_equals_only_itself(self) -> None:
        none: Any = None

        assert none.__eq__(None) is True and none.__ne__(None) is False
        assert none.__eq__(0) is NotImplemented and none.__ne__(0) is NotImplemented
        assert none.__hash__() == hash(None)
        assert none.__bool__() is False
        assert_unordered(none, 1)

    def test_the_truth_of_not_implemented_raises_from_314(self) -> None:
        value: Any = NotImplemented

        if sys.version_info >= (3, 14):
            with pytest.raises(TypeError, match="boolean context"):
                bool(value)
        else:
            with pytest.warns(DeprecationWarning, match="boolean context"):
                assert bool(value) is True

    def test_reprs_and_reduce_give_the_name(self) -> None:
        assert [repr(obj) for obj in (None, ..., NotImplemented)] == [
            "None",
            "Ellipsis",
            "NotImplemented",
        ]
        for singleton in (..., NotImplemented):
            named: Any = singleton
            assert named.__reduce__() == repr(singleton)
            assert pickle.loads(pickle.dumps(singleton)) is singleton  # noqa: S301
            assert named.__getattribute__("__class__") is type(singleton)


class TestCapsulesAndLazyImports:
    """A capsule's and a lazy import's `repr()` | O(1) | O(1); a lazy import's
    `repr()` and attributes load nothing."""

    @pytest.mark.skipif(sys.version_info < (3, 13), reason="version: added in 3.13")
    def test_a_capsule_s_repr_names_it(self) -> None:
        import _socket

        assert repr(_socket.CAPI).startswith('<capsule object "_socket.CAPI" at ')  # type: ignore[attr-defined]

    @pytest.mark.skipif(sys.version_info < (3, 15), reason="version: added in 3.15")
    def test_a_lazy_import_answers_for_itself_and_loads_nothing(self) -> None:
        name = "types_lazy_absent_probe"
        app: dict[str, Any] = {"__name__": "types_lazy_app"}
        exec(f"__lazy_modules__ = ['{name}']\nimport {name}\n", app)  # noqa: S102
        lazy = app[name]

        assert name in repr(lazy)
        assert callable(lazy.__getattribute__("resolve"))
        with pytest.raises(AttributeError, match="unresolved lazy import"):
            getattr(lazy, "VALUE")  # noqa: B009
        assert name not in sys.modules
        with pytest.raises(ImportError):
            lazy.resolve()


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
        [sys.executable, str(script)],
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=120,
        stdin=subprocess.DEVNULL,
        check=False,
    )


class TestDocumentedExamples:
    """Each block runs in its own subprocess and asserts its own result."""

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
        line, source = next((n, s) for n, s in _blocks() if "assert ns.port == 8080" in s)
        mutated = source.replace("assert ns.port == 8080", "assert ns.port == 9090", 1)

        assert mutated != source, f"the mutation matched nothing in {PAGE.name}:{line}"
        assert _run_block(mutated, tmp_path).returncode != 0
