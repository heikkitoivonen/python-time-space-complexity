# Integer Type Complexity

The `int` type represents arbitrary precision integers. Python 3 has a single integer type that can represent numbers of any size.

CPython stores an int as a sequence of 30-bit digits, so costs below are given in the operands' bit lengths: n is the bit length of `x` and m the bit length of `y`. A value whose magnitude is below 2^30 is a single digit, and every operation on two such values is O(1). Space bounds cover the result and temporaries, not the operands. An operation that "returns `x` itself" does so for an exact int; an instance of a subclass that inherits the operation gets a copy, O(n). A format spec and an attribute name are taken to be a few characters.

Each binary arithmetic and bitwise dunder has a reflected form, priced by the same row with the operands' roles swapped: `x.__radd__(y)` computes `y + x`, and `x.__rfloordiv__(y)` divides by x. The binary dunders accept an int, `bool` included, as `y`, and return `NotImplemented` for anything else, which leaves the operation to the other operand's type: `2 + 1.5` is computed by `float.__radd__`, and `2 + Fraction(1, 2)` by `Fraction`.

## Arithmetic Operations

| Operation | Time | Space | Notes |
|-----------|------|-------|-------|
| `x + y`, `int.__add__(y)`, `int.__radd__(y)` | O(max(n, m)) | O(max(n, m)) | One pass with carry |
| `x - y`, `int.__sub__(y)`, `int.__rsub__(y)` | O(max(n, m)) | O(max(n, m)) | Same as addition |
| `x * y`, `int.__mul__(y)`, `int.__rmul__(y)` | O(n * m) | O(n + m) | Schoolbook. Karatsuba once both operands exceed 70 digits (2,100 bits), or 140 for `x * x`: O(n^1.58) for equal widths, and O(n * m^0.58) for n > m, where the wider operand is multiplied in m-bit slices |
| `x // y`, `x % y`, `divmod(x, y)`, `int.__floordiv__(y)`, `int.__mod__(y)`, `int.__divmod__(y)`, `int.__rfloordiv__(y)`, `int.__rmod__(y)`, `int.__rdivmod__(y)` | O(q * m) | O(n + m) | Schoolbook, q = max(n - m, 0) + 1 quotient bits: O(n) for a one-digit divisor, O(m) for equal widths, O(1) when 0 <= x < y and x has fewer digits or a smaller top digit, O(m) when the top digits match (a negative x below y still allocates an m-bit remainder). 3.12+: O(n^1.58) divide-and-conquer once the divisor exceeds 300 digits and the quotient 150. A zero `y` raises `ZeroDivisionError` |
| `x / y`, `int.__truediv__(y)`, `int.__rtruediv__(y)` | O(n + m) | O(n) | True division rounds to a float, so only the leading 55 bits of the quotient are computed; O(1) when both operands fit in a float exactly. A zero `y` raises `ZeroDivisionError`, and a quotient that rounds beyond the float range `OverflowError` |
| `x ** y`, `int.__pow__(y)`, `int.__rpow__(y)` | O(r²) | Θ(r) | For abs(x) >= 2 and y > 0, with r = result bits, about n * y. Bases 0, 1 and -1 cost O(m), a negative y converts both operands to floats and returns a float, O(1) for most ints and O(n + m) at worst; see [pow()](pow.md) for the three-argument form, `pow(x, y, mod)` or `x.__pow__(y, mod)` |
| `abs(x)`, `int.__abs__()` | O(n) | O(n) | Copies a negative operand with the sign flipped; returns `x` itself when it is non-negative |
| `-x`, `int.__neg__()` | O(n) | O(n) | Copies the digits with the sign flipped; O(1) for a one-digit value |
| `+x`, `int.__pos__()` | O(1) | O(1) | Returns `x` itself |

## Bit Operations

s is the shift count.

| Operation | Time | Space | Notes |
|-----------|------|-------|-------|
| `x & y`, `int.__and__(y)`, `int.__rand__(y)` | O(min(n, m)) | O(min(n, m)) | For non-negative operands; a negative operand is complemented first, O(max(n, m)) |
| `x \| y`, `int.__or__(y)`, `int.__ror__(y)` | O(max(n, m)) | O(max(n, m)) | |
| `x ^ y`, `int.__xor__(y)`, `int.__rxor__(y)` | O(max(n, m)) | O(max(n, m)) | |
| `~x`, `int.__invert__()` | O(n) | O(n) | Computes `-(x + 1)` |
| `x << s`, `int.__lshift__(s)`, `int.__rlshift__(y)` | O(n + s) | O(n + s) | The result is n + s bits wide. A negative s raises `ValueError` |
| `x >> s`, `int.__rshift__(s)`, `int.__rrshift__(y)` | O(n - s) | O(n - s) | For a non-negative x the result is n - s bits wide, O(1) once s >= n; a negative x costs O(n). A negative s raises `ValueError` |
| `bin(x)`, `hex(x)`, `oct(x)` | O(n) | O(n) | A power-of-two base maps bits straight to characters; `format(x, 'x')` and `f"{x:b}"` take the same path |

