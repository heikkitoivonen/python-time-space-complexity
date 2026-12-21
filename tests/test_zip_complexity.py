"""Tests for docs/builtins/zip.md.

The table's bounds are read from zip_new, zip_next, zip_reduce and
zip_setstate in Python/bltinmodule.c. zip_new calls PyObject_GetIter once per
iterable into a k-tuple and makes a k-tuple of None as its result holder.
zip_next takes one item from each stored iterator in order, refilling that
held tuple when its reference count is 1 and building a new k-tuple otherwise,
and returns at the first iterator that ends. With `strict=True`, when an input
other than the first ends it raises ValueError naming it as shorter, and when
the first ends it tries each later input in turn for one more item and raises
ValueError naming the first that yields one as longer. zip_reduce returns
`(type, ittuple)`, the stored iterator tuple itself, adding `True` when the
zip is strict, and zip_setstate sets the strict flag from the state's truth.
The v3.11.18, v3.12.12, v3.13.11, v3.14.2 and v3.15.3 tags do the same; to
3.13 the reuse test is `Py_REFCNT(result) == 1`, from 3.14
`_PyObject_IsUniquelyReferenced`.

Every row's behaviour is settled by observation: counting `__iter__` calls
and items taken, the identity of the tuples `next()` and `__reduce__()`
return, and the held result tuple that `gc.get_referents()` reaches. No row
needs a stopwatch.

Measurement scope:

* building: three counting inputs each get one `__iter__` call and give no
  item; a zip over two ranges of 10**9 items returns their first pair.
* `zip.__iter__()` returns the zip itself and takes no item. `zip.__next__()`
  takes one item from each of 1, 3 and 10 inputs, in argument order.
* tuple reuse: over 2,000 steps whose result is dropped, `next()` returns the
  zip's held tuple every time, and the held tuple's id() does not change. A
  tuple the caller still holds is not changed by the next step, which returns
  a different one, and once released it is returned again. Inside
  `for a, b in zip(...)` over 2,000 pairs the held tuple keeps its id() and
  carries each step's items.
  `list(zip(...))` over 2,000 pairs holds 2,000 distinct tuples.
* a full pass over inputs of lengths 10, 5, 10 takes 6, 5, 5 items: one item
  of the first input is taken and lost. Lengths 5, 10, 10 take 5, 5, 5.
* strict=True: equal lengths yield every tuple. With lengths 3, 2 and 2, 3,
  both full tuples come from next() before the call that raises. Lengths
  3, 2 and 2, 3 raise
  ValueError with "argument 2 is shorter than argument 1" and "argument 2 is
  longer than argument 1", and 2, 2, 3 and 3, 3, 2 name "arguments 1-2". Over
  three counting inputs the items taken when it raises are 2, 3, 2 for
  lengths 2, 10, 10, 3, 2, 2 for 10, 2, 10 and 2, 2, 3 for 2, 2, 10: at most
  one more than the shortest from each.
* `zip.__getattribute__()` returns a bound method and raises AttributeError
  for a missing name.
* `zip.__reduce__()` returns `(zip, iterators)` for 1, 3, 10 and 10,000
  inputs, where `iterators` holds each input's iterator by identity and is
  the same tuple object on every call; it takes no item. `zip()` reduces to
  `(zip, ())`. `copy.copy()` calls `__iter__` once on each of three
  iterators and gives a distinct zip over them, whose tuples alternate with
  the original's; `copy.deepcopy()` and a pickle round trip give one that does
  not advance the original. A zip over a list iterator pickles the whole list:
  after all but one item of 1,000 and of 100,000 are taken, the restored
  iterator holds a list equal to the original at the same position, and the
  larger pickle is over 50x the smaller. A zip over a generator raises
  TypeError.
* `zip.__setstate__(state)` returns None, turns a non-strict zip strict with
  True or 1 and a strict zip non-strict with False or []. A strict zip copied
  with `copy.copy()` or `copy.deepcopy()`, or pickled at every protocol from 0
  to HIGHEST_PROTOCOL, raises ValueError for unequal lengths.
* Each dunder the audit gates for `zip` on the running interpreter is named on
  the page as `zip.__x__(`, and removing those mentions leaves it
  undocumented; a `map.__x__()` mention does not stand in for it.
  `__getattribute__` is gated on 3.11 to 3.13 only, where `vars(zip)` holds
  it.
* Every block on the page runs in its own interpreter and working directory.
  Two blocks contrast lazy iteration with `list(zip(...))` over ranges of
  10**9 items, which as printed would build a billion pairs; the test runs
  them with 10**4 in place of 10**9, asserting the substitution changed each
  one, and every other block as the page prints it. The runner is checked by
  unbinding `condition` in the iterator-efficiency block.

Not settled here:

* O(1) for `zip.__setstate__()` is one truth test of the state, which a strict
  zip's `__reduce__` supplies as True; a state whose own truth test costs more
  is the caller's cost. O(1) for `zip.__getattribute__()` is generic lookup of
  a name of fixed length, whatever the zip holds. Neither is timed. What
  pickling or deep-copying the iterators costs belongs to their own types;
  only the list iterator's case is measured.
* The O(k) space of one `next()` is the k-tuple zip_next builds when the held
  one is shared; it is not measured by allocation, and neither is the O(n·k)
  of `list(zip(...))`, beyond counting its distinct tuples.
* The O(...) comments beside each operation in the page's other examples, and
  the memory the 10**9 blocks would use as printed.
* Not varied: element types (ints and strings only), and the position of the
  input that runs out beyond those listed above.
"""

