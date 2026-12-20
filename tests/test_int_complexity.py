"""Tests for docs/builtins/int.md and docs/builtins/int_func.md.

CPython stores an int as 30-bit digits (`sys.int_info.bits_per_digit`). The
type page's bounds are in bit lengths and the constructor page's in string
length. Where a bound can be settled without a stopwatch it is: identity
checks separate "returns x itself" from a copy, `sys.getsizeof` separates a
result sized by the narrower operand from one sized by the wider, and
tracemalloc's peak separates a copy from a borrow.

The growth tests time an operation at two sizes and assert on the ratio. The
size step is 4x, so linear predicts 4x, Karatsuba 4^1.58 = 9x and schoolbook
16x; the constant-time tests step 64x instead, see below. Inputs are random
bits for the type page and repeated characters for the constructor page.
Measured on one aarch64 machine under CPython 3.14.7:

* addition and subtraction of a 100,000-bit value from 1M then 4M bits: x3.8;
* multiplication of two 100,000-bit operands against 400,000-bit ones: x9.2,
  the Karatsuba shape; a 1,000-bit multiplier against a 4M-then-16M-bit
  operand: x4.1, schoolbook, linear in the wide operand; a 100,000-bit
  multiplier, above the cutoff, against 1M then 4M bits: x4.1, still linear
  in the wide operand, which is the O(n * m^0.58) slicing;
* schoolbook division, sized under the 3.12 divide-and-conquer thresholds:
  x3.9 for 4x the divisor at a fixed 4,000-bit quotient and x3.9 for 4x the
  quotient at a fixed 8,000-bit divisor, so the cost is the product of the
  two widths, not of the dividend and the divisor; a one-digit divisor
  scales x3.8 with the dividend; equal widths from 1M to 4M bits: x4.05; a
  positive dividend below the divisor is returned as the remainder itself
  and costs x1.0 for 4x the divisor when it has fewer digits, x4.0 when it
  shares the divisor's top digit; a negative one allocates an m-bit
  remainder and costs x4.0;
* division of a 200,000-bit value by a 100,000-bit one against 4x both: x8.9
  on 3.14, the divide-and-conquer shape, against the schoolbook figure on
  3.11 recorded in TestHugeDivision;
* true division with both operands 1M then 4M bits: x4.9;
* negation of a 1M-bit value allocates 133 KB at peak and 533 KB for 4M
  bits: a copy, so `-x` and `abs(-x)` are linear in the width;
* `a & b` with a 1,000-bit `b` and a 1M-then-4M-bit `a`: x1.0, and the
  result is the size of `b`; `a | b` and `a ^ b` at 250,000, 4M and 64M
  bits allocate a fresh result as wide as the larger operand. Traced peaks
  grow between 8x and 32x per 16x size step; their time scaling is not timed;
* `~x`, `x << 100`, `x >> 100`: x3.7-x4.0; `1 << s` for 16x the shift: x15;
  `x >> (n - 100)`: x1.0 for a non-negative x; for a negative x with 1M
  then 16M bits, batched 20 calls per sample: x16 for 16x the width;
* the constant-time claims - `bit_length`, `int(x)`, `bool(x)`, `abs` of a
  non-negative value, `a & b` with a narrow `b`, a comparison of different
  widths, a right shift that keeps 100 bits - are sub-microsecond calls, so
  each sample runs the call 200 times and the sizes are 1M against 64M bits
  rather than 4M: linear would be x64, and every one measured x1.0;
* `bin`, `hex`, `oct`: x4.1, x4.1, x3.9;
* comparing distinct equal values at 64,000, 640,000 and 6,400,000 bits is
  batched 20 calls per sample. Each 10x width step must cost between 3x and
  30x, excluding constant and quadratic growth; comparing values of different
  widths: x1.0;
* `hash`: x4.0; `bit_count`: x3.9; `from_bytes` on prepared random inputs of
  125,000, 1,250,000 and 12,500,000 bytes is batched 20 calls per sample.
  Each 10x byte-count step must cost between 3x and 30x, excluding constant
  and quadratic growth on both intervals. Input generation is not timed;
  byte order stays big-endian and signedness stays unsigned.
  `to_bytes` of a fixed
  1,000-bit value into 125,000, 1,250,000 and 12,500,000 bytes is batched
  20 calls per sample. Each 10x length step must cost between 3x and 30x,
  separating linear from constant and quadratic at a fixed value width;
* `str`, `repr` and `f"{x}"` of 250 then 4,000 decimal digits: x227-x295 on
  3.11.17 and 3.14.8, against a floor of x64 between linear's x16 and
  quadratic's x256; quadratic on every version because 4,000 digits is under
  the 3.12 fast path's 1,000-digit (30-bit) threshold; 20,000 then 80,000 digits: x8.5 on 3.14.7 and x16.3 on 3.11.17;
* `int(str)` in base 16 for 100,000 then 400,000 characters: x4.2, and base
  2: x4.1; base 3 for 5,000 then 20,000: x15.7, base 36: x16.8, base 10 for
  1,000 then 4,000: x15.7; base 10 for 20,000 then 80,000: x9.0 on 3.14.7
  and x16.7 on 3.11.17.

The dunder rows, measured under CPython 3.15.2 on the same machine and run
on 3.11.18:

* every binary dunder of +, -, *, /, //, %, divmod, **, &, |, ^, << and >>
  equals its operator for an int and a bool `y`, the reflected one with `y`
  on the left, and `int.__rrshift__(3, 40)` is 5; both return
  NotImplemented for a float, complex, Fraction, Decimal and str, and the
  six comparison dunders agree with their operators and return
  NotImplemented for the same types. `2 + 1.5` equals
  `float.__radd__(1.5, 2)` and `2 + Fraction(1, 2)` is a Fraction. A zero
  divisor (0 and False) raises ZeroDivisionError through the operators and
  both dunders, with the reflected dunder's receiver as the divisor, and a
  negative shift raises ValueError. `(10**400) / 1` and
  `(2**1024 - 2**970) / 1` raise OverflowError, and one less than the
  latter rounds to `sys.float_info.max`. `int.__pow__` with a modulus equals
  three-argument pow();
* the integer conversions - int(), operator.index, math.trunc/floor/ceil,
  round() and their dunders - return a small, a 101-bit and a negative
  101-bit int itself, and every one of them returns a plain-int copy of a
  subclass instance, as `+x` does; round() with an ndigits of None, 0, 2
  and 10**6 and `__round__` with 0, 2 and 10**6 return x itself;
  `__round__(None)` does from 3.14 and raises TypeError on 3.11. A negative
  ndigits rounds ties to even, and `round(2_000, -16_000)` costs x123-x129
  over `round(2_000, -1_000)`, against a floor of x40 between linear's x16
  and Karatsuba squaring's x80;
* `float(x)` and `int.__float__` round 2**53 + 1 down and 2**53 + 3 up, ties
  to even, raise OverflowError for 2**1024 - 2**970 and return
  `sys.float_info.max` for one less. Rejecting 2**k beyond the float range
  costs x77-x81 from k = 100,000 to 10,000,000, asserted between x20 and
  x1,000; rejecting random bits from 1M to 64M bits costs x1.0-x1.5,
  asserted under x5;
* `format()` with "", "d" and "n" equals `str(x)` in the C locale, and
  those, ",", "_" and ">10d" raise ValueError past the default cap; "b",
  "o", "x", "X", "_x" and "#x" are uncapped; "d" and "n" are timed with
  `str` above, x171-x247, and "x" and "_b" with `bin` above, x4.0-x4.4;
  every float type gives what formatting `float(x)` gives for 2**53 + 1 and
  raises OverflowError for 10**400. ".1000000g" and ".1000000G" format 1 as
  "1" with traced peaks above 500,000 bytes, against under 10,000 for ".10g"
  and ".10G". Padding is checked by output length only, not timed;
* `int.__sizeof__` equals `sys.getsizeof`, grows x4.0 for 4x the bits, and
  both are timed constant with the other O(1) calls above. Allocation of
  `__getnewargs__()` grows x4.00 for 4x the bits, and the tuple's sole
  element is not x for a 1M-bit x and is x itself for a cached small int; pickling a
  counting int subclass calls it once at every protocol from 2 up and not at
  0 or 1.

`int.__getattribute__` is in `vars(int)`, and so audited, on 3.11 only,
which is asserted; its row is checked by looking up `real` and
`denominator`. The q * b division term of `round(x, ndigits)` follows from
the `//` row and is not timed: the timing holds x at 2,000. The length of a
format spec and of an attribute name is not priced, as the page states.

The thresholds themselves - 70 digits for Karatsuba and 140 for squaring, 300 and 150 digits for
divide-and-conquer division, 1,000 digits for `str`, 6,000 characters for
`int(str)` - are read from Objects/longobject.c on the released 3.14 branch
and not measured; the tests size their inputs to land on the intended side.

Covered elsewhere: `x ** y` by tests/test_pow_complexity.py, which owns the
bounds the row repeats; float()'s scan by the float pages, with the absence of
a cap asserted in tests/test_complexity_caveats.py.

Not settled by running code: the PyPy sentences, which no interpreter here can
run.

Not varied: the digit pattern. Most of the type page's growth tests use
random bits; the equal-top-digit division test uses sparse operands, and the
float-rejection tests time powers of two and random bits separately, so where
the low-bit scan of `float(x)` stops between those two extremes is not
measured. Mixed-type operations are checked by their results, not by
recording which operand's method ran. No test runs on a 15-bit-digit build,
which no supported CI platform uses.
"""

