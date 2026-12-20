"""Tests for docs/builtins/complex_func.md.

complex() is complex.__new__ in Objects/complexobject.c. A single exact
complex argument is returned as the same object; a str goes to
complex_subtype_from_string, which calls _PyUnicode_TransformDecimalAndSpaceToASCII
(the same object back for an ASCII string, an O(n) copy otherwise) and
_Py_string_to_number_with_underscores (a copy only when the string contains
an underscore). A number is converted with PyNumber_Float / PyFloat_AsDouble;
an int goes through PyLong_AsDouble, which raises OverflowError past
DBL_MAX_EXP bits. Its sticky-bit loop scans the low digits until the first
nonzero one, so rejecting a power of two is O(d) in the int's digits while a
typical large int stops after a few. From v3.14.2: complex.from_number(), a
DeprecationWarning for a complex `real` or `imag` argument, and TypeError for
a string passed as `real=` (v3.11.14 to v3.13.11 accept it).

Measurement scope:

* identity: complex(c) is c for an exact complex;
* time, string: a thousandfold step in length, 2,002 to 2,000,002 characters,
  measured x950 (3.11.17) and x1,119 (3.14). The test accepts x100 to x30,000:
  a constant-time claim predicts x1 and a quadratic one x1,000,000;
* space, string: tracemalloc's peak parsing a 200,002-character ASCII string
  is under 1 KiB; a 200,001-character string of Arabic-Indic digits peaks above
  its length, as does an ASCII one with underscores;
* int: 2**1000 converts; 10**400 and a 10,000,000-bit int raise OverflowError.
  Peak space for rejecting the 10,000,000-bit int is under 1 KiB. Rejecting
  2**10_000_000 costs between x20 and x1,000 the time of 2**100_000 (linear
  in the int predicts x100, constant x1; measured about x90), as the only
  argument, as `imag`, as what `__index__` returns, and through
  complex.from_number() on 3.14+;
* the protocol order: an object with `__complex__` and `__float__` has only
  `__complex__` called, once; one with only `__index__` has it called once;
* the version-gated 3.14 behaviour, and that a literal compiles to a constant
  while complex(3, 4) compiles to a call;
* arithmetic: every operator's dunder and reflected dunder agree with the
  operator for a complex, float and int operand and return NotImplemented for
  a str; `__rsub__`, `__rtruediv__` and `__rpow__` put the other operand
  first.
  An int operand of 10**400 raises OverflowError on either side of +, -, *, /
  and **, and rejecting 2**10_000_000 costs between x20 and x1,000 the time of
  2**100_000 on either side of + and ** (the conversion is the constructor's;
  measured about x75 to x80 on 3.15 and 3.11). `c ** k` for k = 2,000 and
  2,000,000,000 on the unit circle costs within x10 (measured about x2; one
  multiplication per unit predicts x1,000,000), as do the integral exponents
  2 and 100 (measured x1.2 to x1.7). pow() with a modulus raises ValueError;
* +c is c and -c is a new object for an exact complex; abs() returns a float
  and raises OverflowError for complex(1.5e308, 1.5e308);
* comparison: the four orderings raise TypeError for complex < complex,
  complex < float and int < complex, and each ordering dunder returns
  NotImplemented for a complex, float and int operand.
  `c == 10**400` is False without raising, and so is `__eq__()`, and `complex(1.0) == 2**10_000_000`
  costs within x5 of `== 2**100_000` (measured about x1; linear predicts x100);
* hash(3+0j) equals hash(3) and hash(3.0), hash(2.5+0j) equals hash(2.5),
  and 3+0j finds the int key 3 in a dict;
  __complex__() returns an exact complex itself and a new exact complex for a
  subclass; __getnewargs__() is (real, imag), and a complex round-trips
  pickle at every protocol; repr(), str() and format(c, '')
  agree, and the repr of the widest finite parts is under 60 characters;
* format(): a width of 10,000,000 against 100,000 costs between x20 and
  x1,000 (measured about x65 to x90 on 3.15 and 3.11); a width of 1,000,000
  traces a peak of at least the width; a precision of 1,000 gives over 2,000
  characters with `f`, and `.1000000g` prints "3+4j", as `.10g` does,
  while tracing a peak of at least 1,000,000 bytes against under 1,000 for
  `.10g`, the p term of the space bound; 0j at `.1000000g` also traces under
  1,000, which is why the page says `g` can allocate for p digits;
* every audited dunder of complex is covered on the page by its own
  `complex.__x__(` mention, and removing that mention uncovers it, except
  __complex__, which the constructor's protocol row also names bare;
* every stated example value, and every fenced block runs in a subprocess.

Not settled here:

* The O(1) rows for two numbers, a float, conjugate(), real/imag, the
  operators with complex or float operands, hash(), bool(), repr(),
  __complex__(), __getnewargs__(), attribute lookup and the cmath examples are
  not timed: their inputs are two doubles, with no size to vary.
* The O(d) rejection is timed for + and ** only; -, * and / share their
  conversion (real_to_double in Objects/complexobject.c from 3.14, to_complex
  before) and are checked for the OverflowError alone. The format() timing
  varies the width only; a large precision is not timed.
* Not priced: the length of a format spec and of an attribute name. A spec
  such as "." + "0" * 10**6 + "2f" is parsed in time proportional to its
  length, and a fresh, uninterned attribute name is hashed in full; ordinary
  specs and identifiers are a few characters.
* math's real-valued functions are checked through math.sqrt and math.sin;
  math.prod accepts complex numbers, so the page does not say every math
  function refuses them.
* Not varied: int subclasses and float subclasses as arguments, complex
  subclasses as the class or the argument (the identity shortcut is exact-type
  only).
* That most ints stop the scan after a few digits is measured for float() in
  tests/test_float_func_complexity.py; this file times the power-of-two worst
  case only.
"""

