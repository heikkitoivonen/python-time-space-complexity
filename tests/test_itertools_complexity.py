"""Tests for docs/stdlib/itertools.md.

Most rows are claims about how many items a step takes from its input and what
an iterator keeps, so most tests count pulls on an instrumented source or read
the traced bytes an iterator holds. Neither needs a tolerance beyond a size
ratio.

Measurement scope:

* One `next()` that is not O(1) is counted, not timed: 901 pulls to reach the
  item at position 900 for `filterfalse()`, `compress()`, `dropwhile()`,
  `islice()` and `groupby()`, and 1,000 empty inputs opened by one step of
  `chain()`.
* A single `permutations()` step is timed at its last call, where every
  position rolls over: 10,000 and 1,000,000 items at r = 1, and on 3.11 to 3.13,
  where `__setstate__` can place the iterator there, r = 4 and 1,024 at 50,000
  items. The first shows the n factor and the second the r factor.
* Space in k is the traced bytes held at 1,000 and 100,000 empty inputs;
  `batched()` is the traced peak of a batch of 1,000,000 slots over two items.
* Copies are priced by the traced bytes a copy adds: with 100,000 stored items
  for the O(1), O(k) and O(r) rows, and at two sizes for `zip_longest()`,
  `product()`, the combinatoric r and the `permutations()` n.
* Pickles are priced by their length at 5,000 and 50,000 items, or 500 and 5,000
  buffered ones for `tee()`.
* The copying and pickling rows hold on 3.11 to 3.13 only. A run on 3.14 or
  later skips their tests and checks the `TypeError` instead, at every protocol.

Not settled here:

* "Infinite counter" for `count()` and the unbounded `repeat(obj)`. A test can
  only ever show that a prefix is produced without the iterator ending, which
  TestCreatingIterators does; it cannot show the absence of an end.
* The Version Notes for Python 2.6 and "Python 3.x: All modern functions
  available" are about versions older than 3.11, the oldest supported.
  The 3.10 and 3.12 entries are covered by TestVersionedAdditions, and the 3.14
  entry by TestCopyingAndPickling.
* `__setstate__()` is measured through `copy.copy()`, which calls it with the
  state from `__reduce__()`. `tee.__setstate__()`, which `copy.copy()` does not
  reach, stores one reference and one index
  (v3.13.18:Modules/itertoolsmodule.c, tee_setstate).
* Pickling an iterator from `tee()` recurses once per 57 buffered items, so on
  3.11 to 3.13 a long buffer can raise `RecursionError`. The page prices the
  pickles that succeed.
* `copy.deepcopy()` has no bound on the page: `product()` stores a repeated input
  once, but a deep copy walks a stored tuple of integers once per repeat.
* Subclasses of the iterator types, and the free-threaded build, whose steps
  take a lock, are not covered.
"""

import copy
import io
import itertools
import math
import operator
import pickle
import sys
import time
import tracemalloc
import types
import warnings
from collections import deque
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

PROJECT_ROOT = Path(__file__).parent.parent
ITERTOOLS_PAGE = PROJECT_ROOT / "docs" / "stdlib" / "itertools.md"

ITERATORS: dict[str, Callable[[], Any]] = {
    "accumulate": lambda: itertools.accumulate([1, 2, 3]),
    "chain": lambda: itertools.chain([1, 2], [3]),
    "combinations": lambda: itertools.combinations("abc", 2),
    "combinations_with_replacement": lambda: itertools.combinations_with_replacement("abc", 2),
    "compress": lambda: itertools.compress("abc", [1, 1, 1]),
    "count": lambda: itertools.count(5),
    "cycle": lambda: itertools.cycle("abc"),
    "dropwhile": lambda: itertools.dropwhile(bool, [0, 1, 2]),
    "filterfalse": lambda: itertools.filterfalse(None, [0, "", ()]),
    "group": lambda: next(itertools.groupby("aaa"))[1],
    "groupby": lambda: itertools.groupby("abc"),
    "islice": lambda: itertools.islice("abc", 3),
    "pairwise": lambda: itertools.pairwise("abcd"),
    "permutations": lambda: itertools.permutations("abc", 2),
    "product": lambda: itertools.product("ab", "cd"),
    "repeat": lambda: itertools.repeat("a", 3),
    "starmap": lambda: itertools.starmap(max, [(1, 2), (3, 4), (5, 6)]),
    "takewhile": lambda: itertools.takewhile(bool, [1, 2, 3]),
    "tee": lambda: itertools.tee("abc")[0],
    "zip_longest": lambda: itertools.zip_longest("abc", "d"),
}
if sys.version_info >= (3, 12):
    ITERATORS["batched"] = lambda: itertools.batched("abcdef", 2)  # type: ignore[reportAttributeAccessIssue]
NEVER_COPYABLE = {"batched", "pairwise"}

copies_until_314 = pytest.mark.skipif(
    sys.version_info >= (3, 14), reason="version: 3.14 removed copying and pickling"
)


class CountingSource:
    """An iterable that records how many items have been pulled from it.

    Laziness and eager copying are the page's central space claims, and both
    are visible as a pull count -- no stopwatch and no tolerance.
    """

    def __init__(self, size: int) -> None:
        self.size = size
        self.pulled = 0

    def __iter__(self) -> Iterator[int]:
        for value in range(self.size):
            self.pulled += 1
            yield value


def held_bytes(build, drive) -> int:
    """Bytes still held after driving an iterator, measured before releasing it.

    The reading has to be taken while the object is still alive. Sampled
    after the last reference goes, every answer is zero.
    """
    tracemalloc.start()
    try:
        base = tracemalloc.get_traced_memory()[0]
        iterators = build()
        drive(iterators)
        held = tracemalloc.get_traced_memory()[0] - base
        del iterators
        return held
    finally:
        tracemalloc.stop()


class TestCreatingIterators:
    """docs/stdlib/itertools.md: the Creating Iterators table."""

    def test_count_yields_without_holding_what_it_produced(self) -> None:
        counter = itertools.count(0, 1)

        assert [next(counter) for _ in range(5)] == [0, 1, 2, 3, 4]
        # O(1) space: the object carries a running value, not a history.
        assert sys.getsizeof(counter) == sys.getsizeof(itertools.count(0, 1))

    def test_count_honours_start_and_step(self) -> None:
        assert list(itertools.islice(itertools.count(10, 3), 4)) == [10, 13, 16, 19]

    def test_repeat_hands_back_the_same_object_every_time(self) -> None:
        """O(1) space: repeat stores one reference, not `times` of them."""
        sentinel = object()
        repeated = list(itertools.repeat(sentinel, 1_000))

        assert len(repeated) == 1_000
        assert all(item is sentinel for item in repeated)

        endless = list(itertools.islice(itertools.repeat(sentinel), 1_000))
        assert len(endless) == 1_000
        assert all(item is sentinel for item in endless)

    def test_cycle_caches_the_input_as_it_goes(self) -> None:
        """O(n) space, "stores copy of iterable" -- and it is lazy about it."""
        source = CountingSource(3)
        cycled = itertools.cycle(source)

        assert source.pulled == 0, "cycle does not read its input at construction"

        first = [next(cycled) for _ in range(3)]
        after_first_pass = source.pulled
        second = [next(cycled) for _ in range(3)]

        assert first == [0, 1, 2]
        assert after_first_pass == 3, "the first pass comes from the source"
        assert second == [0, 1, 2]
        assert source.pulled == 3, "the second pass comes from cycle's own copy"

    def test_accumulate_is_linear_and_keeps_only_the_running_total(self) -> None:
        source = CountingSource(1_000)
        running = itertools.accumulate(source)

        assert next(running) == 0
        assert source.pulled == 1, "one item in, one item out"

        assert list(itertools.accumulate([1, 2, 3, 4])) == [1, 3, 6, 10]
        assert list(itertools.accumulate([1, 2, 3, 4], lambda a, b: a * b)) == [1, 2, 6, 24]


