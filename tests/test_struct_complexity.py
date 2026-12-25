"""Tests for docs/stdlib/struct.md.

The page prices one record at a time: compiling is linear in the format
string, packing writes every byte of the record, unpacking builds one value
per field and copies the bytes of `s` fields, and the module-level functions
put a cache of compiled formats in front of all of it. Space claims are
settled by traced allocation and `Struct.__sizeof__()`, which separate the
states by orders of magnitude and need no tolerance; the cache and the buffer
export are settled by observation; growth in time uses ratios over a 100x
span of sizes.

Measurement scope:

* `Struct()` stores a repeat count rather than expanding it:
  `Struct('i')`, `Struct('1000000i')` and `Struct('1000000s')` report the
  same `__sizeof__()`, while `'i' * 1000` reports 999 more codes than `'i'`.
  Compiling `'i' * 20,000` and `'i' * 200,000` peaks at more than 5x and
  less than 20x apart, and in a timing test 100x the format costs between
  20x and 1,000x.
* `pack()` of `'1000000x'` and of `'1000000s'` with an empty argument each
  peak at over a million bytes; `pack_into()` of the million pad bytes into a
  buffer filled with `0xff` peaks under 1 KB, leaves the same buffer object
  and zeroes every byte. A ten-million-byte argument to a `'2s'` field peaks
  under 1 KB and returns two bytes. Timing tests take `pack()` from 1,000 to
  100,000 `i` fields, under the `@`, `<` and `>` prefixes, and from 100,000 to
  ten million pad bytes; the field step costs more than 20x, the byte step
  more than 10x, and each less than 1,000x.
* `unpack()` of a million pad bytes returns `()` with a traced peak of zero,
  and in a timing test ten million pad bytes cost under 3x what ten thousand
  do. A million-byte `s` field peaks over a million bytes. Unpacking 20,000
  and 200,000 `q` fields holding values above a million peaks more than 8x
  apart, and in a timing test 1,000 to 100,000 fields costs between 20x and
  1,000x. A `'1000p'` field holding 999 bytes unpacks 255.
* `unpack_from()` at an offset five million bytes into a ten-million-byte
  object peaks under 1 KB. `iter_unpack()` over the same object peaks under
  1 KB to create and under 1 KB per `next()`; a `bytearray` raises
  `BufferError` on `extend()` while the iterator is open and accepts it once
  the iterator is exhausted. A buffer that is not a multiple of the record
  size raises `struct.error`.
* The iterator is its own `iter()`, and a loop after a `break` starts at the
  next record. A record overwritten in the buffer just before the step that
  reaches it is read with its new value, the first one included, so no step
  unpacks ahead.
  `__length_hint__()` counts 3, 2, 1, 0 over three records and stays 0 after
  `StopIteration`; in a timing test 1,000x the records costs it under 5x.
  One `next()` over records of 20,000 and 200,000 `q` fields peaks more than
  8x apart, over a million-byte `s` field peaks above a million bytes, and in
  a timing test 1,000 to 100,000 fields costs between 20x and 1,000x.
* `Struct.__init__()` with a different format replaces `format` and `size`,
  with a `FutureWarning` on Python 3.15+ and no warning before it; replacing
  `'i'` by `'h' * 20,000` and `'h' * 200,000` peaks between 5x and 20x apart,
  and in a timing test 100x the format costs between 20x and 1,000x. With the
  same 20,000 characters in another `str` or in `bytes` the call has a traced
  peak of zero, no warning and the first string still held on 3.15+, and
  allocates over 100 KB of codes before it.
* `Struct.__sizeof__()` is the same for `'i'` with and without 1,000 leading
  spaces, so the stored string is not in it; `sys.getsizeof()` is never less.
  In a timing test 1,000 to 100,000 codes costs between 20x and 1,000x.
* `repr()` spells the format on Python 3.13+, where 20,000 and 200,000
  characters peak between 5x and 20x apart and in a timing test 100x the
  format costs between 20x and 1,000x; before it `Struct.__repr__` is
  `object`'s.
* Assigning or deleting `format`, `size` or a new name raises
  `AttributeError`. `pickle.dumps()` and `__reduce_ex__()` at every protocol
  from 0 to `pickle.HIGHEST_PROTOCOL`, `__reduce__()`, `copy.copy()` and
  `copy.deepcopy()` raise `TypeError`. Two `Struct` objects from one format
  string are unequal, and `__eq__` and `__hash__` are `object`'s. Subclasses
  of `Struct`, which can add state and methods, are not varied.
* The format cache is observed through `calcsize()`, whose result is a small
  int: after `_clearcache()` a first call has a nonzero traced peak and a
  second call, with an equal string built separately, a peak of zero. After
  100 distinct formats the first is still a zero-peak hit; one more distinct
  format makes the most recently added of the 100 a miss, which an LRU
  eviction would not, and a second pass over those 101 formats in
  turn misses on all 101 calls. The measured function is warmed on a format
  already in the cache, or has already run when no warm-up is possible.
* `Struct.format` of `'<4sIH'` returns an equal but distinct string on each
  access before 3.15 (one-character strings are shared by CPython, so not
  every format); from 3.15 it returns the very string passed to `Struct()`,
  and for a bytes format the same `str` on every access, and
  `Struct.size` equals `calcsize()`.
* The count and buffer-size checks are observed to run before conversion:
  values whose `__index__` counts its calls are never converted when `pack()`
  gets too few of them or `pack_into()` gets a buffer too small.
* `Zf` and `Zd` pack the bytes `F` and `D` do on Python 3.15+ and are rejected
  before.
* `F` and `D` round-trip complex values on Python 3.14+ and raise
  `struct.error` before it.
* Every fenced Python block runs in its own subprocess, and a mutated
  assertion in one of them is asserted to fail.

Not settled here:

* Pricing one value's conversion at O(1) is a cost-model assumption. It
  holds for ints, floats and bytes; an `__index__`, `__float__` or
  `__bool__` supplied by the caller runs at its own cost, and very wide ints
  are not varied.
* Hashing a format string built fresh for each call is O(m) and hashing a
  literal is paid once: that is `str` hashing, not `struct`, and is not
  measured here.
* The cache's capacity of 100 is read from `MAXCACHE` in Modules/_struct.c
  (the same on every supported version); the test pins it on the running
  interpreter only.
* Native (`@`) sizes and alignment are the platform's; only Linux is
  measured, and the example asserts only that `'@ci'` is larger than
  `'=ci'`.
* The O(k + B) and O(k + t) bounds are read from `s_pack_internal()` and
  `s_unpack_internal()` in Modules/_struct.c. The tests show each variable
  moves the cost of the operation it is varied on, not that the terms add.
  Byte order is varied only for `pack()` of `i` fields.
* From 3.15, `Struct.__init__()` with the format already held compares the two
  strings, which is O(m); that bound is read from `same_format()` in
  Modules/_struct.c and only the absence of a compile is observed.
* Calling `Struct.__init__()` while an iterator from the same object is open
  is not varied: the iterator reads the object's current format, so its
  bounds and its length hint assume the format stays put.
* The growth of one `next()` in time is varied in k only; t is varied in
  space, at one width. Records that are all pad bytes, whose k and t are
  both zero, still cost a step each and are not measured.
* `iter_unpack()` also rejects a zero-size format; that precondition is not
  exercised.
"""