from __future__ import annotations

import cmath
import dis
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
from typing import Any

import pytest

from scripts import audit_documentation as audit

PAGE = pathlib.Path(__file__).parent.parent / "docs" / "builtins" / "complex_func.md"
EXPECTED_BLOCKS = 13


def best_time(func: Callable[[], Any], repeats: int = 5, loops: int = 3) -> float:
    """The fastest of several runs of `loops` calls, the least noisy estimate."""
    times: list[float] = []
    for _ in range(repeats):
        start = time.perf_counter()
        for _ in range(loops):
            func()
        times.append(time.perf_counter() - start)
    return min(times) / loops


def traced_peak(func: Callable[[], Any]) -> int:
    """Peak bytes tracemalloc sees while `func` runs, after one warm-up call."""
    func()
    tracemalloc.start()
    try:
        func()
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    return peak


def reject(value: int) -> None:
    """Call complex() on an int too large for a float, which must raise."""
    try:
        complex(value)
    except OverflowError:
        return
    raise AssertionError("complex() accepted an int too large for a float")


class TestFromNumbers:
    """Rows: complex(), from two numbers, from int/float - O(1)."""

    def test_values(self) -> None:
        assert complex() == 0j  # noqa: UP018 - the call is the subject
        assert complex(3, 4) == 3 + 4j
        assert complex(real=3, imag=4) == 3 + 4j
        assert complex(3) == 3 + 0j
        assert complex(3.14) == 3.14 + 0j

    def test_an_int_must_fit_in_a_float(self) -> None:
        assert complex(1 << 1000).real == float(1 << 1000)
        with pytest.raises(OverflowError, match="too large to convert to float"):
            complex(10**400)


class TestFromComplex:
    """Row: from complex - an exact complex is returned as the same object."""

    def test_identity(self) -> None:
        original = complex(3, 4)

        assert complex(original) is original


class Index:
    """An object whose `__index__` returns a stored int."""

    def __init__(self, value: int) -> None:
        self.value = value

    def __index__(self) -> int:
        return self.value


