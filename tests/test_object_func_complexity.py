"""Tests for docs/builtins/object_func.md.

The page prices `object()` and the defaults every class inherits from it.
The behaviour in most rows is settled by observation: identity, a hash that
does not change when the instance's contents do, the exceptions a bare
instance raises, and the presence or absence of an instance `__dict__`.
Construction, freeing and attribute lookup are timed against the depth of a
class hierarchy, and instance space is a traced allocation.

Measurement scope:

* `object()`: two calls return distinct objects; `sys.getsizeof()` is the same
  for every instance; there is no `__dict__`; an argument raises TypeError
  naming "takes no arguments"; setting an attribute raises AttributeError.
* `==` and `hash()`: an instance equals only itself, two subclass instances
  with equal attributes are unequal, and `hash()` is unchanged after 1,000
  attributes are added. These check the identity semantics; that neither
  reads the contents, and so is O(1), is read from object_richcompare in
  Objects/typeobject.c and the pointer hash in Python/pyhash.c. A class defining
  `__eq__` alone has `__hash__` None, and hashing an instance raises
  TypeError. `object.__eq__` returns True for the same object and
  NotImplemented for another; `object.__ne__` on a class defining only
  `__eq__` calls it once and inverts it, and passes NotImplemented through.
* ordering raises TypeError, and the four ordering dunders return
  NotImplemented for the same object and another; `repr()` starts
  "<object object at 0x" for `object()` and names the module and qualified
  name for a subclass; `str()` and `format(obj, "")` equal `repr()`; a
  non-empty spec raises TypeError. A counting `__repr__` is called once by
  `str()` and once more by `format(obj, "")`, each checked after its call, and
  a counting `__str__` once by `format(obj, "")`.
* `__sizeof__()` and `sys.getsizeof()` are unchanged after 1,000 attributes
  holding lists are added; a ten-slot class reports seven pointers more than
  a three-slot one, and a slot holding a 10,000-item list adds nothing. A
  tuple subclass, which inherits object's `__sizeof__`, reports 1,000
  pointers more for 1,000 items than for none. Only slots with ordinary names
  are varied: `__dict__` and `__weakref__` entries are not.
* `cls()` on a class with neither `__init__` nor `__new__` nor `__slots__`:
  creating 2,000 instances that are kept alive costs under x3 per instance
  from an MRO of 10 to one of 1,000, which a walk of the MRO would make about x100. With either
  method defined, arguments are accepted.
* freeing those instances, with gc disabled, costs more than x4 per instance
  from an MRO of 100 to one of 1,000; linear predicts x10 and an O(1) free x1.
  The per-step cost of the walk rises at
  depths of thousands, as the class objects stop fitting in cache: 2,000 to
  4,000 measured about x4; the page's O(d) counts steps, not cache misses.
* attribute lookup on a chain of classes built with `type()`: an attribute
  defined on the root, one in the instance `__dict__`, and a missing one read
  with `getattr(obj, name, None)` each cost under x3 from an MRO of 10 to one
  of 1,000. Assigning to the leaf class before each lookup of the root's
  attribute costs more than x4 from an MRO of 100 to one of 1,000, where a
  walk of the MRO predicts about x10 and a cached lookup x1. The timing
  tests pass on 3.11, 3.13 and 3.15.
* precedence, by observation: through `object.__getattribute__`, a property
  wins over an instance `__dict__` entry of the same name, and that entry wins
  over a plain class attribute and a method. It raises AttributeError for a
  missing name without calling the class's counting `__getattr__`, which
  `obj.absent` then calls. `object.__setattr__` and `object.__delattr__` call
  a property's setter and deleter, each checked after its call, and leave a
  same-named `__dict__` entry untouched; they raise without them, and
  deleting a missing attribute raises.
* inherited slots, with an MRO of 2,000: `getattr()`, `setattr()` and
  `delattr()` on a slot the root declares, under subclasses with empty
  `__slots__`, cost more than x4 the same on a slot the leaf declares; a scan
  to the root predicts about x15. Deletion is timed over 2,000 instances set
  up outside the timed loop and kept alive. With an MRO of 1,000,
  `__getstate__()` on 50 slots the root declares costs more than x4 that on
  50 the leaf declares, where a scan per slot predicts about x10 and one scan
  per call about x1.2. They measured x15 to x32 and x17 to x18 on 3.11 and
  3.15. The bound method is bound once outside the timed loop, so the call
  adds no check of its own.
* mixed-type `==` against a bare `object()`, with an MRO of 10 against 2,000:
  `sentinel == obj` costs more than x4 and `obj == sentinel` under x2; they
  measured x15 to x16 and x1.0 on 3.11 and 3.15.
* calling object's methods by name, with an MRO of 10 against 2,000 and a
  root `__str__` returning a constant: `obj.__sizeof__()`,
  `object.__setattr__()`, `sys.getsizeof()` and `format(obj, "")` each cost
  more than x4, where a scan of the MRO predicts about x10 (they measured x7.5
  to x16), while `hash()`, `==`, `repr()` and `str()` cost under x2 (x0.7 to
  x1.1).
* lookup values are asserted with the timings. The uncached lookup's O(d)
  stack is read from assign_version_tag in Objects/typeobject.c, which
  recurses into each base whose version tag a modification invalidated; it is
  not measured, and the timed modification invalidates only the leaf.
* instance space: the traced peak of creating an instance and storing 1,000
  attributes is more than x20 that of storing 10, where linear predicts about
  x100. It runs serially, since xdist's I/O thread allocates while tracemalloc
  is tracing. An instance of a `__slots__` class whose only base is object
  has no `__dict__` and rejects an undeclared attribute, while a slotted
  subclass of a class without slots keeps a `__dict__`.
* `object.__dir__()`: the result is a list that starts with the instance's
  names in insertion order, `dir()` equals it sorted, and clearing it leaves
  the `__dict__` intact. A metaclass counting reads of `__dict__` sees each of
  20 classes in a single-inheritance chain read once, and the root of a chain
  of eight diamonds read 2**8 times, against an MRO of 26.
* `object.__getstate__()`: None for an empty `__dict__`, the `__dict__` itself
  otherwise; for a class with slots and a `__dict__`, `(None, set slots)` or
  `(the __dict__, set slots)`, and `__slotnames__` appears in the class dict on
  the first call. A second call returns a new slot dict, and changing it leaves
  the first and the slot alone. Its time is under x3 from 10 attributes to
  10,000, where a copy predicts x1,000, and more than x10 from 10 set slots
  to 1,000 declared on the class itself, where linear predicts x100.
* `__reduce_ex__(2)`: `copyreg.__newobj__`, `(cls,)`, the `__dict__` itself,
  and None, None for a plain class; a list or dict subclass gives an iterator
  that reflects a change made to the container after the call, so it reads
  the container rather than a copy. The 1,000 args of the class's
  `__getnewargs__` follow the class in the args tuple; a `__getnewargs_ex__`
  with keywords gives `copyreg.__newobj_ex__` and `(cls, args, kwargs)`
  holding the very tuple and dict it returned. An overriding `__reduce__` is
  called once by `__reduce_ex__(2)` and once by `copy.copy()`, and a generator and a lock raise TypeError from both `__reduce_ex__(2)` and
  `copy.copy()`.
* `__reduce__()`: `(cls, object, None)` and no state item for a plain class; for a list
  subclass, `__reduce__()` and `__reduce_ex__(1)` give `_reconstructor` and a
  state that is a new list equal to the items. A slotted class raises
  TypeError naming `__slots__` unless it defines `__getstate__`; one returning
  an empty dict gets a two-item reduction with no state. A class with
  empty `__slots__` is accepted, and so is a subclass with empty `__slots__`
  of a slotted class, whose state then holds the base's slot. Its time on a
  chain of classes is more than x4 from an MRO of 100 to one of 1,000, where a
  walk predicts about x10.
* `object.__init_subclass__()` is None, a counting override is called once per
  subclass, and a class keyword raises TypeError. `object.__subclasshook__()`
  and an ABC's inherited one return NotImplemented, and `issubclass()` follows
  the ABC's registry.
* the getstate, reduce, inherited-slot, mixed-type comparison and
  method-by-name timing tests pass on 3.11 and 3.15.
* every fenced block runs in its own subprocess and asserts its own results,
  and a mutated assertion in one is asserted to fail.

Not settled here:

* The O(1) of `repr()` treats the class's module and qualified names as
  constant length; it is not measured.
* The type attribute cache is finite and shared, so unrelated lookups can
  evict an entry; only invalidation by assignment to a class is measured.
  The page prices lookup at O(1) on that basis.
* The O(n + d) space of `__dir__()`: the d term is the recursion through
  `__bases__` in merge_class_dict in Objects/typeobject.c, read from source,
  not measured.
* The O(d + s) first call of `__getstate__()` on a slotted class is read from
  copyreg._slotnames, which walks the MRO; only the caching is observed. The
  O(m) copy at protocol 0 is observed as a new list, not timed against m.
* Not varied in the construction, freeing and lookup timings: multiple
  inheritance (every chain is single inheritance), attribute values (ints
  only), and the number of slots, whose cost per instance is read from type
  allocation zeroing the instance's fixed size.
"""

