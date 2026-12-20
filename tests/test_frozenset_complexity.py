"""Tests for docs/builtins/frozenset.md and docs/builtins/frozenset_func.md.

The rows that differ from `set` are the ones that hand back an existing
object: `copy()` and `frozenset(fs)` return `fs` itself, so they are O(1).
Identity settles them without timing.

Measurement scope:

* `fs.copy()` and `frozenset(fs)` are asserted to return `fs` for an exact
  frozenset; for an instance of a subclass both are asserted to return a new,
  equal object, which is the O(n) copy. `set(fs)` is asserted to be a new set.
* A frozenset built from a set that had all but 10 of 200,000 elements
  discarded is asserted to be under 1/100 of that set's size, so the result
  is compact even though building it walks the old table; the walk itself is
  timed in tests/test_set_complexity.py.
* That `intersection()` and `difference()` take all of a non-set operand
  none of whose items is in `fs` is asserted for frozensets in
  tests/test_set_complexity.py, beside the same test for sets; that two
  frozensets with colliding hashes still compare elements is in
  tests/test_complexity_caveats.py.
* frozenset.md: `hash()` of a fresh 200,000-element frozenset is asserted
  over 100x the cost of a second `hash()` on the same object, fastest of
  five fresh objects against fastest of five repeats; an equal frozenset
  built separately is asserted to pay the same first-call cost. Element
  `__hash__` is never called by `hash(fs)`: it reuses the hashes stored in
  the table, so the cache is only observable by time.
* frozenset.md: with elements whose `__eq__` counts calls and equal elements
  as distinct objects, a dict lookup by an equal but distinct frozenset of
  100 elements is asserted to compare all 100, and a lookup by the stored
  object to compare none. `==` between frozensets of different lengths
  compares none; `fs <= other` compares the n elements of `fs` against a
  1,000-element `other`, and `fs >= other` the m elements of `other`.
* frozenset.md: union, intersection, difference and symmetric difference,
  as operators and as methods, are asserted to return a new object, neither
  operand, a frozenset when a frozenset is on the left and a set when a set
  is.
* frozenset.md: `frozenset(range(65_536)).difference(range(65_535))` keeps
  one element and is asserted over 1,000x the size of a one-element
  frozenset, the table the copy started with; the same difference with a
  set operand is asserted compact. Retention depends on where the removals
  leave the table against its resize threshold: from 65,535 elements the
  same removal compacts, which is why the page says "can keep". The cost of
  walking such a table is timed for sets in tests/test_set_complexity.py.
* frozenset_func.md: elements with a counting `__hash__` are
  hashed exactly once per item from a list of 1,000 holding 100 distinct
  values, and not at all from a set, a dict, a frozenset subclass instance
  or (3.15+) a frozendict of 1,000 distinct keys. A result built from 1,000
  equal items is asserted to be no larger than one built from a single
  item. `frozenset(itertools.repeat(x, 10**6))` is asserted to trace a peak under 64 KiB, where a copied list would need
  about 8 MB. With every hash equal, 40 and 80 elements must cost at least
  k(k-1)/2 `__eq__` calls, and doubling k must more than triple them.
* frozenset_func.md: building from a dict of 200,000 keys with all but 10
  deleted must cost more than 50x building from a fresh 10-key dict; the
  same for a sparse set is timed in tests/test_set_complexity.py. Only int
  elements were used; element type and hash cost were not varied.
* frozenset.md, dunders: each dunder named beside an operator is called
  directly and asserted to give the operator's result on set and frozenset
  operands. Each dunder the audit gates on the page is asserted to be
  covered by its own `frozenset.__x__(` mention and by nothing else.
* frozenset.md, other operands: `__or__`, `__and__`, `__sub__`, `__xor__` and
  the six comparison methods return `NotImplemented` for a list, a dict
  `keys()` view and an int; `fs | d.keys()` is asserted to give a set, and
  `fs | [1]` and `fs < [1]` to raise `TypeError`.
* frozenset.md, reflected operators: `__ror__`, `__rand__`, `__rsub__` and
  `__rxor__` return `NotImplemented` for a list, an int and a `keys()` view,
  and `[1] | fs` raises `TypeError`. With a set and with a frozenset `other`
  each returns a new object of `other`'s type equal to `other op fs`, leaving
  both operands unchanged. On a 100,000-element frozenset, refusing an int
  traces under 1/1,000 of its size and costs under x5 for 100x the elements
  (1,000 and 100,000 ints from 2,000 up). With a 10-element set `other`,
  `__rand__` and `__rsub__` cost under x5 across the same two sizes, where a
  bound in n predicts x100.
* frozenset.md, a set as the element to find: `{1, 2} in fs` and
  `frozenset.__contains__()` find the equal frozenset. With a
  100,000-element set key, against a frozenset holding no equal element so
  that no key is compared (their hashes are asserted to differ), a lookup
  must cost more than 100x one with a 10-element key; the timed call
  includes building and freeing the temporary frozenset before 3.14. The
  100,000-element key traces a peak under 4 KiB from 3.14 and over 1.6 MB
  before.
* frozenset.md, `iter(fs)` costs under x5 for 100x the elements and traces
  under 1,000 bytes on 100,000.
* frozenset.md, object protocol: `frozenset.__getattribute__()` returns the
  bound method and raises `AttributeError` for a missing name; it is in
  `vars(frozenset)`, and in the audit's dunders, on 3.11 only, both of which
  are asserted.
  `repr()` of 1,000 elements, each with a distinct five-character repr,
  calls each one's `__repr__` exactly once and gives exactly
  `frozenset({...})` in iteration order, and `str()` and
  `frozenset.__repr__()` give the same text; one element with a
  10,000,000-character repr traces between one and four times the result's
  length in bytes. `__sizeof__()` and `sys.getsizeof()` give the same size
  for ten short strings as for ten 1,000,000-character ones, over 100x that
  for a 100,000-element table, and cost under x5 for 100x the elements.
  `__reduce__()` returns `(frozenset, (list,), None)` with a new list each
  call that rebuilds an equal frozenset, a subclass instance's class and
  `__dict__` as state, and traces over 20x the peak on 100x the elements.
  `frozenset[int]` is a `types.GenericAlias` equal to
  `frozenset.__class_getitem__(int)`.
* frozenset.md, `isdisjoint()`: a one-element frozenset against a
  1,000-element set subclass, and a frozenset subclass, whose `__iter__`
  counts is asserted to take all 1,000 elements from it, and one when the
  frozenset holds the first element it yields.
* frozenset.md, sparse tables: `repr()` and `frozenset.__reduce__()` of the
  one-element frozenset `difference()` leaves from 65,536 ints, and
  `x in fs` with a one-element set key left from 200,000 by `discard()`,
  must each cost more than 50x the same on a compact one-element operand.
* Every fenced Python block on both pages runs in its own subprocess, and a
  mutated assertion in one of them is asserted to fail.

Not settled here:

* The `repr()` row's O(w) time follows from Objects/setobject.c
  (`set_repr()` collects the elements into a list, formats its repr once and
  wraps it); the tests count the reprs called and trace the peak of one long
  result, but do not time it.
* The O(n+m) of `__ror__()` and `__rxor__()` with a set `other` is the `|`
  and `^` rows' cost reached with the operands swapped, and is not timed
  separately. The reflected operators were timed with int elements and a
  10-element `other` that `fs` wholly contains; a disjoint `other` was not
  timed.
* The dunder-mention test establishes that each `frozenset.__x__(` mention
  is what covers the dunder, not that the mention sits in a priced row.
* What a dict view or another type's reflected method costs when it answers
  an operator is that type's, and is priced on its own page.
"""