import locale
import math
import operator
import pathlib
import pickle
import re
import subprocess
import sys
import textwrap
import time
import tracemalloc
import warnings
from collections.abc import Callable
from decimal import Decimal
from fractions import Fraction
from functools import partial
from random import Random
from typing import Any

import pytest

from scripts import audit_documentation as audit

PAGE_DIR = pathlib.Path(__file__).parent.parent / "docs" / "builtins"
TYPE_PAGE = PAGE_DIR / "int.md"
FUNCTION_PAGE = PAGE_DIR / "int_func.md"

LINEAR_AT_4X = 4.0
"""What a linear operation costs for four times the input."""

FRESH_PAGES_ON_WINDOWS = pytest.mark.skipif(
    sys.platform == "win32",
    reason="on Windows a new result above about 1 MB is freshly committed, zero-filled pages, "
    "so a step to it from a cache-resident smaller result prices page faults",
)
"""The Windows heap hands a block above about 1 MB to VirtualAlloc and returns
it on free. A result below that stays cache-resident, one above it is freshly
committed pages on every call, and one near it is either, run to run: a step
that crosses it costs x10 to x30 more than the growth class."""


def best_time(func: Callable[[], Any], repeats: int = 5) -> float:
    """Return the fastest of several runs, which is the least noisy estimate."""
    times: list[float] = []
    for _ in range(repeats):
        start = time.perf_counter()
        func()
        times.append(time.perf_counter() - start)
    return min(times)


def ratio(small: Callable[[], Any], large: Callable[[], Any], repeats: int = 5) -> float:
    return best_time(large, repeats) / best_time(small, repeats)


def random_bits(bits: int, seed: int = 7) -> int:
    """A random int of exactly `bits` bits."""
    return Random(seed).getrandbits(bits) | (1 << (bits - 1))


def batched(func: Callable[[], Any], loops: int = 200) -> Callable[[], None]:
    """Run a sub-microsecond call enough times for the timer to see it."""

    def run() -> None:
        for _ in range(loops):
            func()

    return run


def peak_bytes(func: Callable[[], Any]) -> int:
    tracemalloc.start()
    try:
        func()
        return tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()


@pytest.fixture
def default_cap() -> Any:
    """Pin the decimal digit cap at its default for one test and put it back."""
    limit = sys.get_int_max_str_digits()
    sys.set_int_max_str_digits(sys.int_info.default_max_str_digits)
    try:
        yield
    finally:
        sys.set_int_max_str_digits(limit)


@pytest.fixture
def uncapped_digits() -> Any:
    """Lift the decimal digit cap for one test and put it back."""
    limit = sys.get_int_max_str_digits()
    sys.set_int_max_str_digits(0)
    try:
        yield
    finally:
        sys.set_int_max_str_digits(limit)


class TestDigits:
    def test_thirty_bit_digits(self) -> None:
        assert sys.int_info.bits_per_digit == 30


class TestAdditionAndSubtraction:
    @pytest.mark.timing
    @pytest.mark.parametrize(
        "operation",
        [
            pytest.param(lambda x, y: x + y, id="add"),
            pytest.param(lambda x, y: x - y, id="sub"),
        ],
    )
    def test_linear_in_the_wider_operand(self, operation: Callable[[int, int], int]) -> None:
        narrow = random_bits(100_000)
        small, large = random_bits(1_000_000), random_bits(4_000_000)

        growth = ratio(lambda: operation(small, narrow), lambda: operation(large, narrow))

        assert 2.5 < growth < 7, f"x{growth:.1f} for 4x the wide operand"


class TestMultiplication:
    @pytest.mark.timing
    def test_wide_operands_multiply_in_karatsuba_time(self) -> None:
        a, b = random_bits(100_000), random_bits(100_000, seed=8)
        c, d = random_bits(400_000), random_bits(400_000, seed=8)

        growth = ratio(lambda: a * b, lambda: c * d)

        assert 6 < growth < 13, f"x{growth:.1f} for 4x the bits (schoolbook 16, Karatsuba 9)"

    @pytest.mark.timing
    def test_a_narrow_multiplier_is_linear_in_the_wide_operand(self) -> None:
        narrow = random_bits(1_000)
        a, b = random_bits(4_000_000), random_bits(16_000_000)

        growth = ratio(lambda: a * narrow, lambda: b * narrow)

        assert growth < 7, f"x{growth:.1f} for 4x the wide operand"

    @pytest.mark.timing
    def test_a_multiplier_above_the_cutoff_is_still_linear_in_the_wider_operand(self) -> None:
        """Karatsuba on unequal widths slices the wide operand into pieces the
        size of the narrow one: O(n * m^0.58), linear in n at a fixed m."""
        multiplier = random_bits(100_000)
        a, b = random_bits(1_000_000), random_bits(4_000_000)

        growth = ratio(lambda: a * multiplier, lambda: b * multiplier, repeats=3)

        assert growth < 7, f"x{growth:.1f} for 4x the wide operand"


