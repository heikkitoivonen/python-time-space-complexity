"""Tests for docs/stdlib/array.md.

The page prices `array.array` as a list with packed storage: a contiguous,
over-allocated buffer, so the end is cheap and the middle shifts, and every
read builds a Python object from a stored value. Growth classes are settled
by timing across a size step; space, laziness of copies, call counts and the
buffer-management notes are settled by observation - traced allocation,
`sys.getsizeof()`, identity, a counting `__eq__` and a recording file - which
needs no tolerance.

Measurement scope:

* Linear rows are timed at n = 20,000 and n = 2,000,000 (a 100x step) with
  the fastest of several runs, and the ratio is asserted between 20 and
  1,000, which excludes both O(1) (x1) and O(n^2) (x10,000). Constant rows
  are timed at n = 1,000 and n = 1,000,000 and asserted under 3x. Setup is
  outside the timed call; operations that mutate restore the size inside it
  with an O(1) partner (append/pop at the end) or pair two O(n) shifts.
  `extend()` is asserted O(k) by the same 100x step in k into an empty array,
  and independent of n by extending a 1,000- and a 1,000,000-item array by
  ten items and deleting them again, which reallocates neither time.
  Lists fed to an array, and the array `tolist()` converts, hold the values
  0 to 255, which CPython caches: two million distinct ints would take 64 MB
  on their own. Distinct values are not timed on those rows.
* `a == b` for unequal lengths is timed like a constant row against equal
  arrays, which are timed like a linear row. `==` on equal `'d'` arrays,
  whose items are compared one by one as Python floats rather than as raw
  values, `<` on equal `'q'` arrays, and `<` between an n-item array and the
  2,000,001-item array it is a prefix of, with either one on the left (so
  the work tracks the shorter operand), are linear rows. Arrays that differ
  at item 0 - `==` and `<` on `'q'`, `==` on `'d'` - are constant rows, so a
  comparison stops at the first difference. Arrays that differ in an item or
  in length are unequal. `'d'` items compare as floats, not as bytes: `0.0`
  equals `-0.0` and two NaNs with the same bytes are unequal. Against a
  list, `==` is False, `__eq__` returns `NotImplemented` and `<` raises
  `TypeError`; arrays of different type codes compare by value; ordering
  falls back to the lengths on a common prefix.
* `iter(a)`, `sys.getsizeof(a)`, `a[0:10] = ` ten items and `a[0:20:2] = `
  ten items are constant rows. `del a[::2]`, timed on a fresh copy made
  outside the timed call, costs between x20 and x1,000 for the 100x step in
  n; at n = 1,000,000, deleting 500,000 items costs under x200 of deleting
  10, where O(n·k) would be about x50,000. `iter(a)` is a new iterator, not
  the array, and two iterators yield distinct objects for one stored value.
  An extended slice is overwritten in place by an array of its own length,
  raises `ValueError` for any other non-empty length, and is deleted by an
  empty array. After 1,000 items and 900 `pop()` calls, `__sizeof__()` less
  an empty array's is at least 1,000·itemsize.
* `repr()` of an array of cached values is a linear row, and `repr()` of a
  1,000-item array evaluates back to an equal array.
* `__reduce_ex__(p)` for p = 0 to 2 returns the type code and a list equal
  to `tolist()`; for 3 to `pickle.HIGHEST_PROTOCOL` it returns no list and
  one `bytes` argument equal to `tobytes()`; both for every code in
  `array.typecodes`. Protocol 2 (on cached values) and protocol 5 are linear
  rows. Every code in `array.typecodes` round-trips through `pickle` at
  every protocol. `pickle.dumps()` itself is not timed: it writes the 16 MB
  buffer a second time into the pickler's output, and the 100x step then
  costs over x500 here, too near the x1,000 ceiling to separate from O(n^2)
  by this step.
* Two views taken with `memoryview(a)`: releasing one still blocks
  `append()`, releasing both frees it. A live view blocks `clear()` (3.13+).
  On 3.12+ `__buffer__(0)` returns a `memoryview` that blocks resizing until
  `__release_buffer__()` releases it, and `array.array[int]` is a
  `types.GenericAlias` whose origin is `array.array`.
* `+` and slice assignment reject a list and an array of another type code;
  `2 * a == a * 2`.
* `x in a`, `index()`, `remove()` and `count()` are counted with an object
  whose `__eq__` records calls: a match at position 5 of 1,000 costs 6
  comparisons for the first three and 1,000 for `count()`.
* Reads building new objects: `a[0] is not a[0]` for a value outside the
  small-int cache, and `tolist()` items are fresh objects. `sum()` over a
  1,000,000-item `'q'` array is timed against the same list and asserted not
  10% or more faster (over 0.9x the list's time).
* `tofile()` writes an 8 MB array to a sink that keeps nothing with a traced
  peak under 200 KB, against `tobytes()` over 8 MB. `fromfile()` is observed
  to call `read()` once with k·itemsize, and to append 1,000 items before
  raising `EOFError` when asked for 2,000.
* `copy.deepcopy()` of a 1,000,000-item `'q'` array peaks under 1.1x the
  8 MB buffer, so the copy holds no per-item objects.
* The buffer: 2,000 appends show more than one and far fewer than 2,000
  distinct `getsizeof()` values; 900 `pop()` calls leave `getsizeof()`
  unchanged while one `del a[10:]` shrinks it. `clear()` (3.13+) on 1,000
  items returns `getsizeof()` to an empty array's. A live `memoryview` sees an item write and makes `append()`,
  `pop()`, `extend()` and slice deletion raise `BufferError`.
* `fromlist()` leaves the items unchanged on a bad item, `extend()` keeps the
  items before it; `+=` and slice assignment reject a list, and `extend()`
  and `+=` reject an array of another type code. Item assignment out of
  range of an integer type code raises `OverflowError`. Slices are copies.
* Item sizes: `'b'`/`'B'` 1, `'f'` 4, `'d'` 8, and the C-type minimums for
  the other integer codes. The `'w'` code and `clear()` are asserted on
  3.13+, and the `'u'` `DeprecationWarning` on 3.13+.
* Memory against a list uses 10,000 ints from 2,000 up, so none is a cached
  small int: `getsizeof()` of an `'i'` array is under the list's, the list's
  reachable size is over twice its `getsizeof()`, and an array built from a
  list holds at least len·itemsize bytes of payload.
* Every fenced Python block runs in its own subprocess, and a mutated
  assertion in one of them is asserted to fail.

Not settled here:

* That a reallocating call can move the items already there follows from
  `array_resize()` calling `PyMem_Realloc`; whether it moves is the
  allocator's choice and is not observed.
* `clear()` and `memoryview()` are O(1) and `buffer_info()`, `typecode` and
  `itemsize` are attribute reads, from Modules/arraymodule.c on the 3.11-3.14
  release branches (`clear()` resizes to zero and frees the buffer; the
  allocator's cost for that free is not measured).
* `!=`, `<=`, `>` and `>=` take the same path through `array_richcompare()`
  as the timed `==` and `<` (Modules/arraymodule.c, 3.11-3.15); they are
  checked for results, not timed.
* `__getattribute__` is `PyObject_GenericGetAttr` and `__class_getitem__`
  is `Py_GenericAlias`, both O(1) by source; neither is timed.
* Slice assignment is timed in n only, at k = 10; its O(k) term is not
  varied.
* `byteswap()`, `reverse()`, `tounicode()`, `fromunicode()` and `a * m` are
  timed only in n (and not in m); the tounicode/fromunicode timings use `'w'`
  on 3.13+ and skip the deprecated `'u'`.
* Element comparison cost is priced O(1); arrays hold only numbers and
  characters, so only a caller's custom `__eq__` can change that, and the
  counting object above is the only such case exercised.
* The memory comparison with a list assumes 8-byte pointers against 4-byte
  `'i'` items, as on the 64-bit platforms CI runs; 32-bit builds are not
  exercised.
* Item width is varied only by the itemsize checks; the timings use `'q'`,
  `'i'` or `'d'` throughout.
"""

