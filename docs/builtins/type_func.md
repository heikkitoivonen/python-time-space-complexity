# type() Function Complexity

`type(obj)` returns the class of an object. `type(name, bases, namespace)` creates a new class, which
is the same work a `class` statement does once its body has run: copy the namespace, compute the
method resolution order (MRO), and store both on the class. The MRO is computed when the class is
created and kept as `__mro__`.

`n` is the entries in the class namespace, `h` the classes in the resulting MRO,
`len(C.__mro__)`, `b` the direct bases, `s` the direct subclasses of a class, and `t` the
inheritance paths from a class down to its subclasses, direct and indirect: one per subclass under
single inheritance, and one per route where multiple inheritance reaches a subclass along several.
A class's namespace and its table of subclasses keep the slot of a deleted attribute, or of a
subclass that was collected or given other bases, until the table is next resized, so s, t and the p
of `type.__dir__()` count those slots too. Attribute names are hashed in O(1), storing a new one in a
namespace is amortized O(1) as in a dict, a class's module and qualified names are treated as
constant length, a metaclass's MRO as a few classes, and a class's `__slots__` as a few names. The
bounds are for `type` itself: a custom metaclass, `__prepare__`, `__init_subclass__` or
`__set_name__` adds whatever work its own code does. Recursion over a class's bases or subclasses is
not counted in the Space column.

`type`'s own methods are what every class gets as class-level behaviour: `repr(C)`, `C.attr` and
`C.attr = value` run them. Called by name, the ones `object` also defines are reached through
`type`, as in `type.__repr__(C)`, because `C.__repr__` finds `object.__repr__`, the method for C's
instances.

## Complexity Reference

### type

| Operation | Time | Space | Notes |
|-----------|------|-------|-------|
| `type(obj)` | O(1) | O(1) | Returns the object's class itself; an overridden `__class__` attribute does not change it |
| `type(name, bases, namespace)`, zero or one base | O(n + h) | O(n + h) | Copies the namespace, and stores a new MRO tuple of h classes on the class |
| `type(name, bases, namespace)`, several bases | O(n + b²h²) worst case | O(n + h) | Adds the C3 merge that `type.mro()` performs |
| `cls(*args, **kwargs)`, `type.__call__(*args, **kwargs)` | O(1) | O(1) | Plus what `cls.__new__` and `__init__` cost, when `__new__` returns an instance of `cls` itself, as the default does. `__init__` runs only when the result is an instance of `cls` or of a subclass, and it is the result's own class's `__init__`. A type that cannot be instantiated, such as `type(iter([]))`, raises `TypeError` |
| `cls(*args, **kwargs)`, `__new__` returns an object of another class | O(h) | O(1) | h = the length of that class's MRO, scanned for `cls` to decide whether `__init__` runs; plus what `__new__` and any `__init__` cost |
| `type.__prepare__(name, bases, **kwds)` | O(1) | O(1) | Returns a new empty dict for the class body to fill; keyword arguments are accepted and ignored |

### Method Resolution Order

| Operation | Time | Space | Notes |
|-----------|------|-------|-------|
| `C.__mro__` | O(1) | O(1) | The tuple stored when the class was created |
| `type.mro(C)`, `C.mro()`, zero or one base | O(h) | O(h) | Computes the order again and returns a new list |
| `type.mro(C)`, `C.mro()`, several bases | O(b²h²) worst case | O(h) | C3 merge; how close it comes to the worst case depends on the hierarchy's shape |

### Class Attributes