from __future__ import annotations

import abc
import copy
import copyreg
import functools
import gc
import pathlib
import re
import struct
import subprocess
import sys
import textwrap
import threading
import time
import tracemalloc
import types
from collections.abc import Callable, Iterator
from typing import Any, ClassVar

import pytest

PAGE = pathlib.Path(__file__).parent.parent / "docs" / "builtins" / "object_func.md"
EXPECTED_BLOCKS = 9


def best_ns(func: Callable[[], Any], repeats: int = 7, inner: int = 2_000) -> float:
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


def create_and_free_ns(cls: type, count: int = 2_000, repeats: int = 7) -> tuple[float, float]:
    """Fastest per-instance cost of creating `count` instances that are kept
    alive, and of then freeing them, in nanoseconds, with gc disabled."""
    best_create = best_free = float("inf")
    was_enabled = gc.isenabled()
    gc.disable()
    try:
        for _ in range(repeats):
            start = time.perf_counter_ns()
            kept = [cls() for _ in range(count)]
            middle = time.perf_counter_ns()
            kept.clear()
            end = time.perf_counter_ns()
            best_create = min(best_create, (middle - start) / count)
            best_free = min(best_free, (end - middle) / count)
    finally:
        if was_enabled:
            gc.enable()
    return best_create, best_free