from __future__ import annotations

import copy
import operator
import pathlib
import pickle
import re
import struct
import subprocess
import sys
import textwrap
import time
import tracemalloc
import warnings
from collections.abc import Callable
from typing import Any

import pytest

PAGE = pathlib.Path(__file__).parent.parent / "docs" / "stdlib" / "struct.md"
EXPECTED_BLOCKS = 7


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
    """Peak traced allocation while func runs, after one untraced warm-up call."""
    func()
    tracemalloc.start()
    try:
        func()
        return tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()


def assert_grows_linearly(label: str, small: float, large: float) -> None:
    """A 100x step in size: linear predicts 100x, constant 1x, quadratic 10,000x."""
    ratio = large / small
    assert 20 < ratio < 1_000, f"{label}: 100x the size cost x{ratio:.1f}"


class CountingIndex:
    """An integer-like value that records how often it is converted."""

    calls = 0

    def __index__(self) -> int:
        CountingIndex.calls += 1
        return 1


class TestCompilingIsLinearInTheFormat:
    """`struct.Struct(format)` | O(m) | O(m).

    m counts format characters, so a repeat count costs its digits and not
    the fields it describes.
    """

    def test_a_repeat_count_is_stored_not_expanded(self) -> None:
        one = struct.Struct("i").__sizeof__()
        assert struct.Struct("1000000i").__sizeof__() == one
        assert struct.Struct("1000000s").__sizeof__() == one

    def test_each_format_character_is_one_code(self) -> None:
        one = struct.Struct("i").__sizeof__()
        per_code = struct.Struct("ii").__sizeof__() - one

        assert per_code > 0
        assert struct.Struct("i" * 1000).__sizeof__() == one + 999 * per_code

    def test_compile_space_grows_with_the_format(self) -> None:
        small_format, large_format = "i" * 20_000, "i" * 200_000

        small = peak_bytes(lambda: struct.Struct(small_format))
        large = peak_bytes(lambda: struct.Struct(large_format))

        assert 5 < large / small < 20, f"10x the format peaked x{large / small:.1f}"

    @pytest.mark.timing
    def test_compile_time_is_linear_in_the_format(self) -> None:
        small_format, large_format = "i" * 1_000, "i" * 100_000

        small = best_ns(lambda: struct.Struct(small_format), inner=20)
        large = best_ns(lambda: struct.Struct(large_format))

        assert_grows_linearly("Struct()", small, large)


