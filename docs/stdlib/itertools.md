# Itertools Module Complexity

The `itertools` module provides efficient looping tools for creating iterators and combinations.

`n` is the items taken from the input iterable, across all of them for `chain()`, and `k` is the
number of input iterables, counted once per `repeat` for `product()`. `r` is the length of one
result of `combinations()`, `combinations_with_replacement()` or `permutations()`, and `nᵢ` is the
items in the i-th input of `product()`. Calling a predicate, key or other function, its arguments
included, adding two items, comparing two keys and testing an item for truth are each treated as
O(1).

## Iterator Functions

### Creating Iterators

| Function | Time | Space | Notes |
|----------|------|-------|-------|
| `count(start, step)`, `count.__next__()` | O(1) per item | O(1) | Infinite counter |
| `cycle(iterable)`, `cycle.__next__()` | O(1) per item | O(n) | Stores copy of iterable, one item at a time as the first pass hands them out |
| `repeat(obj, times)`, `repeat.__next__()` | O(1) per item | O(1) | Repeat same item |
| `operator.length_hint(repeat(obj, times))`, `repeat.__length_hint__()` | O(1) | O(1) | The repetitions left; for an endless `repeat(obj)` the method raises `TypeError`, so `length_hint()` returns its default |
| `repr(it)` of a `count` or `repeat`, `count.__repr__()`, `repeat.__repr__()` | O(t) | O(t) | t = the characters in the text, with the repr of each object in it taken as linear in what it contributes; shows the next number or the repetitions left, and takes no item |
| `accumulate(iter, func)`, `accumulate.__next__()` | O(n) total | O(1) | Running totals/reductions |

### Filtering Iterators

| Function | Time | Space | Notes |
|----------|------|-------|-------|
| `filterfalse(pred, iter)`, `filterfalse.__next__()` | O(n) total | O(1) | Opposite filter; one `next()` reads on until an item is kept, so it can cost O(n) |
| `compress(iter, sel)`, `compress.__next__()` | O(n) total | O(1) | Mask-based filter; one `next()` reads on until a selector is true, so it can cost O(n) |
| `dropwhile(pred, iter)`, `dropwhile.__next__()` | O(n) total | O(1) | Drop while true; the first `next()` reads the whole dropped prefix, and the predicate is not called again once an item is kept |
| `takewhile(pred, iter)`, `takewhile.__next__()` | O(n) total | O(1) | Take while true; the item that ends it has been taken from the input and is lost |
| `islice(iter, start, stop, step)`, `islice.__next__()` | O(n) total | O(1) | Slice iterator; the first `next()` reads and discards everything before `start`, and each later one up to `step` items |

### Combining Iterators

| Function | Time | Space | Notes |
|----------|------|-------|-------|
| `chain(iter1, iter2, ...)`, `chain.__next__()` | O(k + n) total | O(k) | Combine iterators; one `next()` passes over every empty input in its way |
| `chain.from_iterable(iterable)` | O(k + n) total | O(1) | Chain nested iterables, taking each one only when it is reached |
| `chain[int]`, `chain.__class_getitem__()` | O(1) | O(1) | A `types.GenericAlias` for type annotations |
| `zip_longest(iter1, iter2, ...)`, `zip_longest.__next__()` | O(k + k×n) total | O(k) | Zip with fill value; n = the items in the longest input, since each result has k slots however many inputs have run out |
| `starmap(func, iter)`, `starmap.__next__()` | O(n) total | O(1) | Apply func(*args) for each args tuple |
| `tee(iterable, n)` | O(n) init | O(g + n) | Here n is the iterators returned, sharing one buffer, so the copies do not multiply it. g = how far the leading iterator has run ahead of the trailing one, not how much has been consumed: iterators advanced in lockstep hold almost nothing |
| `next(it)` on an iterator from `tee()`, `tee.__next__()` | O(1) | O(1) | The leading iterator takes an item from the input and buffers it; the others read the buffer |
| `copy.copy(it)` of an iterator from `tee()`, `tee.__copy__()` | O(1) | O(1) | One more iterator at the same position, sharing the buffer |
| `batched(iterable, n)`, `batched.__next__()` | O(n + b) total | O(b) per batch | Python 3.12+; groups into tuples of b items, where b is the argument `n`. Each batch starts as b slots, even when fewer items are left |
| `pairwise(iterable)`, `pairwise.__next__()` | O(n) total | O(1) | Successive overlapping pairs (Python 3.10+) |