class TestHugeInt:
    """Rows: from int/float, from two numbers and the protocols - an int is
    converted in O(d) at worst, and one too large for a float raises
    OverflowError."""

    @pytest.mark.timing
    @pytest.mark.parametrize(
        "convert",
        [
            pytest.param(lambda v: complex(v), id="int"),
            pytest.param(lambda v: complex(0, v), id="imag"),
            pytest.param(lambda v: complex(Index(v)), id="__index__"),
            pytest.param(
                lambda v: complex.from_number(v),  # type: ignore[attr-defined]
                id="from_number",
                marks=pytest.mark.skipif(
                    sys.version_info < (3, 14),
                    reason="version: complex.from_number() is new in 3.14",
                ),
            ),
        ],
    )
    def test_rejecting_a_power_of_two_is_linear(self, convert: Callable[[int], Any]) -> None:
        def rejects(value: int) -> Callable[[], None]:
            def run() -> None:
                try:
                    convert(value)
                except OverflowError:
                    return
                raise AssertionError("complex() accepted an int too large for a float")

            return run

        small, large = 1 << 100_000, 1 << 10_000_000
        ratio = best_time(rejects(large)) / best_time(rejects(small))

        assert 20 < ratio < 1_000, f"100x the bits cost x{ratio:.1f}; linear predicts x100"

    @pytest.mark.serial
    def test_rejection_takes_constant_space(self) -> None:
        large = 1 << 10_000_000

        assert traced_peak(lambda: reject(large)) < 1024


class TestFromString:
    """Row: from string - O(n) time, O(n) space; no copy for an ASCII string
    without underscores."""

    @staticmethod
    def _text(digits: int, digit: str = "1") -> str:
        return digit * digits + "+" + "2" * digits + "j"

    def test_accepted_forms(self) -> None:
        assert complex("3+4j") == 3 + 4j
        assert complex("-1-2j") == -1 - 2j
        assert complex("5j") == 5j
        assert complex("10") == 10 + 0j
        assert complex(" (3+4j) ") == 3 + 4j
        assert complex("1_000+2j") == 1000 + 2j
        assert complex("٣+4j") == 3 + 4j

    @pytest.mark.parametrize("text", ["3 + 4j", "3+4j+5j"])
    def test_malformed(self, text: str) -> None:
        with pytest.raises(ValueError, match="malformed string"):
            complex(text)

    def test_a_string_cannot_take_an_imaginary_part(self) -> None:
        with pytest.raises(TypeError):
            complex("1", 2)  # type: ignore[call-overload]

    @pytest.mark.timing
    def test_parsing_is_linear(self) -> None:
        small = self._text(1_000)
        large = self._text(1_000_000)

        ratio = best_time(lambda: complex(large), loops=5) / best_time(
            lambda: complex(small), loops=2000
        )

        assert 100 < ratio < 30_000, f"x{ratio:.1f} for x1,000 in length"

    @pytest.mark.serial
    def test_ascii_is_parsed_in_place(self) -> None:
        text = self._text(100_000)

        assert traced_peak(lambda: complex(text)) < 1024

    @pytest.mark.serial
    @pytest.mark.parametrize(
        "text",
        ["١" * 200_000 + "j", "1_" * 100_000 + "1j"],
        ids=["non-ascii", "underscores"],
    )
    def test_copied_strings_take_linear_space(self, text: str) -> None:
        assert traced_peak(lambda: complex(text)) > len(text)