class TestFilteringIterators:
    """docs/stdlib/itertools.md: the Filtering Iterators table, all O(1) space.

    Every row is a claim that the function holds nothing but the item it is
    handing back, which shows up as pulling exactly one source item per output.
    """

    @pytest.mark.parametrize(
        ("name", "build"),
        [
            ("filterfalse", lambda it: itertools.filterfalse(lambda x: False, it)),
            ("compress", lambda it: itertools.compress(it, itertools.repeat(1))),
            ("takewhile", lambda it: itertools.takewhile(lambda x: True, it)),
            ("dropwhile", lambda it: itertools.dropwhile(lambda x: False, it)),
            ("islice", lambda it: itertools.islice(it, None)),
        ],
    )
    def test_one_item_in_one_item_out(self, name: str, build) -> None:
        source = CountingSource(1_000)
        produced = build(iter(source))

        assert next(produced) == 0
        assert source.pulled == 1, f"{name} should not read ahead of what it yields"

    def test_filterfalse_keeps_what_the_predicate_rejects(self) -> None:
        """The page's example named the result `even` and listed odd values."""
        data = [1, 2, 3, 4, 5, 6, 7, 8, 9]

        assert list(itertools.filterfalse(lambda x: x % 2 == 0, data)) == [1, 3, 5, 7, 9]

    def test_takewhile_and_dropwhile_split_at_the_same_point(self) -> None:
        data = [1, 2, 3, 4, 5, 6, 7, 8, 9]

        assert list(itertools.takewhile(lambda x: x < 5, data)) == [1, 2, 3, 4]
        assert list(itertools.dropwhile(lambda x: x < 5, data)) == [5, 6, 7, 8, 9]

    def test_takewhile_stops_at_the_first_failure_without_reading_on(self) -> None:
        source = CountingSource(1_000)
        taken = list(itertools.takewhile(lambda x: x < 3, source))

        assert taken == [0, 1, 2]
        assert source.pulled == 4, "three taken plus the one that ended it"

    def test_compress_follows_the_mask(self) -> None:
        assert list(itertools.compress("ABCDEF", [1, 0, 1, 0, 1, 1])) == ["A", "C", "E", "F"]

    def test_islice_consumes_and_discards_the_skipped_prefix(self) -> None:
        """O(n) total, not O(stop - start): the prefix is pulled and dropped."""
        source = CountingSource(1_000)
        sliced = itertools.islice(source, 900, 905)

        assert next(sliced) == 900
        assert source.pulled == 901, "everything up to start is read, then thrown away"

    def test_islice_honours_step(self) -> None:
        assert list(itertools.islice(range(10), 0, 10, 3)) == [0, 3, 6, 9]


class TestCombiningIterators:
    """docs/stdlib/itertools.md: the Combining Iterators table."""

    def test_chain_is_linear_in_the_total_and_holds_nothing(self) -> None:
        left, right = CountingSource(500), CountingSource(500)
        chained = itertools.chain(left, right)

        assert next(chained) == 0
        assert (left.pulled, right.pulled) == (1, 0), "the second input is untouched"
        assert len(list(chained)) == 999

    def test_chain_from_iterable_flattens_one_level_lazily(self) -> None:
        """The outer iterable is pulled one sub-iterable at a time.

        Two earlier versions of this were too weak, both in the same way. The
        first asserted a pull count on a CountingSource never passed to the
        function. The second instrumented the sub-iterables but handed over a
        plain list, so an implementation that drained the outer iterable at
        construction would have passed. What needs watching is the outer one.
        """
        outer_pulled = 0

        def outer():
            nonlocal outer_pulled
            for chunk in ([0, 1], [2, 3], [4, 5]):
                outer_pulled += 1
                yield chunk

        flattened = itertools.chain.from_iterable(outer())

        assert outer_pulled == 0, "no sub-iterable is fetched at construction"
        assert next(flattened) == 0
        assert outer_pulled == 1, "exactly one sub-iterable in hand"
        assert next(flattened) == 1
        assert outer_pulled == 1, "still inside it, so the outer stays put"
        assert next(flattened) == 2
        assert outer_pulled == 2, "the next one is fetched only on crossing into it"

        assert list(flattened) == [3, 4, 5]
        assert outer_pulled == 3

    def test_zip_longest_pads_to_the_longest_input(self) -> None:
        assert list(itertools.zip_longest("AB", "xyz", fillvalue="-")) == [
            ("A", "x"),
            ("B", "y"),
            ("-", "z"),
        ]

    def test_zip_longest_reads_one_item_per_input_per_output(self) -> None:
        left, right = CountingSource(500), CountingSource(500)
        zipped = itertools.zip_longest(left, right)

        assert next(zipped) == (0, 0)
        assert (left.pulled, right.pulled) == (1, 1)

    def test_starmap_unpacks_each_tuple_as_arguments(self) -> None:
        assert list(itertools.starmap(pow, [(2, 3), (3, 2), (10, 0)])) == [8, 9, 1]

    def test_starmap_calls_the_function_once_per_item(self) -> None:
        calls = 0

        def counted(value: int) -> int:
            nonlocal calls
            calls += 1
            return value

        assert list(itertools.starmap(counted, [(1,), (2,), (3,)])) == [1, 2, 3]
        assert calls == 3, "O(n) total: one call per input tuple, no more"

    def test_pairwise_yields_overlapping_pairs(self) -> None:
        assert list(itertools.pairwise("ABCD")) == [("A", "B"), ("B", "C"), ("C", "D")]
        assert list(itertools.pairwise("A")) == [], "fewer than two items yields nothing"

    def test_pairwise_holds_only_the_previous_item(self) -> None:
        source = CountingSource(1_000)
        paired = itertools.pairwise(source)

        assert next(paired) == (0, 1)
        assert source.pulled == 2, "one pair costs two items, then one each"
        assert next(paired) == (1, 2)
        assert source.pulled == 3