def chain(depth: int) -> type:
    """A single-inheritance class whose MRO has `depth` entries."""
    cls: type = type("Root", (), {"found": 1})
    for i in range(depth - 2):
        cls = type(f"Level{i}", (cls,), {})
    assert len(cls.__mro__) == depth
    return cls


class TestBareInstances:
    """`object()` is O(1) in time and space: a fixed-size instance with no
    `__dict__`, which takes no arguments and stores no attributes."""

    def test_each_call_is_a_new_fixed_size_instance(self) -> None:
        first, second = object(), object()

        assert first is not second
        assert sys.getsizeof(first) == sys.getsizeof(second)
        assert not hasattr(first, "__dict__")

    def test_an_argument_raises(self) -> None:
        with pytest.raises(TypeError, match="takes no arguments"):
            object(1)  # type: ignore[call-arg]

    def test_an_attribute_cannot_be_set(self) -> None:
        with pytest.raises(AttributeError):
            object().name = "x"  # type: ignore[attr-defined]


class TestIdentityDefaults:
    """`==` and `hash()` are O(1): both use identity, so neither reads what
    the object holds. Defining `__eq__` alone makes a class unhashable."""

    class Plain:
        pass

    def test_equality_is_identity(self) -> None:
        a, b = object(), object()
        assert a == a
        assert a != b
        assert not (a != a)

        first, second = self.Plain(), self.Plain()
        first.value = second.value = 1  # type: ignore[attr-defined]
        assert first != second, "equal contents must not make the default == true"

    def test_hash_ignores_the_contents(self) -> None:
        obj = self.Plain()
        before = hash(obj)
        for i in range(1_000):
            setattr(obj, f"attr{i}", i)

        assert hash(obj) == before

    def test_eq_without_hash_is_unhashable(self) -> None:
        class Point:
            def __eq__(self, other: object) -> bool:
                return True

        assert Point.__hash__ is None
        with pytest.raises(TypeError, match="unhashable"):
            hash(Point())

    def test_eq_is_true_for_itself_and_notimplemented_otherwise(self) -> None:
        a, b = object(), object()

        assert object.__eq__(a, a) is True
        assert object.__eq__(a, b) is NotImplemented
        assert (a == b) is False

    def test_ne_inverts_the_class_eq(self) -> None:
        calls: list[object] = []

        class Always:
            def __eq__(self, other: object) -> bool:
                calls.append(other)
                return True

        first, second = Always(), Always()
        assert Always.__ne__ is object.__ne__
        assert (first != second) is False
        assert calls == [second], "!= must call the class's __eq__ exactly once"

        class Declines:
            def __eq__(self, other: object) -> bool:
                return NotImplemented

        assert object.__ne__(Declines(), Declines()) is NotImplemented


class TestOrderingReprAndFormat:
    """Ordering raises TypeError; `repr()` names the class and address,
    `str()` falls back to it, and `format()` accepts only an empty spec."""

    def test_ordering_raises(self) -> None:
        with pytest.raises(TypeError, match="not supported"):
            object() < object()  # type: ignore[operator]  # noqa: B015

    @pytest.mark.parametrize("name", ["__lt__", "__le__", "__gt__", "__ge__"])
    def test_ordering_dunders_return_notimplemented(self, name: str) -> None:
        a, b = object(), object()
        assert getattr(object, name)(a, b) is NotImplemented
        assert getattr(object, name)(a, a) is NotImplemented

    def test_str_and_empty_format_call_the_class_repr(self) -> None:
        calls: list[str] = []

        class Shown:
            def __repr__(self) -> str:
                calls.append("__repr__")
                return "shown"

        obj = Shown()
        assert Shown.__str__ is object.__str__
        assert str(obj) == "shown"
        assert calls == ["__repr__"]
        assert format(obj, "") == "shown"
        assert calls == ["__repr__", "__repr__"]

    def test_empty_format_calls_the_class_str(self) -> None:
        calls: list[str] = []

        class Printed:
            def __str__(self) -> str:
                calls.append("__str__")
                return "printed"

        assert Printed.__format__ is object.__format__
        assert format(Printed(), "") == "printed"
        assert calls == ["__str__"]

    def test_repr_str_and_empty_format_agree(self) -> None:
        obj = object()
        text = repr(obj)

        assert text.startswith("<object object at 0x")
        assert str(obj) == text
        assert format(obj, "") == text

    def test_a_subclass_repr_names_its_class(self) -> None:
        class Widget:
            pass

        assert repr(Widget()).startswith(f"<{__name__}.{Widget.__qualname__} object at 0x")

    def test_a_format_spec_raises(self) -> None:
        with pytest.raises(TypeError, match="unsupported format string"):
            format(object(), ">20")


