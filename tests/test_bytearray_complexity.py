"""Tests for docs/builtins/bytearray.md.

The page prices a bytearray as one resizable buffer with a start offset. A
modest increase overallocates it by an eighth, which makes appending
amortized O(1); removing a prefix advances the offset rather than moving the
tail, for `del ba[:k]` and for a shorter slice assigned at the front, which
still copies what it assigns; a change of length anywhere else shifts the
tail; and the splitting and transforming methods shared with `bytes` build
a new object, copying all n bytes even when nothing changed, where its
searches and predicates only read the buffer. Copies, temporaries and
identity are settled by traced allocation and `__alloc__()`, which need no
tolerance; error and value behaviour by what is
raised or returned; the growth classes a counter cannot reach by timing a
hundredfold step in one dimension. A row claiming O(1) has to come in under
x3 for that step, and a row claiming linearity between x10 and x1,000 - far
from the x1 of a constant and the x10,000 of a square.

Measurement scope:

* `len()`, `ba[i]`, `ba[i] = v` and `iter(ba)` cost the same at 100,000 and
  10,000,000 bytes, as do `append()`, `ba += bytes` of 100 bytes, `extend()`
  of 100 bytes, `pop()`, `del ba[0]`, `del ba[:10]`, `del ba[-1]`, a
  same-length slice assignment and a 10-byte slice. `pop(0)`, `insert(0, x)`,
  `insert()` at the middle, `remove()` of the first byte, deleting a middle
  slice and a length-changing slice assignment at the front all scale.
* Deleting from the front traces no allocation while the remainder stays
  above half the allocation. Crossing that threshold moves the remainder
  into a buffer of its own size, on every path that shrinks: `del ba[0]`,
  `del ba[:1]`, `pop(0)`, `remove()` and a shortening slice assignment each
  peak at the 500,000 bytes they carry over from a 1,000,000-byte buffer,
  and leave the allocation at the remainder. That is the O(n) side of those
  rows' space columns. 3.11-3.14 copy the remainder into a new buffer while
  the old one is still held; from 3.15 it is moved to the front of the
  buffer, which is then reallocated down, and tracemalloc counts the
  reallocated block whether or not the allocator moved it. Draining 1,000,000 bytes one `del ba[:1]` at a time costs
  under thirty times draining 100,000, where draining with `pop(0)` costs
  more than twenty times for a tenfold input. A `pop()` after `del ba[:499]`
  on a 1,000-byte buffer is observed to compact it within three calls, which
  is why that row reads amortized rather than O(1).
* A slice assigned from a 1,000,000-byte `bytes` peaks above 1,000,000 where
  the same bytes as a `bytearray` peak under 100,000, which is the temporary
  the row's space column names. Assigning a bytearray to its own slice takes
  the temporary as well, and growing a full 100,000-byte buffer by one byte
  peaks at the whole new buffer, which is the other O(n) in that column.
  Shortening a slice costs the same at both buffer sizes when the slice
  starts at the front, where the start offset moves as it does for `del` -
  with an empty replacement and with a one-byte one - and scales when it
  starts in the middle.
* A one-byte append to a 1,000-byte buffer leaves more allocated than the
  length, where extending an empty bytearray by 1,000,000 bytes leaves
  exactly the length plus `EXACT_FIT` (the terminating byte, and from 3.15
  the header of the `bytes` holding the buffer): the two halves of the
  growth policy. Building start to finish in 100-byte chunks scales with the total
  for `+=` and for `extend()`, as it does for `append()` one byte at a time.
  The append that runs out of buffer traces a peak of the whole new one,
  with the start offset moved or not, where an append with room to spare
  traces under 1,000 bytes: that is the amortized in its space column.
  Appending 2,000 bytes one at a time passes through fewer than 100 distinct
  `sys.getsizeof()` values, against 2,000 for a reallocation per append, and
  building a buffer start to finish scales with its length - which is the
  amortized claim itself, and the one thing timing a single `append()`
  cannot see, since the fastest of several samples skips the reallocating
  calls. Extending an empty bytearray with a 1,000,000-item generator peaks above
  2,000,000 bytes (the temporary plus the result); from a prepared `bytes`
  it peaks under 1,500,000. `bytes + b"y"` scales with the value it copies,
  which is the concatenation the page steers away from.
* Extending an empty bytearray is timed in batches of 20 calls at 100,000,
  1,000,000 and 10,000,000 bytes, and at 10,000, 100,000 and 1,000,000 list
  items. Each 10x operand step must cost between 3x and 40x, separating
  linear growth from constant and quadratic growth on both intervals.
  Operands are prepared outside the timing; each call allocates a fresh result.
* `ba[:]` of 10,000,000 traces a peak of at least 10,000,000 and
  `memoryview(ba)` under 1,000. Under a live view `append()`, `del`,
  `clear()` and `+=` raise `BufferError` while an item assignment succeeds.
* `clear()` on 100,000, 1,000,000 and 10,000,000 bytes leaves an allocation
  of at most one byte, with and without a deleted prefix. `reverse()` traces no allocation and
  scales; `copy()` traces a full-size peak. `resize()` (3.14+) costs the same
  at both sizes when shrinking by one byte and growing back, and scales when
  halving and regrowing. Shrinking each of those three buffer sizes to one
  preserves the first byte and leaves at most one byte plus `EXACT_FIT`
  allocated, with and without a deleted prefix.
* `take_bytes()` (3.15+): taking all 10,000,000 bytes of a buffer traces
  under 1,000 bytes where `bytes(ba)` traces all of them; taking 10 traces
  under 1,000 and leaves `__alloc__()` unchanged; taking all but 10 costs
  under a tenth of `bytes(ba)` on the same fresh 10,000,000-byte buffer,
  which rests on the allocator shrinking it in place; and
  after a one-byte `del` prefix taking everything scales between x10 and
  x1,000 from 100,000 to 10,000,000 bytes. The documented example's values,
  the `IndexError` outside the size and the `BufferError` under a view are
  asserted; before 3.15 the method is asserted absent.
* Searching: `find()`, `rfind()` and `in` for an absent byte, `count()` for a
  present one and `in` with a `bytes` pattern all scale with the buffer.
  `find()` over a 1,000-byte `start:end` region costs the same in 100,000-
  and 10,000,000-byte buffers, scales with the region, and traces under
  1,000 bytes for half of a 10,000,000-byte one. A 100,000- or
  10,000,000-byte pattern against a 100-byte bytearray costs the same for
  `find()`, `count()` and `in`.
  `startswith()` costs the same on both buffer sizes and scales with the
  prefix instead. A tuple of 10,000 empty candidates, with `start` past the
  end so none can match, costs more than ten times a tuple of 100, which is
  the q term of its row. The O(n·m) reverse search is separated from the two-way
  forward one by holding a 100,000-byte buffer fixed and growing the pattern
  from 100 to 1,000 bytes, in the two shapes that each defeat one direction.
  Against a pattern mismatching at its second byte - rejected at once by any
  forward search, and compared in full at every position by a reverse one -
  `rfind()`, `rsplit()` and `rpartition()` each cost between x4 and x50,
  where `find()`, `count()`, `split()`, `partition()` and `replace()` stay
  flat. Against one mismatching only at its second-to-last byte, which is
  what turns a naive forward scan quadratic, all eight come in under x3: that is the forward
  search's linear-time fallback, which the reverse search has no equivalent
  of.
* Transforms: seventeen methods are asserted to return a new bytearray that
  is not the receiver and to leave the receiver unchanged, each on an input
  it does not change - the five case methods on inputs chosen for them,
  since the shared one changes under those; `strip()` of a
  buffer with nothing to strip traces a full-size peak. `upper()`,
  `translate()`, `replace()` with no match and with every byte replaced by
  two, `strip()`, `removeprefix()`,
  `expandtabs()` and `center(10)` all scale with the receiver, and
  `expandtabs(0)` scales while returning nothing, which is the n term of its
  row. The w term of `replace()`, `center()` and `expandtabs()` is measured
  twice at a fixed input: as allocation, where a hundredfold result peaks
  more than ten times higher, and as time on a ten-byte receiver, where a
  tenfold result from 1,000,000 to 10,000,000 bytes costs between x3 and
  x40 - about x10 measured, against the x100 a result rebuilt by repeated
  concatenation would cost. `strip()` at a fixed 100,000 bytes costs
  between x10 and x1,000 as `chars` grows from 100 to 10,000 bytes,
  more than four times as much with the
  stripped byte last in `chars` as first, and a quarter as much with nothing
  to strip. With nothing to strip on a fixed 1,000-byte receiver, growing
  `chars` from 10,000 to 1,000,000 bytes costs more than x10, measured in
  batches of 100 calls - the (s + 1)·c term.
  `translate()` at a fixed 1,000-byte receiver
  scales with the bytes in `delete`, which is its d term. `maketrans()`
  returns 256 bytes for 1-byte and 200-byte arguments and traces under 2,000
  bytes for the latter; over arguments of repeated bytes it scales with
  their length while still returning 256, which is its k term.
* `split()` scales with the buffer and `join()` with the bytes in ten parts,
  with the number of parts, and with the number of *empty* parts - which
  produce no output at all. Joining 200,000 empty parts peaks above
  2,000,000 bytes, which is the p term of its row. `partition()` on a miss
  returns the whole buffer as a copy plus two empties.
* Predicates: `isalpha()` scales with the letters it reads and costs more
  than ten times as much as the same buffer with a digit in front.
  `decode()`, `hex()`, `isascii()`, `==` between equal buffers and iteration
  all scale, as do `ba + other` in each of its two operands separately,
  `bytes(ba)` - which also traces a full-size peak - and `ba *= count` in
  the receiver's length and in the count, each measured on a buffer built
  outside the timing since the operation consumes it; `==` between buffers
  of different length costs the same at both sizes. `ba *= count` for a
  count of 0 or less leaves an empty bytearray with at most one byte
  allocated, which is `clear()`'s release rather than a count-sized result.
  `ba * count` scales in both of its dimensions, measured on 10,000 and
  1,000,000-byte buffers: a hundredfold buffer at a fixed count, and a
  hundredfold count at a fixed buffer. `ba * 0` and `ba * -1` cost the same
  at 100,000 and 10,000,000 bytes.
* `<` between equal 100,000- and 10,000,000-byte buffers scales. A
  100,000-byte operand on either side costs the same against a 100,001- and
  a 10,000,000-byte one of equal prefix on the other, and a difference at
  the first byte costs the same at both sizes - the min(n, k) of the
  ordering row. `3 * ba` equals `ba * 3`, and an operand that is a prefix
  of the other orders before it.
* `ba % values` returns a new bytearray and leaves the template unchanged,
  and scales with a template that holds no conversion and with the one value
  a `%s` template formats; formatting a 10,000,000-byte value traces a
  full-size peak. `__rmod__()` returns `NotImplemented` for an int, a
  `bytes` and a `str` operand - for an int at the same cost for both buffer
  sizes - and formats a bytearray one with the receiver as its value; `b"<%s>" % ba` is
  a `bytes`, and does not call the `__rmod__()` of a bytearray subclass.
* `repr()` and `str()` give the same text, `str()` warns under `-b` and not
  without it, and `repr()` traces a full-size peak and scales.
  `sys.getsizeof()` and `__sizeof__()` agree, and equal an empty
  bytearray's size plus `__alloc__()` for an empty, a small and an
  overallocated buffer. `sys.getsizeof()`, `__sizeof__()`, `__alloc__()`
  and looking up `ba.append` each cost the same at 100,000 and 10,000,000
  bytes.
* `__reduce__()` and `__reduce_ex__()` at every protocol return arguments
  that rebuild the original contents after the bytearray is overwritten; protocol 2 and
  `pickle.HIGHEST_PROTOCOL` each trace a full-size peak, and protocol 4
  scales. Whether `pickle` and `copy` call it for an exact bytearray is not
  claimed.
* Releasing one of two views leaves the length pinned and releasing the
  second frees it. On 3.12+, `__buffer__(0)` returns a `memoryview` sharing
  the buffer and traces under 1,000 bytes on a 10,000,000-byte one, and
  `__release_buffer__()` releases the view it is given; before 3.12 both are
  asserted absent.
* `bytearray.fromhex()` returns a bytearray that round-trips `hex()`; its
  scaling is measured in tests/test_bytearray_func_complexity.py.
* Every fenced Python block runs in its own subprocess, and a mutated
  assertion in one of them is asserted to fail.

Not settled here:

* Time spent releasing a buffer in `clear()` or a major `resize()` shrink
  depends on the allocator and operating system, including whether pages
  are returned or retained for reuse. The page includes this in its
  worst-case bounds; it does not require every release to scale with n.
  Objects/bytearrayobject.c (v3.11.14 through v3.14.2) implements `clear()`
  by resizing to zero: one reallocation, or an allocation and free when the
  start offset has moved, with no bytes copied. From v3.15.0 a resize to
  zero drops the `bytes` holding the buffer for the shared empty one. A resize to one byte copies
  at most one byte in that path. Portable timing cannot establish the
  allocator's release cost; buffer release is observed through `__alloc__()`.
* The linear worst case of `find()`, `count()` and `in` follows from the
  two-way algorithm in Objects/stringlib/fastsearch.h, present since 3.10;
  only scans that read every byte are timed, and the pattern's length only
  where it exceeds the region searched. The reverse search's worst case is measured at one buffer
  size, by pattern length alone.
* The growth policy's threshold and the compaction threshold are read
  from PyByteArray_Resize in Objects/bytearrayobject.c (its body moved to
  bytearray_resize_lock_held in 3.14), the same on every supported branch; the tests observe that reallocations are rare and that
  compaction happens, not the ratios themselves.
* `take_bytes()` shrinks the buffer it hands over with a reallocation when
  the buffer was overallocated or the take leaves bytes behind. Whether that
  moves the block is the allocator's choice; tracemalloc counts the
  reallocated block either way, so the space of that side is not traced,
  and only its time is measured, on a buffer with no slack.
* `strip()`'s (s + 1)·c term is measured with `chars` holding one byte that
  matches; a `chars` where several match earlier lowers the constant without
  changing the term. The three stripping methods share one implementation,
  and only `strip()` is timed.
* The `decode()` row is scoped to codecs and error handlers whose cost and
  output are proportional to their input. Only UTF-8 and ASCII are measured.
  A registered handler may return a replacement of any length, and a codec
  that rebuilds its result as it goes costs more than its output; both are
  caller-chosen and neither is measured.
* The n term of `ba % values` is timed only on templates with no
  conversion, whose result is as long as they are; a template whose
  conversions emit less than they occupy is not measured.
* Timings hold the element values fixed, all `b"a"` or zeros. The scaling
  measurements run at 100,000 and 10,000,000 bytes except for `ba * count`,
  whose result would reach 100 MB there: its ratio then prices the page
  faults of writing that, not the product, so it is measured one order
  smaller. `split()` runs at 50,000 and 5,000,000 bytes, and `join()`'s part
  counts at 2,000 and 200,000, so the pieces stay within 64 MB.
"""