## Comparison Operations

| Operation | Time | Space | Notes |
|-----------|------|-------|-------|
| `x == y`, `x != y`, `int.__eq__(y)`, `int.__ne__(y)` | O(n) | O(1) | O(1) when the bit lengths differ; otherwise digit by digit from the top |
| `x < y`, `x <= y`, `x > y`, `x >= y`, `int.__lt__(y)`, `int.__le__(y)`, `int.__gt__(y)`, `int.__ge__(y)` | O(n) | O(1) | The digit count decides first, then the digits |

## Special Methods

| Operation | Time | Space | Notes |
|-----------|------|-------|-------|
| `hash(x)`, `int.__hash__()` | O(n) | O(1) | O(1) for a one-digit value |
| `str(x)`, `repr(x)`, `f"{x}"`, `int.__repr__()` | O(n²) | O(n) | Each 30-bit digit is folded into a growing base-10⁹ array. 3.12+: O(n^1.58) divide-and-conquer above 1,000 digits (30,000 bits). Raises `ValueError` beyond `sys.get_int_max_str_digits()`, 4,300 decimal digits by default |
| `format(x, spec)`, `f"{x:{spec}}"`, `int.__format__(spec)` | O(n² + w) for a decimal type; O(n + w) otherwise | O(w + p) | w = characters in the result, padding included, and p = the precision in `spec`; `g` and `G` can allocate for p digits even when they print fewer. `d`, `n` and no type convert as `str(x)` does, at its cost and under its digit cap; `b`, `o`, `x` and `X` are linear and uncapped. `e`, `E`, `f`, `F`, `g`, `G` and `%` convert x to a float first, as `float(x)` does |
| `int(x)`, `operator.index(x)`, `math.trunc(x)`, `math.floor(x)`, `math.ceil(x)`, `round(x)`, `int.__int__()`, `int.__index__()`, `int.__trunc__()`, `int.__floor__()`, `int.__ceil__()`, `int.__round__()` | O(1) | O(1) | Return `x` itself |
| `round(x, ndigits)`, `int.__round__(ndigits)` | O(1) for `ndigits >= 0`; O(b² + q * b) for a negative one | O(1); O(n + b) | Returns `x` itself for `ndigits >= 0` or `None`; the dunder called directly takes `None` from 3.14 and raises `TypeError` before. A negative one rounds to the nearest multiple of `10 ** -ndigits`, ties to even, and builds that power first: b is its bit length, about 3.32 * -ndigits, and q = max(n - b, 0) + 1. A large `-ndigits` costs O(b²) even for a small x |
| `float(x)`, `int.__float__()` | O(1); O(n) at worst | O(1) | Rounds to the nearest float, ties to even, and raises `OverflowError` when the rounded value is beyond the float range. Reads the top bits and scans the lower ones until one is nonzero, so an int such as `2**k` is read in full, even when it is then rejected |
| `bool(x)`, `int.__bool__()` | O(1) | O(1) | |
| `sys.getsizeof(x)`, `int.__sizeof__()` | O(1) | O(1) | The reported size grows linearly with n |
| `int.__getnewargs__()` | O(n) | O(n) | `(x,)` with x copied unless it is a cached small int, so O(n) even for an exact int. The default pickling of an int subclass calls it at protocol 2 or later |
| `x.name`, `int.__getattribute__(name)` | O(1) | O(1) | |

## Instance Methods

| Method | Time | Space | Notes |
|--------|------|-------|-------|
| `bit_length()` | O(1) | O(1) | Digit count plus the width of the top digit |
| `bit_count()` | O(n) | O(1) | Population count over every digit; Python 3.10+ |
| `to_bytes(length, byteorder)` | O(length) | O(length) | `OverflowError` when x does not fit in `length` bytes |
| `from_bytes(bytes, byteorder)` | O(len(bytes)) | O(len(bytes)) | Class method |
| `as_integer_ratio()` | O(1) | O(1) | Returns `(x, 1)` with `x` itself as the numerator |
| `is_integer()` | O(1) | O(1) | Always `True`; Python 3.12+ |
| `conjugate()` | O(1) | O(1) | Returns `x` itself |

## Numeric Attributes

| Attribute | Time | Notes |
|-----------|------|-------|
| `real` | O(1) | Returns `x` itself |
| `imag` | O(1) | Always `0` |
| `numerator` | O(1) | Returns `x` itself; for the Rational interface |
| `denominator` | O(1) | Always `1`; for the Rational interface |

## Common Operations

### Basic Arithmetic

```python
# Addition - one pass over the wider operand, O(max(n, m))
a = 10**1000
b = 10**1000
result = a + b

# Multiplication - O(n * m) schoolbook below 2,100 bits per operand,
# O(n^1.58) Karatsuba above it
x = 10**500
y = 10**500
result = x * y  # 1,661 bits each: schoolbook

# Exponentiation - O(r²) in the result width, not O(log y)
base = 2
exp = 1000
result = base ** exp  # O(log exp) multiplications, each on a wider value
```