class TestProtocols:
    """Row: object with __complex__, __float__ or __index__ - method + O(1),
    __complex__ tried first."""

    def test_complex_is_tried_first(self) -> None:
        calls: list[str] = []

        class Both:
            def __complex__(self) -> complex:
                calls.append("complex")
                return 1 + 2j

            def __float__(self) -> float:
                calls.append("float")
                return 3.0

        assert complex(Both()) == 1 + 2j
        assert calls == ["complex"]

    def test_float_is_tried_before_index(self) -> None:
        calls: list[str] = []

        class Both:
            def __float__(self) -> float:
                calls.append("float")
                return 3.0

            def __index__(self) -> int:
                calls.append("index")
                return 7

        assert complex(Both()) == 3 + 0j
        assert calls == ["float"]

    def test_index_is_called_once(self) -> None:
        calls: list[int] = []

        class Index:
            def __index__(self) -> int:
                calls.append(1)
                return 7

        assert complex(Index()) == 7 + 0j  # type: ignore[call-overload]
        assert calls == [1]


class TestVersion314:
    """Version Notes: Python 3.14+."""

    def test_from_number(self) -> None:
        if sys.version_info < (3, 14):
            assert not hasattr(complex, "from_number")
            return
        original = 1 + 2j
        assert complex.from_number(original) is original  # type: ignore[attr-defined]
        assert complex.from_number(3.14) == 3.14 + 0j  # type: ignore[attr-defined]
        with pytest.raises(TypeError):
            complex.from_number("3+4j")  # type: ignore[attr-defined]

    @pytest.mark.parametrize("args", [(1, 2j), (1j, 2)])
    def test_complex_parts_are_deprecated(self, args: tuple[complex, complex]) -> None:
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            complex(*args)

        deprecated = any(issubclass(w.category, DeprecationWarning) for w in caught)
        assert deprecated == (sys.version_info >= (3, 14))

    def test_string_as_real_keyword(self) -> None:
        if sys.version_info >= (3, 14):
            with pytest.raises(TypeError):
                complex(real="1")  # type: ignore[call-overload]
        else:
            assert complex(real="1") == 1 + 0j  # type: ignore[call-overload]


class TestLiteral:
    """Literal vs complex(): a literal is a constant, complex(3, 4) is a call."""

    def test_a_literal_compiles_to_a_constant(self) -> None:
        literal = list(dis.get_instructions(compile("3 + 4j", "<s>", "eval")))
        call = [i.opname for i in dis.get_instructions(compile("complex(3, 4)", "<s>", "eval"))]

        assert any("CONST" in i.opname and i.argval == 3 + 4j for i in literal), literal
        assert not any(i.opname.startswith(("CALL", "BINARY")) for i in literal), literal
        assert any(name.startswith("CALL") for name in call), call


def rejects_with(operation: Callable[[int], Any], value: int) -> Callable[[], None]:
    """A call of `operation(value)` that must raise OverflowError."""

    def run() -> None:
        try:
            operation(value)
        except OverflowError:
            return
        raise AssertionError("an int too large for a float was accepted")

    return run


ARITHMETIC = [
    pytest.param(operator.add, "__add__", "__radd__", id="+"),
    pytest.param(operator.sub, "__sub__", "__rsub__", id="-"),
    pytest.param(operator.mul, "__mul__", "__rmul__", id="*"),
    pytest.param(operator.truediv, "__truediv__", "__rtruediv__", id="/"),
    pytest.param(operator.pow, "__pow__", "__rpow__", id="**"),
]


