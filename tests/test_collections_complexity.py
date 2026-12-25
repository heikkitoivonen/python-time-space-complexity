"""Tests for docs/stdlib/collections.md.

The page prices `ChainMap` in the maps it searches and the wrappers in the
calls they forward: a read walks the chain until a map has the key, a write
touches `maps[0]` alone, `len()` and iteration visit every entry, and each
`User*` wrapper hands the operation to its `data` or, where it defines
nothing, to a `collections.abc` mixin that calls the wrapper's own hooks once
per item. Call counts on recording maps and subclasses, identity checks and
traced allocation settle nearly every row; a stopwatch is used only for the
growth classes without a counter: the quadratic `UserDict.clear()` before
3.15, its deleted-slot term from 3.15, and the constant `UserString.isascii()`.

Measurement scope:

* `ChainMap(*maps)` holds the maps it is given: `maps[0]` is the same object
  that was passed, and building a chain over two 100,000-entry dicts peaks
  under 5 KB. `cm[key]`, `key in cm` and `cm.get()` are counted on a chain of
  five recording dicts with one key each: a key in map i costs i
  `__getitem__` or `__contains__` calls, a miss costs five and raises
  `KeyError`, and `get()` on a hit costs i of each. `bool()` is counted at one
  `__len__` call when the first map is non-empty and five when every map is
  empty. Writes are asserted on which map changed: `cm[key] = v`, `pop()`,
  `popitem()`, `clear()`, `update()` and `|=` reach `maps[0]` and leave the
  rest equal to what they held, `del` of a key held only by a later map raises
  `KeyError`, and `setdefault()` returns a later map's value without writing.
* `len(cm)` and `iter(cm)` iterate each of five recording maps exactly once,
  and their peak allocation over a chain of 200,000 entries is more than 20x
  the peak over 2,000. Iteration order is asserted on a two-map chain with a
  shared key. `dict(cm)`, `list(cm.items())` and `list(cm.values())` on the
  five-map chain each cost 5 + 4 + 3 + 2 + 1 `__getitem__` calls, one search
  per key. `cm == dict` over 100,000 entries peaks above 1 MB, against
  under 5 KB for the same two dicts compared directly; on the five-map chain
  it searches once per key and calls the other dict's `items()` once.
* `new_child()` shares every existing map and puts the given map, or a fresh
  dict of the keyword arguments, in front, writing the keyword arguments into
  the given map when both are supplied; `parents` shares the maps in a new
  list; `copy()` copies `maps[0]` and shares the rest; `fromkeys()` makes a
  one-map chain; `cm | other` leaves `cm` untouched; `other | cm` is a one-map
  chain whose values follow the chain's precedence. `copy.copy(cm)` does what
  `copy()` does. `|=` writes a list of pairs into `maps[0]`, while `|` and the
  reflected `|` return `NotImplemented` for one and `cm | pairs` raises
  `TypeError`.
* `ChainMap.__missing__()` raises `KeyError`; a subclass whose `__missing__`
  returns a value answers `cm[key]` with it, while `get()` returns its default
  and `in` is `False`, and no map is written. `repr(cm)` is asserted on a
  two-map chain and on a chain held in its own first map, shown as `...`.
* `UserDict`: a recording `__setitem__` counts k calls for construction from
  a dict and from keyword arguments, k for `update()`, k for `fromkeys()`,
  zero for `|=`, n + k on the result of `|`, and n for a subclass's `copy()`;
  a plain `UserDict.copy()` has a distinct, equal `data`. `iter(ud)` is the
  dict's own iterator type, and `items()` and `values()` call a recording
  `__getitem__` once per key. `__missing__` is asserted to run for `ud[key]`
  and, on 3.12+, not for `get()`; before 3.12 `get()` returns what
  `__missing__` returns. Before 3.15 `popitem()` removes the first key in
  iteration order, and a timing test puts `clear()` on 32,000 entries above
  20x its cost on 4,000, where linear growth would give 8x. From 3.15
  `popitem()` removes the last key, and `clear()` on 1,000 entries calls a
  recording `data.popitem()` exactly 1,001 times (the last call raises
  `KeyError`), and a timing test puts `clear()` of one live key followed by
  1,000,000 deleted slots above 10x the cost with 10,000 (x106 measured on
  aarch64 3.15.0), the d in O(n + d). `clear()` empties the dict on every
  version.
  `ud == dict` over 100,000 entries peaks above 1 MB, against under 5 KB
  for `ud.data == dict`; `ud == other` reads each of the wrapper's keys once and
  calls `other.items()` once. `copy.copy(ud)` on the recording subclass runs
  no `__init__` and keeps a sentinel write count that `__setitem__` would
  raise, with a distinct, equal `data`; `dict | ud` builds the subclass with
  n + k writes and changes neither operand; `|` and the reflected `|` return
  `NotImplemented` for a list of pairs; `repr(ud)` is `repr(ud.data)`.
* `UserList`: construction copies a list and a `UserList` and consumes a
  generator; a recording `__init__` runs once for a slice, `copy()`, `+` and
  `*`; a recording `__getitem__` is called n + 1 times by `list(ul)` and n
  times by `list(reversed(ul))`; `count()`, `index()`, `reverse()`, `sort()`,
  `append()`, `insert()`, `pop()`, `remove()`, `clear()` and `extend()` are
  observed to call the same-named method on a recording `data`; `+=` accepts
  a generator; `==` and `<` compare against a list and against another
  `UserList`, and so do `<=`, `>` and `>=`. `copy.copy(ul)` runs no
  `__init__` on the counting subclass, and on a subclass whose constructor
  takes an extra argument it keeps that attribute and copies `data`, where
  `copy()` puts the instance in the extra argument and leaves `data` empty.
  `list + ul`, `tuple + ul` and `2 * ul` return the subclass, while
  `UserList([0]) + ul` returns the left operand's `UserList` and
  `UserString("x") + ul` a `UserString`; `ul *= 3` keeps
  the same wrapper and the same `data` list. `repr(ul)` is
  `repr(ul.data)`.
* `UserString`: `data` is the `str` passed in, and an argument that is
  neither a `str` nor a `UserString` is converted with `str()`. Indexing,
  slicing, iteration and the eighteen text-returning methods return
  `type(us)`, a subclass included; the five splitting methods return plain
  `str` inside a `list` or `tuple`; `join()`,
  `format()` and `format_map()` return `str`, `encode()` returns `bytes`, the
  searches return `int` or `bool`, and the predicates return `bool`.
  `str(us)` is `data` itself and `hash(us)` equals `hash(data)`. `+` with an
  `int` operand goes through `str()`; comparisons work against a `str`
  and a `UserString`; `maketrans` is `str.maketrans`; `int()` of a
  5,000-digit `UserString` raises `ValueError` under the default digit limit
  and `float()` of the same converts. A timing test puts `isascii()` on a
  million-character string under 3x its cost on a thousand. `reversed(us)`
  yields the subclass, and `2 * us` and `template % us` with a template
  object that has no `__mod__` return it, while `"<%s>" % us` is a plain `str`, so `__rmod__` is
  not reached from a `str` template. A `UserString` whose `__str__` raises is
  held by its `data` in `UserString(other)` and joined by its `data` on
  either side of `+`. `__getnewargs__()` returns `(data,)` holding `data`
  itself, `copy.copy(us)` shares
  it, and a pickle round trip keeps the subclass. `<=`, `>` and `>=` accept
  a `str` and a `UserString`; `repr(us)` is `repr(us.data)`. A timing test
  puts the first `hash()` of a 10,000,000-character string above 100x the
  best of the repeats that follow.
* `ChainMap[int]`, `UserDict[int]`, `UserList[int]` and `UserString[int]` are
  `types.GenericAlias` instances whose origin is the class. Each class
  inherits `__subclasshook__` from `Collection` or `Reversible`, which
  returns `True` for `list` when asked as that ABC and `NotImplemented` when
  asked as the class; a `dict`, `list` or `str` subclass is not a subclass
  of the wrapper or of `ChainMap` until it is registered.
* Every fenced Python block on the page runs in its own subprocess, and a
  mutated assertion in one of them is asserted to fail.

Not settled here:

* Operations the wrappers forward are priced by the dict, list, str and int
  pages; the tests here show the forwarding, not the forwarded bound. The
  `O(n + k)` search row is the str page's average case, and `int(us)` is the
  int page's digit conversion.
* Key hashing and comparison are treated as O(1); an expensive `__hash__` on
  a key multiplies every mapping row.
* Before 3.15, `UserDict.popitem()` is priced in the entries deleted before
  the one it removes. The timing test shows the quadratic total of `clear()`; that the
  per-call cost is the skipped slots is read from Objects/dictobject.c's
  iterator, which scans entries from the start of the table.
* `cm.popitem()` costs what `dict.popitem()` costs on `maps[0]`, deleted
  slots included, and iterating a `UserDict` costs the dict's own iteration;
  both are the dict page's. The `KeyError` message a failed `del cm[key]` or
  `cm.pop(key)` formats holds `repr(key)`, which is not priced. The
  `__copy__` rows treat the instance's other attributes as a constant few,
  and the `%` rows leave the cost of converting each argument to the str
  page.
* The `repr()` rows are priced in the length of the result and asserted on
  their text only; `__class_getitem__` is priced O(1) for the handful of type
  arguments an annotation carries. What `issubclass()` costs once the
  inherited `__subclasshook__` has returned `NotImplemented` is the
  collections.abc page's walk, tested there.
* The `deque`, `defaultdict`, `Counter`, `namedtuple` and `OrderedDict` pages
  have their own test files.
"""