class TestSchoolbookDivision:
    """Sized under the 3.12 thresholds (a divisor of 300 digits and a quotient
    of 150) so every supported version runs the same algorithm."""

    @pytest.mark.timing
    def test_cost_is_linear_in_the_divisor_at_a_fixed_quotient(self) -> None:
        quotient_bits = 4_000
        small_divisor, large_divisor = random_bits(50_000), random_bits(200_000)
        small = random_bits(50_000 + quotient_bits, seed=8)
        large = random_bits(200_000 + quotient_bits, seed=8)

        growth = ratio(lambda: divmod(small, small_divisor), lambda: divmod(large, large_divisor))

        assert growth < 7, f"x{growth:.1f} for 4x the divisor; O(n * m) would give about 16"

    @pytest.mark.timing
    def test_cost_is_linear_in_the_quotient_at_a_fixed_divisor(self) -> None:
        divisor = random_bits(8_000)
        small, large = random_bits(58_000, seed=8), random_bits(208_000, seed=8)

        growth = ratio(lambda: divmod(small, divisor), lambda: divmod(large, divisor))

        assert growth < 7, f"x{growth:.1f} for 4x the quotient"

    @pytest.mark.timing
    def test_a_one_digit_divisor_is_one_pass(self) -> None:
        small, large = random_bits(1_000_000), random_bits(4_000_000)

        growth = ratio(lambda: divmod(small, 7), lambda: divmod(large, 7))

        assert growth < 7, f"x{growth:.1f} for 4x the dividend"

    @pytest.mark.timing
    def test_equal_widths_cost_the_divisor(self) -> None:
        """The divisor is one below the dividend so the quotient is one digit
        rather than zero, which would take the O(1) exit instead."""
        small, large = random_bits(1_000_000), random_bits(4_000_000)
        small_divisor, large_divisor = small - 1, large - 1

        growth = ratio(lambda: divmod(small, small_divisor), lambda: divmod(large, large_divisor))

        assert 2.5 < growth < 7, f"x{growth:.1f} for 4x both widths"

    def test_a_positive_dividend_below_the_divisor_is_returned_as_the_remainder(self) -> None:
        dividend, divisor = random_bits(1_000), random_bits(4_000_000)

        assert dividend % divisor is dividend
        assert divmod(dividend, divisor) == (0, dividend)

    @pytest.mark.timing
    def test_a_positive_dividend_below_the_divisor_costs_nothing_more_for_a_wider_divisor(
        self,
    ) -> None:
        dividend = random_bits(1_000)
        small, large = random_bits(1_000_000), random_bits(64_000_000)

        growth = ratio(batched(lambda: dividend % small), batched(lambda: dividend % large), 10)

        assert growth < 5, f"x{growth:.1f} for 64x the divisor; linear would be 64"

    @pytest.mark.timing
    def test_a_smaller_dividend_with_the_same_top_digit_still_divides(self) -> None:
        """The O(1) exit needs fewer digits or a smaller top digit; two values
        that share their top digit go through schoolbook division, O(m)."""
        small_dividend, large_dividend = (1 << 1_000_000) + 1, (1 << 4_000_000) + 1
        small_divisor, large_divisor = small_dividend + 1, large_dividend + 1

        growth = ratio(
            lambda: divmod(small_dividend, small_divisor),
            lambda: divmod(large_dividend, large_divisor),
        )

        assert 2.5 < growth < 7, f"x{growth:.1f} for 4x both widths"

    def test_a_negative_dividend_below_the_divisor_allocates_the_remainder(self) -> None:
        small, large = -1 % (1 << 1_000_000), -1 % (1 << 4_000_000)

        assert 3 < sys.getsizeof(large) / sys.getsizeof(small) < 5

    @pytest.mark.timing
    def test_modulo_costs_the_same_as_division(self) -> None:
        quotient_bits = 4_000
        small_divisor, large_divisor = random_bits(50_000), random_bits(200_000)
        small = random_bits(50_000 + quotient_bits, seed=8)
        large = random_bits(200_000 + quotient_bits, seed=8)

        growth = ratio(lambda: small % small_divisor, lambda: large % large_divisor)

        assert growth < 7, f"x{growth:.1f} for 4x the divisor"


class TestHugeDivision:
    """Above both thresholds, 3.12 hands division to a divide-and-conquer
    algorithm in _pylong; before that it is schoolbook all the way up.
    Measured for this test's sizes: x8.9 on 3.14.7 and x16.6 on 3.11.17."""

    @pytest.mark.timing
    def test_growth_for_four_times_both_operands(self) -> None:
        small_divisor, large_divisor = random_bits(100_000), random_bits(400_000)
        small, large = random_bits(200_000, seed=8), random_bits(800_000, seed=8)

        growth = ratio(
            lambda: divmod(small, small_divisor), lambda: divmod(large, large_divisor), repeats=3
        )

        if sys.version_info >= (3, 12):
            assert 6 < growth < 13, f"x{growth:.1f}; divide-and-conquer predicts about 9"
        else:
            assert growth > 12, f"x{growth:.1f}; schoolbook predicts about 16"


class TestTrueDivision:
    @pytest.mark.timing
    def test_cost_is_linear_in_the_operand_widths(self) -> None:
        small_divisor, large_divisor = random_bits(1_000_000), random_bits(4_000_000)
        small, large = small_divisor * 3 + 7, large_divisor * 3 + 7

        growth = ratio(lambda: small / small_divisor, lambda: large / large_divisor)

        assert growth < 8, f"x{growth:.1f} for 4x both operands"

    def test_the_result_is_a_float(self) -> None:
        result = (10**400) / (10**399)

        assert isinstance(result, float)
        assert result == 10.0


class TestSignOperations:
    def test_negation_copies_the_digits(self) -> None:
        small, large = random_bits(1_000_000), random_bits(4_000_000)

        growth = peak_bytes(lambda: -large) / peak_bytes(lambda: -small)

        assert 3 < growth < 5, f"x{growth:.1f} bytes at peak for 4x the bits"
        negated = -small
        assert -negated is not small

    def test_abs_of_a_negative_copies_and_of_a_non_negative_returns_itself(self) -> None:
        positive = random_bits(1_000_000)
        negative = -positive

        assert abs(positive) is positive
        assert abs(negative) is not positive
        assert peak_bytes(lambda: abs(negative)) > sys.getsizeof(positive) // 2

    def test_unary_plus_returns_the_int_itself(self) -> None:
        value = random_bits(1_000)

        assert +value is value