from __future__ import annotations

import array
import copy
import io
import pathlib
import pickle
import re
import subprocess
import sys
import textwrap
import time
import tracemalloc
import types
import warnings
from collections.abc import Callable
from typing import Any

import pytest

PAGE = pathlib.Path(__file__).parent.parent / "docs" / "stdlib" / "array.md"
EXPECTED_BLOCKS = 10

SMALL = 20_000
LARGE = 2_000_000

# The Windows heap hands a block above about 1 MB to VirtualAlloc and returns it
# on free, so each call that allocates one pays for freshly committed,
# zero-filled pages, while a 160 KB result at SMALL stays cache-resident. A row
# whose work is one bulk copy into a new buffer then costs about x2,000 for the
# 100x step, and x10 for each further 10x step above the threshold.
FRESH_PAGES_ON_WINDOWS = pytest.mark.skipif(
    sys.platform == "win32",
    reason="on Windows a new buffer above about 1 MB is freshly committed, zero-filled pages, "
    "so the 100x step crosses from cache-resident to page-faulting memory",
)
BULK_COPY_ROWS = {
    "slice",
    "a + b",
    "a * 2",
    "copy.copy",
    "copy.deepcopy",
    "tobytes",
    "frombytes",
    "fromfile",
    "fromunicode",
    "repr",
    "__reduce_ex__(2)",
    "__reduce_ex__(5)",
}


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
    """Peak traced allocation while func runs."""
    tracemalloc.start()
    try:
        func()
        return tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()


class DiscardingSink:
    """A binary file-like object that keeps nothing it is given."""

    def write(self, data: bytes) -> int:
        return len(data)


class CountingEq:
    """Equal to one value; records every comparison made against it."""

    def __init__(self, target: int) -> None:
        self.target = target
        self.calls = 0

    def __eq__(self, other: object) -> bool:
        self.calls += 1
        return other == self.target

    __hash__ = None  # type: ignore[assignment]


def _wide(n: int) -> array.array[int]:
    return array.array("q", range(10**9, 10**9 + n))


def _cached(n: int) -> list[int]:
    """n values from 0 to 255, which CPython caches, so the list holds no ints of its own."""
    return [i & 255 for i in range(n)]


def _shifted(n: int) -> array.array[int]:
    """`_wide(n)` with its first item changed, so a comparison can stop at once."""
    values = _wide(n)
    values[0] = -1
    return values


def _floats(n: int, first: float = 0.5) -> array.array[float]:
    """n `'d'` items, a type code compared item by item as Python floats."""
    values = array.array("d", [0.5]) * n
    values[0] = first
    return values


def _unicode(n: int) -> array.array[str]:
    return array.array("w", "x" * n)  # pyright: ignore[reportArgumentType]