class TestConstruction:
    """`cls()` with `object.__new__` and `object.__init__` is O(1) and does not
    grow with the MRO; arguments raise unless the class defines `__init__` or
    `__new__`."""

    @pytest.mark.timing
    def test_creating_an_instance_does_not_grow_with_depth(self) -> None:
        shallow_ns = create_and_free_ns(chain(10))[0]
        deep_ns = create_and_free_ns(chain(1_000))[0]

        ratio = deep_ns / shallow_ns
        assert ratio < 3, (
            f"creating with an MRO of 1,000 cost x{ratio:.2f} an MRO of 10 "
            f"({shallow_ns:.0f}ns to {deep_ns:.0f}ns); a walk of the MRO predicts about x100"
        )

    @pytest.mark.timing
    def test_freeing_an_instance_walks_the_bases(self) -> None:
        shallow_ns = create_and_free_ns(chain(100))[1]
        deep_ns = create_and_free_ns(chain(1_000))[1]

        ratio = deep_ns / shallow_ns
        assert ratio > 4, (
            f"freeing with an MRO 10x deeper cost x{ratio:.1f} ({shallow_ns:.0f}ns to "
            f"{deep_ns:.0f}ns); linear predicts x10 and an O(1) free x1"
        )

    def test_arguments_need_init_or_new(self) -> None:
        class Plain:
            pass

        class WithInit:
            def __init__(self, value: int) -> None:
                self.value = value

        class WithNew:
            def __new__(cls, value: int) -> WithNew:
                return super().__new__(cls)

        with pytest.raises(TypeError, match="takes no arguments"):
            Plain(1)  # type: ignore[call-arg]
        assert WithInit(1).value == 1
        assert isinstance(WithNew(1), WithNew)


class TestAttributeLookup:
    """`obj.attr` is O(1): the class-side lookup is cached per type, so it
    does not grow with the MRO, found or missing. After a class on the MRO
    is modified, the next lookup walks the MRO, O(d)."""

    @pytest.mark.timing
    @pytest.mark.parametrize("where", ["root", "instance", "missing"])
    def test_a_cached_lookup_does_not_grow_with_depth(self, where: str) -> None:
        timings: list[float] = []
        for depth in (10, 1_000):
            obj = chain(depth)()
            obj.own = 1
            if where == "root":
                assert obj.found == 1
                timings.append(best_ns(lambda obj=obj: obj.found))
            elif where == "instance":
                assert obj.own == 1
                timings.append(best_ns(lambda obj=obj: obj.own))
            else:
                assert getattr(obj, "absent", None) is None
                timings.append(best_ns(lambda obj=obj: getattr(obj, "absent", None)))

        ratio = timings[1] / timings[0]
        assert ratio < 3, (
            f"a {where} lookup with an MRO of 1,000 cost x{ratio:.2f} one with 10 "
            f"({timings[0]:.0f}ns to {timings[1]:.0f}ns); a walk of the MRO predicts x100"
        )

    @pytest.mark.timing
    def test_a_lookup_after_modifying_the_class_walks_the_mro(self) -> None:
        timings: list[float] = []
        for depth in (100, 1_000):
            leaf = chain(depth)
            obj = leaf()

            def modify_then_read(leaf: type = leaf, obj: Any = obj) -> Any:
                leaf.bump = 0  # type: ignore[attr-defined]
                return obj.found

            timings.append(best_ns(modify_then_read, inner=500))

        ratio = timings[1] / timings[0]
        assert ratio > 4, (
            f"an MRO 10x deeper cost x{ratio:.1f} ({timings[0]:.0f}ns to "
            f"{timings[1]:.0f}ns); a walk of the MRO predicts about x10, a cached lookup x1"
        )


class TestInstanceSpace:
    """Storing a attributes is O(a) space in the instance `__dict__`; a class
    has no `__dict__` only when it and every base other than object define
    `__slots__`."""

    class Plain:
        pass

    def _peak(self, count: int) -> int:
        names = [f"attr{i}" for i in range(count)]
        tracemalloc.start()
        try:
            obj = self.Plain()
            for name in names:
                setattr(obj, name, 1)
            return tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()

    @pytest.mark.serial
    def test_space_grows_with_the_attributes(self) -> None:
        self._peak(10)
        small, large = self._peak(10), self._peak(1_000)

        assert large > 20 * small, (
            f"1,000 attributes peaked at {large} bytes against {small} for 10; "
            "linear predicts about x100"
        )

    def test_slots_have_no_dict(self) -> None:
        class Slotted:
            __slots__ = ("x",)

        obj = Slotted()
        obj.x = 1
        assert not hasattr(obj, "__dict__")
        with pytest.raises(AttributeError):
            obj.y = 2  # type: ignore[attr-defined]

    def test_slots_below_a_class_with_a_dict_keep_it(self) -> None:
        class Base:
            pass

        class Slotted(Base):
            __slots__ = ("x",)

        obj = Slotted()
        obj.y = 2  # type: ignore[attr-defined]
        assert obj.__dict__ == {"y": 2}