from __future__ import annotations

import copy
import pathlib
import pickle
import re
import subprocess
import sys
import textwrap
import time
import tracemalloc
import types
from collections import ChainMap, UserDict, UserList, UserString
from collections.abc import Callable, Collection, Iterator, Reversible
from typing import Any

import pytest

PAGE = pathlib.Path(__file__).parent.parent / "docs" / "stdlib" / "collections.md"
EXPECTED_BLOCKS = 6


def best_ns(func: Callable[[], Any], repeats: int = 5, inner: int = 1) -> float:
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
    """Peak traced allocation while func runs."""
    tracemalloc.start()
    try:
        func()
        return tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()


class RecordingDict(dict[str, int]):
    """A dict that counts the calls a ChainMap makes on it."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.getitem = 0
        self.contains = 0
        self.iterations = 0
        self.lengths = 0

    def __getitem__(self, key: str) -> int:
        self.getitem += 1
        return super().__getitem__(key)

    def __contains__(self, key: object) -> bool:
        self.contains += 1
        return super().__contains__(key)

    def __iter__(self) -> Iterator[str]:
        self.iterations += 1
        return super().__iter__()

    def __len__(self) -> int:
        self.lengths += 1
        return super().__len__()

    def reset(self) -> None:
        self.getitem = self.contains = self.iterations = self.lengths = 0


def five_maps() -> tuple[ChainMap[str, int], list[RecordingDict]]:
    """A chain of five maps, map i (1-based) holding the single key `k<i>`."""
    maps = [RecordingDict({f"k{index}": index}) for index in range(1, 6)]
    return ChainMap(*maps), maps


class TestChainMapReadsWalkTheChain:
    """`cm[key]` | O(i), `key in cm` | O(i), `cm.get()` | O(i) twice, and
    `bool(cm)` | O(n): counted on recording maps."""

    def test_construction_holds_the_maps_it_is_given(self) -> None:
        first: dict[int, int] = {index: index for index in range(100_000)}
        second: dict[int, int] = {-index: index for index in range(1, 100_000)}

        peak = peak_bytes(lambda: ChainMap(first, second))
        chain = ChainMap(first, second)

        assert chain.maps[0] is first and chain.maps[1] is second
        assert peak < 5_000, f"building a chain over 200,000 entries allocated {peak} bytes"

    @pytest.mark.parametrize("position", [1, 3, 5])
    def test_a_read_tries_maps_up_to_the_one_that_has_the_key(self, position: int) -> None:
        chain, maps = five_maps()

        assert chain[f"k{position}"] == position
        assert [m.getitem for m in maps] == [1] * position + [0] * (5 - position)

        for m in maps:
            m.reset()
        assert f"k{position}" in chain
        assert [m.contains for m in maps] == [1] * position + [0] * (5 - position)

    def test_a_miss_tries_every_map(self) -> None:
        chain, maps = five_maps()

        with pytest.raises(KeyError):
            chain["absent"]
        assert [m.getitem for m in maps] == [1] * 5

        for m in maps:
            m.reset()
        assert "absent" not in chain
        assert [m.contains for m in maps] == [1] * 5

    def test_get_searches_twice_on_a_hit(self) -> None:
        chain, maps = five_maps()

        assert chain.get("k3") == 3

        assert [m.contains for m in maps] == [1, 1, 1, 0, 0]
        assert [m.getitem for m in maps] == [1, 1, 1, 0, 0]

    def test_get_on_a_miss_searches_once_and_returns_the_default(self) -> None:
        chain, maps = five_maps()
        marker = object()

        assert chain.get("absent", marker) is marker

        assert [m.contains for m in maps] == [1] * 5
        assert [m.getitem for m in maps] == [0] * 5

    def test_truth_stops_at_the_first_non_empty_map(self) -> None:
        chain, maps = five_maps()

        assert bool(chain) is True
        assert [m.lengths for m in maps] == [1, 0, 0, 0, 0]

    def test_truth_of_an_empty_chain_checks_every_map(self) -> None:
        maps = [RecordingDict() for _ in range(5)]
        chain = ChainMap(*maps)

        assert bool(chain) is False
        assert [m.lengths for m in maps] == [1] * 5


class TestChainMapWritesReachTheFirstMap:
    """`cm[key] = v`, `del`, `pop()`, `popitem()`, `clear()`, `update()`,
    `|=` | O(1) or O(k) on `maps[0]`; `setdefault()` | O(i)."""

    @staticmethod
    def _chain() -> tuple[ChainMap[str, int], dict[str, int], dict[str, int]]:
        first = {"a": 1}
        second = {"a": 10, "b": 20}
        return ChainMap(first, second), first, second

    def test_assignment_pop_and_popitem_touch_only_the_first_map(self) -> None:
        chain, first, second = self._chain()

        chain["c"] = 3
        assert first == {"a": 1, "c": 3}
        assert chain.pop("c") == 3
        assert chain.popitem() == ("a", 1)
        assert first == {}
        assert second == {"a": 10, "b": 20}

    def test_deleting_a_key_held_only_by_a_later_map_raises(self) -> None:
        chain, first, second = self._chain()

        del chain["a"]
        assert first == {}
        with pytest.raises(KeyError, match="first mapping"):
            del chain["a"]
        assert second == {"a": 10, "b": 20}

    def test_pop_of_a_key_held_only_by_a_later_map_raises(self) -> None:
        chain, _, second = self._chain()

        with pytest.raises(KeyError, match="first mapping"):
            chain.pop("b")
        assert second == {"a": 10, "b": 20}

    def test_clear_empties_only_the_first_map(self) -> None:
        chain, first, second = self._chain()

        chain.clear()

        assert first == {}
        assert second == {"a": 10, "b": 20}
        assert chain["b"] == 20

    def test_update_and_inplace_or_write_into_the_first_map(self) -> None:
        chain, first, second = self._chain()

        chain.update({"x": 1}, y=2)
        chain |= {"z": 3}

        assert first == {"a": 1, "x": 1, "y": 2, "z": 3}
        assert second == {"a": 10, "b": 20}

    def test_setdefault_returns_a_later_value_without_writing(self) -> None:
        chain, first, second = self._chain()

        assert chain.setdefault("b", 99) == 20
        assert first == {"a": 1}

        assert chain.setdefault("c", 99) == 99
        assert first == {"a": 1, "c": 99}
        assert second == {"a": 10, "b": 20}


class TestChainMapCountingAndIterationCostEveryKey:
    """`len(cm)` | O(n + N) | O(n + N), iterating `cm` | O(n + N) | O(N), `items()`,
    `values()` and `dict(cm)` | O(n + N·n), `cm == other` | O(n + N·n + k) | O(N + k)."""

    SMALL = 1_000
    LARGE = 100_000

    @staticmethod
    def _chain(size: int) -> ChainMap[int, int]:
        return ChainMap(
            {index: index for index in range(size)}, {-index: index for index in range(1, size)}
        )

    def test_len_iterates_every_map_once(self) -> None:
        chain, maps = five_maps()

        assert len(chain) == 5

        assert [m.iterations for m in maps] == [1] * 5
        assert [m.getitem for m in maps] == [0] * 5

    def test_len_allocates_in_proportion_to_the_entries(self) -> None:
        small, large = self._chain(self.SMALL), self._chain(self.LARGE)

        small_peak = peak_bytes(lambda: len(small))
        large_peak = peak_bytes(lambda: len(large))

        assert large_peak > small_peak * 20, (
            f"len() over {2 * self.LARGE} entries peaked at {large_peak} bytes, "
            f"over {2 * self.SMALL} at {small_peak}"
        )

    def test_iter_builds_every_key_before_yielding_one(self) -> None:
        chain, maps = five_maps()

        iterator = iter(chain)

        assert [m.iterations for m in maps] == [1] * 5
        assert next(iterator) == "k5"

    def test_starting_an_iterator_allocates_in_proportion_to_the_entries(self) -> None:
        small, large = self._chain(self.SMALL), self._chain(self.LARGE)

        small_peak = peak_bytes(lambda: iter(small))
        large_peak = peak_bytes(lambda: iter(large))

        assert large_peak > small_peak * 20, (
            f"iter() over {2 * self.LARGE} entries peaked at {large_peak} bytes, "
            f"over {2 * self.SMALL} at {small_peak}"
        )

    def test_iteration_order_is_last_map_first(self) -> None:
        chain = ChainMap({"a": 1, "b": 2}, {"c": 3, "a": 0})

        assert list(chain) == ["c", "a", "b"]
        assert list(chain.keys()) == ["c", "a", "b"]

    @pytest.mark.parametrize(
        "flatten",
        [dict, lambda chain: list(chain.items()), lambda chain: list(chain.values())],
        ids=["dict", "items", "values"],
    )
    def test_flattening_searches_the_chain_once_per_key(
        self, flatten: Callable[[ChainMap[str, int]], Any]
    ) -> None:
        chain, maps = five_maps()

        flatten(chain)

        assert [m.getitem for m in maps] == [5, 4, 3, 2, 1]

    def test_dict_of_a_chain_keeps_the_first_value_for_each_key(self) -> None:
        chain = ChainMap({"a": 1, "b": 2}, {"c": 3, "a": 0})

        assert dict(chain) == {"a": 1, "b": 2, "c": 3}

    def test_equality_flattens_both_sides(self) -> None:
        chain = ChainMap({index: index for index in range(self.LARGE)})
        other = dict(chain.maps[0])

        chain_peak = peak_bytes(lambda: chain == other)
        dict_peak = peak_bytes(lambda: chain.maps[0] == other)

        assert chain == other
        assert dict_peak < 5_000, f"dict == dict allocated {dict_peak} bytes"
        assert chain_peak > 1_000_000, f"ChainMap == dict allocated only {chain_peak} bytes"


class TestChainMapDerivedChains:
    """`new_child()` | O(n + k), `parents` | O(n), `copy()` | O(m + n),
    `fromkeys()` | O(k), `cm | other` | O(m + n + k), `other | cm` | O(n + N + k)."""

    def test_new_child_shares_the_maps_and_adds_one_in_front(self) -> None:
        first, second = {"a": 1}, {"b": 2}
        chain = ChainMap(first, second)

        child = chain.new_child()

        assert child.maps[1:] == [first, second]
        assert child.maps[1] is first and child.maps[2] is second
        assert child.maps[0] == {} and child.maps[0] is not first

    def test_new_child_uses_the_given_map_and_writes_keywords_into_it(self) -> None:
        chain = ChainMap({"a": 1})
        front = {"b": 2}

        child = chain.new_child(front, c=3)  # pyright: ignore[reportCallIssue]

        assert child.maps[0] is front
        assert front == {"b": 2, "c": 3}

    def test_new_child_without_a_map_holds_the_keywords_in_a_fresh_dict(self) -> None:
        chain = ChainMap({"a": 1})

        child = chain.new_child(c=3)  # pyright: ignore[reportCallIssue]

        assert child.maps[0] == {"c": 3}
        assert chain.maps == [{"a": 1}]

    def test_parents_shares_the_maps_in_a_new_list(self) -> None:
        first, second, third = {"a": 1}, {"b": 2}, {"c": 3}
        chain = ChainMap(first, second, third)

        parents = chain.parents

        assert parents.maps == [second, third]
        assert parents.maps[0] is second and parents.maps[1] is third
        assert parents.maps is not chain.maps

    def test_copy_copies_the_first_map_and_shares_the_rest(self) -> None:
        first, second = {"a": 1}, {"b": 2}
        chain = ChainMap(first, second)

        copied = chain.copy()

        assert copied.maps[0] == first and copied.maps[0] is not first
        assert copied.maps[1] is second

    def test_fromkeys_is_a_one_map_chain(self) -> None:
        chain = ChainMap.fromkeys("ab", 0)

        assert chain.maps == [{"a": 0, "b": 0}]

    def test_or_copies_and_leaves_the_original_alone(self) -> None:
        first, second = {"a": 1}, {"b": 2}
        chain = ChainMap(first, second)

        merged = chain | {"c": 3}

        assert merged.maps[0] == {"a": 1, "c": 3}
        assert merged.maps[1] is second
        assert first == {"a": 1}

    def test_reflected_or_flattens_into_one_map(self) -> None:
        chain = ChainMap({"a": 1, "b": 2}, {"c": 3, "a": 0})

        flat = {"z": 26} | chain

        assert isinstance(flat, ChainMap)
        assert flat.maps == [{"z": 26, "c": 3, "a": 1, "b": 2}]


class RecordingItems(dict[str, int]):
    """A dict that counts the `items()` calls made on it."""

    items_calls = 0

    def items(self) -> Any:
        self.items_calls += 1
        return super().items()


class CountedChain(ChainMap[str, str]):
    """A ChainMap subclass whose `__missing__` answers instead of raising."""

    def __missing__(self, key: str) -> str:
        return f"default for {key}"


class TestChainMapProtocolMethods:
    """`ChainMap.__missing__` | O(1) answers `cm[key]` only; `|=` takes pairs
    and `|` needs a mapping; `copy.copy(cm)` | O(m + n); `repr(cm)` | O(w)."""

    def test_missing_raises_key_error(self) -> None:
        with pytest.raises(KeyError):
            ChainMap({"a": 1}).__missing__("b")

    def test_an_overridden_missing_answers_getitem_but_not_get_or_in(self) -> None:
        chain = CountedChain({"a": "1"})

        assert chain["b"] == "default for b"
        assert chain.get("b") is None
        assert "b" not in chain
        assert chain.maps == [{"a": "1"}]

    def test_inplace_or_takes_pairs_and_or_needs_a_mapping(self) -> None:
        first: dict[str, int] = {}
        chain = ChainMap(first, {"b": 2})

        chain |= [("a", 1)]
        assert first == {"a": 1}

        assert chain.__or__([("c", 3)]) is NotImplemented  # type: ignore[operator]
        assert chain.__ror__([("c", 3)]) is NotImplemented  # type: ignore[operator]
        with pytest.raises(TypeError):
            chain | [("c", 3)]  # type: ignore[operator]

    def test_copy_copy_copies_the_first_map_and_shares_the_rest(self) -> None:
        first, second = {"a": 1}, {"b": 2}
        chain = ChainMap(first, second)

        copied = copy.copy(chain)

        assert type(copied) is ChainMap
        assert copied.maps[0] == first and copied.maps[0] is not first
        assert copied.maps[1] is second

    def test_equality_flattens_both_operands(self) -> None:
        chain, maps = five_maps()
        other = RecordingItems({f"k{index}": index for index in range(1, 6)})

        assert chain == other

        assert other.items_calls == 1
        assert [m.getitem for m in maps] == [5, 4, 3, 2, 1], "one search per key"

    def test_repr_shows_each_map_in_order(self) -> None:
        assert repr(ChainMap({"a": 1}, {"b": 2})) == "ChainMap({'a': 1}, {'b': 2})"
        assert repr(CountedChain()) == "CountedChain({})"

    def test_repr_of_a_chain_inside_its_own_map_is_an_ellipsis(self) -> None:
        inner: dict[str, Any] = {}
        chain = ChainMap(inner)
        inner["me"] = chain

        assert repr(chain) == "ChainMap({'me': ...})"


class RecordingUserDict(UserDict[str, int]):
    """A UserDict subclass whose hooks count their calls."""

    writes: int
    reads: int
    constructions = 0

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        RecordingUserDict.constructions += 1
        self.writes = 0
        self.reads = 0
        super().__init__(*args, **kwargs)

    def __setitem__(self, key: str, value: int) -> None:
        self.writes += 1
        super().__setitem__(key, value)

    def __getitem__(self, key: str) -> int:
        self.reads += 1
        return super().__getitem__(key)


class WithMissing(UserDict[str, str]):
    def __missing__(self, key: str) -> str:
        return f"default for {key}"


class TestUserDictGoesThroughItsHooks:
    """`UserDict()`, `update()`, `fromkeys()` | O(k) in `__setitem__` calls;
    `|=` | one `dict.update`; `|` | O(n + k) through `__setitem__` again;
    `copy()` | O(n); `items()`, `values()` | one `ud[key]` per key."""

    def test_construction_writes_once_per_item(self) -> None:
        from_dict = RecordingUserDict({"a": 1, "b": 2, "c": 3})
        from_keywords = RecordingUserDict(a=1, b=2)
        from_both = RecordingUserDict({"a": 1}, b=2, c=3)

        assert from_dict.writes == 3
        assert from_keywords.writes == 2
        assert from_both.writes == 3
        assert isinstance(from_dict.data, dict) and from_dict.data == {"a": 1, "b": 2, "c": 3}

    def test_update_and_fromkeys_write_once_per_item(self) -> None:
        recorded = RecordingUserDict()

        recorded.update({"a": 1, "b": 2}, c=3)
        assert recorded.writes == 3

        built = RecordingUserDict.fromkeys("xyz", 0)
        assert isinstance(built, RecordingUserDict)
        assert built.writes == 3 and built.data == {"x": 0, "y": 0, "z": 0}

    def test_inplace_or_bypasses_the_hook(self) -> None:
        recorded = RecordingUserDict({"a": 1})

        recorded |= {"b": 2, "c": 3}

        assert recorded.writes == 1
        assert recorded.data == {"a": 1, "b": 2, "c": 3}

    def test_or_feeds_the_merged_dict_back_through_the_hook(self) -> None:
        recorded = RecordingUserDict({"a": 1, "b": 2})

        merged = recorded | {"c": 3}

        assert isinstance(merged, RecordingUserDict)
        assert merged.writes == 3
        assert recorded.writes == 2

    def test_copy_of_a_subclass_refills_through_the_hook(self) -> None:
        recorded = RecordingUserDict({"a": 1, "b": 2})
        recorded.writes = 0  # the shallow copy inherits the counter

        copied = recorded.copy()

        assert type(copied) is RecordingUserDict
        assert copied.data == recorded.data and copied.data is not recorded.data
        assert copied.writes == 2
        assert recorded.writes == 0

    def test_copy_of_a_plain_userdict_copies_the_data(self) -> None:
        wrapped = UserDict({"a": 1})

        copied = wrapped.copy()

        assert type(copied) is UserDict
        assert copied.data == wrapped.data and copied.data is not wrapped.data

    def test_iteration_is_the_dicts_own(self) -> None:
        wrapped = UserDict({"a": 1, "b": 2})

        assert type(iter(wrapped)) is type(iter({}))
        assert list(wrapped) == ["a", "b"]

    def test_items_and_values_read_once_per_key(self) -> None:
        recorded = RecordingUserDict({"a": 1, "b": 2, "c": 3})

        assert list(recorded.items()) == [("a", 1), ("b", 2), ("c", 3)]
        assert recorded.reads == 3

        assert list(recorded.values()) == [1, 2, 3]
        assert recorded.reads == 6

        assert list(recorded.keys()) == ["a", "b", "c"]
        assert recorded.reads == 6

    def test_getitem_runs_missing_and_membership_does_not(self) -> None:
        wrapped = WithMissing()

        assert wrapped["x"] == "default for x"
        assert "x" not in wrapped
        assert wrapped.data == {}

    @pytest.mark.skipif(sys.version_info < (3, 12), reason="3.12+ bypasses __missing__")
    def test_get_bypasses_missing_from_312(self) -> None:
        assert WithMissing().get("x") is None
        assert WithMissing().get("x", "fallback") == "fallback"

    @pytest.mark.skipif(sys.version_info >= (3, 12), reason="before 3.12 get() ran __missing__")
    def test_get_runs_missing_before_312(self) -> None:
        assert WithMissing().get("x") == "default for x"

    def test_pop_and_setdefault(self) -> None:
        wrapped = UserDict({"a": 1})

        assert wrapped.pop("a") == 1 and wrapped.data == {}
        assert wrapped.setdefault("b", 2) == 2
        assert wrapped.setdefault("b", 3) == 2
        assert wrapped.data == {"b": 2}


class TestUserDictEmptying:
    """`popitem()` | O(d) and `clear()` | O(n·(n + d)): before 3.15 the mixin pops
    the first key of a fresh iterator each time; from 3.15 `popitem()` is the
    dict's own, which skips only the deleted slots after the last key, and
    `clear()` is O(n + d)."""

    SMALL = 4_000
    LARGE = 32_000

    @pytest.mark.skipif(sys.version_info >= (3, 15), reason="3.15 forwards to dict.popitem()")
    def test_popitem_removes_the_first_key_in_iteration_order(self) -> None:
        wrapped = UserDict({"a": 1, "b": 2, "c": 3})

        assert wrapped.popitem() == ("a", 1)
        assert wrapped.popitem() == ("b", 2)
        assert wrapped.data == {"c": 3}

    @pytest.mark.skipif(sys.version_info < (3, 15), reason="3.15 forwards to dict.popitem()")
    def test_popitem_removes_the_last_key_from_315(self) -> None:
        wrapped = UserDict({"a": 1, "b": 2, "c": 3})

        assert wrapped.popitem() == ("c", 3)
        assert wrapped.popitem() == ("b", 2)
        assert wrapped.data == {"a": 1}

    @pytest.mark.skipif(sys.version_info < (3, 15), reason="3.15 forwards to dict.popitem()")
    def test_clear_pops_from_the_dict_once_per_entry_from_315(self) -> None:
        class Recording(dict[int, int]):
            calls = 0

            def popitem(self) -> tuple[int, int]:
                Recording.calls += 1
                return super().popitem()

        wrapped: UserDict[int, int] = UserDict()
        wrapped.data = Recording({index: index for index in range(1_000)})

        wrapped.clear()

        assert wrapped.data == {}
        assert Recording.calls == 1_001

    @pytest.mark.timing
    @pytest.mark.skipif(sys.version_info < (3, 15), reason="3.15 forwards to dict.popitem()")
    def test_clear_skips_the_deleted_slots_from_315(self) -> None:
        """One live key followed by d deleted slots: O(n + d) predicts 100x
        for 100x the deleted slots, a constant-time pop 1x."""

        def clear(deleted: int) -> float:
            best: float | None = None
            for _ in range(5):
                wrapped = UserDict({index: index for index in range(deleted + 1)})
                for index in range(1, deleted + 1):
                    del wrapped.data[index]
                start = time.perf_counter_ns()
                wrapped.clear()
                elapsed = time.perf_counter_ns() - start
                best = elapsed if best is None else min(best, elapsed)
            assert best is not None
            return best

        small_ns, large_ns = clear(10_000), clear(1_000_000)

        assert large_ns > small_ns * 10, f"x{large_ns / small_ns:.1f} for 100x the deleted slots"

    def test_clear_empties_the_dict(self) -> None:
        wrapped = UserDict({"a": 1, "b": 2})

        wrapped.clear()

        assert wrapped.data == {}

    @pytest.mark.timing
    @pytest.mark.skipif(sys.version_info >= (3, 15), reason="3.15 forwards to dict.popitem()")
    def test_clear_grows_faster_than_the_dict(self) -> None:
        """Eight times the entries costs far more than eight times the time."""

        def clear(size: int) -> float:
            best: float | None = None
            for _ in range(3):
                wrapped = UserDict({index: index for index in range(size)})
                start = time.perf_counter_ns()
                wrapped.clear()
                elapsed = time.perf_counter_ns() - start
                best = elapsed if best is None else min(best, elapsed)
            assert best is not None
            return best

        small_ns, large_ns = clear(self.SMALL), clear(self.LARGE)

        assert large_ns > small_ns * 20, (
            f"clear() on {self.LARGE} entries took {large_ns / 1e6:.1f} ms, on {self.SMALL} "
            f"{small_ns / 1e6:.1f} ms; a linear clear would be near 8x"
        )

    def test_equality_flattens_both_sides(self) -> None:
        wrapped = UserDict({index: index for index in range(100_000)})
        other = dict(wrapped.data)

        wrapped_peak = peak_bytes(lambda: wrapped == other)
        dict_peak = peak_bytes(lambda: wrapped.data == other)

        assert wrapped == other
        assert dict_peak < 5_000, f"dict == dict allocated {dict_peak} bytes"
        assert wrapped_peak > 1_000_000, f"UserDict == dict allocated only {wrapped_peak} bytes"


class TestUserDictProtocolMethods:
    """`copy.copy(ud)` | O(n) without `__init__` or `__setitem__`;
    `other | ud` | O(n + k) through `__setitem__`; `repr(ud)` | the dict's."""

    def test_copy_copy_copies_data_and_attributes_without_the_hooks(self) -> None:
        recorded = RecordingUserDict({"a": 1, "b": 2})
        recorded.writes = 100  # __setitem__ on the copy would add to it
        RecordingUserDict.constructions = 0

        copied = copy.copy(recorded)

        assert RecordingUserDict.constructions == 0
        assert type(copied) is RecordingUserDict
        assert copied.data == recorded.data and copied.data is not recorded.data
        assert copied.writes == 100

    def test_reflected_or_builds_a_new_wrapper_through_the_hook(self) -> None:
        recorded = RecordingUserDict({"a": 1, "b": 2})
        plain = {"c": 3}

        merged = plain | recorded

        assert type(merged) is RecordingUserDict
        assert merged.data == {"c": 3, "a": 1, "b": 2}
        assert merged.writes == 3
        assert plain == {"c": 3} and recorded.data == {"a": 1, "b": 2}

    def test_or_refuses_an_operand_that_is_not_a_dict(self) -> None:
        wrapped = UserDict({"a": 1})

        assert wrapped.__or__([("b", 2)]) is NotImplemented  # type: ignore[arg-type]
        assert wrapped.__ror__([("b", 2)]) is NotImplemented  # type: ignore[arg-type]
        with pytest.raises(TypeError):
            wrapped | [("b", 2)]  # type: ignore[operator]

    def test_equality_flattens_both_operands(self) -> None:
        recorded = RecordingUserDict({"a": 1, "b": 2, "c": 3})
        other = RecordingItems({"a": 1, "b": 2, "c": 3})

        assert recorded == other

        assert other.items_calls == 1
        assert recorded.reads == 3

    def test_repr_is_the_dicts(self) -> None:
        wrapped = UserDict({"a": 1})

        assert repr(wrapped) == repr(wrapped.data) == "{'a': 1}"


