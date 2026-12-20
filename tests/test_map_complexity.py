"""Tests for docs/builtins/map.md.

map() is the mapobject in Python/bltinmodule.c. map_new and map_vectorcall
call PyObject_GetIter once per input and store the iterators in a tuple;
neither reads an item nor calls the function. map_next calls tp_iternext once
per input, stopping at the first that ends, and then makes one vectorcall of
the function with the items taken; its argument array is a small stack array
or an m-slot allocation. From v3.14.0, `strict=True` makes map_next, on the
first input that ends, raise ValueError if that input is not the first, or
else try each later input in turn for one more item and raise ValueError at
the first that yields one. map_new, map_vectorcall and map_next do the same work in the
v3.11.14, v3.12.12 and v3.13.11 tags, and in v3.14.2 and v3.15.0rc3 apart
from `strict`. map_reduce builds one tuple of the function and the m stored
iterators, adding `True` as the state when the map is strict (v3.14.0+), and
map_setstate (v3.14.0+) sets the strict flag from the state's truth; the
v3.11.18 to v3.15.3 tags do the same.

Every row's behaviour is settled by observation: counting `__iter__` calls,
items taken and function calls, identity of what `__reduce__` returns, and
tracemalloc for space. No row needs a stopwatch. The bounds read from source
instead are listed under "Not settled here".

Measurement scope:

* building a map over three counting iterables calls `__iter__` once on each
  and takes no item and calls the function not at all; a map over
  range(10**9) calls the function only when next() asks.
* one next() over three counting iterators takes exactly one item from each
  and calls the function once; over m = 1, 3 and 10 inputs the items taken
  per next() are 1, 3 and 10.
* a full pass over inputs of lengths 1,000, 2,000 and 3,000 calls the
  function 1,000 times. In a two-input map whose second input is shorter,
  the item taken from the first input in the final step is gone from it
  afterwards.
* strict=True (3.14+): equal lengths yield every result; a shorter later input
  raises ValueError naming "shorter", a longer later input raises naming
  "longer". Over three counting inputs of lengths 2, 10, 10 the items taken
  when it raises are 2, 3, 2, and over 10, 2, 10 they are 3, 2, 2: at most
  one more than the shortest from each.
* space: tracemalloc's peak while summing a two-stage map chain over
  range(1,000,000) is under 10 KB, while list() of one map over the same range
  peaks over 1 MB. These run serially, since xdist's I/O thread allocates
  while tracemalloc is tracing.
* a second pass over an exhausted map yields nothing. `map.__iter__()`
  returns the map itself and takes no item; `map.__next__()` takes one item
  from each of three counting inputs and calls the function once.
  `map.__getattribute__()` returns a bound method and raises AttributeError
  for a missing name.
* `map.__reduce__()` returns `(map, (function, *iterators))` holding the
  function and each input's iterator by identity, with m + 1 arguments for
  m = 1, 3 and 10, and takes no item and calls nothing. From 3.14 a strict
  map adds `True` as a third item and a non-strict map has two items.
  `copy.copy()` gives a distinct map over the same iterators, whose results
  alternate with the original's; `copy.deepcopy()` and a pickle round trip
  give one that does not advance the original. A map over a list iterator
  pickles the whole list: after all but one item of 1,000 and of 100,000 are
  taken, the restored iterator holds a list equal to the original at the same
  position, and the larger pickle is over 50x the smaller. A lambda created at
  module scope raises PicklingError; a local one raises AttributeError on 3.11
  to 3.13 and PicklingError from 3.14. A map over a generator raises
  TypeError.
* `map.__setstate__(state)` (3.14+) returns None, turns a non-strict map
  strict with True and a strict map non-strict with False. A strict map
  copied with `copy.copy()` or `copy.deepcopy()`, or pickled at every
  protocol from 0 to HIGHEST_PROTOCOL, raises ValueError for unequal lengths.
* Each dunder the audit gates for `map` on the running interpreter is named on
  the page as `map.__x__(`, and removing those mentions leaves it
  undocumented; a `filter.__x__()` mention does not stand in for it.
  `__getattribute__` is gated on 3.11 to 3.13 only, where `vars(map)` holds
  it, and `__setstate__` from 3.14.
* every fenced block runs in its own subprocess and asserts its own results,
  and a mutated assertion in one is asserted to fail.

Not settled here:

* The cost of the function and of each input's own `__next__` is the
  caller's; the page names it once and the tests hold both at O(1).
* The O(m) space of one next() is read from map_next's argument array; m is
  not varied in the allocation measurement.
* O(m) for `map.__reduce__()` is read from map_reduce, one tuple of m + 1
  stored references; the test counts the tuple's items, not its cost. O(1)
  for `map.__setstate__()` is one truth test of the state, which a strict
  map's `__reduce__` supplies as True for unpickling or copying to pass
  back; a state whose own truth test costs more is the caller's cost, as the
  function's is. O(1) for `map.__getattribute__()` is generic lookup of a
  name of fixed length, whatever the map holds; neither is timed. O(m) for
  `copy.copy()` follows from `__reduce__`: copy rebuilds the map as
  `map(function, *iterators)`, one `iter()` per iterator. What pickling or
  deep-copying the function and the iterators costs belongs to their own
  types; only the list iterator's case is measured.
* Not varied: element types (ints only), and the position of the shortest
  input beyond first and last except in the strict consumption test, which
  puts it in the middle of three.
"""