# Each builder returns the operation to time on an n-item input.
LINEAR: dict[str, Callable[[int], Callable[[], Any]]] = {
    "array(typecode, list)": lambda n: (lambda src: lambda: array.array("q", src))(_cached(n)),
    "array(typecode, iterator)": lambda n: lambda: array.array("q", iter(range(n))),
    "extend(k items) into an empty array": (
        lambda n: (lambda src: lambda: array.array("q").extend(src))(_cached(n))
    ),
    "slice": lambda n: (lambda a: lambda: a[1:])(_wide(n)),
    "x in a, missing": lambda n: (lambda a: lambda: -1 in a)(_wide(n)),
    "index(last)": lambda n: (lambda a: lambda: a.index(a[-1]))(_wide(n)),
    "count": lambda n: (lambda a: lambda: a.count(-1))(_wide(n)),
    "== on equal arrays": lambda n: (lambda a, b: lambda: a == b)(_wide(n), _wide(n)),
    "== on equal 'd' arrays": lambda n: (lambda a, b: lambda: a == b)(_floats(n), _floats(n)),
    "< on equal arrays": lambda n: (lambda a, b: lambda: a < b)(_wide(n), _wide(n)),
    "< against a longer array": (
        lambda n: (lambda a, b: lambda: a < b)(_wide(n), _wide(LARGE + 1))
    ),
    "< against a shorter array": (
        lambda n: (lambda a, b: lambda: a < b)(_wide(LARGE + 1), _wide(n))
    ),
    "insert(0) + pop(0)": lambda n: (lambda a: lambda: (a.insert(0, 1), a.pop(0)))(_wide(n)),
    "remove(last) + append": (
        lambda n: (lambda a: lambda: (a.remove(a[-1]), a.append(10**9 + n - 1)))(_wide(n))
    ),
    "del a[0] + insert(0)": lambda n: (lambda a: lambda: (a.__delitem__(0), a.insert(0, 1)))(
        _wide(n)
    ),
    "reverse": lambda n: (lambda a: a.reverse)(_wide(n)),
    "byteswap": lambda n: (lambda a: a.byteswap)(_wide(n)),
    "a + b": lambda n: (lambda a: lambda: a + a)(_wide(n)),
    "a * 2": lambda n: (lambda a: lambda: a * 2)(_wide(n)),
    "copy.copy": lambda n: (lambda a: lambda: copy.copy(a))(_wide(n)),
    "copy.deepcopy": lambda n: (lambda a: lambda: copy.deepcopy(a))(_wide(n)),
    "tolist": lambda n: (lambda a: a.tolist)(array.array("q", _cached(n))),
    "repr": lambda n: (lambda a: lambda: repr(a))(array.array("q", _cached(n))),
    "__reduce_ex__(2)": lambda n: (lambda a: lambda: a.__reduce_ex__(2))(
        array.array("q", _cached(n))
    ),
    "__reduce_ex__(5)": lambda n: (lambda a: lambda: a.__reduce_ex__(5))(_wide(n)),
    "fromlist": lambda n: (lambda src: lambda: array.array("q").fromlist(src))(_cached(n)),
    "tobytes": lambda n: (lambda a: a.tobytes)(_wide(n)),
    "frombytes": lambda n: (lambda raw: lambda: array.array("q").frombytes(raw))(
        _wide(n).tobytes()
    ),
    "tofile": lambda n: (lambda a: lambda: a.tofile(DiscardingSink()))(_wide(n)),
    "fromfile": lambda n: (lambda raw: lambda: array.array("q").fromfile(io.BytesIO(raw), n))(
        _wide(n).tobytes()
    ),
}

UNICODE_LINEAR: dict[str, Callable[[int], Callable[[], Any]]] = {
    "tounicode": lambda n: (lambda a: a.tounicode)(_unicode(n)),
    "fromunicode": lambda n: (lambda s: lambda: array.array("w").fromunicode(s))("x" * n),
}

