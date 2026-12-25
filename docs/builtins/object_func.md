# object() Function Complexity

`object` is the base class of every Python class, and `object()` creates a bare instance of it: a
fixed-size object with no `__dict__`, useful mainly as a unique sentinel. The equality, hashing,
`repr()` and attribute-access behaviour every class starts with comes from `object`, so its costs
are the defaults a class has until it overrides them.

`d` is the length of a class's MRO, `len(cls.__mro__)`, `a` is the attributes an instance
stores in its `__dict__`, and `s` is the `__slots__` entries its class and the class's bases
declare. Hash-table operations on attribute names are priced as O(1) on average and amortized, a
class's module and qualified names as constant length, and a class's `__init__` or other
overriding method costs what its own code does. The attribute rows assume the class-side lookup is
cached, as it is after a type's first lookup of a name; an uncached lookup costs O(d) time and up
to O(d) stack.

Three checks add a d term the rows leave out, each a scan of an MRO. Reading, setting or deleting
a slot that a base class declares, rather than the instance's own class, checks that the instance's
class derives from that base: up to O(d) per access, and O(s * d) for `__getstate__()` and the
reductions built on it. Calling one of `object`'s methods by name, as in `obj.__getstate__()` or
`object.__setattr__(obj, name, value)`, makes the same check against `object` at the end of the
MRO, O(d) per call, and so do `format()` and `sys.getsizeof()`, which look the method up;
operators and built-ins that call the type's slot directly, such as `==`, `hash()`, `repr()`,
`str()` and `getattr()`, do not. And a comparison between operands of different types checks
whether the right operand's class derives from the left's, scanning the right operand's MRO:
`sentinel == obj` costs O(d) and `obj == sentinel` O(1).

## Complexity Reference

### object()

| Operation | Time | Space | Notes |
|-----------|------|-------|-------|
| `object()` | O(1) | O(1) | Every instance has the same fixed size; any argument raises `TypeError` |
| Setting an attribute on an `object()` instance | O(1) | O(1) | Raises `AttributeError`: the instance has no `__dict__` |

### Inherited Defaults

| Operation | Time | Space | Notes |
|-----------|------|-------|-------|
| `a == b`, `a != b`, `object.__eq__(other)`, `object.__ne__(other)` | O(1) | O(1) | Identity: `object.__eq__` returns `True` for the same object and `NotImplemented` otherwise, which `==` settles as `False`. `object.__ne__` calls the class's `__eq__` and inverts it, so a class that overrides only `__eq__` pays that cost for `!=` too |
| `a < b`, `a <= b`, `a > b`, `a >= b`, `object.__lt__(other)`, `object.__le__(other)`, `object.__gt__(other)`, `object.__ge__(other)` | O(1) | O(1) | The dunders return `NotImplemented`, and the operators raise `TypeError` once the other operand's reflected method declines too |
| `hash(obj)`, `object.__hash__()` | O(1) | O(1) | Derived from the object's identity and constant for its lifetime; a class that defines `__eq__` without `__hash__` is unhashable |
| `repr(obj)`, `str(obj)`, `object.__repr__()`, `object.__str__()` | O(1) | O(1) | `<module.QualName object at 0x...>`; `object.__str__` calls the class's `__repr__`, so `str()` on a class that overrides only `__repr__` costs what that does |
| `format(obj, spec)`, `object.__format__(spec)` | O(1) | O(1) | An empty `spec` gives `str(obj)`, through the class's `__str__`; any other raises `TypeError` |
| `sys.getsizeof(obj)`, `object.__sizeof__()` | O(1) | O(1) | The class's instance size, plus the items of a variable-size base such as `tuple`. Attributes in the instance `__dict__` and the objects the instance refers to are not counted; each `__slots__` entry other than `__dict__` and `__weakref__` adds one pointer |

### Subclass Instances