from __future__ import annotations

import copy
import operator
import pathlib
import pickle
import re
import subprocess
import sys
import textwrap
import tracemalloc
from collections.abc import Callable, Iterator
from typing import Any

import pytest

from scripts import audit_documentation as audit

PAGE = pathlib.Path(__file__).parent.parent / "docs" / "builtins" / "map.md"
EXPECTED_BLOCKS = 9


def peak_bytes(func: Callable[[], Any]) -> int:
    """Peak traced allocation while func runs."""
    tracemalloc.start()
    try:
        func()
        return tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()


def strict_map(function: Callable[..., Any], *iterables: Any) -> Iterator[Any]:
    """`map(..., strict=True)`, which the 3.11 signatures pyright checks against lack."""
    build: Any = map
    return build(function, *iterables, strict=True)


class Counting:
    """An iterable that records each `__iter__` and each item taken."""

    def __init__(self, count: int) -> None:
        self.count = count
        self.iter_calls = 0
        self.taken = 0

    def __iter__(self) -> Iterator[int]:
        self.iter_calls += 1
        return self._items()

    def _items(self) -> Iterator[int]:
        for i in range(self.count):
            self.taken += 1
            yield i


class TestBuildingReadsNothing:
    """`map(function, iterable, *iterables)` is O(m): one `iter()` per input,
    no item read and no call made."""

    def test_one_iter_per_input_and_no_items(self) -> None:
        inputs = [Counting(10), Counting(10), Counting(10)]
        calls: list[tuple[int, ...]] = []

        map(lambda *args: calls.append(args), *inputs)

        assert [i.iter_calls for i in inputs] == [1, 1, 1]
        assert [i.taken for i in inputs] == [0, 0, 0]
        assert calls == []

    def test_a_huge_input_is_not_read(self) -> None:
        calls: list[int] = []
        squares = map(lambda x: calls.append(x) or x * x, range(10**9))
        assert calls == []
        assert next(squares) == 0
        assert calls == [0]


class TestNextTakesOneItemPerInput:
    """`next()` on a map is O(m): one item from each input, then one call."""

    @pytest.mark.parametrize("m", [1, 3, 10])
    def test_items_taken_per_next_equal_the_inputs(self, m: int) -> None:
        inputs = [Counting(100) for _ in range(m)]
        calls = 0

        def total(*args: int) -> int:
            nonlocal calls
            calls += 1
            return sum(args)

        mapped = map(total, *inputs)
        assert next(mapped) == 0
        assert [i.taken for i in inputs] == [1] * m
        assert calls == 1
        assert next(mapped) == m
        assert [i.taken for i in inputs] == [2] * m
        assert calls == 2


