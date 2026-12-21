"""Tests for docs/builtins/type_func.md.

`type(obj)` returns the object's type pointer, and the three-argument form is
type_new in Objects/typeobject.c: it copies the namespace, computes the MRO
through mro_implementation and stores it as a new tuple, readies the type
(inherit_slots for each class on the MRO, fixup_slot_dispatchers looking up a
fixed set of special-method names along it), registers the class with each
base, then calls `__set_name__` and `__init_subclass__`. mro_implementation
copies the single base's MRO for zero or one base. For several bases it checks
the bases for duplicates in O(b²) and runs pmerge: at most h output steps try
up to b + 1 candidate heads, each tested against b + 1 tails of at most h
entries with tail_contains, O(b²h²) time; the merge borrows the bases' tuples
and keeps O(b) cursors and an O(h) result, so O(h) space. `type.mro()`
converts that result to a list. `__subclasses__()` walks the class's dict of
weak references to its direct subclasses, skipping dead ones. tail_contains,
pmerge, mro_implementation and that walk do the same work in the v3.11.14,
v3.12.12, v3.13.11, v3.14.2 and v3.15.0rc3 tags. The source establishes the
upper bounds; finite timings cannot.

type's own dunders, in the same file: type_call calls tp_new, then tp_init
of the result's type when PyObject_TypeCheck accepts the result, a scan of
the result's MRO unless its type is the class itself. The class-level
getattro looks the name up on the metatype, then along the class's MRO,
both through the type cache, and calls a metatype data descriptor first.
type_setattro refuses Py_TPFLAGS_IMMUTABLETYPE, calls a metatype data
descriptor's setter, otherwise stores in the class dict and runs
type_modified_unlocked (PyType_Modified on 3.11), which recurses into each
subclass while the version tag is valid, so a subclass reached a second time
returns at once; a special-method name then runs update_slot, which recurses
into every subclass that does not define the name, with no record of the
classes it has visited, and calls find_name_in_mro on each. That is why the
page counts t in inheritance paths: invalidation visits each subclass link
once, which is at most t, and a slot update visits each path. `__dir__` is merge_class_dict,
recursing along `__bases__`; `__sizeof__` is the heap-type struct plus
ht_cached_keys; `__instancecheck__` and `__subclasscheck__` are
_PyObject_RealIsInstance and _PyObject_RealIsSubclass; `__or__` is
_Py_union_type_or in Objects/unionobject.c, which deduplicates through a
set on 3.14+ and by pairwise identity, one side being a single class, on
3.11-3.13. These match in the v3.11.14 and v3.15.2 tags.

Measurement scope:

* `type(obj)` is the class itself for classes of 1 and 10,000 attributes, and
  ignores a `__class__` property that `obj.__class__` and `isinstance()`
  follow.
* Class creation copies the namespace: changing the dictionary afterwards
  leaves the class unchanged, and a dict built from the class `__dict__`
  grows 30x--150x from 100 to 10,000 attributes. Timed from 512 to 32,768 integer-valued
  attributes with no bases, a 64x step must cost 8x--512x (linear predicts
  64x, quadratic 4,096x).
* Class creation below a chain of single bases is timed at depths 16 and 256
  with the gc disabled and every class kept alive: h grows from 18 to 258,
  and the step must cost 4x--64x (linear predicts 14x, quadratic 205x). Each class has its own
  `__mro__` tuple, and creating one at depth 1,024 traces at least 7 KiB more
  than at depth 16, the h-entry tuple, and under 4x that tuple's size more.
* Class creation with several bases includes the merge: 9 to 129 bases at
  depth 80 (h from 170 to 290) must cost more than 25x, where a bound linear
  in b or h predicts at most 14x, and the stored `__mro__` equals
  `type.mro()`.
* `type.mro(C)` returns a new list each call, equal to `C.__mro__`, which it
  leaves in place, for `object`, a chain of 20 and a merging hierarchy. A
  metaclass overriding `mro()` stores its own order; `type.mro(C)` recomputes
  the C3 order without calling the override.
* `type.mro()` with one base is timed at depths 16 and 512: the 32x step must
  cost 5x--100x. The merge is timed growing the bases sharing a pivot from 8
  to 128 at depth 80 (9 to 129 bases, h from 170 to 290), and the chains
  from 8 to 128 at 33 bases (h from 50 to 290): each must cost more than 25x,
  where a bound linear in b or h predicts at most 14x.
* The peak traced allocation of `type.mro()` stays within 4x the returned
  list's size at depths 16 and 256, with one base and with five.
* `C.__mro__`, `C.__bases__`, `C.__base__`, `C.__name__` and `C.__qualname__`
  return the same object on every read. `C.__dict__` is a read-only
  `mappingproxy` that sees later class assignments, and reading it on a class
  of 100,000 attributes traces under 1 KiB.
* `C.__subclasses__()` returns a new list of exactly the direct subclasses,
  1,000 of them, without grandchildren, and drops a subclass once it has been
  collected. With one of 100,000 subclasses left alive it costs over 100x
  what it costs on a class that only ever had one, and with one of 20,000
  left after the rest were given other bases, over 30x.
* A class statement calls its metaclass once with the name, bases and
  namespace; `__set_name__` runs once for each of 50 namespace values that
  define it, and the base's `__init_subclass__` once.
* `type.__call__`: `__new__` then `__init__`; a `__new__` returning an
  instance of a class that is not a subclass skips `__init__`, and one
  returning a subclass instance runs that subclass's `__init__`. A
  `__new__` that is `dict.get`, returning a fixed object, costs over 8x
  more when that object's class has an MRO of 2,049 than one of 5.
  `type(iter([]))()` raises `TypeError`. `type.__prepare__()` returns a new
  empty dict, keywords or not.
* `type.__getattribute__`: a `__name__` in the class body loses to the
  metaclass descriptor, a class attribute beats a metaclass one, which
  instances do not see, and a miss raises `AttributeError` while
  `C.missing` calls a metaclass `__getattr__`. A name on the root of a
  chain costs under 3x from depth 16 to 1,024 when cached, and over 20x
  through a `str` subclass name, which is never cached.
  `type.__repr__(C)` is `repr(C)`, and `C.__repr__()` raises `TypeError`.
* `type.__setattr__`/`__delattr__`: `int` refuses both, a non-`str` name
  and deleting a missing name raise, `__name__` goes to its setter, and a
  subclass sees an assignment and a deletion at once. The first
  assignment, and the first deletion, after 20,000 subclasses have each
  looked up an attribute costs over 50x what it costs with none; repeating
  a plain assignment costs under 3x, while repeating `__eq__` costs over
  50x and repeating `__enter__`, which has no type slot, under 3x.
  `__eq__` on the root of a line of 2,000 subclasses costs over 20x what
  it costs with 2,000 direct subclasses; on the root of 14 diamonds over
  100x what it costs on 4 diamonds, with 3.3x the classes and 1,024x the
  paths to the last class; and it takes effect on a subclass that inherits
  it and not on one that defines its own. Assigning `__bases__` calls a metaclass's
  `mro()` once for the class and for each of its 51 subclasses.
* `type.__dir__()` is an unsorted list without metaclass attributes, and a
  metaclass counting reads of `__dict__` sees each of 20 classes in a chain
  read once and the root of eight diamonds read 2**8 times. On a class
  left with one of 100,000 attributes after deleting the rest it costs
  over 15x what it costs on a class that only ever had that one.
* `type.__sizeof__()` is the same for an empty class and one with 10,000
  attributes below a 100-class chain, does not change when an instance sets 40
  attributes, is smaller for a class with `__slots__`, and is one value for
  `int`, `str` and `bool`. `type.__repr__()` omits the module for `int` and
  for a class whose `__module__` is `"builtins"`, and gives the module and
  qualified name otherwise.
* `type.__instancecheck__` and `type.__subclasscheck__` answer for a chain
  and through a `__class__` property, a non-class argument raises
  `TypeError`, and an object with a `__bases__` tuple is searched through
  it. A miss against an unrelated class costs over 5x from MRO 17 to 2,049,
  an exact match under 3x, and a miss on one proxy whose `__class__`
  property names a class of MRO 17 to 2,049 over 5x. `str` is not found
  through the `__bases__` tuple `(int,)`.
* `type.__or__`/`__ror__`: a new `types.UnionType` with duplicates dropped,
  members in operand order, the class itself for `int | int`, `NotImplemented` for a `str`, and
  `int | union` from 16 to 2,048 members costs 20x--2,000x (linear predicts
  128x, quadratic 16,384x).
* Every fenced block on the page runs in its own subprocess and asserts its
  own results, and a mutated assertion in one is asserted to fail.

Not settled here:

* The O(b²h²) merge bound is an upper bound from source; the timings show
  growth in both b and h but cannot show a worst case.
* A `__slots__` declaration of q names adds q descriptors and a sort of the
  names, O(q log q); the page treats a class's slots as few and does not
  price them.
* The cost of metaclass, `__prepare__`, `__init_subclass__` and
  `__set_name__` hooks is their own code's; the tests only count the calls.
* The m in O((1 + t)·m) for assigning a special method is shown only as a
  line of subclasses costing more than a row of them; the product is from
  source. The O(1 + t) of a plain assignment is measured on direct subclasses
  only; a hierarchy with many links between the same classes is not timed.
* The cost of `__subclasscheck__` along a non-class's `__bases__` and of a
  metaclass descriptor's setter other than `__name__` and `__bases__`.
* A first lookup by a cacheable name may tag untagged
  classes above it for the cache through assign_version_tag, visiting each
  base link at most once; the page states it from source, and with few
  bases per class it is within the O(h) walk.
* A union operand's members are classes; generic aliases, which 3.11-3.13
  compare with `==`, and unhashable members, which 3.14+ compare pairwise,
  are not timed.
* Not varied: namespace values other than ints and functions, descriptors
  with costly `__set_name__`, metaclasses defined in C, and the
  free-threaded build.
"""