| Operation | Time | Space | Notes |
|-----------|------|-------|-------|
| `C.__bases__`, `C.__base__`, `C.__name__`, `C.__qualname__` | O(1) | O(1) | Stored on the class |
| `C.__dict__` | O(1) | O(1) | A read-only `mappingproxy` view of the namespace, not a copy |
| `C.__subclasses__()`, `type.__subclasses__()` | O(s) | O(s) | A new list of the direct subclasses that are still alive |
| `C.attr`, found or missing, `type.__getattribute__(name)` | O(1) | O(1) | Plus what a descriptor's `__get__` costs. One lookup along the metaclass's MRO and one along `C.__mro__`, cached per class and name as in [getattr()](getattr.md); uncached, both MROs are walked, O(h), and a first lookup may also visit each base link above the class, at most once, to enable the cache. A data descriptor on the metaclass, such as `__name__`, takes precedence over `C.__mro__`, which takes precedence over the metaclass's other attributes, so a metaclass method is visible on the class but not on its instances. A missing name raises `AttributeError`; a metaclass's `__getattr__` is then called by `C.attr`, not by `type.__getattribute__` |
| `C.attr = value`, `del C.attr`, `type.__setattr__(name, value)`, `type.__delattr__(name)` | O(1 + t) | O(1) | Invalidates the attribute cache of the class and of each subclass whose cache is still valid, so the first assignment after the subclasses have been used costs the most. A data descriptor on the metaclass handles the assignment instead, at its own cost: `__name__` stores the name, while `__bases__` recomputes the MRO of the class and of every subclass. A built-in or other immutable type raises `TypeError`, as does a name that is not a `str`; deleting a missing attribute raises `AttributeError` |
| `C.attr = value`, `del C.attr`, for a special method with a type slot, such as `__eq__` or `__len__` | O((1 + t)·m) | O(1) | m = the longest MRO among the class and its subclasses: on every assignment, the class and each subclass that inherits the method from it look the method up again along their MROs. A special method without a slot, such as `__enter__`, costs as a plain name does |
| `type.__dir__()` | O(p) | O(n) | p = the class-dictionary entries merged, n = the names returned, unsorted. Merges the class's dictionary, then each base's following `__bases__`, not the MRO, so a base reached along several inheritance paths is merged once per path; metaclass attributes are not listed. [dir()](dir.md) sorts the result |
| `sys.getsizeof(C)`, `type.__sizeof__()` | O(1) | O(1) | The class object and the key table its instances' `__dict__`s share, which a class whose instances have no `__dict__` does not have; the class `__dict__`, `__mro__` and methods are separate objects and are not counted. A built-in type reports the fixed size of a static type object |
| `repr(C)`, `type.__repr__()` | O(1) | O(1) | `<class 'module.QualName'>`, with the module left out when it is `builtins`, as for built-in types |

### Type Checks and Unions

| Operation | Time | Space | Notes |
|-----------|------|-------|-------|
| `type.__instancecheck__(instance)` | O(h) | O(1) | h = `len(type(instance).__mro__)`, plus on a miss the MRO length of the class `instance.__class__` names, and what reading `instance.__class__` costs. O(1) when `type(instance)` is exactly the class; otherwise scans that MRO, and on a miss reads `instance.__class__` and, when it names another class, scans that class's MRO too. [isinstance()](isinstance.md) makes the same check without calling it when the metaclass is exactly `type` |
| `type.__subclasscheck__(subclass)` | O(h) | O(1) | For a class `subclass`: h = `len(subclass.__mro__)`, scanned for the class until a match. An object that is not a class and has no `__bases__` tuple, such as an `int`, raises `TypeError`; [issubclass()](issubclass.md) makes the same check without calling it when the metaclass is exactly `type` |
| `C \| other`, `other \| C`, `type.__or__(other)`, `type.__ror__(other)` | O(k) | O(k) | k = the members of both operands, 1 for a class and the member count for a union, for members that are classes or `None`. Returns a new `types.UnionType` with duplicates dropped, or the class itself when both operands are the same class, as in `int \| int`. An operand such as a `str` gives `NotImplemented`, and `\|` then raises `TypeError` |

## Getting an Object's Type

### type() Versus isinstance()

`type(obj)` reads the object's class, so `type(obj) is C` is an O(1) exact-class test that rejects
subclasses. [`isinstance()`](isinstance.md) accepts subclasses: it is O(1) when the class matches
exactly and otherwise scans the MRO.

