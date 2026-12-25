"""Tests for docs/stdlib/ordereddict.md.

The page prices `collections.OrderedDict` as a `dict` plus a doubly-linked
list: lookups are inherited, the list makes reordering and popping either end
O(1), and every insertion, deletion and iteration maintains or walks it. What
the subclass inherits is settled by identity with the `dict` slot; constant
rows by timing the same operation on mappings of very different size; linear
rows by a tenfold size step; and iteration's lookups by a counting `__hash__`.

Measurement scope:

* `__getitem__`, `get`, `__contains__` and `__len__` are asserted to be the
  `dict` methods themselves, and `__setitem__`, `__delitem__`, `__iter__`
  and `__eq__` to be overridden.
* Every row priced O(1) or O(1) amortized - lookup, inserting a new key,
  deleting and reinserting, `move_to_end()` both ways, `popitem()` from
  both ends, `pop()`, `setdefault()` on a present key, creating a view,
  `iter()`, `reversed()`, `__reduce__()`, `__sizeof__()`, `__lt__()`, and `==` and
  `!=` against a shorter mapping - is timed over 5,000 calls on mappings of
  1,000 and 300,000 string keys; the larger must cost under 10x the smaller,
  against the 300x a linear operation would show. `od |= other` with a two-entry `other` is held to
  the same bound, which shows it does not depend on n.
* Every row priced O(n), O(m) or O(n + m) - construction, `fromkeys()`,
  `update()`, `copy()`, `copy.copy()`, `clear()`, iteration, `reversed()`,
  each view's iteration, `==` and `!=` against an `OrderedDict` and against a
  `dict`, `|` with the `OrderedDict` on either side, and `repr()` - is timed
  at 2,000 and 20,000 string keys. The larger must cost between 3x and 40x
  the smaller: a constant operation predicts 1x, a linear one 10x and a
  quadratic one 100x. `update()` starts from an empty
  `OrderedDict`, so only m grows; for `|`, n and m grow together. `clear()`
  is timed on copies made before the clock starts.
* The amortized insertions: growing a mapping one key at a time from 50,000
  to 100,000 entries, by `od[key] = value`, `|=` and `update()`, allocates
  over 100 KB in between one and four of the calls, each of which allocates
  between 8 and 500 bytes for every entry present; deleting 50,000 keys
  one at a time, no single deletion allocates 100 KB.
* `==` and `!=` between two 100,000-entry mappings allocate under 1 KB, as
  does `__reduce__()` on one. Between equal keys that are distinct objects,
  `==` calls their `__eq__` at least n times for equal lengths and never when
  the lengths differ by one.
* `|` on either side, `copy.copy()` and `repr()` peak between 10x and 160x
  higher at 80,000 entries than at 2,000, against the 40x a linear result
  predicts; so does `repr()` of one entry whose value grows from 50,000 to
  2,000,000 characters, which is the result's length growing at fixed n.
* Iteration calls `__hash__` at least once on every step for `iter()`,
  `reversed()` and each of the three views, counted per `next()` on 1,000 keys with a
  counting `__hash__`; iterating a `dict` with the same keys calls it zero
  times. Iterating 100,000 string keys is asserted to cost over 1.5x a
  `dict`'s, with lookups of one key under 2x.
* Draining from the front: deleting `next(iter(d))` from a `dict` grows
  more than 24x from 5,000 to 40,000 entries, where quadratic predicts 64x
  and linear 8x; `popitem(last=False)` on an `OrderedDict` grows under 24x.
* Starting `iter()` or `reversed()` on 100,000 entries and taking one step
  peaks under 1 KB of traced allocation.
* `sys.getsizeof()` of an `OrderedDict` with 100,000 entries exceeds a
  `dict`'s with the same entries by over 1.5x.
* Behaviour is asserted directly: `popitem()` in both directions and its
  `KeyError` when empty, `dict.popitem(last=False)` raising `TypeError`,
  `move_to_end()` in both directions and its `KeyError`, updating an
  existing key keeping its position, `fromkeys()` sharing one value
  object, `copy()` being shallow, views being live and reversible,
  equality being order-sensitive only between two `OrderedDict` objects,
  `|` placing new keys after the left operand's and returning an
  `OrderedDict` with a `dict` on the left, a `defaultdict` and a bare `dict`
  subclass on the left running their own `|`, `|` refusing a list that `|=`
  accepts, the four orderings returning `NotImplemented`, `repr()` following
  the list's order and calling each key's and value's `__repr__` once,
  `__reduce__()` carrying a live iterator that `copy.copy()` and `pickle`
  exhaust, `copy.copy()` keeping an instance attribute that `copy()` drops,
  `__sizeof__()` ignoring the size of the values and falling with a deletion,
  and adding, removing or moving a key during iteration raising `RuntimeError`
  unless the last entry has been yielded, while assigning to one does not.
* Every fenced Python block on the page runs in its own subprocess and a
  mutated assertion in one of them is asserted to fail.

Not settled here:

* The amortized bounds on insertion, deletion, `move_to_end()`, `popitem()`
  and `pop()` follow from Objects/odictobject.c: the table that maps a key's
  slot to its node is rebuilt, in O(n), on the first node lookup after the
  underlying `dict` resizes or rebuilds its keys, which insertions pay for.
  An insertion made through the `OrderedDict` performs that rebuild itself,
  so the deletions measured here never meet one; a `dict.__setitem__()` call
  on the `OrderedDict`, which skips the list, is not tested.
* `update()` with a large `other` into a populated `OrderedDict`, with or
  without overlapping keys, is not timed; its bound is read from source.
* The `dict` table is not shrunk by deletion, and `==` and `clear()` walk or
  free the table they find. Mappings left sparse by deletion are not timed;
  tests/test_dict_complexity.py does that for `dict`.
* The row for `other | od` is tested with a `dict`, a `defaultdict`, a bare
  `dict` subclass and, on 3.15, a `frozendict` on the left. What another
  subclass's own `|` costs or returns is that class's.
* An operand that is not a `dict` or `frozendict` is answered by its own
  reflected method. `|` with a `collections.UserDict` is asserted to reach it;
  what `==`, `|` or an ordering then costs is that type's.
* `frozendict` operands run on 3.15 and later only.
* Mappings with many instance attributes are not measured for `copy.copy()`.
* Space for `clear()` and the views is read from source, not measured.
* Keys are strings, ints or a counting wrapper around an int throughout;
  expensive `__hash__` or `__eq__` implementations are not varied.

Coverage: `__getitem__`, `__contains__`, `__len__`, `__getattribute__` and
`__class_getitem__` are `dict`'s own and are priced on docs/builtins/dict.md.
The official API inventory names `OrderedDict`, `move_to_end()`
and `popitem()`. The audit reports the nine `dict` methods the class
overrides - `clear`, `copy`, `fromkeys`, `items`, `keys`, `pop`,
`setdefault`, `update`, `values` - as needing classification; each has a row.
"""