class TestAFullPassStopsAtTheShortestInput:
    """Iterating to the end is O(n·m) plus n calls, n being the shortest
    input's length; when a later input ends, items already taken from the
    inputs before it in that step are discarded."""

    def test_the_function_runs_once_per_result(self) -> None:
        calls = 0

        def pick(a: int, b: int, c: int) -> int:
            nonlocal calls
            calls += 1
            return a

        results = list(map(pick, range(1_000), range(2_000), range(3_000)))
        assert len(results) == 1_000
        assert calls == 1_000

    def test_an_item_taken_before_a_later_input_ends_is_lost(self) -> None:
        longer = iter([1, 2, 3])
        pairs = list(map(lambda a, b: (a, b), longer, [10, 20]))

        assert pairs == [(1, 10), (2, 20)]
        assert list(longer) == [], "3 was taken in the final step and discarded"

    def test_a_second_pass_is_empty(self) -> None:
        doubled = map(lambda x: 2 * x, [1, 2, 3])
        assert list(doubled) == [2, 4, 6]
        assert list(doubled) == []


@pytest.mark.skipif(sys.version_info < (3, 14), reason="version: strict= is new in 3.14")
class TestStrict:
    """`map(..., strict=True)` (3.14+) raises ValueError when the inputs'
    lengths differ, and yields every result when they match."""

    @staticmethod
    def power(base: int, exp: int) -> int:
        return base**exp

    def test_equal_lengths_yield_every_result(self) -> None:
        assert list(strict_map(self.power, [2, 3], [5, 2])) == [32, 9]

    def test_a_shorter_later_input_raises(self) -> None:
        with pytest.raises(ValueError, match="shorter"):
            list(strict_map(self.power, [2, 3, 4], [5, 2]))

    def test_a_longer_later_input_raises(self) -> None:
        with pytest.raises(ValueError, match="longer"):
            list(strict_map(self.power, [2, 3], [5, 2, 1]))

    def test_finding_a_longer_input_takes_one_more_item_at_most(self) -> None:
        inputs = [Counting(2), Counting(10), Counting(10)]
        with pytest.raises(ValueError, match="argument 2 is longer"):
            list(strict_map(lambda *args: args, *inputs))

        assert [i.taken for i in inputs] == [2, 3, 2]

    def test_finding_a_shorter_input_takes_one_more_item_at_most(self) -> None:
        inputs = [Counting(10), Counting(2), Counting(10)]
        with pytest.raises(ValueError, match="argument 2 is shorter"):
            list(strict_map(lambda *args: args, *inputs))

        assert [i.taken for i in inputs] == [3, 2, 2]


@pytest.mark.serial
class TestSpace:
    """Iterating a map holds O(m), so a chain of maps over a stream builds no
    list; `list(map(...))` holds all n results."""

    def test_a_chain_of_maps_holds_no_list(self) -> None:
        def run() -> int:
            return sum(map(lambda x: x + 1, map(lambda x: x * x, range(1_000_000))))

        assert run() == sum(x * x + 1 for x in range(1_000_000))
        chain_peak = peak_bytes(run)
        list_peak = peak_bytes(lambda: list(map(lambda x: x, range(1_000_000))))

        assert chain_peak < 10_000, f"the map chain peaked at {chain_peak} bytes"
        assert list_peak > 1_000_000, f"list(map(...)) peaked at only {list_peak} bytes"


class TestDunderMethods:
    """Rows: `map.__iter__()` returns the map itself, `map.__next__()` is
    `next()`, and `map.__getattribute__(name)` is attribute lookup."""

    def test_iter_returns_the_map_and_takes_nothing(self) -> None:
        source = Counting(10)
        mapped = map(lambda x: x, source)

        assert map.__iter__(mapped) is mapped
        assert source.taken == 0

    def test_next_takes_one_item_per_input_and_makes_one_call(self) -> None:
        inputs = [Counting(100) for _ in range(3)]
        calls = 0

        def total(*args: int) -> int:
            nonlocal calls
            calls += 1
            return sum(args)

        mapped = map(total, *inputs)
        assert map.__next__(mapped) == 0
        assert [i.taken for i in inputs] == [1, 1, 1]
        assert calls == 1

    def test_getattribute_finds_the_bound_method(self) -> None:
        mapped = map(abs, [1, 2])

        found = map.__getattribute__(mapped, "__reduce__")
        assert found.__self__ is mapped
        assert found() == mapped.__reduce__()
        with pytest.raises(AttributeError):
            map.__getattribute__(mapped, "missing")