class TestAttributePrecedence:
    """`object.__getattribute__` prefers a data descriptor on the class, then
    the instance `__dict__`, then other class attributes, and raises for a
    missing name without calling `__getattr__`. `__setattr__` and
    `__delattr__` go through a data descriptor when the class has one."""

    def test_a_data_descriptor_beats_the_dict_which_beats_the_class(self) -> None:
        class Layered:
            label = "class"

            @property
            def balance(self) -> str:
                return "property"

            def method(self) -> str:
                return "method"

        obj = Layered()
        obj.__dict__.update(balance="instance", label="instance", method="instance")

        assert object.__getattribute__(obj, "balance") == "property"
        assert object.__getattribute__(obj, "label") == "instance"
        assert object.__getattribute__(obj, "method") == "instance"

    def test_getattribute_does_not_call_getattr(self) -> None:
        calls: list[str] = []

        class Fallback:
            def __getattr__(self, name: str) -> str:
                calls.append(name)
                return "fallback"

        obj = Fallback()
        with pytest.raises(AttributeError, match="absent"):
            object.__getattribute__(obj, "absent")
        assert calls == []
        assert obj.absent == "fallback"
        assert calls == ["absent"]

    def test_setattr_and_delattr_go_through_a_data_descriptor(self) -> None:
        calls: list[str] = []

        class Guarded:
            @property
            def value(self) -> int:
                return 0

            @value.setter
            def value(self, new: int) -> None:
                calls.append("set")

            @value.deleter
            def value(self) -> None:
                calls.append("delete")

            @property
            def fixed(self) -> int:
                return 0

        obj = Guarded()
        obj.__dict__["value"] = "instance"
        object.__setattr__(obj, "value", 1)
        assert calls == ["set"]
        assert obj.__dict__ == {"value": "instance"}
        object.__delattr__(obj, "value")
        assert calls == ["set", "delete"]
        assert obj.__dict__ == {"value": "instance"}
        with pytest.raises(AttributeError, match="no setter"):
            object.__setattr__(obj, "fixed", 1)
        with pytest.raises(AttributeError, match="no deleter"):
            object.__delattr__(obj, "fixed")

    def test_deleting_a_missing_attribute_raises(self) -> None:
        class Plain:
            pass

        obj = Plain()
        object.__setattr__(obj, "name", 1)
        assert obj.__dict__ == {"name": 1}
        object.__delattr__(obj, "name")
        assert obj.__dict__ == {}
        with pytest.raises(AttributeError, match="name"):
            object.__delattr__(obj, "name")


def slotted_chain(depth: int, slots: tuple[str, ...]) -> Any:
    """A class `depth` levels below a base declaring `slots`; the subclasses
    declare empty `__slots__`."""
    cls: type = type("Base", (), {"__slots__": slots})
    for i in range(depth):
        cls = type(f"Sub{i}", (cls,), {"__slots__": ()})
    assert len(cls.__mro__) == depth + 2
    return cls


def slot_names(count: int) -> tuple[str, ...]:
    """`count` slot names, the first `x`."""
    return ("x", *(f"s{i}" for i in range(count - 1)))


@functools.cache
def leaf_slotted(depth: int, count: int = 1) -> Any:
    """A class with an MRO of `depth` that declares `count` slots itself."""
    cls = type("Leaf", (chain(depth - 1),), {"__slots__": slot_names(count)})
    assert len(cls.__mro__) == depth
    return cls


@functools.cache
def base_slotted(depth: int, count: int = 1) -> Any:
    """A class with an MRO of `depth` whose root declares `count` slots, the
    first named `x`."""
    return slotted_chain(depth - 2, slot_names(count))


def delete_ns(cls: type, name: str, count: int = 2_000, repeats: int = 7) -> float:
    """Fastest per-instance cost of deleting slot `name` from `count` instances
    of `cls` that are set up, and kept alive, outside the timed loop."""
    best = float("inf")
    for _ in range(repeats):
        batch = [cls() for _ in range(count)]
        for obj in batch:
            setattr(obj, name, 1)
        start = time.perf_counter_ns()
        for obj in batch:
            delattr(obj, name)
        best = min(best, (time.perf_counter_ns() - start) / count)
        assert not hasattr(batch[0], name)
    return best


class TestInheritedSlots:
    """Reading, setting or deleting a slot that a base declares checks that
    the instance's class derives from that base, which scans the MRO: up to
    O(d) per access, and O(s * d) for `__getstate__()`."""

    @pytest.mark.timing
    @pytest.mark.parametrize("access", ["get", "set", "delete"])
    def test_a_base_slot_access_scans_the_mro(self, access: str) -> None:
        name = "x"
        timings: list[float] = []
        for cls in (leaf_slotted(2_000), base_slotted(2_000)):
            obj = cls()
            setattr(obj, name, 1)
            assert getattr(obj, name) == 1
            if access == "get":
                timings.append(best_ns(lambda obj=obj: getattr(obj, name)))
            elif access == "set":
                timings.append(best_ns(lambda obj=obj: setattr(obj, name, 1)))
            else:
                timings.append(delete_ns(cls, name))

        ratio = timings[1] / timings[0]
        assert ratio > 4, (
            f"with an MRO of 2,000, a slot the root declares cost x{ratio:.1f} one the leaf "
            f"declares to {access} ({timings[0]:.0f}ns to {timings[1]:.0f}ns); "
            "a scan to the root predicts about x15, no scan x1"
        )

    @pytest.mark.timing
    def test_getstate_scans_the_mro_once_per_base_slot(self) -> None:
        timings: list[float] = []
        for cls in (leaf_slotted(1_000, 50), base_slotted(1_000, 50)):
            obj = cls()
            for name in slot_names(50):
                setattr(obj, name, 1)
            assert obj.__getstate__() == (None, dict.fromkeys(slot_names(50), 1))
            timings.append(best_ns(obj.__getstate__, inner=200))

        ratio = timings[1] / timings[0]
        assert ratio > 4, (
            f"with an MRO of 1,000, 50 slots the root declares cost x{ratio:.1f} 50 the leaf "
            f"declares ({timings[0]:.0f}ns to {timings[1]:.0f}ns); a scan per slot predicts "
            "about x10, one scan per call about x1.2"
        )