class TestTeeSharesOneBuffer:
    """docs/stdlib/itertools.md priced tee() at O(n x k) space, as corrected.

    Two things were wrong. The n copies share a single buffer rather than each
    holding their own, so n does not multiply the cost. And what the buffer
    holds is the gap between the fastest and slowest iterator, not everything
    consumed -- lockstep iterators hold almost nothing however far they run.
    """

    ITEMS = 50_000

    def _race(self, iterators: tuple) -> None:
        """Advance one iterator the whole way; leave the rest at the start."""
        for _ in range(self.ITEMS):
            next(iterators[0])

    def _lockstep(self, iterators: tuple) -> None:
        for _ in range(self.ITEMS):
            for iterator in iterators:
                next(iterator)

    def test_more_iterators_do_not_multiply_the_buffer(self) -> None:
        source = list(range(self.ITEMS))
        two = held_bytes(lambda: itertools.tee(iter(source), 2), self._race)
        thirty_two = held_bytes(lambda: itertools.tee(iter(source), 32), self._race)

        # O(n x k) would predict sixteen times the memory for sixteen times
        # the iterators. The buffer is shared, so it barely moves.
        assert thirty_two < two * 2, (
            f"sixteen times the iterators should not multiply the buffer: "
            f"n=2 {two:,}B vs n=32 {thirty_two:,}B"
        )

    def test_the_buffer_holds_the_gap_not_everything_consumed(self) -> None:
        source = list(range(self.ITEMS))
        raced = held_bytes(lambda: itertools.tee(iter(source), 2), self._race)
        lockstep = held_bytes(lambda: itertools.tee(iter(source), 2), self._lockstep)

        # Same iterators, same number of items pulled through each. Only the
        # gap differs, and that is what the memory tracks.
        assert lockstep * 100 < raced, (
            f"lockstep iterators should hold almost nothing: "
            f"raced {raced:,}B vs lockstep {lockstep:,}B"
        )

    def test_the_copies_are_independent(self) -> None:
        left, right = itertools.tee(iter(range(5)), 2)

        assert list(left) == [0, 1, 2, 3, 4]
        assert list(right) == [0, 1, 2, 3, 4], "draining one does not drain the other"

    def test_tee_is_lazy_about_its_source(self) -> None:
        source = CountingSource(1_000)
        left, _right = itertools.tee(source, 2)

        assert source.pulled == 0, "O(n) init builds n objects, it does not read"
        assert next(left) == 0
        assert source.pulled == 1


class TestGroupingAndCombinatorics:
    """docs/stdlib/itertools.md: the Grouping & Windowing table."""

    def test_groupby_groups_consecutive_runs_only(self) -> None:
        data = [1, 1, 2, 2, 2, 3, 1, 1]
        grouped = [(key, list(group)) for key, group in itertools.groupby(data)]

        assert grouped == [(1, [1, 1]), (2, [2, 2, 2]), (3, [3]), (1, [1, 1])]

    def test_groupby_with_a_key_function(self) -> None:
        data = ["apple", "apricot", "banana", "blueberry"]
        grouped = [(key, list(group)) for key, group in itertools.groupby(data, key=lambda x: x[0])]

        assert grouped == [("a", ["apple", "apricot"]), ("b", ["banana", "blueberry"])]

    def test_groupby_keeps_no_per_group_buffer(self) -> None:
        """O(1) space: advancing invalidates the group you were holding."""
        groups = itertools.groupby([1, 1, 2, 2, 3])
        _first_key, first_group = next(groups)
        next(groups)

        assert list(first_group) == [], "the earlier group was never buffered"

    def test_groupby_is_linear_in_the_input(self) -> None:
        source = CountingSource(1_000)
        groups = itertools.groupby(source)

        key, _group = next(groups)
        assert key == 0
        assert source.pulled == 1, "one item settles the first group's key"

    @pytest.mark.parametrize(
        ("name", "produce", "expected"),
        [
            ("combinations", lambda: itertools.combinations(range(8), 3), math.comb(8, 3)),
            (
                "combinations_with_replacement",
                lambda: itertools.combinations_with_replacement(range(8), 3),
                math.comb(8 + 3 - 1, 3),
            ),
            ("permutations", lambda: itertools.permutations(range(8), 3), math.perm(8, 3)),
        ],
    )
    def test_output_count_matches_the_documented_formula(
        self, name: str, produce, expected: int
    ) -> None:
        assert sum(1 for _ in produce()) == expected, f"{name} should yield exactly {expected}"

    def test_each_item_is_an_r_tuple(self) -> None:
        """O(r) per item: a fresh tuple of length r, not a growing structure."""
        for item in itertools.combinations(range(6), 3):
            assert isinstance(item, tuple)
            assert len(item) == 3

    def test_the_documented_small_examples(self) -> None:
        assert list(itertools.combinations("ABC", 2)) == [
            ("A", "B"),
            ("A", "C"),
            ("B", "C"),
        ]
        assert list(itertools.permutations("ABC", 2))[:3] == [
            ("A", "B"),
            ("A", "C"),
            ("B", "A"),
        ]
        assert list(itertools.product("AB", "12")) == [
            ("A", "1"),
            ("A", "2"),
            ("B", "1"),
            ("B", "2"),
        ]

    @pytest.mark.parametrize(
        ("name", "build"),
        [
            ("combinations", lambda source: itertools.combinations(source, 2)),
            (
                "combinations_with_replacement",
                lambda source: itertools.combinations_with_replacement(source, 2),
            ),
            ("permutations", lambda source: itertools.permutations(source, 2)),
            ("product", lambda source: itertools.product(source, repeat=1)),
        ],
    )
    def test_the_input_is_copied_before_anything_is_yielded(self, name: str, build) -> None:
        """The O(n) input copy the table's space column had omitted."""
        source = CountingSource(100)
        produced = build(source)

        assert source.pulled == 100, f"{name} reads its whole input at construction"
        next(produced)
        assert source.pulled == 100, "and reads nothing further"

    def test_product_is_not_o1_memory(self) -> None:
        """The Performance Tips section claimed product() was O(1) memory.

        It contradicted the page's own table, which says product stores all
        inputs first. The table was right.
        """
        left, right = CountingSource(1_000), CountingSource(1_000)
        pairs = itertools.product(left, right)

        assert (left.pulled, right.pulled) == (1_000, 1_000), (
            "both inputs are copied to tuples before the first pair is yielded"
        )
        assert next(pairs) == (0, 0)

    def test_product_yields_the_cartesian_product_lazily(self) -> None:
        """What the Performance Tips section was reaching for: the results are
        not materialised, even though the inputs are."""
        pairs = itertools.product(range(1_000), range(1_000))

        assert next(pairs) == (0, 0)
        assert sum(1 for _ in itertools.islice(pairs, 5)) == 5


class TestVersionedAdditions:
    """docs/stdlib/itertools.md Version Notes: pairwise 3.10+, batched 3.12+."""

    def test_pairwise_exists_on_every_supported_version(self) -> None:
        assert hasattr(itertools, "pairwise"), "the page dates pairwise() to 3.10"

    @pytest.mark.skipif(sys.version_info < (3, 12), reason="batched() is new in 3.12")
    def test_batched_groups_into_n_sized_tuples(self) -> None:
        # pyright targets the pinned 3.11, where batched() does not exist;
        # the skipif above is what keeps this safe at runtime.
        batches = itertools.batched("ABCDEFG", 3)  # type: ignore[reportAttributeAccessIssue]
        assert list(batches) == [
            ("A", "B", "C"),
            ("D", "E", "F"),
            ("G",),
        ]

    @pytest.mark.skipif(sys.version_info < (3, 12), reason="batched() is new in 3.12")
    def test_batched_holds_one_batch_at_a_time(self) -> None:
        """O(n) per batch space, where n is the batch size."""
        source = CountingSource(1_000)
        batches = itertools.batched(source, 10)  # type: ignore[reportAttributeAccessIssue]

        assert next(batches) == tuple(range(10))
        assert source.pulled == 10, "one batch read, not the whole input"

    def test_batched_is_absent_before_312(self) -> None:
        assert hasattr(itertools, "batched") == (sys.version_info >= (3, 12))