from __future__ import annotations

import builtins
import itertools
import pathlib
import re
import subprocess
import sys
import textwrap
import time
import tracemalloc
import types
from collections.abc import Callable, Iterator
from typing import Any, ClassVar

import pytest

from scripts import audit_documentation as audit

DOCS = pathlib.Path(__file__).parent.parent / "docs" / "builtins"
PAGE = DOCS / "frozenset.md"
PAGES = {"frozenset.md": 8, "frozenset_func.md": 5}
FROZENDICT: Any = getattr(builtins, "frozendict", None)


class SubFrozenset(frozenset[int]):
    pass


class TestReturnsItself:
    def test_copy_returns_the_same_object(self) -> None:
        fs = frozenset(range(1_000))
        assert fs.copy() is fs

    def test_the_constructor_returns_the_same_object(self) -> None:
        fs = frozenset(range(1_000))
        assert frozenset(fs) is fs

    def test_a_subclass_instance_is_copied(self) -> None:
        sub = SubFrozenset(range(1_000))
        for copied in (sub.copy(), frozenset(sub)):
            assert copied is not sub and copied == sub and type(copied) is frozenset

    def test_set_of_it_is_a_new_set(self) -> None:
        fs = frozenset(range(10))
        assert set(fs) is not fs and set(fs) == fs


def test_building_from_a_sparse_set_is_compact() -> None:
    s = set(range(200_000))
    for i in range(10, 200_000):
        s.discard(i)
    frozen = frozenset(s)
    assert frozen == s
    assert sys.getsizeof(frozen) * 100 < sys.getsizeof(s)


# frozenset.md


def _fastest_ns(func: Callable[[], object], repeats: int = 5) -> int:
    best = None
    for _ in range(repeats):
        start = time.perf_counter_ns()
        func()
        elapsed = time.perf_counter_ns() - start
        best = elapsed if best is None else min(best, elapsed)
    assert best is not None
    return best