class TestArithmetic:
    """Rows: `c + other` to `c ** other` and their reflected dunders - O(1),
    O(d) at worst for an int operand, and an int too large for a float raises
    OverflowError; `c ** 10**9` is O(1) too; `pow(c, other, mod)` raises
    ValueError; `+c` is `c`; `abs(c)` is a float or raises."""

    @pytest.mark.parametrize(("op", "forward", "reflected"), ARITHMETIC)
    def test_both_dunders_give_the_operator_s_result(
        self, op: Callable[[Any, Any], Any], forward: str, reflected: str
    ) -> None:
        c = 3 + 4j
        for other in (1 - 2j, 2.5, 7):
            assert getattr(complex, forward)(c, other) == op(c, other)
            assert getattr(complex, reflected)(c, other) == op(other, c)
        assert getattr(complex, forward)(c, "x") is NotImplemented
        assert getattr(complex, reflected)(c, "x") is NotImplemented

    def test_the_reflected_dunders_put_the_other_operand_first(self) -> None:
        assert complex.__rsub__(3 + 4j, 10) == 7 - 4j
        assert complex.__rtruediv__(1 + 1j, 2) == 1 - 1j
        assert complex.__rpow__(2 + 0j, 3) == 9

    @pytest.mark.parametrize(("op", "forward", "reflected"), ARITHMETIC)
    def test_an_int_too_large_for_a_float_raises_on_either_side(
        self, op: Callable[[Any, Any], Any], forward: str, reflected: str
    ) -> None:
        c = 3 + 4j
        with pytest.raises(OverflowError, match="too large to convert to float"):
            op(c, 10**400)
        with pytest.raises(OverflowError, match="too large to convert to float"):
            op(10**400, c)

    @pytest.mark.timing
    @pytest.mark.parametrize(
        "operation",
        [
            pytest.param(lambda v: (1 + 1j) + v, id="c + int"),
            pytest.param(lambda v: v + (1 + 1j), id="int + c"),
            pytest.param(lambda v: (1 + 1j) ** v, id="c ** int"),
            pytest.param(lambda v: v ** (1 + 1j), id="int ** c"),
        ],
    )
    def test_rejecting_a_power_of_two_operand_is_linear(
        self, operation: Callable[[int], Any]
    ) -> None:
        small, large = 1 << 100_000, 1 << 10_000_000
        ratio = best_time(rejects_with(operation, large)) / best_time(
            rejects_with(operation, small)
        )

        assert 20 < ratio < 1_000, f"100x the bits cost x{ratio:.1f}; linear predicts x100"

    def test_pow_refuses_a_modulus(self) -> None:
        with pytest.raises(ValueError, match="complex modulo"):
            pow(1 + 1j, 2, 3)  # type: ignore[call-overload]

    @pytest.mark.timing
    @pytest.mark.parametrize(
        ("low", "high"),
        [(2_000, 2_000_000_000), (2, 100)],
        ids=["polar", "squaring"],
    )
    def test_a_larger_exponent_stays_within_a_constant_factor(self, low: int, high: int) -> None:
        c = complex(math.cos(1), math.sin(1))  # on the unit circle: no overflow

        ratio = best_time(lambda: c**high, loops=2_000) / best_time(lambda: c**low, loops=2_000)

        assert ratio < 10, f"x{high // low:,} the exponent cost x{ratio:.1f}"
        assert cmath.isclose(c**high, cmath.exp(1j * high), rel_tol=1e-6)

    def test_unary_operators(self) -> None:
        c = 3 + 4j

        assert +c is c
        assert complex.__pos__(c) is c
        assert -c == -3 - 4j and -c is not c
        assert complex.__neg__(c) == -c

    def test_abs_is_a_float_or_overflows(self) -> None:
        assert abs(3 + 4j) == 5.0 and type(abs(3 + 4j)) is float
        with pytest.raises(OverflowError, match="absolute value too large"):
            abs(complex(1.5e308, 1.5e308))


ORDERINGS = [
    pytest.param(operator.lt, "__lt__", id="<"),
    pytest.param(operator.le, "__le__", id="<="),
    pytest.param(operator.gt, "__gt__", id=">"),
    pytest.param(operator.ge, "__ge__", id=">="),
]