class TestBitwise:
    @pytest.mark.timing
    def test_and_costs_the_narrower_operand_when_both_are_non_negative(self) -> None:
        narrow = random_bits(1_000)
        small, large = random_bits(1_000_000), random_bits(64_000_000)

        growth = ratio(batched(lambda: small & narrow), batched(lambda: large & narrow), 10)

        assert growth < 5, f"x{growth:.1f} for 64x the wide operand; linear would be 64"

    def test_the_result_of_and_is_sized_by_the_narrower_operand(self) -> None:
        narrow, wide = random_bits(1_000), random_bits(4_000_000)

        assert sys.getsizeof(wide & narrow) == sys.getsizeof(narrow)
        assert sys.getsizeof(wide | narrow) == sys.getsizeof(wide)

    def test_a_negative_operand_makes_and_as_wide_as_the_other(self) -> None:
        narrow, wide = random_bits(1_000), random_bits(4_000_000)

        assert sys.getsizeof(wide & -narrow) == sys.getsizeof(wide)
        assert sys.getsizeof(-wide & narrow) == sys.getsizeof(narrow)

    @pytest.mark.serial
    @pytest.mark.parametrize(
        "operation",
        [
            pytest.param(lambda x, y: x | y, id="or"),
            pytest.param(lambda x, y: x ^ y, id="xor"),
        ],
    )
    def test_or_and_xor_allocate_for_the_wider_operand(
        self, operation: Callable[[int, int], int]
    ) -> None:
        """Fresh wide results require storage even when the other operand is narrow.

        Trace 250,000, 4,000,000 and 64,000,000 bits with a fixed positive
        1,000-bit operand. This measures output allocation, not running time;
        signs and digit patterns are not varied.
        """
        narrow = random_bits(1_000)
        peaks = []
        for size in (250_000, 4_000_000, 64_000_000):
            wide = random_bits(size)
            result = operation(wide, narrow)
            assert result is not wide
            assert result.bit_length() == size
            peak = peak_bytes(partial(operation, wide, narrow))
            assert peak >= sys.getsizeof(result)
            peaks.append(peak)

        for small, large in zip(peaks[:-1], peaks[1:], strict=True):
            assert 8 * small < large < 32 * small, f"16x the wide operand: peaks {peaks}"

    @pytest.mark.timing
    @pytest.mark.parametrize(
        "operation",
        [
            pytest.param(lambda x: ~x, id="invert"),
            pytest.param(lambda x: x << 100, id="lshift"),
            pytest.param(lambda x: x >> 100, id="rshift"),
            pytest.param(lambda x: x.bit_count(), id="bit_count"),
            pytest.param(lambda x: hash(x), id="hash"),
            pytest.param(bin, id="bin", marks=FRESH_PAGES_ON_WINDOWS),
            pytest.param(hex, id="hex", marks=FRESH_PAGES_ON_WINDOWS),
            pytest.param(oct, id="oct", marks=FRESH_PAGES_ON_WINDOWS),
            pytest.param(lambda x: format(x, "x"), id="format-x", marks=FRESH_PAGES_ON_WINDOWS),
            pytest.param(lambda x: format(x, "_b"), id="format-_b", marks=FRESH_PAGES_ON_WINDOWS),
        ],
    )
    def test_linear_in_the_bit_length(self, operation: Callable[[int], Any]) -> None:
        small, large = random_bits(1_000_000), random_bits(4_000_000)

        growth = ratio(lambda: operation(small), lambda: operation(large))

        assert 2.5 < growth < 7, f"x{growth:.1f} for 4x the bits"

    @pytest.mark.timing
    @FRESH_PAGES_ON_WINDOWS
    def test_a_left_shift_of_one_is_linear_in_the_shift(self) -> None:
        """A shift of 1 is an allocation and little else, so the step is 16x
        to keep the measurement above timer noise: linear predicts 16."""
        growth = ratio(batched(lambda: 1 << 1_000_000, 20), batched(lambda: 1 << 16_000_000, 20))

        assert 6 < growth < 40, f"x{growth:.1f} for 16x the shift"

    @pytest.mark.timing
    def test_a_right_shift_costs_the_surviving_bits(self) -> None:
        small, large = random_bits(1_000_000), random_bits(64_000_000)

        growth = ratio(
            batched(lambda: small >> (1_000_000 - 100)),
            batched(lambda: large >> (64_000_000 - 100)),
            10,
        )

        assert growth < 5, f"x{growth:.1f} for 64x the bits when 100 survive either way"

    @pytest.mark.timing
    def test_a_negative_right_shift_is_linear_in_the_width(self) -> None:
        """Keep the result at 100 bits while the negative input grows 16x.

        Batch 20 calls after warm-up: linear predicts 16x, constant work 1x,
        and quadratic 256x. CPython 3.14.7 measures about 16x. Inputs use
        one random seed; result width and input distribution are not varied.
        """
        small, large = -random_bits(1_000_000), -random_bits(16_000_000)
        small_shift, large_shift = 1_000_000 - 100, 16_000_000 - 100
        for value, shift in ((small, small_shift), (large, large_shift)):
            result = value >> shift
            assert result < 0 and result.bit_length() == 100

        small_batch = batched(lambda: small >> small_shift, 20)
        large_batch = batched(lambda: large >> large_shift, 20)
        small_batch()
        large_batch()
        growth = ratio(small_batch, large_batch, repeats=7)

        assert 6 < growth < 48, f"x{growth:.1f} for 16x the bits when 100 survive either way"

    def test_a_negative_right_shift_rounds_toward_minus_infinity(self) -> None:
        assert -7 >> 1 == -4

    def test_shift_results_are_sized_by_the_shift(self) -> None:
        assert (1 << 4_000).bit_length() == 4_001
        assert (random_bits(4_000) >> 3_000).bit_length() == 1_000
        assert random_bits(4_000) >> 4_000 == 0

    def test_hex_and_binary_formatting_are_uncapped(self) -> None:
        wide = random_bits(100_000)

        assert len(format(wide, "x")) == 25_000
        assert len(f"{wide:b}") == 100_000


class TestComparison:
    @pytest.mark.timing
    def test_equal_widths_compare_digit_by_digit(self) -> None:
        times = []
        for bits in (64_000, 640_000, 6_400_000):
            value = random_bits(bits)
            copy = value + 0
            assert value == copy and value is not copy
            operation = batched(partial(operator.eq, value, copy), 20)
            operation()
            times.append(best_time(operation, repeats=7))

        steps = [later / earlier for earlier, later in zip(times, times[1:], strict=False)]
        assert all(3 < step < 30 for step in steps), (
            f"10x bit-width steps took {times} seconds, ratios {steps}"
        )

    @pytest.mark.timing
    def test_different_widths_compare_in_constant_time(self) -> None:
        narrow = random_bits(1_000)
        small, large = random_bits(1_000_000), random_bits(64_000_000)

        growth = ratio(batched(lambda: small < narrow), batched(lambda: large < narrow), 10)

        assert growth < 5, f"x{growth:.1f} for 64x the wider operand; linear would be 64"


class TestConstantTime:
    @pytest.mark.timing
    @pytest.mark.parametrize(
        "operation",
        [
            pytest.param(lambda x: x.bit_length(), id="bit_length"),
            pytest.param(int, id="int"),
            pytest.param(bool, id="bool"),
            pytest.param(abs, id="abs-of-non-negative"),
            pytest.param(sys.getsizeof, id="getsizeof"),
            pytest.param(int.__sizeof__, id="__sizeof__"),
        ],
    )
    def test_independent_of_the_bit_length(self, operation: Callable[[int], Any]) -> None:
        small, large = random_bits(1_000_000), random_bits(64_000_000)

        growth = ratio(batched(lambda: operation(small)), batched(lambda: operation(large)), 10)

        assert growth < 5, f"x{growth:.1f} for 64x the bits; linear would be 64"