class _Counted:
    """An element whose equality checks are counted; equal values are distinct objects."""

    comparisons = 0

    def __init__(self, value: int) -> None:
        self.value = value

    def __hash__(self) -> int:
        return hash(self.value)

    def __eq__(self, other: object) -> bool:
        type(self).comparisons += 1
        return isinstance(other, _Counted) and self.value == other.value


def _counted(n: int, start: int = 0) -> frozenset[_Counted]:
    return frozenset(_Counted(i) for i in range(start, start + n))


class TestHashIsCachedPerObject:
    """`hash(fs)` is O(n) on the first call and O(1) after, per object."""

    SIZE = 200_000

    @pytest.mark.timing
    def test_a_second_hash_reads_the_cache(self) -> None:
        items = list(range(2_000, 2_000 + self.SIZE))
        fresh = iter([frozenset(items) for _ in range(5)])
        first_ns = _fastest_ns(lambda: hash(next(fresh)))
        hashed = frozenset(items)
        hash(hashed)
        cached_ns = _fastest_ns(lambda: hash(hashed))
        assert first_ns > cached_ns * 100, f"first {first_ns}ns, cached {cached_ns}ns"

    @pytest.mark.timing
    def test_an_equal_frozenset_computes_its_own(self) -> None:
        items = list(range(2_000, 2_000 + self.SIZE))
        hashed = frozenset(items)
        hash(hashed)
        twins = iter([frozenset(items) for _ in range(5)])
        twin_ns = _fastest_ns(lambda: hash(next(twins)))
        cached_ns = _fastest_ns(lambda: hash(hashed))
        assert twin_ns > cached_ns * 100, f"twin {twin_ns}ns, cached {cached_ns}ns"


class TestComparisonsCountElements:
    """Lookups and comparisons compare elements unless identity or length settles them."""

    def test_an_equal_key_compares_every_element(self) -> None:
        fs, twin = _counted(100), _counted(100)
        table = {fs: "found"}
        _Counted.comparisons = 0
        assert table[twin] == "found"
        assert _Counted.comparisons == 100

    def test_the_same_key_compares_nothing(self) -> None:
        fs = _counted(100)
        table = {fs: "found"}
        _Counted.comparisons = 0
        assert table[fs] == "found"
        assert _Counted.comparisons == 0

    def test_different_lengths_are_unequal_without_comparing(self) -> None:
        small, large = _counted(100), _counted(101)
        _Counted.comparisons = 0
        assert small != large and not small == large
        assert _Counted.comparisons == 0

    def test_subset_looks_up_the_left_operand(self) -> None:
        fs, other = _counted(10), _counted(1_000)
        _Counted.comparisons = 0
        assert fs <= other and fs < other
        assert _Counted.comparisons == 20

    def test_superset_looks_up_the_right_operand(self) -> None:
        fs, other = _counted(1_000), _counted(10)
        _Counted.comparisons = 0
        assert fs >= other and fs > other
        assert _Counted.comparisons == 20


class TestOperationsReturnNewObjects:
    """Each operation returns a new object, of the type of the set on its left."""

    OPERATIONS: ClassVar[list[Callable[[Any, Any], Any]]] = [
        lambda a, b: a | b,
        lambda a, b: a & b,
        lambda a, b: a - b,
        lambda a, b: a ^ b,
        lambda a, b: a.union(b),
        lambda a, b: a.intersection(b),
        lambda a, b: a.difference(b),
        lambda a, b: a.symmetric_difference(b),
    ]

    @pytest.mark.parametrize("operation", OPERATIONS)
    def test_a_frozenset_on_the_left_gives_a_new_frozenset(
        self, operation: Callable[[Any, Any], Any]
    ) -> None:
        fs = frozenset(range(10))
        for other in (frozenset(), fs, {1, 2}):
            result = operation(fs, other)
            assert type(result) is frozenset and result is not fs and result is not other

    @pytest.mark.parametrize("operation", OPERATIONS)
    def test_a_set_on_the_left_gives_a_set(self, operation: Callable[[Any, Any], Any]) -> None:
        left = {1, 2}
        result = operation(left, frozenset(range(10)))
        assert type(result) is set and result is not left


class CountingIterSet(set[int]):
    """A set subclass that counts the elements its `__iter__` yields."""

    yielded = 0

    def __iter__(self) -> Iterator[int]:
        for item in super().__iter__():
            CountingIterSet.yielded += 1
            yield item


class CountingIterFrozenset(frozenset[int]):
    """A frozenset subclass that counts the elements its `__iter__` yields."""

    def __iter__(self) -> Iterator[int]:
        for item in super().__iter__():
            CountingIterSet.yielded += 1
            yield item