class TestComparison:
    """Rows: `c == other` | O(1), also for an int of any size, which does not
    raise; the ordering operators raise TypeError and their dunders return
    NotImplemented."""

    def test_equality(self) -> None:
        c = 3 + 0j

        assert c == 3 and c == 3.0 and c == 3 + 0j
        assert complex.__eq__(c, 3) is True and complex.__ne__(c, 4.0) is True
        assert complex.__eq__(c, "3") is NotImplemented
        assert (c == 10**400) is False and complex.__eq__(c, 10**400) is False
        assert c != 10**400
        assert complex(2.0**1000) == 2**1000
        assert (1 + 1j) != 2**1000

    @pytest.mark.timing
    @pytest.mark.parametrize("c", [complex(1.0), 1 + 1j], ids=["real", "imaginary"])
    def test_equality_with_a_huge_int_is_constant_time(self, c: complex) -> None:
        small, large = 1 << 100_000, 1 << 10_000_000

        ratio = best_time(lambda: c == large, loops=2_000) / best_time(
            lambda: c == small, loops=2_000
        )

        assert ratio < 5, f"100x the bits cost x{ratio:.1f}; constant predicts x1"

    @pytest.mark.parametrize(("op", "dunder"), ORDERINGS)
    def test_orderings_refuse(self, op: Callable[[Any, Any], Any], dunder: str) -> None:
        for left, right in ((1j, 2j), (1j, 2.0), (2, 1j)):
            with pytest.raises(TypeError, match="not supported"):
                op(left, right)
        for other in (2j, 2.0, 2):
            assert getattr(complex, dunder)(1j, other) is NotImplemented

    def test_sorting_by_abs(self) -> None:
        assert sorted([3 + 4j, 1j, -2 + 0j], key=abs) == [1j, -2 + 0j, 3 + 4j]


class TestHashingAndConversion:
    """Rows: equal numbers hash alike; `__complex__()` returns an exact
    complex itself; repr() is O(1); `format()` is O(w) time and O(w + p)
    space; `__getnewargs__()` is `(c.real, c.imag)`."""

    def test_equal_numbers_hash_alike(self) -> None:
        assert hash(3 + 0j) == hash(3) == hash(3.0)
        assert complex.__hash__(2.5 + 0j) == hash(2.5)
        keys: dict[complex, str] = {3: "three"}
        assert keys[3 + 0j] == "three"

    def test_bool(self) -> None:
        assert not 0j and not complex(-0.0, -0.0)
        assert bool(1j) and complex.__bool__(1 + 0j)

    def test_complex_returns_an_exact_complex_itself(self) -> None:
        class Sub(complex):
            pass

        c, sub = 3 + 4j, Sub(3, 4)

        assert c.__complex__() is c
        converted = sub.__complex__()
        assert type(converted) is complex and converted == sub and converted is not sub

    def test_getnewargs_and_pickling(self) -> None:
        c = 3 + 4j

        assert c.__getnewargs__() == (3.0, 4.0)  # type: ignore[attr-defined]
        for protocol in range(pickle.HIGHEST_PROTOCOL + 1):
            assert pickle.loads(pickle.dumps(c, protocol)) == c

    def test_repr_is_bounded(self) -> None:
        c = 3 + 4j
        assert repr(c) == str(c) == format(c, "") == complex.__repr__(c) == "(3+4j)"
        assert repr(4j) == "4j"
        extremes = [
            complex(-2.2250738585072014e-308, -1.7976931348623157e308),
            complex(-5e-324, -1.2345678901234567e-300),
            complex(-1.7976931348623157e308, -2.2250738585072014e-308),
        ]
        for value in extremes:
            assert len(repr(value)) < 60, repr(value)

    def test_format_values(self) -> None:
        c = 3 + 4j

        assert format(c, ".2f") == complex.__format__(c, ".2f") == "3.00+4.00j"
        assert len(format(c, ">1000")) == 1000
        assert len(format(c, ".1000f")) > 2000

    @pytest.mark.timing
    def test_format_scales_with_the_width(self) -> None:
        c = 3 + 4j

        ratio = best_time(lambda: format(c, ">10000000")) / best_time(
            lambda: format(c, ">100000"), loops=30
        )

        assert 20 < ratio < 1_000, f"100x the width cost x{ratio:.1f}; linear predicts x100"

    @pytest.mark.serial
    def test_format_allocates_its_result(self) -> None:
        width = 1_000_000

        assert traced_peak(lambda: format(3 + 4j, f">{width}")) >= width

    @pytest.mark.serial
    def test_a_g_precision_can_be_allocated_for_without_being_printed(self) -> None:
        spec = ".1000000g"

        assert format(3 + 4j, spec) == format(3 + 4j, ".10g") == "3+4j"
        assert traced_peak(lambda: format(3 + 4j, spec)) >= 1_000_000
        assert traced_peak(lambda: format(3 + 4j, ".10g")) < 1_000
        assert traced_peak(lambda: format(0j, spec)) < 1_000

    def test_attribute_lookup(self) -> None:
        c = 3 + 4j

        assert complex.__getattribute__(c, "real") == 3.0
        assert c.imag == 4.0