| Operation | Time | Space | Notes |
|-----------|------|-------|-------|
| `cls()` where `cls` keeps `object.__new__` and `object.__init__` | O(1) | O(1) | Without `__slots__`, which add one field each to every instance; does not grow with d; arguments raise `TypeError` unless the class defines `__init__` or `__new__`, which then adds its own cost |
| Freeing an instance when its last reference goes | O(d) | O(1) | Walks up the base classes to the nearest built-in one, plus freeing what the instance holds |
| `obj.attr`, found or missing, `object.__getattribute__(name)` | O(1) | O(1) | Class-side lookups are cached per type; modifying a class on the MRO makes the next lookup uncached. A data descriptor on the class, such as a property, takes precedence over the instance `__dict__`, which takes precedence over other class attributes. A missing name raises `AttributeError`; a class's `__getattr__` is then called by `obj.attr`, not by `object.__getattribute__` |
| `obj.attr = value`, `del obj.attr`, `object.__setattr__(name, value)`, `object.__delattr__(name)` | O(1) | O(1) | The same class-side lookup as reading, then one entry in the instance's `__dict__`; a data descriptor on the class, such as a property, handles the assignment or deletion instead. Deleting a missing attribute raises `AttributeError` |
| Storing a attributes on an instance | O(a) | O(a) | One `__dict__` entry each; a class has no `__dict__` when it and every base other than `object` define `__slots__` without listing `__dict__` |
| `obj.__dir__()`, `object.__dir__()` | O(a + p) | O(n + d) | p = the class-dictionary entries merged, n = the names returned, unsorted. Copies the instance `__dict__`, then merges each class's dictionary following `__bases__`, not the MRO, so a base reached along several inheritance paths is merged once per path; [dir()](dir.md) sorts the result |
| `obj.__getstate__()`, `object.__getstate__()` | O(s) | O(s) | Returns the instance `__dict__` itself, not a copy, or `None` when it is empty; when a slot is set, a `(dict or None, slots)` pair whose second item is a new dict of the set slots. The first call for a class with `__slots__` walks its MRO to collect the slot names, O(d + s), and caches them on the class as `__slotnames__` |
| `obj.__reduce_ex__(protocol)`, `object.__reduce_ex__(protocol)` | O(s + k) | O(s + k) | Protocol 2 and later, as `copy` and `pickle` at its default protocol use: `(copyreg.__newobj__, (cls, *args), state, listitems, dictitems)`, with the state from `__getstate__()`, the k args from the class's `__getnewargs_ex__()` or `__getnewargs__()` when it defines one, 0 otherwise, and iterators, not copies, over a list or dict subclass's items. When `__getnewargs_ex__()` returns keyword arguments, the first two items are `copyreg.__newobj_ex__` and `(cls, args, kwargs)` instead. Calls the class's own `__reduce__()` instead when it overrides it. An instance whose C-level state it cannot see, such as a generator or a lock, raises `TypeError` |
| `obj.__reduce__()`, `object.__reduce__()`, `obj.__reduce_ex__(protocol)` for protocol 0 or 1 | O(d + s + m) | O(s + m) | m = the size of the nearest built-in base's value, which is copied, `list(obj)` for a list subclass, and 0 when that base is `object`. Walks the MRO to that base, then appends the state from `__getstate__()` when it is truthy. Raises `TypeError` when the nearest `__slots__` in the MRO is non-empty and the class does not override `__getstate__` |

### Class Hooks

| Operation | Time | Space | Notes |
|-----------|------|-------|-------|
| `object.__init_subclass__()` | O(1) | O(1) | Called on the parent each time a subclass is created; the default does nothing and raises `TypeError` for a class keyword argument, as in `class Sub(Base, flag=1)` |
| `object.__subclasshook__(subclass)` | O(1) | O(1) | Returns `NotImplemented`, so `issubclass()` against an `abc.ABC` that does not override it falls back to the ABC's normal check |

## Creating Objects

### Sentinels

Each `object()` call returns a new, distinct instance, so one makes a marker no caller can pass by
accident. Compare it with `is`, which is O(1).

```python
_MISSING = object()

def lookup(mapping, key):
    value = mapping.get(key, _MISSING)  # O(1) average
    if value is _MISSING:  # O(1) - identity
        return "absent"
    return value

data = {"a": None}
assert lookup(data, "a") is None  # A stored None is still found
assert lookup(data, "b") == "absent"
assert object() is not object()
```