@pytest.mark.parametrize("kind", [CountingIterSet, CountingIterFrozenset])
def test_isdisjoint_iterates_a_subclass(kind: type[Any]) -> None:
    """`fs.isdisjoint(other)`: a subclass of set or frozenset is iterated like any
    iterable, so a one-element frozenset against a 1,000-element subclass
    instance takes all 1,000."""
    fs = frozenset({-1})
    other = kind(range(2_000, 3_000))
    CountingIterSet.yielded = 0

    assert fs.isdisjoint(other)
    assert CountingIterSet.yielded == 1_000

    shared = frozenset({next(iter(other))})
    CountingIterSet.yielded = 0
    assert not shared.isdisjoint(other)
    assert CountingIterSet.yielded == 1, "it stops at the first common element"


class TestDifferenceCanLeaveASparseTable:
    """`difference()` with a non-set iterable copies the table and removes from the copy."""

    def test_removing_most_elements_keeps_the_table(self) -> None:
        sparse = frozenset(range(65_536)).difference(range(65_535))
        assert sparse == {65_535}
        assert sys.getsizeof(sparse) > sys.getsizeof(frozenset([65_535])) * 1_000

    def test_a_set_operand_gives_a_compact_result(self) -> None:
        compact = frozenset(range(65_536)).difference(set(range(65_535)))
        assert sys.getsizeof(compact) == sys.getsizeof(frozenset([65_535]))


def int_frozenset(size: int) -> frozenset[int]:
    """`size` ints from 2,000 up, clear of the small-int cache."""
    return frozenset(range(2_000, 2_000 + size))


def peak_bytes(func: Callable[[], Any]) -> int:
    """Peak traced allocation while func runs, after one untraced warm-up call."""
    func()
    tracemalloc.start()
    try:
        func()
        return tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()


SIZES = (1_000, 100_000)
FORWARD = {
    "__or__": lambda a, b: a | b,
    "__and__": lambda a, b: a & b,
    "__sub__": lambda a, b: a - b,
    "__xor__": lambda a, b: a ^ b,
}
REFLECTED = {
    "__ror__": "__or__",
    "__rand__": "__and__",
    "__rsub__": "__sub__",
    "__rxor__": "__xor__",
}
COMPARISONS = {
    "__eq__": lambda a, b: a == b,
    "__ne__": lambda a, b: a != b,
    "__le__": lambda a, b: a <= b,
    "__lt__": lambda a, b: a < b,
    "__ge__": lambda a, b: a >= b,
    "__gt__": lambda a, b: a > b,
}


class TestTheOperatorDundersAreTheOperators:
    """Each dunder named beside an operator in the frozenset tables does what the
    operator does, on operands the operator handles without falling back."""

    def test_length_membership_iteration_and_hash(self) -> None:
        fs = frozenset({2_000, 2_001})

        assert frozenset.__len__(fs) == len(fs) == 2
        assert frozenset.__contains__(fs, 2_000) is (2_000 in fs) is True
        assert frozenset.__contains__(fs, 5) is (5 in fs) is False
        assert list(frozenset.__iter__(fs)) == list(fs)
        assert sorted(fs) == [2_000, 2_001]
        assert frozenset.__hash__(fs) == hash(fs)

    @pytest.mark.parametrize("name", list(FORWARD))
    def test_each_set_operation(self, name: str) -> None:
        fs = frozenset({1, 2, 3})
        for other in ({3, 4}, frozenset({2, 5}), fs):
            result = vars(frozenset)[name](fs, other)
            assert type(result) is frozenset and result == FORWARD[name](fs, other)

    @pytest.mark.parametrize("name", list(COMPARISONS))
    def test_each_comparison(self, name: str) -> None:
        fs = frozenset({1, 2})
        for other in ({1, 2}, frozenset({1, 2, 3}), frozenset({1}), {5, 6}):
            assert vars(frozenset)[name](fs, other) is COMPARISONS[name](fs, other)


class TestOtherOperandsAreLeftToTheirOwnMethods:
    """The operators and comparisons handle only sets and frozensets and return
    `NotImplemented` for anything else: a dict view answers `fs | d.keys()` with a
    set, and `fs | [1]` raises `TypeError`."""

    @pytest.mark.parametrize("name", list(FORWARD) + list(COMPARISONS))
    def test_a_non_set_operand_is_refused(self, name: str) -> None:
        fs = frozenset({1, 2})
        for other in ([1], {1: 0}.keys(), 5):
            assert vars(frozenset)[name](fs, other) is NotImplemented

    def test_a_dict_view_answers_with_a_set(self) -> None:
        fs = frozenset({1, 2})
        merged = fs | {3: 0}.keys()

        assert type(merged) is set and merged == {1, 2, 3}
        assert fs <= {1: 0, 2: 0, 3: 0}.keys()

    def test_a_list_raises(self) -> None:
        fs = frozenset({1, 2})
        with pytest.raises(TypeError, match="unsupported operand"):
            _ = fs | [1]  # type: ignore[operator]
        with pytest.raises(TypeError, match="'<' not supported"):
            _ = fs < [1]  # type: ignore[operator]