class RecordingList(list[int]):
    """A list that records which of its methods a UserList forwards to."""

    def __init__(self, *args: Any) -> None:
        super().__init__(*args)
        self.calls: list[str] = []

    def __getattribute__(self, name: str) -> Any:
        if name in {
            "count",
            "index",
            "reverse",
            "sort",
            "append",
            "insert",
            "pop",
            "remove",
            "clear",
            "extend",
        }:
            object.__getattribute__(self, "calls").append(name)
        return object.__getattribute__(self, name)


class ConstructedList(UserList[int]):
    """A UserList subclass that counts how often it is constructed."""

    constructions = 0

    def __init__(self, initlist: Any = None) -> None:
        ConstructedList.constructions += 1
        super().__init__(initlist)


class IndexedList(UserList[int]):
    """A UserList subclass that counts `__getitem__` calls."""

    reads = 0

    def __getitem__(self, index: Any) -> Any:
        IndexedList.reads += 1
        return super().__getitem__(index)


class TestUserListForwardsAndRebuilds:
    """`UserList()` | O(k) copies; slicing, `copy()`, `+`, `*` | rebuilt
    through `__init__`; `iter()`, `reversed()` | one `ul[i]` per item; the
    named methods | forwarded to `data`."""

    def test_construction_copies_a_list_and_a_userlist_and_consumes_an_iterable(self) -> None:
        source = [1, 2, 3]

        from_list = UserList(source)
        from_userlist = UserList(from_list)
        generator = (value for value in source)
        from_generator = UserList(generator)

        assert from_list.data == source and from_list.data is not source
        assert from_userlist.data == source and from_userlist.data is not from_list.data
        assert from_generator.data == source
        assert list(generator) == []

    def test_slice_copy_add_and_mul_construct_the_subclass(self) -> None:
        ConstructedList.constructions = 0
        wrapped = ConstructedList([1, 2, 3])
        assert ConstructedList.constructions == 1

        for result in (wrapped[0:2], wrapped.copy(), wrapped + [4], wrapped * 2):
            assert type(result) is ConstructedList
        assert ConstructedList.constructions == 5
        assert type(wrapped[0]) is int

    def test_iteration_indexes_one_item_at_a_time(self) -> None:
        IndexedList.reads = 0
        wrapped = IndexedList([10, 20, 30])

        assert list(wrapped) == [10, 20, 30]
        assert IndexedList.reads == 4, "n items plus the IndexError at ul[n]"

        IndexedList.reads = 0
        assert list(reversed(wrapped)) == [30, 20, 10]
        assert IndexedList.reads == 3

    def test_named_methods_are_forwarded_to_data(self) -> None:
        wrapped = UserList([3, 1, 2])
        recording = RecordingList(wrapped.data)
        wrapped.data = recording

        wrapped.append(4)
        wrapped.insert(0, 0)
        assert wrapped.pop() == 4
        wrapped.remove(0)
        assert wrapped.count(1) == 1
        assert wrapped.index(2) == 2
        wrapped.reverse()
        wrapped.sort()
        wrapped.extend([5])
        wrapped.clear()

        assert recording.calls == [
            "append",
            "insert",
            "pop",
            "remove",
            "count",
            "index",
            "reverse",
            "sort",
            "extend",
            "clear",
        ]

    def test_inplace_add_accepts_any_iterable(self) -> None:
        wrapped = UserList([1])

        wrapped += (value for value in (2, 3))
        wrapped += UserList([4])

        assert wrapped.data == [1, 2, 3, 4]

    def test_comparisons_accept_lists_and_userlists(self) -> None:
        wrapped = UserList([1, 2])

        assert wrapped == [1, 2]
        assert wrapped == UserList([1, 2])
        assert wrapped < [1, 3]
        assert wrapped < UserList([2])