from __future__ import annotations

import functools
import gc
import operator
import pathlib
import re
import subprocess
import sys
import textwrap
import timeit
import tracemalloc
import types
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from functools import partial
from types import MappingProxyType
from typing import Any

import pytest

PAGE = pathlib.Path(__file__).parent.parent / "docs" / "builtins" / "type_func.md"
EXPECTED_BLOCKS = 11


def chain(depth: int, base: type = object) -> type:
    for index in range(depth):
        base = type(f"Node{index}", (base,), {})
    return base


def merging_bases(width: int, depth: int) -> tuple[type, ...]:
    """Bases sharing a pivot, plus a final base with a chain above that pivot.

    The chain below the pivot keeps rejected candidates' tail scans long.
    """
    pivot = chain(depth)
    early = tuple(type(f"Early{i}", (pivot,), {}) for i in range(width))
    return (*early, chain(depth, pivot))


def merging_class(width: int, depth: int) -> type:
    return type("Merged", merging_bases(width, depth), {})


def create_and_keep(bases: tuple[type, ...], kept: list[type]) -> None:
    kept.append(type("X", bases, {}))


def fastest(call: Callable[[], Any], number: int = 10) -> float:
    """Fastest of five runs, in seconds per call."""
    return min(timeit.repeat(call, number=number, repeat=5)) / number