from __future__ import annotations

import builtins
import copy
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
from collections import OrderedDict, UserDict, defaultdict
from collections.abc import Callable
from typing import Any

import pytest

PAGE = pathlib.Path(__file__).parent.parent / "docs" / "stdlib" / "ordereddict.md"
EXPECTED_BLOCKS = 6


def best_ns(func: Callable[[], Any], repeats: int = 5) -> float:
    """Fastest of `repeats` runs, in nanoseconds."""
    best: float | None = None
    for _ in range(repeats):
        start = time.perf_counter_ns()
        func()
        elapsed = time.perf_counter_ns() - start
        best = elapsed if best is None else min(best, elapsed)
    assert best is not None
    return best


def peak_bytes(func: Callable[[], Any]) -> int:
    """Peak traced allocation while func runs, after a warm-up, with gc paused."""
    func()
    gc.collect()
    enabled = gc.isenabled()
    gc.disable()
    tracemalloc.start()
    try:
        func()
        return tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
        if enabled:
            gc.enable()


def ordered(size: int) -> OrderedDict[str, int]:
    return OrderedDict((f"k{index}", index) for index in range(size))


class CountingKey:
    """An int key that counts calls to its `__hash__` and `__eq__`."""

    hashes = 0
    comparisons = 0

    def __init__(self, value: int) -> None:
        self.value = value

    def __hash__(self) -> int:
        CountingKey.hashes += 1
        return hash(self.value)

    def __eq__(self, other: object) -> bool:
        CountingKey.comparisons += 1
        return isinstance(other, CountingKey) and other.value == self.value