class TestReinitializingCompilesAgain:
    """`Struct.__init__(format)` on a built `Struct` | O(m) | O(m): a different
    format replaces the first, and from 3.15 the same one is kept."""

    @staticmethod
    def replace(record: struct.Struct, fmt: str) -> None:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", FutureWarning)
            record.__init__(fmt)

    def test_a_different_format_replaces_the_first(self) -> None:
        record = struct.Struct("<hi")

        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            record.__init__("<qq")

        assert (record.format, record.size) == ("<qq", 16)
        assert record.pack(1, 2) == struct.pack("<qq", 1, 2)
        expected = [FutureWarning] if sys.version_info >= (3, 15) else []
        assert [warning.category for warning in caught] == expected

    def test_the_same_format_is_compiled_again_only_before_315(self) -> None:
        text = "i" * 20_000
        record = struct.Struct(text)
        equal = "".join(["i"] * 20_000)
        assert equal == text and equal is not text

        for again in (equal, text.encode()):
            with warnings.catch_warnings():
                warnings.simplefilter("error")
                peak = peak_bytes(lambda again=again: record.__init__(again))

            assert record.format == text
            if sys.version_info >= (3, 15):
                assert peak == 0, f"keeping the same format allocated {peak}"
                assert record.format is text, "the string held was replaced"
            else:
                assert peak > 100_000, f"compiling 20,000 codes again peaked at {peak}"

    def test_space_grows_with_the_new_format(self) -> None:
        small_format, large_format = "h" * 20_000, "h" * 200_000

        small = peak_bytes(lambda: self.replace(struct.Struct("i"), small_format))
        large = peak_bytes(lambda: self.replace(struct.Struct("i"), large_format))

        assert 5 < large / small < 20, f"10x the format peaked x{large / small:.1f}"

    @pytest.mark.timing
    def test_time_grows_with_the_new_format(self) -> None:
        small_format, large_format = "h" * 1_000, "h" * 100_000

        small = best_ns(lambda: self.replace(struct.Struct("i"), small_format), inner=20)
        large = best_ns(lambda: self.replace(struct.Struct("i"), large_format))

        assert_grows_linearly("Struct.__init__()", small, large)


class TestGetsizeofWalksTheCodes:
    """`sys.getsizeof(s)`, `Struct.__sizeof__()` | O(m) | O(1): counts compiled
    codes, not repeats and not the stored format string."""

    def test_the_format_string_is_not_counted(self) -> None:
        plain, padded = struct.Struct("i"), struct.Struct(" " * 1000 + "i")

        assert len(padded.format) == 1001
        assert padded.__sizeof__() == plain.__sizeof__()
        assert sys.getsizeof(padded) == sys.getsizeof(plain) >= plain.__sizeof__()

    def test_the_walk_allocates_under_a_kilobyte(self) -> None:
        record = struct.Struct("i" * 100_000)
        assert peak_bytes(record.__sizeof__) < 1_000

    @pytest.mark.timing
    def test_time_grows_with_the_codes(self) -> None:
        small, large = struct.Struct("i" * 1_000), struct.Struct("i" * 100_000)

        small_ns = best_ns(small.__sizeof__, inner=200)
        large_ns = best_ns(large.__sizeof__, inner=5)

        assert_grows_linearly("Struct.__sizeof__()", small_ns, large_ns)