@contextmanager
def gc_disabled() -> Iterator[None]:
    gc.collect()
    gc.disable()
    try:
        yield
    finally:
        gc.enable()


def traced_peak(call: Callable[[], Any]) -> tuple[Any, int]:
    tracemalloc.start()
    try:
        result = call()
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    return result, peak


class TestTypeReturnsTheClass:
    """`type(obj)` is O(1): it returns the object's class, whatever `__class__` says."""

    def test_the_class_is_returned_itself(self) -> None:
        for size in (1, 10_000):
            cls = type("Sized", (), dict.fromkeys((f"a{i}" for i in range(size)), 0))
            assert type(cls()) is cls

    def test_an_overridden_class_attribute_is_ignored(self) -> None:
        class Proxy:
            @property
            def __class__(self) -> type:  # type: ignore[override]
                return int

        proxy = Proxy()
        assert type(proxy) is Proxy
        assert proxy.__class__ is int
        assert isinstance(proxy, int)


class TestClassCreationCopiesTheNamespace:
    """`type(name, bases, namespace)` is O(n) in the namespace it copies."""

    def test_the_class_holds_its_own_copy(self) -> None:
        sizes = []
        for count in (100, 10_000):
            namespace = dict.fromkeys((f"a{i}" for i in range(count)), 0)
            cls = type("Sized", (), namespace)
            namespace["a0"] = 42
            assert vars(cls)["a0"] == 0
            assert all(getattr(cls, name) == 0 for name in namespace)
            sizes.append(sys.getsizeof(dict(vars(cls))))
        assert 30 < sizes[1] / sizes[0] < 150, sizes

    @pytest.mark.timing
    def test_creation_scales_with_namespace_size(self) -> None:
        """A 64x namespace step: linear predicts 64x and quadratic 4,096x."""
        times = []
        for count in (512, 32_768):
            namespace = dict.fromkeys((f"a{i}" for i in range(count)), 0)
            times.append(fastest(partial(type, "Sized", (), namespace)))
        ratio = times[1] / times[0]
        assert 8 < ratio < 512, f"64x namespace: {times} seconds per class, ratio={ratio:.2f}"


class TestClassCreationScalesWithTheMro:
    """Creating a class is O(h) in its MRO, which it stores as its own tuple."""

    @pytest.mark.timing
    def test_creation_below_a_chain_is_linear_in_depth(self) -> None:
        """h from 18 to 258: linear predicts 14x, quadratic 205x, constant 1x."""
        times = []
        with gc_disabled():
            for depth in (16, 256):
                base, kept = chain(depth), []
                times.append(fastest(partial(create_and_keep, (base,), kept), 50))
        ratio = times[1] / times[0]
        assert 4 < ratio < 64, f"16x depth: {times} seconds per class, ratio={ratio:.2f}"

    def test_each_class_stores_its_own_mro(self) -> None:
        base = chain(100)
        cls = type("X", (base,), {})
        assert cls.__mro__ is not base.__mro__
        assert cls.__mro__[1:] == base.__mro__

    @pytest.mark.serial
    def test_creation_allocates_the_mro_tuple(self) -> None:
        peaks, tuple_sizes = [], []
        with gc_disabled():
            for depth in (16, 1_024):
                base = chain(depth)
                type("Warm", (base,), {})
                cls, peak = traced_peak(partial(type, "X", (base,), {}))
                peaks.append(peak)
                tuple_sizes.append(sys.getsizeof(cls.__mro__))
        grown, tuple_grown = peaks[1] - peaks[0], tuple_sizes[1] - tuple_sizes[0]
        assert 7 * 1024 < grown < 4 * tuple_grown, (peaks, tuple_sizes)

    @pytest.mark.timing
    def test_several_bases_add_the_merge(self) -> None:
        """9 to 129 bases at depth 80: linear in b or h predicts at most 14x."""
        times = []
        with gc_disabled():
            for width in (8, 128):
                bases, kept = merging_bases(width, 80), []
                times.append(fastest(partial(create_and_keep, bases, kept), 5))
        assert times[1] / times[0] > 25, times

    def test_the_stored_order_is_the_c3_merge(self) -> None:
        cls = merging_class(4, 8)
        assert cls.__mro__ == tuple(type.mro(cls))