### Grouping & Windowing

| Function | Time | Space | Notes |
|----------|------|-------|-------|
| `groupby(iterable, key)`, `groupby.__next__()` | O(n) total | O(1) | Group consecutive; one `next()` reads and discards whatever is left of the current group, so it can cost O(n) |
| `next(group)` on a group from `groupby()`, `group.__next__()` | O(1) | O(1) | Reads the input it shares with the `groupby`, so a group is empty once the `groupby` has moved on |
| `combinations(iterable, r)`, `combinations.__next__()` | O(n + r + r×C(n,r)) total | O(n + r) init + O(r) per item | All r-combinations. Setup lands before the first result, so a small result set is not a cheap call. O(r) per result is the upper bound, tight when the results are kept, as `list()` does; a result dropped before the next is taken can cost less |
| `combinations_with_replacement(iter, r)`, `combinations_with_replacement.__next__()` | O(n + r + r×C(n+r-1,r)) total | O(n + r) init + O(r) per item | Combinations allowing repeats; same up-front setup as `combinations()` |
| `permutations(iterable, r)`, `permutations.__next__()` | O(n + r + r×P(n,r)) total | O(n + r) init + O(r) per item | All permutations; a single `next()` can cost O(n×r), which the total already covers |
| `product(iter1, iter2, ...)`, `product.__next__()` | O(k + Σnᵢ + k×n₁×n₂×...×nₖ) total | O(k + Σnᵢ) init + O(k) per item | Cartesian product; every input is stored before the first result, so one empty pool empties the result set without making the call free. Inputs that `repeat` uses again are stored once |
| `sys.getsizeof(it)`, `combinations.__sizeof__()`, `combinations_with_replacement.__sizeof__()`, `permutations.__sizeof__()`, `product.__sizeof__()` | O(1) | O(1) | Counts the indices the iterator keeps, not the stored input |

### Every Iterator

`tee` and `group` stand for the iterators that `tee()` and `groupby()` hand out.

| Operation | Time | Space | Notes |
|-----------|------|-------|-------|
| `iter(it)`, `accumulate.__iter__()`, `batched.__iter__()`, `chain.__iter__()`, `combinations.__iter__()`, `combinations_with_replacement.__iter__()`, `compress.__iter__()`, `count.__iter__()`, `cycle.__iter__()`, `dropwhile.__iter__()`, `filterfalse.__iter__()`, `groupby.__iter__()`, `islice.__iter__()`, `pairwise.__iter__()`, `permutations.__iter__()`, `product.__iter__()`, `repeat.__iter__()`, `starmap.__iter__()`, `takewhile.__iter__()`, `zip_longest.__iter__()`, `tee.__iter__()`, `group.__iter__()` | O(1) | O(1) | Returns the iterator itself, so a second loop resumes where the first stopped |
| `it.name`, `accumulate.__getattribute__(name)`, `batched.__getattribute__(name)`, `chain.__getattribute__(name)`, `combinations.__getattribute__(name)`, `combinations_with_replacement.__getattribute__(name)`, `compress.__getattribute__(name)`, `count.__getattribute__(name)`, `cycle.__getattribute__(name)`, `dropwhile.__getattribute__(name)`, `filterfalse.__getattribute__(name)`, `groupby.__getattribute__(name)`, `islice.__getattribute__(name)`, `pairwise.__getattribute__(name)`, `permutations.__getattribute__(name)`, `product.__getattribute__(name)`, `repeat.__getattribute__(name)`, `starmap.__getattribute__(name)`, `takewhile.__getattribute__(name)`, `zip_longest.__getattribute__(name)`, `group.__getattribute__(name)` | O(1) | O(1) | |