class TestReprShowsTheFormat:
    """`repr(s)`, `Struct.__repr__()` | O(m) | O(m) | Python 3.13+."""

    @pytest.mark.skipif(sys.version_info < (3, 13), reason="added in 3.13")
    def test_it_spells_the_format(self) -> None:
        assert repr(struct.Struct("<hi")) == "Struct('<hi')"

    @pytest.mark.skipif(sys.version_info >= (3, 13), reason="Struct has its own from 3.13")
    def test_it_is_the_default_before_313(self) -> None:
        assert struct.Struct.__repr__ is object.__repr__
        assert "<hi" not in repr(struct.Struct("<hi"))

    @pytest.mark.skipif(sys.version_info < (3, 13), reason="added in 3.13")
    def test_space_grows_with_the_format(self) -> None:
        small, large = struct.Struct("i" * 20_000), struct.Struct("i" * 200_000)

        ratio = peak_bytes(lambda: repr(large)) / peak_bytes(lambda: repr(small))

        assert 5 < ratio < 20, f"10x the format peaked x{ratio:.1f}"

    @pytest.mark.timing
    @pytest.mark.skipif(sys.version_info < (3, 13), reason="added in 3.13")
    def test_time_grows_with_the_format(self) -> None:
        small, large = struct.Struct("i" * 1_000), struct.Struct("i" * 100_000)

        small_ns = best_ns(lambda: repr(small), inner=50)
        large_ns = best_ns(lambda: repr(large))

        assert_grows_linearly("repr()", small_ns, large_ns)


class TestPackWritesTheWholeRecord:
    """`pack()` | O(k + B) | O(B) and `pack_into()` | O(k + B) | O(1).

    Pad bytes and short `s` arguments still cost the output their bytes,
    because the record is zero-filled before any field is written.
    """

    def test_pack_allocates_the_whole_record(self) -> None:
        pad = struct.Struct("1000000x")
        text = struct.Struct("1000000s")

        pad_peak = peak_bytes(pad.pack)
        text_peak = peak_bytes(lambda: text.pack(b""))

        assert pad_peak > 1_000_000, f"packing a million pad bytes peaked at {pad_peak}"
        assert text_peak > 1_000_000, f"packing an empty 1,000,000s field peaked at {text_peak}"
        assert text.pack(b"") == bytes(1_000_000)

    def test_pack_into_writes_every_byte_and_allocates_no_output(self) -> None:
        pad = struct.Struct("1000000x")
        buffer = bytearray(b"\xff" * 1_000_000)
        before = id(buffer)

        peak = peak_bytes(lambda: pad.pack_into(buffer, 0))

        assert peak < 1_000, f"pack_into() of a million bytes allocated {peak}"
        assert id(buffer) == before
        assert buffer.count(0) == 1_000_000, "every pad byte was zeroed in place"

    def test_pack_into_writes_at_the_offset(self) -> None:
        buffer = bytearray(12)
        struct.pack_into("<i", buffer, 8, 7)
        assert buffer == bytearray(8) + struct.pack("<i", 7)

    def test_a_long_argument_costs_the_field_width(self) -> None:
        field = struct.Struct("2s")
        argument = b"x" * 10_000_000

        peak = peak_bytes(lambda: field.pack(argument))

        assert field.pack(argument) == b"xx"
        assert peak < 1_000, f"a 2-byte field took {peak} bytes from a 10 MB argument"

    @pytest.mark.timing
    def test_pack_time_grows_with_fields(self) -> None:
        small, large = struct.Struct("1000i"), struct.Struct("100000i")
        small_values, large_values = tuple(range(1_000)), tuple(range(100_000))

        small_ns = best_ns(lambda: small.pack(*small_values), inner=20)
        large_ns = best_ns(lambda: large.pack(*large_values))

        assert_grows_linearly("pack() in fields", small_ns, large_ns)

    @pytest.mark.timing
    @pytest.mark.skipif(
        sys.platform == "win32",
        reason="on Windows a new buffer above about 1 MB is freshly committed, zero-filled "
        "pages, so the 100 KB to 10 MB step crosses from cache-resident to page-faulting memory",
    )
    def test_pack_time_grows_with_bytes(self) -> None:
        small, large = struct.Struct("100000x"), struct.Struct("10000000x")

        small_ns = best_ns(small.pack, inner=20)
        large_ns = best_ns(large.pack)

        ratio = large_ns / small_ns
        assert 10 < ratio < 1_000, f"pack() of 100x the pad bytes cost x{ratio:.1f}"