class TestDecimalConversion:
    @pytest.mark.timing
    @pytest.mark.parametrize(
        "convert",
        [
            pytest.param(str, id="str"),
            pytest.param(repr, id="repr"),
            pytest.param(lambda value: f"{value}", id="format"),
            pytest.param(lambda value: format(value, "d"), id="format-d"),
            pytest.param(lambda value: format(value, "n"), id="format-n"),
        ],
    )
    def test_quadratic_under_the_fast_path_threshold(self, convert: Callable[[int], str]) -> None:
        small, large = int("9" * 250), int("9" * 4_000)

        growth = ratio(lambda: convert(small), lambda: convert(large))

        assert growth > 64, f"x{growth:.1f} for 16x the digits; linear 16, quadratic 256"

    @pytest.mark.timing
    def test_str_growth_above_the_threshold(self, uncapped_digits: None) -> None:
        small, large = int("9" * 20_000), int("9" * 80_000)

        growth = ratio(lambda: str(small), lambda: str(large), repeats=3)

        if sys.version_info >= (3, 12):
            assert 6 < growth < 13, f"x{growth:.1f}; divide-and-conquer predicts about 9"
        else:
            assert growth > 12, f"x{growth:.1f}; quadratic predicts about 16"

    def test_the_cap_covers_str_repr_and_format(self, default_cap: None) -> None:
        wide = int("9" * 4_000) * 10**1_000

        with pytest.raises(ValueError):
            str(wide)
        with pytest.raises(ValueError):
            repr(wide)
        with pytest.raises(ValueError):
            f"{wide}"
        assert len(hex(wide)) > 4_000

    def test_the_default_cap(self, default_cap: None) -> None:
        assert sys.int_info.default_max_str_digits == 4300
        assert len(str(int("9" * 4300))) == 4300


class TestIdentities:
    """Accessors that return x itself are O(1) whatever its width."""

    @pytest.mark.parametrize("value", [5, 1 << 100, -(1 << 100)], ids=["small", "wide", "negative"])
    def test_accessors_return_the_int_itself(self, value: int) -> None:
        assert int(value) is value
        assert value.real is value
        assert value.numerator is value
        assert value.conjugate() is value
        assert value.as_integer_ratio()[0] is value
        assert +value is value

    def test_constants(self) -> None:
        value = 1 << 100

        assert value.imag == 0
        assert value.denominator == 1
        assert value.as_integer_ratio() == (value, 1)

    def test_a_subclass_instance_is_copied_to_an_exact_int(self) -> None:
        class Tagged(int):
            pass

        tagged = Tagged(1 << 100)
        converted = int(tagged)

        assert converted is not tagged
        assert type(converted) is int
        assert converted == tagged

    def test_is_integer_arrived_in_312(self) -> None:
        if sys.version_info >= (3, 12):
            assert (1 << 100).is_integer() is True
        else:
            assert not hasattr(int, "is_integer")

    def test_bit_length_and_bit_count(self) -> None:
        value = (1 << 100) | 1

        assert value.bit_length() == 101
        assert value.bit_count() == 2

    def test_to_bytes_round_trips_and_overflows(self) -> None:
        value = random_bits(1_000)
        raw = value.to_bytes(125, "big")

        assert int.from_bytes(raw, "big") == value
        with pytest.raises(OverflowError):
            value.to_bytes(124, "big")

    @pytest.mark.timing
    @FRESH_PAGES_ON_WINDOWS
    def test_to_bytes_is_linear_in_the_requested_length(self) -> None:
        """Vary padding over two 10x steps; linear predicts 10x, quadratic 100x."""
        value = random_bits(1_000)
        sizes = (125_000, 1_250_000, 12_500_000)
        times = [
            best_time(batched(partial(value.to_bytes, size, "big"), loops=20), repeats=7)
            for size in sizes
        ]

        for small, large in zip(times, times[1:], strict=False):
            growth = large / small
            assert 3 < growth < 30, f"x{growth:.2f} for 10x the length: {sizes=}, {times=}"

    @pytest.mark.timing
    def test_from_bytes_is_linear_in_the_byte_count(self) -> None:
        sizes = (125_000, 1_250_000, 12_500_000)
        sources = [random_bits(size * 8).to_bytes(size, "big") for size in sizes]
        times = [
            best_time(batched(partial(int.from_bytes, source, "big"), loops=20), repeats=7)
            for source in sources
        ]

        for small, large in zip(times, times[1:], strict=False):
            growth = large / small
            assert 3 < growth < 30, f"x{growth:.2f} for 10x the bytes: {sizes=}, {times=}"


class TestSmallIntCache:
    """-5 to 256 are shared, and from 3.15 the range runs to 1024."""

    TOP = 1024 if sys.version_info >= (3, 15) else 256

    def test_minus_five_to_the_top_are_shared(self) -> None:
        for text in ("-5", "0", "100", "256", str(self.TOP)):
            assert int(text) is int(text), text

    def test_the_neighbours_outside_the_range_are_not(self) -> None:
        for text in ("-6", str(self.TOP + 1), "2000"):
            assert int(text) is not int(text), text


class TestPublicNamesAreDocumented:
    """The Instance Methods and Numeric Attributes tables against dir(int)."""

    VERSION_GATED = {"is_integer": (3, 12)}

    @staticmethod
    def documented_names() -> set[str]:
        text = TYPE_PAGE.read_text(encoding="utf-8")
        start = text.index("## Instance Methods")
        end = text.index("## Common Operations")
        return set(re.findall(r"^\| `(\w+)", text[start:end], re.MULTILINE))

    def test_the_extractor_sees_the_tables(self) -> None:
        assert {"bit_length", "real"} <= self.documented_names()

    def test_every_public_name_has_a_row(self) -> None:
        public = {name for name in dir(int) if not name.startswith("_")}

        missing = public - self.documented_names()

        assert not missing, f"public names without a row: {sorted(missing)}"

    def test_every_row_names_something_that_exists(self) -> None:
        public = {name for name in dir(int) if not name.startswith("_")}

        invented = self.documented_names() - public
        for name in invented:
            assert name in self.VERSION_GATED, f"no such attribute: {name}"
            assert sys.version_info < self.VERSION_GATED[name], f"{name} should exist here"
            assert re.search(rf"`{name}\(\)`.*3\.12\+", TYPE_PAGE.read_text(encoding="utf-8"))