from __future__ import annotations

import pathlib
import pickle
import re
import subprocess
import sys
import textwrap
import time
import tracemalloc
from collections.abc import Callable
from typing import Any

import pytest

PAGE = pathlib.Path(__file__).parent.parent / "docs" / "builtins" / "bytearray.md"
EXPECTED_BLOCKS = 8

SMALL = 100_000
LARGE = 10_000_000
STEP = LARGE / SMALL  # every scaling measurement below uses this hundredfold step
LINEAR = 10  # a hundredfold input must cost at least this much more
CONSTANT = 3  # ... and at most this much more when the row says O(1)
QUADRATIC = 1_000  # ... and below this, where a quadratic one would be near x10,000

# The Windows heap hands a block above about 1 MB to VirtualAlloc and returns it
# on free, so each call that allocates one pays for freshly committed,
# zero-filled pages, while a 100 KB result stays cache-resident. An operation
# whose work is one bulk copy into a new buffer then costs x2,000 to x3,900 for
# the 100x step from SMALL to LARGE, where it costs x10 for each 10x step above
# the threshold. A 1 MB result lands on either side of it from run to run, so a
# 10x step from there costs x10 or x400.
FRESH_PAGES_ON_WINDOWS = pytest.mark.skipif(
    sys.platform == "win32",
    reason="on Windows a new buffer above about 1 MB is freshly committed, zero-filled pages, "
    "so the step crosses from cache-resident to page-faulting memory",
)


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


def growth(small: Callable[[], Any], large: Callable[[], Any], inner: int = 1) -> float:
    """How many times more the large call costs than the small one."""
    return best_ns(large, inner=inner) / best_ns(small, inner=inner)


def assert_linear(name: str, ratio: float) -> None:
    """A hundredfold input costs far more than a constant and far less than a square."""
    assert LINEAR < ratio < QUADRATIC, f"{name}: {STEP:.0f}x the input cost x{ratio:.1f}"


def peak_bytes(func: Callable[[], Any]) -> int:
    """Peak traced allocation while func runs."""
    tracemalloc.start()
    try:
        func()
        return tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()


def letters(size: int) -> bytearray:
    return bytearray(b"a" * size)


# What `__alloc__()` reports beyond the contents of a buffer that fits them
# exactly. Before 3.15 that is the terminating byte. From 3.15 the buffer is a
# `bytes` object, and `__alloc__()` adds that object's header and terminating
# byte, the `sys.getsizeof(b"")` of an empty `bytes`. An empty buffer reports 0
# from 3.15.
EXACT_FIT = sys.getsizeof(b"") if sys.version_info >= (3, 15) else 1