from __future__ import annotations

import copy
import gc
import pathlib
import pickle
import sys
from collections.abc import Callable, Iterator
from typing import Any

import pytest

from scripts import audit_documentation as audit
from tests.page_examples import DOCS, python_blocks, run_block

PAGE = DOCS / "builtins" / "zip.md"
EXPECTED_BLOCKS = 21
EXPECTED_SCALED_BLOCKS = 2


def _scaled(source: str) -> str:
    return source.replace("10**9", "10**4")


class Counting:
    """An iterable that records each `__iter__` and each item taken."""

    def __init__(self, count: int, log: list[int] | None = None, name: int = 0) -> None:
        self.count = count
        self.iter_calls = 0
        self.taken = 0
        self.log = log
        self.name = name

    def __iter__(self) -> Iterator[int]:
        self.iter_calls += 1
        return self._items()

    def _items(self) -> Iterator[int]:
        for i in range(self.count):
            self.taken += 1
            if self.log is not None:
                self.log.append(self.name)
            yield i


class CountingIterator:
    """An iterator over range(count) that records each `__iter__` call."""

    def __init__(self, count: int) -> None:
        self.items = iter(range(count))
        self.iter_calls = 0

    def __iter__(self) -> CountingIterator:
        self.iter_calls += 1
        return self

    def __next__(self) -> int:
        return next(self.items)


def held_tuple(zipped: zip[Any]) -> tuple[Any, ...]:
    """The result tuple the zip keeps between steps, reached through the GC."""
    iterators = zipped.__reduce__()[1]
    held = [ref for ref in gc.get_referents(zipped) if ref is not iterators]
    assert len(held) == 1 and isinstance(held[0], tuple)
    return held[0]


def strict_zip(*iterables: Any) -> Iterator[tuple[Any, ...]]:
    return zip(*iterables, strict=True)


class TestBuildingReadsNothing:
    """Row: `zip(*iterables, strict=False)` - O(k): one `iter()` per iterable,
    no item taken."""

    def test_one_iter_per_input_and_no_items(self) -> None:
        inputs = [Counting(10), Counting(10), Counting(10)]

        zip(*inputs, strict=False)

        assert [i.iter_calls for i in inputs] == [1, 1, 1]
        assert [i.taken for i in inputs] == [0, 0, 0]

    def test_a_huge_input_yields_its_first_pair(self) -> None:
        pairs = zip(range(10**9), range(10**9, 2 * 10**9), strict=False)

        assert next(pairs) == (0, 10**9)


class TestIterAndNext:
    """Rows: `zip.__iter__()` returns the zip itself, and `zip.__next__()`
    takes one item from each input in order."""

    def test_iter_returns_the_zip_and_takes_nothing(self) -> None:
        source = Counting(10)
        zipped = zip(source)

        assert zip.__iter__(zipped) is zipped
        assert source.taken == 0

    @pytest.mark.parametrize("k", [1, 3, 10])
    def test_next_takes_one_item_per_input_in_order(self, k: int) -> None:
        log: list[int] = []
        inputs = [Counting(100, log, name) for name in range(k)]
        zipped = zip(*inputs, strict=False)

        assert zip.__next__(zipped) == (0,) * k
        assert log == list(range(k))
        assert next(zipped) == (1,) * k
        assert log == list(range(k)) * 2