class TestLookupsAreInherited:
    """`od[key]`, `od.get(key)`, `key in od`, `len(od)` | inherited from `dict`."""

    @pytest.mark.parametrize("name", ["__getitem__", "get", "__contains__", "__len__"])
    def test_lookup_is_the_dict_method(self, name: str) -> None:
        assert getattr(OrderedDict, name) is getattr(dict, name)

    @pytest.mark.parametrize("name", ["__setitem__", "__delitem__", "__iter__", "__eq__"])
    def test_list_maintaining_methods_are_overridden(self, name: str) -> None:
        assert getattr(OrderedDict, name) is not getattr(dict, name)


SMALL, LARGE = 1_000, 300_000


def _churn_delete(od: OrderedDict[str, int]) -> None:
    del od["k0"]
    od["k0"] = 0


def _churn_new_key(od: OrderedDict[str, int]) -> None:
    od["new"] = 0
    del od["new"]


def _churn_pop(od: OrderedDict[str, int]) -> None:
    od["k0"] = od.pop("k0")


def _refused_ordering(od: Any) -> Any:
    return od.__lt__(od)


SHORT = ordered(SMALL - 1)

CONSTANT_ROWS: dict[str, Callable[[OrderedDict[str, int]], Any]] = {
    "lookup": lambda od: od["k0"],
    "new key": _churn_new_key,
    "delete and reinsert": _churn_delete,
    "move_to_end()": lambda od: od.move_to_end(next(iter(od))),
    "move_to_end(last=False)": lambda od: od.move_to_end(next(reversed(od)), last=False),
    "popitem()": lambda od: od.__setitem__(*od.popitem()),
    "popitem(last=False)": lambda od: od.__setitem__(*od.popitem(last=False)),
    "pop()": _churn_pop,
    "setdefault()": lambda od: od.setdefault("k0", 1),
    "keys()": lambda od: od.keys(),
    "values()": lambda od: od.values(),
    "items()": lambda od: od.items(),
    "|= two entries": lambda od: od.__ior__({"k0": 0, "k1": 1}),
    "iter()": lambda od: iter(od),
    "reversed()": lambda od: reversed(od),
    "__reduce__()": lambda od: od.__reduce__(),
    "__sizeof__()": lambda od: od.__sizeof__(),
    "__lt__()": _refused_ordering,
    "== a shorter mapping": lambda od: od == SHORT,
    "!= a shorter mapping": lambda od: od != SHORT,
}


class TestConstantTimeRows:
    """Every row the table prices O(1) or O(1) amortized, at 1k and 300k entries."""

    @pytest.mark.timing
    @pytest.mark.parametrize("label", list(CONSTANT_ROWS))
    def test_cost_does_not_follow_the_mapping_size(self, label: str) -> None:
        action = CONSTANT_ROWS[label]
        small, large = ordered(SMALL), ordered(LARGE)
        small_ns = best_ns(lambda: [action(small) for _ in range(5_000)])
        large_ns = best_ns(lambda: [action(large) for _ in range(5_000)])

        # 300x the entries; a linear operation would cost 300x as much.
        assert large_ns < small_ns * 10, (
            f"{label} should not scale with the mapping: {small_ns:.0f}ns vs {large_ns:.0f}ns"
        )


def _linear_rows(size: int) -> dict[str, Callable[[], Any]]:
    pairs = [(f"k{index}", index) for index in range(size)]
    other = [(f"o{index}", index) for index in range(size)]
    od = OrderedDict(pairs)
    twin = OrderedDict(pairs)
    plain = dict(pairs)
    keys = [key for key, _ in pairs]
    plain_other = dict(other)

    pool = [od.copy() for _ in range(7)]  # one per timed repeat below

    def clear() -> None:
        pool.pop().clear()

    return {
        "construction": lambda: OrderedDict(pairs),
        "fromkeys()": lambda: OrderedDict.fromkeys(keys),
        "update()": lambda: OrderedDict().update(other),
        "copy()": od.copy,
        "copy.copy()": lambda: copy.copy(od),
        "clear()": clear,
        "iteration": lambda: list(od),
        "reversed()": lambda: list(reversed(od)),
        "keys()": lambda: list(od.keys()),
        "values()": lambda: list(od.values()),
        "items()": lambda: list(od.items()),
        "== OrderedDict": lambda: od == twin,
        "== dict": lambda: od == plain,
        "!= OrderedDict": lambda: od != twin,
        "!= dict": lambda: od != plain,
        "|": lambda: od | plain_other,
        "| from the right": lambda: plain_other | od,
        "repr()": lambda: repr(od),
    }