class NeedsTag(UserList[int]):
    """A UserList subclass whose constructor needs an extra argument."""

    def __init__(self, tag: str, initlist: Any = None) -> None:
        self.tag = tag
        super().__init__(initlist)


class TestUserListProtocolMethods:
    """`copy.copy(ul)` | O(n) without `__init__`; `other + ul`, `k * ul` |
    new wrappers; `ul *= k` | in place; all four orderings; `repr(ul)`."""

    def test_copy_copy_works_where_copy_needs_the_constructor(self) -> None:
        wrapped = NeedsTag("t", [1, 2])

        copied = copy.copy(wrapped)

        assert type(copied) is NeedsTag and copied.tag == "t"
        assert copied.data == [1, 2] and copied.data is not wrapped.data
        rebuilt = wrapped.copy()  # NeedsTag(wrapped): the wrapper lands in tag, not data
        assert rebuilt.tag is wrapped and rebuilt.data == []

    def test_copy_copy_does_not_construct(self) -> None:
        wrapped = ConstructedList([1, 2])
        ConstructedList.constructions = 0

        copied = copy.copy(wrapped)

        assert ConstructedList.constructions == 0
        assert type(copied) is ConstructedList and copied == wrapped

    def test_reflected_add_and_mul_return_the_wrapper(self) -> None:
        ConstructedList.constructions = 0
        wrapped = ConstructedList([1, 2])

        for result, expected in (
            ([0] + wrapped, [0, 1, 2]),
            ((0,) + wrapped, [0, 1, 2]),
            (2 * wrapped, [1, 2, 1, 2]),
        ):
            assert type(result) is ConstructedList and result.data == expected

    def test_a_userlist_or_userstring_on_the_left_runs_its_own_add(self) -> None:
        result = UserList([0]) + ConstructedList([1, 2])
        text = UserString("x") + ConstructedList([1, 2])

        assert type(result) is UserList and result.data == [0, 1, 2]
        assert type(text) is UserString and text == "x[1, 2]"

    def test_inplace_mul_keeps_the_object_and_its_list(self) -> None:
        wrapped = UserList([1, 2])
        original, data = wrapped, wrapped.data

        wrapped *= 3

        assert wrapped is original
        assert wrapped.data is data and data == [1, 2] * 3

    def test_all_orderings_accept_lists_and_userlists(self) -> None:
        wrapped = UserList([1, 2])

        for other in ([1, 2], UserList([1, 2])):
            assert wrapped <= other and wrapped >= other
            assert not wrapped < other and not wrapped > other
        assert wrapped > [1] and wrapped > UserList([1])

    def test_repr_is_the_lists(self) -> None:
        wrapped = UserList([1, 2])

        assert repr(wrapped) == repr(wrapped.data) == "[1, 2]"