class TestMethodResolutionOrder:
    """`C.__mro__` is stored; `type.mro(C)` computes a new list each call."""

    @pytest.mark.parametrize("cls", [object, chain(20), merging_class(4, 8)])
    def test_mro_returns_a_fresh_list_without_replacing_the_tuple(self, cls: type) -> None:
        stored = cls.__mro__
        result = type.mro(cls)
        other = type.mro(cls)
        assert isinstance(result, list)
        assert result == other == list(stored)
        assert result is not other
        assert cls.__mro__ is stored
        result.clear()
        assert type.mro(cls) == other
        assert cls.__mro__ is stored

    def test_type_mro_recomputes_instead_of_calling_an_override(self) -> None:
        calls = []

        class Meta(type):
            def mro(cls) -> list[type]:
                calls.append(cls)
                result = type.mro(cls)
                return [result[0], *reversed(result[1:-1]), result[-1]]

        left = type("Left", (), {})
        right = type("Right", (), {})
        cls = Meta("Custom", (left, right), {})
        stored = cls.__mro__
        assert stored == (cls, right, left, object)
        calls.clear()
        assert type.mro(cls) == [cls, left, right, object]
        assert calls == []
        assert cls.__mro__ is stored
        assert cls.mro() == list(stored)
        assert calls == [cls]

    @pytest.mark.timing
    def test_single_base_mro_scales_with_depth(self) -> None:
        shallow, deep = chain(16), chain(512)
        times = [fastest(partial(type.mro, cls), 2_000) for cls in (shallow, deep)]
        assert 5 < times[1] / times[0] < 100, times

    @pytest.mark.timing
    @pytest.mark.parametrize("dimension", ["width", "depth"])
    def test_merge_cost_depends_on_both_width_and_depth(self, dimension: str) -> None:
        """A 16x step separates repeated C3 scans from linear list copying."""
        classes = (
            [merging_class(width, 80) for width in (8, 128)]
            if dimension == "width"
            else [merging_class(32, depth) for depth in (8, 128)]
        )
        times = [fastest(partial(type.mro, cls), 5) for cls in classes]
        assert times[1] / times[0] > 25, (dimension, times)

    @pytest.mark.serial
    @pytest.mark.parametrize("multiple", [False, True])
    def test_mro_allocation_scales_with_result_length(self, multiple: bool) -> None:
        """The peak stays within a small multiple of the returned list's size.

        A list header reused from the freelist is not traced, so the depth-16
        peak can be the item array alone; the bound is per size, not a peak ratio.
        """
        peaks, sizes = [], []
        for depth in (16, 256):
            cls = merging_class(4, depth) if multiple else chain(depth)
            result, peak = traced_peak(partial(type.mro, cls))
            peaks.append(peak)
            assert result == list(cls.__mro__)
            sizes.append(sys.getsizeof(result))
        assert 5 < sizes[1] / sizes[0] < 25, sizes
        assert all(peak <= 4 * size for peak, size in zip(peaks, sizes, strict=True)), (
            peaks,
            sizes,
        )
        assert peaks[1] > 5 * sizes[0], (peaks, sizes)


class TestClassAttributes:
    """Stored attributes are O(1); `__dict__` is a view; `__subclasses__()` is O(s)."""

    def test_stored_attributes_are_the_same_object_each_read(self) -> None:
        cls = type("Leaf", (chain(10),), {})
        for name in ("__mro__", "__bases__", "__base__", "__name__", "__qualname__"):
            assert getattr(cls, name) is getattr(cls, name), name

    def test_dict_is_a_live_read_only_view(self) -> None:
        cls = type("Holder", (), {"limit": 10})
        view = cls.__dict__
        assert isinstance(view, MappingProxyType)
        cls.extra = 1  # type: ignore[attr-defined]
        assert view["extra"] == 1
        with pytest.raises(TypeError):
            view["limit"] = 20  # type: ignore[index]

    @pytest.mark.serial
    def test_reading_dict_copies_nothing(self) -> None:
        cls = type("Large", (), dict.fromkeys((f"a{i}" for i in range(100_000)), 0))
        cls.__dict__  # noqa: B018 - warm the attribute lookup
        view, peak = traced_peak(lambda: cls.__dict__)
        assert len(view) > 100_000
        assert peak < 1024, f"traced peak {peak} bytes"

    def test_subclasses_lists_only_direct_subclasses(self) -> None:
        base = type("Base", (), {})
        children = [type(f"Child{i}", (base,), {}) for i in range(1_000)]
        grandchild = type("Grandchild", (children[0],), {})
        first, second = base.__subclasses__(), base.__subclasses__()
        assert first == children
        assert grandchild not in first
        assert first is not second

    @pytest.mark.timing
    def test_collected_subclasses_leave_a_costly_sparse_table(self) -> None:
        """One live subclass left of 100,000, against a class that only ever had one."""
        churned, fresh = type("Churned", (), {}), type("Fresh", (), {})
        kept = [type(f"Kid{i}", (churned,), {}) for i in range(100_000)][-1]
        gc.collect()
        only = type("Only", (fresh,), {})
        assert churned.__subclasses__() == [kept] and fresh.__subclasses__() == [only]
        ratio = fastest(churned.__subclasses__, 20) / fastest(fresh.__subclasses__, 20)
        assert ratio > 100, f"99,999 collected subclasses: x{ratio:.1f}"

    @pytest.mark.timing
    def test_rebased_subclasses_leave_a_costly_sparse_table(self) -> None:
        """One subclass left of 20,000 once the rest are given other bases."""
        moved, fresh, elsewhere = (type(name, (), {}) for name in ("Moved", "Fresh", "Elsewhere"))
        kids = [type(f"Kid{i}", (moved,), {}) for i in range(20_000)]
        for kid in kids[:-1]:
            kid.__bases__ = (elsewhere,)
        only = type("Only", (fresh,), {})
        assert moved.__subclasses__() == [kids[-1]] and fresh.__subclasses__() == [only]
        ratio = fastest(moved.__subclasses__, 20) / fastest(fresh.__subclasses__, 20)
        assert ratio > 30, f"19,999 subclasses given other bases: x{ratio:.1f}"

    def test_a_collected_subclass_is_dropped(self) -> None:
        base = type("Base", (), {})
        kept = type("Kept", (base,), {})
        type("Gone", (base,), {})
        gc.collect()
        assert base.__subclasses__() == [kept]