class TestDocumentedExamplesRun:
    """Every Python block on the page must execute.

    Three of the eight raised NameError on names the page never defined -- one
    of them in the block illustrating what is O(1) memory. Nothing on the page
    or in the suite had ever run them.
    """

    def _blocks(self) -> list[tuple[int, str]]:
        blocks: list[tuple[int, str]] = []
        inside = False
        start = 0
        body: list[str] = []
        for number, line in enumerate(
            ITERTOOLS_PAGE.read_text(encoding="utf-8").splitlines(), start=1
        ):
            if not inside and line.strip() == "```python":
                inside, start, body = True, number, []
            elif inside and line.strip() == "```":
                blocks.append((start, "\n".join(body)))
                inside = False
            elif inside:
                body.append(line)
        return blocks

    def test_the_page_has_the_expected_blocks(self) -> None:
        """So the runner below cannot silently test nothing."""
        assert len(self._blocks()) == 8

    def test_every_example_executes(self) -> None:
        failures: list[str] = []
        for line_number, source in self._blocks():
            captured, real_stdout = io.StringIO(), sys.stdout
            try:
                sys.stdout = captured
                exec(  # noqa: S102 - executing the docs is the point
                    compile(source, f"itertools.md:{line_number}", "exec"),
                    {"__name__": "__main__"},
                )
            except Exception as error:  # noqa: BLE001 - report, do not raise
                failures.append(f"line {line_number}: {type(error).__name__}: {error}")
            finally:
                sys.stdout = real_stdout

        assert not failures, "examples on the page do not run:\n" + "\n".join(failures)

    def test_the_groupby_example_prints_what_the_page_says(self) -> None:
        """Executing a block proves nothing about the output in its comments."""
        captured, real_stdout = io.StringIO(), sys.stdout
        try:
            sys.stdout = captured
            for key, group in itertools.groupby([1, 1, 2, 2, 2, 3, 1, 1]):
                print(key, list(group))
        finally:
            sys.stdout = real_stdout

        assert captured.getvalue().splitlines() == [
            "1 [1, 1]",
            "2 [2, 2, 2]",
            "3 [3]",
            "1 [1, 1]",
        ]

    def test_the_window_helper_slides_as_documented(self) -> None:
        """The Window Operations example, which the page shows output for."""
        source = self._blocks()[-1][1]
        namespace: dict[str, object] = {"__name__": "__main__"}
        captured, real_stdout = io.StringIO(), sys.stdout
        try:
            sys.stdout = captured
            exec(compile(source, "itertools.md:window", "exec"), namespace)  # noqa: S102
        finally:
            sys.stdout = real_stdout

        window = namespace["window"]
        assert list(window(range(10), 3))[:3] == [(0, 1, 2), (1, 2, 3), (2, 3, 4)]  # type: ignore[operator]
        assert len(list(window(range(10), 3))) == 8  # type: ignore[operator]


class TestWindowHelperCost:
    """docs/stdlib/itertools.md Window Operations.

    The example was priced at "O(n) items, O(w) memory". The memory was right;
    the time was not. Each window is a fresh w-tuple, so the windows alone come
    to n*w items and the helper is O(n*w) -- which is a property of
    materialising every window, not of the `w[1:] + (item,)` rebuild. Yielding
    one reused deque instead is flat in w.
    """

    ITEMS = 50_000
    NARROW = 2
    WIDE = 256

    @staticmethod
    def _tuple_window(iterable, size):
        """The page's helper."""
        iterator = iter(iterable)
        window = tuple(itertools.islice(iterator, size))
        yield window
        for item in iterator:
            window = window[1:] + (item,)
            yield window

    @staticmethod
    def _reused_deque(iterable, size):
        """One deque, handed back each time and valid until the next item."""
        iterator = iter(iterable)
        window = deque(itertools.islice(iterator, size), maxlen=size)
        yield window
        for item in iterator:
            window.append(item)
            yield window

    def _drain(self, helper, size) -> float:
        best = float("inf")
        for _ in range(3):
            start = time.perf_counter()
            deque(helper(range(self.ITEMS), size), maxlen=0)
            best = min(best, time.perf_counter() - start)
        return best

    @pytest.mark.timing
    def test_the_page_helper_grows_with_the_window(self) -> None:
        """O(n) would mean the window size does not matter. It does."""
        narrow = self._drain(self._tuple_window, self.NARROW)
        wide = self._drain(self._tuple_window, self.WIDE)

        assert wide / narrow > 4, (
            f"a wider window should cost more per item, not the same: "
            f"w={self.NARROW} {narrow:.2e}s vs w={self.WIDE} {wide:.2e}s "
            f"({wide / narrow:.1f}x)"
        )

    @pytest.mark.timing
    def test_a_reused_deque_is_flat_in_the_window_size(self) -> None:
        """Which locates the cost: materialising each window, not sliding."""
        narrow = self._drain(self._reused_deque, self.NARROW)
        wide = self._drain(self._reused_deque, self.WIDE)

        assert wide / narrow < 3, (
            f"handing back one deque should not care how wide it is: "
            f"w={self.NARROW} {narrow:.2e}s vs w={self.WIDE} {wide:.2e}s "
            f"({wide / narrow:.1f}x)"
        )

    def test_the_reused_deque_is_only_valid_until_the_next_item(self) -> None:
        """The caveat that buys the flat cost, so it is not a free upgrade."""
        windows = list(self._reused_deque(range(5), 3))

        assert all(window is windows[0] for window in windows), "the same object throughout"
        assert list(windows[0]) == [2, 3, 4], "every entry shows only the final window"

    def test_both_helpers_yield_the_same_windows_when_copied(self) -> None:
        from_page = list(self._tuple_window(range(10), 3))
        from_deque = [tuple(window) for window in self._reused_deque(range(10), 3)]

        assert from_page == from_deque
        assert len(from_page) == 10 - 3 + 1, "n - w + 1 windows"