class TestTupleReuse:
    """Row: `zip.__next__()` refills the one tuple the zip keeps instead of
    building a new one whenever the caller has let go of it. The kept tuple
    stays alive inside the zip, so its id() is stable while it is kept."""

    def test_a_dropped_tuple_is_refilled(self) -> None:
        zipped = zip(range(2_000, 4_000), range(2_000), strict=False)
        kept_id = id(held_tuple(zipped))

        reused = [
            next(zipped) is held_tuple(zipped) and id(held_tuple(zipped)) == kept_id
            for _ in range(2_000)
        ]

        assert all(reused)

    def test_a_held_tuple_is_left_alone_until_released(self) -> None:
        zipped = zip(range(2_000, 2_010), range(10), strict=False)
        kept_id = id(held_tuple(zipped))
        kept = next(zipped)
        assert id(kept) == kept_id

        second = next(zipped)

        assert second is not kept
        assert kept == (2_000, 0)
        assert second == (2_001, 1)
        del kept
        third = next(zipped)
        assert id(third) == kept_id, "released, the kept tuple is refilled again"
        assert third == (2_002, 2) and second == (2_001, 1)

    def test_an_unpacking_loop_refills_one_tuple(self) -> None:
        zipped = zip(range(2_000, 4_000), range(2_000), strict=False)
        kept_id = id(held_tuple(zipped))
        steps = 0

        for a, b in zipped:
            assert id(held_tuple(zipped)) == kept_id
            assert held_tuple(zipped) == (a, b)
            steps += 1

        assert steps == 2_000

    def test_a_list_holds_a_tuple_per_step(self) -> None:
        pairs = list(zip(range(2_000, 4_000), range(2_000), strict=False))

        assert len({id(pair) for pair in pairs}) == 2_000
        assert pairs[0] == (2_000, 0) and pairs[-1] == (3_999, 1_999)


class TestAFullPassStopsAtTheShortestInput:
    """Row: iterating a `zip` to the end is O(n·k), stopping at the first
    input that runs out without yielding the items taken before it in that
    step; and the page's example of putting the shortest input first."""

    def test_a_later_input_ending_loses_an_earlier_item(self) -> None:
        inputs = [Counting(10), Counting(5), Counting(10)]

        assert len(list(zip(*inputs, strict=False))) == 5
        assert [i.taken for i in inputs] == [6, 5, 5]

    def test_the_shortest_input_first_loses_nothing(self) -> None:
        inputs = [Counting(5), Counting(10), Counting(10)]

        assert len(list(zip(*inputs, strict=False))) == 5
        assert [i.taken for i in inputs] == [5, 5, 5]

    def test_a_second_pass_is_empty(self) -> None:
        pairs = zip([1, 2], "ab", strict=False)

        assert list(pairs) == [(1, "a"), (2, "b")]
        assert list(pairs) == []


class TestStrict:
    """Row: iterating a `zip(..., strict=True)` to the end raises ValueError
    naming the argument that is shorter or longer, taking at most one more
    item from each input."""

    def test_equal_lengths_yield_every_tuple(self) -> None:
        assert list(strict_zip([1, 2], "ab", [3, 4])) == [(1, "a", 3), (2, "b", 4)]

    @pytest.mark.parametrize(
        ("lengths", "message"),
        [
            ((3, 2), "zip() argument 2 is shorter than argument 1"),
            ((2, 3), "zip() argument 2 is longer than argument 1"),
            ((3, 3, 2), "zip() argument 3 is shorter than arguments 1-2"),
            ((2, 2, 3), "zip() argument 3 is longer than arguments 1-2"),
        ],
    )
    def test_the_error_names_the_argument(self, lengths: tuple[int, ...], message: str) -> None:
        with pytest.raises(ValueError) as caught:
            list(strict_zip(*(range(n) for n in lengths)))

        assert str(caught.value) == message

    @pytest.mark.parametrize(
        ("first", "second", "message"),
        [
            ([1, 2, 3], "ab", "zip() argument 2 is shorter than argument 1"),
            ("ab", [1, 2, 3], "zip() argument 2 is longer than argument 1"),
        ],
    )
    def test_every_full_tuple_comes_before_the_error(
        self, first: Any, second: Any, message: str
    ) -> None:
        checked = strict_zip(first, second)

        assert next(checked) == (first[0], second[0])
        assert next(checked) == (first[1], second[1])
        with pytest.raises(ValueError) as caught:
            next(checked)
        assert str(caught.value) == message

    @pytest.mark.parametrize(
        ("lengths", "taken"),
        [
            ((2, 10, 10), [2, 3, 2]),
            ((10, 2, 10), [3, 2, 2]),
            ((2, 2, 10), [2, 2, 3]),
        ],
    )
    def test_finding_out_takes_one_more_item_at_most(
        self, lengths: tuple[int, ...], taken: list[int]
    ) -> None:
        inputs = [Counting(n) for n in lengths]
        with pytest.raises(ValueError):
            list(strict_zip(*inputs))

        assert [i.taken for i in inputs] == taken