class TestUnpackBuildsOneValuePerField:
    """`unpack()` | O(k + t) | O(k + t).

    Pad bytes produce no value and are not read; `s` fields copy their bytes
    into the result; a `p` field returns at most 255 bytes.
    """

    def test_pad_bytes_are_not_read(self) -> None:
        pad = struct.Struct("1000000x")
        data = pad.pack()

        peak = peak_bytes(lambda: pad.unpack(data))

        assert pad.unpack(data) == ()
        assert peak == 0, f"unpacking a million pad bytes allocated {peak}"

    @pytest.mark.timing
    def test_pad_bytes_cost_no_time(self) -> None:
        small, large = struct.Struct("10000x"), struct.Struct("10000000x")
        small_data, large_data = small.pack(), large.pack()

        small_ns = best_ns(lambda: small.unpack(small_data), inner=1_000)
        large_ns = best_ns(lambda: large.unpack(large_data), inner=1_000)

        assert large_ns < small_ns * 3, (
            f"1,000x the pad bytes should not cost more: {small_ns:.0f}ns vs {large_ns:.0f}ns"
        )

    def test_string_fields_carry_their_bytes(self) -> None:
        text = struct.Struct("1000000s")
        data = text.pack(b"y" * 1_000_000)

        peak = peak_bytes(lambda: text.unpack(data))

        assert text.unpack(data) == (data,)
        assert peak > 1_000_000, f"unpacking a million-byte field peaked at {peak}"

    def test_result_space_grows_with_fields(self) -> None:
        small, large = struct.Struct("20000q"), struct.Struct("200000q")
        small_data = small.pack(*range(1_000_000, 1_020_000))
        large_data = large.pack(*range(1_000_000, 1_200_000))

        small_peak = peak_bytes(lambda: small.unpack(small_data))
        large_peak = peak_bytes(lambda: large.unpack(large_data))

        assert large_peak > small_peak * 8, (
            f"10x the fields peaked at {small_peak} then {large_peak}"
        )

    def test_a_pascal_string_returns_at_most_255_bytes(self) -> None:
        (value,) = struct.unpack("1000p", struct.pack("1000p", b"x" * 999))
        assert value == b"x" * 255

    @pytest.mark.timing
    def test_unpack_time_grows_with_fields(self) -> None:
        small, large = struct.Struct("1000q"), struct.Struct("100000q")
        small_data = small.pack(*range(1_000_000, 1_001_000))
        large_data = large.pack(*range(1_000_000, 1_100_000))

        small_ns = best_ns(lambda: small.unpack(small_data), inner=20)
        large_ns = best_ns(lambda: large.unpack(large_data))

        assert_grows_linearly("unpack() in fields", small_ns, large_ns)


class TestBuffersAreNotCopied:
    """`unpack_from()` unpacks the B-byte record at an offset; `iter_unpack()` is O(1) to
    create and O(k + t) per record, and holds an export of the buffer."""

    DATA = bytes(10_000_000)

    def test_unpack_from_does_not_copy_the_buffer(self) -> None:
        data = self.DATA

        peak = peak_bytes(lambda: struct.unpack_from("<i", data, 5_000_000))

        assert struct.unpack_from("<i", data, offset=5_000_000) == (0,)
        assert peak < 1_000, f"unpack_from() on 10 MB allocated {peak}"

    def test_creating_an_iterator_does_not_copy_the_buffer(self) -> None:
        data = self.DATA
        record = struct.Struct("<ii")

        peak = peak_bytes(lambda: record.iter_unpack(data))

        assert peak < 1_000, f"iter_unpack() over 10 MB allocated {peak}"

    def test_each_step_unpacks_one_record(self) -> None:
        records = struct.iter_unpack("<ii", self.DATA)

        peak = peak_bytes(lambda: next(records))

        assert next(records) == (0, 0)
        assert peak < 1_000, f"one step over a 10 MB buffer allocated {peak}"

    def test_the_buffer_stays_exported_until_exhaustion(self) -> None:
        buffer = bytearray(struct.pack("<3h", 1, 2, 3))
        records = struct.iter_unpack("<h", buffer)

        with pytest.raises(BufferError):
            buffer.extend(b"\x00\x00")

        assert list(records) == [(1,), (2,), (3,)]
        buffer.extend(b"\x00\x00")
        assert len(buffer) == 8

    def test_the_buffer_must_hold_whole_records(self) -> None:
        with pytest.raises(struct.error, match="multiple of 4"):
            struct.iter_unpack("<i", b"123456")