CONSTANT: dict[str, Callable[[int], Callable[[], Any]]] = {
    "a[i]": lambda n: (lambda a: lambda: a[n // 2])(_wide(n)),
    "a[i] = x": lambda n: (lambda a: lambda: a.__setitem__(n // 2, 7))(_wide(n)),
    "len": lambda n: (lambda a: lambda: len(a))(_wide(n)),
    "iter": lambda n: (lambda a: lambda: iter(a))(_wide(n)),
    "sys.getsizeof": lambda n: (lambda a: lambda: sys.getsizeof(a))(_wide(n)),
    "a[0:10] = ten items": lambda n: (lambda a, b: lambda: a.__setitem__(slice(0, 10), b))(
        _wide(n), _wide(10)
    ),
    "a[0:20:2] = ten items": lambda n: (lambda a, b: lambda: a.__setitem__(slice(0, 20, 2), b))(
        _wide(n), _wide(10)
    ),
    "append + pop()": lambda n: (lambda a: lambda: (a.append(1), a.pop()))(_wide(n)),
    "extend(10) + del a[-10:]": (
        lambda n: (lambda a, src: lambda: (a.extend(src), a.__delitem__(slice(-10, None))))(
            _wide(n), list(range(10))
        )
    ),
    "== on unequal lengths": lambda n: (lambda a, b: lambda: a == b)(_wide(n), _wide(n + 1)),
    "== differing at item 0": lambda n: (lambda a, b: lambda: a == b)(_wide(n), _shifted(n)),
    "== on 'd' arrays differing at item 0": (
        lambda n: (lambda a, b: lambda: a == b)(_floats(n), _floats(n, first=-1.0))
    ),
    "< differing at item 0": lambda n: (lambda a, b: lambda: a < b)(_wide(n), _shifted(n)),
    "memoryview": lambda n: (lambda a: lambda: memoryview(a).release())(_wide(n)),
    "buffer_info": lambda n: (lambda a: a.buffer_info)(_wide(n)),
}


def _rows(builders: dict[str, Callable[[int], Callable[[], Any]]]) -> list[Any]:
    """One parameter per row, the bulk copies marked to skip on Windows."""
    return [
        pytest.param(name, marks=FRESH_PAGES_ON_WINDOWS) if name in BULK_COPY_ROWS else name
        for name in builders
    ]


def _growth(builder: Callable[[int], Callable[[], Any]], small: int, large: int) -> float:
    operations = [builder(small), builder(large)]
    for operation in operations:
        operation()
    durations = [best_ns(operation, repeats=7, inner=3) for operation in operations]
    return durations[1] / durations[0]


class TestLinearRows:
    """Every O(n) or O(k) row: 100x the items costs between x20 and x1,000,
    which a constant (x1) and a quadratic (x10,000) both miss."""

    @pytest.mark.timing
    @pytest.mark.parametrize("name", _rows(LINEAR))
    def test_a_hundred_times_the_items_costs_about_a_hundred_times(self, name: str) -> None:
        ratio = _growth(LINEAR[name], SMALL, LARGE)

        assert 20 < ratio < 1_000, f"{name}: 100x the items cost x{ratio:.1f}"

    @pytest.mark.timing
    @pytest.mark.skipif(sys.version_info < (3, 13), reason="'w' was added in 3.13")
    @pytest.mark.parametrize("name", _rows(UNICODE_LINEAR))
    def test_the_unicode_conversions_are_linear(self, name: str) -> None:
        ratio = _growth(UNICODE_LINEAR[name], SMALL, LARGE)

        assert 20 < ratio < 1_000, f"{name}: 100x the characters cost x{ratio:.1f}"


class TestConstantRows:
    """Every O(1) row, and `==` between arrays of different lengths: 1,000x
    the items costs under x3."""

    @pytest.mark.timing
    @pytest.mark.parametrize("name", list(CONSTANT))
    def test_a_thousand_times_the_items_costs_the_same(self, name: str) -> None:
        ratio = _growth(CONSTANT[name], 1_000, 1_000_000)

        assert ratio < 3, f"{name}: 1,000x the items cost x{ratio:.2f}"


def _fresh_ns(source: array.array[int], operation: Callable[[Any], Any], repeats: int = 7) -> float:
    """Fastest of `repeats` runs of operation on a fresh copy of source, the copy untimed."""
    best: float | None = None
    for _ in range(repeats):
        target = source[:]
        start = time.perf_counter_ns()
        operation(target)
        elapsed = time.perf_counter_ns() - start
        best = elapsed if best is None else min(best, elapsed)
    assert best is not None
    return best


class TestExtendedSliceDeletion:
    """`del a[start:stop:step]` is O(n): one pass over the array however many
    items the step selects. Each run deletes from a fresh copy made outside
    the timed call."""

    @staticmethod
    def _every_other(values: array.array[int]) -> None:
        del values[::2]

    @staticmethod
    def _ten(values: array.array[int]) -> None:
        del values[0:20:2]

    @pytest.mark.timing
    def test_a_hundred_times_the_items_costs_about_a_hundred_times(self) -> None:
        small, large = _wide(SMALL), _wide(LARGE)

        ratio = _fresh_ns(large, self._every_other) / _fresh_ns(small, self._every_other)

        assert 20 < ratio < 1_000, f"del a[::2]: 100x the items cost x{ratio:.1f}"

    @pytest.mark.timing
    def test_the_items_deleted_do_not_multiply_the_cost(self) -> None:
        """At n = 1,000,000, deleting 500,000 items against 10: O(n) predicts a
        small factor, O(n·k) about x50,000."""
        values = _wide(1_000_000)

        ratio = _fresh_ns(values, self._every_other) / _fresh_ns(values, self._ten)

        assert ratio < 200, f"500,000 deleted cost x{ratio:.1f} of 10 deleted"


class TestSearchStopsAtTheFirstMatch:
    """`x in a`, `index()` and `remove()` stop at the first match;
    `count()` compares every item."""

    @staticmethod
    def _values() -> array.array[int]:
        return array.array("q", range(1_000))

    def test_in_stops_at_the_match(self) -> None:
        probe = CountingEq(5)

        assert probe in self._values()
        assert probe.calls == 6

    def test_index_stops_at_the_match(self) -> None:
        probe = CountingEq(5)

        assert self._values().index(probe) == 5  # pyright: ignore[reportArgumentType]
        assert probe.calls == 6

    def test_remove_stops_at_the_match(self) -> None:
        values = self._values()
        probe = CountingEq(5)

        values.remove(probe)  # pyright: ignore[reportArgumentType]

        assert probe.calls == 6
        assert len(values) == 999
        assert 5 not in values

    def test_count_compares_every_item(self) -> None:
        probe = CountingEq(5)

        assert self._values().count(probe) == 1  # pyright: ignore[reportArgumentType]
        assert probe.calls == 1_000


class TestComparison:
    """`==` and `!=` take any two arrays, whatever their type codes, and
    compare their values; anything that is not an array is left to the other
    operand. Ordering stops at the first item that differs and falls back to
    the lengths. Stopping early is timed in `TestConstantRows`."""

    def test_arrays_compare_by_value(self) -> None:
        values = array.array("i", [1, 2])

        assert values == array.array("i", [1, 2])
        assert values != array.array("i", [1, 3])
        assert not values == array.array("i", [1, 3])  # noqa: SIM201
        assert values != array.array("i", [1, 2, 3])
        assert not values == array.array("i", [1, 2, 3])  # noqa: SIM201

    def test_float_items_compare_as_floats_not_as_bytes(self) -> None:
        zeros, negative_zeros = array.array("d", [0.0]), array.array("d", [-0.0])
        nan = array.array("d", [float("nan")])

        assert zeros.tobytes() != negative_zeros.tobytes()
        assert zeros == negative_zeros
        assert nan != array.array("d", nan.tobytes())

    def test_an_array_never_equals_a_list(self) -> None:
        values = array.array("i", [1, 2])

        assert values != [1, 2]
        assert not values == [1, 2]  # noqa: SIM201 - `==` is the operator under test
        assert values.__eq__([1, 2]) is NotImplemented
        with pytest.raises(TypeError):
            values < [1, 2]  # type: ignore[operator]  # noqa: B015

    def test_different_type_codes_compare_by_value(self) -> None:
        assert array.array("i", [1, 2]) == array.array("d", [1.0, 2.0])
        assert array.array("b", [1]) < array.array("q", [2])

    def test_ordering_uses_the_first_difference_then_the_lengths(self) -> None:
        assert array.array("i", [1, 3]) > array.array("i", [1, 2, 9])
        assert array.array("i", [1, 2]) < array.array("i", [1, 2, 0])
        assert array.array("i", [1, 2]) <= array.array("i", [1, 2])
        assert array.array("i", [1, 2]) >= array.array("i", [1, 2])


class TestReadsBuildObjects:
    """`a[i]`, iteration and `tolist()` build a Python object from the stored
    value each time; the array holds no objects."""

    def test_each_read_is_a_new_object(self) -> None:
        values = array.array("q", [10**12])

        assert values[0] == 10**12
        assert values[0] is not values[0]

    @pytest.mark.timing
    def test_reading_every_item_is_no_faster_than_from_a_list(self) -> None:
        """The page's "the saving is in storage, not in element access": `sum()`
        over a 1,000,000-item `'q'` array against the same values in a list.
        Boxing each read made the array about 2x slower here; the assertion
        only excludes the array being 10% or more faster."""
        values = list(range(10**9, 10**9 + 1_000_000))
        packed = array.array("q", values)

        list_ns = best_ns(lambda: sum(values), repeats=5)
        array_ns = best_ns(lambda: sum(packed), repeats=5)

        assert array_ns > list_ns * 0.9, f"array {array_ns:.0f}ns against list {list_ns:.0f}ns"

    def test_tolist_builds_fresh_objects(self) -> None:
        values = array.array("q", [10**12, 10**12])

        first, second = values.tolist(), values.tolist()

        assert first == second
        assert first[0] is not second[0]

    def test_iterating_builds_a_new_object_per_item(self) -> None:
        values = array.array("q", [10**12])

        assert next(iter(values)) is not next(iter(values))

    def test_iter_returns_a_new_iterator(self) -> None:
        values = array.array("i", [1, 2])

        iterator = iter(values)

        assert iterator is not values
        assert iter(iterator) is iterator
        assert list(iterator) == [1, 2]
        assert list(values) == [1, 2]

    def test_repr_spells_out_every_item(self) -> None:
        values = array.array("i", range(1_000))

        text = repr(values)

        assert text.startswith("array('i', [0, 1, 2,")
        assert eval(text, {"array": array.array}) == values  # noqa: S307

    def test_a_slice_is_a_copy(self) -> None:
        values = array.array("i", [1, 2, 3])

        window = values[1:]
        window[0] = 0

        assert values.tolist() == [1, 2, 3]
        assert type(window) is array.array


class TestBufferGrowthAndShrinking:
    """`append()` is O(1) amortized: the buffer grows in steps. Popping one
    item at a time never shrinks it; one call removing a long run does."""

    def test_append_reallocates_occasionally(self) -> None:
        values = array.array("i")
        sizes: set[int] = set()
        for _ in range(2_000):
            values.append(0)
            sizes.add(sys.getsizeof(values))

        assert 1 < len(sizes) < 200, f"{len(sizes)} distinct sizes over 2,000 appends"

    def test_popping_one_at_a_time_keeps_the_buffer(self) -> None:
        values = array.array("i", range(1_000))
        full = sys.getsizeof(values)

        for _ in range(900):
            values.pop()

        assert len(values) == 100
        assert sys.getsizeof(values) == full

    def test_deleting_a_run_shrinks_it(self) -> None:
        values = array.array("i", range(1_000))
        full = sys.getsizeof(values)

        del values[10:]

        assert sys.getsizeof(values) < full // 10

    def test_getsizeof_counts_the_spare_slots(self) -> None:
        values = array.array("i", range(1_000))
        header = array.array("i").__sizeof__()
        for _ in range(900):
            values.pop()

        payload = values.__sizeof__() - header

        assert payload >= 1_000 * values.itemsize > len(values) * values.itemsize

    @pytest.mark.skipif(sys.version_info < (3, 13), reason="clear() was added in 3.13")
    def test_clear_empties_it(self) -> None:
        values = array.array("i", range(1_000))

        values.clear()  # pyright: ignore[reportAttributeAccessIssue]

        assert len(values) == 0
        assert sys.getsizeof(values) == sys.getsizeof(array.array("i"))


class TestFilesAndBytes:
    """`tofile()` writes in blocks, O(1) extra space; `tobytes()` copies the
    whole buffer; `fromfile()` makes one `read()` and keeps a short read."""

    SIZE = 1_000_000

    def test_tofile_needs_no_copy_of_the_array(self) -> None:
        values = array.array("d", [0.5]) * self.SIZE
        sink = DiscardingSink()
        values.tofile(sink)  # warm

        peak = peak_bytes(lambda: values.tofile(sink))

        assert peak < 200_000, f"tofile() of an 8 MB array peaked at {peak} bytes"

    def test_tobytes_copies_the_whole_buffer(self) -> None:
        values = array.array("d", [0.5]) * self.SIZE

        peak = peak_bytes(values.tobytes)

        assert peak > self.SIZE * values.itemsize, f"tobytes() peaked at only {peak} bytes"

    def test_tofile_writes_every_byte(self) -> None:
        values = array.array("i", range(100_000))
        stream = io.BytesIO()

        values.tofile(stream)

        assert stream.getvalue() == values.tobytes()

    def test_fromfile_makes_one_read_of_k_items(self) -> None:
        raw = array.array("q", range(1_000)).tobytes()
        requests: list[int] = []

        class Recording(io.BytesIO):
            def read(self, size: int | None = -1, /) -> bytes:
                requests.append(-1 if size is None else size)
                return super().read(size)

        values = array.array("q")
        values.fromfile(Recording(raw), 1_000)

        assert requests == [8_000]
        assert values.tolist() == list(range(1_000))

    def test_a_short_file_appends_what_it_had_then_raises(self) -> None:
        stream = io.BytesIO(array.array("d", [0.5] * 1_000).tobytes())
        values = array.array("d")

        with pytest.raises(EOFError):
            values.fromfile(stream, 2_000)

        assert len(values) == 1_000

    def test_frombytes_needs_whole_items(self) -> None:
        with pytest.raises(ValueError, match="multiple of item size"):
            array.array("i").frombytes(b"\x00" * 3)

    def test_round_trip_and_byteswap(self) -> None:
        values = array.array("h", [1, 256])
        restored = array.array("h")
        assert values.tobytes()[:2] == (1).to_bytes(2, sys.byteorder), "native byte order"

        restored.frombytes(values.tobytes())
        assert restored == values

        restored.byteswap()
        assert restored.tolist() == [256, 1]


class TestCopies:
    """`copy.copy()` and `copy.deepcopy()` are the same buffer copy: the items
    are values, so there is nothing to recurse into."""

    def test_deepcopy_allocates_only_the_buffer(self) -> None:
        values = array.array("q", range(1_000_000))
        buffer = len(values) * values.itemsize
        copy.deepcopy(values)  # warm

        peak = peak_bytes(lambda: copy.deepcopy(values))

        assert buffer < peak < buffer * 1.1, f"deepcopy of a {buffer}-byte buffer peaked at {peak}"

    def test_both_copies_are_independent(self) -> None:
        values = array.array("i", [1, 2, 3])

        shallow, deep = copy.copy(values), copy.deepcopy(values)
        values[0] = 9

        assert shallow.tolist() == deep.tolist() == [1, 2, 3]


class TestPickling:
    """`__reduce_ex__` carries the buffer as one `bytes` object from protocol
    3, and a list of n Python objects below it; every protocol round-trips."""

    @staticmethod
    def _arguments(values: array.array[Any], protocol: int) -> tuple[Any, ...]:
        reduced = values.__reduce_ex__(protocol)
        assert isinstance(reduced, tuple)
        return reduced[1]

    @staticmethod
    def _every_code() -> list[array.array[Any]]:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            return [array.array(code, TestPickling._items(code)) * 250 for code in array.typecodes]

    @pytest.mark.parametrize("protocol", range(3))
    def test_low_protocols_carry_a_list(self, protocol: int) -> None:
        for values in self._every_code():
            arguments = self._arguments(values, protocol)

            assert [type(arg) for arg in arguments] == [str, list], values.typecode
            assert arguments[1] == values.tolist(), values.typecode

    @pytest.mark.parametrize("protocol", range(3, pickle.HIGHEST_PROTOCOL + 1))
    def test_protocol_3_and_later_carry_the_buffer_as_bytes(self, protocol: int) -> None:
        for values in self._every_code():
            arguments = self._arguments(values, protocol)

            assert not any(isinstance(arg, list) for arg in arguments), values.typecode
            assert [arg for arg in arguments if isinstance(arg, bytes)] == [values.tobytes()], (
                values.typecode
            )

    @staticmethod
    def _items(code: str) -> Any:
        if code in "uw":
            return "abcd"
        if code.startswith("Z"):
            return [1 + 2j, -0.5j, 3.0, 0j]
        if code in "efd":
            return [0.5, -1.5, 2.0, 0.0]
        return [0, 1, 2, 3]

    def test_every_type_code_round_trips_at_every_protocol(self) -> None:
        for values in self._every_code():
            code = values.typecode
            for protocol in range(pickle.HIGHEST_PROTOCOL + 1):
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore", DeprecationWarning)
                    restored = pickle.loads(pickle.dumps(values, protocol))
                assert restored.tobytes() == values.tobytes(), (code, protocol)
                assert restored.typecode == code, (code, protocol)


class TestAddingItems:
    """`extend()` converts one item at a time; `fromlist()` is all or
    nothing; `+=` and slice assignment take only an array of the same code."""

    def test_extend_keeps_items_before_a_bad_one(self) -> None:
        values = array.array("i", [1])

        with pytest.raises(TypeError):
            values.extend([2, "x"])  # type: ignore[list-item]

        assert values.tolist() == [1, 2]

    def test_fromlist_keeps_nothing_on_a_bad_item(self) -> None:
        values = array.array("i", [1])

        with pytest.raises(TypeError):
            values.fromlist([2, "x"])  # pyright: ignore[reportArgumentType]

        assert values.tolist() == [1]

    def test_fromlist_takes_only_a_list(self) -> None:
        with pytest.raises(TypeError, match="must be list"):
            array.array("i").fromlist((1, 2))  # type: ignore[arg-type]

    def test_extend_takes_any_iterable_but_an_array_must_match(self) -> None:
        values = array.array("i")

        values.extend(range(3))
        values.extend(array.array("i", [3]))

        assert values.tolist() == [0, 1, 2, 3]
        with pytest.raises(TypeError, match="same kind"):
            values.extend(array.array("d", [1.0]))  # type: ignore[arg-type]

    def test_inplace_add_needs_an_array_of_the_same_code(self) -> None:
        values = array.array("i", [1])

        values += array.array("i", [2])

        assert values.tolist() == [1, 2]
        with pytest.raises(TypeError, match="array"):
            values += [3]  # type: ignore[operator]
        with pytest.raises(TypeError):
            values += array.array("d", [3.0])  # type: ignore[operator]

    def test_slice_assignment_needs_an_array(self) -> None:
        values = array.array("i", [1, 2, 3])

        values[1:2] = array.array("i", [7, 8, 9])

        assert values.tolist() == [1, 7, 8, 9, 3]
        with pytest.raises(TypeError, match="can only assign array"):
            values[0:1] = [5]  # type: ignore[call-overload]
        with pytest.raises(TypeError):
            values[0:1] = array.array("d", [5.0])  # type: ignore[call-overload]

    def test_slice_assignment_of_the_same_length_overwrites(self) -> None:
        values = array.array("i", range(6))

        values[1:3] = array.array("i", [8, 9])

        assert values.tolist() == [0, 8, 9, 3, 4, 5]

    def test_an_extended_slice_is_overwritten_in_place(self) -> None:
        values = array.array("i", range(6))

        values[::2] = array.array("i", [7, 8, 9])

        assert values.tolist() == [7, 1, 8, 3, 9, 5]
        with pytest.raises(ValueError, match="extended slice of size 3"):
            values[::2] = array.array("i", [1, 2])

    def test_an_empty_array_deletes_an_extended_slice(self) -> None:
        """The one extended-slice assignment that changes the length, and so
        the one that shifts the items after it."""
        values = array.array("i", range(6))

        values[::2] = array.array("i")

        assert values.tolist() == [1, 3, 5]

    def test_deleting_an_extended_slice(self) -> None:
        values = array.array("i", range(6))

        del values[::2]

        assert values.tolist() == [1, 3, 5]

    def test_add_needs_an_array_of_the_same_code(self) -> None:
        values = array.array("i", [1])

        assert (values + array.array("i", [2])).tolist() == [1, 2]
        with pytest.raises(TypeError, match="can only append array"):
            values + [2]  # type: ignore[operator]  # noqa: B018
        with pytest.raises(TypeError):
            values + array.array("d", [2.0])  # type: ignore[operator]  # noqa: B018

    def test_repetition_from_either_side(self) -> None:
        values = array.array("i", [1, 2])

        assert 2 * values == values * 2 == array.array("i", [1, 2, 1, 2])
        values *= 3
        assert len(values) == 6

    def test_a_value_out_of_range_raises(self) -> None:
        values = array.array("b", [0])

        with pytest.raises(OverflowError):
            values[0] = 128


class TestMemoryview:
    """`memoryview(a)` shares the buffer, and a live view blocks resizing."""

    def test_the_view_shares_memory(self) -> None:
        values = array.array("i", [1, 2, 3])
        view = memoryview(values)

        values[0] = 10

        assert view[0] == 10
        view.release()

    @pytest.mark.parametrize(
        "resize",
        [
            lambda a: a.append(4),
            lambda a: a.pop(),
            lambda a: a.extend([4]),
            lambda a: a.__delitem__(slice(0, 1)),
        ],
        ids=["append", "pop", "extend", "del slice"],
    )
    def test_a_live_view_blocks_resizing(self, resize: Callable[[Any], Any]) -> None:
        values = array.array("i", [1, 2, 3])
        view = memoryview(values)

        with pytest.raises(BufferError, match="exporting buffers"):
            resize(values)

        view.release()
        resize(values)


class TestBufferRelease:
    """Two views taken independently with `memoryview(a)` each hold the
    buffer: the array resizes again only once both are released."""

    @pytest.mark.skipif(sys.version_info < (3, 13), reason="clear() was added in 3.13")
    def test_a_live_view_blocks_clear(self) -> None:
        values = array.array("i", [1, 2, 3])
        view = memoryview(values)

        with pytest.raises(BufferError, match="exporting buffers"):
            values.clear()  # pyright: ignore[reportAttributeAccessIssue]

        view.release()
        values.clear()  # pyright: ignore[reportAttributeAccessIssue]
        assert len(values) == 0

    def test_resizing_waits_for_the_last_view(self) -> None:
        values = array.array("i", [1, 2, 3])
        first, second = memoryview(values), memoryview(values)

        first.release()
        with pytest.raises(BufferError, match="exporting buffers"):
            values.append(4)

        second.release()
        values.append(4)
        assert len(values) == 4

    @pytest.mark.skipif(sys.version_info < (3, 12), reason="__buffer__ was added in 3.12")
    def test_the_buffer_dunders(self) -> None:
        values = array.array("i", [1, 2, 3])

        view = values.__buffer__(0)  # pyright: ignore[reportAttributeAccessIssue]

        assert isinstance(view, memoryview)
        with pytest.raises(BufferError, match="exporting buffers"):
            values.append(4)
        values.__release_buffer__(view)  # pyright: ignore[reportAttributeAccessIssue]
        with pytest.raises(ValueError, match="released"):
            view.nbytes  # noqa: B018
        values.append(4)
        assert len(values) == 4


class TestTypeCodes:
    """The type code fixes `itemsize`; the C integer codes fix only minimums."""

    MINIMUMS = {"h": 2, "H": 2, "i": 2, "I": 2, "l": 4, "L": 4, "q": 8, "Q": 8}

    def test_the_container_and_the_codes_follow_the_version(self) -> None:
        added = {"e", "Zf", "Zd"}

        if sys.version_info >= (3, 15):
            assert type(array.typecodes) is tuple
            assert added <= set(array.typecodes)
        else:
            assert type(array.typecodes) is str
            assert not added & set(array.typecodes)

    @pytest.mark.skipif(sys.version_info < (3, 15), reason="version: these codes are 3.15+")
    def test_the_codes_added_in_3_15_hold_halves_and_complex_values(self) -> None:
        make: Any = array.array

        assert (make("e", [1.5]).tolist(), make("e").itemsize) == ([1.5], 2)
        assert (make("Zf", [1 + 2j]).tolist(), make("Zf").itemsize) == ([1 + 2j], 8)
        assert (make("Zd", [1 + 2j]).tolist(), make("Zd").itemsize) == ([1 + 2j], 16)

    def test_fixed_and_minimum_sizes(self) -> None:
        assert array.array("b").itemsize == array.array("B").itemsize == 1
        assert array.array("f").itemsize == 4
        assert array.array("d").itemsize == 8
        for code, minimum in self.MINIMUMS.items():
            assert array.array(code).itemsize >= minimum, code

    def test_typecodes_lists_the_numeric_codes(self) -> None:
        assert set("bBhHiIlLqQfd") <= set(array.typecodes)
        assert array.ArrayType is array.array

    def test_typecode_and_itemsize_are_fixed(self) -> None:
        values = array.array("d", [1.0])

        values.extend([2.0] * 1_000)

        assert values.typecode == "d"
        assert values.itemsize == 8

    @pytest.mark.skipif(sys.version_info < (3, 13), reason="'w' was added in 3.13")
    def test_w_is_a_four_byte_character(self) -> None:
        values = _unicode(3)

        assert "w" in array.typecodes
        assert values.itemsize == 4
        assert values.tounicode() == "xxx"
        values.fromunicode("é")
        assert values.tounicode() == "xxxé"

    @pytest.mark.skipif(sys.version_info < (3, 13), reason="deprecated with a warning in 3.13")
    def test_u_warns(self) -> None:
        with pytest.warns(DeprecationWarning, match="'u' type code"):
            array.array("u")

    @pytest.mark.skipif(sys.version_info < (3, 12), reason="array became generic in 3.12")
    def test_class_getitem_builds_an_alias(self) -> None:
        alias = array.array[int]

        assert isinstance(alias, types.GenericAlias)
        assert alias.__origin__ is array.array

    def test_unicode_conversions_need_a_unicode_array(self) -> None:
        with pytest.raises(ValueError, match="unicode type arrays"):
            array.array("i").tounicode()
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            assert array.array("u", "ab").tounicode() == "ab"


class TestMemoryAgainstAList:
    """`getsizeof()` of a list counts pointers, not the objects they reach;
    an array's counts its packed items."""

    VALUES = list(range(2_000, 12_000))

    def test_the_values_are_distinct_objects(self) -> None:
        def fresh(value: int) -> int:
            return int(str(value))

        # The cache ends at 256 before 3.15 and at 1,024 from 3.15.
        assert fresh(2_000) is not fresh(2_000), "2,000 is outside the small-int cache"

    def test_an_int_array_is_smaller_than_the_list_s_pointers(self) -> None:
        packed = array.array("i", self.VALUES)

        assert sys.getsizeof(packed) < sys.getsizeof(self.VALUES)

    def test_getsizeof_leaves_out_the_list_s_objects(self) -> None:
        shallow = sys.getsizeof(self.VALUES)
        reachable = shallow + sum(sys.getsizeof(value) for value in self.VALUES)

        assert reachable > 2 * shallow

    def test_an_array_s_payload_is_its_items(self) -> None:
        packed = array.array("i", self.VALUES)
        payload = sys.getsizeof(packed) - sys.getsizeof(array.array("i"))

        assert len(packed) * packed.itemsize <= payload < len(packed) * packed.itemsize * 1.1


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
        line, source = next((n, s) for n, s in _blocks() if "sys.getsizeof(values) == full" in s)
        mutated = source.replace(
            "sys.getsizeof(values) == full", "sys.getsizeof(values) != full", 1
        )

        assert mutated != source, f"the mutation matched nothing in {PAGE.name}:{line}"
        assert _run_block(mutated, tmp_path).returncode != 0