class TestCreationHooksAreCalledOnce:
    """The metaclass, `__set_name__` and `__init_subclass__` run as part of creation."""

    def test_a_class_statement_calls_its_metaclass_once(self) -> None:
        calls: list[tuple[str, tuple[type, ...], dict[str, Any]]] = []

        class Recording(type):
            def __new__(
                mcs, name: str, bases: tuple[type, ...], namespace: dict[str, Any]
            ) -> Recording:
                calls.append((name, bases, dict(namespace)))
                return super().__new__(mcs, name, bases, namespace)

        class Plugin(metaclass=Recording):
            value = 1

        assert len(calls) == 1
        name, bases, namespace = calls[0]
        assert (name, bases, namespace["value"]) == ("Plugin", (), 1)
        assert type(Plugin) is Recording

    def test_set_name_and_init_subclass_run_once_each(self) -> None:
        set_names: list[str] = []
        subclasses: list[type] = []

        class Field:
            def __set_name__(self, owner: type, name: str) -> None:
                set_names.append(name)

        class Base:
            def __init_subclass__(cls) -> None:
                subclasses.append(cls)

        namespace: dict[str, Any] = {f"f{i}": Field() for i in range(50)}
        namespace.update({f"x{i}": i for i in range(50)})
        cls = type("Model", (Base,), namespace)
        assert sorted(set_names) == sorted(f"f{i}" for i in range(50))
        assert subclasses == [cls]


class Name(str):
    """A str subclass: type's attribute cache never stores a lookup by one."""


class TestCallingAClass:
    """`type.__call__` is `__new__` then, for an instance of the class, `__init__`."""

    def test_new_then_init_of_the_results_own_class(self) -> None:
        calls: list[str] = []

        class Point:
            def __new__(cls, x: int) -> Point:
                calls.append("new")
                return super().__new__(cls)

            def __init__(self, x: int) -> None:
                calls.append("init")
                self.x = x

        class Sub(Point):
            def __init__(self, x: int) -> None:
                calls.append("sub init")

        class Hands:
            def __new__(cls) -> Any:
                return Sub.__new__(Sub, 0)

        point = type.__call__(Point, 3)
        assert type(point) is Point and point.x == 3
        assert calls == ["new", "init"]
        calls.clear()
        # Sub is not a subclass of Hands, so neither __init__ runs
        assert type(Hands()) is Sub
        assert calls == ["new"]

    def test_init_runs_for_a_subclass_instance(self) -> None:
        calls: list[str] = []

        class Base:
            def __new__(cls) -> Any:
                return object.__new__(Child)

            def __init__(self) -> None:
                calls.append("base init")

        class Child(Base):
            def __init__(self) -> None:
                calls.append("child init")

        assert type(Base()) is Child
        assert calls == ["child init"]

    def test_a_foreign_result_skips_init(self) -> None:
        class Lookup:
            def __new__(cls, key: str) -> Any:
                return key

            def __init__(self, key: str) -> None:
                raise AssertionError("__init__ ran")

        assert Lookup("key") == "key"

    def test_an_uninstantiable_type_raises(self) -> None:
        with pytest.raises(TypeError, match="cannot create 'list_iterator' instances"):
            type(iter([]))()

    @pytest.mark.timing
    def test_a_foreign_result_scans_its_class_mro(self) -> None:
        """MRO 5 to 2,049 for the result's class: constant predicts 1x.

        `__new__` is a C callable, `dict.get`, so the scan is not hidden
        behind a Python frame.
        """
        times = []
        for depth in (4, 2_048):
            result = chain(depth)()

            class Hands:
                pass

            Hands.__new__ = staticmethod({Hands: result}.get)  # type: ignore[assignment]
            assert Hands() is result
            times.append(fastest(Hands, 5_000))
        ratio = times[1] / times[0]
        assert ratio > 8, f"MRO 5 to 2,049: {times} seconds per call, ratio={ratio:.2f}"


class TestPrepare:
    """`type.__prepare__()` returns a new empty dict and ignores keywords."""

    def test_a_new_empty_dict_each_call(self) -> None:
        first = type.__prepare__("Name", ())
        second = type.__prepare__("Name", (int,), flag=True)
        assert first == second == {}
        assert type(first) is dict and first is not second