class TestTheUnpackIterator:
    """`iter()`, `next()` and `operator.length_hint()` on what `iter_unpack()`
    returns: its own iterator, one record per step, an exact count left."""

    def test_iter_returns_the_iterator(self) -> None:
        records = struct.iter_unpack("<h", struct.pack("<3h", 1, 2, 3))
        assert iter(records) is records

        for record in records:
            assert record == (1,)
            break

        assert list(records) == [(2,), (3,)]

    def test_a_record_is_unpacked_when_it_is_reached(self) -> None:
        buffer = bytearray(struct.pack("<3h", 1, 2, 3))
        records = struct.iter_unpack("<h", buffer)

        for offset, value in ((0, 7), (2, 8), (4, 9)):
            struct.pack_into("<h", buffer, offset, value)
            assert next(records) == (value,)

    def test_the_length_hint_is_the_records_left(self) -> None:
        records = struct.Struct("<h").iter_unpack(bytes(6))
        hints = [operator.length_hint(records)]
        for _ in range(3):
            next(records)
            hints.append(records.__length_hint__())  # type: ignore[attr-defined]

        assert hints == [3, 2, 1, 0]
        with pytest.raises(StopIteration):
            next(records)
        assert operator.length_hint(records) == 0

    @pytest.mark.timing
    def test_the_length_hint_does_not_grow_with_the_records(self) -> None:
        small = struct.iter_unpack("<i", bytes(8_000))
        large = struct.iter_unpack("<i", bytes(8_000_000))

        small_ns = best_ns(lambda: operator.length_hint(small), inner=1_000)
        large_ns = best_ns(lambda: operator.length_hint(large), inner=1_000)

        assert large_ns < small_ns * 5, (
            f"1,000x the records: {small_ns:.0f}ns against {large_ns:.0f}ns"
        )

    def test_step_space_grows_with_the_fields_and_the_string_bytes(self) -> None:
        def step_peak(fmt: str, data: bytes) -> int:
            records = struct.iter_unpack(fmt, data * 2)
            return peak_bytes(lambda: next(records))

        small = step_peak("20000q", struct.pack("20000q", *range(1_000_000, 1_020_000)))
        large = step_peak("200000q", struct.pack("200000q", *range(1_000_000, 1_200_000)))
        text = step_peak("1000000s", bytes(1_000_000))

        assert large > small * 8, f"10x the fields peaked at {small} then {large}"
        assert text > 1_000_000, f"a million-byte field peaked at {text}"

    @pytest.mark.timing
    def test_step_time_grows_with_the_fields(self) -> None:
        small_record = struct.pack("1000q", *range(1_000_000, 1_001_000))
        large_record = struct.pack("100000q", *range(1_000_000, 1_100_000))
        small = struct.iter_unpack("1000q", small_record * 140)
        large = struct.iter_unpack("100000q", large_record * 7)

        small_ns = best_ns(lambda: next(small), repeats=7, inner=20)
        large_ns = best_ns(lambda: next(large), repeats=7)

        assert_grows_linearly("next() in fields", small_ns, large_ns)


def _calcsize(fmt: str) -> int:
    return struct.calcsize(fmt)


def _lookup_peak(fmt: str, warm: str | None) -> int:
    """Traced peak of one calcsize(fmt), warming the function on a cached format.

    Pass warm=None only once _calcsize has already run, since a warm-up call
    would itself change the cache.
    """
    if warm is not None:
        _calcsize(warm)
    tracemalloc.start()
    try:
        _calcsize(fmt)
        return tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()