### object() Instances Hold No Attributes

A bare instance has no `__dict__`, so it cannot store attributes, and every instance has the same
size. Define a class, even an empty one, to get a namespace.

```python
import sys

obj = object()
assert not hasattr(obj, "__dict__")
assert sys.getsizeof(obj) == sys.getsizeof(object())  # O(1) - fixed size

try:
    obj.name = "x"
except AttributeError:
    pass
else:
    raise AssertionError("expected AttributeError")

try:
    object(1)
except TypeError as error:
    assert "takes no arguments" in str(error)
else:
    raise AssertionError("expected TypeError")

class Namespace:
    pass

ns = Namespace()
ns.name = "x"  # O(1) - stored in ns.__dict__
assert ns.__dict__ == {"name": "x"}
```

## Inherited Defaults

### Equality and Hashing

The default `==` is identity, and the default hash is derived from identity, so both are O(1)
whatever the object holds. Defining `__eq__` without `__hash__` sets `__hash__` to `None`: the
instances can no longer be set members or dict keys.

```python
a, b = object(), object()
assert a == a and a != b  # O(1) - identity
assert hash(a) == hash(a)  # O(1) - stable for the object's lifetime
assert len({a, b, a}) == 2

class Point:
    def __init__(self, x, y):
        self.x, self.y = x, y

    def __eq__(self, other):
        return (self.x, self.y) == (other.x, other.y)

assert Point(1, 2) == Point(1, 2)
assert Point.__hash__ is None
try:
    {Point(1, 2)}
except TypeError as error:
    assert "unhashable" in str(error)
else:
    raise AssertionError("expected TypeError")
```

### Ordering, repr and format

`object` defines no ordering, so `<` and the other ordering operators raise `TypeError` until a
class implements them. `repr()` names the class and the address; `format()` accepts only an empty
format spec.

```python
a, b = object(), object()

try:
    a < b
except TypeError as error:
    assert "not supported" in str(error)
else:
    raise AssertionError("expected TypeError")

text = repr(a)  # O(1)
assert text.startswith("<object object at 0x")
assert str(a) == text  # str() falls back to repr()
assert format(a, "") == text

try:
    format(a, ">20")
except TypeError as error:
    assert "unsupported format string" in str(error)
else:
    raise AssertionError("expected TypeError")
```

### Defaults That Call Overrides

`object.__ne__` calls the class's `__eq__`, `object.__str__` calls its `__repr__`, and
`object.__format__` calls its `__str__`, so a class that overrides `__eq__`, `__repr__` or
`__str__` gets `!=`, `str()` or `format()` to match, at the cost of the override.

```python
calls = []

class Version:
    def __init__(self, text):
        self.text = text

    def __eq__(self, other):
        calls.append("__eq__")
        return self.text == other.text

    def __repr__(self):
        calls.append("__repr__")
        return f"Version({self.text!r})"

v1, v2 = Version("1.0"), Version("2.0")
assert v1 != v2  # object.__ne__ inverts Version.__eq__
assert str(v1) == "Version('1.0')"  # object.__str__ calls Version.__repr__
assert format(v1, "") == "Version('1.0')"  # object.__format__ calls str()
assert calls == ["__eq__", "__repr__", "__repr__"]
```

## Subclasses

### Constructor Arguments

A class that defines neither `__init__` nor `__new__` inherits both from `object`, and they reject
arguments. Creating an instance does not grow with the depth of the class hierarchy, and an
`__init__` adds whatever it does. Freeing an instance does grow with it: deallocation walks up the
base classes to the nearest built-in one, which matters only for unusually deep hierarchies.

```python
class Plain:
    pass

assert isinstance(Plain(), Plain)  # O(1)
try:
    Plain(1)
except TypeError as error:
    assert "takes no arguments" in str(error)
else:
    raise AssertionError("expected TypeError")

class Named:
    def __init__(self, name):
        self.name = name  # O(1)

assert Named("x").name == "x"
```

### Attribute Lookup