class TestCopyingAndPickling:
    """Row: `map.__reduce__()` - O(m); returns `(map, (function, *iterators))`
    holding them themselves, not copies; and the Copying and Pickling section."""

    @pytest.mark.parametrize("m", [1, 3, 10])
    def test_reduce_holds_the_function_and_every_iterator(self, m: int) -> None:
        inputs = [Counting(100) for _ in range(m)]
        calls: list[tuple[int, ...]] = []

        def record(*args: int) -> None:
            calls.append(args)

        iterators = [iter(i) for i in inputs]
        mapped = map(record, *iterators)

        reduced = mapped.__reduce__()

        assert len(reduced) == 2, "a non-strict map carries no state"
        cls, args = reduced
        assert cls is map
        assert len(args) == m + 1
        assert args[0] is record
        assert all(got is want for got, want in zip(args[1:], iterators, strict=True))
        assert [i.taken for i in inputs] == [0] * m
        assert calls == []

    def test_copy_shares_the_function_and_the_iterators(self) -> None:
        class Adder:
            calls = 0

            def __call__(self, a: int, b: int) -> int:
                self.calls += 1
                return a + b

        add = Adder()
        left, right = iter([1, 2, 3, 4]), iter([10, 20, 30, 40])
        sums = map(add, left, right)

        shallow = copy.copy(sums)

        assert shallow is not sums
        assert [next(sums), next(shallow), next(sums), next(shallow)] == [11, 22, 33, 44]
        assert shallow.__reduce__()[1][0] is add and add.calls == 4
        assert shallow.__reduce__()[1][1] is left
        assert shallow.__reduce__()[1][2] is right

    @pytest.mark.parametrize(
        "duplicate",
        [copy.deepcopy, lambda m: pickle.loads(pickle.dumps(m))],
        ids=["deepcopy", "pickle"],
    )
    def test_deepcopy_and_pickle_do_not_advance_the_original(
        self, duplicate: Callable[[Any], Any]
    ) -> None:
        sums = map(operator.add, iter([1, 2, 3, 4]), iter([10, 20, 30, 40]))
        assert next(sums) == 11

        twin = duplicate(sums)

        assert twin.__reduce__()[1][1] is not sums.__reduce__()[1][1]
        assert list(twin) == [22, 33, 44]
        assert list(sums) == [22, 33, 44]

    def test_a_list_iterator_pickles_its_whole_list(self) -> None:
        def pickled_after_taking_all_but_one(size: int) -> int:
            items = list(range(2_000, 2_000 + size))
            mapped = map(abs, iter(items))
            for _ in range(size - 1):
                next(mapped)
            data = pickle.dumps(mapped)
            restored_iterator = pickle.loads(data).__reduce__()[1][1]
            _, (restored_list,), position = restored_iterator.__reduce__()
            assert restored_list == items and position == size - 1
            return len(data)

        small = pickled_after_taking_all_but_one(1_000)
        large = pickled_after_taking_all_but_one(100_000)

        assert large > small * 50, f"{small} vs {large} bytes for 100x the list"

    def test_a_module_level_lambda_cannot_be_pickled(self) -> None:
        with pytest.raises(pickle.PicklingError, match="lambda"):
            pickle.dumps(map(MODULE_LEVEL_LAMBDA, [1, 2]))

    def test_a_local_lambda_cannot_be_pickled(self) -> None:
        # _pickle.c raises AttributeError for a local object to 3.13, PicklingError from 3.14.0.
        expected = pickle.PicklingError if sys.version_info >= (3, 14) else AttributeError
        with pytest.raises(expected, match="lambda"):
            pickle.dumps(map(lambda x: x, [1, 2]))

    def test_a_map_over_a_generator_cannot_be_pickled(self) -> None:
        with pytest.raises(TypeError, match="generator"):
            pickle.dumps(map(abs, (x for x in [1, 2])))