class Tagged(UserString):
    """A UserString subclass, to show the result type follows the instance."""


class TestUserStringResultTypes:
    """`UserString(seq)` | O(1) holds the str; text-returning methods |
    `type(us)`; container-returning methods | plain str inside; searches and
    predicates | plain int and bool."""

    WRAPPING = (
        "capitalize",
        "casefold",
        "lower",
        "lstrip",
        "rstrip",
        "strip",
        "swapcase",
        "title",
        "upper",
    )

    def test_a_str_is_held_and_anything_else_is_converted(self) -> None:
        source = "abc"

        assert UserString(source).data is source
        assert UserString(12).data == "12"
        assert UserString(UserString(source)).data == source

    def test_indexing_slicing_and_iteration_wrap_each_result(self) -> None:
        text = Tagged("abc")

        assert type(text[0]) is Tagged and text[0] == "a"
        assert type(text[1:]) is Tagged and text[1:] == "bc"
        characters = list(text)
        assert all(type(char) is Tagged for char in characters)
        assert characters == ["a", "b", "c"]

    def test_text_returning_methods_wrap(self) -> None:
        text = Tagged("  Ab\tc  ")

        for name in self.WRAPPING:
            assert type(getattr(text, name)()) is Tagged, name
        assert type(text.center(20)) is Tagged
        assert type(text.ljust(20)) is Tagged
        assert type(text.rjust(20)) is Tagged
        assert type(text.zfill(20)) is Tagged
        assert type(text.expandtabs()) is Tagged
        assert type(text.removeprefix("  ")) is Tagged
        assert type(text.removesuffix("  ")) is Tagged
        assert type(text.replace("A", "a")) is Tagged
        assert type(text.translate({ord("A"): "a"})) is Tagged
        assert type(text + "x") is Tagged and type("x" + text) is Tagged
        assert type(text * 2) is Tagged
        assert type(Tagged("%s") % "x") is Tagged

    def test_container_returning_methods_hold_plain_str(self) -> None:
        text = Tagged("a b\nc")

        for result in (text.split(), text.rsplit(), text.splitlines()):
            assert type(result) is list and all(type(part) is str for part in result)
        for result in (text.partition(" "), text.rpartition(" ")):
            assert type(result) is tuple and all(type(part) is str for part in result)

    def test_join_format_and_encode_return_plain_objects(self) -> None:
        text = Tagged("-")

        assert type(text.join(["a", "b"])) is str
        assert type(Tagged("{}").format(1)) is str
        assert type(Tagged("{x}").format_map({"x": 1})) is str
        assert type(text.encode()) is bytes

    def test_searches_and_predicates_return_plain_values(self) -> None:
        text = Tagged("abcabc")

        assert type(text.count("a")) is int and text.count("a") == 2
        assert type(text.find("c")) is int and text.rfind("c") == 5
        assert text.index("b") == 1 and text.rindex("b") == 4
        assert type(text.startswith("ab")) is bool and text.endswith("bc")
        assert ("bca" in text) is True
        for name in (
            "isalnum",
            "isalpha",
            "isascii",
            "isdecimal",
            "isdigit",
            "isidentifier",
            "islower",
            "isnumeric",
            "isprintable",
            "isspace",
            "istitle",
            "isupper",
        ):
            assert type(getattr(text, name)()) is bool, name

    def test_str_hash_and_comparisons(self) -> None:
        source = "abc"
        text = UserString(source)

        assert str(text) is source
        assert hash(text) == hash(source)
        assert text == "abc" and text == UserString("abc")
        assert text < "abd" and text < UserString("b")
        assert UserString(1) + 2 == "12"

    def test_maketrans_and_numeric_conversions(self) -> None:
        assert UserString.maketrans("a", "b") == str.maketrans("a", "b")
        digits = UserString("1" * 5_000)

        with pytest.raises(ValueError, match="digits"):
            int(digits)
        assert float(digits) == float("1" * 5_000)
        assert complex(UserString("1+2j")) == 1 + 2j

    @pytest.mark.timing
    def test_isascii_does_not_grow_with_the_string(self) -> None:
        short, long = UserString("a" * 1_000), UserString("a" * 1_000_000)

        short_ns = best_ns(short.isascii, inner=200)
        long_ns = best_ns(long.isascii, inner=200)

        assert long_ns < short_ns * 3, (
            f"isascii() took {long_ns:.0f}ns on a million characters and {short_ns:.0f}ns on "
            "a thousand"
        )