class TestIntFunction:
    """docs/builtins/int_func.md."""

    def test_documented_values(self) -> None:
        assert int() == 0  # noqa: UP018 - the call is the subject under test
        assert int(42) == 42  # noqa: UP018 - the call is the subject under test
        assert int(3.14) == 3
        assert int(3.99) == 3
        assert int(-2.5) == -2
        assert int(True) == 1
        assert int(False) == 0
        assert int("42") == 42
        assert int("-123") == -123
        assert int("+42") == 42
        assert int("  42  ") == 42
        assert int("\t10\n") == 10
        assert int("101", 2) == 5
        assert int("ff", 16) == 255
        assert int("77", 8) == 63
        assert int("1A2B", 16) == 6699
        assert int("11010110", 2) == 214
        assert int("Z", 36) == 35

    @pytest.mark.parametrize("text", ["", "- 42", "forty-two"])
    def test_rejected_literals(self, text: str) -> None:
        with pytest.raises(ValueError):
            int(text)

    @pytest.mark.parametrize("base", [1, 37])
    def test_rejected_bases(self, base: int) -> None:
        with pytest.raises(ValueError):
            int("10", base)

    def test_a_float_conversion_is_bounded(self) -> None:
        assert int(1e300).bit_length() == 997
        assert int(sys.float_info.max).bit_length() == 1024
        with pytest.raises(OverflowError):
            int(float("inf"))

    @pytest.mark.timing
    @pytest.mark.parametrize("base", [2, 16])
    def test_power_of_two_bases_parse_linearly(self, base: int) -> None:
        digit = "1" if base == 2 else "f"
        small, large = digit * 100_000, digit * 400_000

        growth = ratio(lambda: int(small, base), lambda: int(large, base))

        assert growth < 7, f"base {base}: x{growth:.1f} for 4x the characters"

    @pytest.mark.timing
    @pytest.mark.parametrize("base", [3, 36])
    def test_other_bases_parse_quadratically(self, base: int, uncapped_digits: None) -> None:
        digit = "2" if base == 3 else "z"
        small, large = digit * 5_000, digit * 20_000

        growth = ratio(lambda: int(small, base), lambda: int(large, base))

        assert growth > 10, f"base {base}: x{growth:.1f} for 4x the characters; linear would be 4"

    @pytest.mark.timing
    def test_base_10_is_quadratic_under_the_fast_path_threshold(self) -> None:
        small, large = "9" * 1_000, "9" * 4_000

        growth = ratio(lambda: int(small), lambda: int(large))

        assert growth > 10, f"x{growth:.1f} for 4x the digits; linear would be 4"

    @pytest.mark.timing
    def test_base_10_growth_above_the_threshold(self, uncapped_digits: None) -> None:
        small, large = "9" * 20_000, "9" * 80_000

        growth = ratio(lambda: int(small), lambda: int(large), repeats=3)

        if sys.version_info >= (3, 12):
            assert 6 < growth < 13, f"x{growth:.1f}; divide-and-conquer predicts about 9"
        else:
            assert growth > 12, f"x{growth:.1f}; quadratic predicts about 16"

    def test_the_cap_applies_only_to_non_power_of_two_bases(self, default_cap: None) -> None:
        over = sys.int_info.default_max_str_digits + 1

        with pytest.raises(ValueError):
            int("9" * over)
        with pytest.raises(ValueError):
            int("2" * over, 3)
        assert int("f" * over, 16).bit_length() == 4 * over
        assert int("1" * over, 2).bit_length() == over

    def test_base_zero_takes_the_prefixed_bases_cost_and_cap(self, default_cap: None) -> None:
        over = sys.int_info.default_max_str_digits + 1

        assert int("0x" + "f" * over, 0).bit_length() == 4 * over
        assert int("0b" + "1" * over, 0).bit_length() == over
        assert int("0o" + "7" * over, 0).bit_length() == 3 * over
        with pytest.raises(ValueError):
            int("9" * over, 0)
        assert int("0x1f", 0) == 31
        assert int("17", 0) == 17

    def test_dunder_int_is_called_once(self) -> None:
        calls = 0

        class Celsius:
            def __int__(self) -> int:
                nonlocal calls
                calls += 1
                return 21

        assert int(Celsius()) == 21
        assert calls == 1

    def test_dunder_index_is_used(self) -> None:
        class Handle:
            def __index__(self) -> int:
                return 3

        assert int(Handle()) == 3

    def test_the_trunc_fallback_is_gone_in_314(self) -> None:
        class Rounded:
            def __trunc__(self) -> int:
                return 8

        if sys.version_info >= (3, 14):
            with pytest.raises(TypeError):
                int(Rounded())
        else:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", DeprecationWarning)
                assert int(Rounded()) == 8


BINARY = [
    pytest.param(operator.add, "__add__", "__radd__", id="+"),
    pytest.param(operator.sub, "__sub__", "__rsub__", id="-"),
    pytest.param(operator.mul, "__mul__", "__rmul__", id="*"),
    pytest.param(operator.truediv, "__truediv__", "__rtruediv__", id="/"),
    pytest.param(operator.floordiv, "__floordiv__", "__rfloordiv__", id="//"),
    pytest.param(operator.mod, "__mod__", "__rmod__", id="%"),
    pytest.param(divmod, "__divmod__", "__rdivmod__", id="divmod"),
    pytest.param(operator.pow, "__pow__", "__rpow__", id="**"),
    pytest.param(operator.and_, "__and__", "__rand__", id="&"),
    pytest.param(operator.or_, "__or__", "__ror__", id="|"),
    pytest.param(operator.xor, "__xor__", "__rxor__", id="^"),
    pytest.param(operator.lshift, "__lshift__", "__rlshift__", id="<<"),
    pytest.param(operator.rshift, "__rshift__", "__rrshift__", id=">>"),
]
DIVISIONS = [param for param in BINARY if param.id in {"/", "//", "%", "divmod"}]
SHIFTS = [param for param in BINARY if param.id in {"<<", ">>"}]


class TestOperatorDunders:
    """The paragraph above the tables and the rows that name a binary dunder:
    each forward dunder gives its operator's result for an int or bool `y`,
    the reflected one gives it with `y` on the left, and both return
    NotImplemented for any other type, which lets the other operand's type
    try the operation."""

    def test_the_groups_hold_the_intended_operators(self) -> None:
        divisions = [param.values[0] for param in DIVISIONS]
        shifts = [param.values[0] for param in SHIFTS]
        assert divisions == [operator.truediv, operator.floordiv, operator.mod, divmod]
        assert shifts == [operator.lshift, operator.rshift]

    @pytest.mark.parametrize(("op", "forward", "reflected"), BINARY)
    def test_both_dunders_give_the_operator_s_result(
        self, op: Callable[[Any, Any], Any], forward: str, reflected: str
    ) -> None:
        x = 2_000
        for y in (3, True, 7_000):
            assert getattr(int, forward)(x, y) == op(x, y)
            assert getattr(int, reflected)(x, y) == op(y, x)

    def test_a_reflected_shift_uses_the_receiver_as_the_count(self) -> None:
        assert int.__rrshift__(3, 40) == 40 >> 3 == 5
        assert int.__rlshift__(3, 5) == 5 << 3 == 40

    @pytest.mark.parametrize(("op", "forward", "reflected"), BINARY)
    def test_any_other_operand_is_not_implemented(
        self, op: Callable[[Any, Any], Any], forward: str, reflected: str
    ) -> None:
        for other in (1.5, 2j, Fraction(1, 2), Decimal(2), "2"):
            assert getattr(int, forward)(2_000, other) is NotImplemented
            assert getattr(int, reflected)(2_000, other) is NotImplemented

    @pytest.mark.parametrize(
        ("op", "dunder"),
        [
            (operator.eq, "__eq__"),
            (operator.ne, "__ne__"),
            (operator.lt, "__lt__"),
            (operator.le, "__le__"),
            (operator.gt, "__gt__"),
            (operator.ge, "__ge__"),
        ],
    )
    def test_comparison_dunders(self, op: Callable[[Any, Any], bool], dunder: str) -> None:
        wide = random_bits(1_000)
        for x, y in ((2_000, 3_000), (3_000, 3_000), (wide, wide + 0), (wide, 2_000), (1, True)):
            assert getattr(int, dunder)(x, y) is op(x, y)
        for other in (2_000.0, 2_000j, Fraction(2_000), Decimal(2_000), "2000"):
            assert getattr(int, dunder)(2_000, other) is NotImplemented

    def test_the_other_type_computes_a_mixed_operation(self) -> None:
        assert 2 + 1.5 == float.__radd__(1.5, 2) == 3.5
        assert type(2 + Fraction(1, 2)) is Fraction
        assert 2 + Fraction(1, 2) == Fraction(5, 2)

    @pytest.mark.parametrize(("op", "forward", "reflected"), DIVISIONS)
    def test_a_zero_divisor_raises(
        self, op: Callable[[Any, Any], Any], forward: str, reflected: str
    ) -> None:
        for zero in (0, False):
            with pytest.raises(ZeroDivisionError):
                op(2_000, zero)
            with pytest.raises(ZeroDivisionError):
                getattr(int, forward)(2_000, zero)
            # The reflected dunder's receiver is the right operand, here the divisor.
            with pytest.raises(ZeroDivisionError):
                getattr(int, reflected)(zero, 2_000)

    def test_a_true_quotient_beyond_the_float_range_overflows(self) -> None:
        with pytest.raises(OverflowError, match="too large for a float"):
            _ = (10**400) / 1
        with pytest.raises(OverflowError, match="too large for a float"):
            int.__truediv__(10**400, 1)
        assert (10**400) / (10**399) == 10.0

    def test_the_true_quotient_overflows_only_once_it_rounds_past_the_float_range(
        self,
    ) -> None:
        threshold = 2**1024 - 2**970
        assert (threshold - 1) / 1 == sys.float_info.max
        with pytest.raises(OverflowError, match="too large for a float"):
            _ = threshold / 1

    @pytest.mark.parametrize(("op", "forward", "reflected"), SHIFTS)
    def test_a_negative_shift_raises(
        self, op: Callable[[Any, Any], Any], forward: str, reflected: str
    ) -> None:
        with pytest.raises(ValueError, match="negative shift count"):
            op(2_000, -1)
        with pytest.raises(ValueError, match="negative shift count"):
            getattr(int, forward)(2_000, -1)
        with pytest.raises(ValueError, match="negative shift count"):
            getattr(int, reflected)(-1, 2_000)

    def test_pow_dunder_takes_the_modulus(self) -> None:
        pow_dunder: Callable[..., int] = int.__pow__
        assert pow_dunder(2_000, 3_001, 9_999) == pow(2_000, 3_001, 9_999)
        assert pow_dunder(2_000, 3, None) == 2_000**3

    def test_unary_dunders(self) -> None:
        x = random_bits(1_000)
        assert int.__pos__(x) is x
        assert int.__neg__(x) == -x
        assert int.__abs__(-x) == x
        assert int.__invert__(x) == ~x == -(x + 1)
        assert int.__bool__(0) is False and int.__bool__(-x) is True