class TestReflectedOperators:
    """`frozenset.__ror__(other)`, `__rand__`, `__rsub__`, `__rxor__` | O(1), or the
    cost of `other | fs`, `other & fs`, `other - fs`, `other ^ fs` when `other` is a
    set or frozenset: they return `NotImplemented` for anything else.

    The refusal is held under 1/1,000 of a 100,000-element frozenset's size in
    traced allocation and under x5 in time for 100x the elements. With a 10-element
    set `other`, `__rand__` (O(min(n,m))) and `__rsub__` (O(m)) are held under x5
    for frozensets of 1,000 and 100,000 elements, where an O(n) bound predicts x100."""

    @pytest.mark.parametrize("name", list(REFLECTED))
    def test_anything_but_a_set_or_frozenset_is_refused(self, name: str) -> None:
        fs = frozenset({1, 2})
        for other in ([1], 5, {1: 0}.keys()):
            assert vars(frozenset)[name](fs, other) is NotImplemented
        with pytest.raises(TypeError, match="unsupported operand"):
            _ = [1] | fs  # type: ignore[operator]

    @pytest.mark.parametrize("name", list(REFLECTED))
    @pytest.mark.parametrize("kind", [set, frozenset], ids=["set", "frozenset"])
    def test_a_set_other_gives_other_op_fs(self, name: str, kind: Any) -> None:
        fs = frozenset({1, 2, 3})
        other = kind({3, 4})
        expected = FORWARD[REFLECTED[name]](other, fs)

        result = vars(frozenset)[name](fs, other)

        assert type(result) is type(expected) is kind and result == expected
        assert result is not other and result is not fs
        assert other == {3, 4} and fs == {1, 2, 3}

    @pytest.mark.parametrize("name", list(REFLECTED))
    def test_the_refusal_allocates_far_less_than_the_frozenset(self, name: str) -> None:
        fs = int_frozenset(SIZES[1])
        method = vars(frozenset)[name]

        refused = peak_bytes(lambda: method(fs, 5))

        assert refused * 1_000 < sys.getsizeof(fs), f"refusing peaked at {refused} bytes"

    @pytest.mark.timing
    @pytest.mark.parametrize("name", list(REFLECTED))
    def test_the_refusal_does_not_scale_with_the_frozenset(self, name: str) -> None:
        small, large = (int_frozenset(size) for size in SIZES)
        method = vars(frozenset)[name]

        small_ns = best_ns(lambda: method(small, 5), inner=10_000)
        large_ns = best_ns(lambda: method(large, 5), inner=10_000)

        assert large_ns < small_ns * 5, f"{name}: {small_ns:.0f}ns vs {large_ns:.0f}ns on 100x"

    @pytest.mark.timing
    @pytest.mark.parametrize("name", ["__rand__", "__rsub__"])
    def test_a_small_other_does_not_scale_with_the_frozenset(self, name: str) -> None:
        small, large = (int_frozenset(size) for size in SIZES)
        other = set(range(2_000, 2_010))
        method = vars(frozenset)[name]

        small_ns = best_ns(lambda: method(small, other), inner=1_000)
        large_ns = best_ns(lambda: method(large, other), inner=1_000)

        assert len(method(large, other)) == (10 if name == "__rand__" else 0)
        assert large_ns < small_ns * 5, f"{name}: {small_ns:.0f}ns vs {large_ns:.0f}ns on 100x"


class TestASetAsTheElementToFind:
    """`x in fs`: a set `x` is hashed as a frozenset, O(k) time for its k elements,
    and O(k) space before 3.14, which copies it into a temporary frozenset."""

    K_SMALL = 10
    K_LARGE = 100_000

    @pytest.mark.parametrize("lookup", ["in", "__contains__"])
    def test_a_set_finds_the_equal_frozenset(self, lookup: str) -> None:
        groups = frozenset({frozenset({1, 2}), frozenset({3})})
        contains: Callable[[Any], bool] = (
            (lambda key: key in groups)
            if lookup == "in"
            else (lambda key: frozenset.__contains__(groups, key))
        )

        assert contains({1, 2}) is True
        assert contains({1}) is False

    @pytest.mark.timing
    @pytest.mark.parametrize("lookup", ["in", "__contains__"])
    def test_the_lookup_cost_grows_with_the_key(self, lookup: str) -> None:
        # No equal element, so the cost is hashing the key, not comparing it.
        groups = frozenset({frozenset({-1})})

        def run(k: int) -> float:
            key = set(range(2_000, 2_000 + k))
            assert hash(frozenset(key)) != hash(frozenset({-1})), "the hashes must not collide"
            if lookup == "in":
                return best_ns(lambda: key in groups, inner=10)
            return best_ns(lambda: frozenset.__contains__(groups, key), inner=10)

        small_ns, large_ns = run(self.K_SMALL), run(self.K_LARGE)
        assert large_ns > small_ns * 100, f"{lookup}: {small_ns:.0f}ns vs {large_ns:.0f}ns"

    @pytest.mark.parametrize("lookup", ["in", "__contains__"])
    def test_the_space_depends_on_the_version(self, lookup: str) -> None:
        key = set(range(2_000, 2_000 + self.K_LARGE))
        groups = frozenset({frozenset(key)})
        contains: Callable[[], bool] = (
            (lambda: key in groups)
            if lookup == "in"
            else (lambda: frozenset.__contains__(groups, key))
        )
        tracemalloc.start()
        try:
            found = contains()
            _, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        assert found
        if sys.version_info >= (3, 14):
            assert peak < 4 * 1024, f"traced peak {peak} bytes"
        else:
            assert peak > self.K_LARGE * 16, f"traced peak {peak} bytes"