class NoStr(UserString):
    """A UserString whose `str()` fails, to show which paths avoid it."""

    def __str__(self) -> str:
        raise AssertionError("str() was called")


class Template:
    """A non-str template: no `__mod__`, so `%` falls to the right operand."""

    def __str__(self) -> str:
        return "<%s>"


class TestUserStringProtocolMethods:
    """`reversed(us)`, `k * us`, `template % us` | new wrappers, `str`
    templates excepted; `copy.copy(us)` | shares `data`; `hash(us)` | kept
    after the first call; all four orderings; `repr(us)`."""

    def test_reversed_wraps_each_character(self) -> None:
        characters = list(reversed(Tagged("abc")))

        assert characters == ["c", "b", "a"]
        assert all(type(char) is Tagged for char in characters)

    def test_a_userstring_contributes_its_data_without_str(self) -> None:
        source = "abc"
        other = NoStr(source)

        assert UserString(other).data is source
        joined = Tagged("x") + other
        assert type(joined) is Tagged and joined == "xabc"
        joined_left = other + Tagged("x")  # the left operand's __add__ handles it
        assert type(joined_left) is NoStr and joined_left.data == "abcx"
        with pytest.raises(AssertionError):
            str(other)

    def test_reflected_mul_wraps(self) -> None:
        assert type(2 * Tagged("ab")) is Tagged and 2 * Tagged("ab") == "abab"

    def test_a_str_template_formats_the_wrapper_itself(self) -> None:
        text = Tagged("ab")

        formatted = "<%s>" % text  # noqa: UP031 - the % operator is the subject

        assert type(formatted) is str and formatted == "<ab>"

    def test_rmod_wraps_the_formatted_template(self) -> None:
        formatted = Template() % Tagged("ab")  # type: ignore[operator]

        assert type(formatted) is Tagged and formatted == "<ab>"

    def test_copy_copy_and_getnewargs_share_the_str(self) -> None:
        text = Tagged("abc")

        (argument,) = text.__getnewargs__()
        copied = copy.copy(text)

        assert argument is text.data
        assert type(copied) is Tagged and copied.data is text.data
        restored = pickle.loads(pickle.dumps(text))
        assert type(restored) is Tagged and restored == text

    def test_all_orderings_accept_strs_and_userstrings(self) -> None:
        text = UserString("b")

        for other in ("b", UserString("b")):
            assert text <= other and text >= other
            assert not text < other and not text > other
        assert text > "a" and text > UserString("a")

    def test_repr_is_the_strs(self) -> None:
        text = UserString("a'b")

        assert repr(text) == repr(text.data)

    @pytest.mark.timing
    def test_hash_is_kept_after_the_first_call(self) -> None:
        text = UserString("ab" * 5_000_000)  # a new str, not yet hashed

        start = time.perf_counter_ns()
        first = hash(text)
        first_ns = time.perf_counter_ns() - start
        again_ns = best_ns(lambda: hash(text), inner=200)

        assert hash(text) == first == hash(text.data)
        assert first_ns > again_ns * 100, (
            f"the first hash of 10,000,000 characters took {first_ns}ns and a repeat "
            f"{again_ns:.0f}ns"
        )


