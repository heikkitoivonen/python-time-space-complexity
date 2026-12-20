"""Tests for docs/builtins/set.md and docs/builtins/set_func.md.

These cover the rows and paragraphs that pin the set page to the official
CPython time-complexity table: the in-place operations, the cost of a non-set
operand, the worst case under hash collisions, and the hash table that removal
does not shrink. Membership and `len()` are timed in
tests/test_builtin_complexity.py.

`intersection_update()` and `&=` are O(min(n, m)) amortized, as in the
official table (v3.15.0:Doc/builtins/time-complexity.rst, intersection update
row, footnotes 1 and 8). Both forms build the intersection, swap it into `s`
and free the old table, which releases each of its n entries
(Objects/setobject.c, `set_intersection_update` and `set_dealloc`). With a set
operand the build walks the smaller side, so a single call is O(min(n, m) + n);
a non-set operand is iterated to the end, or until the result holds n
elements, so a single call is O(m + n). At most min(n, m) of the old entries
are kept and the rest are dropped, so the release is paid for by the
insertions that put the dropped elements in `s`; on a sparse table, the slots
beyond its live entries were paid for by the insertions that filled them
(footnote 7). The timing tests below are finite-size scaling checks on that
argument, not a proof of it. Measured on 3.15.0 (aarch64 Linux) with a
3-element `other` and the elements kept alive elsewhere: one call costs 5% to
8% of building `s` by `add()` at 2,000 / 20,000 / 200,000 / 2,000,000
elements, for `&=` and for the method with a set or a list.

Measurement scope:

* Removal is observed through `sys.getsizeof()`: a set of 200,000 ints keeps
  its size after all but 10 are removed with `remove()`, `discard()` or
  `pop()`.
* The walking operations are timed on that sparse set against a fresh set of
  the same 10 ints: iteration, `copy()`, `set(s)`, `frozenset(s)`, `repr(s)`,
  `s.__reduce__()`, `s | {-1}`, `s - {-1}`, `s ^ {-1}`, `s <= s` and
  `s == twin` must each cost more than 50x (locally thousands). `len()` and
  `in` are held under 5x. `&=` and `intersection_update()` with a 1-element
  `other` must also cost more than 50x, on a sparse set
  whose 10 survivors are its highest ints: freeing the old table stops at its
  last live entry, so survivors in the lowest slots cost far less (32x
  against 1,134x on 3.15.0 with a 3-element `other`). Spread hashes leave the
  last live entry near the end of the table.
* `&=` and `intersection_update()` doing the same mass removal are
  asserted to leave a set under 1/100 of the full size,
  and so is `copy()` of the sparse set. So are `&=` and
  `intersection_update()` on the sparse set with an `other` holding all 10
  survivors, which removes nothing. Insertions, each removed again so the
  set keeps 10 elements, are asserted to rebuild the sparse table smaller
  before 400,000 of them.
* `intersection_update()` and `&=` are timed with a 3-element `other` on
  2,000 and 200,000 elements kept alive elsewhere: 100x the elements must
  cost more than 20x per call. `s & other` on the same sets must stay under
  5x. One call divided by the `add()` loop that built the same set must stay
  under 1/2 at 2,000, 20,000 and 200,000 elements, and grow under 3x across
  them, where a call quadratic in n would grow it 100x. The bound does not
  separate O(n) from O(n log n) per call; source settles that.
  With 100 elements, an `other` of 1,000 and of 1,000,000 elements that
  holds them all must cost under 5x apart, which is the min(n, m).
* `difference_update()` is timed with `other` a set of 1,000 and of
  1,000,000 elements against 100 elements, and `difference_update()` and
  `-=` with 1,000 and 1,000,000 elements against 3 absent ones, each under
  5x, which is the O(min(n, m)).
* A non-set operand is a counting iterator: `intersection()`,
  `intersection_update()`, `difference()`, `difference_update()`,
  `issubset()` and `isdisjoint()` take all 1,000 of its items when none of
  them is in `s`. `difference()` is
  asserted to return a new set with `s` unchanged.
* The operators are asserted to raise `TypeError` for a list operand. The
  eight operator and six comparison methods return `NotImplemented` for a
  list, a `keys()` view and an int, and the view answers `|`, `&`, `-`, `^` and
  `<=` itself. `s |= d.keys()` binds a new set and leaves the original
  unchanged.
* The worst case is a counting `__eq__` on elements that share one hash:
  `a & b` over two disjoint sets of k such elements makes at least k squared
  comparisons for k = 40 and 80, and doubling k more than triples them.
* set.md, `pop()`: on a set whose 10 survivors of 200,000 are its highest
  ints, one call must cost more than 50x a call on a fresh set of the same
  10 (locally thousands). Draining 10,000 / 100,000 / 1,000,000 ints with
  `pop()` must cost under 30x per 10x step, where a scan from the start of
  the table on every call would cost 100x.
* set.md, `clear()` on the same high-survivor sparse set must cost more
  than 50x the fresh set.
* set.md, comparisons and lookups count `__eq__` on equal elements that are
  distinct objects: `==` and `!=` between sets of 100 and 101 compare none;
  `==` between two of 1,000 compares 1,000; `<=`, `<` and `issubset()` from
  10 elements into 1,000 compare 10 each; `issubset()` and `<=` of 1,000
  into 10 compare none; `>=` and `issuperset()` compare the 10 of the right
  operand; `&` between 10 and 1,000 compares 10 in either order.
* set.md, a counting iterator: `issuperset()` takes 1 item when the first is
  missing from `s`, and `isdisjoint()` 1 when the first is in `s`. A set
  subclass counting its `__iter__` is iterated in full (1,000 elements) by
  `isdisjoint()` and not at all by `&` or `intersection()`; so is a
  frozenset subclass by `isdisjoint()`.
* set.md, space of in-place updates: `update()` with 100,000 ints must leave
  a set over 50x the size of one updated with 1,000. With every element of
  `other` already in `s`, `symmetric_difference_update()` with a list of
  100,000 ints traces a peak over 1 MB, the copy of `other`, and with a set
  under 64 KiB.
* set.md, a set as the element to find: `in`, `set.__contains__()`,
  `discard()` and `remove()` with a 100,000-element set key, against a set
  holding no equal element so that only hashing is timed, must cost more
  than 100x a 10-element key. `key in s` and `set.__contains__()` with the
  100,000-element key trace a peak under 4 KiB from 3.14 and over 1.6 MB
  before; run locally on 3.11, 3.13, 3.14 and 3.15.
* set.md, dunders: each dunder named beside an operator is called directly
  and asserted to give the operator's result on set and frozenset operands;
  the forward operators return a new set, neither operand. `__ior__`,
  `__iand__`, `__isub__` and `__ixor__` with a set or frozenset `other`
  return `s` itself holding the operator's result, and for a list, a
  `keys()` view and an int return `NotImplemented` with `s` unchanged. Each
  dunder the audit gates on the page is asserted to be covered by its own
  `set.__x__(` mention and by nothing else.
* set.md, reflected operators: `__ror__`, `__rand__`, `__rsub__` and
  `__rxor__` return `NotImplemented` for a list, an int and a `keys()` view,
  and `[1] | s` raises `TypeError`. With a set and with a frozenset `other`
  each returns a new object of `other`'s type equal to `other op s`, leaving
  both operands unchanged. On a 100,000-element set, refusing an int traces
  under 1/1,000 of its size and costs under x5 for 100x the elements (1,000
  and 100,000 ints from 2,000 up). With a 10-element set `other`, `__rand__`
  and `__rsub__` cost under x5 across the same two sizes, where a cost that
  scanned `s` would grow x100.
* set.md, `iter(s)` costs under x5 for 100x the elements and traces under
  1,000 bytes on 100,000.
* set.md, object protocol: `set.__getattribute__()` returns the bound method
  and raises `AttributeError` for a missing name; it is in `vars(set)`, and
  in the audit's dunders, on 3.11 to 3.13 only, both of which are asserted.
  `repr()` of 1,000 elements, each with a distinct five-character repr,
  calls each one's `__repr__` exactly once and gives exactly `{...}` in
  iteration order, and `str()` and `set.__repr__()` give the same text; a
  set holding an element whose repr shows that set again gives
  `set(...)` in its place. One element with a 10,000,000-character repr
  traces between one and four times the result's length in bytes.
  `__sizeof__()` and `sys.getsizeof()` give the same size for ten short
  strings as for ten 1,000,000-character ones, over 100x that for a
  100,000-element table, and cost under x5 for 100x the elements.
  `__reduce__()` returns `(set, (list,), None)` with a new list each call
  that rebuilds an equal set, a subclass instance's class and `__dict__` as
  state, and traces over 20x the peak on 100x the elements. `set[int]` is a
  `types.GenericAlias` equal to `set.__class_getitem__(int)`.
* set_func.md: elements with a counting `__hash__` are hashed exactly once
  per item from a list of 1,000 holding 100 distinct values, and not at all
  from a set, a frozenset, a subclass instance of either, a dict or (3.15+)
  a frozendict of 1,000 distinct keys. A dict subclass and a `keys()` view
  are asserted to hash all 1,000.
* set_func.md: `set(s)` is asserted to return a new set holding the same
  element objects, for a set and for a frozenset. A set built from 1,000
  equal items is no larger than one built from a single item, and
  `set(itertools.repeat(x, 10**6))` is asserted to trace a peak under
  64 KiB, where a copied list would need about 8 MB. With every hash equal,
  40 and 80 elements must cost at least k(k-1)/2 `__eq__` calls, and
  doubling k must more than triple them.
* set_func.md: `set(d)` of a dict of 200,000 keys with all but 10 deleted
  must cost more than 50x `set()` of a fresh 10-key dict; `set(s)` of the
  sparse set is timed with the walking operations above. Both results are
  asserted under 1/100 of the sparse source's size. Only int and
  counted-object elements were used; element type and hash cost were not
  varied.
* Every fenced Python block on both pages runs in its own subprocess, and a
  mutated assertion in one of them is asserted to fail.

Not settled here:

* The time of `symmetric_difference_update()` and `update()` is not
  measured, with a set or a non-set operand. The O(m) space of `issubset()`
  with a non-set operand and the O(n) space of `difference_update()` are
  read from Objects/setobject.c: `issubset()` builds a set from the operand
  on 3.11 and the intersection on 3.12+, and `difference_update()` builds
  the intersection when `other` is over 8x larger and may rebuild its own
  table. The space rows marked amortized leave out the occasional resize,
  which allocates a table for all of `s`.
* Whether `-=` and `difference_update()` rebuild a sparse table depends on
  how many removed slots it holds; the page makes no claim about it.
* The point at which a sparse set is rebuilt depends on its fill; only that
  insertions eventually rebuild it is asserted.
* set.md's sparse-table and `pop()` measurements use int elements only;
  the counting tests use one element class. Element type and hash cost were
  not varied.
* The `repr()` row's O(w) time follows from Objects/setobject.c
  (`set_repr_impl()` collects the elements into a list, formats its repr
  once and wraps it); the tests count the reprs called and trace the peak of
  one long result, but do not time it.
* The O(n+m) of `__ror__()` and `__rxor__()` with a set `other` is the `|`
  and `^` rows' cost reached with the operands swapped, and is not timed
  separately. The reflected operators were timed with int elements and a
  10-element `other` that `s` wholly contains; a disjoint `other`, and
  `__rsub__` with `other` growing against a small `s`, were not timed.
* The in-place dunders are the in-place rows' operations and are not timed
  by calling them directly: `&=` and `-=` are timed above, and `|=` and `^=`
  share the untimed `update()` and `symmetric_difference_update()`.
* The dunder-mention test establishes that each `set.__x__(` mention is what
  covers the dunder, not that the mention sits in a priced row.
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
from functools import partial
from itertools import pairwise
from typing import Any

import pytest

from scripts import audit_documentation as audit

DOCS = pathlib.Path(__file__).parent.parent / "docs" / "builtins"
PAGE = DOCS / "set.md"
PAGES = {"set.md": 6, "set_func.md": 5}

PEAK = 200_000
KEPT = 10


def best_ns(func: Callable[[], Any], repeats: int = 5, inner: int = 3) -> float:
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


def best_fresh_ns(
    func: Callable[[set[int]], Any], setup: Callable[[], set[int]], repeats: int = 7
) -> float:
    """Fastest of `repeats` calls, in nanoseconds, each on a fresh set that
    `setup` builds outside the timed region."""
    best: float | None = None
    for _ in range(repeats):
        argument = setup()
        start = time.perf_counter_ns()
        func(argument)
        elapsed = time.perf_counter_ns() - start
        best = elapsed if best is None else min(best, elapsed)
    assert best is not None
    return best


def sparse_set(method: str = "discard") -> set[int]:
    """A set that held PEAK ints and now holds KEPT."""
    s = set(range(PEAK))
    if method == "pop":
        while len(s) > KEPT:
            s.pop()
        return s
    remove = getattr(s, method)
    for i in range(KEPT, PEAK):
        remove(i)
    return s


class TestRemovingDoesNotShrinkTheTable:
    @pytest.mark.parametrize("method", ["remove", "discard", "pop"])
    def test_the_table_keeps_its_size(self, method: str) -> None:
        full = sys.getsizeof(set(range(PEAK)))
        s = sparse_set(method)
        assert len(s) == KEPT
        assert sys.getsizeof(s) == full

    @pytest.mark.timing
    @pytest.mark.parametrize(
        "name",
        [
            "iterate",
            "copy",
            "set()",
            "frozenset()",
            "repr",
            "__reduce__",
            "or",
            "sub",
            "xor",
            "le",
            "eq",
        ],
    )
    def test_walking_costs_the_former_size(self, name: str) -> None:
        operations: dict[str, Callable[[set[int]], Any]] = {
            "iterate": list,
            "copy": lambda s: s.copy(),
            "set()": set,
            "frozenset()": frozenset,
            "repr": repr,
            "__reduce__": lambda s: s.__reduce__(),
            "or": lambda s: s | {-1},
            "sub": lambda s: s - {-1},
            "xor": lambda s: s ^ {-1},
            "le": lambda s: s <= s,
            "eq": lambda s: s == set(range(KEPT)),
        }
        op = operations[name]
        sparse, fresh = sparse_set(), set(range(KEPT))
        sparse_ns = best_ns(lambda: op(sparse))
        fresh_ns = best_ns(lambda: op(fresh))
        assert sparse_ns > fresh_ns * 50, f"{name}: {fresh_ns:.0f}ns vs {sparse_ns:.0f}ns"

    @pytest.mark.timing
    @pytest.mark.parametrize("form", ["method", "operator"])
    def test_in_place_intersection_costs_the_former_size(self, form: str) -> None:
        """Freeing the old table walks it up to its last live entry, so the
        survivors are the highest ints, which sit in the highest slots."""
        survivors = range(PEAK - KEPT, PEAK)
        other = {PEAK - 1}

        def sparse() -> set[int]:
            s = set(range(PEAK))
            for i in range(PEAK - KEPT):
                s.discard(i)
            return s

        def apply(s: set[int]) -> None:
            if form == "method":
                s.intersection_update(other)
            else:
                s &= other

        sparse_ns = best_fresh_ns(apply, sparse)
        fresh_ns = best_fresh_ns(apply, lambda: set(survivors))
        assert sparse_ns > fresh_ns * 50, f"{form}: {fresh_ns:.0f}ns vs {sparse_ns:.0f}ns"

    @pytest.mark.timing
    @pytest.mark.parametrize("name", ["len", "in"])
    def test_len_and_membership_are_unaffected(self, name: str) -> None:
        operations: dict[str, Callable[[set[int]], Any]] = {
            "len": len,
            "in": lambda s: (KEPT - 1) in s,
        }
        op = operations[name]
        sparse, fresh = sparse_set(), set(range(KEPT))
        sparse_ns = best_ns(lambda: op(sparse), inner=10_000)
        fresh_ns = best_ns(lambda: op(fresh), inner=10_000)
        assert sparse_ns < fresh_ns * 5, f"{name}: {fresh_ns:.0f}ns vs {sparse_ns:.0f}ns"

    @pytest.mark.parametrize("name", ["iand", "intersection_update"])
    def test_bulk_removal_leaves_a_compact_table(self, name: str) -> None:
        full = sys.getsizeof(set(range(PEAK)))
        s = set(range(PEAK))
        if name == "iand":
            s &= set(range(KEPT))
        else:
            s.intersection_update(range(KEPT))
        assert s == set(range(KEPT))
        assert sys.getsizeof(s) * 100 < full

    @pytest.mark.parametrize("form", ["method", "operator"])
    def test_intersection_update_compacts_without_removing(self, form: str) -> None:
        s = sparse_set()
        sparse_size = sys.getsizeof(s)
        if form == "method":
            s.intersection_update(set(range(KEPT)))
        else:
            s &= set(range(KEPT))
        assert s == set(range(KEPT))
        assert sys.getsizeof(s) * 100 < sparse_size

    def test_copy_is_compact(self) -> None:
        s = sparse_set()
        copied = s.copy()
        assert copied == s
        assert sys.getsizeof(copied) * 100 < sys.getsizeof(s)

    def test_insertions_eventually_rebuild_the_table(self) -> None:
        s = sparse_set()
        full = sys.getsizeof(s)
        for value in range(PEAK, 3 * PEAK):
            s.add(value)
            s.discard(value)
            if sys.getsizeof(s) != full:
                break
        assert len(s) == KEPT
        assert sys.getsizeof(s) * 100 < full, "an insertion must eventually rebuild the table"


class TestInPlaceIntersectionIsAmortizedMinOfTheTwo:
    """The row: O(min(n, m)) amortized, with one call freeing the old table in
    O(n). A single call grows with n even for a tiny `other`, but stays a
    fixed fraction of the insertions that built `s`, and does not grow with
    an `other` larger than `s`."""

    SMALL = 2_000
    LARGE = 200_000

    @pytest.mark.timing
    @pytest.mark.parametrize("form", ["method", "operator"])
    def test_a_small_other_does_not_make_it_cheap(self, form: str) -> None:
        def run(size: int) -> float:
            elements = list(range(size))
            other = {elements[0], elements[1], elements[2]}

            def apply(s: set[int]) -> None:
                if form == "method":
                    s.intersection_update(other)
                else:
                    s &= other

            return best_fresh_ns(apply, lambda: set(elements))

        small_ns, large_ns = run(self.SMALL), run(self.LARGE)
        assert large_ns > small_ns * 20, f"{form}: {small_ns:.0f}ns vs {large_ns:.0f}ns"

    @pytest.mark.timing
    def test_the_new_set_form_stays_flat(self) -> None:
        def run(size: int) -> float:
            s = set(range(size))
            other = {0, 1, 2}
            return best_ns(lambda: s & other, inner=1_000)

        small_ns, large_ns = run(self.SMALL), run(self.LARGE)
        assert large_ns < small_ns * 5, f"{small_ns:.0f}ns vs {large_ns:.0f}ns"

    @pytest.mark.timing
    @pytest.mark.parametrize("form", ["method", "operator"])
    def test_one_call_is_paid_for_by_building_the_set(self, form: str) -> None:
        def quotient(size: int) -> float:
            elements = list(range(self.SMALL, self.SMALL + size))
            other = {elements[0], elements[size // 2], elements[-1]}

            def apply(s: set[int]) -> None:
                if form == "method":
                    s.intersection_update(other)
                else:
                    s &= other

            def build(s: set[int]) -> None:
                for x in elements:
                    s.add(x)

            call_ns = best_fresh_ns(apply, lambda: set(elements))
            # The set to fill comes from setup, so freeing it falls outside the timing.
            build_ns = best_fresh_ns(build, set)
            return call_ns / build_ns

        quotients = [quotient(size) for size in (2_000, 20_000, 200_000)]
        shown = ", ".join(f"{q:.3f}" for q in quotients)
        assert max(quotients) < 0.5, f"{form}: {shown}"
        assert quotients[-1] < quotients[0] * 3, f"{form}: {shown}"

    @pytest.mark.timing
    def test_a_larger_other_costs_no_more(self) -> None:
        elements = list(range(self.SMALL, self.SMALL + 100))

        def run(size: int) -> float:
            other = set(range(self.SMALL, self.SMALL + size))
            return best_fresh_ns(lambda s: s.intersection_update(other), lambda: set(elements))

        small_ns, large_ns = run(1_000), run(1_000_000)
        assert large_ns < small_ns * 5, f"{small_ns:.0f}ns vs {large_ns:.0f}ns"


class TestDifferenceUpdateIsMinOfTheTwo:
    @pytest.mark.timing
    def test_flat_in_a_larger_other(self) -> None:
        def run(size: int) -> float:
            other = set(range(size))
            return best_fresh_ns(lambda s: s.difference_update(other), lambda: set(range(100)))

        small_ns, large_ns = run(1_000), run(1_000_000)
        assert large_ns < small_ns * 5, f"{small_ns:.0f}ns vs {large_ns:.0f}ns"

    @pytest.mark.timing
    @pytest.mark.parametrize("form", ["method", "operator"])
    def test_flat_in_a_larger_set(self, form: str) -> None:
        absent = {-1, -2, -3}

        def run(size: int) -> float:
            s = set(range(size))
            if form == "method":
                return best_ns(lambda: s.difference_update(absent), inner=1_000)

            def isub() -> None:
                target = s
                target -= absent

            return best_ns(isub, inner=1_000)

        small_ns, large_ns = run(1_000), run(1_000_000)
        assert large_ns < small_ns * 5, f"{form}: {small_ns:.0f}ns vs {large_ns:.0f}ns"


class CountingIterator:
    """An iterator over ints that counts how many were taken."""

    def __init__(self, count: int) -> None:
        self._items = iter(range(1_000_000, 1_000_000 + count))
        self.taken = 0

    def __iter__(self) -> Iterator[int]:
        return self

    def __next__(self) -> int:
        item = next(self._items)
        self.taken += 1
        return item


class TestNonSetOperands:
    @pytest.mark.parametrize(
        ("kind", "name"),
        [
            (set, "intersection"),
            (set, "intersection_update"),
            (set, "difference"),
            (set, "difference_update"),
            (set, "issubset"),
            (set, "isdisjoint"),
            (frozenset, "intersection"),
            (frozenset, "difference"),
        ],
    )
    def test_the_whole_iterable_is_taken(self, kind: type, name: str) -> None:
        s = kind(range(100))
        items = CountingIterator(1_000)
        getattr(s, name)(items)
        assert items.taken == 1_000

    def test_difference_returns_a_new_set(self) -> None:
        s = {1, 2, 3}
        result = s.difference([2])
        assert result == {1, 3} and result is not s and s == {1, 2, 3}

    @pytest.mark.parametrize(
        "operation",
        [
            lambda s: s | [1],
            lambda s: s & [1],
            lambda s: s - [1],
            lambda s: s ^ [1],
        ],
    )
    def test_operators_reject_a_list(self, operation: Callable[[set[int]], Any]) -> None:
        with pytest.raises(TypeError):
            operation({1, 2})

    @pytest.mark.parametrize("symbol", ["|=", "&=", "-=", "^="])
    def test_in_place_operators_reject_a_list(self, symbol: str) -> None:
        with pytest.raises(TypeError):
            exec(f"s {symbol} [1]", {"s": {1, 2}})

    @pytest.mark.parametrize(
        "name",
        [
            "__or__",
            "__and__",
            "__sub__",
            "__xor__",
            "__ior__",
            "__iand__",
            "__isub__",
            "__ixor__",
            "__eq__",
            "__ne__",
            "__lt__",
            "__le__",
            "__gt__",
            "__ge__",
        ],
    )
    @pytest.mark.parametrize("other", [[1], {1: "a"}.keys(), 5], ids=["list", "keys view", "int"])
    def test_other_operands_get_not_implemented(self, name: str, other: object) -> None:
        s = {1, 2}
        assert getattr(s, name)(other) is NotImplemented
        assert s == {1, 2}

    def test_a_dict_view_answers_the_operators(self) -> None:
        s = {1, 3}
        keys = {1: "a", 2: "b"}.keys()
        union = s | keys
        assert type(union) is set and union == {1, 2, 3} and union is not s
        assert s & keys == {1} and s - keys == {3} and s ^ keys == {2, 3}
        assert {1} <= keys and not s <= keys
        assert s == {1, 3}

    def test_in_place_union_with_a_dict_view_binds_a_new_set(self) -> None:
        original = {1, 3}
        s = original
        s |= {1: "a", 2: "b"}.keys()
        assert s == {1, 2, 3} and type(s) is set
        assert s is not original and original == {1, 3}


class Colliding:
    """An element whose hash collides with every other instance."""

    comparisons = 0

    def __init__(self, value: int) -> None:
        self.value = value

    def __hash__(self) -> int:
        return 7

    def __eq__(self, other: object) -> bool:
        type(self).comparisons += 1
        return isinstance(other, Colliding) and self.value == other.value


def test_collisions_make_a_whole_set_operation_quadratic() -> None:
    def comparisons(k: int) -> int:
        a = {Colliding(i) for i in range(k)}
        b = {Colliding(-1 - i) for i in range(k)}
        Colliding.comparisons = 0
        assert not a & b
        return Colliding.comparisons

    at_40, at_80 = comparisons(40), comparisons(80)
    assert at_40 >= 40 * 40 and at_80 >= 80 * 80
    assert at_80 > at_40 * 3, "doubling k must roughly quadruple the comparisons"


# ---------------------------------------------------------------------------
# set.md: pop, comparisons, early exits, in-place growth and set-valued keys.
# ---------------------------------------------------------------------------


def high_sparse_set() -> set[int]:
    """A set that held PEAK ints and now holds the KEPT highest, which sit in
    the last slots of the table."""
    s = set(range(PEAK))
    for i in range(PEAK - KEPT):
        s.discard(i)
    return s


class TestPopStartsWhereTheLastStopped:
    """`s.pop()` is O(1) amortized while draining, but one call after other
    removals skips every empty slot in front of the next element."""

    @pytest.mark.timing
    def test_a_pop_after_other_removals_costs_the_former_size(self) -> None:
        sparse_ns = best_fresh_ns(lambda s: s.pop(), high_sparse_set)
        fresh_ns = best_fresh_ns(lambda s: s.pop(), lambda: set(range(PEAK - KEPT, PEAK)))
        assert sparse_ns > fresh_ns * 50, f"{fresh_ns:.0f}ns vs {sparse_ns:.0f}ns"

    @pytest.mark.timing
    def test_draining_with_pop_is_linear(self) -> None:
        def drain(s: set[int]) -> None:
            while s:
                s.pop()

        sizes = (10_000, 100_000, 1_000_000)
        times = [best_fresh_ns(drain, partial(set, range(n)), repeats=3) for n in sizes]
        steps = [later / earlier for earlier, later in pairwise(times)]
        shown = ", ".join(f"x{step:.1f}" for step in steps)
        assert all(step < 30 for step in steps), f"each 10x step must cost under 30x: {shown}"


@pytest.mark.timing
def test_clear_on_a_sparse_table_costs_the_former_size() -> None:
    """`clear()` releases elements up to the last live slot, so the survivors
    are the highest ints."""
    sparse_ns = best_fresh_ns(lambda s: s.clear(), high_sparse_set)
    fresh_ns = best_fresh_ns(lambda s: s.clear(), lambda: set(range(PEAK - KEPT, PEAK)))
    assert sparse_ns > fresh_ns * 50, f"{fresh_ns:.0f}ns vs {sparse_ns:.0f}ns"


class Counted:
    """An element whose equality checks are counted; equal values are distinct objects."""

    comparisons = 0

    def __init__(self, value: int) -> None:
        self.value = value

    def __hash__(self) -> int:
        return hash(self.value)

    def __eq__(self, other: object) -> bool:
        type(self).comparisons += 1
        return isinstance(other, Counted) and self.value == other.value


def counted(n: int) -> set[Counted]:
    return {Counted(i) for i in range(n)}


class TestComparisonsAndLookupsCountElements:
    """Each lookup of an element in the other set compares it once with its
    equal twin, so the comparison count is the number of elements looked up."""

    def test_different_lengths_compare_nothing(self) -> None:
        small, large = counted(100), counted(101)
        Counted.comparisons = 0
        assert small != large and not small == large
        assert Counted.comparisons == 0

    def test_equal_lengths_compare_every_element(self) -> None:
        a, b = counted(1_000), counted(1_000)
        Counted.comparisons = 0
        assert a == b
        assert Counted.comparisons == 1_000

    @pytest.mark.parametrize("name", ["<=", "<", "issubset"])
    def test_subset_looks_up_the_left_operand(self, name: str) -> None:
        operations: dict[str, Callable[[Any, Any], bool]] = {
            "<=": lambda a, b: a <= b,
            "<": lambda a, b: a < b,
            "issubset": lambda a, b: a.issubset(b),
        }
        small, large = counted(10), counted(1_000)
        Counted.comparisons = 0
        assert operations[name](small, large)
        assert Counted.comparisons == 10

    def test_a_shorter_other_is_not_a_superset(self) -> None:
        large, small = counted(1_000), counted(10)
        Counted.comparisons = 0
        assert not large.issubset(small) and not large <= small
        assert Counted.comparisons == 0

    @pytest.mark.parametrize("name", [">=", "issuperset"])
    def test_superset_looks_up_the_right_operand(self, name: str) -> None:
        operations: dict[str, Callable[[Any, Any], bool]] = {
            ">=": lambda a, b: a >= b,
            "issuperset": lambda a, b: a.issuperset(b),
        }
        large, small = counted(1_000), counted(10)
        Counted.comparisons = 0
        assert operations[name](large, small)
        assert Counted.comparisons == 10

    @pytest.mark.parametrize("order", ["small_first", "large_first"])
    def test_intersection_looks_up_the_smaller_set(self, order: str) -> None:
        small, large = counted(10), counted(1_000)
        Counted.comparisons = 0
        result = small & large if order == "small_first" else large & small
        assert len(result) == 10
        assert Counted.comparisons == 10


class TestEarlyExits:
    def test_issuperset_stops_at_the_first_missing_element(self) -> None:
        s = set(range(100))
        items = CountingIterator(1_000)
        assert not s.issuperset(items)
        assert items.taken == 1

    def test_isdisjoint_stops_at_the_first_common_element(self) -> None:
        s = {1_000_000}
        items = CountingIterator(1_000)
        assert not s.isdisjoint(items)
        assert items.taken == 1


class IterationCounted(set[int]):
    """A set subclass that counts the elements its `__iter__` yields."""

    yielded = 0

    def __iter__(self) -> Iterator[int]:
        for item in set.__iter__(self):
            type(self).yielded += 1
            yield item


class FrozenIterationCounted(frozenset[int]):
    """A frozenset subclass that counts the elements its `__iter__` yields."""

    yielded = 0

    def __iter__(self) -> Iterator[int]:
        for item in frozenset.__iter__(self):
            type(self).yielded += 1
            yield item


class TestASetSubclassOperand:
    def test_isdisjoint_iterates_a_subclass(self) -> None:
        other = IterationCounted(range(1_000))
        IterationCounted.yielded = 0
        assert {-1}.isdisjoint(other)
        assert IterationCounted.yielded == 1_000

    def test_isdisjoint_iterates_a_frozenset_subclass(self) -> None:
        other = FrozenIterationCounted(range(1_000))
        FrozenIterationCounted.yielded = 0
        assert {-1}.isdisjoint(other)
        assert FrozenIterationCounted.yielded == 1_000

    def test_intersection_reads_a_subclass_table(self) -> None:
        other = IterationCounted(range(1_000))
        IterationCounted.yielded = 0
        assert not {-1} & other and not {-1}.intersection(other)
        assert IterationCounted.yielded == 0


class TestInPlaceUpdatesGrowTheSet:
    """`update()` and `symmetric_difference_update()` take O(m) space."""

    def test_update_grows_with_the_other_operand(self) -> None:
        def size_after(m: int) -> int:
            s: set[int] = set()
            s.update(range(m))
            return sys.getsizeof(s)

        small, large = size_after(1_000), size_after(100_000)
        assert large > small * 50, f"{small} vs {large} bytes"

    @pytest.mark.parametrize("kind", ["list", "set"])
    def test_a_non_set_operand_is_copied_first(self, kind: str) -> None:
        """Every element of `other` is already in `s`, so `s` only loses
        elements; the peak is the copy of `other`, or nothing for a set."""
        elements = list(range(2_000, 102_000))
        other: list[int] | set[int] = elements if kind == "list" else set(elements)
        s = set(elements)
        tracemalloc.start()
        try:
            s.symmetric_difference_update(other)
            _, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        assert not s
        if kind == "list":
            assert peak > 1_000_000, f"traced peak {peak} bytes"
        else:
            assert peak < 64 * 1024, f"traced peak {peak} bytes"


class TestASetAsTheElementToFind:
    """A set key is hashed as a frozenset: O(k) time for its k elements, and
    O(k) space before 3.14, which copies it into a temporary frozenset."""

    K_SMALL = 10
    K_LARGE = 100_000

    @pytest.mark.timing
    @pytest.mark.parametrize("name", ["in", "__contains__", "discard", "remove"])
    def test_the_key_is_hashed_on_every_call(self, name: str) -> None:
        def run(k: int) -> float:
            key = set(range(2_000, 2_000 + k))
            # No equal element, so the cost is hashing the key, not comparing it.
            s: set[Any] = {frozenset({-1})}

            def call() -> None:
                if name == "in":
                    assert key not in s
                elif name == "__contains__":
                    assert set.__contains__(s, key) is False
                elif name == "discard":
                    s.discard(key)
                else:
                    try:
                        s.remove(key)
                    except KeyError:
                        pass
                    else:
                        raise AssertionError("remove() of an absent key raises")

            return best_ns(call, inner=10)

        small_ns, large_ns = run(self.K_SMALL), run(self.K_LARGE)
        assert large_ns > small_ns * 100, f"{name}: {small_ns:.0f}ns vs {large_ns:.0f}ns"

    @pytest.mark.parametrize("lookup", ["in", "__contains__"])
    def test_the_space_depends_on_the_version(self, lookup: str) -> None:
        key = set(range(2_000, 2_000 + self.K_LARGE))
        s = {frozenset(key)}
        contains: Callable[[], bool] = (
            (lambda: key in s) if lookup == "in" else (lambda: set.__contains__(s, key))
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


# ---------------------------------------------------------------------------
# set.md: the dunder methods.
# ---------------------------------------------------------------------------


def int_set(size: int) -> set[int]:
    """`size` ints from 2,000 up, clear of the small-int cache."""
    return set(range(2_000, 2_000 + size))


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
FORWARD: dict[str, Callable[[Any, Any], Any]] = {
    "__or__": lambda a, b: a | b,
    "__and__": lambda a, b: a & b,
    "__sub__": lambda a, b: a - b,
    "__xor__": lambda a, b: a ^ b,
}
IN_PLACE = {
    "__ior__": "__or__",
    "__iand__": "__and__",
    "__isub__": "__sub__",
    "__ixor__": "__xor__",
}
REFLECTED = {
    "__ror__": "__or__",
    "__rand__": "__and__",
    "__rsub__": "__sub__",
    "__rxor__": "__xor__",
}
COMPARISONS: dict[str, Callable[[Any, Any], bool]] = {
    "__eq__": lambda a, b: a == b,
    "__ne__": lambda a, b: a != b,
    "__le__": lambda a, b: a <= b,
    "__lt__": lambda a, b: a < b,
    "__ge__": lambda a, b: a >= b,
    "__gt__": lambda a, b: a > b,
}


class TestTheOperatorDundersAreTheOperators:
    """Each dunder named beside an operator in the set tables does what the
    operator does, on operands the operator handles without falling back."""

    def test_length_membership_and_iteration(self) -> None:
        s = {2_000, 2_001}

        assert set.__len__(s) == len(s) == 2
        assert set.__contains__(s, 2_000) is (2_000 in s) is True
        assert set.__contains__(s, 5) is (5 in s) is False
        assert list(set.__iter__(s)) == list(s)
        assert sorted(s) == [2_000, 2_001]

    @pytest.mark.parametrize("name", list(FORWARD))
    def test_each_set_operation(self, name: str) -> None:
        s = {1, 2, 3}
        for other in ({3, 4}, frozenset({2, 5}), s):
            result = vars(set)[name](s, other)
            assert type(result) is set and result == FORWARD[name](s, other)
            assert result is not s and result is not other
        assert s == {1, 2, 3}

    @pytest.mark.parametrize("name", list(COMPARISONS))
    def test_each_comparison(self, name: str) -> None:
        s = {1, 2}
        for other in ({1, 2}, frozenset({1, 2, 3}), frozenset({1}), {5, 6}):
            assert vars(set)[name](s, other) is COMPARISONS[name](s, other)

    @pytest.mark.parametrize("name", list(IN_PLACE))
    @pytest.mark.parametrize("kind", [set, frozenset], ids=["set", "frozenset"])
    def test_each_in_place_operation_updates_and_returns_s(self, name: str, kind: Any) -> None:
        s = {1, 2, 3}
        other = kind({3, 4})
        expected = FORWARD[IN_PLACE[name]](s, other)

        result = vars(set)[name](s, other)

        assert result is s and s == expected
        assert other == {3, 4}

    @pytest.mark.parametrize("name", list(IN_PLACE))
    def test_an_in_place_refusal_leaves_s_unchanged(self, name: str) -> None:
        s = {1, 2}
        for other in ([1], {1: 0}.keys(), 5):
            assert vars(set)[name](s, other) is NotImplemented
            assert s == {1, 2}


class TestReflectedOperators:
    """`set.__ror__(other)`, `__rand__`, `__rsub__`, `__rxor__` | O(1), or the cost
    of `other | s`, `other & s`, `other - s`, `other ^ s` when `other` is a set or
    frozenset: they return `NotImplemented` for anything else.

    The refusal is held under 1/1,000 of a 100,000-element set's size in traced
    allocation and under x5 in time for 100x the elements. With a 10-element set
    `other`, `__rand__` (O(min(n,m))) and `__rsub__` (O(m)) are held under x5 for
    sets of 1,000 and 100,000 elements, where a cost that scanned `s` would grow
    x100."""

    @pytest.mark.parametrize("name", list(REFLECTED))
    def test_anything_but_a_set_or_frozenset_is_refused(self, name: str) -> None:
        s = {1, 2}
        for other in ([1], 5, {1: 0}.keys()):
            assert vars(set)[name](s, other) is NotImplemented
        assert s == {1, 2}
        with pytest.raises(TypeError, match="unsupported operand"):
            _ = [1] | s  # type: ignore[operator]

    @pytest.mark.parametrize("name", list(REFLECTED))
    @pytest.mark.parametrize("kind", [set, frozenset], ids=["set", "frozenset"])
    def test_a_set_other_gives_other_op_s(self, name: str, kind: Any) -> None:
        s = {1, 2, 3}
        other = kind({3, 4})
        expected = FORWARD[REFLECTED[name]](other, s)

        result = vars(set)[name](s, other)

        assert type(result) is type(expected) is kind and result == expected
        assert result is not other and result is not s
        assert other == {3, 4} and s == {1, 2, 3}

    @pytest.mark.parametrize("name", list(REFLECTED))
    def test_the_refusal_allocates_far_less_than_the_set(self, name: str) -> None:
        s = int_set(SIZES[1])
        method = vars(set)[name]

        refused = peak_bytes(lambda: method(s, 5))

        assert refused * 1_000 < sys.getsizeof(s), f"refusing peaked at {refused} bytes"

    @pytest.mark.timing
    @pytest.mark.parametrize("name", list(REFLECTED))
    def test_the_refusal_does_not_scale_with_the_set(self, name: str) -> None:
        small, large = (int_set(size) for size in SIZES)
        method = vars(set)[name]

        small_ns = best_ns(lambda: method(small, 5), inner=10_000)
        large_ns = best_ns(lambda: method(large, 5), inner=10_000)

        assert large_ns < small_ns * 5, f"{name}: {small_ns:.0f}ns vs {large_ns:.0f}ns on 100x"

    @pytest.mark.timing
    @pytest.mark.parametrize("name", ["__rand__", "__rsub__"])
    def test_a_small_other_does_not_scale_with_the_set(self, name: str) -> None:
        small, large = (int_set(size) for size in SIZES)
        other = set(range(2_000, 2_010))
        method = vars(set)[name]

        small_ns = best_ns(lambda: method(small, other), inner=1_000)
        large_ns = best_ns(lambda: method(large, other), inner=1_000)

        assert len(method(large, other)) == (10 if name == "__rand__" else 0)
        assert large_ns < small_ns * 5, f"{name}: {small_ns:.0f}ns vs {large_ns:.0f}ns on 100x"


class TestMakingAnIteratorIsConstant:
    """`iter(s)` | O(1) | O(1): it neither walks nor copies the set. 100x the
    elements is held under x5 in time, and the iterator's traced peak under
    1,000 bytes on a 100,000-element set."""

    @pytest.mark.timing
    def test_the_cost_does_not_scale_with_the_set(self) -> None:
        small, large = (int_set(size) for size in SIZES)

        small_ns = best_ns(lambda: iter(small), inner=10_000)
        large_ns = best_ns(lambda: iter(large), inner=10_000)

        assert large_ns < small_ns * 5, f"{small_ns:.0f}ns vs {large_ns:.0f}ns on 100x"

    def test_the_set_is_not_copied(self) -> None:
        s = int_set(SIZES[1])

        peak = peak_bytes(lambda: iter(s))

        assert peak < 1_000, f"making an iterator peaked at {peak} bytes"


class CountedRepr:
    """A hashable object whose repr() calls are counted per instance."""

    def __init__(self, text: str) -> None:
        self.text = text
        self.calls = 0

    def __repr__(self) -> str:
        self.calls += 1
        return self.text


class Holder:
    """A hashable element whose repr() shows the set it refers to."""

    def __init__(self, target: set[Any]) -> None:
        self.target = target

    def __repr__(self) -> str:
        return f"Holder({self.target!r})"


class SubWithState(set[int]):
    pass


class TestObjectProtocol:
    """`s.name` | O(1); `repr(s)`, `str(s)` | O(w) | O(w), w = length of the result,
    plus each element's repr(), with a set reached again shown as `set(...)`;
    `sys.getsizeof(s)`, `__sizeof__()` | O(1), counting the table and not the
    elements; `__reduce__()` | O(n) | O(n), `(type(s), (list(s),), state)`;
    `set[int]` | a `types.GenericAlias`."""

    def test_getattribute_finds_the_bound_method(self) -> None:
        s = {1}

        copy = set.__getattribute__(s, "copy")
        assert copy == s.copy and copy() == s and copy() is not s
        with pytest.raises(AttributeError):
            set.__getattribute__(s, "missing")

    def test_getattribute_is_set_s_own_before_3_14(self) -> None:
        own = sys.version_info < (3, 14)
        assert ("__getattribute__" in vars(set)) == own
        assert ("__getattribute__" in audit.audited_dunders(set)) == own

    def test_repr_formats_every_element_once(self) -> None:
        items = [CountedRepr(f"E{i:04d}") for i in range(1_000)]
        s = set(items)

        text = repr(s)

        assert all(item.calls == 1 for item in items)
        assert text == "{" + ", ".join(item.text for item in s) + "}"
        assert set.__repr__(s) == str(s) == text
        assert repr(set()) == "set()"

    def test_repr_shows_a_set_reached_again_as_set_dots(self) -> None:
        s: set[Any] = {1}
        s.add(Holder(s))

        text = repr(s)

        assert "Holder(set(...))" in text
        assert text in ("{1, Holder(set(...))}", "{Holder(set(...)), 1}")

    def test_repr_allocates_the_length_of_its_result(self) -> None:
        s = {CountedRepr("x" * 10_000_000)}
        width = len(repr(s))

        peak = peak_bytes(lambda: repr(s))

        assert width < peak < 4 * width, f"a {width}-character repr peaked at {peak} bytes"

    def test_the_size_counts_the_table_not_the_elements(self) -> None:
        small = {f"{i}" for i in range(10)}
        large = {f"{i}" + "x" * 999_999 for i in range(10)}

        assert small.__sizeof__() == large.__sizeof__()
        assert sys.getsizeof(small) == sys.getsizeof(large)
        table = int_set(SIZES[1])
        assert table.__sizeof__() > small.__sizeof__() * 100, "the table itself is counted"
        assert sys.getsizeof(table) > sys.getsizeof(small) * 100

    @pytest.mark.timing
    @pytest.mark.parametrize("name", ["sys.getsizeof", "__sizeof__"])
    def test_the_size_does_not_scale_with_the_set(self, name: str) -> None:
        operations: dict[str, Callable[[Any], Any]] = {
            "sys.getsizeof": sys.getsizeof,
            "__sizeof__": lambda s: s.__sizeof__(),
        }
        op = operations[name]
        small, large = (int_set(size) for size in SIZES)

        small_ns = best_ns(lambda: op(small), inner=10_000)
        large_ns = best_ns(lambda: op(large), inner=10_000)

        assert large_ns < small_ns * 5, f"{name}: {small_ns:.0f}ns vs {large_ns:.0f}ns on 100x"

    def test_reduce_returns_a_new_list_of_the_elements(self) -> None:
        s = {2_000, 2_001, 2_002}

        cls, args, state = s.__reduce__()
        again = s.__reduce__()[1][0]

        assert cls is set and state is None
        assert type(args) is tuple and len(args) == 1
        assert type(args[0]) is list and args[0] == list(s)
        assert args[0] is not again
        assert {id(item) for item in args[0]} == {id(item) for item in s}
        rebuilt = cls(*args)
        assert rebuilt == s and rebuilt is not s

    def test_reduce_carries_a_subclass_and_its_state(self) -> None:
        sub = SubWithState({1, 2})
        sub.tag = "kept"  # type: ignore[attr-defined]

        cls, args, state = sub.__reduce__()

        assert cls is SubWithState and sorted(args[0]) == [1, 2]
        assert state == {"tag": "kept"}

    def test_reduce_allocates_the_elements(self) -> None:
        small, large = (int_set(size) for size in SIZES)

        small_peak = peak_bytes(small.__reduce__)
        large_peak = peak_bytes(large.__reduce__)

        assert large_peak > small_peak * 20, f"{small_peak} vs {large_peak} bytes on 100x"

    def test_subscripting_the_class_gives_a_generic_alias(self) -> None:
        alias = set[int]

        assert isinstance(alias, types.GenericAlias)
        assert alias.__origin__ is set and alias.__args__ == (int,)
        assert set.__class_getitem__(int) == alias


@pytest.mark.parametrize("dunder", sorted(audit.audited_dunders(set)))
def test_the_page_covers_each_dunder_only_through_its_own_mention(dunder: str) -> None:
    assert "builtins.set" in audit.DUNDER_MODULES
    name = f"builtins.set.{dunder}"
    text = PAGE.read_text(encoding="utf-8")
    removed = text.replace(f"`set.{dunder}(", "`removed(")

    assert removed != text, f"set.{dunder}() is not on the set page"
    assert audit.documents_name(text, "builtins", name, dedicated=True)
    assert not audit.documents_name(removed, "builtins", name, dedicated=True)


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
        target = "assert sys.getsizeof(s) == full"
        line, source = next((n, s) for n, s in _blocks("set.md") if target in s)
        mutated = source.replace(target, "assert sys.getsizeof(s) < full", 1)

        assert mutated != source, f"the mutation matched nothing in set.md:{line}"
        assert _run_block(mutated, tmp_path).returncode != 0


# ---------------------------------------------------------------------------
# docs/builtins/set_func.md
# ---------------------------------------------------------------------------

FROZENDICT: Any = getattr(builtins, "frozendict", None)


class CountedKey:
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
        return isinstance(other, CountedKey) and self.value == other.value


class SubSet(set[Any]):
    pass


class SubFrozenset(frozenset[Any]):
    pass


class SubDict(dict[Any, Any]):
    pass


class TestSetFuncHashesEachItemOnce:
    """`set(iterable)` hashes each item once; a set, frozenset, subclass of
    either, dict or frozendict has its stored hashes reused, and a dict
    subclass or dict view is an ordinary iterable."""

    def test_an_iterable_is_hashed_once_per_item(self) -> None:
        distinct = [CountedKey(i) for i in range(100)]
        items = distinct * 10
        CountedKey.hashes = 0
        assert len(set(items)) == 100
        assert CountedKey.hashes == len(items)

    @pytest.mark.parametrize(
        "kind", ["set", "frozenset", "set subclass", "frozenset subclass", "dict", "frozendict"]
    )
    def test_stored_hashes_are_reused(self, kind: str) -> None:
        if kind == "frozendict" and FROZENDICT is None:
            pytest.skip("version: frozendict was added in 3.15")
        builders: dict[str, Callable[[list[CountedKey]], Any]] = {
            "set": set,
            "frozenset": frozenset,
            "set subclass": SubSet,
            "frozenset subclass": SubFrozenset,
            "dict": dict.fromkeys,
            "frozendict": lambda keys: FROZENDICT(dict.fromkeys(keys)),
        }
        source = builders[kind]([CountedKey(i) for i in range(1_000)])
        CountedKey.hashes = 0
        assert len(set(source)) == 1_000
        assert CountedKey.hashes == 0

    @pytest.mark.parametrize("kind", ["dict subclass", "keys view"])
    def test_other_iterables_are_hashed_again(self, kind: str) -> None:
        keys = [CountedKey(i) for i in range(1_000)]
        source = SubDict.fromkeys(keys) if kind == "dict subclass" else dict.fromkeys(keys).keys()
        CountedKey.hashes = 0
        assert len(set(source)) == 1_000
        assert CountedKey.hashes == 1_000

    def test_collisions_make_building_quadratic(self) -> None:
        def comparisons(k: int) -> int:
            keys = [CountedKey(i, hash_value=7) for i in range(k)]
            CountedKey.comparisons = 0
            assert len(set(keys)) == k
            return CountedKey.comparisons

        at_40, at_80 = comparisons(40), comparisons(80)
        assert at_40 >= 40 * 39 // 2 and at_80 >= 80 * 79 // 2
        assert at_80 > at_40 * 3, "doubling k must roughly quadruple the comparisons"


class TestSetFuncAlwaysCopies:
    """`set(s)` is a new, shallow copy, even of a set or a frozenset."""

    @pytest.mark.parametrize("kind", [set, frozenset])
    def test_the_result_is_a_new_set_of_the_same_elements(self, kind: type) -> None:
        elements = [(i, i) for i in range(100)]
        source = kind(elements)
        copied = set(source)
        assert copied == source and copied is not source and type(copied) is set
        by_value = {element: element for element in source}
        assert all(element is by_value[element] for element in copied)


class TestSetFuncSpace:
    """Space is O(u) in the distinct elements, and the iterable is consumed
    item by item rather than copied first."""

    def test_duplicates_take_no_space(self) -> None:
        assert sys.getsizeof(set([2_000] * 1_000)) <= sys.getsizeof({2_000})

    def test_the_iterable_is_not_copied(self) -> None:
        item = object()
        tracemalloc.start()
        try:
            result = set(itertools.repeat(item, 1_000_000))
            _, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        assert result == {item}
        assert peak < 64 * 1024, f"traced peak {peak} bytes"


def sparse_dict() -> dict[int, None]:
    """A dict that held PEAK keys and now holds KEPT."""
    d = dict.fromkeys(range(PEAK))
    for i in range(KEPT, PEAK):
        del d[i]
    return d


class TestSetFuncFromASparseSource:
    """A source that had most of its elements removed costs its former size,
    and the set built from it is compact."""

    @pytest.mark.timing
    def test_a_sparse_dict_costs_its_former_size(self) -> None:
        sparse, fresh = sparse_dict(), dict.fromkeys(range(KEPT))
        sparse_ns = best_ns(lambda: set(sparse))
        fresh_ns = best_ns(lambda: set(fresh))
        assert sparse_ns > fresh_ns * 50, f"{fresh_ns:.0f}ns vs {sparse_ns:.0f}ns"

    @pytest.mark.parametrize("kind", ["set", "dict"])
    def test_the_result_is_compact(self, kind: str) -> None:
        source: Any = sparse_set() if kind == "set" else sparse_dict()
        result = set(source)
        assert result == set(range(KEPT))
        assert sys.getsizeof(result) * 100 < sys.getsizeof(source)