### Division and Modulo

```python
# Schoolbook division - O((n - m) * m): quotient bits times divisor bits
dividend = 10**1000
divisor = 10**500
quotient, remainder = divmod(dividend, divisor)

# Modulo - same algorithm, same cost
remainder = dividend % divisor

# A one-digit divisor is a single pass - O(n)
remainder = dividend % 7
```

### Bit Operations

```python
# Shifts - the result's width is the cost
x = 1 << 1000  # O(1000)
y = x >> 500   # O(500): the bits that survive

# Bitwise operations on non-negative operands
a = (1 << 100) - 1
b = (1 << 50) - 1
result = a & b  # O(50) - min of bit lengths
result = a | b  # O(100) - max of bit lengths
```

### Base Conversions

```python
# Decimal - O(n²): each 30-bit digit is folded into a growing base-10⁹ array
x = 10**1000
s = str(x)  # 1,001 characters, quadratic in the bit length

# Hexadecimal and binary - O(n): 4 bits or 1 bit per character, no carries
hex_str = hex(x)
bin_str = bin(x)
```

### Decimal Conversion Limit

```python
import sys

# str() and int() in base 10 are quadratic, so CPython caps them
x = 10**5000
try:
    str(x)  # 5,001 digits exceeds sys.get_int_max_str_digits()
except ValueError:
    pass

# Power-of-two bases are linear and uncapped
hex_str = hex(x)
parsed = int("f" * 10000, 16)

# Raise or remove the cap when the size is trusted, and put it back
limit = sys.get_int_max_str_digits()
sys.set_int_max_str_digits(0)
try:
    assert len(str(x)) == 5001
finally:
    sys.set_int_max_str_digits(limit)
```

### Rounding and Conversion

```python
import math

x = 10**30 + 7

# O(1) - an exact int is its own int(), floor, ceil and round
assert int(x) is x and math.floor(x) is x and math.ceil(x) is x
assert round(x) is x and round(x, 2) is x

# A negative ndigits builds 10 ** -ndigits, then divides by it; ties go to even
assert round(1_500, -3) == 2_000
assert round(2_500, -3) == 2_000
assert round(x, -30) == 10**30

# float() and the float format types round to the nearest float
assert float(2**53 + 1) == 2**53
assert format(2**53 + 1, ".0f") == "9007199254740992"
assert format(2**53 + 1, "d") == "9007199254740993"

# int's methods return NotImplemented for a float, so float's reflected one runs
assert (2).__add__(1.5) is NotImplemented
assert 2 + 1.5 == float.__radd__(1.5, 2) == 3.5
```

## Performance Characteristics

### Small Integers (CPython optimization)

```python
# Python preallocates the integers -5 to 256 (to 1024 from 3.15) and
# returns the shared object
a = int("100")
b = int("100")
print(a is b)  # True - same object

# Every other parse allocates a new object
x = int("2000")
y = int("2000")
print(x is y)  # False - different objects

# Two equal literals in one function are one constant, folded by the
# compiler, so `2000 is 2000` would say True for a different reason
```

### Arithmetic Complexity by Implementation

```python
# One-digit integers, below 2**30 in magnitude - O(1)
small = 1000 + 2000

# Wide integers - linear in the bit length
large = (10**10000) + (10**10000)

# Multiplication grows faster than the operands
product = (10**5000) * (10**5000)  # 16,610 bits each: Karatsuba, O(n^1.58)
```

## Implementation Details

### CPython

Uses variable-length representation for arbitrary precision:

- 30-bit digits
- The integers -5 to 256 are preallocated and shared; from 3.15 the range runs to 1024
- Karatsuba multiplication once both operands exceed 70 digits, or 140 when squaring
- Schoolbook division, with a divide-and-conquer fallback for huge operands from 3.12
- Decimal string conversion is quadratic and capped, power-of-two bases are linear and uncapped

### PyPy

Similar performance characteristics with JIT compilation helping with:

- Repeated operations
- Type stability

## Version Notes

- **Python 3.x**: All integers are arbitrary precision
- **Python 2.x**: Had `int` and `long` types (unified in 3.x)
- **Python 3.10**: `bit_count()` added
- **Python 3.11** (backported to 3.10.7): decimal string conversion is capped; `sys.set_int_max_str_digits()` adjusts the limit
- **Python 3.12**: `is_integer()` added; decimal conversion in both directions and huge divisions switch to O(n^1.58) divide-and-conquer algorithms above the thresholds in the tables
- **Python 3.15**: the preallocated small integers run from -5 to 1024, up from 256

## Related Types

- **[Float](float.md)** - Fixed precision floating point
- **[Bool](bool.md)** - Boolean (subclass of int)
- **[Complex](complex_func.md)** - Complex numbers
- **[Decimal](../stdlib/decimal.md)** - Arbitrary precision decimal

## Further Reading

- [CPython Internals: int](https://zpoint.github.io/CPython-Internals/BasicObject/long/long.html){ target="_blank" rel="noopener" }:material-open-in-new: -
  Deep dive into CPython's int implementation