class TestCombinatoricsCostIsNotJustTheResultCount:
    """docs/stdlib/itertools.md priced the combinatorics rows by result count.

    Four rounds of review took that to O(n + r + r x M), one term at a time:

    * the input is consumed whatever r is, so C(n,n) yields one result and
      still costs n;
    * an r-entry index array is allocated before any result exists, which is
      the standalone r and the only term left when n = M = 0;
    * up to r slots are filled per result, so C(n,1) and C(n,n-1) are the same
      count and nowhere near the same cost.

    That last term is an upper bound rather than a flat rate. CPython refills
    the result tuple in place when nothing holds the previous one, rewriting
    only the suffix from the leftmost changed index -- about one slot when r
    is small next to n, but n/2 when r = n-1. Keeping the results forces the
    full r-element copy every time.

    Every term here is countable, so only the last test needs a stopwatch.
    """

    def test_the_input_is_read_even_when_there_is_one_result(self) -> None:
        """The O(n) term. C(n,n) = 1, and the count alone would predict O(1)."""
        source = CountingSource(500)
        results = list(itertools.combinations(source, 500))

        assert len(results) == 1, "C(n,n) is a single result"
        assert source.pulled == 500, "and the whole input was read to produce it"

    def test_an_empty_result_set_still_costs_the_input(self) -> None:
        """r > n yields nothing at all, and still reads everything."""
        source = CountingSource(500)

        assert list(itertools.combinations(source, 501)) == []
        assert source.pulled == 500

    @pytest.mark.parametrize(
        "produce",
        [
            itertools.combinations,
            itertools.combinations_with_replacement,
            itertools.permutations,
        ],
    )
    def test_an_r_entry_index_array_is_allocated_before_any_result(self, produce) -> None:
        """The standalone r term, which only shows when n = M = 0.

        With an empty input there is no input to copy and no result to build,
        so a bound of O(n + r x M) would predict constant cost. The index
        array is allocated anyway, and it is one entry per r.
        """
        assert list(produce((), 1_000)) == [], "nothing is yielded at all"

        small = held_bytes(lambda: produce((), 1_000), lambda obj: None)
        large = held_bytes(lambda: produce((), 100_000), lambda obj: None)

        assert large > small * 50, (
            f"a hundred times the r should hold about a hundred times the "
            f"state, not the same: r=1,000 {small:,}B vs r=100,000 {large:,}B"
        )

    def test_product_keeps_per_pool_state_with_the_inputs_held_at_nothing(self) -> None:
        """The k term, isolated from the Sum(ni) term.

        Growing k by adding 50-element pools grows Sum(ni) in step, so an
        O(Sum(ni)) bound would explain the result just as well and nothing
        about k would be proved. Every pool here is empty, so Sum(ni) stays 0
        and only k moves.
        """

        def build(pools: int):
            return lambda: itertools.product(*([()] * pools))

        assert list(itertools.product((), (), ())) == [], "empty pools yield nothing"

        small = held_bytes(build(100), lambda obj: None)
        large = held_bytes(build(10_000), lambda obj: None)

        assert large > small * 20, (
            f"with Sum(ni) fixed at 0, a hundred times the pools should still "
            f"cost: k=100 {small:,}B vs k=10,000 {large:,}B"
        )

    @staticmethod
    def _slots_rewritten_per_result(n: int, r: int) -> float:
        """Mean suffix length combinations() rewrites, by the same walk it uses.

        Mirrors combinations_next: scan right-to-left for the first index below
        its maximum, bump it, reset everything to its right, and rewrite the
        result from that index onward. Exact and deterministic -- no timing.
        """
        indices = list(range(r))
        steps = writes = 0
        while True:
            i = r - 1
            while i >= 0 and indices[i] == i + n - r:
                i -= 1
            if i < 0:
                break
            indices[i] += 1
            for j in range(i + 1, r):
                indices[j] = indices[j - 1] + 1
            steps += 1
            writes += r - i
        return writes / steps if steps else 0.0

    @pytest.mark.parametrize(("n", "r"), [(7, 3), (9, 4), (6, 5), (5, 1)])
    def test_the_simulated_index_walk_matches_itertools(self, n: int, r: int) -> None:
        """The suffix counts below are only worth anything if the walk is real.

        Replays the same scan and reset that _slots_rewritten_per_result
        counts, and checks it lands on exactly the tuples combinations()
        yields.
        """
        indices = list(range(r))
        walked = [tuple(indices)]
        while True:
            i = r - 1
            while i >= 0 and indices[i] == i + n - r:
                i -= 1
            if i < 0:
                break
            indices[i] += 1
            for j in range(i + 1, r):
                indices[j] = indices[j - 1] + 1
            walked.append(tuple(indices))

        assert walked == list(itertools.combinations(range(n), r))

    def test_the_rewritten_suffix_is_not_a_constant(self) -> None:
        """Why O(r) per result is an upper bound and not a flat rate.

        The reuse path is nearly O(1) amortised when r is small next to n,
        and nothing like it when r approaches n -- at r = n-1 the mean suffix
        is exactly n/2, which grows without bound. This is the arithmetic
        behind the wider-result timing test in this class.
        """
        # r small next to n: essentially one slot per result.
        assert self._slots_rewritten_per_result(20, 2) < 1.2
        assert self._slots_rewritten_per_result(100, 2) < 1.1
        assert self._slots_rewritten_per_result(20, 12) < 3

        # r = n-1: exactly n/2, so it tracks r rather than a constant.
        for n in (20, 100, 500):
            assert self._slots_rewritten_per_result(n, n - 1) == n / 2

        # And therefore grows with n, which "O(1) amortised" denies.
        assert self._slots_rewritten_per_result(500, 499) > 20 * self._slots_rewritten_per_result(
            20, 19
        )

    def test_permutations_carries_more_setup_than_combinations(self) -> None:
        """permutations() keeps an n-entry indices array combinations() has not.

        Both carry an O(n + r) bound, but for permutations the n comes from
        a second array rather than only from the input copy, so at a fixed
        small r the gap between the two grows with n.
        """

        def gap(n: int) -> int:
            with_cycles = held_bytes(lambda: itertools.permutations(range(n), 2), lambda o: None)
            without = held_bytes(lambda: itertools.combinations(range(n), 2), lambda o: None)
            return with_cycles - without

        small, large = gap(10_000), gap(100_000)

        assert small > 0, "permutations holds strictly more at the same n and r"
        assert large > small * 5, (
            f"the extra array is n-entry, so ten times the n should cost about "
            f"ten times more: n=10,000 {small:,}B vs n=100,000 {large:,}B"
        )

    def test_the_result_tuple_is_reused_unless_you_hold_it(self) -> None:
        """CPython hands back the same tuple when nothing references the old one.

        So "a fresh tuple every time" is wrong. What replaced it was wrong too:
        the r writes do NOT happen either way. On the reuse path
        combinations_next() updates the result "starting with i, the leftmost
        index that changed", while the copy path runs a full
        _PyTuple_FromArray of all r. O(r) per result is an upper bound, tight
        only on the copy path. The retained identities below distinguish that
        path directly, without a timing threshold.
        """
        retained = [id(item) for item in list(itertools.combinations(range(5), 2))]

        assert len(retained) == math.comb(5, 2)
        assert len(set(retained)) == len(retained), "list() holds each, forcing a new tuple"

        results = itertools.combinations(range(5), 2)
        first = next(results)
        first_id = id(first)
        del first
        assert id(next(results)) == first_id, "the dropped tuple is refilled in place"

        held = next(results)
        assert id(next(results)) != id(held), "one still referenced forces a fresh tuple"

    @pytest.mark.parametrize("r", [1, 2, 3, 4])
    def test_elements_handed_back_are_r_times_the_result_count(self, r: int) -> None:
        """The r x M term, counted exactly rather than timed."""
        results = list(itertools.combinations(range(9), r))
        elements = sum(len(item) for item in results)

        assert len(results) == math.comb(9, r)
        assert elements == r * math.comb(9, r)

    def test_equal_result_counts_can_mean_very_different_work(self) -> None:
        """C(n,1) and C(n,n-1) are both n results -- the resemblance ends there.

        This is the case that shows the old bound could not have been right:
        by result count these two are identical.
        """
        n = 200
        few = list(itertools.combinations(range(n), 1))
        many = list(itertools.combinations(range(n), n - 1))

        assert len(few) == len(many) == n, "the same number of results"
        assert sum(len(item) for item in few) == n
        assert sum(len(item) for item in many) == n * (n - 1)

    @pytest.mark.timing
    def test_the_wider_result_actually_costs_more(self) -> None:
        """And the element count is not bookkeeping -- it is the runtime."""
        n = 2_000

        def drain(r: int) -> float:
            best = float("inf")
            for _ in range(3):
                start = time.perf_counter()
                deque(itertools.combinations(range(n), r), maxlen=0)
                best = min(best, time.perf_counter() - start)
            return best

        narrow, wide = drain(1), drain(n - 1)

        assert wide / narrow > 20, (
            f"C(n,1) and C(n,n-1) are both {n} results, so a bound in the "
            f"result count alone predicts parity: r=1 {narrow:.2e}s vs "
            f"r=n-1 {wide:.2e}s ({wide / narrow:.0f}x)"
        )

    def test_product_builds_a_k_tuple_per_result(self) -> None:
        """The k factor the product row's time column had omitted."""
        for k in (2, 4, 6):
            results = list(itertools.product(*[range(2)] * k))

            assert len(results) == 2**k
            assert all(len(item) == k for item in results)
            assert sum(len(item) for item in results) == k * 2**k