class TestMakingAnIteratorIsConstant:
    """`iter(fs)` | O(1) | O(1): it neither walks nor copies the frozenset. 100x
    the elements is held under x5 in time, and the iterator's traced peak under
    1,000 bytes on a 100,000-element frozenset."""

    @pytest.mark.timing
    def test_the_cost_does_not_scale_with_the_frozenset(self) -> None:
        small, large = (int_frozenset(size) for size in SIZES)

        small_ns = best_ns(lambda: iter(small), inner=10_000)
        large_ns = best_ns(lambda: iter(large), inner=10_000)

        assert large_ns < small_ns * 5, f"{small_ns:.0f}ns vs {large_ns:.0f}ns on 100x"

    def test_the_frozenset_is_not_copied(self) -> None:
        fs = int_frozenset(SIZES[1])

        peak = peak_bytes(lambda: iter(fs))

        assert peak < 1_000, f"making an iterator peaked at {peak} bytes"


class CountedRepr:
    """A hashable object whose repr() calls are counted per instance."""

    def __init__(self, text: str) -> None:
        self.text = text
        self.calls = 0

    def __repr__(self) -> str:
        self.calls += 1
        return self.text


class SubWithState(frozenset[int]):
    pass


class TestObjectProtocol:
    """`fs.name` | O(1); `repr(fs)`, `str(fs)` | O(w) | O(w), w = length of the
    result, plus each element's repr(); `sys.getsizeof(fs)`, `__sizeof__()` | O(1),
    counting the table and not the elements; `__reduce__()` | O(n) | O(n),
    `(type(fs), (list(fs),), state)`; `frozenset[int]` | a `types.GenericAlias`."""

    def test_getattribute_finds_the_bound_method(self) -> None:
        fs = frozenset({1})

        copy = frozenset.__getattribute__(fs, "copy")
        assert copy == fs.copy and copy() is fs
        with pytest.raises(AttributeError):
            frozenset.__getattribute__(fs, "missing")

    def test_getattribute_is_frozenset_s_own_on_3_11_only(self) -> None:
        own = sys.version_info < (3, 12)
        assert ("__getattribute__" in vars(frozenset)) == own
        assert ("__getattribute__" in audit.audited_dunders(frozenset)) == own

    def test_repr_formats_every_element_once(self) -> None:
        items = [CountedRepr(f"E{i:04d}") for i in range(1_000)]
        fs = frozenset(items)

        text = repr(fs)

        assert all(item.calls == 1 for item in items)
        assert text == "frozenset({" + ", ".join(item.text for item in fs) + "})"
        assert frozenset.__repr__(fs) == str(fs) == text
        assert repr(frozenset()) == "frozenset()"

    def test_repr_allocates_the_length_of_its_result(self) -> None:
        fs = frozenset({CountedRepr("x" * 10_000_000)})
        width = len(repr(fs))

        peak = peak_bytes(lambda: repr(fs))

        assert width < peak < 4 * width, f"a {width}-character repr peaked at {peak} bytes"

    def test_the_size_counts_the_table_not_the_elements(self) -> None:
        small = frozenset(f"{i}" for i in range(10))
        large = frozenset(f"{i}" + "x" * 999_999 for i in range(10))

        assert small.__sizeof__() == large.__sizeof__()
        assert sys.getsizeof(small) == sys.getsizeof(large)
        table = int_frozenset(SIZES[1])
        assert table.__sizeof__() > small.__sizeof__() * 100, "the table itself is counted"
        assert sys.getsizeof(table) > sys.getsizeof(small) * 100

    @pytest.mark.timing
    @pytest.mark.parametrize("name", ["sys.getsizeof", "__sizeof__"])
    def test_the_size_does_not_scale_with_the_frozenset(self, name: str) -> None:
        operations: dict[str, Callable[[Any], Any]] = {
            "sys.getsizeof": sys.getsizeof,
            "__sizeof__": lambda fs: fs.__sizeof__(),
        }
        op = operations[name]
        small, large = (int_frozenset(size) for size in SIZES)

        small_ns = best_ns(lambda: op(small), inner=10_000)
        large_ns = best_ns(lambda: op(large), inner=10_000)

        assert large_ns < small_ns * 5, f"{name}: {small_ns:.0f}ns vs {large_ns:.0f}ns on 100x"

    def test_reduce_returns_a_new_list_of_the_elements(self) -> None:
        fs = frozenset({2_000, 2_001, 2_002})

        cls, args, state = fs.__reduce__()
        again = fs.__reduce__()[1][0]

        assert cls is frozenset and state is None
        assert type(args) is tuple and len(args) == 1
        assert type(args[0]) is list and sorted(args[0]) == sorted(fs)
        assert args[0] is not again
        assert {id(item) for item in args[0]} == {id(item) for item in fs}
        assert cls(*args) == fs

    def test_reduce_carries_a_subclass_and_its_state(self) -> None:
        sub = SubWithState({1, 2})
        sub.tag = "kept"  # type: ignore[attr-defined]

        cls, args, state = sub.__reduce__()

        assert cls is SubWithState and sorted(args[0]) == [1, 2]
        assert state == {"tag": "kept"}

    def test_reduce_allocates_the_elements(self) -> None:
        small, large = (int_frozenset(size) for size in SIZES)

        small_peak = peak_bytes(small.__reduce__)
        large_peak = peak_bytes(large.__reduce__)

        assert large_peak > small_peak * 20, f"{small_peak} vs {large_peak} bytes on 100x"

    def test_subscripting_the_class_gives_a_generic_alias(self) -> None:
        alias = frozenset[int]

        assert isinstance(alias, types.GenericAlias)
        assert alias.__origin__ is frozenset and alias.__args__ == (int,)
        assert frozenset.__class_getitem__(int) == alias