class TestLinearRows:
    """Every row the table prices O(n), O(m) or O(n + m), at 2k and 20k entries."""

    @pytest.mark.timing
    @pytest.mark.parametrize("label", list(_linear_rows(1)))
    def test_tenfold_entries_cost_about_tenfold(self, label: str) -> None:
        small_ns = best_ns(_linear_rows(2_000)[label], repeats=7)
        large_ns = best_ns(_linear_rows(20_000)[label], repeats=7)
        ratio = large_ns / small_ns

        # Constant predicts 1x, linear 10x, quadratic 100x.
        assert 3 < ratio < 40, f"{label}: 10x the entries cost {ratio:.1f}x"


class TestIterationLooksEachKeyUp:
    """Iteration "looks each key up again", so `__hash__` runs on every step."""

    SIZE = 1_000

    @pytest.mark.parametrize(
        "walk",
        [
            pytest.param(lambda od: od, id="iter"),
            pytest.param(lambda od: reversed(od), id="reversed"),
            pytest.param(lambda od: od.keys(), id="keys"),
            pytest.param(lambda od: od.values(), id="values"),
            pytest.param(lambda od: od.items(), id="items"),
        ],
    )
    def test_each_step_hashes_its_key(self, walk: Callable[[Any], Any]) -> None:
        od = OrderedDict.fromkeys(CountingKey(index) for index in range(self.SIZE))
        steps = iter(walk(od))
        for _ in range(self.SIZE):
            CountingKey.hashes = 0
            next(steps)
            assert CountingKey.hashes >= 1

    def test_iterating_a_dict_hashes_nothing(self) -> None:
        plain = dict.fromkeys(CountingKey(index) for index in range(self.SIZE))
        CountingKey.hashes = 0

        list(plain)
        list(plain.items())

        assert CountingKey.hashes == 0

    @pytest.mark.timing
    def test_iteration_is_slower_than_a_dict(self) -> None:
        pairs = [(f"k{index}", index) for index in range(100_000)]
        plain, od = dict(pairs), OrderedDict(pairs)

        plain_ns = best_ns(lambda: list(plain))
        ordered_ns = best_ns(lambda: list(od))

        assert ordered_ns > plain_ns * 1.5, f"dict {plain_ns:.0f}ns OrderedDict {ordered_ns:.0f}ns"

    @pytest.mark.timing
    def test_lookups_cost_about_the_same_as_a_dict(self) -> None:
        pairs = [(f"k{index}", index) for index in range(100_000)]
        plain, od = dict(pairs), OrderedDict(pairs)

        plain_ns = best_ns(lambda: [plain["k500"] for _ in range(10_000)])
        ordered_ns = best_ns(lambda: [od["k500"] for _ in range(10_000)])

        assert ordered_ns < plain_ns * 2, f"dict {plain_ns:.0f}ns OrderedDict {ordered_ns:.0f}ns"


class TestDrainingFromTheFront:
    """`dict` front pops drain in O(n²); `popitem(last=False)` in O(n).

    An 8x size step: quadratic predicts 64x, linear 8x. The threshold sits
    between them.
    """

    @staticmethod
    def _drain_dict(size: int) -> float:
        def setup_and_drain() -> None:
            plain = dict.fromkeys(range(size))
            for _ in range(size):
                del plain[next(iter(plain))]

        return best_ns(setup_and_drain, repeats=3)

    @staticmethod
    def _drain_ordered(size: int) -> float:
        def setup_and_drain() -> None:
            od = OrderedDict.fromkeys(range(size))
            for _ in range(size):
                od.popitem(last=False)

        return best_ns(setup_and_drain, repeats=3)

    @pytest.mark.timing
    def test_a_dict_drains_quadratically(self) -> None:
        ratio = self._drain_dict(40_000) / self._drain_dict(5_000)
        assert ratio > 24, f"8x the entries cost {ratio:.1f}x"

    @pytest.mark.timing
    def test_an_ordered_dict_drains_linearly(self) -> None:
        ratio = self._drain_ordered(40_000) / self._drain_ordered(5_000)
        assert ratio < 24, f"8x the entries cost {ratio:.1f}x"