class TestGetattribute:
    """Row: `zip.__getattribute__(name)` is attribute lookup."""

    def test_getattribute_finds_the_bound_method(self) -> None:
        zipped = zip([1, 2], [3, 4], strict=False)

        found = zip.__getattribute__(zipped, "__reduce__")
        assert found.__self__ is zipped
        assert found() == zipped.__reduce__()
        with pytest.raises(AttributeError):
            zip.__getattribute__(zipped, "missing")


class TestCopyingAndPickling:
    """Row: `zip.__reduce__()` - O(1); returns `(zip, iterators)`, the zip's own
    tuple of iterators, not a copy; and the Copying and Pickling section."""

    @pytest.mark.parametrize("k", [1, 3, 10, 10_000])
    def test_reduce_returns_the_zips_own_iterator_tuple(self, k: int) -> None:
        inputs = [Counting(100) for _ in range(k)]
        iterators = [iter(i) for i in inputs]
        zipped = zip(*iterators, strict=False)

        reduced = zipped.__reduce__()

        assert len(reduced) == 2, "a non-strict zip carries no state"
        cls, args = reduced
        assert cls is zip
        assert len(args) == k
        assert all(got is want for got, want in zip(args, iterators, strict=True))
        assert zipped.__reduce__()[1] is args, "a second call returns the same tuple"
        assert all(i.taken == 0 for i in inputs)

    def test_an_empty_zip_reduces_to_no_iterators(self) -> None:
        assert zip().__reduce__() == (zip, ())

    def test_copy_calls_iter_once_on_each_shared_iterator(self) -> None:
        iterators = [CountingIterator(10) for _ in range(3)]
        zipped = zip(*iterators, strict=False)
        assert [i.iter_calls for i in iterators] == [1, 1, 1]

        shallow = copy.copy(zipped)

        assert shallow is not zipped
        assert [i.iter_calls for i in iterators] == [2, 2, 2]
        assert all(
            got is want for got, want in zip(shallow.__reduce__()[1], iterators, strict=True)
        )
        assert [next(zipped), next(shallow), next(zipped)] == [(0, 0, 0), (1, 1, 1), (2, 2, 2)]

    @pytest.mark.parametrize(
        "duplicate",
        [copy.deepcopy, lambda z: pickle.loads(pickle.dumps(z))],
        ids=["deepcopy", "pickle"],
    )
    def test_deepcopy_and_pickle_do_not_advance_the_original(
        self, duplicate: Callable[[Any], Any]
    ) -> None:
        pairs = zip(iter([1, 2, 3, 4]), iter([10, 20, 30, 40]), strict=False)
        assert next(pairs) == (1, 10)

        twin = duplicate(pairs)

        assert twin.__reduce__()[1][0] is not pairs.__reduce__()[1][0]
        assert list(twin) == [(2, 20), (3, 30), (4, 40)]
        assert list(pairs) == [(2, 20), (3, 30), (4, 40)]

    def test_a_list_iterator_pickles_its_whole_list(self) -> None:
        def pickled_after_taking_all_but_one(size: int) -> int:
            items = list(range(2_000, 2_000 + size))
            zipped = zip(iter(items))
            for _ in range(size - 1):
                next(zipped)
            data = pickle.dumps(zipped)
            restored_iterator = pickle.loads(data).__reduce__()[1][0]
            _, (restored_list,), position = restored_iterator.__reduce__()
            assert restored_list == items and position == size - 1
            return len(data)

        small = pickled_after_taking_all_but_one(1_000)
        large = pickled_after_taking_all_but_one(100_000)

        assert large > small * 50, f"{small} vs {large} bytes for 100x the list"

    def test_a_zip_over_a_generator_cannot_be_pickled(self) -> None:
        with pytest.raises(TypeError, match="generator"):
            pickle.dumps(zip((x for x in [1, 2]), [3, 4], strict=False))