### Copying and Pickling

`copy.copy()` of an iterator from `tee()` is O(1) on every version. Any other copying or
pickling is supported through Python 3.13, with a `DeprecationWarning` on 3.12 and 3.13, and raises
`TypeError` from Python 3.14, which removed the methods below. For `batched()` and `pairwise()`
iterators it raises on every version.

| Operation | Time | Space | Notes |
|-----------|------|-------|-------|
| `copy.copy(it)`, `accumulate.__reduce__()`, `chain.__reduce__()`, `compress.__reduce__()`, `count.__reduce__()`, `cycle.__reduce__()`, `dropwhile.__reduce__()`, `filterfalse.__reduce__()`, `groupby.__reduce__()`, `islice.__reduce__()`, `repeat.__reduce__()`, `starmap.__reduce__()`, `takewhile.__reduce__()`, `tee.__reduce__()`, `group.__reduce__()`, `accumulate.__setstate__(state)`, `chain.__setstate__(state)`, `cycle.__setstate__(state)`, `dropwhile.__setstate__(state)`, `groupby.__setstate__(state)`, `islice.__setstate__(state)`, `takewhile.__setstate__(state)`, `tee.__setstate__(state)` | O(1) | O(1) | The copy shares the original's source and stored items, so advancing one of them moves the input of both for as long as they are reading that source; copies of a `count`, a `repeat` or a `tee` iterator are independent |
| `copy.copy(it)`, `zip_longest.__reduce__()` | O(k) | O(k) | The copy shares the original's sources |
| `zip_longest.__setstate__(state)` | O(1) | O(1) | Sets the fill value |
| `copy.copy(it)`, `product.__reduce__()`, `product.__setstate__(state)` | O(k) | O(k) | Independent of the original; the stored inputs are not copied |
| `copy.copy(it)`, `combinations.__reduce__()`, `combinations_with_replacement.__reduce__()`, `combinations.__setstate__(state)`, `combinations_with_replacement.__setstate__(state)` | O(r) | O(r) | Independent of the original; the stored input is not copied |
| `copy.copy(it)`, `permutations.__reduce__()`, `permutations.__setstate__(state)` | O(n + r) | O(n + r) | Independent of the original; the stored input is not copied |
| `pickle.dumps(it)` | O(s) | O(s) | s = the state reached: the sources, where a list counts in full however far it has been read, and any stored items, such as those `cycle` has saved or a `tee` buffer still holds. A generator the iterator still reads from raises `TypeError` |

## Memory Characteristics

All itertools functions are lazy iterators, but some cache input data (e.g., `cycle`, `tee`, `product`).

```python
import itertools


def pred(value):
    return value % 2 == 0


numbers = range(10)
iter1, iter2 = iter("ab"), iter("cd")

# All of these are O(1) memory (lazy): none of them reads its input until you
# ask for an item, and none keeps more than the item it is handing back
c = itertools.count()                     # Infinite counter
f = itertools.filterfalse(pred, numbers)  # Filtered iterator
z = itertools.chain(iter1, iter2)         # Chained iterators
```

## Common Use Cases

### Infinite Sequences

```python
from itertools import count, cycle, repeat

# Infinite counter: O(1) memory
counter = count(0, 1)
next(counter)  # 0
next(counter)  # 1

# Repeat cycle: O(n) memory for n items
colors = cycle(['red', 'green', 'blue'])
next(colors)  # 'red'
next(colors)  # 'green'

# Repeat same item: O(1) memory
ones = repeat(1)
next(ones)  # 1
next(ones)  # 1
```

### Filtering & Selecting