class TestIterationCopiesNothing:
    """Iterating and `reversed(od)` | O(1) space: the list is walked in place."""

    @pytest.mark.parametrize("start", [iter, reversed], ids=["iter", "reversed"])
    def test_one_step_allocates_almost_nothing(self, start: Callable[[Any], Any]) -> None:
        od = ordered(100_000)

        def one_step() -> None:
            next(start(od))

        one_step()
        tracemalloc.start()
        try:
            one_step()
            peak = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()

        assert peak < 1_000, f"one step over 100,000 entries peaked at {peak} bytes"


class TestMemory:
    """An `OrderedDict` is larger than a `dict`: "every node costs memory"."""

    def test_an_ordered_dict_is_larger_than_the_same_dict(self) -> None:
        pairs = [(f"k{index}", index) for index in range(100_000)]
        plain, od = dict(pairs), OrderedDict(pairs)
        ratio = sys.getsizeof(od) / sys.getsizeof(plain)

        assert ratio > 1.5, f"dict {sys.getsizeof(plain):,} OrderedDict {sys.getsizeof(od):,}"

    def test_sizeof_ignores_what_the_values_refer_to(self) -> None:
        small = OrderedDict((index, None) for index in range(100))
        large = OrderedDict((index, bytes(10_000)) for index in range(100))

        assert small.__sizeof__() == large.__sizeof__()

    def test_sizeof_counts_the_linked_nodes(self) -> None:
        od = ordered(100)
        before = od.__sizeof__()
        del od["k0"]

        assert od.__sizeof__() < before, "the tables stay as they are, one node goes"


GROWTHS: dict[str, Callable[[OrderedDict[str, int], str], Any]] = {
    "od[key] = value": lambda od, key: od.__setitem__(key, 0),
    "|=": lambda od, key: od.__ior__({key: 0}),
    "update()": lambda od, key: od.update({key: 0}),
}


class TestInsertionIsAmortized:
    """`od[key] = value`, `|=` and `update()` | amortized: a growing call rebuilds.

    The tables grow geometrically, so doubling the mapping meets a rebuild at
    least once and only a few times; a rebuild allocates at least one pointer
    per entry. Deletion never grows them.
    """

    SIZE = 50_000

    @staticmethod
    def _large_allocations(
        od: OrderedDict[str, int], action: Callable[[OrderedDict[str, int], str], Any]
    ) -> list[tuple[int, int]]:
        """(entries, bytes) for every call allocating over 100 KB, one call per key."""
        keys = [f"k{index}" for index in range(50_000, 100_000)]
        found: list[tuple[int, int]] = []
        gc.collect()
        enabled = gc.isenabled()
        gc.disable()
        tracemalloc.start()
        try:
            for key in keys:
                before = tracemalloc.get_traced_memory()[0]
                tracemalloc.reset_peak()
                action(od, key)
                peak = tracemalloc.get_traced_memory()[1] - before
                if peak > 100_000:
                    found.append((len(od), peak))
        finally:
            tracemalloc.stop()
            if enabled:
                gc.enable()
        return found

    @pytest.mark.parametrize("label", list(GROWTHS))
    def test_few_insertions_rebuild_and_each_rebuild_is_linear(self, label: str) -> None:
        od = ordered(self.SIZE)
        rebuilds = self._large_allocations(od, GROWTHS[label])

        assert len(od) == 2 * self.SIZE
        assert 1 <= len(rebuilds) <= 4, rebuilds
        assert all(8 < peak / entries < 500 for entries, peak in rebuilds), rebuilds

    def test_no_deletion_rebuilds(self) -> None:
        od = ordered(2 * self.SIZE)

        assert self._large_allocations(od, lambda od, key: od.__delitem__(key)) == []
        assert len(od) == self.SIZE