class TestStrictSurvivesCopying:
    """Rows: `zip.__reduce__()` adds `True` for a strict zip, and
    `zip.__setstate__(state)` sets the strict flag from the truth of the
    state, so a copied or unpickled strict zip stays strict."""

    def test_reduce_carries_the_strict_flag(self) -> None:
        left, right = iter([2, 3]), iter([5, 2])
        reduced = strict_zip(left, right).__reduce__()

        assert len(reduced) == 3
        cls, (first, second), flag = reduced
        assert cls is zip
        assert first is left and second is right
        assert flag is True

    @pytest.mark.parametrize("state", [True, 1])
    def test_setstate_sets_the_flag(self, state: object) -> None:
        lenient: Any = zip([2, 3, 4], [5, 2], strict=False)

        assert lenient.__setstate__(state) is None
        with pytest.raises(ValueError, match="shorter"):
            list(lenient)

    @pytest.mark.parametrize("state", [False, []])
    def test_setstate_clears_the_flag(self, state: object) -> None:
        checked: Any = strict_zip([2, 3, 4], [5, 2])

        assert checked.__setstate__(state) is None
        assert len(checked.__reduce__()) == 2
        assert list(checked) == [(2, 5), (3, 2)]

    @pytest.mark.parametrize(
        "duplicate",
        [copy.copy, copy.deepcopy]
        + [
            (lambda p: lambda z: pickle.loads(pickle.dumps(z, protocol=p)))(protocol)
            for protocol in range(pickle.HIGHEST_PROTOCOL + 1)
        ],
        ids=["copy", "deepcopy"]
        + [f"pickle-{protocol}" for protocol in range(pickle.HIGHEST_PROTOCOL + 1)],
    )
    def test_a_copied_or_unpickled_strict_zip_is_strict(
        self, duplicate: Callable[[Any], Any]
    ) -> None:
        twin = duplicate(strict_zip([2, 3, 4], [5, 2]))

        with pytest.raises(ValueError, match="shorter"):
            list(twin)


class TestEveryDunderHasItsOwnMention:
    """Each dunder the audit gates for `zip` is covered by the page only
    through its own `zip.__x__(` mention, not by another class's."""

    def test_zip_is_gated_for_every_dunder_it_defines(self) -> None:
        expected = {"__iter__", "__next__", "__reduce__", "__setstate__"}
        if sys.version_info < (3, 14):
            expected.add("__getattribute__")

        assert {"builtins", "builtins.zip"} & audit.DUNDER_MODULES
        assert audit.audited_dunders(zip) == expected

    @pytest.mark.parametrize("dunder", sorted(audit.audited_dunders(zip)))
    def test_the_page_covers_it_only_through_its_own_mention(self, dunder: str) -> None:
        name = f"builtins.zip.{dunder}"
        text = PAGE.read_text(encoding="utf-8")
        removed = text.replace(f"`zip.{dunder}(", "`removed(")

        assert removed != text, f"zip.{dunder}() is not on the zip page"
        assert audit.documents_name(text, "builtins", name, dedicated=True)
        assert not audit.documents_name(removed, "builtins", name, dedicated=True)
        # Another class's dunder does not stand in for it.
        assert not audit.documents_name(f"`map.{dunder}()`", "builtins", name, dedicated=True)


class TestDocumentedExamples:
    def test_the_page_has_the_expected_blocks(self) -> None:
        assert len(python_blocks(PAGE)) == EXPECTED_BLOCKS

    def test_the_scaled_blocks_are_the_billion_item_ones(self) -> None:
        scaled = [line for line, source in python_blocks(PAGE) if _scaled(source) != source]

        assert len(scaled) == EXPECTED_SCALED_BLOCKS, scaled

    def test_every_block_runs(self, tmp_path: pathlib.Path) -> None:
        failures: list[str] = []
        for line, source in python_blocks(PAGE):
            workdir = tmp_path / f"block{line}"
            workdir.mkdir()
            result = run_block(_scaled(source), workdir)
            if result.returncode != 0:
                failures.append(f"{PAGE.name}:{line}\n{result.stderr.strip()}")

        assert not failures, "\n\n".join(failures)

    def test_the_runner_catches_a_broken_block(self, tmp_path: pathlib.Path) -> None:
        source = next(s for _, s in python_blocks(PAGE) if "def condition(a, b):" in s)
        broken = source.replace("def condition(a, b):", "def unused(a, b):", 1)

        assert broken != source
        assert run_block(broken, tmp_path).returncode != 0