@functools.cache
def printable_chain(depth: int) -> Any:
    """A class with an MRO of `depth` whose root defines a constant `__str__`."""
    cls: type = type("Root", (), {"__str__": lambda self: "x"})
    for i in range(depth - 2):
        cls = type(f"Level{i}", (cls,), {})
    assert len(cls.__mro__) == depth
    return cls


class TestCallingObjectMethodsByName:
    """Calling one of object's methods by name checks that the instance's
    class derives from object, which scans its MRO: O(d) per call. `format()`
    and `sys.getsizeof()` look the method up and pay it too; operators and
    built-ins that call the type's slot do not."""

    SCANNING: ClassVar[dict[str, Callable[[Any], Any]]] = {
        "obj.__sizeof__()": lambda obj: obj.__sizeof__(),
        "object.__setattr__()": lambda obj: object.__setattr__(obj, "own", 1),
        "sys.getsizeof()": sys.getsizeof,
        "format(obj, '')": lambda obj: format(obj, ""),
    }
    DIRECT: ClassVar[dict[str, Callable[[Any], Any]]] = {
        "hash()": hash,
        "obj == obj": lambda obj: obj == obj,
        "repr()": repr,
        "str()": str,
    }

    @staticmethod
    def _ratio(call: Callable[[Any], Any]) -> tuple[float, list[float]]:
        timings = [best_ns(lambda obj=printable_chain(depth)(): call(obj)) for depth in (10, 2_000)]
        return timings[1] / timings[0], timings

    @pytest.mark.timing
    @pytest.mark.parametrize("label", sorted(SCANNING))
    def test_a_method_called_by_name_scans_the_mro(self, label: str) -> None:
        ratio, timings = self._ratio(self.SCANNING[label])
        assert ratio > 4, (
            f"{label} with an MRO of 2,000 cost x{ratio:.1f} one of 10 "
            f"({timings[0]:.0f}ns to {timings[1]:.0f}ns); a scan predicts about x10"
        )

    @pytest.mark.timing
    @pytest.mark.parametrize("label", sorted(DIRECT))
    def test_a_slot_call_does_not_scan(self, label: str) -> None:
        ratio, timings = self._ratio(self.DIRECT[label])
        assert ratio < 2, (
            f"{label} with an MRO of 2,000 cost x{ratio:.2f} one of 10 "
            f"({timings[0]:.0f}ns to {timings[1]:.0f}ns); a scan predicts about x10"
        )


class TestMixedTypeComparison:
    """Comparing operands of different types checks whether the right
    operand's class derives from the left's, which scans the right operand's
    MRO; the left operand's MRO is not scanned."""

    SENTINEL = object()

    @pytest.mark.timing
    @pytest.mark.parametrize("deep_side", ["left", "right"])
    def test_only_the_right_operands_mro_is_scanned(self, deep_side: str) -> None:
        sentinel = self.SENTINEL
        timings: list[float] = []
        for depth in (10, 2_000):
            obj = printable_chain(depth)()
            if deep_side == "right":
                assert (sentinel == obj) is False
                timings.append(best_ns(lambda obj=obj: sentinel == obj))
            else:
                assert (obj == sentinel) is False
                timings.append(best_ns(lambda obj=obj: obj == sentinel))

        ratio = timings[1] / timings[0]
        message = (
            f"with the deep operand on the {deep_side}, an MRO of 2,000 cost x{ratio:.2f} one "
            f"of 10 ({timings[0]:.0f}ns to {timings[1]:.0f}ns); a scan predicts about x15"
        )
        if deep_side == "right":
            assert ratio > 4, message
        else:
            assert ratio < 2, message


class TestSizeof:
    """`object.__sizeof__()` is O(1): the class's instance size, plus the
    items of a variable-size base. It does not count the instance `__dict__`
    or the objects the instance refers to, and each ordinary slot adds one
    pointer."""

    def test_the_size_does_not_grow_with_the_dict(self) -> None:
        class Plain:
            pass

        obj = Plain()
        before, reported = obj.__sizeof__(), sys.getsizeof(obj)
        for i in range(1_000):
            setattr(obj, f"attr{i}", list(range(10)))

        assert obj.__sizeof__() == before
        assert sys.getsizeof(obj) == reported

    def test_each_slot_adds_one_pointer(self) -> None:
        three: Any = type("Three", (), {"__slots__": tuple("abc")})
        ten: Any = type("Ten", (), {"__slots__": tuple("abcdefghij")})
        obj = ten()
        empty = obj.__sizeof__()
        obj.a = list(range(10_000))  # type: ignore[attr-defined]

        assert empty - three().__sizeof__() == 7 * struct.calcsize("P")
        assert obj.__sizeof__() == empty, "a referenced object must not be counted"

    def test_a_variable_size_base_adds_its_items(self) -> None:
        class Row(tuple[int, ...]):
            pass

        assert tuple.__sizeof__ is object.__sizeof__
        grown = Row(range(1_000)).__sizeof__() - Row().__sizeof__()
        assert grown == 1_000 * struct.calcsize("P")