```python
from itertools import filterfalse, takewhile, dropwhile

data = [1, 2, 3, 4, 5, 6, 7, 8, 9]

# Keep items while condition true - O(n)
result = takewhile(lambda x: x < 5, data)
list(result)  # [1, 2, 3, 4]

# Drop items while condition true - O(n)
result = dropwhile(lambda x: x < 5, data)
list(result)  # [5, 6, 7, 8, 9]

# Opposite of filter - O(n). filterfalse keeps what the predicate rejects,
# so an "is even" predicate leaves the odd numbers
odd = filterfalse(lambda x: x % 2 == 0, data)
list(odd)  # [1, 3, 5, 7, 9]
```

### Combinations & Permutations

```python
from itertools import combinations, permutations, product

# Combinations: O(C(n,r)) = O(n!/(r!(n-r)!))
combs = combinations('ABC', 2)
list(combs)  # [('A', 'B'), ('A', 'C'), ('B', 'C')]

# Permutations: O(P(n,r)) = O(n!/(n-r)!)
perms = permutations('ABC', 2)
list(perms)  # [('A', 'B'), ('A', 'C'), ('B', 'A'), ...]

# Product (cartesian): O(n*m*...)
prod = product('AB', '12')
list(prod)  # [('A','1'), ('A','2'), ('B','1'), ('B','2')]
```

### Grouping

```python
from itertools import groupby

# Group consecutive equal items - O(n)
data = [1, 1, 2, 2, 2, 3, 1, 1]
for key, group in groupby(data):
    print(key, list(group))
# 1 [1, 1]
# 2 [2, 2, 2]
# 3 [3]
# 1 [1, 1]

# With key function
data = ['apple', 'apricot', 'banana', 'blueberry']
for key, group in groupby(data, key=lambda x: x[0]):
    print(key, list(group))
# a ['apple', 'apricot']
# b ['banana', 'blueberry']
```

## Performance Tips

### Use itertools for Large Data

```python
from itertools import product


def process(x, y):
    pass


# Bad: materializes all 100,000 pairs at once - O(n*m) memory
pairs = [(x, y) for x in range(1000) for y in range(100)]

# Better: the 100,000 pairs are yielded one at a time and never all held.
# Not O(1) though - product() copies each input to a tuple before yielding
# anything, so this holds the 1,100 input values throughout: O(n + m)
pairs = product(range(1000), range(100))
for x, y in pairs:
    process(x, y)
```

### Chain Multiple Iterators

```python
from itertools import chain


def process(item):
    pass


def source():
    return iter(range(1000))


# Bad: convert to lists then concatenate - O(n+m) memory
result = list(source()) + list(source()) + list(source())

# Good: chain lazily - O(1) memory, and it never builds the joined list
result = chain(source(), source(), source())
for item in result:
    process(item)
```

### Window Operations

```python
from itertools import islice

# Sliding window: n - w + 1 windows, O(w) memory, and O(n*w) time rather
# than O(n). Each window is a fresh w-tuple, so the windows alone are n*w
# items no matter how they are built: widening w from 2 to 256 at a fixed n
# costs about ten times as much, where O(n) would cost the same. Rebuilding
# with a deque instead of w[1:] + (item,) does not help, because the tuple()
# per window costs the same. Only yielding one reused deque, valid until the
# next iteration, is flat in w
def window(iterable, size):
    it = iter(iterable)
    w = tuple(islice(it, size))
    yield w
    for item in it:
        w = w[1:] + (item,)
        yield w

for w in window(range(10), 3):
    print(w)  # (0,1,2), (1,2,3), (2,3,4), ...
```

## Version Notes

- **Python 2.6+**: Most functions available
- **Python 3.x**: All modern functions available
- **Python 3.10+**: `pairwise()` added
- **Python 3.12+**: `batched()` added
- **Python 3.14+**: Copying and pickling removed, except `copy.copy()` of an iterator from `tee()`

## Related Documentation

- [Collections Module](collections.md) - For data structures
- [Heapq Module](heapq.md) - For priority queues
- [Functools Module](functools.md) - For higher-order functions