class TestSubscriptionAndSubclassHooks:
    """`Class[...]`, `Class.__class_getitem__()` | O(1) a `GenericAlias`;
    `Class.__subclasshook__(C)` | O(1) `NotImplemented`, so only real and
    registered subclasses count."""

    CLASSES = (ChainMap, UserDict, UserList, UserString)

    @pytest.mark.parametrize("cls", CLASSES)
    def test_subscription_is_a_generic_alias_of_the_class(self, cls: type) -> None:
        alias = cls[int]  # type: ignore[index]

        assert isinstance(alias, types.GenericAlias)
        assert alias.__origin__ is cls and alias.__args__ == (int,)

    @pytest.mark.parametrize(
        ("cls", "hook_owner"),
        [
            (ChainMap, Collection),
            (UserDict, Collection),
            (UserList, Reversible),
            (UserString, Reversible),
        ],
    )
    def test_the_inherited_hook_answers_only_for_its_own_abc(
        self, cls: type, hook_owner: type
    ) -> None:
        assert "__subclasshook__" not in vars(cls)
        inherited = vars(hook_owner)["__subclasshook__"].__func__
        assert cls.__subclasshook__.__func__ is inherited  # type: ignore[attr-defined]
        assert hook_owner.__subclasshook__(list) is True  # type: ignore[attr-defined]
        assert cls.__subclasshook__(list) is NotImplemented  # type: ignore[attr-defined]
        assert cls.__subclasshook__(cls) is NotImplemented  # type: ignore[attr-defined]

    @pytest.mark.parametrize(
        ("base", "target"),
        [(dict, ChainMap), (dict, UserDict), (list, UserList), (str, UserString)],
    )
    def test_a_class_with_every_method_is_not_a_subclass_until_registered(
        self, base: type, target: type
    ) -> None:
        structural = type("Structural", (base,), {})

        assert not issubclass(structural, target)
        target.register(structural)  # type: ignore[attr-defined]
        assert issubclass(structural, target)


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
        line, source = next((n, s) for n, s in _blocks() if "assert len(chain) == 3" in s)
        mutated = source.replace("assert len(chain) == 3", "assert len(chain) == 4", 1)

        assert mutated != source, f"the mutation matched nothing in {PAGE.name}:{line}"
        assert _run_block(mutated, tmp_path).returncode != 0