class TestTheFormatCache:
    """The module-level functions cache compiled formats: a hit compiles
    nothing, and the cache holds 100 formats and is emptied when it fills."""

    FORMATS = [f"{count}x" for count in range(100)]

    def test_a_hit_compiles_nothing(self) -> None:
        first, again = "".join(["<", "7", "x"]), "".join(["<", "7", "x"])
        assert first == again and first is not again
        struct._clearcache()  # type: ignore[attr-defined]
        _calcsize("<1x")  # the warm-up format, now cached

        miss = _lookup_peak(first, warm="<1x")
        hit = _lookup_peak(again, warm="<1x")

        assert miss > 0, "a miss compiles the format"
        assert hit == 0, f"an equal format string found in the cache allocated {hit}"

    def test_the_cache_is_emptied_when_it_fills(self) -> None:
        struct._clearcache()  # type: ignore[attr-defined]
        for fmt in self.FORMATS:
            _calcsize(fmt)

        assert _lookup_peak(self.FORMATS[0], warm=self.FORMATS[50]) == 0, (
            "100 formats fit in the cache"
        )

        _calcsize("100x")

        assert _lookup_peak(self.FORMATS[99], warm="100x") > 0, "the 101st format emptied the cache"
        struct._clearcache()  # type: ignore[attr-defined]

    def test_more_than_100_formats_in_turn_miss_on_every_call(self) -> None:
        formats = [*self.FORMATS, "100x"]
        struct._clearcache()  # type: ignore[attr-defined]
        for fmt in formats:
            _calcsize(fmt)

        misses = sum(_lookup_peak(fmt, warm=None) > 0 for fmt in formats)

        assert misses == len(formats), f"{misses} of {len(formats)} calls in turn missed"
        struct._clearcache()  # type: ignore[attr-defined]


class TestStructAttributes:
    """`Struct.format` | O(m) | O(m), O(1) from 3.15, and `Struct.size` | O(1) | O(1)."""

    @pytest.mark.skipif(sys.version_info >= (3, 15), reason="3.15 stores the string")
    def test_format_is_a_new_string_on_each_access(self) -> None:
        header = struct.Struct("<4sIH")
        assert header.format == "<4sIH"
        assert header.format is not header.format

    @pytest.mark.skipif(sys.version_info < (3, 15), reason="3.15 stores the string")
    def test_format_is_the_stored_string_from_315(self) -> None:
        text = "<4sIH"
        assert struct.Struct(text).format is text
        from_bytes = struct.Struct(b"<4sIH")
        assert from_bytes.format == text
        assert from_bytes.format is from_bytes.format

    def test_size_is_calcsize(self) -> None:
        for fmt in ("i", "3i", "10s", "<ihb", "!IH", "@ci"):
            assert struct.Struct(fmt).size == struct.calcsize(fmt)
            assert struct.Struct(fmt).__getattribute__("size") == struct.calcsize(fmt)

    @pytest.mark.parametrize("name", ["format", "size", "label"])
    def test_attributes_can_be_neither_set_nor_deleted(self, name: str) -> None:
        record = struct.Struct("<hi")

        with pytest.raises(AttributeError):
            setattr(record, name, "i")
        with pytest.raises(AttributeError):
            delattr(record, name)

        assert (record.format, record.size) == ("<hi", 6)


class TestAStructIsNotAValue:
    """`pickle.dumps(s)` | O(1) | O(1): `TypeError`, and equality is identity."""

    @pytest.mark.parametrize("attempt", [copy.copy, copy.deepcopy, struct.Struct.__reduce__])
    def test_copying_raises(self, attempt: Callable[[Any], Any]) -> None:
        with pytest.raises(TypeError, match="cannot pickle"):
            attempt(struct.Struct("<hi"))

    @pytest.mark.parametrize("protocol", range(pickle.HIGHEST_PROTOCOL + 1))
    def test_pickling_raises_at_every_protocol(self, protocol: int) -> None:
        record = struct.Struct("<hi")
        with pytest.raises(TypeError, match="cannot pickle"):
            pickle.dumps(record, protocol)
        with pytest.raises(TypeError, match="cannot pickle"):
            record.__reduce_ex__(protocol)

    def test_the_format_pickles_in_its_place(self) -> None:
        record = struct.Struct("<hi")
        restored = struct.Struct(pickle.loads(pickle.dumps(record.format)))
        assert restored.pack(1, 2) == record.pack(1, 2)

    def test_equality_is_identity(self) -> None:
        first, second = struct.Struct("<hi"), struct.Struct("<hi")

        assert first == first
        assert first != second
        assert len({first, second}) == 2
        assert struct.Struct.__eq__ is object.__eq__
        assert struct.Struct.__hash__ is object.__hash__


