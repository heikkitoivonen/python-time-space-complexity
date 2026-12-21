# zip() Function Complexity

The `zip()` function combines elements from multiple iterables into tuples.

## Complexity Analysis

k is the number of iterables and n the number of tuples the `zip` yields, which for independent
inputs is the length of the shortest. Each `iter()` or `next()` call on an input counts as one
step; what an input's own iterator does in that call is on top.

| Operation | Time | Space | Notes |
|-----------|------|-------|-------|
| `zip(*iterables, strict=False)` | O(k) | O(k) | Calls `iter()` on each iterable; takes no item |
| `iter()` on a `zip`, `zip.__iter__()` | O(1) | O(1) | Returns the `zip` itself |
| `next()` on a `zip`, `zip.__next__()` | O(k) | O(k) | Takes one item from each input in order; refills the one tuple the `zip` keeps instead of building a new one whenever the caller has let go of it |
| Iterating a `zip` to the end | O(n·k) | O(k) | Stops at the first input that runs out; the items already taken from the inputs before it in that step are not yielded |
| `list(zip(...))` | O(n·k) | O(n·k) | The list holds n tuples of k items |
| Iterating a `zip(..., strict=True)` to the end | O(n·k) | O(k) | For unequal lengths, raises `ValueError` naming the argument that is shorter or longer, taking at most one more item from each input to find out |
| Attribute lookup on a `zip`, `zip.__getattribute__(name)` | O(1) | O(1) | |
| `zip.__reduce__()` | O(1) | O(1) | Returns `(zip, iterators)`, where `iterators` is the zip's own tuple of its inputs' iterators, not a copy, plus a third item `True` for a strict `zip`; see [Copying and Pickling](#copying-and-pickling) |
| `zip.__setstate__(state)` | O(1) | O(1) | Sets the `strict` flag from the truth of `state`, which is how a copied or unpickled strict `zip` stays strict |

## Basic Usage

### Pairing Elements

```python
# O(1) - creates iterator
list1 = [1, 2, 3]
list2 = ['a', 'b', 'c']
zipped = zip(list1, list2)  # Iterator
assert iter(zipped) is zipped  # O(1) - a zip is its own iterator

# O(n) - consumed when needed
result = list(zipped)
# [(1, 'a'), (2, 'b'), (3, 'c')]

# Common pattern - iterate directly
for num, letter in zip(list1, list2):
    print(num, letter)  # O(n)
```

### Multiple Iterables

```python
# O(1) - creates iterator
list1 = [1, 2, 3]
list2 = ['a', 'b', 'c']
list3 = [10, 20, 30]
zipped = zip(list1, list2, list3)

# O(n*k) - consumed, k = number of iterables
result = list(zipped)
# [(1, 'a', 10), (2, 'b', 20), (3, 'c', 30)]
```

### Unequal Length Iterables

```python
# O(1) - creates iterator
list1 = [1, 2, 3, 4, 5]
list2 = ['a', 'b', 'c']
zipped = zip(list1, list2)

# O(n) - stops at shortest (3 items)
result = list(zipped)
# [(1, 'a'), (2, 'b'), (3, 'c')]
# Elements 4, 5 are ignored
```

Each step takes from the inputs in order, so when a later input runs out, the item already taken
from each input before it is lost. Put the input that may be shortest first if you need the
others afterwards.

```python
longer = iter([1, 2, 3])
assert list(zip(longer, [10, 20])) == [(1, 10), (2, 20)]
assert list(longer) == []  # 3 was taken in the last step and discarded

longer = iter([1, 2, 3])
assert list(zip([10, 20], longer)) == [(10, 1), (20, 2)]
assert list(longer) == [3]  # the shorter input ran out first
```

### Checking Lengths with strict=True

With `strict=True`, `zip()` raises `ValueError` instead of stopping quietly when the inputs' lengths
differ. It finds out as it goes, so the error comes after every tuple up to the shortest input's
end has been produced, and it takes at most one more item from each input.

```python
names = ["Alice", "Bob", "Charlie"]
ages = [30, 25]

assert list(zip(names, ages)) == [("Alice", 30), ("Bob", 25)]  # "Charlie" is dropped

try:
    list(zip(names, ages, strict=True))  # O(n·k)
except ValueError as exc:
    assert str(exc) == "zip() argument 2 is shorter than argument 1"
else:
    raise AssertionError("strict=True accepted unequal lengths")

try:
    list(zip(ages, names, strict=True))
except ValueError as exc:
    assert str(exc) == "zip() argument 2 is longer than argument 1"
else:
    raise AssertionError("strict=True accepted unequal lengths")
```

## Performance Patterns

### Lazy Evaluation

```python
# O(1) - creates iterator, doesn't process yet
iter1 = range(10**9)
iter2 = range(10**9, 2*10**9)
zipped = zip(iter1, iter2)  # Iterator only

# O(n) - only when you consume
for a, b in zipped:
    print(a, b)
    break  # O(1) - stops after first

# vs list comprehension
result = list(zip(iter1, iter2))  # O(10^9) - consumes all
```

### Processing in Parallel

```python
# O(n*k) - parallel processing of k sequences
names = ["Alice", "Bob", "Charlie"]
ages = [30, 25, 35]
cities = ["NYC", "LA", "Chicago"]

# O(n) - single pass through all sequences
for name, age, city in zip(names, ages, cities):
    print(f"{name} is {age} in {city}")
```

## Common Patterns

### Transposing

```python
# O(n*m) where n = rows, m = cols
matrix = [
    [1, 2, 3],
    [4, 5, 6],
    [7, 8, 9],
]

# O(n*m) - consumes all
transposed = list(zip(*matrix))
assert transposed == [(1, 4, 7), (2, 5, 8), (3, 6, 9)]

# The same values as lists instead of tuples:
transposed = [
    [matrix[i][j] for i in range(len(matrix))]
    for j in range(len(matrix[0]))
]
assert transposed == [[1, 4, 7], [2, 5, 8], [3, 6, 9]]
```

### Pairing with Indices

```python
# O(n) - zip with enumerate
items = ['a', 'b', 'c']
for index, item in enumerate(items):
    print(index, item)

# The same pairs, spelled longer
for i, item in zip(range(len(items)), items):
    print(i, item)

assert list(zip(range(len(items)), items)) == list(enumerate(items))
```

### Creating Dictionaries

```python
# O(n) - zip keys and values
keys = ['name', 'age', 'city']
values = ['Alice', 30, 'NYC']

# O(n) - creates dict from zipped pairs
data = dict(zip(keys, values))
# {'name': 'Alice', 'age': 30, 'city': 'NYC'}

# Equivalent to:
data = {k: v for k, v in zip(keys, values)}  # Same O(n)
```

## Advanced Usage

### Grouped Elements

```python
# O(n) - group elements
items = [1, 2, 3, 4, 5, 6]

# Group into pairs
grouped = list(zip(items[::2], items[1::2]))
# [(1, 2), (3, 4), (5, 6)]

# Without slicing: one iterator shared by both arguments
it = iter(items)
assert list(zip(it, it)) == grouped == [(1, 2), (3, 4), (5, 6)]
```

### Sliding Window

```python
# O(n) - create sliding window
items = [1, 2, 3, 4, 5]

# O(n) - window of size 2
windows = list(zip(items, items[1:]))
# [(1, 2), (2, 3), (3, 4), (4, 5)]

# Works because zip stops at shortest
```

### Unzipping

```python
# O(p) for p pairs - unzip using zip again
zipped = [(1, 'a'), (2, 'b'), (3, 'c')]

# O(p) - zip(*...) takes the p pairs as p inputs
list1, list2 = zip(*zipped)
# list1 = (1, 2, 3)
# list2 = ('a', 'b', 'c')

# Note: results are tuples, not lists
```

## Comparison with Alternatives

### zip vs Index Loop

```python
# Both O(n), different readability
list1 = [1, 2, 3]
list2 = ['a', 'b', 'c']

# ✅ zip - more Pythonic
for a, b in zip(list1, list2):
    print(a, b)

# ❌ Index loop - less readable
for i in range(len(list1)):
    print(list1[i], list2[i])

# ❌ Range with zip - redundant
for i, (a, b) in enumerate(zip(list1, list2)):
    print(i, a, b)
```

### zip vs Manual List

```python
# All O(n), different trade-offs
list1 = [1, 2, 3]
list2 = ['a', 'b', 'c']

# ✅ zip - memory efficient (iterator)
for a, b in zip(list1, list2):
    print(a, b)

# ❌ List - uses extra memory
result = list(zip(list1, list2))  # O(n) space

# ❌ Manual - verbose
result = [(a, b) for a, b in zip(list1, list2)]  # O(n) space
```

## Performance Considerations

### Iterator Efficiency

```python
iter1 = range(1000)
iter2 = range(1000, 2000)

def condition(a, b):
    return a + b > 1010

# ✅ Lazy - doesn't create intermediate lists
for a, b in zip(iter1, iter2):
    if condition(a, b):
        break  # Can exit early

# ❌ Eager - creates list first
all_pairs = list(zip(iter1, iter2))  # O(n) space
for a, b in all_pairs:
    if condition(a, b):
        break
```

### Large Datasets

```python
# ✅ Lazy evaluation - memory efficient
iter1 = range(10**9)
iter2 = range(10**9)
for a, b in zip(iter1, iter2):
    # Process one pair at a time
    pass

# ❌ Creating list - uses huge memory
all_pairs = list(zip(range(10**9), range(10**9)))  # Out of memory!
```

## Copying and Pickling

`zip.__reduce__()` takes no item and copies nothing: it returns the zip's own tuple of iterators,
so pickling or deep-copying a `zip` costs what pickling or copying each input's iterator costs.
`copy.copy()` copies none of them. It rebuilds the zip from the same iterators, one `iter()` call
each, so the copy is a second `zip` over them and each step goes to whichever of the two asks
first. A `zip` pickles only when every iterator does, so one over a generator does not. A strict
`zip` stays strict when copied or pickled.

```python
import copy
import pickle

left = iter([1, 2, 3, 4])
right = iter([10, 20, 30, 40])
pairs = zip(left, right)

cls, iterators = pairs.__reduce__()  # O(1) - the zip's own tuple
assert cls is zip
assert iterators[0] is left and iterators[1] is right  # not copies
assert pairs.__reduce__()[1] is iterators

shallow = copy.copy(pairs)  # O(k) - shares both iterators
assert next(pairs) == (1, 10)
assert next(shallow) == (2, 20)  # the copy resumes where pairs stopped
assert next(pairs) == (3, 30)

restored = pickle.loads(pickle.dumps(pairs))  # pickles both list iterators, and their lists
assert list(restored) == [(4, 40)]
assert list(pairs) == [(4, 40)]  # the original is not advanced

try:
    pickle.dumps(zip((x for x in [1, 2]), [3, 4]))
except TypeError as exc:
    assert "generator" in str(exc)
else:
    raise AssertionError("a zip over a generator pickled")

checked = zip([1, 2, 3], [4, 5], strict=True)
try:
    list(pickle.loads(pickle.dumps(checked)))
except ValueError as exc:
    assert "shorter" in str(exc)  # the unpickled zip is strict too
else:
    raise AssertionError("the unpickled zip was not strict")
```

## Edge Cases

### Empty Iterables

```python
# O(1) - creates empty iterator
result = list(zip([], []))
# []

# One empty - zip stops
result = list(zip([1, 2], []))
# []
```

### Single Iterable

```python
# O(n) - creates tuples of single elements
result = list(zip([1, 2, 3]))
# [(1,), (2,), (3,)]
```

### Unequal Lengths

```python
# O(n) - stops at shortest
result = list(zip([1, 2, 3, 4, 5], ['a', 'b', 'c']))
# [(1, 'a'), (2, 'b'), (3, 'c')]

# Use zip_longest for padding
from itertools import zip_longest
result = list(zip_longest([1, 2, 3, 4, 5], ['a', 'b', 'c'], fillvalue=None))
# [(1, 'a'), (2, 'b'), (3, 'c'), (4, None), (5, None)]
```

## Best Practices

✅ **Do**:

- Use `zip()` to combine multiple iterables
- Use `zip()` for iterating in parallel
- Use `enumerate()` instead of `zip(range(len(...)), ...)`
- Use `zip_longest()` when lengths differ and you need all items

❌ **Avoid**:

- Converting to list immediately - keep as iterator
- `zip()` with deeply nested iterables (becomes unreadable)
- Forgetting that `zip()` returns an iterator, not a list
- Using `zip()` with very different iteration speeds

## Version Notes

- **Python 2.x**: `zip()` returns a list
- **Python 3.x**: `zip()` returns an iterator (lazy evaluation)
- **Python 3.8+**: Same lazy behavior, consistent

## Related Functions

- **[enumerate()](enumerate.md)** - Iterate with indices
- **[map()](map.md)** - Apply function to iterables
- **[itertools.zip_longest()](../stdlib/itertools.md)** - Zip with padding
- **[itertools.chain()](../stdlib/itertools.md)** - Chain iterables