DUNDERS = sorted(audit.audited_dunders(complex))
# The constructor row names the __complex__ protocol bare, which on a dedicated page also
# counts; every other dunder rests on its own `complex.__x__(` mention alone.
NAMED_BARE = {"__complex__"}


@pytest.mark.parametrize("dunder", DUNDERS)
def test_the_page_covers_each_dunder_only_through_its_own_mention(dunder: str) -> None:
    assert "builtins.complex" in audit.DUNDER_MODULES
    name = f"builtins.complex.{dunder}"
    text = PAGE.read_text(encoding="utf-8")
    removed = text.replace(f"`complex.{dunder}(", "`removed(")

    assert removed != text, f"complex.{dunder}() is not on the page"
    assert audit.documents_name(text, "builtins", name, dedicated=True)
    still = audit.documents_name(removed, "builtins", name, dedicated=True)
    assert still == (dunder in NAMED_BARE)
    # Another class's dunder does not stand in for it.
    assert not audit.documents_name(f"`float.{dunder}()`", "builtins", name, dedicated=True)


class TestStatedExampleValues:
    """The values the page's comments and asserts give, checked rather than trusted."""

    def test_arithmetic(self) -> None:
        c1, c2 = complex(3, 4), complex(1, 2)
        assert c1 + c2 == 4 + 6j
        assert c1 * c2 == -5 + 10j
        assert c1 / c2 == 2.2 - 0.4j
        assert c1**2 == -7 + 24j
        assert abs(c1) == 5.0
        assert c1.conjugate() == 3 - 4j
        assert (c1 * c1.conjugate()).real == 25.0

    def test_math_rejects_complex(self) -> None:
        for function in (math.sqrt, math.sin):
            with pytest.raises(TypeError):
                function(1j)  # type: ignore[arg-type]
        assert cmath.sqrt(-1) == 1j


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


def _run(source: str, cwd: pathlib.Path) -> subprocess.CompletedProcess[str]:
    script = cwd / "_block.py"
    script.write_text(source, encoding="utf-8")
    return subprocess.run(
        [sys.executable, "-W", "error::DeprecationWarning", script.name],
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=120,
        stdin=subprocess.DEVNULL,
        check=False,
    )


class TestDocumentedExamples:
    """Every block runs, under the interpreter running the tests, with
    DeprecationWarning as an error."""

    def test_the_page_has_the_expected_blocks(self) -> None:
        blocks = _blocks()

        assert len(blocks) == EXPECTED_BLOCKS, (
            f"expected {EXPECTED_BLOCKS} python blocks, found {len(blocks)}"
        )

    def test_every_block_runs(self, tmp_path: pathlib.Path) -> None:
        failures: list[str] = []

        for line, source in _blocks():
            result = _run(source, tmp_path)
            if result.returncode != 0:
                failures.append(f"{PAGE.name}:{line} raised: {result.stderr.strip()}")

        assert not failures, "\n".join(failures)

    def test_the_runner_catches_a_broken_block(self, tmp_path: pathlib.Path) -> None:
        """A runner that cannot fail proves nothing about the blocks it ran."""
        block = next(source for _, source in _blocks() if "complex(10**400)" in source)
        broken = block.replace("except OverflowError", "except TypeError", 1)
        assert broken != block, "the mutation did not change the block"

        result = _run(broken, tmp_path)

        assert result.returncode != 0
        assert "OverflowError" in result.stderr