class TestEveryIterator:
    """docs/stdlib/itertools.md: the Every Iterator table."""

    @pytest.mark.parametrize("name", ITERATORS)
    def test_iter_returns_the_iterator_itself(self, name: str) -> None:
        iterator = ITERATORS[name]()

        assert type(iterator).__iter__(iterator) is iterator
        next(iterator)
        assert iter(iterator) is iterator, "and still does once it has started"

    @pytest.mark.parametrize("name", ITERATORS)
    def test_a_second_loop_resumes_where_the_first_stopped(self, name: str) -> None:
        def shown(iterator: Any, start: int) -> list[Any]:
            # A group is a new object from each groupby, so compare its key.
            found = itertools.islice(iterator, start, start + 5)
            return [item[0] if name == "groupby" else item for item in found]

        iterator = ITERATORS[name]()
        for _ in iterator:
            break

        assert shown(iterator, 0) == shown(ITERATORS[name](), 1)

    @pytest.mark.parametrize("name", ITERATORS)
    def test_getattribute_reads_an_attribute(self, name: str) -> None:
        iterator = ITERATORS[name]()
        cls: Any = type(iterator)
        step = cls.__getattribute__(iterator, "__next__")

        assert step.__self__ is iterator


class TestWhatOneStepReads:
    """docs/stdlib/itertools.md: the notes on what a single `next()` costs."""

    def test_filterfalse_reads_until_an_item_is_kept(self) -> None:
        source = CountingSource(1_000)

        assert next(itertools.filterfalse(lambda x: x < 900, source)) == 900
        assert source.pulled == 901

    def test_compress_reads_until_a_selector_is_true(self) -> None:
        source, selectors = CountingSource(1_000), CountingSource(1_000)

        assert next(itertools.compress(source, (x == 900 for x in selectors))) == 900
        assert (source.pulled, selectors.pulled) == (901, 901)

    def test_dropwhile_reads_the_prefix_once_and_then_stops_testing(self) -> None:
        source = CountingSource(1_000)
        tested = 0

        def small(value: int) -> bool:
            nonlocal tested
            tested += 1
            return value < 900

        kept = itertools.dropwhile(small, source)

        assert next(kept) == 900
        assert (source.pulled, tested) == (901, 901), "900 dropped and the first one kept"
        assert next(kept) == 901
        assert (source.pulled, tested) == (902, 901), "one item, and no predicate call"

    def test_takewhile_loses_the_item_that_ends_it(self) -> None:
        source = iter(range(10))

        assert list(itertools.takewhile(lambda x: x < 3, source)) == [0, 1, 2]
        assert next(source) == 4, "3 was taken from the input and not handed on"

    def test_islice_reads_step_items_after_the_first(self) -> None:
        source = CountingSource(1_000)
        sliced = itertools.islice(source, 900, 925, 10)

        assert next(sliced) == 900
        assert source.pulled == 901, "everything before start, then the item"
        assert next(sliced) == 910
        assert source.pulled == 911
        assert next(sliced) == 920
        assert next(sliced, None) is None
        assert source.pulled == 925, "the last call stops at stop, short of a whole step"

    def test_chain_passes_over_every_empty_input(self) -> None:
        opened = 0

        class Empty:
            def __iter__(self) -> Iterator[int]:
                nonlocal opened
                opened += 1
                return iter(())

        chained = itertools.chain(*[Empty() for _ in range(1_000)], [7])

        assert opened == 0
        assert next(chained) == 7
        assert opened == 1_000, "the k in O(k + n): no item came from any of them"

    def test_zip_longest_fills_every_slot_after_inputs_run_out(self) -> None:
        """k slots per result, so k x n and not the number of items supplied."""
        results = list(itertools.zip_longest(range(50), *[()] * 99))

        assert len(results) == 50
        assert sum(len(result) for result in results) == 50 * 100

    def test_groupby_discards_the_rest_of_the_group(self) -> None:
        source = CountingSource(1_000)
        keyed = 0

        def key(value: int) -> bool:
            nonlocal keyed
            keyed += 1
            return value < 900

        groups = itertools.groupby(source, key)
        _key, first = next(groups)
        assert source.pulled == 1

        next(groups)
        assert source.pulled == 901, "899 items of the first group read and discarded"
        assert keyed == 901, "one key call per item"
        assert list(first) == [], "the group left behind is empty"

    def test_a_group_takes_one_shared_item_per_step(self) -> None:
        source = CountingSource(1_000)
        _key, group = next(itertools.groupby(source, lambda _: 0))

        assert next(group) == 0
        assert source.pulled == 1, "the item that settled the key is the group's first"
        assert next(group) == 1
        assert source.pulled == 2

    @pytest.mark.skipif(sys.version_info < (3, 12), reason="batched() is new in 3.12")
    def test_a_batch_starts_as_all_its_slots(self) -> None:
        """O(b), and the b in O(n + b), when only two items are left."""
        batches = itertools.batched("ab", 1_000_000)  # type: ignore[reportAttributeAccessIssue]
        tracemalloc.start()
        try:
            batch = next(batches)
            peak = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()

        assert batch == ("a", "b")
        assert peak > 1_000_000 * 4, f"a slot per requested item, not per item found: {peak:,}B"

    @pytest.mark.parametrize(
        "build",
        [
            lambda: itertools.combinations(range(6), 3),
            lambda: itertools.combinations_with_replacement(range(6), 3),
            lambda: itertools.permutations(range(6), 3),
            lambda: itertools.product(range(6), repeat=3),
            lambda: itertools.zip_longest(range(6), range(6), range(6)),
        ],
    )
    def test_a_dropped_result_tuple_is_refilled(self, build) -> None:
        """The iterator keeps the last tuple, so a new one has another address."""
        results = build()
        first = id(next(results))
        assert id(next(results)) == first, "nothing else held it"

        held = next(results)
        before = list(held)
        assert next(results) is not held
        assert list(held) == before, "a tuple the caller holds is never rewritten"

    @staticmethod
    def _last_step(build: Callable[[], Any]) -> float:
        best = float("inf")
        for _ in range(3):
            results = build()
            start = time.perf_counter()
            ended = next(results, None)
            best = min(best, time.perf_counter() - start)
            assert ended is None
        return best

    @pytest.mark.timing
    def test_one_permutations_step_can_rotate_every_index(self) -> None:
        """The n in O(n x r), at the call where the only position rolls over."""

        def at_the_end(n: int) -> Callable[[], Any]:
            def build() -> Any:
                results = itertools.permutations(range(n), 1)
                deque(itertools.islice(results, n), maxlen=0)
                return results

            return build

        small = self._last_step(at_the_end(10_000))
        large = self._last_step(at_the_end(1_000_000))

        assert large > small * 10, (
            f"a hundred times the items in one call: n=10,000 {small:.2e}s vs "
            f"n=1,000,000 {large:.2e}s ({large / small:.0f}x)"
        )

    @copies_until_314
    @pytest.mark.timing
    @pytest.mark.filterwarnings("ignore::DeprecationWarning")
    def test_every_position_that_rolls_over_rotates_again(self) -> None:
        """The r in O(n x r)."""
        n = 50_000

        def at_the_end(r: int) -> Callable[[], Any]:
            def build() -> Any:
                results: Any = itertools.permutations(range(n), r)
                results.__setstate__((tuple(range(n)), (1,) * r))
                return results

            return build

        few, many = self._last_step(at_the_end(4)), self._last_step(at_the_end(1_024))

        assert many > few * 30, (
            f"256 times the positions at the same n: r=4 {few:.2e}s vs "
            f"r=1,024 {many:.2e}s ({many / few:.0f}x)"
        )