class TestIndexingIsConstant:
    """`len(ba)`, `ba[i]`, `ba[i] = v` | O(1)."""

    def test_items_are_ints_in_range(self) -> None:
        data = bytearray(b"abc")
        data[0] = 65
        value: Any = b"b"

        assert data[0] == 65
        assert data == b"Abc"
        with pytest.raises(ValueError, match="range\\(0, 256\\)"):
            data[0] = 256
        with pytest.raises(TypeError):
            data[0] = value

    @pytest.mark.timing
    def test_size_does_not_change_the_cost(self) -> None:
        small, large = letters(SMALL), letters(LARGE)

        def write(target: bytearray) -> None:
            target[len(target) // 2] = 98

        ratios = {
            "len": growth(lambda: len(small), lambda: len(large), inner=100),
            "read": growth(lambda: small[SMALL // 2], lambda: large[LARGE // 2], inner=100),
            "write": growth(lambda: write(small), lambda: write(large), inner=100),
        }

        for name, ratio in ratios.items():
            assert ratio < CONSTANT, f"{name}: 100x the buffer cost x{ratio:.2f}"


class TestSlicesCopyViewsShare:
    """`ba[a:b]` | O(k) | O(k) as a new bytearray; `memoryview(ba)` | O(1) and
    pins the length."""

    def test_a_slice_is_an_independent_bytearray(self) -> None:
        data = bytearray(b"abcdefgh")

        piece = data[2:5]
        piece[0] = ord("X")

        assert isinstance(piece, bytearray)
        assert data[:] is not data
        assert data == b"abcdefgh"
        assert piece == b"Xde"
        assert data[::2] == b"aceg"

    def test_a_full_slice_allocates_the_whole_buffer_and_a_view_does_not(self) -> None:
        data = bytearray(LARGE)

        slice_peak = peak_bytes(lambda: data[:])
        view_peak = peak_bytes(lambda: memoryview(data))

        assert slice_peak >= LARGE, f"ba[:] of {LARGE} bytes peaked at {slice_peak}"
        assert view_peak < 1_000, f"memoryview() peaked at {view_peak} bytes"

    def test_a_live_view_pins_the_length(self) -> None:
        data = bytearray(b"abc")
        view = memoryview(data)

        def delete_first() -> None:
            del data[0]

        def concatenate() -> None:
            nonlocal data
            data += b"d"

        for change in (lambda: data.append(0), delete_first, data.clear, concatenate):
            with pytest.raises(BufferError, match="cannot be re-sized"):
                change()
        view[0] = ord("A")
        assert data == b"Abc"

        view.release()
        data.append(0)
        assert data == b"Abc\x00"

    def test_the_length_stays_pinned_until_no_view_remains(self) -> None:
        data = bytearray(b"abc")
        first, second = memoryview(data), memoryview(data)

        first.release()
        with pytest.raises(BufferError, match="cannot be re-sized"):
            data.append(0)
        second.release()
        data.append(0)
        assert data == b"abc\x00"

    @pytest.mark.skipif(sys.version_info < (3, 12), reason="__buffer__() exists from 3.12")
    def test_the_buffer_dunders_export_and_release_a_view(self) -> None:
        data = bytearray(LARGE)
        peak = peak_bytes(lambda: data.__buffer__(0).release())
        view = data.__buffer__(0)
        other = memoryview(data)

        assert isinstance(view, memoryview) and view.obj is data
        assert peak < 1_000, f"__buffer__() peaked at {peak} bytes"
        view[0] = 1
        assert data[0] == 1
        data.__release_buffer__(view)
        with pytest.raises(ValueError, match="released"):
            view[0]
        with pytest.raises(BufferError, match="cannot be re-sized"):
            data.append(0)
        data.__release_buffer__(other)
        data.append(0)
        assert len(data) == LARGE + 1

    @pytest.mark.skipif(sys.version_info >= (3, 12), reason="__buffer__() exists from 3.12")
    def test_the_buffer_dunders_are_absent_before_3_12(self) -> None:
        assert not hasattr(bytearray, "__buffer__")
        assert not hasattr(bytearray, "__release_buffer__")

    @pytest.mark.timing
    @FRESH_PAGES_ON_WINDOWS
    def test_a_slice_costs_its_own_length_not_the_buffer_s(self) -> None:
        small, large = letters(SMALL), letters(LARGE)

        across_buffers = growth(lambda: small[5:15], lambda: large[5:15], inner=100)
        across_slices = growth(lambda: large[:SMALL], lambda: large[:LARGE], inner=3)

        assert across_buffers < CONSTANT, f"a 10-byte slice cost x{across_buffers:.2f} on 100x"
        assert_linear("ba[:k]", across_slices)


class TestSliceAssignment:
    """`ba[a:b] = data` | O(k) at the same length, O(n + k) when the length
    changes."""

    def test_same_length_replaces_and_other_lengths_shift(self) -> None:
        data = bytearray(b"0123456789")

        data[:2] = b""
        assert data == b"23456789"
        data = bytearray(b"0123456789")
        data[2:4] = b"AB"
        assert data == b"01AB456789"
        data[2:4] = b"abcd"
        assert data == b"01abcd456789"
        data[2:6] = b""
        assert data == b"01456789"
        data[0:2] = [1, 2]
        assert data == b"\x01\x02456789"
        with pytest.raises(ValueError, match="extended slice"):
            data[::2] = b"x"

    def test_a_non_bytearray_operand_is_copied_to_a_temporary(self) -> None:
        size = 1_000_000
        from_bytes, from_bytearray = bytes(size), bytearray(size)
        target = bytearray(size)

        bytes_peak = peak_bytes(lambda: target.__setitem__(slice(0, size), from_bytes))
        bytearray_peak = peak_bytes(lambda: target.__setitem__(slice(0, size), from_bytearray))
        self_peak = peak_bytes(lambda: target.__setitem__(slice(None), target))

        assert bytes_peak >= size, f"a bytes operand peaked at {bytes_peak}"
        assert bytearray_peak < size / 10, f"a bytearray operand peaked at {bytearray_peak}"
        assert self_peak >= size, f"assigning the receiver to itself peaked at {self_peak}"

    def test_growing_the_buffer_by_one_byte_allocates_all_of_it(self) -> None:
        """The other O(n) in that row's space column, with no compaction."""
        data = bytearray(SMALL)
        one_byte = bytearray(b"x")

        peak = peak_bytes(lambda: data.__setitem__(slice(1, 1), one_byte))

        assert peak >= SMALL, f"growing a full buffer by one byte peaked at {peak}"

    @pytest.mark.timing
    def test_only_a_change_of_length_costs_the_tail(self) -> None:
        small, large = letters(SMALL), letters(LARGE)

        def replace(target: bytearray) -> None:
            target[0:10] = b"bbbbbbbbbb"

        def grow_then_shrink(target: bytearray) -> None:
            target[0:0] = b"b"
            target[0:1] = b""

        one_byte = bytearray(b"x")

        def shorten_at_the_front(target: bytearray) -> None:
            target[:1] = b""
            target.append(0)  # restore the length, itself O(1) amortized

        def replace_a_longer_prefix(target: bytearray) -> None:
            target[:2] = one_byte  # shorter, but not empty: the byte is copied in
            target.append(0)

        def shorten_in_the_middle(target: bytearray) -> None:
            middle = len(target) // 2
            target[middle : middle + 1] = b""
            target.append(0)

        same_length = growth(lambda: replace(small), lambda: replace(large), inner=100)
        new_length = growth(
            lambda: grow_then_shrink(small), lambda: grow_then_shrink(large), inner=10
        )
        at_the_front = growth(
            lambda: shorten_at_the_front(small), lambda: shorten_at_the_front(large), inner=100
        )
        replacing_at_the_front = growth(
            lambda: replace_a_longer_prefix(small),
            lambda: replace_a_longer_prefix(large),
            inner=100,
        )
        in_the_middle = growth(
            lambda: shorten_in_the_middle(small), lambda: shorten_in_the_middle(large), inner=10
        )

        assert same_length < CONSTANT, f"a same-length assignment cost x{same_length:.2f}"
        assert_linear("a length-changing slice assignment", new_length)
        assert at_the_front < CONSTANT, f"shortening at the front cost x{at_the_front:.2f}"
        assert replacing_at_the_front < CONSTANT, (
            f"a shorter non-empty prefix cost x{replacing_at_the_front:.2f}"
        )
        assert_linear("shortening a slice in the middle", in_the_middle)


class TestAppendIsAmortized:
    """`append(x)` | O(1) amortized, `ba += other` | O(k) amortized, `extend()`
    | O(k): the buffer overallocates, so a reallocation is rare."""

    def test_the_buffer_grows_in_jumps_not_per_append(self) -> None:
        buffer = bytearray()
        sizes: set[int] = set()
        for _ in range(2_000):
            buffer.append(0)
            sizes.add(sys.getsizeof(buffer))

        assert 1 < len(sizes) < 100, f"2,000 appends passed through {len(sizes)} sizes"

    def test_the_append_that_grows_the_buffer_allocates_all_of_it(self) -> None:
        """Which is what amortized means in the space column too.

        An append with room to spare allocates nothing; the one that runs out
        takes a whole new buffer, and takes it whether or not the start
        offset has moved.
        """
        full, offset = bytearray(SMALL), bytearray(SMALL)
        del offset[0]  # advances the start offset, leaving the buffer in place

        growing = peak_bytes(lambda: full.append(0))
        growing_with_an_offset = peak_bytes(lambda: offset.append(0))
        with_room = peak_bytes(lambda: full.append(0))

        assert growing >= SMALL, f"the growing append peaked at {growing}"
        assert growing_with_an_offset >= SMALL, f"peaked at {growing_with_an_offset}"
        assert with_room < 1_000, f"an append with room to spare peaked at {with_room}"

    def test_a_modest_increase_overallocates_and_a_large_one_does_not(self) -> None:
        """Both halves of the growth policy the amortized claim rests on."""
        modest = bytearray(1_000)
        modest.append(0)
        large = bytearray()
        large.extend(bytes(1_000_000))

        assert modest.__alloc__() > len(modest) * 1.1, (
            f"a one-byte append took {modest.__alloc__()} for {len(modest)} bytes"
        )
        assert large.__alloc__() == len(large) + EXACT_FIT, (
            f"a 1,000,000-byte extend took {large.__alloc__()}"
        )

    def test_extend_copies_a_buffer_directly_and_gathers_an_iterable_first(self) -> None:
        size = 1_000_000
        source = bytes(size)

        from_bytes = peak_bytes(lambda: bytearray().extend(source))
        from_generator = peak_bytes(lambda: bytearray().extend(0 for _ in range(size)))

        assert from_bytes < size * 1.5, f"extend(bytes) peaked at {from_bytes} for {size}"
        assert from_generator >= size * 2, f"extend(generator) peaked at {from_generator}"

    def test_extend_and_iadd_accept_any_bytes_like_or_iterable(self) -> None:
        buffer = bytearray(b"a")
        buffer += b"b"
        buffer += memoryview(b"c")
        buffer.extend([100])
        buffer.extend(bytearray(b"e"))

        assert buffer == b"abcde"
        with pytest.raises(ValueError, match="range\\(0, 256\\)"):
            buffer.extend([256])

    @pytest.mark.timing
    def test_growing_costs_the_added_bytes_not_the_buffer(self) -> None:
        small, large = letters(SMALL), letters(LARGE)
        chunk = bytes(100)
        items = [0] * 100

        def concatenate(target: bytearray) -> None:
            target += chunk

        ratios = {
            "append": growth(lambda: small.append(0), lambda: large.append(0), inner=100),
            "+=": growth(lambda: concatenate(small), lambda: concatenate(large), inner=100),
            "extend": growth(lambda: small.extend(items), lambda: large.extend(items), inner=100),
        }

        for name, ratio in ratios.items():
            assert ratio < CONSTANT, f"{name} onto a 100x larger buffer cost x{ratio:.2f}"

    @pytest.mark.timing
    def test_a_whole_run_of_appends_stays_linear(self) -> None:
        """Amortized O(1) is a claim about the run, not about one call.

        Timing single appends cannot see it: the fastest of several samples
        skips the reallocating ones. Building the buffer start to finish at
        two sizes prices every reallocation on the way.
        """

        def build(size: int) -> bytearray:
            buffer = bytearray()
            for _ in range(size):
                buffer.append(0)
            return buffer

        short_run = best_ns(lambda: build(SMALL), repeats=3)
        long_run = best_ns(lambda: build(LARGE), repeats=2)

        assert_linear("appending one byte at a time", long_run / short_run)

    @pytest.mark.timing
    @FRESH_PAGES_ON_WINDOWS
    def test_a_whole_run_of_chunks_stays_linear_too(self) -> None:
        """`+=` and `extend()` over a build, for the same reason as append."""
        chunk = bytes(100)

        def build(size: int, concatenate: bool) -> bytearray:
            buffer = bytearray()
            for _ in range(size // len(chunk)):
                if concatenate:
                    buffer += chunk
                else:
                    buffer.extend(chunk)
            return buffer

        for name, concatenate in (("+=", True), ("extend()", False)):
            short = best_ns(lambda c=concatenate: build(SMALL, c), repeats=3)  # type: ignore[misc]
            long = best_ns(lambda c=concatenate: build(LARGE, c), repeats=2)  # type: ignore[misc]

            assert_linear(f"building with {name} in 100-byte chunks", long / short)

    @pytest.mark.timing
    @FRESH_PAGES_ON_WINDOWS
    @pytest.mark.parametrize("operand", ["bytes", "list"])
    def test_extend_scales_with_the_operand(self, operand: str) -> None:
        sizes = (100_000, 1_000_000, 10_000_000)
        if operand == "list":
            sizes = tuple(size // 10 for size in sizes)

        def measure(size: int) -> float:
            source = bytes(size) if operand == "bytes" else [0] * size
            return best_ns(lambda: bytearray().extend(source), inner=20)

        times = [measure(size) for size in sizes]

        for small, large in zip(times, times[1:], strict=False):
            ratio = large / small
            assert 3 < ratio < 40, (
                f"extend({operand}): 10x the operand cost x{ratio:.2f}; {sizes=}, {times=} ns"
            )

    @pytest.mark.timing
    @FRESH_PAGES_ON_WINDOWS
    def test_bytes_concatenation_copies_everything_accumulated(self) -> None:
        small, large = bytes(SMALL), bytes(LARGE)

        ratio = growth(lambda: small + b"y", lambda: large + b"y")

        assert_linear("bytes + b'y'", ratio)


class TestFrontDeletionAdvancesTheStart:
    """`del ba[i]`, `del ba[a:b]` | O(n), amortized O(1) at the front; `pop(i)`,
    `insert(i, x)`, `remove(x)` | O(n); `pop()` | O(1) amortized."""

    def test_deleting_and_popping_give_the_documented_values(self) -> None:
        buffer = bytearray(b"header:payload:trailer")

        del buffer[:7]
        assert buffer == b"payload:trailer"
        assert buffer.pop(0) == ord("p")
        buffer.insert(0, ord("P"))
        assert buffer == b"Payload:trailer"
        del buffer[-8:]
        assert buffer == b"Payload"
        assert buffer.pop() == ord("d")
        buffer.remove(ord("a"))
        assert buffer == b"Pyloa"
        with pytest.raises(ValueError, match="not found"):
            buffer.remove(ord("z"))
        with pytest.raises(IndexError, match="pop from empty"):
            bytearray().pop()

    def test_a_pop_compacts_the_buffer_once_it_is_half_empty(self) -> None:
        """Which is why that row reads amortized O(1) rather than O(1)."""
        data = bytearray(1_000)
        del data[:499]  # the start offset advances; the allocation does not move
        oversized = data.__alloc__()
        assert oversized > len(data) * 1.5, f"{oversized} allocated for {len(data)} bytes"

        steps = []
        for _ in range(3):
            data.pop()
            steps.append((len(data), data.__alloc__()))

        assert any(allocated <= size + EXACT_FIT for size, allocated in steps), (
            f"the buffer stayed oversized across {steps}"
        )

    def test_deleting_from_the_front_allocates_nothing_until_it_compacts(self) -> None:
        """The deletion is measured on a second call. From 3.12 the interpreter
        attaches monitoring data to a code object on its first run after any
        tracer or profiler has been installed in the process, and it lands in
        the peak of whichever call runs that code object first: for
        `delete_prefix` that is 72 bytes on 3.12, 64 on 3.13 and 128 on 3.14,
        none of it the deletion's. 3.11 attaches nothing.
        """
        data = bytearray(LARGE)

        def delete_prefix() -> None:
            del data[:10]

        delete_prefix()

        assert peak_bytes(delete_prefix) < 100
        assert len(data) == LARGE - 20
        assert data.__alloc__() > LARGE, "the buffer was compacted for a 10-byte prefix"

    @pytest.mark.parametrize(
        ("name", "shrink"),
        [
            ("del ba[0]", lambda ba: ba.__delitem__(0)),
            ("del ba[:1]", lambda ba: ba.__delitem__(slice(0, 1))),
            ("pop(0)", lambda ba: ba.pop(0)),
            ("remove(x)", lambda ba: ba.remove(0)),
            ("ba[:1] = b''", lambda ba: ba.__setitem__(slice(0, 1), b"")),
        ],
    )
    def test_compaction_allocates_the_remainder_it_copies(
        self, name: str, shrink: Callable[[bytearray], object]
    ) -> None:
        """The O(n) side of the space column, on every path that shrinks.

        The buffer is taken to just above half its allocation first, so the
        next shrink of any kind crosses the threshold. The remainder is
        copied into a new buffer while the old one is still held on
        3.11-3.14, and moved to the front of a buffer reallocated down from
        3.15.
        """
        size = 1_000_000
        data = bytearray(size)
        del data[: size // 2]  # advances the start offset; the allocation stays
        remainder = len(data)
        assert data.__alloc__() > remainder * 1.5

        peak = peak_bytes(lambda: shrink(data))

        assert peak >= remainder - 1, f"{name} compacted {remainder} bytes with a peak of {peak}"
        assert data.__alloc__() <= len(data) + EXACT_FIT, (
            f"{name} left {data.__alloc__()} allocated for {len(data)}"
        )

    def test_the_buffer_is_compacted_once_the_remainder_falls_below_half(self) -> None:
        data = bytearray(LARGE)

        del data[: LARGE // 4]
        assert data.__alloc__() > LARGE, "a quarter is still above half the allocation"

        del data[: LARGE // 2]
        assert data.__alloc__() <= len(data) + EXACT_FIT, (
            f"{data.__alloc__()} bytes still allocated for {len(data)}"
        )

    @pytest.mark.timing
    def test_the_front_and_the_back_are_constant_and_the_middle_is_not(self) -> None:
        small, large = letters(SMALL), letters(LARGE)

        def delete_first(target: bytearray) -> None:
            del target[0]

        def delete_prefix(target: bytearray) -> None:
            del target[:10]

        def delete_last(target: bytearray) -> None:
            del target[-1]

        def delete_middle(target: bytearray) -> None:
            middle = len(target) // 2
            del target[middle : middle + 10]

        def insert_middle(target: bytearray) -> None:
            target.insert(len(target) // 2, 97)

        constant = {
            "del ba[0]": growth(lambda: delete_first(small), lambda: delete_first(large), 100),
            "del ba[:10]": growth(lambda: delete_prefix(small), lambda: delete_prefix(large), 10),
            "del ba[-1]": growth(lambda: delete_last(small), lambda: delete_last(large), 100),
            "pop()": growth(small.pop, large.pop, 100),
        }
        linear = {
            "pop(0)": growth(lambda: small.pop(0), lambda: large.pop(0), 10),
            "insert(0, x)": growth(lambda: small.insert(0, 97), lambda: large.insert(0, 97), 10),
            "insert middle": growth(lambda: insert_middle(small), lambda: insert_middle(large), 10),
            "remove(x)": growth(lambda: small.remove(97), lambda: large.remove(97), 10),
            "del middle": growth(lambda: delete_middle(small), lambda: delete_middle(large), 10),
        }

        for name, ratio in constant.items():
            assert ratio < CONSTANT, f"{name} on a 100x larger buffer cost x{ratio:.2f}"
        for name, ratio in linear.items():
            assert_linear(name, ratio)

    @pytest.mark.timing
    def test_draining_from_the_front_is_linear_in_total(self) -> None:
        def drain_by_deleting(size: int) -> None:
            buffer = bytearray(size)
            while buffer:
                del buffer[:1]

        def drain_by_popping(size: int) -> None:
            buffer = bytearray(size)
            while buffer:
                buffer.pop(0)

        deleting = best_ns(lambda: drain_by_deleting(1_000_000), repeats=3) / best_ns(
            lambda: drain_by_deleting(100_000), repeats=3
        )
        popping = best_ns(lambda: drain_by_popping(100_000), repeats=3) / best_ns(
            lambda: drain_by_popping(10_000), repeats=3
        )

        assert deleting < 30, f"draining 10x the bytes with del ba[:1] cost x{deleting:.1f}"
        assert popping > 20, f"draining 10x the bytes with pop(0) cost x{popping:.1f}"


class TestClearReverseCopyAndResize:
    """`clear()` releases the buffer; `reverse()` | O(n) | O(1) in place;
    `copy()` | O(n) | O(n); `resize(size)` | O(n + size) worst case | O(size), 3.14+.

    Release time is allocator-dependent; observe the allocation, rather than
    requiring a linear timing ratio on each platform.
    """

    @pytest.mark.parametrize("size", [100_000, 1_000_000, 10_000_000])
    @pytest.mark.parametrize("offset", [0, 1])
    def test_clear_releases_the_buffer(self, size: int, offset: int) -> None:
        data = bytearray(size + offset)
        del data[:offset]

        data.clear()

        assert len(data) == 0
        assert data.__alloc__() <= 1, f"clear() kept {data.__alloc__()} bytes allocated"

    def test_reverse_is_in_place_and_copy_is_not(self) -> None:
        data = letters(LARGE)
        data[0] = ord("b")

        reverse_peak = peak_bytes(data.reverse)
        copy_peak = peak_bytes(data.copy)
        copy = data.copy()

        assert reverse_peak < 100, f"reverse() allocated {reverse_peak} bytes"
        assert data[-1] == ord("b")
        assert copy_peak >= LARGE, f"copy() of {LARGE} bytes peaked at {copy_peak}"
        assert copy == data and copy is not data

    @pytest.mark.skipif(sys.version_info < (3, 14), reason="resize() was added in 3.14")
    def test_resize_zero_fills_growth_and_truncates(self) -> None:
        data = bytearray(b"abc")

        data.resize(6)  # type: ignore[attr-defined]
        assert data == b"abc\x00\x00\x00"
        data.resize(2)  # type: ignore[attr-defined]
        assert data == b"ab"
        with pytest.raises(ValueError, match="positive sizes"):
            data.resize(-1)  # type: ignore[attr-defined]
        view = memoryview(data)
        with pytest.raises(BufferError, match="cannot be re-sized"):
            data.resize(10)  # type: ignore[attr-defined]
        view.release()

    @pytest.mark.skipif(sys.version_info >= (3, 14), reason="resize() exists from 3.14")
    def test_resize_is_absent_before_3_14(self) -> None:
        assert not hasattr(bytearray, "resize")

    @pytest.mark.timing
    def test_reverse_scales_with_the_buffer(self) -> None:
        small, large = letters(SMALL), letters(LARGE)

        ratio = growth(small.reverse, large.reverse)

        assert_linear("reverse()", ratio)

    @pytest.mark.skipif(sys.version_info < (3, 14), reason="resize() was added in 3.14")
    @pytest.mark.parametrize("size", [100_000, 1_000_000, 10_000_000])
    @pytest.mark.parametrize("offset", [0, 1])
    def test_shrinking_releases_the_unused_buffer(self, size: int, offset: int) -> None:
        data = bytearray(size + offset)
        del data[:offset]
        data[0] = 97

        data.resize(1)  # type: ignore[attr-defined]

        assert data == b"a"
        assert data.__alloc__() <= 1 + EXACT_FIT, (
            f"resize(1) kept {data.__alloc__()} bytes allocated"
        )

    @pytest.mark.skipif(sys.version_info < (3, 14), reason="resize() was added in 3.14")
    @pytest.mark.timing
    def test_resize_costs_the_bytes_it_moves(self) -> None:
        small, large = bytearray(SMALL), bytearray(LARGE)

        def nudge(target: bytearray) -> None:
            size = len(target)
            target.resize(size - 1)  # type: ignore[attr-defined]
            target.resize(size)  # type: ignore[attr-defined]

        def halve_and_regrow(target: bytearray) -> None:
            size = len(target)
            target.resize(size // 2)  # type: ignore[attr-defined]
            target.resize(size)  # type: ignore[attr-defined]

        by_one = growth(lambda: nudge(small), lambda: nudge(large), inner=100)
        by_half = growth(lambda: halve_and_regrow(small), lambda: halve_and_regrow(large))

        assert by_one < CONSTANT, f"resizing by one byte on 100x the buffer cost x{by_one:.2f}"
        assert_linear("halving and regrowing", by_half)


@pytest.mark.skipif(sys.version_info < (3, 15), reason="take_bytes() was added in 3.15")
class TestTakeBytes:
    """`take_bytes()`, `take_bytes(k)` | O(min(k, n - k)), O(n) worst case |
    O(min(k, n - k)), O(n) worst case, 3.15+.

    Taking at least half hands the buffer itself over as the result and copies
    the rest out; taking less copies the k bytes out and advances the start
    offset. Both are separated from a copy of the whole buffer by traced
    allocation where the allocator does not move, and by time where it does.
    """

    def test_the_documented_results(self) -> None:
        data = bytearray(b"abc\ndef")

        assert data.take_bytes(4) == b"abc\n"  # type: ignore[attr-defined]
        assert data == bytearray(b"def")
        assert data.take_bytes(-1) == b"de"  # type: ignore[attr-defined]
        assert data == bytearray(b"f")
        taken = data.take_bytes()  # type: ignore[attr-defined]
        assert type(taken) is bytes and taken == b"f"
        assert data == bytearray() and data.take_bytes() == b""  # type: ignore[attr-defined]
        with pytest.raises(IndexError, match="outside size"):
            bytearray(b"ab").take_bytes(3)  # type: ignore[attr-defined]
        view_target = bytearray(b"ab")
        view = memoryview(view_target)
        with pytest.raises(BufferError):
            view_target.take_bytes()  # type: ignore[attr-defined]
        view.release()

    def test_taking_everything_copies_nothing(self) -> None:
        """The k = n end: the 10,000,000-byte buffer becomes the result, where
        `bytes(ba)` traces a copy of all of it."""
        data = bytearray(LARGE)
        data[-1] = 1
        control = bytearray(LARGE)

        taken: list[bytes] = []
        peak = peak_bytes(lambda: taken.append(data.take_bytes()))  # type: ignore[attr-defined]
        copy_peak = peak_bytes(lambda: bytes(control))

        assert peak < 1_000, f"take_bytes() of {LARGE} bytes traced {peak}"
        assert copy_peak >= LARGE, f"bytes(ba) traced {copy_peak}"
        assert len(taken[0]) == LARGE and taken[0][-1] == 1
        assert len(data) == 0

    def test_taking_a_little_copies_only_that_and_moves_the_start(self) -> None:
        """The k < n - k side: 10 bytes of 10,000,000 trace under 1,000 and
        leave the allocation where it was."""
        data = bytearray(LARGE)
        allocated = data.__alloc__()

        peak = peak_bytes(lambda: data.take_bytes(10))  # type: ignore[attr-defined]

        assert peak < 1_000, f"take_bytes(10) traced {peak}"
        assert len(data) == LARGE - 10
        assert data.__alloc__() == allocated, "the buffer moved for a 10-byte take"

    @pytest.mark.timing
    def test_leaving_a_little_costs_what_is_left_not_the_buffer(self) -> None:
        """The k > n - k side: taking all but 10 of 10,000,000 bytes copies
        the 10 left behind and shrinks the buffer by 10 bytes, under a tenth
        of what `bytes(ba)` costs to copy it. Whether the shrinking
        reallocation stays in place is the allocator's choice, so this is
        evidence for the allocators CI runs, not a portable bound. Each sample
        takes from a fresh buffer built outside the timing, and keeps the
        result alive until the clock stops, so no free is timed."""

        def fastest(operation: Callable[[bytearray], object]) -> float:
            best: float | None = None
            for _ in range(5):
                data = bytearray(LARGE)
                start = time.perf_counter_ns()
                result = operation(data)
                elapsed = time.perf_counter_ns() - start
                del result
                best = elapsed if best is None else min(best, elapsed)
            assert best is not None
            return best

        taking = fastest(lambda data: data.take_bytes(-10))  # type: ignore[attr-defined]
        copying = fastest(bytes)

        assert taking * 10 < copying, f"take_bytes(-10) {taking:.0f}ns, bytes() {copying:.0f}ns"

    @pytest.mark.timing
    def test_a_deleted_prefix_makes_taking_everything_move_it(self) -> None:
        """The O(k) term: after `del ba[:j]` the k bytes are moved to the
        start of the buffer before it is handed over, so taking everything
        scales with the buffer."""

        def fastest(size: int) -> float:
            best: float | None = None
            for _ in range(5):
                data = bytearray(size + 1)
                del data[:1]
                start = time.perf_counter_ns()
                result = data.take_bytes()  # type: ignore[attr-defined]
                elapsed = time.perf_counter_ns() - start
                del result
                best = elapsed if best is None else min(best, elapsed)
            assert best is not None
            return best

        assert_linear("take_bytes() after a deleted prefix", fastest(LARGE) / fastest(SMALL))


@pytest.mark.skipif(sys.version_info >= (3, 15), reason="take_bytes() exists from 3.15")
def test_take_bytes_is_absent_before_3_15() -> None:
    assert not hasattr(bytearray, "take_bytes")


class TestSearching:
    """`find()`, `index()`, `count()`, `in` | O(n); `startswith()`,
    `endswith()` | O(m); `rfind()`, `rindex()` | O(n·m) in the worst case."""

    def test_the_documented_results(self) -> None:
        haystack = letters(10_000)

        assert haystack.find(b"ab" + b"a" * 98) == -1
        assert haystack.rfind(b"ab" + b"a" * 98) == -1
        assert haystack.count(b"aa") == 5_000
        assert haystack.count(97) == 10_000
        assert haystack.startswith(b"aaa") and haystack.endswith((b"b", b"a"))
        assert 97 in haystack and b"aa" in haystack and 98 not in haystack
        assert haystack.find(97, 100) == 100
        with pytest.raises(ValueError, match="not found"):
            haystack.index(b"b")
        with pytest.raises(ValueError, match="not found"):
            haystack.rindex(98)

    @pytest.mark.timing
    def test_a_scan_scales_with_the_buffer(self) -> None:
        small, large = letters(SMALL), letters(LARGE)

        ratios = {
            "find": growth(lambda: small.find(b"b"), lambda: large.find(b"b")),
            "rfind": growth(lambda: small.rfind(b"b"), lambda: large.rfind(b"b")),
            "count": growth(lambda: small.count(97), lambda: large.count(97)),
            "in int": growth(lambda: 98 in small, lambda: 98 in large),
            "in bytes": growth(lambda: b"b" in small, lambda: b"b" in large),
        }

        for name, ratio in ratios.items():
            assert_linear(name, ratio)

    @pytest.mark.timing
    def test_n_is_the_region_searched_and_a_longer_pattern_reads_nothing(self) -> None:
        """With `start` and `end`, n is the region searched, read in place:
        1,000 bytes cost the same in 100,000- and 10,000,000-byte buffers,
        100x the region costs 100x, and searching half of a 10,000,000-byte
        buffer traces no copy of it. A pattern longer than the region returns
        before either is read, so it costs the same at 100,000 and 10,000,000
        bytes: the bound is O(n), with no m term."""
        small, large, tiny = letters(SMALL), letters(LARGE), letters(100)
        short_pattern, long_pattern = b"a" * SMALL, b"a" * LARGE

        across_buffers = growth(
            lambda: small.find(b"b", 0, 1_000), lambda: large.find(b"b", 0, 1_000), inner=100
        )
        across_regions = growth(
            lambda: large.find(b"b", 0, SMALL), lambda: large.find(b"b", 0, LARGE)
        )
        region_peak = peak_bytes(lambda: large.find(b"b", 0, LARGE // 2))
        across_patterns = {
            "find": growth(
                lambda: tiny.find(short_pattern), lambda: tiny.find(long_pattern), inner=100
            ),
            "count": growth(
                lambda: tiny.count(short_pattern), lambda: tiny.count(long_pattern), inner=100
            ),
            "in": growth(lambda: short_pattern in tiny, lambda: long_pattern in tiny, inner=100),
        }

        assert across_buffers < CONSTANT, f"a 1,000-byte region cost x{across_buffers:.2f}"
        assert_linear("find() over a region", across_regions)
        assert region_peak < 1_000, f"searching a region traced {region_peak} bytes"
        for name, ratio in across_patterns.items():
            assert ratio < CONSTANT, f"{name}: a 100x longer pattern cost x{ratio:.2f}"

    @pytest.mark.timing
    def test_startswith_costs_the_prefix_not_the_buffer(self) -> None:
        small, large = letters(SMALL), letters(LARGE)
        short_prefix, long_prefix = b"a" * SMALL, b"a" * LARGE

        across_buffers = growth(
            lambda: small.startswith(b"a" * 10),
            lambda: large.startswith(b"a" * 10),
            inner=100,
        )
        across_prefixes = growth(
            lambda: large.startswith(short_prefix), lambda: large.startswith(long_prefix), inner=3
        )

        assert across_buffers < CONSTANT, f"a 10-byte prefix cost x{across_buffers:.2f} on 100x"
        assert_linear("startswith(prefix)", across_prefixes)

    def test_a_tuple_of_candidates_is_accepted(self) -> None:
        data = bytearray(b"abc")

        assert data.startswith((b"z", b"ab")) and data.endswith((b"z", b"bc"))
        assert not data.startswith((b"z", b"y"))

    @pytest.mark.timing
    def test_a_tuple_costs_its_candidates_even_when_they_are_empty(self) -> None:
        """The q term: every candidate is tried, whatever its length."""
        data = bytearray(b"a")
        few, many = (b"",) * 100, (b"",) * 10_000

        # `start` past the end, so no candidate can match and none is skipped.
        ratio = growth(lambda: data.startswith(few, 2), lambda: data.startswith(many, 2), inner=3)

        assert ratio > LINEAR, f"100x the candidates cost x{ratio:.1f}"

    @pytest.mark.timing
    def test_only_the_reverse_search_pays_for_the_pattern_at_every_position(self) -> None:
        """Hold the buffer fixed and grow the pattern tenfold, in two shapes.

        Each shape defeats one direction. A pattern that mismatches at its
        second byte is rejected at once by any forward search, naive or not,
        and is the one a reverse search has to compare in full at every
        position. A pattern that mismatches only at its second-to-last byte is the
        reverse of that: trivial backwards, and the case a naive forward scan
        turns quadratic. Staying flat on it is what separates the documented
        O(n + m) from a scan with no linear-time fallback.
        """
        haystack = letters(SMALL)
        shapes = {
            "mismatching at the second byte": (b"ab" + b"a" * 98, b"ab" + b"a" * 998),
            "mismatching at the second-to-last byte": (b"a" * 98 + b"ba", b"a" * 998 + b"ba"),
        }
        backward = ["rfind", "rsplit", "rpartition"]
        searches = ["find", "count", "split", "partition", "replace", *backward]

        def measure(name: str, pattern: bytes) -> Callable[[], Any]:
            if name == "replace":  # the one search here that takes two arguments
                return lambda: haystack.replace(pattern, b"x")
            return lambda: getattr(haystack, name)(pattern)

        for shape, (short, long) in shapes.items():
            for name in searches:
                ratio = growth(measure(name, short), measure(name, long), inner=3)
                if name in backward and shape == "mismatching at the second byte":
                    # Above x4 excludes a pattern-independent search, below
                    # x50 a cost quadratic in it; O(n·m) gives about x10.
                    assert 4 < ratio < 50, f"{name} paid x{ratio:.2f} for 10x a pattern {shape}"
                else:
                    assert ratio < CONSTANT, f"{name} paid x{ratio:.2f} for 10x a pattern {shape}"


TRANSFORMS: dict[str, Callable[[bytearray], bytearray]] = {
    "strip": lambda ba: ba.strip(b"z"),
    "lstrip": lambda ba: ba.lstrip(b"z"),
    "rstrip": lambda ba: ba.rstrip(b"z"),
    "removeprefix": lambda ba: ba.removeprefix(b"z"),
    "removesuffix": lambda ba: ba.removesuffix(b"z"),
    "replace": lambda ba: ba.replace(b"z", b"y"),
    "translate": lambda ba: ba.translate(None),
    "upper": lambda ba: ba.upper(),
    "lower": lambda ba: ba.lower(),
    "capitalize": lambda ba: ba.capitalize(),
    "title": lambda ba: ba.title(),
    "swapcase": lambda ba: ba.swapcase(),
    "center": lambda ba: ba.center(1),
    "ljust": lambda ba: ba.ljust(1),
    "rjust": lambda ba: ba.rjust(1),
    "zfill": lambda ba: ba.zfill(1),
    "expandtabs": lambda ba: ba.expandtabs(),
}


class TestTransformsReturnNewObjects:
    """Every transforming method | O(n) | O(n): a new bytearray, whether or
    not anything changed; `maketrans()` | O(k) | O(1) as a 256-byte table."""

    @pytest.mark.parametrize("name", sorted(TRANSFORMS))
    def test_the_receiver_is_untouched_and_the_result_is_new(self, name: str) -> None:
        data = bytearray(b"  Hello  ")

        result = TRANSFORMS[name](data)

        assert isinstance(result, bytearray)
        assert result is not data
        assert data == b"  Hello  "

    @pytest.mark.parametrize(
        ("name", "unchanged"),
        [
            ("upper", b"HELLO 123"),
            ("lower", b"hello 123"),
            ("capitalize", b"Hello world"),
            ("title", b"Hello World"),
            ("swapcase", b"123 456"),
        ],
    )
    def test_a_case_method_copies_even_when_the_case_is_already_right(
        self, name: str, unchanged: bytes
    ) -> None:
        """The other rows meet an input they leave alone through TRANSFORMS;
        these five need one chosen for them."""
        data = bytearray(unchanged)

        result = getattr(data, name)()

        assert result == unchanged, f"{name} changed an input it should not have"
        assert result is not data, f"{name} returned the receiver"

    def test_the_documented_results(self) -> None:
        data = bytearray(b"  Hello  ")
        table = bytearray.maketrans(b"lo", b"01")

        assert data.strip() == b"Hello"
        assert data.upper() == b"  HELLO  "
        assert data.translate(table, delete=b" ") == b"He001"
        assert data.translate(None, b" ") == b"Hello"
        assert bytearray(b"a\tb").expandtabs(4) == b"a   b"
        assert bytearray(b"7").zfill(3) == b"007"
        assert bytearray(b"ab").center(6, b"*") == b"**ab**"
        assert bytearray(b"ab").removeprefix(b"a") == b"b"

    def test_a_copy_is_made_even_when_nothing_changes(self) -> None:
        data = letters(LARGE)

        peak = peak_bytes(data.strip)

        assert peak >= LARGE, f"strip() with nothing to strip peaked at {peak} bytes"

    def test_maketrans_is_always_256_bytes(self) -> None:
        short = bytearray.maketrans(b"a", b"b")
        long_from, long_to = bytes(range(200)), bytes(range(200))

        peak = peak_bytes(lambda: bytearray.maketrans(long_from, long_to))
        long = bytearray.maketrans(long_from, long_to)

        assert isinstance(short, bytes) and len(short) == len(long) == 256
        assert peak < 2_000, f"maketrans() of 200 bytes peaked at {peak}"
        with pytest.raises(ValueError, match="same length"):
            bytearray.maketrans(b"a", b"bc")
        with pytest.raises(ValueError, match="256"):
            bytearray(b"a").translate(b"x")

    @pytest.mark.timing
    def test_maketrans_reads_its_arguments_whatever_it_returns(self) -> None:
        """The k term, at a fixed 256-byte result.

        Repeated bytes let the arguments grow past 256 while the table they
        build does not, so only their length can move the cost.
        """
        short, long = b"a" * SMALL, b"a" * LARGE

        ratio = growth(
            lambda: bytearray.maketrans(short, short), lambda: bytearray.maketrans(long, long)
        )

        assert len(bytearray.maketrans(long, long)) == 256
        assert_linear("maketrans()", ratio)

    @pytest.mark.timing
    @FRESH_PAGES_ON_WINDOWS
    def test_each_transform_scales_with_the_buffer(self) -> None:
        small, large = letters(SMALL), letters(LARGE)
        table = bytearray.maketrans(b"a", b"b")

        ratios = {
            "upper": growth(small.upper, large.upper),
            "translate": growth(lambda: small.translate(table), lambda: large.translate(table)),
            "replace, no match": growth(
                lambda: small.replace(b"b", b"c"), lambda: large.replace(b"b", b"c")
            ),
            # Every byte replaced, and the result twice the input: the hit
            # path, where an implementation rebuilding as it goes would show.
            "replace, every byte": growth(
                lambda: small.replace(b"a", b"bb"), lambda: large.replace(b"a", b"bb")
            ),
            "strip": growth(small.strip, large.strip),
            "removeprefix": growth(
                lambda: small.removeprefix(b"b"), lambda: large.removeprefix(b"b")
            ),
            "expandtabs": growth(small.expandtabs, large.expandtabs),
            "center(10)": growth(lambda: small.center(10), lambda: large.center(10)),
        }

        for name, ratio in ratios.items():
            assert_linear(name, ratio)

    @pytest.mark.timing
    def test_stripping_searches_chars_once_per_byte_it_strips(self) -> None:
        """The s·c term.

        `chars` is a membership test, scanned linearly, so the byte being
        stripped has to sit at its end for the scan to show: with it first,
        every lookup stops at the first byte. A hundredfold chars length
        separates the search cost from the per-byte loop overhead.
        Stripping nothing still costs the one lookup that stops each end,
        which is the + 1 in the row's (s + 1)·c.
        """
        data = bytearray(b"a" * 100_000)
        # Every `chars` is built here: allocating one scales with c too, and
        # inside the timed call it would pass for the cost being measured.
        short, long = b"x" * 99 + b"a", b"x" * 9_999 + b"a"
        first, absent = b"a" + b"x" * 9_999, b"x" * 10_000

        assert data.strip(short) == data.strip(long) == data.strip(first) == b""
        assert data.strip(absent) == data

        by_chars = growth(lambda: data.strip(short), lambda: data.strip(long), inner=3)
        match_first = best_ns(lambda: data.strip(first), inner=3)
        nothing_to_strip = best_ns(lambda: data.strip(absent), inner=3)
        match_last = best_ns(lambda: data.strip(long), inner=3)

        assert LINEAR < by_chars < QUADRATIC, f"100x the chars cost x{by_chars:.2f}"
        assert match_last > match_first * 4, (
            f"the byte's position in chars was free: {match_last:.0f}ns against {match_first:.0f}ns"
        )
        assert nothing_to_strip < match_last / 4, (
            f"stripping nothing cost {nothing_to_strip:.0f}ns against {match_last:.0f}ns"
        )

        # ... but not nothing: the boundary byte is still looked up.
        # Large chars buffers expose the scan beyond the fixed copy cost;
        # batching keeps timer overhead small for the shorter scan.
        tiny = bytearray(b"a" * 1_000)
        few, many = b"x" * 10_000, b"x" * 1_000_000
        assert tiny.strip(few) == tiny.strip(many) == tiny
        stopping = growth(lambda: tiny.strip(few), lambda: tiny.strip(many), inner=100)
        assert stopping > LINEAR, f"100x the chars cost x{stopping:.1f} with nothing to strip"

    @pytest.mark.timing
    def test_translate_reads_every_byte_of_delete(self) -> None:
        """The d term, at a receiver small enough for n not to hide it."""
        data = bytearray(b"a" * 1_000)
        few, many = b"x" * 10_000, b"x" * 1_000_000

        ratio = growth(
            lambda: data.translate(None, few), lambda: data.translate(None, many), inner=3
        )

        assert_linear("translate(None, delete)", ratio)

    def test_the_result_length_drives_what_a_transform_allocates(self) -> None:
        """The w term of `replace()`, the padding rows and `expandtabs()`.

        Held at a fixed input, each of these writes an output the caller
        sizes, and allocates it. The matching time term is timed separately,
        at a receiver small enough that the n term cannot hide it.
        """
        source = bytearray(b"a" * 10_000)
        tabs = bytearray(b"\t" * 10_000)

        peaks = {
            "replace": (
                peak_bytes(lambda: source.replace(b"a", b"b")),
                peak_bytes(lambda: source.replace(b"a", b"b" * 100)),
            ),
            "center": (
                peak_bytes(lambda: source.center(10_000)),
                peak_bytes(lambda: source.center(1_000_000)),
            ),
            "expandtabs": (
                peak_bytes(lambda: tabs.expandtabs(8)),
                peak_bytes(lambda: tabs.expandtabs(800)),
            ),
        }

        assert len(tabs.expandtabs(800)) == 8_000_000
        assert len(source.replace(b"a", b"b" * 100)) == 1_000_000
        for name, (narrow, wide) in peaks.items():
            assert wide > narrow * 10, f"{name} peaked at {narrow} and {wide} bytes"

    @pytest.mark.timing
    @FRESH_PAGES_ON_WINDOWS
    def test_the_result_length_drives_what_a_transform_costs(self) -> None:
        """The same w term in time, which allocation alone cannot settle.

        Ten bytes in, and a result of 1,000,000 then 10,000,000: a tenfold
        step, where linear gives about x10 and a result built by repeated
        concatenation would give about x100.
        """
        source = bytearray(b"a" * 10)
        tabs = bytearray(b"\t" * 10)
        filler, longer_filler = b"b" * 100_000, b"b" * 1_000_000

        ratios = {
            "center": growth(lambda: source.center(1_000_000), lambda: source.center(10_000_000)),
            "expandtabs": growth(
                lambda: tabs.expandtabs(100_000), lambda: tabs.expandtabs(1_000_000)
            ),
            "replace": growth(
                lambda: source.replace(b"a", filler),
                lambda: source.replace(b"a", longer_filler),
            ),
        }

        for name, ratio in ratios.items():
            assert 3 < ratio < 40, f"{name}: 10x the result cost x{ratio:.1f}"

    @pytest.mark.timing
    def test_expandtabs_reads_the_input_it_does_not_write(self) -> None:
        """`tabsize=0` produces nothing, and still costs the whole input."""
        small, large = bytearray(b"\t" * SMALL), bytearray(b"\t" * LARGE)

        assert large.expandtabs(0) == b""
        assert_linear(
            "expandtabs(0)", growth(lambda: small.expandtabs(0), lambda: large.expandtabs(0))
        )


class TestSplittingAndJoining:
    """`split()`, `splitlines()` | O(n); `partition()` | O(n + m) copying
    everything; `rsplit()` and `rpartition()` | O(n·m) in the worst case;
    `join()` | O(p + w) in the parts and the result."""

    def test_the_pieces_are_new_bytearrays(self) -> None:
        data = bytearray(b"a,b,c")

        parts = data.split(b",")

        assert parts == [b"a", b"b", b"c"]
        assert all(isinstance(part, bytearray) for part in parts)
        assert data.rsplit(b",", 1) == [b"a,b", b"c"]
        assert bytearray(b"a\nb").splitlines() == [b"a", b"b"]
        assert data.partition(b",") == (b"a", b",", b"b,c")
        assert data.rpartition(b"z") == (b"", b"", b"a,b,c")
        assert data.rpartition(b"z")[2] is not data

    def test_join_accepts_bytes_like_parts_and_returns_a_bytearray(self) -> None:
        joined = bytearray(b",").join([b"a", bytearray(b"b"), memoryview(b"c")])

        assert joined == b"a,b,c"
        assert isinstance(joined, bytearray)
        with pytest.raises(TypeError):
            bytearray(b",").join(["a"])  # type: ignore[list-item]

    @pytest.mark.timing
    def test_split_scales_with_the_buffer(self) -> None:
        # Half the usual sizes: a million pieces alone would pass 64 MB.
        small = bytearray(b"aaaaaaaaa," * (SMALL // 20))
        large = bytearray(b"aaaaaaaaa," * (LARGE // 20))

        ratio = growth(lambda: small.split(b","), lambda: large.split(b","))

        assert_linear("split()", ratio)

    def test_join_costs_something_per_part_whatever_it_holds(self) -> None:
        """Empty parts produce no output, and each still costs a descriptor."""
        parts = [b""] * 200_000

        peak = peak_bytes(lambda: bytearray(b"").join(parts))

        assert bytearray(b"").join(parts) == b""
        assert peak > 2_000_000, f"200,000 empty parts peaked at {peak} bytes"

    @pytest.mark.timing
    @FRESH_PAGES_ON_WINDOWS
    def test_join_scales_with_the_parts_and_with_the_result(self) -> None:
        few_parts, many_parts = [b"ab"] * 2_000, [b"ab"] * 200_000
        few_empty, many_empty = [b""] * 2_000, [b""] * 200_000
        small_parts, big_parts = [bytes(10_000)] * 10, [bytes(1_000_000)] * 10
        separator = bytearray(b",")

        by_count = growth(lambda: separator.join(few_parts), lambda: separator.join(many_parts))
        # An empty separator, so p empty parts produce no output at all and
        # only the part count can move the cost.
        nothing = bytearray(b"")
        by_empty_count = growth(lambda: nothing.join(few_empty), lambda: nothing.join(many_empty))
        by_size = growth(
            lambda: separator.join(small_parts), lambda: separator.join(big_parts), inner=3
        )

        assert_linear("join() over 100x the parts", by_count)
        assert_linear("join() over 100x the empty parts", by_empty_count)
        assert_linear("join() over 100x the bytes in ten parts", by_size)


class TestPredicatesAndConversions:
    """The `is*()` predicates | O(n) | O(1), stopping at the first deciding
    byte; `decode()`, `hex()` | O(n) | O(n); `fromhex()` inverts `hex()`."""

    def test_the_documented_results(self) -> None:
        data = bytearray(b"Hello")

        assert data.isalpha() and data.isalnum() and data.isascii() and data.istitle()
        assert not (data.isdigit() or data.islower() or data.isupper() or data.isspace())
        assert data.decode() == "Hello"
        assert data.decode("ascii") == "Hello"
        assert data.hex() == "48656c6c6f"
        assert data.hex(":") == "48:65:6c:6c:6f"
        assert data.hex("_", 2) == "48_656c_6c6f"
        assert bytearray.fromhex(data.hex()) == data
        assert isinstance(bytearray.fromhex(data.hex()), bytearray)

    @pytest.mark.timing
    def test_a_predicate_stops_at_the_first_deciding_byte(self) -> None:
        small, large = letters(SMALL), letters(LARGE)
        decided_early = bytearray(b"1") + large

        full_scan = growth(small.isalpha, large.isalpha)
        early_exit = growth(decided_early.isalpha, large.isalpha)

        assert_linear("isalpha()", full_scan)
        assert early_exit > LINEAR, f"a leading digit left isalpha() at x1/{early_exit:.0f}"

    @pytest.mark.timing
    @FRESH_PAGES_ON_WINDOWS
    def test_conversions_scale_with_the_buffer(self) -> None:
        small, large = letters(SMALL), letters(LARGE)

        ratios = {
            "decode": growth(small.decode, large.decode),
            "hex": growth(small.hex, large.hex),
            "isascii": growth(small.isascii, large.isascii),
        }

        for name, ratio in ratios.items():
            assert_linear(name, ratio)


class TestComparisonsIterationAndArithmetic:
    """`==` | O(n), O(1) when the lengths differ; `<` | O(min(n, k));
    `hash()` raises; iteration | O(n); `+` and `*` build a new bytearray of
    the result's length."""

    def test_the_documented_results(self) -> None:
        data = bytearray(b"ab")

        assert data == b"ab" and data != b"abc" and data < b"b"
        assert list(data) == [97, 98]
        assert data + b"c" == b"abc" and data * 3 == b"ababab" and 3 * data == data * 3
        assert data < b"abc" and not data > b"abc" and bytearray(b"b") > b"abc"
        assert data + b"c" is not data
        data *= 2
        assert data == b"abab"
        assert data * 0 == b"" and data * -1 == b""
        with pytest.raises(TypeError, match="unhashable"):
            hash(data)

    def test_converting_to_bytes_copies_the_buffer(self) -> None:
        data = bytearray(LARGE)

        peak = peak_bytes(lambda: bytes(data))

        assert peak >= LARGE, f"bytes() of {LARGE} bytes peaked at {peak}"

    @pytest.mark.timing
    @FRESH_PAGES_ON_WINDOWS
    def test_converting_to_bytes_scales_with_the_buffer(self) -> None:
        small, large = bytearray(SMALL), bytearray(LARGE)

        assert_linear("bytes(ba)", growth(lambda: bytes(small), lambda: bytes(large), inner=3))

    @pytest.mark.timing
    @FRESH_PAGES_ON_WINDOWS
    def test_repeating_in_place_scales_in_both_dimensions(self) -> None:
        """`*=` grows the receiver, so each run needs a fresh one; the buffer
        is built outside the measurement."""

        def repeat_cost(size: int, count: int) -> float:
            best: float | None = None
            for _ in range(5):
                data = bytearray(size)
                start = time.perf_counter_ns()
                data *= count
                elapsed = time.perf_counter_ns() - start
                best = elapsed if best is None else min(best, elapsed)
            assert best is not None
            return best

        by_length = repeat_cost(1_000_000, 10) / repeat_cost(10_000, 10)
        by_count = repeat_cost(10_000, 1_000) / repeat_cost(10_000, 10)

        assert_linear("ba *= count over 100x the bytes", by_length)
        assert_linear("ba *= count over 100x the count", by_count)

    @pytest.mark.timing
    def test_repeating_into_a_new_object_by_zero_or_less_is_constant(self) -> None:
        """`ba * count` for a count of 0 or less builds an empty bytearray
        without reading the receiver."""
        small, large = letters(SMALL), letters(LARGE)

        assert large * 0 == b"" and large * -1 == b""
        for count in (0, -1):
            ratio = growth(lambda c=count: small * c, lambda c=count: large * c, inner=100)  # type: ignore[misc]

            assert ratio < CONSTANT, f"ba * {count} on 100x the buffer cost x{ratio:.2f}"

    @pytest.mark.parametrize("count", [0, -3])
    def test_repeating_by_zero_or_less_empties_the_buffer(self, count: int) -> None:
        """Which is the release `clear()` pays for, not a count-sized result."""
        data = bytearray(1_000_000)

        data *= count

        assert data == b""
        assert data.__alloc__() <= 1, f"{data.__alloc__()} bytes still allocated"

    @pytest.mark.timing
    @FRESH_PAGES_ON_WINDOWS
    def test_concatenation_copies_both_operands(self) -> None:
        """O(n + k): each side moves the cost on its own."""
        small, large = bytearray(SMALL), bytearray(LARGE)
        tiny = bytearray(b"x")

        by_receiver = growth(lambda: small + tiny, lambda: large + tiny, inner=3)
        by_operand = growth(lambda: tiny + small, lambda: tiny + large, inner=3)

        assert_linear("ba + other over 100x the receiver", by_receiver)
        assert_linear("ba + other over 100x the operand", by_operand)

    @pytest.mark.timing
    def test_equality_walks_equal_lengths_and_shortcuts_different_ones(self) -> None:
        small, small_twin = bytearray(SMALL), bytearray(SMALL)
        large, large_twin = bytearray(LARGE), bytearray(LARGE)
        small_longer, large_longer = bytearray(SMALL + 1), bytearray(LARGE + 1)

        same_length = growth(lambda: small == small_twin, lambda: large == large_twin)
        different = growth(lambda: small == small_longer, lambda: large == large_longer, inner=100)

        assert_linear("== over equal lengths", same_length)
        assert different < CONSTANT, f"== on different lengths cost x{different:.2f} on 100x"

    @pytest.mark.timing
    def test_ordering_walks_the_shorter_operand_to_the_first_difference(self) -> None:
        """O(min(n, k)): the longer operand adds nothing, and an early
        difference stops the walk at once."""
        small, small_twin = bytearray(SMALL), bytearray(SMALL)
        large, large_twin = bytearray(LARGE), bytearray(LARGE)
        small_longer = bytearray(SMALL + 1)
        early_small, early_large = (
            bytearray(b"\x01" + bytes(SMALL)),
            bytearray(b"\x01" + bytes(LARGE)),
        )

        equal = growth(lambda: small < small_twin, lambda: large < large_twin)
        longer_other = growth(lambda: small < small_longer, lambda: small < large, inner=10)
        longer_receiver = growth(lambda: small_longer < small, lambda: large < small, inner=10)
        early = growth(lambda: small < early_small, lambda: large < early_large, inner=100)

        assert_linear("< over equal operands", equal)
        assert longer_other < CONSTANT, f"< against a 100x longer operand cost x{longer_other:.2f}"
        assert longer_receiver < CONSTANT, (
            f"< on a 100x longer receiver cost x{longer_receiver:.2f}"
        )
        assert early < CONSTANT, f"< with a first-byte difference cost x{early:.2f} on 100x"

    @pytest.mark.timing
    @FRESH_PAGES_ON_WINDOWS
    def test_iteration_and_repetition_scale_with_their_output(self) -> None:
        small, large = letters(SMALL), letters(LARGE)

        iteration = growth(lambda: sum(small), lambda: sum(large))
        making_an_iterator = growth(lambda: iter(small), lambda: iter(large), inner=100)
        # Repetition is measured on buffers one order smaller: the row is
        # O(n·count) in the result, and a 100 MB one prices the page faults
        # of writing it rather than the product.
        narrow, wide = letters(10_000), letters(1_000_000)
        by_length = growth(lambda: narrow * 10, lambda: wide * 10, inner=3)
        by_count = growth(lambda: narrow * 10, lambda: narrow * 1_000, inner=3)

        assert_linear("iterating", iteration)
        assert_linear("ba * count over 100x the bytes", by_length)
        assert_linear("ba * count over 100x the count", by_count)
        assert making_an_iterator < CONSTANT, f"iter() cost x{making_an_iterator:.2f} on 100x"


# typeshed does not declare the reflected slot bytearray defines.
RMOD = vars(bytearray)["__rmod__"]


class TestFormatting:
    """`ba % values` | O(n + w) | O(n + w) as a new bytearray;
    `bytearray.__rmod__(other)` | O(1), `NotImplemented`, for an `other`
    that is not a bytearray, and formats a bytearray `other`."""

    def test_the_documented_results(self) -> None:
        template = bytearray(b"%d-%s")

        result = template % (5, b"x")

        assert result == b"5-x" and type(result) is bytearray
        assert template == b"%d-%s"
        plain = bytearray(b"abc")
        assert plain % () == plain and plain % () is not plain

    def test_the_reflected_operator_rejects_anything_but_a_bytearray(self) -> None:
        data = bytearray(b"abc")

        for other in (5, b"%s", "%s"):
            assert RMOD(data, other) is NotImplemented
        formatted = RMOD(data, bytearray(b"<%s>"))
        assert formatted == b"<abc>" and type(formatted) is bytearray
        with pytest.raises(TypeError):
            5 % data  # type: ignore[operator]
        assert b"<%s>" % data == b"<abc>"
        assert type(b"<%s>" % data) is bytes

    def test_a_bytes_template_never_calls_it(self) -> None:
        class Refusing(bytearray):
            def __rmod__(self, other: object) -> object:
                raise AssertionError("bytes formatting reached __rmod__")

        assert b"<%s>" % Refusing(b"abc") == b"<abc>"

    @pytest.mark.timing
    @FRESH_PAGES_ON_WINDOWS
    def test_formatting_scales_with_the_template_and_with_the_result(self) -> None:
        small, large = letters(SMALL), letters(LARGE)
        template = bytearray(b"%s")
        short, long = bytes(SMALL), bytes(LARGE)

        by_template = growth(lambda: small % (), lambda: large % (), inner=3)
        by_result = growth(lambda: template % (short,), lambda: template % (long,), inner=3)

        assert_linear("ba % () over 100x the template", by_template)
        assert_linear("ba % (value,) over 100x the result", by_result)

    def test_formatting_allocates_its_result(self) -> None:
        value = bytes(LARGE)

        peak = peak_bytes(lambda: bytearray(b"%s") % (value,))

        assert peak >= LARGE, f"formatting a {LARGE}-byte value peaked at {peak}"

    @pytest.mark.timing
    def test_rejecting_a_non_bytearray_does_not_scale_with_the_buffer(self) -> None:
        small, large = letters(SMALL), letters(LARGE)

        ratio = growth(lambda: RMOD(small, 5), lambda: RMOD(large, 5), inner=100)

        assert ratio < CONSTANT, f"__rmod__() on 100x the buffer cost x{ratio:.2f}"


class TestObjectProtocol:
    """`ba.name` | O(1); `repr(ba)`, `str(ba)` | O(n) | O(n);
    `sys.getsizeof()`, `__sizeof__()`, `__alloc__()` | O(1) and count
    overallocation; `__reduce__()`, `__reduce_ex__()` | O(n) | O(n) copies."""

    def test_str_is_repr_and_warns_under_dash_b(self) -> None:
        data = bytearray(b"a\x00")
        command = "str(bytearray(b'a'))"

        assert repr(data) == str(data) == "bytearray(b'a\\x00')"
        warned, quiet = (
            subprocess.run(
                [sys.executable, *flags, "-c", command],
                capture_output=True,
                text=True,
                check=True,
            )
            for flags in (["-b"], [])
        )
        assert "BytesWarning: str() on a bytearray instance" in warned.stderr
        assert quiet.stderr == ""

    def test_repr_allocates_its_text(self) -> None:
        data = letters(LARGE)

        peak = peak_bytes(lambda: repr(data))

        assert peak >= LARGE, f"repr() of {LARGE} bytes peaked at {peak}"

    @pytest.mark.timing
    @FRESH_PAGES_ON_WINDOWS
    def test_repr_scales_with_the_buffer(self) -> None:
        small, large = letters(SMALL), letters(LARGE)

        assert_linear("repr(ba)", growth(lambda: repr(small), lambda: repr(large), inner=3))

    def test_the_size_counts_the_allocation_not_the_length(self) -> None:
        data = bytearray(1_000)
        data.append(0)

        assert data.__alloc__() > len(data) + EXACT_FIT, "a modest append did not overallocate"
        for buffer in (data, bytearray(), bytearray(b"abc")):
            assert sys.getsizeof(buffer) == buffer.__sizeof__()
            assert buffer.__sizeof__() == bytearray().__sizeof__() + buffer.__alloc__()

    @pytest.mark.timing
    def test_size_and_attribute_lookup_do_not_scale_with_the_buffer(self) -> None:
        small, large = letters(SMALL), letters(LARGE)

        ratios = {
            "sys.getsizeof": growth(
                lambda: sys.getsizeof(small), lambda: sys.getsizeof(large), inner=100
            ),
            "__sizeof__": growth(small.__sizeof__, large.__sizeof__, inner=100),
            "__alloc__": growth(small.__alloc__, large.__alloc__, inner=100),
            "ba.append": growth(lambda: small.append, lambda: large.append, inner=100),
        }

        for name, ratio in ratios.items():
            assert ratio < CONSTANT, f"{name}: 100x the buffer cost x{ratio:.2f}"

    def test_reduce_returns_a_copy_at_every_protocol(self) -> None:
        original = b"\x00\xffabc"
        data = bytearray(original)
        reductions: list[Any] = [data.__reduce__()] + [
            data.__reduce_ex__(protocol) for protocol in range(pickle.HIGHEST_PROTOCOL + 1)
        ]
        data[:] = b"other"

        for cls, args, *_ in reductions:
            assert cls is bytearray
            assert cls(*args) == original, "the reduction shares the buffer"

    @pytest.mark.parametrize("protocol", [2, pickle.HIGHEST_PROTOCOL])
    def test_reduce_allocates_the_bytes_it_copies(self, protocol: int) -> None:
        data = letters(LARGE)

        peak = peak_bytes(lambda: data.__reduce_ex__(protocol))

        assert peak >= LARGE, f"__reduce_ex__({protocol}) of {LARGE} bytes peaked at {peak}"

    @pytest.mark.timing
    @FRESH_PAGES_ON_WINDOWS
    def test_reduce_scales_with_the_buffer(self) -> None:
        small, large = letters(SMALL), letters(LARGE)

        ratio = growth(lambda: small.__reduce_ex__(4), lambda: large.__reduce_ex__(4), inner=3)

        assert_linear("__reduce_ex__(4)", ratio)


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
        line, source = next((n, s) for n, s in _blocks() if "assert first == ord" in s)
        mutated = source.replace('assert first == ord("p")', 'assert first == ord("q")', 1)

        assert mutated != source, f"the mutation matched nothing in {PAGE.name}:{line}"
        assert _run_block(mutated, tmp_path).returncode != 0