class TestDir:
    """`object.__dir__()` copies the instance `__dict__` and merges each class
    dictionary along `__bases__`, once per inheritance path, into an
    unsorted list; `dir()` sorts it."""

    def test_it_copies_the_dict_and_returns_an_unsorted_list(self) -> None:
        class Plain:
            pass

        obj = Plain()
        obj.zeta = obj.alpha = 1  # type: ignore[attr-defined]
        names = obj.__dir__()

        assert isinstance(names, list)
        assert names[:2] == ["zeta", "alpha"]
        assert dir(obj) == sorted(names)
        names.clear()
        assert obj.__dict__ == {"zeta": 1, "alpha": 1}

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
        leaf().__dir__()
        return leaf, reads

    def test_single_inheritance_merges_each_class_once(self) -> None:
        def build(meta: type) -> type:
            cls = meta("C0", (), {})
            for i in range(1, 20):
                cls = meta(f"C{i}", (cls,), {})
            return cls

        leaf, reads = self._dict_reads(build)
        assert len(leaf.__mro__) == 21
        assert reads == {f"C{i}": 1 for i in range(20)}

    def test_a_shared_base_is_merged_once_per_path(self) -> None:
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


class TestPickling:
    """`object.__getstate__()` is O(s) and `__reduce_ex__(2+)` O(s + k): the
    state is the instance `__dict__` itself plus a new dict of the set slots,
    and k positional args from `__getnewargs__()` are copied into the args
    tuple, while the containers `__getnewargs_ex__()` returns with keywords are
    kept.
    `__reduce__()` is protocol 0, which walks the MRO and copies the nearest
    built-in base's value."""

    def test_getstate_returns_the_dict_itself_or_none(self) -> None:
        class Plain:
            pass

        obj = Plain()
        assert obj.__getstate__() is None
        obj.name = "x"  # type: ignore[attr-defined]
        assert obj.__getstate__() is obj.__dict__

    def test_getstate_pairs_the_dict_with_the_set_slots(self) -> None:
        cls: Any = type("Slotted", (), {"__slots__": ("x", "y", "__dict__")})
        assert "__slotnames__" not in vars(cls)
        obj = cls()
        assert obj.__getstate__() is None
        assert vars(cls)["__slotnames__"] == ["x", "y"]

        obj.x = 1
        dict_state, slot_state = obj.__getstate__()
        assert dict_state is None and slot_state == {"x": 1}
        obj.z = 2
        dict_state, again = obj.__getstate__()
        assert dict_state is obj.__dict__ and again == {"x": 1}
        assert again is not slot_state, "each call builds a new dict of the slots"
        again["x"] = 0
        assert slot_state == {"x": 1} and obj.x == 1

    @pytest.mark.timing
    def test_getstate_does_not_grow_with_the_dict(self) -> None:
        timings: list[float] = []
        for count in (10, 10_000):
            obj = chain(3)()
            for i in range(count):
                setattr(obj, f"attr{i}", i)
            assert obj.__getstate__() is obj.__dict__
            timings.append(best_ns(obj.__getstate__))

        ratio = timings[1] / timings[0]
        assert ratio < 3, (
            f"__getstate__ with 10,000 attributes cost x{ratio:.2f} 10 "
            f"({timings[0]:.0f}ns to {timings[1]:.0f}ns); copying the dict predicts x1,000"
        )

    @pytest.mark.timing
    def test_getstate_grows_with_the_set_slots(self) -> None:
        timings: list[float] = []
        for count in (10, 1_000):
            names = tuple(f"s{i}" for i in range(count))
            obj: Any = type("Slotted", (), {"__slots__": names})()
            for name in names:
                setattr(obj, name, 1)
            assert len(obj.__getstate__()[1]) == count
            timings.append(best_ns(obj.__getstate__, inner=200))

        ratio = timings[1] / timings[0]
        assert ratio > 10, (
            f"100x the set slots cost x{ratio:.1f} ({timings[0]:.0f}ns to "
            f"{timings[1]:.0f}ns); linear predicts about x100"
        )

    def test_reduce_ex_2_hands_out_the_state_and_iterators(self) -> None:
        class Plain:
            pass

        obj = Plain()
        obj.name = "x"  # type: ignore[attr-defined]
        func, args, state, items, pairs = obj.__reduce_ex__(2)
        assert func is copyreg.__newobj__ and args == (Plain,)  # type: ignore[attr-defined]
        assert state is obj.__dict__ and items is None and pairs is None

        class Items(list[int]):
            pass

        class Pairs(dict[str, int]):
            pass

        values = Items(range(5))
        _, _, state, items, pairs = values.__reduce_ex__(2)
        assert state is None and pairs is None
        values[0] = 99
        assert isinstance(items, Iterator) and list(items) == [99, 1, 2, 3, 4], (
            "the iterator must read the list itself, not a copy"
        )

        mapping = Pairs(a=1)
        _, _, _, items, pairs = mapping.__reduce_ex__(2)
        assert items is None
        mapping["a"] = 99
        assert isinstance(pairs, Iterator) and list(pairs) == [("a", 99)], (
            "the iterator must read the dict itself, not a copy"
        )

    def test_reduce_ex_copies_the_args_from_getnewargs(self) -> None:
        class WithArgs:
            def __new__(cls, *values: int) -> WithArgs:
                return super().__new__(cls)

            def __getnewargs__(self) -> tuple[int, ...]:
                return tuple(range(1_000))

        _, args, *_ = WithArgs().__reduce_ex__(2)
        assert args == (WithArgs, *range(1_000))

    def test_reduce_ex_hands_keyword_args_to_newobj_ex(self) -> None:
        positional, keywords = (1, 2), {"flag": True}

        class WithKeywords:
            def __new__(cls, *args: int, **kwargs: bool) -> WithKeywords:
                return super().__new__(cls)

            def __getnewargs_ex__(self) -> tuple[tuple[int, ...], dict[str, bool]]:
                return positional, keywords

        func, args, *_ = WithKeywords().__reduce_ex__(2)
        assert func is copyreg.__newobj_ex__  # type: ignore[attr-defined]
        assert len(args) == 3
        assert args[0] is WithKeywords and args[1] is positional and args[2] is keywords

    def test_reduce_ex_calls_an_overriding_reduce(self) -> None:
        calls: list[str] = []

        class Custom:
            def __reduce__(self) -> tuple[Any, ...]:
                calls.append("__reduce__")
                return (Custom, ())

        assert Custom.__reduce_ex__ is object.__reduce_ex__
        assert Custom().__reduce_ex__(2) == (Custom, ())
        assert calls == ["__reduce__"]
        assert copy.copy(Custom()).__class__ is Custom
        assert calls == ["__reduce__", "__reduce__"]

    def test_hidden_c_state_raises(self) -> None:
        generator = (x for x in "ab")
        assert type(generator).__reduce_ex__ is object.__reduce_ex__
        for obj in (generator, threading.Lock()):
            with pytest.raises(TypeError, match="cannot pickle"):
                obj.__reduce_ex__(2)
            with pytest.raises(TypeError, match="cannot pickle"):
                copy.copy(obj)

    def test_protocol_0_copies_the_builtin_base(self) -> None:
        class Plain:
            pass

        _, args, *rest = Plain().__reduce__()
        assert args == (Plain, object, None) and rest == []

        class Items(list[int]):
            pass

        values = Items(range(5))
        for result in (values.__reduce__(), values.__reduce_ex__(1)):
            func, (cls, base, state), *_ = result
            assert func is copyreg._reconstructor  # type: ignore[attr-defined]
            assert cls is Items and base is list
            assert type(state) is list and state == [0, 1, 2, 3, 4]

    def test_protocol_0_refuses_slots_without_getstate(self) -> None:
        refused: Any = type("Refused", (), {"__slots__": ("x",)})
        with pytest.raises(TypeError, match="__slots__"):
            refused().__reduce__()

        class Accepted:
            __slots__ = ("x",)

            def __getstate__(self) -> dict[str, int]:
                return {"x": 1}

        assert Accepted().__reduce__()[2] == {"x": 1}

        class EmptyState:
            __slots__ = ("x",)

            def __getstate__(self) -> dict[str, int]:
                return {}

        assert len(EmptyState().__reduce__()) == 2, "a falsy state is not appended"

        empty: Any = type("Empty", (), {"__slots__": ()})
        assert empty().__reduce__()[1] == (empty, object, None)
        inherits: Any = type("Inherits", (refused,), {"__slots__": ()})
        obj = inherits()
        obj.x = 1
        assert obj.__reduce__()[2] == (None, {"x": 1}), "the nearest __slots__ is empty"

    @pytest.mark.timing
    def test_protocol_0_walks_the_mro(self) -> None:
        timings: list[float] = []
        for depth in (100, 1_000):
            obj = chain(depth)()
            assert obj.__reduce__()[1][1] is object
            timings.append(best_ns(obj.__reduce__, inner=200))

        ratio = timings[1] / timings[0]
        assert ratio > 4, (
            f"an MRO 10x deeper cost x{ratio:.1f} ({timings[0]:.0f}ns to "
            f"{timings[1]:.0f}ns); a walk of the MRO predicts about x10"
        )