class TestClassLevelLookup:
    """`type.__getattribute__` is O(1) cached, O(h) uncached; metaclass data
    descriptors, then the class's MRO, then other metaclass attributes."""

    def test_metaclass_data_descriptors_come_first(self) -> None:
        class Named:
            __name__ = "fake"

        assert Named.__name__ == "Named"
        assert Named.__dict__["__name__"] == "fake"

    def test_the_class_mro_comes_before_the_metaclass(self) -> None:
        class Meta(type):
            greeting = "meta"

        class Plain(metaclass=Meta):
            pass

        class Own(metaclass=Meta):
            greeting = "own"

        assert Plain.greeting == "meta"
        assert Own.greeting == "own"
        assert not hasattr(Plain(), "greeting")

    def test_the_class_method_shadows_types_own(self) -> None:
        cls = type("Plain", (), {})
        assert type.__repr__(cls) == repr(cls) == f"<class '{__name__}.Plain'>"
        with pytest.raises(TypeError):
            cls.__repr__()  # object.__repr__, unbound

    def test_a_miss_raises_and_only_the_operator_calls_getattr(self) -> None:
        class Meta(type):
            def __getattr__(cls, name: str) -> str:
                return f"fallback {name}"

        class Hooked(metaclass=Meta):
            pass

        assert Hooked.missing == "fallback missing"
        with pytest.raises(AttributeError, match="has no attribute 'missing'"):
            type.__getattribute__(Hooked, "missing")
        with pytest.raises(AttributeError):
            type.__getattribute__(type("Plain", (), {}), "missing")

    @pytest.mark.timing
    def test_cached_lookup_ignores_depth_and_uncached_walks_it(self) -> None:
        """Depth 16 to 1,024, name defined on the root: linear predicts 60x."""
        cached, uncached = [], []
        name, uncacheable = "x", Name("x")
        for depth in (16, 1_024):
            leaf = chain(depth, type("Root", (), {"x": 1}))
            assert type.__getattribute__(leaf, uncacheable) == 1
            cached.append(fastest(partial(type.__getattribute__, leaf, name), 5_000))
            uncached.append(fastest(partial(type.__getattribute__, leaf, uncacheable), 500))
        assert cached[1] / cached[0] < 3, cached
        assert uncached[1] / uncached[0] > 20, uncached


class TestClassAssignment:
    """`type.__setattr__`/`__delattr__` are O(1 + t), O((1 + t)·m) for a slotted special method."""

    def test_refusals(self) -> None:
        with pytest.raises(TypeError, match="immutable type 'int'"):
            type.__setattr__(int, "limit", 1)
        with pytest.raises(TypeError, match="immutable type 'int'"):
            type.__delattr__(int, "real")
        cls = type("Plain", (), {})
        with pytest.raises(TypeError, match="attribute name must be string"):
            type.__setattr__(cls, 1, 2)  # type: ignore[arg-type]
        with pytest.raises(AttributeError):
            type.__delattr__(cls, "missing")

    def test_a_metaclass_data_descriptor_handles_the_assignment(self) -> None:
        cls = type("Old", (), {})
        type.__setattr__(cls, "__name__", "New")
        assert cls.__name__ == "New"
        assert "__name__" not in cls.__dict__

    def test_subclasses_see_the_change(self) -> None:
        base = type("Base", (), {"limit": 10})
        child = type("Child", (base,), {})
        assert child.limit == 10  # type: ignore[attr-defined]
        type.__setattr__(base, "limit", 20)
        assert child.limit == 20  # type: ignore[attr-defined]
        type.__delattr__(base, "limit")
        assert not hasattr(child, "limit")

    @staticmethod
    def _family(count: int) -> type:
        base = type("Base", (), {"plain": 0})
        kids = [type(f"Kid{index}", (base,), {}) for index in range(count)]
        base.kids = kids  # type: ignore[attr-defined]  # keeps the weakly held subclasses alive
        getattr(base, "plain")  # noqa: B009 - gives the base a valid cache
        for kid in kids:
            getattr(kid, "plain")  # noqa: B009 - and each subclass
        return base

    @pytest.mark.timing
    @pytest.mark.parametrize("delete", [False, True])
    def test_the_first_change_grows_with_cached_subclasses(self, delete: bool) -> None:
        """0 against 20,000 subclasses that each looked up an attribute."""

        def first(count: int, runs: int) -> float:
            times = []
            for _ in range(runs):
                base = self._family(count)
                change = (
                    partial(type.__delattr__, base, "plain")
                    if delete
                    else partial(type.__setattr__, base, "plain", 1)
                )
                start = timeit.default_timer()
                change()
                times.append(timeit.default_timer() - start)
            return min(times)

        ratio = first(20_000, 3) / first(0, 200)
        assert ratio > 50, f"20,000 cached subclasses: x{ratio:.1f}"

    @pytest.mark.timing
    def test_only_a_slotted_special_method_pays_on_every_assignment(self) -> None:
        def per_call(count: int, name: str, value: Any, calls: int) -> float:
            base = self._family(count)
            type.__setattr__(base, name, value)

            def loop() -> None:
                for _ in range(calls):
                    type.__setattr__(base, name, value)

            return fastest(loop, 1) / calls

        repeat = per_call(20_000, "plain", 2, 1_000) / per_call(0, "plain", 2, 1_000)
        special = per_call(20_000, "__eq__", object.__eq__, 10) / per_call(
            0, "__eq__", object.__eq__, 1_000
        )
        slotless = per_call(20_000, "__enter__", 2, 1_000) / per_call(0, "__enter__", 2, 1_000)
        assert repeat < 3, f"subclasses already invalidated: x{repeat:.1f}"
        assert slotless < 3, f"__enter__ has no type slot: x{slotless:.1f}"
        assert special > 50, f"a special method visits every subclass: x{special:.1f}"

    @pytest.mark.timing
    def test_a_special_method_costs_more_down_a_line_than_across(self) -> None:
        """2,000 subclasses in a line (MROs up to 2,002) against 2,000 direct ones."""
        row = [type("Base", (), {})]
        row += [type(f"Kid{index}", (row[0],), {}) for index in range(2_000)]
        line = [type("Base", (), {})]
        for index in range(2_000):
            line.append(type(f"Line{index}", (line[-1],), {}))
        assert len(line[-1].__mro__) == 2_002

        def cost(base: type) -> float:
            return fastest(partial(type.__setattr__, base, "__eq__", object.__eq__), 1)

        ratio = cost(line[0]) / cost(row[0])
        assert ratio > 20, f"a line against a row of 2,000: x{ratio:.1f}"

    @pytest.mark.timing
    def test_a_special_method_visits_a_subclass_once_per_path(self) -> None:
        """4 to 14 diamonds: classes 13 to 43, paths to the last class 16 to 16,384."""

        def diamonds(count: int) -> list[type]:
            family = [type("Top", (), {})]
            for index in range(count):
                left = type(f"L{index}", (family[-1],), {})
                right = type(f"R{index}", (family[-1],), {})
                family += [left, right, type(f"J{index}", (left, right), {})]
            return family

        def cost(family: list[type]) -> float:
            return fastest(partial(type.__setattr__, family[0], "__eq__", object.__eq__), 3)

        small, large = diamonds(4), diamonds(14)
        assert (len(small), len(large)) == (13, 43)
        ratio = cost(large) / cost(small)
        assert ratio > 100, f"3.3x the classes, 1,024x the paths to the last: x{ratio:.1f}"

    def test_a_special_method_reaches_inheriting_subclasses_only(self) -> None:
        class Base:
            pass

        class Child(Base):
            pass

        class Own(Base):
            def __eq__(self, other: object) -> Any:
                return "own"

        type.__setattr__(Base, "__eq__", lambda self, other: "base")
        assert (Child() == Child()) == "base"
        assert (Own() == Own()) == "own"
        type.__delattr__(Base, "__eq__")
        assert Child() != Child()
        assert (Own() == Own()) == "own"

    def test_assigning_bases_recomputes_every_subclass_mro(self) -> None:
        calls: list[str] = []

        class Counting(type):
            def mro(cls) -> list[type]:
                calls.append(cls.__name__)
                return type.mro(cls)

        old, new = Counting("Old", (), {}), Counting("New", (), {})
        base = Counting("Base", (old,), {})
        kids = [Counting(f"Kid{i}", (base,), {}) for i in range(50)]
        grandchild = Counting("Grandchild", (kids[0],), {})
        calls.clear()
        type.__setattr__(base, "__bases__", (new,))
        assert sorted(calls) == sorted(["Base", "Grandchild", *(k.__name__ for k in kids)])
        assert grandchild.__mro__[3] is new