# The Copying and Pickling section says a lambda function does not pickle.
MODULE_LEVEL_LAMBDA = lambda x: x  # noqa: E731


@pytest.mark.skipif(sys.version_info < (3, 14), reason="version: strict= is new in 3.14")
class TestStrictSurvivesCopying:
    """Rows: `map.__reduce__()` adds `True` for a strict map, and
    `map.__setstate__(state)` (3.14+) sets the strict flag, so a copied or
    unpickled strict map stays strict."""

    def test_reduce_carries_the_strict_flag(self) -> None:
        left, right = iter([2, 3]), iter([5, 2])
        reduced = strict_map(pow, left, right).__reduce__()

        assert len(reduced) == 3
        cls, (function, first, second), flag = reduced
        assert cls is map and function is pow
        assert first is left and second is right
        assert flag is True

    def test_setstate_sets_and_clears_the_flag(self) -> None:
        lenient: Any = map(pow, [2, 3, 4], [5, 2])
        assert lenient.__setstate__(True) is None
        with pytest.raises(ValueError, match="shorter"):
            list(lenient)

        checked: Any = strict_map(pow, [2, 3, 4], [5, 2])
        checked.__setstate__(False)
        assert list(checked) == [32, 9]
        assert len(checked.__reduce__()) == 2

    @pytest.mark.parametrize(
        "duplicate",
        [copy.copy, copy.deepcopy]
        + [
            (lambda p: lambda m: pickle.loads(pickle.dumps(m, protocol=p)))(protocol)
            for protocol in range(pickle.HIGHEST_PROTOCOL + 1)
        ],
        ids=["copy", "deepcopy"]
        + [f"pickle-{protocol}" for protocol in range(pickle.HIGHEST_PROTOCOL + 1)],
    )
    def test_a_copied_or_unpickled_strict_map_is_strict(
        self, duplicate: Callable[[Any], Any]
    ) -> None:
        twin = duplicate(strict_map(pow, [2, 3, 4], [5, 2]))

        with pytest.raises(ValueError, match="shorter"):
            list(twin)


class TestEveryDunderHasItsOwnMention:
    """Each dunder the audit gates for `map` is covered by the page only
    through its own `map.__x__(` mention, not by another class's."""

    def test_map_is_gated_for_every_dunder_it_defines(self) -> None:
        expected = {"__iter__", "__next__", "__reduce__"}
        if sys.version_info < (3, 14):
            expected.add("__getattribute__")
        else:
            expected.add("__setstate__")

        assert "builtins.map" in audit.DUNDER_MODULES
        assert audit.audited_dunders(map) == expected

    @pytest.mark.parametrize("dunder", sorted(audit.audited_dunders(map)))
    def test_the_page_covers_it_only_through_its_own_mention(self, dunder: str) -> None:
        name = f"builtins.map.{dunder}"
        text = PAGE.read_text(encoding="utf-8")
        removed = text.replace(f"`map.{dunder}(", "`removed(")

        assert removed != text, f"map.{dunder}() is not on the map page"
        assert audit.documents_name(text, "builtins", name, dedicated=True)
        assert not audit.documents_name(removed, "builtins", name, dedicated=True)
        # Another class's dunder does not stand in for it.
        assert not audit.documents_name(f"`filter.{dunder}()`", "builtins", name, dedicated=True)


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
        line, source = next((n, s) for n, s in _blocks() if "assert list(longer) == []" in s)
        mutated = source.replace("assert list(longer) == []", "assert list(longer) == [3]", 1)

        assert mutated != source, f"the mutation matched nothing in {PAGE.name}:{line}"
        assert _run_block(mutated, tmp_path).returncode != 0