class TestStateHeldPerInput:
    """docs/stdlib/itertools.md: the Space cells that carry k."""

    @pytest.mark.parametrize("build", [itertools.chain, itertools.zip_longest])
    def test_state_grows_with_the_number_of_inputs(self, build) -> None:
        few, many = [()] * 1_000, [()] * 100_000
        small = held_bytes(lambda: build(*few), lambda obj: None)
        large = held_bytes(lambda: build(*many), lambda obj: None)

        assert large > small * 50, f"k=1,000 {small:,}B vs k=100,000 {large:,}B"

    def test_from_iterable_holds_none_of_its_inputs(self) -> None:
        many = [()] * 100_000
        held = held_bytes(lambda: itertools.chain.from_iterable(many), lambda obj: None)

        assert held < 4_000, f"one iterator over the caller's list: {held:,}B"

    def test_product_repeat_stores_an_input_once(self) -> None:
        items = list(range(2_000, 102_000))
        once = held_bytes(lambda: itertools.product(items), lambda obj: None)
        often = held_bytes(lambda: itertools.product(items, repeat=100), lambda obj: None)

        assert often < once * 1.5, f"repeat=1 {once:,}B vs repeat=100 {often:,}B"


class TestCountAndRepeatReports:
    """docs/stdlib/itertools.md: the length_hint, repr, getsizeof and chain[int] rows."""

    def test_length_hint_is_the_repetitions_left(self) -> None:
        repeated = itertools.repeat("x", 5)
        assert operator.length_hint(repeated) == 5

        next(repeated)
        assert operator.length_hint(repeated) == 4
        assert len(list(repeated)) == 4, "asking took nothing"
        assert operator.length_hint(repeated) == 0

    def test_an_endless_repeat_has_no_length_hint(self) -> None:
        endless: Any = itertools.repeat("x")

        with pytest.raises(TypeError, match="unsized object"):
            endless.__length_hint__()
        assert operator.length_hint(endless) == 0
        assert operator.length_hint(endless, 7) == 7

    def test_repr_shows_the_position_and_takes_nothing(self) -> None:
        counter, repeated = itertools.count(5, 2), itertools.repeat("x", 3)
        next(counter)
        next(repeated)

        assert repr(counter) == "count(7, 2)"
        assert repr(repeated) == "repeat('x', 2)"
        assert (next(counter), len(list(repeated))) == (7, 2)

    def test_repr_grows_with_the_object_it_shows(self) -> None:
        assert len(repr(itertools.repeat("x" * 10_000))) == 10_000 + len("repeat('')")
        assert len(repr(itertools.count(10**1_000))) == 1_001 + len("count()")

    def test_only_chain_can_be_subscripted(self) -> None:
        subscriptable = {
            name for name in ITERATORS if hasattr(type(ITERATORS[name]()), "__class_getitem__")
        }
        assert subscriptable == {"chain"}

        alias: Any = itertools.chain[int]
        assert isinstance(alias, types.GenericAlias)
        assert alias.__origin__ is itertools.chain

    def test_getsizeof_counts_indices_and_not_the_stored_input(self) -> None:
        for build in (itertools.combinations, itertools.combinations_with_replacement):
            size = sys.getsizeof(build(range(10), 2))
            assert sys.getsizeof(build(range(10_000), 2)) == size, "the input is not counted"
            assert sys.getsizeof(build(range(10), 1_002)) >= size + 1_000 * 4, "r indices are"

        size = sys.getsizeof(itertools.product(range(10), range(10)))
        assert sys.getsizeof(itertools.product(range(10_000), range(10))) == size
        assert sys.getsizeof(itertools.product(range(10), repeat=1_002)) >= size + 1_000 * 4

        # permutations() keeps an index per input item as well as one per position.
        size = sys.getsizeof(itertools.permutations(range(10), 2))
        assert sys.getsizeof(itertools.permutations(range(1_010), 2)) >= size + 1_000 * 4
        assert sys.getsizeof(itertools.permutations(range(10), 1_002)) >= size + 1_000 * 4


class TestTeeIterators:
    """docs/stdlib/itertools.md: the rows for the iterators tee() returns."""

    def test_only_the_leader_reads_the_input(self) -> None:
        source = CountingSource(1_000)
        leader, trailer = itertools.tee(source)

        assert [next(leader) for _ in range(100)] == list(range(100))
        assert source.pulled == 100
        assert [next(trailer) for _ in range(100)] == list(range(100))
        assert source.pulled == 100, "the trailing iterator read the buffer"

    def test_copy_works_on_every_version_and_shares_the_buffer(self) -> None:
        leader, trailer = itertools.tee(iter(range(2_000, 52_000)))
        deque(leader, maxlen=0)
        next(trailer)

        with warnings.catch_warnings():
            warnings.simplefilter("error")
            added = held_bytes(lambda: copy.copy(trailer), lambda obj: None)
            duplicate = copy.copy(trailer)

        assert added < 1_000, f"49,999 items are buffered and the copy added {added:,}B"
        assert list(duplicate) == list(range(2_001, 52_000)), "from the same position"
        assert next(trailer) == 2_001, "which the copy left where it was"