def _sparse(size: int) -> set[int]:
    """A set of `size` ints from 2,000 up with all but the first removed."""
    s = set(range(2_000, 2_000 + size))
    for i in range(2_001, 2_000 + size):
        s.discard(i)
    return s


@pytest.mark.timing
@pytest.mark.parametrize("operation", ["repr", "__reduce__", "set key"])
def test_walking_a_sparse_table_costs_its_former_size(operation: str) -> None:
    """`repr()`, `frozenset.__reduce__()` and hashing a set `x` for `x in fs` walk
    a table that removal left at its former size: a one-element frozenset
    left by `difference()` from 65,536, or a one-element set left from
    200,000, must cost more than 50x the same operation on a compact one."""
    groups = frozenset({frozenset({-1})})
    operations: dict[str, Callable[[Any], Any]] = {
        "repr": repr,
        "__reduce__": lambda fs: fs.__reduce__(),
        "set key": lambda key: key in groups,
    }
    run = operations[operation]
    if operation == "set key":
        sparse: Any = _sparse(200_000)
        compact: Any = {2_000}
    else:
        sparse = frozenset(range(2_000, 2_000 + 65_536)).difference(range(2_000, 2_000 + 65_535))
        compact = frozenset([2_000 + 65_535])
    assert sparse == compact
    assert sys.getsizeof(sparse) > sys.getsizeof(compact) * 1_000, "the table was kept"

    sparse_ns = best_ns(lambda: run(sparse))
    compact_ns = best_ns(lambda: run(compact))

    assert sparse_ns > compact_ns * 50, f"{operation}: {compact_ns:.0f}ns vs {sparse_ns:.0f}ns"


@pytest.mark.parametrize("dunder", sorted(audit.audited_dunders(frozenset)))
def test_the_page_covers_each_dunder_only_through_its_own_mention(dunder: str) -> None:
    assert "builtins.frozenset" in audit.DUNDER_MODULES
    name = f"builtins.frozenset.{dunder}"
    text = PAGE.read_text(encoding="utf-8")
    removed = text.replace(f"`frozenset.{dunder}(", "`removed(")

    assert removed != text, f"frozenset.{dunder}() is not on the frozenset page"
    assert audit.documents_name(text, "builtins", name, dedicated=True)
    assert not audit.documents_name(removed, "builtins", name, dedicated=True)


# docs/builtins/frozenset_func.md


class CountingKey:
    """An element that counts its `__hash__` and `__eq__` calls."""

    hashes = 0
    comparisons = 0

    def __init__(self, value: int, hash_value: int | None = None) -> None:
        self.value = value
        self.hash_value = value if hash_value is None else hash_value

    def __hash__(self) -> int:
        type(self).hashes += 1
        return self.hash_value

    def __eq__(self, other: object) -> bool:
        type(self).comparisons += 1
        return isinstance(other, CountingKey) and self.value == other.value