class Tagged(int):
    """An int subclass that inherits every int method."""


class TestConversionDunders:
    """Rows `hash(x)`, `str(x)`, `format(x, spec)`, `int(x)` and the integer
    conversions, `round(x, ndigits)` and `float(x)`."""

    def test_hash_and_repr(self, default_cap: None) -> None:
        for x in (2_000, -2_000, random_bits(1_000), -1):
            assert int.__hash__(x) == hash(x)
            assert int.__repr__(x) == repr(x) == str(x)

    INTEGER_CONVERSIONS: tuple[Callable[[int], int], ...] = (
        int,
        operator.index,
        math.trunc,
        math.floor,
        math.ceil,
        round,
        int.__int__,
        int.__index__,
        int.__trunc__,
        int.__floor__,
        int.__ceil__,
        int.__round__,
    )

    @pytest.mark.parametrize("value", [2_000, 1 << 100, -(1 << 100)], ids=["small", "wide", "neg"])
    def test_integer_conversions_return_the_int_itself(self, value: int) -> None:
        for convert in self.INTEGER_CONVERSIONS:
            assert convert(value) is value, convert

    def test_a_subclass_instance_gets_a_plain_int_copy(self) -> None:
        tagged = Tagged(1 << 100)
        for convert in (*self.INTEGER_CONVERSIONS, int.__pos__, operator.pos):
            converted = convert(tagged)
            assert type(converted) is int and converted is not tagged and converted == tagged

    def test_round_with_a_non_negative_or_none_ndigits_returns_the_int_itself(self) -> None:
        x = random_bits(1_000)
        round_dunder: Callable[..., int] = int.__round__
        for ndigits in (None, 0, 2, 10**6):
            assert round(x, ndigits) is x
        for ndigits in (0, 2, 10**6):
            assert round_dunder(x, ndigits) is x

    def test_the_round_dunder_accepts_none_from_3_14(self) -> None:
        x = random_bits(1_000)
        round_dunder: Callable[..., int] = int.__round__
        if sys.version_info >= (3, 14):
            assert round_dunder(x, None) is x
        else:
            with pytest.raises(TypeError, match="cannot be interpreted as an integer"):
                round_dunder(x, None)

    def test_a_negative_ndigits_rounds_to_a_power_of_ten_ties_to_even(self) -> None:
        assert round(1_234_567, -3) == int.__round__(1_234_567, -3) == 1_235_000
        assert round(1_500, -3) == 2_000
        assert round(2_500, -3) == 2_000
        assert round(-1_500, -3) == -2_000
        assert round(3_500, -3) == 4_000
        assert round(2_000, -16_000) == 0
        assert type(round(True, -1)) is int

    @pytest.mark.timing
    def test_a_negative_ndigits_costs_the_power_even_for_a_small_int(self) -> None:
        """16x `-ndigits`: linear in b predicts x16, and building
        10 ** -ndigits by squaring x80 under Karatsuba to x256 schoolbook."""
        small = batched(lambda: round(2_000, -1_000), 20)
        large = batched(lambda: round(2_000, -16_000), 20)
        small()
        large()

        growth = ratio(small, large, repeats=7)

        assert growth > 40, f"x{growth:.1f} for 16x -ndigits; linear would be 16"

    def test_float_rounds_ties_to_even_and_overflows(self) -> None:
        assert int.__float__(2**53 + 1) == float(2**53 + 1) == 2.0**53
        assert int.__float__(2**53 + 3) == float(2**53 + 3) == 2.0**53 + 4
        assert int.__float__(2_000) == 2_000.0
        threshold = 2**1024 - 2**970
        for convert in (float, int.__float__):
            assert convert(threshold - 1) == sys.float_info.max
            for value in (threshold, 10**400):
                with pytest.raises(OverflowError, match="too large to convert to float"):
                    convert(value)

    @staticmethod
    def _reject(value: int) -> None:
        try:
            float(value)
        except OverflowError:
            return
        raise AssertionError("an int beyond the float range was converted")

    @pytest.mark.timing
    def test_rejecting_a_power_of_two_reads_it_in_full(self) -> None:
        small, large = 1 << 100_000, 1 << 10_000_000

        growth = ratio(lambda: self._reject(small), lambda: self._reject(large), repeats=7)

        assert 20 < growth < 1_000, f"x{growth:.1f} for 100x the bits; linear predicts 100"

    @pytest.mark.timing
    def test_rejecting_random_bits_stops_at_the_top(self) -> None:
        small, large = random_bits(1_000_000), random_bits(64_000_000)

        growth = ratio(
            batched(lambda: self._reject(small)), batched(lambda: self._reject(large)), 10
        )

        assert growth < 5, f"x{growth:.1f} for 64x the bits; linear would be 64"