class TestSpace:
    """Rows whose space is the result's size, and rows that allocate nothing."""

    @pytest.mark.parametrize("compare", [operator.eq, operator.ne], ids=["==", "!="])
    @pytest.mark.parametrize("kind", [OrderedDict, dict])
    def test_equality_allocates_almost_nothing(
        self, compare: Callable[[Any, Any], bool], kind: Callable[[Any], Any]
    ) -> None:
        od = ordered(100_000)
        other = kind(od)

        assert compare(od, other) is (compare is operator.eq)
        assert peak_bytes(lambda: compare(od, other)) < 1_000

    def test_reduce_allocates_almost_nothing(self) -> None:
        assert peak_bytes(ordered(100_000).__reduce__) < 1_000

    @pytest.mark.parametrize(
        "build",
        [
            pytest.param(lambda od, other: od | other, id="or"),
            pytest.param(lambda od, other: other | od, id="ror"),
            pytest.param(lambda od, other: copy.copy(od), id="copy.copy"),
            pytest.param(lambda od, other: repr(od), id="repr"),
        ],
    )
    def test_forty_times_the_entries_allocate_about_forty_times_as_much(
        self, build: Callable[[Any, Any], Any]
    ) -> None:
        peaks = []
        for size in (2_000, 80_000):
            od = ordered(size)
            other = {f"o{index}": index for index in range(size)}
            peaks.append(peak_bytes(lambda od=od, other=other: build(od, other)))

        ratio = peaks[1] / peaks[0]
        assert 10 < ratio < 160, f"40x the entries allocated {ratio:.1f}x: {peaks}"

    def test_repr_follows_the_length_of_the_result(self) -> None:
        peaks = []
        for length in (50_000, 2_000_000):
            od = OrderedDict(k="x" * length)
            peaks.append(peak_bytes(lambda od=od: repr(od)))

        ratio = peaks[1] / peaks[0]
        assert 10 < ratio < 160, f"40x the characters allocated {ratio:.1f}x: {peaks}"


class CountingRepr:
    """A key or value that counts calls to its `__repr__`."""

    def __init__(self) -> None:
        self.calls = 0

    def __repr__(self) -> str:
        self.calls += 1
        return "<item>"


class TestRepr:
    """`repr(od)` | the entries in list order, one `repr()` per key and value."""

    def test_repr_follows_the_linked_list(self) -> None:
        od = OrderedDict(first=1, second=2)
        od.move_to_end("first")

        text = repr(od)

        assert text.startswith("OrderedDict(")
        assert text.index("second") < text.index("first")
        assert str(od) == text

    def test_each_key_and_value_is_rendered_once(self) -> None:
        items = [(CountingRepr(), CountingRepr()) for _ in range(100)]

        repr(OrderedDict(items))

        assert [(key.calls, value.calls) for key, value in items] == [(1, 1)] * 100


REDUCED: list[Any] = []


class RecordsItsReduction(OrderedDict):  # type: ignore[type-arg]
    """Keeps the items iterator that `copy.copy()` or `pickle` was handed."""

    def __reduce__(self) -> Any:
        reduction = super().__reduce__()
        REDUCED.append(reduction[4])
        return reduction


class TestReduce:
    """`OrderedDict.__reduce__()` | a live iterator, which its callers consume."""

    def test_the_items_are_not_walked(self) -> None:
        od = OrderedDict.fromkeys(CountingKey(index) for index in range(1_000))
        CountingKey.hashes = 0

        items = od.__reduce__()[4]  # type: ignore[index]

        assert CountingKey.hashes == 0
        assert len(list(items)) == 1_000

    def test_the_iterator_is_over_the_mapping_itself(self) -> None:
        od = OrderedDict(a=1, b=2)
        items: Any = od.__reduce__()[4]  # type: ignore[index]
        od["c"] = 3

        with pytest.raises(RuntimeError):
            next(items)

    @pytest.mark.parametrize("consume", [copy.copy, pickle.dumps], ids=["copy.copy", "pickle"])
    def test_callers_exhaust_the_iterator(self, consume: Callable[[Any], Any]) -> None:
        REDUCED.clear()

        consume(RecordsItsReduction(a=1, b=2))

        assert len(REDUCED) == 1
        assert next(REDUCED[0], "exhausted") == "exhausted"

    def test_both_copies_keep_order(self) -> None:
        od = OrderedDict([("b", [1]), ("a", [2])])
        copied = copy.copy(od)
        loaded = pickle.loads(pickle.dumps(od))

        assert type(copied) is OrderedDict and list(copied) == ["b", "a"]
        assert copied["b"] is od["b"], "copy.copy() is shallow"
        assert loaded == od and loaded["b"] is not od["b"]