class TestDirSizeofRepr:
    """`type.__dir__()` merges along `__bases__`; `__sizeof__` and `__repr__` are O(1)."""

    def test_dir_is_unsorted_and_leaves_out_the_metaclass(self) -> None:
        class Meta(type):
            meta_only = 1

        class Base(metaclass=Meta):
            alpha = 1

        class Leaf(Base):
            zeta = 1

        names = type.__dir__(Leaf)
        assert isinstance(names, list)
        assert names.index("zeta") < names.index("alpha")
        assert dir(Leaf) == sorted(names)
        assert "meta_only" not in names and "mro" not in names

    @staticmethod
    def _dict_reads(build: Callable[[type], type]) -> tuple[type, dict[str, int]]:
        reads: dict[str, int] = {}

        class Counting(type):
            def __getattribute__(cls, name: str) -> Any:
                if name == "__dict__":
                    key = type.__getattribute__(cls, "__name__")
                    reads[key] = reads.get(key, 0) + 1
                return super().__getattribute__(name)

        leaf = build(Counting)
        reads.clear()
        type.__dir__(leaf)
        return leaf, reads

    def test_dir_merges_each_class_of_a_chain_once(self) -> None:
        def build(meta: type) -> type:
            cls = meta("C0", (), {})
            for i in range(1, 20):
                cls = meta(f"C{i}", (cls,), {})
            return cls

        leaf, reads = self._dict_reads(build)
        assert len(leaf.__mro__) == 21
        assert reads == {f"C{i}": 1 for i in range(20)}

    def test_dir_merges_a_shared_base_once_per_path(self) -> None:
        def build(meta: type) -> type:
            cls = meta("Top", (), {})
            for i in range(8):
                left = meta(f"L{i}", (cls,), {})
                right = meta(f"R{i}", (cls,), {})
                cls = meta(f"J{i}", (left, right), {})
            return cls

        leaf, reads = self._dict_reads(build)
        assert len(leaf.__mro__) == 3 * 8 + 2
        assert reads["J7"] == 1
        assert reads["Top"] == 2**8, f"Top was merged {reads['Top']} times"

    @pytest.mark.timing
    def test_dir_scans_the_slots_of_deleted_attributes(self) -> None:
        """One attribute left of 100,000, against a class that only ever had it."""
        churned = type("Churned", (), {f"a{i}": i for i in range(100_000)})
        for i in range(99_999):
            type.__delattr__(churned, f"a{i}")
        fresh = type("Fresh", (), {"a99999": 99_999})
        assert churned.__dict__.keys() == fresh.__dict__.keys()
        assert sorted(type.__dir__(churned)) == sorted(type.__dir__(fresh))
        ratio = fastest(partial(type.__dir__, churned), 20) / fastest(
            partial(type.__dir__, fresh), 20
        )
        assert ratio > 15, f"99,999 deleted attributes: x{ratio:.1f}"

    def test_sizeof_leaves_out_the_namespace_and_the_mro(self) -> None:
        small = type("Small", (), {})
        large = type("Large", (chain(100),), dict.fromkeys((f"a{i}" for i in range(10_000)), 0))
        assert type.__sizeof__(small) == type.__sizeof__(large)
        assert sys.getsizeof(small) >= type.__sizeof__(small)

    def test_sizeof_counts_the_shared_key_table(self) -> None:
        class Plain:
            def __init__(self) -> None:
                for i in range(40):
                    setattr(self, f"x{i}", i)

        class Slotted:
            __slots__ = ("x",)

        before = type.__sizeof__(Plain)
        Plain()
        assert type.__sizeof__(Plain) == before
        assert type.__sizeof__(Slotted) < before

    def test_sizeof_of_built_in_types_is_fixed(self) -> None:
        assert type.__sizeof__(int) == type.__sizeof__(str) == type.__sizeof__(bool)

    def test_repr_names_the_module_except_for_built_ins(self) -> None:
        class Outer:
            class Inner:
                pass

        assert type.__repr__(int) == "<class 'int'>"
        assert type.__repr__(type("Fake", (), {"__module__": "builtins"})) == "<class 'Fake'>"
        assert type.__repr__(Outer.Inner) == (
            f"<class '{__name__}.TestDirSizeofRepr."
            "test_repr_names_the_module_except_for_built_ins.<locals>.Outer.Inner'>"
        )