```python
class Animal:
    pass

class Dog(Animal):
    pass

dog = Dog()

assert type(dog) is Dog             # O(1)
assert type(dog) is not Animal      # O(1) - exact class only
assert isinstance(dog, Dog)         # O(1) - exact match
assert isinstance(dog, Animal)      # O(h) - scans the MRO
assert type(Dog) is type            # The class of a class is its metaclass
```

### type() Versus __class__

`obj.__class__` is an attribute lookup, and a class can override it, as proxy objects do.
`type(obj)` cannot be overridden. `isinstance()` also consults `__class__`, so the two tests can
disagree.

```python
class Proxy:
    @property
    def __class__(self):
        return int

proxy = Proxy()

assert type(proxy) is Proxy          # O(1) - the real class
assert proxy.__class__ is int        # Whatever the attribute returns
assert isinstance(proxy, int)        # Falls back to __class__
assert type(proxy) is not int
```

## Creating Classes Dynamically

### The Three-Argument Form

The namespace is copied into the new class, so changing the dictionary afterwards does not change
the class.

```python
def greet(self):
    return f"Hello, {self.name}"

namespace = {"species": "human", "greet": greet}
Person = type("Person", (), namespace)  # O(n + h)

namespace["species"] = "changed"
assert Person.species == "human"        # The class holds its own copy

person = Person()
person.name = "Alice"
assert person.greet() == "Hello, Alice"
assert Person.__mro__ == (Person, object)
```

### Inheritance and the MRO

Every class stores its own MRO, so creating a class below a deep chain copies the h classes above
it. Read `C.__mro__` to get the stored order; `type.mro(C)` computes a new list from the bases each
time and leaves the stored tuple alone. A metaclass can override `C.mro()`; the bounds above are for
`type.mro(C)` itself.

```python
class Base:
    pass

class Child(Base):
    pass

stored = Child.__mro__              # O(1)
order = type.mro(Child)             # O(h), one base
assert order == [Child, Base, object]
assert Child.mro() == order
assert Child.__mro__ is stored

Leaf = type("Leaf", (Child,), {})   # O(n + h)
assert Leaf.__mro__ == (Leaf, Child, Base, object)
```

With several bases, the C3 merge places every class after all its subclasses and keeps each
class's bases in the order they were listed.

```python
class A:
    pass

class B(A):
    pass

class C(A):
    pass

D = type("D", (B, C), {})  # Includes the C3 merge
assert D.__mro__ == (D, B, C, A, object)
assert D.__bases__ == (B, C)
```

### Metaclasses

A class statement calls its metaclass with the name, the bases and the namespace the body built,
and `type` is the default metaclass. Hooks run as part of creating the class and add their own
cost: `__set_name__` once for each namespace value that defines it, and the base class's
`__init_subclass__` once.

```python
calls = []

class Recording(type):
    def __new__(mcs, name, bases, namespace):
        calls.append(name)
        return super().__new__(mcs, name, bases, namespace)

class Plugin(metaclass=Recording):
    pass

Tool = Recording("Tool", (Plugin,), {})  # The same call the class statement makes

assert calls == ["Plugin", "Tool"]
assert type(Tool) is Recording
```

## Inspecting Classes

`C.__dict__` is a live, read-only view of the class namespace; reading it copies nothing.
`C.__subclasses__()` lists only direct subclasses, in a new list each call.

```python
from types import MappingProxyType

class Base:
    limit = 10

class Left(Base):
    pass

class Right(Base):
    pass

class Far(Left):
    pass

view = Base.__dict__                # O(1) - no copy
assert isinstance(view, MappingProxyType)
Base.extra = 1
assert view["extra"] == 1           # The view sees later changes

try:
    view["limit"] = 20
except TypeError as error:
    assert "does not support item assignment" in str(error)
else:
    raise AssertionError("expected TypeError")

assert Base.__subclasses__() == [Left, Right]  # O(s) - Far is not direct
```

## Class-Level Behaviour

### Calling a Class

`C(...)` runs `type.__call__`, which calls `__new__` and then, when the result is an instance of
the class, `__init__`. A `__new__` that returns some other object skips `__init__`.