class TestReorderingAndPopping:
    """`move_to_end()` and `popitem()` in both directions, and their errors."""

    def test_popitem_takes_either_end(self) -> None:
        od = OrderedDict([("a", 1), ("b", 2), ("c", 3)])
        assert od.popitem() == ("c", 3)
        assert od.popitem(last=False) == ("a", 1)

    def test_popitem_on_an_empty_mapping_raises_key_error(self) -> None:
        with pytest.raises(KeyError):
            OrderedDict().popitem()

    def test_a_plain_dict_cannot_pop_the_first(self) -> None:
        with pytest.raises(TypeError):
            {"a": 1}.popitem(last=False)  # type: ignore[call-arg]

    def test_move_to_end_works_both_ways(self) -> None:
        od = OrderedDict([("a", 1), ("b", 2), ("c", 3)])
        od.move_to_end("a")
        assert list(od) == ["b", "c", "a"]
        od.move_to_end("a", last=False)
        assert list(od) == ["a", "b", "c"]

    def test_move_to_end_raises_for_a_missing_key(self) -> None:
        with pytest.raises(KeyError):
            OrderedDict(a=1).move_to_end("missing")

    def test_pop_and_delete_raise_for_a_missing_key(self) -> None:
        od = OrderedDict(a=1)
        with pytest.raises(KeyError):
            od.pop("missing")
        with pytest.raises(KeyError):
            del od["missing"]
        assert od.pop("missing", None) is None


class TestInsertionOrder:
    """Where new keys go, and that updating a present key does not move it."""

    def test_updating_a_present_key_keeps_its_position(self) -> None:
        od = OrderedDict(a=1, b=2)
        od["a"] = 9
        od.update([("c", 3), ("b", 8)])
        assert list(od.items()) == [("a", 9), ("b", 8), ("c", 3)]

    def test_setdefault_appends_only_a_missing_key(self) -> None:
        od = OrderedDict(a=1, b=2)
        assert od.setdefault("a", 7) == 1
        assert od.setdefault("c", 3) == 3
        assert list(od) == ["a", "b", "c"]

    def test_union_puts_new_keys_after_its_own(self) -> None:
        od = OrderedDict(a=1, b=2)
        merged = od | {"c": 3, "a": 9}
        assert type(merged) is OrderedDict
        assert list(merged.items()) == [("a", 9), ("b", 2), ("c", 3)]
        assert list(od.items()) == [("a", 1), ("b", 2)]

    def test_union_with_a_dict_on_the_left_is_an_ordered_dict(self) -> None:
        merged = {"z": 0, "b": 9} | OrderedDict(a=1, b=2)
        assert type(merged) is OrderedDict
        assert list(merged.items()) == [("z", 0), ("b", 2), ("a", 1)]

    def test_another_dict_subclass_on_the_left_runs_its_own_union(self) -> None:
        class Plain(dict):  # type: ignore[type-arg]
            pass

        class Refuses(dict):  # type: ignore[type-arg]
            calls = 0

            def __or__(self, other: object) -> Any:
                Refuses.calls += 1
                return NotImplemented

        od = OrderedDict(a=1)
        assert type(defaultdict(int, z=0) | od) is defaultdict
        assert type(Plain(z=0) | od) is dict
        assert type(Refuses(z=0) | od) is OrderedDict and Refuses.calls == 1

    @pytest.mark.skipif(sys.version_info < (3, 15), reason="version: frozendict is new in 3.15")
    def test_a_frozendict_is_accepted_on_either_side(self) -> None:
        frozen = vars(builtins)["frozendict"](z=0)
        od = OrderedDict(a=1)

        assert type(od | frozen) is OrderedDict and list(od | frozen) == ["a", "z"]
        assert type(od.__ror__(frozen)) is OrderedDict
        assert type(frozen | od) is type(frozen)

    def test_union_needs_a_dict_where_in_place_union_does_not(self) -> None:
        od: Any = OrderedDict(a=1)
        pairs: Any = [("b", 2)]
        with pytest.raises(TypeError):
            operator.or_(od, pairs)
        with pytest.raises(TypeError):
            operator.or_(pairs, od)

        other: Any = UserDict(b=2)
        assert type(od | other) is UserDict, "left to UserDict.__ror__()"

        before = od
        od |= pairs
        assert od is before and list(od.items()) == [("a", 1), ("b", 2)]

    def test_in_place_union_is_update(self) -> None:
        first, second = OrderedDict(a=1, b=2), OrderedDict(a=1, b=2)
        first |= {"c": 3, "a": 9}
        second.update({"c": 3, "a": 9})
        assert list(first.items()) == list(second.items())

    def test_fromkeys_shares_one_value_object(self) -> None:
        shared: list[int] = []
        od = OrderedDict.fromkeys("xyz", shared)
        assert all(value is shared for value in od.values())

    def test_copy_is_shallow_and_keeps_order(self) -> None:
        od = OrderedDict([("b", [1]), ("a", [2])])
        copied = od.copy()
        assert copied is not od and list(copied) == ["b", "a"]
        assert copied["b"] is od["b"]

    def test_only_copy_copy_carries_instance_attributes(self) -> None:
        od: Any = OrderedDict(a=1)
        od.label = "kept"

        assert copy.copy(od).label == "kept"
        assert not hasattr(od.copy(), "label")

    def test_views_are_live_and_reversible(self) -> None:
        od = OrderedDict(a=1)
        keys, items = od.keys(), od.items()
        od["b"] = 2
        assert list(keys) == ["a", "b"]
        assert list(reversed(items)) == [("b", 2), ("a", 1)]
        assert list(reversed(od.values())) == [2, 1]