class TestErrorsComeBeforeConversion:
    """`struct.error` - count and size checks run against the compiled format
    before any value is converted."""

    def test_a_wrong_count_converts_nothing(self) -> None:
        CountingIndex.calls = 0

        with pytest.raises(struct.error, match="expected 2 items"):
            struct.pack("<hh", CountingIndex())

        assert CountingIndex.calls == 0

    def test_a_short_buffer_converts_nothing(self) -> None:
        CountingIndex.calls = 0

        with pytest.raises(struct.error, match="requires a buffer of at least"):
            struct.pack_into("<hh", bytearray(2), 0, CountingIndex(), CountingIndex())

        assert CountingIndex.calls == 0
        assert struct.pack("<h", CountingIndex()) == b"\x01\x00"
        assert CountingIndex.calls == 1, "the counter does count a conversion"

    def test_a_short_buffer_is_rejected_by_unpack(self) -> None:
        with pytest.raises(struct.error, match="4 bytes"):
            struct.unpack("<i", b"AB")

    def test_an_out_of_range_value_and_a_bad_format(self) -> None:
        with pytest.raises(struct.error, match="format requires"):
            struct.pack("<h", 70_000)
        with pytest.raises(struct.error, match="bad char"):
            struct.calcsize("z")


class TestByteOrderChangesTheLayoutNotTheBound:
    """The prefix picks byte order and alignment."""

    def test_native_alignment_pads(self) -> None:
        assert struct.calcsize("=ci") == 5
        assert struct.calcsize("@ci") > struct.calcsize("=ci")

    def test_standard_sizes_are_fixed_across_byte_orders(self) -> None:
        for prefix in ("<", ">", "!", "="):
            assert struct.calcsize(f"{prefix}i") == 4
            assert struct.calcsize(f"{prefix}q") == 8

    @pytest.mark.timing
    @pytest.mark.parametrize("prefix", ["<", ">"])
    def test_every_byte_order_grows_linearly(self, prefix: str) -> None:
        small, large = struct.Struct(f"{prefix}1000i"), struct.Struct(f"{prefix}100000i")
        small_values, large_values = tuple(range(1_000)), tuple(range(100_000))

        small_ns = best_ns(lambda: small.pack(*small_values), inner=20)
        large_ns = best_ns(lambda: large.pack(*large_values))

        assert_grows_linearly(f"pack() with {prefix!r}", small_ns, large_ns)


class TestComplexFormats:
    """Version Notes: `F` and `D` were added in Python 3.14, `Zf` and `Zd` in 3.15."""

    def test_the_two_letter_formats_are_3_15(self) -> None:
        for code, old in (("Zf", "F"), ("Zd", "D")):
            if sys.version_info >= (3, 15):
                packed = struct.pack(f"<{code}", 1 + 2j)
                assert packed == struct.pack(f"<{old}", 1 + 2j)
                assert struct.unpack(f"<{code}", packed) == (1 + 2j,)
            else:
                with pytest.raises(struct.error, match="bad char"):
                    struct.calcsize(f"<{code}")

    @pytest.mark.skipif(sys.version_info < (3, 14), reason="F and D arrived in 3.14")
    def test_complex_values_round_trip(self) -> None:
        assert struct.calcsize("<F") == 8
        assert struct.calcsize("<D") == 16
        assert struct.unpack("<F", struct.pack("<F", 1 + 2j)) == (1 + 2j,)
        assert struct.unpack("<D", struct.pack("<D", 1 + 2j)) == (1 + 2j,)

    @pytest.mark.skipif(sys.version_info >= (3, 14), reason="F and D exist from 3.14")
    def test_complex_formats_are_rejected_before_3_14(self) -> None:
        for code in ("F", "D"):
            with pytest.raises(struct.error, match="bad char"):
                struct.calcsize(f"<{code}")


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
    """Each block runs in its own subprocess, so the format cache cannot leak
    between them, and asserts its own result."""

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
        line, source = next((n, s) for n, s in _blocks() if "assert record.unpack(data) ==" in s)
        mutated = source.replace("(b'ok',)", "(b'no',)", 1)

        assert mutated != source, f"the mutation matched nothing in {PAGE.name}:{line}"
        assert _run_block(mutated, tmp_path).returncode != 0