Reading an attribute looks it up on the class first, through the MRO, then in the instance's
`__dict__`. The class-side result is cached per type, so even a name inherited from far up a deep
hierarchy is found in O(1). Modifying a class invalidates the cache for it and its subclasses, and
the next lookup walks the MRO once.

```python
class Root:
    greeting = "hello"

cls = Root
for i in range(50):
    cls = type(f"Level{i}", (cls,), {})

obj = cls()
assert len(type(obj).__mro__) == 52
assert obj.greeting == "hello"  # O(1) once cached
obj.own = 1  # O(1) - into obj.__dict__
assert obj.own == 1

Root.greeting = "hi"  # Invalidates the cache below Root
assert obj.greeting == "hi"  # O(d) once, then O(1) again
```

### __slots__ and the Instance __dict__

An instance with a attributes holds a `__dict__` of a entries. A class that lists its attributes
in `__slots__` stores them at fixed offsets instead. When every base class other than `object` does
the same and none lists `__dict__`, the instance has no `__dict__` and cannot gain attributes it did not declare.

```python
class WithDict:
    def __init__(self):
        self.x = 1
        self.y = 2

class WithSlots:
    __slots__ = ("x", "y")

    def __init__(self):
        self.x = 1
        self.y = 2

assert WithDict().__dict__ == {"x": 1, "y": 2}  # O(a) entries
assert not hasattr(WithSlots(), "__dict__")

slotted = WithSlots()
try:
    slotted.z = 3
except AttributeError:
    pass
else:
    raise AssertionError("expected AttributeError")
```

### Pickling and Copying

`copy`, and `pickle` at its default protocol, call `__reduce_ex__()` with protocol 2 or later, and
the default builds the state from `__getstate__()`. That hands back the instance `__dict__` itself
rather than a copy, so the reduction does not grow with the `__dict__`; pickling or copying the
state then costs what it holds. Calling `__reduce__()` directly takes the protocol 0 path, which
refuses a class with non-empty `__slots__` that does not override `__getstate__`.

```python
import copy
import copyreg

class Record:
    def __init__(self, name):
        self.name = name

rec = Record("x")
assert rec.__getstate__() is rec.__dict__  # O(1) - the dict itself, not a copy

func, args, state, items, pairs = rec.__reduce_ex__(4)  # O(s)
assert func is copyreg.__newobj__ and args == (Record,)
assert state is rec.__dict__ and items is None and pairs is None

class Point:
    __slots__ = ("x", "y")

    def __init__(self, x):
        self.x = x  # y stays unset

point = Point(1)
assert point.__getstate__() == (None, {"x": 1})  # O(s) - a new dict of the set slots
assert "__slotnames__" in vars(Point)  # Cached by the first call
assert copy.copy(point).x == 1

try:
    point.__reduce__()  # Protocol 0
except TypeError as error:
    assert "__slots__" in str(error)
else:
    raise AssertionError("expected TypeError")

try:
    copy.copy(x for x in "ab")
except TypeError as error:
    assert "cannot pickle" in str(error)
else:
    raise AssertionError("expected TypeError")
```

## Performance Best Practices

✅ **Do**:

- Use a module-level `object()` as a sentinel and test it with `is`
- Define `__hash__` alongside `__eq__` when instances must be dict keys or set members
- Use `__slots__` for classes with many instances and a fixed set of attributes

❌ **Avoid**:

- Setting attributes on a bare `object()`; it has no `__dict__`
- Modifying classes on a hot path; each change makes the next attribute lookup walk the MRO
- Relying on `<` between instances of a class that does not define ordering
- Reading `sys.getsizeof()` of an instance as its total size; it does not grow as the `__dict__` does

## Version Notes

- **All Python 3**: every class inherits from `object`, whether or not its definition names it.

## Related Functions

- **[type()](type_func.md)** - Inspect a class or create one dynamically
- **[isinstance()](isinstance.md)** - Check an instance against a class and its MRO
- **[id()](id.md)** - The identity that the default `==` and `hash()` use
- **[hash()](hash.md)** - Hash an object, including the identity-based default
- **[dir()](dir.md)** - List the attributes an object and its classes provide
- **[vars()](vars.md)** - The instance `__dict__` that subclass attributes live in