class SubFrozensetOf(frozenset[Any]):
    pass


class TestBuildingHashesEachItemOnce:
    """`frozenset(iterable)` hashes each item once; a set, frozenset subclass
    or dict argument has its stored hashes reused, so nothing is rehashed."""

    def test_an_iterable_is_hashed_once_per_item(self) -> None:
        distinct = [CountingKey(i) for i in range(100)]
        items = distinct * 10
        CountingKey.hashes = 0
        assert len(frozenset(items)) == 100
        assert CountingKey.hashes == len(items)

    @pytest.mark.parametrize("kind", ["set", "subclass", "dict", "frozendict"])
    def test_stored_hashes_are_reused(self, kind: str) -> None:
        if kind == "frozendict" and FROZENDICT is None:
            pytest.skip("version: frozendict was added in 3.15")
        builders: dict[str, Callable[[list[CountingKey]], Any]] = {
            "set": set,
            "subclass": SubFrozensetOf,
            "dict": dict.fromkeys,
            "frozendict": lambda keys: FROZENDICT(dict.fromkeys(keys)),
        }
        keys = [CountingKey(i) for i in range(1_000)]
        source = builders[kind](keys)
        CountingKey.hashes = 0
        assert len(frozenset(source)) == 1_000
        assert CountingKey.hashes == 0

    def test_collisions_make_building_quadratic(self) -> None:
        def comparisons(k: int) -> int:
            keys = [CountingKey(i, hash_value=7) for i in range(k)]
            CountingKey.comparisons = 0
            assert len(frozenset(keys)) == k
            return CountingKey.comparisons

        at_40, at_80 = comparisons(40), comparisons(80)
        assert at_40 >= 40 * 39 // 2 and at_80 >= 80 * 79 // 2
        assert at_80 > at_40 * 3, "doubling k must roughly quadruple the comparisons"


class TestBuildingSpace:
    """Space is O(u) in the distinct elements, and the iterable is consumed
    item by item rather than copied first."""

    def test_duplicates_take_no_space(self) -> None:
        assert sys.getsizeof(frozenset([2_000] * 1_000)) <= sys.getsizeof(frozenset([2_000]))

    def test_the_iterable_is_not_copied(self) -> None:
        item = object()
        tracemalloc.start()
        try:
            result = frozenset(itertools.repeat(item, 1_000_000))
            _, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        assert result == {item}
        assert peak < 64 * 1024, f"traced peak {peak} bytes"


def best_ns(func: Callable[[], Any], repeats: int = 5, inner: int = 3) -> float:
    best = float("inf")
    for _ in range(repeats):
        start = time.perf_counter_ns()
        for _ in range(inner):
            func()
        best = min(best, (time.perf_counter_ns() - start) / inner)
    return best


@pytest.mark.timing
def test_building_from_a_sparse_dict_costs_its_former_size() -> None:
    sparse = dict.fromkeys(range(200_000))
    for i in range(10, 200_000):
        del sparse[i]
    fresh = dict.fromkeys(range(10))
    sparse_ns = best_ns(lambda: frozenset(sparse))
    fresh_ns = best_ns(lambda: frozenset(fresh))
    assert sparse_ns > fresh_ns * 50, f"{fresh_ns:.0f}ns vs {sparse_ns:.0f}ns"


def _blocks(page: str) -> list[tuple[int, str]]:
    """Every fenced python block on the page, with its 1-based line number."""
    lines = (DOCS / page).read_text(encoding="utf-8").splitlines()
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
    @pytest.mark.parametrize(("page", "expected"), PAGES.items())
    def test_the_page_has_the_expected_blocks(self, page: str, expected: int) -> None:
        assert len(_blocks(page)) == expected

    @pytest.mark.parametrize("page", PAGES)
    def test_every_block_runs(self, page: str, tmp_path: pathlib.Path) -> None:
        failures: list[str] = []
        for line, source in _blocks(page):
            workdir = tmp_path / f"block{line}"
            workdir.mkdir()
            result = _run_block(source, workdir)
            if result.returncode != 0:
                failures.append(f"{page}:{line}\n{result.stderr.strip()}")
        assert not failures, "\n\n".join(failures)

    def test_the_runner_notices_a_broken_assertion(self, tmp_path: pathlib.Path) -> None:
        target = "assert 'unhashable' in str(error)"
        line, source = next((n, s) for n, s in _blocks("frozenset.md") if target in s)
        mutated = source.replace(target, "assert 'hashable' not in str(error)", 1)

        assert mutated != source, f"the mutation matched nothing in frozenset.md:{line}"
        assert _run_block(mutated, tmp_path).returncode != 0