class TestCopyingAndPickling:
    """docs/stdlib/itertools.md: the Copying and Pickling table and its preamble."""

    @pytest.mark.parametrize("name", ITERATORS)
    def test_refusals(self, name: str) -> None:
        """Every type from 3.14, and batched() and pairwise() on every version."""
        if sys.version_info < (3, 14) and name not in NEVER_COPYABLE:
            pytest.skip("version: 3.14 removed copying and pickling")
        iterator = ITERATORS[name]()

        with pytest.raises(TypeError, match="cannot pickle"):
            copy.deepcopy(iterator)
        for protocol in range(pickle.HIGHEST_PROTOCOL + 1):
            with pytest.raises(TypeError, match="cannot pickle"):
                pickle.dumps(iterator, protocol)
        if name != "tee":
            with pytest.raises(TypeError, match="cannot pickle"):
                copy.copy(iterator)

    @copies_until_314
    @pytest.mark.parametrize("name", sorted(set(ITERATORS) - NEVER_COPYABLE))
    def test_copying_warns_from_312(self, name: str) -> None:
        for duplicate in (pickle.dumps, copy.deepcopy, copy.copy):
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always")
                duplicate(ITERATORS[name]())
            warned = {warning.category for warning in caught}
            silent = sys.version_info < (3, 12) or (name == "tee" and duplicate is copy.copy)
            assert warned == (set() if silent else {DeprecationWarning}), duplicate

    @copies_until_314
    @pytest.mark.filterwarnings("ignore::DeprecationWarning")
    @pytest.mark.parametrize(
        "build",
        [
            itertools.accumulate,
            itertools.chain,
            lambda source: itertools.compress(source, itertools.repeat(1)),
            itertools.cycle,
            lambda source: itertools.dropwhile(lambda _: False, source),
            lambda source: itertools.filterfalse(lambda _: False, source),
            itertools.groupby,
            lambda source: itertools.islice(source, None),
            lambda source: itertools.starmap(int, ((item,) for item in source)),
            lambda source: itertools.takewhile(lambda _: True, source),
            lambda source: itertools.zip_longest(source),
        ],
    )
    def test_a_copy_reads_the_same_source(self, build) -> None:
        source = CountingSource(10)
        original = build(source)
        next(original)
        duplicate = copy.copy(original)

        next(duplicate)
        next(original)
        assert source.pulled == 3, "one source between them, one item per step"

        deque(itertools.islice(duplicate, 7), maxlen=0)
        assert source.pulled == 10
        if not isinstance(original, itertools.cycle):
            assert next(original, None) is None, "the copy took everything that was left"

    @copies_until_314
    @pytest.mark.filterwarnings("ignore::DeprecationWarning")
    @pytest.mark.parametrize(
        ("build", "taken"),
        [
            (lambda: itertools.count(5, 2), 1),
            (lambda: itertools.repeat("x", 6), 1),
            (lambda: itertools.product(range(3), range(3)), 2),
            (lambda: itertools.combinations(range(5), 2), 2),
            (lambda: itertools.combinations_with_replacement(range(4), 2), 2),
            (lambda: itertools.permutations(range(4), 2), 4),
        ],
    )
    def test_a_copy_with_no_shared_source_is_independent(self, build, taken: int) -> None:
        original, expected = build(), build()
        deque(itertools.islice(original, taken), maxlen=0)
        rest = list(itertools.islice(expected, taken, taken + 5))
        duplicate = copy.copy(original)

        assert list(itertools.islice(duplicate, 5)) == rest, "from the original's position"
        assert list(itertools.islice(original, 5)) == rest, "which did not move"

    @staticmethod
    def _copy_bytes(build: Callable[[], Any]) -> int:
        """Bytes a copy adds after one step, which gives a non-empty result a position to copy."""
        original = build()
        next(original, None)
        return held_bytes(lambda: copy.copy(original), lambda obj: None)

    @copies_until_314
    @pytest.mark.filterwarnings("ignore::DeprecationWarning")
    def test_zip_longest_setstate_sets_the_fill_value(self) -> None:
        original: Any = itertools.zip_longest("ab", "c", fillvalue="-")
        assert list(copy.copy(original)) == [("a", "c"), ("b", "-")]

        wide: Any = itertools.zip_longest(*[()] * 100_000)
        assert held_bytes(lambda: wide.__setstate__("+"), lambda obj: None) < 1_000
        narrow: Any = itertools.zip_longest("ab", "c")
        narrow.__setstate__("+")
        assert list(narrow) == [("a", "c"), ("b", "+")]

    @pytest.mark.skipif(sys.version_info < (3, 14), reason="version: the methods exist until 3.14")
    def test_the_state_methods_are_gone(self) -> None:
        for name, build in ITERATORS.items():
            cls = type(build())
            assert not hasattr(cls, "__setstate__"), name
            assert cls.__reduce__ is object.__reduce__, name

    @copies_until_314
    @pytest.mark.filterwarnings("ignore::DeprecationWarning")
    def test_a_copy_duplicates_no_stored_items(self) -> None:
        items = list(range(2_000, 102_000))

        def repeating() -> Any:
            cycled = itertools.cycle(items)
            deque(itertools.islice(cycled, len(items)), maxlen=0)
            return cycled

        builds: dict[str, Callable[[], Any]] = {
            "chain": lambda: itertools.chain(*[[item] for item in items]),
            "cycle": repeating,
            "product": lambda: itertools.product(items, items),
            "combinations": lambda: itertools.combinations(items, 2),
            "combinations_with_replacement": lambda: itertools.combinations_with_replacement(
                items, 2
            ),
        }
        for name, build in builds.items():
            added = self._copy_bytes(build)
            assert added < 4_000, f"{name} holds 100,000 items and its copy added {added:,}B"

    @copies_until_314
    @pytest.mark.filterwarnings("ignore::DeprecationWarning")
    @pytest.mark.parametrize(
        "build",
        [
            lambda size: itertools.zip_longest(*[(1, 2)] * size),
            lambda size: itertools.product(*[(1, 2)] * size),
            lambda size: itertools.combinations(range(size + 1), size),
            lambda size: itertools.combinations_with_replacement("ab", size),
            lambda size: itertools.permutations(range(size), 1),
            lambda size: itertools.permutations((), size),
        ],
        ids=[
            "zip_longest k",
            "product k",
            "combinations r",
            "cwr r",
            "permutations n",
            "permutations r",
        ],
    )
    def test_a_copy_duplicates_the_position(self, build) -> None:
        small = self._copy_bytes(lambda: build(1_000))
        large = self._copy_bytes(lambda: build(50_000))

        assert large > small * 20, f"fifty times the size: {small:,}B vs {large:,}B"

    @copies_until_314
    @pytest.mark.filterwarnings("ignore::DeprecationWarning")
    def test_a_pickle_carries_the_sources_and_the_stored_items(self) -> None:
        def pickled(build: Callable[[int], Any]) -> tuple[int, int]:
            return len(pickle.dumps(build(5_000))), len(pickle.dumps(build(50_000)))

        def read_through(size: int) -> Any:
            sliced = itertools.islice(list(range(2_000, 2_000 + size)), size)
            deque(itertools.islice(sliced, size - 1), maxlen=0)
            return sliced

        def saved(size: int) -> Any:
            cycled = itertools.cycle(itertools.islice(itertools.count(2_000), size))
            deque(itertools.islice(cycled, size), maxlen=0)
            return cycled

        def buffered(size: int) -> Any:
            leader, trailer = itertools.tee(itertools.count(2_000))
            deque(itertools.islice(leader, size // 10), maxlen=0)
            return trailer

        for build in (read_through, saved, buffered, lambda size: itertools.product(range(size))):
            small, large = pickled(build)
            assert large > small * 5, f"ten times the items: {small:,}B vs {large:,}B"

        # The same count() and islice() before cycle() has saved anything.
        unread = itertools.cycle(itertools.islice(itertools.count(2_000), 50_000))
        assert len(pickle.dumps(unread)) < 1_000

    @copies_until_314
    @pytest.mark.filterwarnings("ignore::DeprecationWarning")
    def test_a_generator_still_being_read_cannot_be_pickled(self) -> None:
        with pytest.raises(TypeError, match="generator"):
            pickle.dumps(itertools.chain(item for item in "ab"))

        pairs = itertools.product((item for item in "ab"), repeat=1)
        assert list(pickle.loads(pickle.dumps(pairs))) == [("a",), ("b",)], "read already"