```python
calls = []

class Point:
    def __new__(cls, x):
        calls.append("__new__")
        return super().__new__(cls)

    def __init__(self, x):
        calls.append("__init__")
        self.x = x

class Lookup:
    def __new__(cls, key):
        return key  # Not a Lookup instance

    def __init__(self, key):
        raise AssertionError("not called")

point = Point(3)  # type.__call__: __new__, then __init__
assert calls == ["__new__", "__init__"]
assert Lookup("key") == "key"  # __init__ is skipped
```

### Looking Up Class Attributes

After the metaclass's data descriptors, such as `__name__`, `C.attr` searches the class's MRO and
then the metaclass's other attributes, so a metaclass attribute is visible on the class but not on
its instances. Because `C.__mro__` comes before the metaclass's methods, `C.__repr__` is the method
for C's instances; `repr(C)` and `type.__repr__(C)` run the class-level one.

```python
class Meta(type):
    greeting = "from the metaclass"

class Widget(metaclass=Meta):
    size = 10

assert Widget.size == 10                        # O(1) - found on Widget's MRO
assert Widget.greeting == "from the metaclass"  # Then the metaclass
assert not hasattr(Widget(), "greeting")        # Instances do not see it

assert repr(Widget) == type.__repr__(Widget)    # <class '__main__.Widget'>
try:
    Widget.__repr__()                           # object.__repr__, which needs an instance
except TypeError:
    pass
else:
    raise AssertionError("expected TypeError")
```

### Assigning to a Class

Assigning to or deleting a class attribute invalidates the cached lookups of the class and its
subclasses, so they see the change at once. Built-in types refuse it.

```python
class Base:
    limit = 10

class Child(Base):
    pass

assert Child.limit == 10
Base.limit = 20                 # O(1 + t) - invalidates Child's cached lookup
assert Child.limit == 20

del Base.limit
assert not hasattr(Child, "limit")

try:
    int.limit = 1
except TypeError as error:
    assert "immutable type" in str(error)
else:
    raise AssertionError("expected TypeError")
```

### Unions

`X | Y` on classes builds a `types.UnionType` from the members of both operands, dropping
duplicates; `None | X` reaches `type.__ror__`.

```python
import types

number = int | float                     # O(k) - a new union
assert isinstance(number, types.UnionType)
assert number.__args__ == (int, float)
assert (float | number).__args__ == (float, int)  # Duplicates are dropped
assert int | int is int
assert (None | int).__args__ == (type(None), int)

try:
    int | "float"
except TypeError:
    pass
else:
    raise AssertionError("expected TypeError")
```

## Performance Best Practices

✅ **Do**:

- Read `C.__mro__`, which is stored, rather than calling `C.mro()`, which computes the order again
- Use `type(obj) is C` for an exact-class test and `isinstance()` when subclasses should match
- Create classes once, at module level, rather than inside a function called repeatedly

❌ **Avoid**:

- Creating a class per call or per object: each costs at least O(n + h) and keeps its own MRO tuple
- Relying on `obj.__class__` when the real class matters; `type(obj)` cannot be overridden
- Assigning to a class with many subclasses on a hot path: each assignment invalidates their cached
  lookups, and a special method with a type slot is looked up again on every subclass that inherits
  it

## Related Functions

- **[isinstance()](isinstance.md)** - Type checks that accept subclasses, and what they cost
- **[issubclass()](issubclass.md)** - Subclass checks between two classes
- **[object()](object_func.md)** - The cached class-side attribute lookup every class starts with
- **[setattr()](setattr.md)** - Assigning to a class invalidates its subclasses' attribute caches
- **[super()](super.md)** - Lookups that follow the MRO from a given position
- **[vars()](vars.md)** - The `__dict__` of an object or class

## Further Reading

- [CPython Internals: type](https://zpoint.github.io/CPython-Internals/BasicObject/type/type.html){ target="_blank" rel="noopener" }:material-open-in-new: -
  Deep dive into CPython's type implementation