class TestClassHooks:
    """`object.__init_subclass__()` does nothing and rejects class keywords;
    `object.__subclasshook__()` returns NotImplemented, leaving an ABC's
    normal check in force."""

    def test_init_subclass_is_called_per_subclass(self) -> None:
        created: list[str] = []

        class Base:
            def __init_subclass__(cls) -> None:
                created.append(cls.__name__)
                super().__init_subclass__()

        type("First", (Base,), {})
        type("Second", (Base,), {})
        assert created == ["First", "Second"]
        assert object.__init_subclass__() is None

    def test_init_subclass_rejects_class_keywords(self) -> None:
        class Base:
            pass

        with pytest.raises(TypeError, match="takes no keyword arguments"):
            types.new_class("Sub", (Base,), {"flag": 1})

    def test_subclasshook_leaves_the_abc_check_in_force(self) -> None:
        class Interface(abc.ABC):  # noqa: B024 - an ABC with no abstract methods is the subject
            pass

        assert object.__subclasshook__(int) is NotImplemented
        assert Interface.__subclasshook__(int) is NotImplemented
        assert not issubclass(int, Interface)
        Interface.register(int)
        assert issubclass(int, Interface)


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
        line, source = next((n, s) for n, s in _blocks() if "assert Point.__hash__ is None" in s)
        mutated = source.replace("Point.__hash__ is None", "Point.__hash__ is not None", 1)

        assert mutated != source, f"the mutation matched nothing in {PAGE.name}:{line}"
        assert _run_block(mutated, tmp_path).returncode != 0