class TestFormatDunder:
    """Row `format(x, spec)`: decimal types convert as `str(x)` does, under its
    cap; power-of-two bases are uncapped; the float types go through
    `float(x)`. The growth of `d` and `n` is timed in TestDecimalConversion,
    of `x` and `_b` in TestBitwise."""

    def test_decimal_types_match_str(self, default_cap: None) -> None:
        x = random_bits(10_000)
        assert locale.setlocale(locale.LC_NUMERIC) == "C"
        for spec in ("", "d", "n"):
            assert int.__format__(x, spec) == format(x, spec) == str(x)
        assert format(12_345_678, ",") == "12,345,678"

    def test_decimal_types_are_capped(self, default_cap: None) -> None:
        wide = int("9" * 4_000) * 10**1_000
        for spec in ("", "d", "n", ",", "_", ">10d"):
            with pytest.raises(ValueError, match="Exceeds the limit"):
                format(wide, spec)

    def test_power_of_two_bases_are_uncapped(self, default_cap: None) -> None:
        wide = int("9" * 4_000) * 10**1_000
        for spec in ("b", "o", "x", "X", "_x", "#x"):
            assert int.__format__(wide, spec) == format(wide, spec)
        assert len(format(wide, "x")) == len(hex(wide)) - 2

    @pytest.mark.parametrize("spec", ["e", "E", "f", "F", "g", "G", "%", ".0f"])
    def test_float_types_convert_to_a_float_first(self, spec: str) -> None:
        tie = 2**53 + 1
        assert int.__format__(tie, spec) == format(float(tie), spec)
        with pytest.raises(OverflowError, match="too large to convert to float"):
            format(10**400, spec)

    @pytest.mark.parametrize("presentation", ["g", "G"])
    def test_g_allocates_for_the_precision_even_when_it_prints_less(
        self, presentation: str
    ) -> None:
        wide, narrow = f".1000000{presentation}", f".10{presentation}"
        assert format(1, wide) == format(1, narrow) == "1"
        assert peak_bytes(lambda: format(1, wide)) > 500_000
        assert peak_bytes(lambda: format(1, narrow)) < 10_000

    def test_padding_counts_in_the_result(self) -> None:
        assert len(format(2_000, ">100000")) == 100_000
        assert len(format(2_000, "0100000x")) == 100_000


class CountingNewArgs(int):
    """An int subclass that counts the calls pickle makes to `__getnewargs__`."""

    calls = 0

    def __getnewargs__(self) -> tuple[int]:
        CountingNewArgs.calls += 1
        return int.__getnewargs__(self)


class TestObjectProtocol:
    """Rows `sys.getsizeof(x)`, `int.__getnewargs__()` and attribute lookup.
    The constant cost of `__sizeof__` is timed in TestConstantTime."""

    def test_sizeof_grows_linearly_with_the_bits(self) -> None:
        small, large = random_bits(1_000_000), random_bits(4_000_000)

        assert int.__sizeof__(small) == sys.getsizeof(small)
        assert 3.9 < sys.getsizeof(large) / sys.getsizeof(small) < 4.1

    def test_getnewargs_copies_even_an_exact_int(self) -> None:
        x = random_bits(1_000_000)
        (copy,) = x.__getnewargs__()
        assert copy == x and copy is not x and type(copy) is int
        (tagged,) = Tagged(x).__getnewargs__()
        assert type(tagged) is int and tagged == x

    def test_getnewargs_shares_a_cached_small_int(self) -> None:
        small = int("5")
        assert small.__getnewargs__()[0] is small

    def test_getnewargs_allocates_the_copy(self) -> None:
        small, large = random_bits(1_000_000), random_bits(4_000_000)

        growth = peak_bytes(large.__getnewargs__) / peak_bytes(small.__getnewargs__)

        assert 3 < growth < 5, f"x{growth:.1f} bytes at peak for 4x the bits"

    def test_pickling_a_subclass_calls_getnewargs_from_protocol_2(self) -> None:
        for protocol in range(pickle.HIGHEST_PROTOCOL + 1):
            CountingNewArgs.calls = 0
            data = pickle.dumps(CountingNewArgs(1 << 100), protocol)
            assert CountingNewArgs.calls == (1 if protocol >= 2 else 0), protocol
            restored = pickle.loads(data)
            assert type(restored) is CountingNewArgs and restored == 1 << 100

    def test_attribute_lookup(self) -> None:
        x = random_bits(1_000)
        assert int.__getattribute__(x, "real") is x
        assert int.__getattribute__(x, "denominator") == 1

    def test_getattribute_is_int_s_own_on_3_11_only(self) -> None:
        assert ("__getattribute__" in vars(int)) == (sys.version_info < (3, 12))


DUNDERS = sorted(audit.audited_dunders(int))


@pytest.mark.parametrize("dunder", DUNDERS)
def test_the_page_covers_each_dunder_only_through_its_own_mention(dunder: str) -> None:
    assert "builtins.int" in audit.DUNDER_MODULES
    name = f"builtins.int.{dunder}"
    text = TYPE_PAGE.read_text(encoding="utf-8")
    removed = text.replace(f"`int.{dunder}(", "`removed(")

    assert removed != text, f"int.{dunder}() is not on the page"
    assert audit.documents_name(text, "builtins", name, dedicated=True)
    assert not audit.documents_name(removed, "builtins", name, dedicated=True)
    # Another class's dunder does not stand in for it.
    assert not audit.documents_name(f"`float.{dunder}()`", "builtins", name, dedicated=True)


def _blocks(page: pathlib.Path) -> list[tuple[int, str]]:
    """Every fenced python block on the page, with its 1-based line number."""
    lines = page.read_text(encoding="utf-8").splitlines()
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


def _run(source: str, cwd: pathlib.Path) -> subprocess.CompletedProcess[str]:
    script = cwd / "_block.py"
    script.write_text(source, encoding="utf-8")
    return subprocess.run(
        [sys.executable, script.name],
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=120,
        stdin=subprocess.DEVNULL,
        check=False,
    )


class TestDocumentedExamples:
    """Every python block on both pages runs, under the interpreter running
    the tests, in its own process with stdin closed."""

    EXPECTED = {TYPE_PAGE: 8, FUNCTION_PAGE: 22}

    @pytest.mark.parametrize("page", [TYPE_PAGE, FUNCTION_PAGE], ids=["int", "int_func"])
    def test_the_page_has_the_expected_blocks(self, page: pathlib.Path) -> None:
        blocks = _blocks(page)

        assert len(blocks) == self.EXPECTED[page], (
            f"expected {self.EXPECTED[page]} python blocks, found {len(blocks)}"
        )

    @pytest.mark.parametrize("page", [TYPE_PAGE, FUNCTION_PAGE], ids=["int", "int_func"])
    def test_every_block_runs(self, page: pathlib.Path, tmp_path: pathlib.Path) -> None:
        failures: list[str] = []

        for line, source in _blocks(page):
            result = _run(source, tmp_path)
            if result.returncode != 0:
                failures.append(f"{page.name}:{line} raised: {result.stderr.strip()}")

        assert not failures, "\n".join(failures)

    def test_the_runner_catches_a_broken_block(self, tmp_path: pathlib.Path) -> None:
        """A runner that cannot fail proves nothing about the blocks it ran."""
        original = _blocks(TYPE_PAGE)[0][1]
        broken = original.replace("a + b", "a + undefined_b", 1)
        assert broken != original, "the mutation did not rewrite the expression"

        result = _run(broken, tmp_path)

        assert result.returncode != 0
        assert "NameError" in result.stderr