class TestMutationDuringIteration:
    """Adding, removing or moving a key raises; assigning to one does not."""

    @pytest.mark.parametrize(
        "mutate",
        [
            pytest.param(lambda od: od.__setitem__("new", 0), id="add"),
            pytest.param(lambda od: od.__delitem__("c"), id="remove"),
            pytest.param(lambda od: od.move_to_end("a"), id="move"),
        ],
    )
    def test_structural_changes_raise(self, mutate: Callable[[Any], Any]) -> None:
        od = OrderedDict(a=1, b=2, c=3)
        with pytest.raises(RuntimeError):
            for _ in od:
                mutate(od)

    def test_a_change_after_the_last_entry_goes_unnoticed(self) -> None:
        od = OrderedDict(a=1, b=2)
        for key in od:
            if key == "b":
                del od["a"]
        assert list(od) == ["b"]

    def test_assigning_to_a_present_key_does_not(self) -> None:
        od = OrderedDict(a=1, b=2, c=3)
        for key in od:
            od[key] *= 10
        assert list(od.values()) == [10, 20, 30]


class TestEqualityIsOrderSensitiveOnlyBetweenOrderedDicts:
    """`od == other` | order-sensitive against an `OrderedDict`, not a `dict`."""

    def test_two_ordered_dicts_compare_by_order(self) -> None:
        first = OrderedDict([("x", 1), ("y", 2)])
        reordered = OrderedDict([("y", 2), ("x", 1)])
        assert first != reordered
        assert not first == reordered

    def test_against_a_plain_dict_order_is_ignored(self) -> None:
        assert OrderedDict([("x", 1), ("y", 2)]) == {"y": 2, "x": 1}

    def test_a_dict_on_the_left_ignores_order_too(self) -> None:
        plain: Any = {"y": 2, "x": 1}
        od = OrderedDict([("x", 1), ("y", 2)])
        assert plain == od
        assert not plain != od

    def test_different_lengths_compare_no_entry(self) -> None:
        def build(size: int) -> OrderedDict[CountingKey, None]:
            return OrderedDict.fromkeys(CountingKey(index) for index in range(size))

        first, same, longer = build(1_000), build(1_000), build(1_001)

        CountingKey.comparisons = 0
        assert first == same
        assert CountingKey.comparisons >= 1_000

        CountingKey.comparisons = 0
        assert first != longer
        assert not first == longer
        assert not first == dict(longer)
        assert CountingKey.comparisons == 0

    def test_so_equality_is_not_transitive(self) -> None:
        first = OrderedDict([("x", 1), ("y", 2)])
        plain = {"y": 2, "x": 1}
        reordered = OrderedDict([("y", 2), ("x", 1)])

        assert first == plain
        assert plain == reordered
        assert first != reordered


class TestOrderingsAreRefused:
    """`od < other` and the other orderings | return `NotImplemented`."""

    @pytest.mark.parametrize("name", ["__lt__", "__le__", "__gt__", "__ge__"])
    def test_an_ordering_is_not_implemented(self, name: str) -> None:
        od = OrderedDict(a=1)
        for other in (OrderedDict(a=2), {"a": 2}):
            assert getattr(od, name)(other) is NotImplemented
            with pytest.raises(TypeError):
                getattr(operator, name)(od, other)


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
        target = "assert list(cache.entries) == ['a', 'c']"
        line, source = next((n, s) for n, s in _blocks() if target in s)
        mutated = source.replace(target, "assert list(cache.entries) == ['b', 'c']", 1)

        assert mutated != source, f"the mutation matched nothing in {PAGE.name}:{line}"
        assert _run_block(mutated, tmp_path).returncode != 0