class TestTypeChecks:
    """`type.__instancecheck__` and `__subclasscheck__` scan an MRO, O(h)."""

    def test_instancecheck_falls_back_to_the_class_attribute(self) -> None:
        class Proxy:
            @property
            def __class__(self) -> type:  # type: ignore[override]
                return bool

        leaf = chain(3)
        assert type.__instancecheck__(leaf, leaf())
        assert type.__instancecheck__(object, leaf())
        assert not type.__instancecheck__(int, leaf())
        assert type.__instancecheck__(int, Proxy())  # bool derives from int

    def test_subclasscheck_answers_and_refuses_a_non_class(self) -> None:
        leaf = chain(3)
        assert type.__subclasscheck__(object, leaf)
        assert not type.__subclasscheck__(leaf, object)
        with pytest.raises(TypeError, match="must be a class"):
            type.__subclasscheck__(int, 1)  # type: ignore[arg-type]

        class Pretender:
            __bases__ = (int,)

        assert type.__subclasscheck__(int, Pretender())  # type: ignore[arg-type]
        assert not type.__subclasscheck__(str, Pretender())  # type: ignore[arg-type]

    @pytest.mark.timing
    def test_a_miss_scans_the_whole_mro(self) -> None:
        """MRO 17 to 2,049 against an unrelated class: constant predicts 1x."""
        unrelated = type("Unrelated", (), {})
        instance, subclass, exact = [], [], []
        for depth in (16, 2_048):
            leaf = chain(depth)
            obj = leaf()
            instance.append(fastest(partial(type.__instancecheck__, unrelated, obj), 2_000))
            subclass.append(fastest(partial(type.__subclasscheck__, unrelated, leaf), 2_000))
            exact.append(fastest(partial(type.__instancecheck__, leaf, obj), 2_000))
        assert instance[1] / instance[0] > 5, instance
        assert subclass[1] / subclass[0] > 5, subclass
        assert exact[1] / exact[0] < 3, exact

    @pytest.mark.timing
    def test_a_miss_also_scans_the_class_attribute_mro(self) -> None:
        """A fixed proxy naming a class of MRO 17 to 2,049: constant predicts 1x."""
        unrelated = type("Unrelated", (), {})
        named: list[type] = [object]
        proxy: Any = type("Proxy", (), {"__class__": property(lambda self: named[0])})()
        times = []
        for depth in (16, 2_048):
            named[0] = chain(depth)
            assert proxy.__class__ is named[0]
            times.append(fastest(partial(type.__instancecheck__, unrelated, proxy), 2_000))
        assert times[1] / times[0] > 5, times


class TestUnions:
    """`type.__or__`/`__ror__` build a new union from k members, O(k)."""

    def test_a_new_union_without_duplicates(self) -> None:
        number = int | float
        assert isinstance(number, types.UnionType)
        assert number.__args__ == (int, float)
        assert (int | float) is not number
        widened: Any = type.__or__(float, number)
        assert widened.__args__ == (float, int)
        assert type.__or__(int, int) is int
        reflected: Any = type.__ror__(int, None)
        assert reflected.__args__ == (type(None), int)
        assert (None | int).__args__ == (type(None), int)

    def test_a_non_class_operand_is_refused(self) -> None:
        assert type.__or__(int, "float") is NotImplemented
        with pytest.raises(TypeError, match="unsupported operand"):
            int | "float"  # type: ignore[operator]  # noqa: B018

    @pytest.mark.timing
    def test_or_is_linear_in_the_union_operand(self) -> None:
        """16 to 2,048 members: linear predicts 128x, quadratic 16,384x."""
        times = []
        for count in (16, 2_048):
            union = functools.reduce(operator.or_, (type(f"M{i}", (), {}) for i in range(count)))
            widened: Any = type.__or__(int, union)
            assert len(widened.__args__) == count + 1
            times.append(fastest(partial(type.__or__, int, union), 50))
        ratio = times[1] / times[0]
        assert 20 < ratio < 2_000, f"128x members: {times} seconds, ratio={ratio:.2f}"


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
    """Each block runs in its own subprocess and asserts its own results."""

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
        line, source = next((n, s) for n, s in _blocks() if "[Child, Base, object]" in s)
        mutated = source.replace("[Child, Base, object]", "[Base, Child, object]", 1)

        assert mutated != source, f"the mutation matched nothing in {PAGE.name}:{line}"
        result = _run_block(mutated, tmp_path)
        assert result.returncode != 0
        assert "AssertionError" in result.stderr
