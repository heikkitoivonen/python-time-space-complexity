# types Module Complexity

The `types` module names the interpreter's types that have no builtin name - functions, generators,
modules, frames, descriptors - and adds a few utilities: `SimpleNamespace`, the read-only
`MappingProxyType`, and helpers that create classes the way a `class` statement does. Using a type
name is an attribute read; the costs on this page are in the utilities, the constructors and the
operations on the objects themselves.

`n` is the entries in a namespace or mapping, and `m` the entries in the other operand of `|` or
the changes passed to `copy.replace()`. `d` is the length of `type(obj).__mro__`, `c` is a
function's closure cells, and `k` is the size of a function's code object. `b` is the bases given to
the class-creation helpers or the bases `__mro_entries__` turns them into, whichever is more; each
base replaced by more or fewer than one adds another O(b) to `resolve_bases()` and `new_class()`.
Key hashing and key and value comparison count as O(1), as do class keyword arguments and the length
of a name. Bounds for a `MappingProxyType` assume the proxied mapping is a `dict`; the proxy adds O(1)
to whatever its mapping costs.

## Complexity Reference

### Type names

| Operation | Time | Space | Notes |
|-----------|------|-------|-------|
| `types.FunctionType`, `types.LambdaType`, `types.MethodType`, `types.CodeType`, `types.CellType` | O(1) | O(1) | Functions written in Python and their parts; `LambdaType` is `FunctionType` |
| `types.GeneratorType`, `types.CoroutineType`, `types.AsyncGeneratorType` | O(1) | O(1) | What calling a generator, `async def` or asynchronous generator function returns |
| `types.BuiltinFunctionType`, `types.BuiltinMethodType`, `types.WrapperDescriptorType`, `types.MethodWrapperType`, `types.MethodDescriptorType`, `types.ClassMethodDescriptorType` | O(1) | O(1) | Callables written in C; `BuiltinMethodType` is `BuiltinFunctionType` |
| `types.GetSetDescriptorType`, `types.MemberDescriptorType` | O(1) | O(1) | The descriptors behind attributes of types written in C |
| `types.ModuleType`, `types.TracebackType`, `types.FrameType` | O(1) | O(1) | |
| `types.NoneType`, `types.EllipsisType`, `types.NotImplementedType` | O(1) | O(1) | The types of the three singletons |
| `types.GenericAlias`, `types.UnionType` | O(1) | O(1) | What `list[int]` and `int \| str` build; `UnionType` is `typing.Union` from Python 3.14 |
| `types.CapsuleType`; `repr(capsule)`, `CapsuleType.__repr__()` | O(1) | O(1) | Python 3.13+ |
| `types.FrameLocalsProxyType` | O(1) | O(1) | Python 3.15+. The type of a function frame's `f_locals`, a write-through view of the frame's variables rather than a copy; a module frame's `f_locals` is its globals `dict` |
| `types.LazyImportType` | O(1) | O(1) | Python 3.15+. The proxy a lazy import binds. Reading the name it is bound to as a global loads the module and rebinds the name; finding it through `globals()` or a module's `__dict__` loads nothing |
| `LazyImportType.resolve()` | O(1) once imported; the import's cost the first time | O(1), or the import's | Python 3.15+. Imports and returns the object the proxy stands for, a `sys.modules` probe once the module is loaded; the name the proxy is bound to is left as it is |
| `repr(lazy)`, `LazyImportType.__repr__()`, `lazy.name`, `LazyImportType.__getattribute__(name)` | O(1) | O(1) | Python 3.15+. Loads nothing. The proxy answers for its own attributes only, so asking it for one of the module's raises `AttributeError` |
| `isinstance(obj, types.FunctionType)`, or any name above | O(d) | O(1) | An exact type match is one comparison; see [isinstance](../builtins/isinstance.md) |

### Constructors

| Operation | Time | Space | Notes |
|-----------|------|-------|-------|
| `types.FunctionType(code, globals, name=None, argdefs=None, closure=None)` | O(c) | O(1) | Shares the code, globals, defaults and closure; each closure cell is checked once |
| `types.MethodType(function, instance)` | O(1) | O(1) | Binds a callable to an instance, as attribute lookup does |
| `types.ModuleType(name, doc=None)` | O(1) | O(1) | An empty module: nothing is imported and `sys.modules` is not touched |
| `types.TracebackType(tb_next, tb_frame, tb_lasti, tb_lineno)` | O(1) | O(1) | Links one entry onto an existing chain |
| `types.GenericAlias(t_origin, t_args)` | O(1) | O(1) | Keeps the `t_args` tuple itself |

### SimpleNamespace

| Operation | Time | Space | Notes |
|-----------|------|-------|-------|
| `types.SimpleNamespace(**kwargs)`, `types.SimpleNamespace(mapping_or_iterable, /, **kwargs)` | O(n) | O(n) | Copies the entries into its own dict, even from a dict; the positional form, a mapping or an iterable of n pairs, is Python 3.13+ |
| `ns.attr`, `ns.attr = value`, `del ns.attr`, `SimpleNamespace.__getattribute__(name)`, `SimpleNamespace.__setattr__(name, value)`, `SimpleNamespace.__delattr__(name)` | O(1) | O(1) | Average case: one dict operation |
| `vars(ns)`, `ns.__dict__` | O(1) | O(1) | The namespace's own dict, not a copy: writing to it changes the namespace |
| `ns == other`, `ns != other`, `SimpleNamespace.__eq__(other)`, `SimpleNamespace.__ne__(other)` | O(n) | O(1) | Compares the two dicts when both sides are namespaces |
| `ns < other`, `ns <= other`, `ns > other`, `ns >= other`, `SimpleNamespace.__lt__(other)`, `SimpleNamespace.__le__(other)`, `SimpleNamespace.__gt__(other)`, `SimpleNamespace.__ge__(other)` | O(1) | O(1) | Raises `TypeError` |
| `repr(ns)`, `SimpleNamespace.__repr__()` | O(n) | O(n) | Plus each value's `repr()` |
| `SimpleNamespace.__reduce__()` | O(1) | O(1) | Hands `pickle` and `copy` the namespace's own dict; writing or copying it is O(n) |
| `copy.replace(ns, **changes)`, `SimpleNamespace.__replace__(**changes)` | O(n + m) | O(n + m) | A new namespace; Python 3.13+ |

### MappingProxyType

| Operation | Time | Space | Notes |
|-----------|------|-------|-------|
| `types.MappingProxyType(mapping)` | O(1) | O(1) | Copies nothing, so later changes to `mapping` show through; a list or tuple is rejected |
| `proxy[key]`, `key in proxy`, `MappingProxyType.get(key, default=None)`, `MappingProxyType.__getitem__(key)`, `MappingProxyType.__contains__(key)` | O(1) | O(1) | Average case |
| `len(proxy)`, `MappingProxyType.__len__()` | O(1) | O(1) | |
| `iter(proxy)`, `reversed(proxy)`, `MappingProxyType.__iter__()`, `MappingProxyType.__reversed__()` | O(1) | O(1) | The mapping's own iterator; walking it is O(n) |
| `MappingProxyType.keys()`, `MappingProxyType.values()`, `MappingProxyType.items()` | O(1) | O(1) | The mapping's own views, not lists |
| `MappingProxyType.copy()` | O(n) | O(n) | The mapping's `copy()`: a writable `dict` for a dict, not a proxy |
| `proxy \| other`, `other \| proxy`, `MappingProxyType.__or__(other)`, `MappingProxyType.__ror__(other)` | O(n + m) | O(n + m) | A new `dict` |
| `proxy \|= other`, `MappingProxyType.__ior__(other)` | O(1) | O(1) | Raises `TypeError` |
| `proxy == other`, `proxy != other`, `MappingProxyType.__eq__(other)`, `MappingProxyType.__ne__(other)` | O(n) | O(1); O(n) from Python 3.15 for some types of `other` | Compared as the mapping. From Python 3.15 the dict is copied first, whatever its length, unless `other` is another proxy or exactly a `dict`, `frozendict` or `OrderedDict`; a `Counter` or a `defaultdict` is none of these |
| `proxy < other`, `proxy <= other`, `proxy > other`, `proxy >= other`, `MappingProxyType.__lt__(other)`, `MappingProxyType.__le__(other)`, `MappingProxyType.__gt__(other)`, `MappingProxyType.__ge__(other)` | O(1) | O(1) | Raises `TypeError` for a dict |
| `hash(proxy)`, `MappingProxyType.__hash__()` | O(1) | O(1) | Raises `TypeError` for a dict. From Python 3.12 this is the mapping's own hash, at its cost, so a proxy over a hashable mapping can be a key |
| `repr(proxy)`, `str(proxy)`, `MappingProxyType.__repr__()`, `MappingProxyType.__str__()` | O(n) | O(n) | Plus each key's and value's `repr()`; `str()` gives the mapping's own text, without `mappingproxy(...)` around it |
| `proxy.name`, `MappingProxyType.__getattribute__(name)` | O(1) | O(1) | Only the methods in this table; others the mapping has, such as `OrderedDict.move_to_end()`, are not passed through |
| `MappingProxyType[str, int]`, `MappingProxyType.__class_getitem__(item)` | O(1) | O(1) | A `types.GenericAlias` for type annotations |

### FrameLocalsProxyType

A function frame's `f_locals` is one of these from Python 3.13; the name in `types` is Python 3.15+.
`v` is the frame's variables, counting closure variables and any names added through the proxy.

| Operation | Time | Space | Notes |
|-----------|------|-------|-------|
| `proxy[name]`, `name in proxy`, `FrameLocalsProxyType.get(name, default=None)`, `FrameLocalsProxyType.__getitem__(name)`, `FrameLocalsProxyType.__contains__(name)` | O(v) | O(1) | Scans the variables for the name; not a hash lookup |
| `proxy[name] = value`, `FrameLocalsProxyType.setdefault(name, default=None)`, `FrameLocalsProxyType.__setitem__(name, value)` | O(v + r) | O(r) | Changes the variable itself, or adds an extra name. r is 0 on Python 3.13; from 3.14 it is the values replaced this way so far, which the frame object keeps alive and recopies at each replacement |
| `del proxy[name]`, `FrameLocalsProxyType.pop(name[, default])`, `FrameLocalsProxyType.__delitem__(name)` | O(v) | O(1) | Only for a name added through the proxy; a variable of the function raises `ValueError` |
| `len(proxy)`, `FrameLocalsProxyType.__len__()` | O(v) | O(1) | Counts the variables that have a value, on every call |
| `iter(proxy)`, `reversed(proxy)`, `FrameLocalsProxyType.keys()`, `FrameLocalsProxyType.values()`, `FrameLocalsProxyType.items()`, `FrameLocalsProxyType.__iter__()`, `FrameLocalsProxyType.__reversed__()` | O(v) | O(v) | Each builds a list, which `reversed()` and the methods return, so none is a live view |
| `dict(proxy)`, `FrameLocalsProxyType.copy()`, `repr(proxy)`, `FrameLocalsProxyType.__repr__()` | O(v²) | O(v) | Builds a dict, finding every name by its own scan; `repr()` adds each value's `repr()` |
| `proxy \| other`, `other \| proxy`, `FrameLocalsProxyType.__or__(other)`, `FrameLocalsProxyType.__ror__(other)` | O(v² + m) | O(v + m) | A new `dict`; `other` is a dict |
| `proxy \|= other`, `FrameLocalsProxyType.update(other)`, `FrameLocalsProxyType.__ior__(other)` | O(m(v + r)) | O(m + r) | One assignment for each entry of a dict `other`; r also counts the values this call replaces |
| `proxy == other`, `proxy != other`, `FrameLocalsProxyType.__eq__(other)`, `FrameLocalsProxyType.__ne__(other)` | O(v²); O(1) against another proxy | O(v); O(1) against another proxy | A dict is compared with a new dict of the variables; two proxies are equal when they belong to the same frame |
| `proxy < other`, `proxy <= other`, `proxy > other`, `proxy >= other`, `FrameLocalsProxyType.__lt__(other)`, `FrameLocalsProxyType.__le__(other)`, `FrameLocalsProxyType.__gt__(other)`, `FrameLocalsProxyType.__ge__(other)` | O(v²) for a dict, otherwise O(1) | O(v) for a dict, otherwise O(1) | Raises `TypeError` |

### FunctionType, MethodType, BuiltinFunctionType and MethodWrapperType

| Operation | Time | Space | Notes |
|-----------|------|-------|-------|
| `func(*args)`, `__call__(*args)` | O(1) | O(1) | Plus what the function itself costs, passing the arguments included |
| `obj.method`, `FunctionType.__get__(instance, owner=None)` | O(1) | O(1) | Builds a new `MethodType`; read from the class, the function itself |
| `MethodType.__get__(instance, owner=None)` | O(1) | O(1) | Python 3.13+. Returns the method itself: one stored on a class is not bound again |
| `f == g`, `f != g`, `hash(f)`, `__eq__(other)`, `__ne__(other)`, `__hash__()` | O(1) | O(1) | A function equals only itself. Bound methods are equal when they bind the same function to the same object, so `x.append == x.append` although each read builds a new object; the instance's own `==` and hash are not used |
| `f < g`, `f <= g`, `f > g`, `f >= g`, `__lt__(other)`, `__le__(other)`, `__gt__(other)`, `__ge__(other)` | O(1) | O(1) | The methods return `NotImplemented`, so the operators raise `TypeError` |
| `repr(f)`, `__repr__()` | O(1) | O(1) | Plus, for a `MethodType`, the instance's own `repr()`, which the text contains in full |
| `f.name`, `__getattribute__(name)` | O(1) | O(1) | A `MethodType` looks up a name it lacks on its function. From Python 3.14 the first read of a function's `__annotations__` evaluates deferred annotations |
| `method.name = value`, `del method.name`, `MethodType.__setattr__(name, value)`, `MethodType.__delattr__(name)` | O(1) | O(1) | Raises `AttributeError`; set it on `method.__func__` |
| `MethodType.__reduce__()`, `BuiltinFunctionType.__reduce__()`, `MethodWrapperType.__reduce__()` | O(1) | O(1) | `(getattr, (instance, name))`, so pickling a bound method pickles its instance too; a module's C function reduces to its name |

### WrapperDescriptorType, MethodDescriptorType and ClassMethodDescriptorType

| Operation | Time | Space | Notes |
|-----------|------|-------|-------|
| `str.join(sep, items)`, `__call__(instance, *args)` | O(d) | O(1) | Plus what the function costs. First checks that `instance` belongs to the descriptor's class, where an exact match is one comparison; for a `ClassMethodDescriptorType`, that a class is a subclass, d being the length of its own MRO |
| `__get__(instance, owner=None)` | O(d) | O(1) | The same check, then a new bound method; read from the class, `str.join` is the descriptor itself |
| `repr(descriptor)`, `__repr__()`, `descriptor.name`, `__getattribute__(name)` | O(1) | O(1) | |
| `WrapperDescriptorType.__reduce__()`, `MethodDescriptorType.__reduce__()` | O(1) | O(1) | `(getattr, (cls, name))`; a `ClassMethodDescriptorType` cannot be pickled |

### GetSetDescriptorType and MemberDescriptorType

| Operation | Time | Space | Notes |
|-----------|------|-------|-------|
| `__get__(instance, owner=None)` | O(d) | O(1) | Plus what the attribute's getter costs, after the same check on `instance`. An attribute declared in `__slots__` is a `MemberDescriptorType`; read from the class, a descriptor returns itself |
| `__set__(instance, value)`, `__delete__(instance)` | O(d) | O(1) | Plus what the attribute's setter costs; a read-only attribute raises `AttributeError` |
| `repr(descriptor)`, `__repr__()`, `descriptor.name`, `__getattribute__(name)` | O(1) | O(1) | |
| `MemberDescriptorType.__reduce__()` | O(1) | O(1) | `(getattr, (cls, name))`; a `GetSetDescriptorType` cannot be pickled |

### GeneratorType, CoroutineType and AsyncGeneratorType

| Operation | Time | Space | Notes |
|-----------|------|-------|-------|
| `next(gen)`, `GeneratorType.__next__()` | O(g) | O(g) | g = what the body does before its next `yield` |
| `iter(gen)`, `GeneratorType.__iter__()`, `aiter(agen)`, `AsyncGeneratorType.__aiter__()` | O(1) | O(1) | Returns the generator itself |
| `CoroutineType.__await__()`, `anext(agen)`, `AsyncGeneratorType.__anext__()` | O(1) | O(1) | Returns an object to iterate or await; none of the body has run yet |
| Losing the last reference, `__del__()` | O(g) | O(g) | Here g is the `finally` and `with` clean-up a suspended body still has to run; O(1) for a body that never started or has finished. An event loop takes over closing an asynchronous generator |
| `repr(gen)`, `__repr__()`, `gen.name`, `__getattribute__(name)` | O(1) | O(1) | |
| `sys.getsizeof(gen)`, `__sizeof__()` | O(1) | O(1) | Counts a slot for each local variable, not the values in them |
| `GeneratorType[int, None, None]`, `__class_getitem__(item)` | O(1) | O(1) | A `types.GenericAlias` for type annotations; Python 3.13+ for `GeneratorType` and `CoroutineType` |

### ModuleType

| Operation | Time | Space | Notes |
|-----------|------|-------|-------|
| `module.name`, `ModuleType.__getattribute__(name)` | O(1) | O(1) | Average case. A missing name calls the module's own `__getattr__()`, if it defines one; from Python 3.15, reading a lazily imported name imports it |
| `module.name = value`, `del module.name`, `ModuleType.__setattr__(name, value)`, `ModuleType.__delattr__(name)` | O(1) | O(1) | Average case |
| `ModuleType.__dir__()` | O(n) | O(n) | n = names in the module. An unsorted list, which [dir()](../builtins/dir.md) sorts, or whatever the module's own `__dir__()` returns |
| `repr(module)`, `ModuleType.__repr__()` | O(1) | O(1) | The name and where it was loaded from |

### CodeType, CellType, FrameType and TracebackType

| Operation | Time | Space | Notes |
|-----------|------|-------|-------|
| `code == other`, `code != other`, `CodeType.__eq__(other)`, `CodeType.__ne__(other)` | O(k) | O(k) | Compares the name, line numbers, bytecode and constants, nested code objects included; stops at the first difference |
| `hash(code)`, `CodeType.__hash__()` | O(k) | O(1) | Computed again on every call |
| `code < other`, `code <= other`, `code > other`, `code >= other`, `CodeType.__lt__(other)`, `CodeType.__le__(other)`, `CodeType.__gt__(other)`, `CodeType.__ge__(other)` | O(1) | O(1) | The methods return `NotImplemented`, so the operators raise `TypeError` |
| `CodeType.replace(**changes)`, `copy.replace(code, **changes)`, `CodeType.__replace__(**changes)` | O(k) | O(k) | A new code object; `copy.replace()` and `__replace__()` are Python 3.13+ |
| `cell == other`, `cell != other`, `cell < other`, `cell <= other`, `cell > other`, `cell >= other`, `CellType.__eq__(other)`, `CellType.__ne__(other)`, `CellType.__lt__(other)`, `CellType.__le__(other)`, `CellType.__gt__(other)`, `CellType.__ge__(other)` | O(1) | O(1) | Plus one comparison of the two contents; an empty cell sorts before a full one |
| `repr(code)`, `repr(cell)`, `CodeType.__repr__()`, `CellType.__repr__()` | O(1) | O(1) | A cell shows its content's type, not the content's `repr()` |
| `repr(frame)`, `FrameType.__repr__()` | O(k) | O(1) | Finds the current line in the code's line table, as reading `frame.f_lineno` does |
| `sys.getsizeof(code)`, `sys.getsizeof(frame)`, `CodeType.__sizeof__()`, `FrameType.__sizeof__()` | O(1) | O(1) | Counts the bytecode but not the constants and names, and a frame's variable slots but not their values |
| `dir(tb)`, `TracebackType.__dir__()` | O(1) | O(1) | Four fixed names |
| `frame.name`, `__getattribute__(name)`, `frame.f_trace = func`, `FrameType.__setattr__(name, value)`, `FrameType.__delattr__(name)` | O(1) | O(1) | Plus what the attribute's getter or setter costs: `f_lineno` and `tb_lineno` are O(k), and `f_locals` copies every variable before Python 3.13 |

### GenericAlias and UnionType

`a` is the arguments of an alias and `u` the members of a union, or of both operands of `|`, counting
those nested inside them to a fixed depth and any substituted in; `p` is the distinct type variables
among them, or 1 if there are none. Union bounds assume hashable members, and a union inside an
alias adds its own row's cost.

| Operation | Time | Space | Notes |
|-----------|------|-------|-------|
| `alias[item]`, `GenericAlias.__getitem__(item)` | O(a·p) | O(a) | A new alias with the type variables replaced; one with no type variables raises `TypeError` |
| `alias == other`, `alias != other`, `GenericAlias.__eq__(other)`, `GenericAlias.__ne__(other)` | O(a) | O(1) | Compares the origins, then the arguments in order |
| `hash(alias)`, `GenericAlias.__hash__()` | O(a) first call; O(1) after it on 3.14+ | O(1) | 3.11-3.13 recompute it on every call; an unhashable argument raises `TypeError` |
| `alias(*args)`, `GenericAlias.__call__(*args)` | O(1) | O(1) | Plus what calling the origin costs; then stores the alias as `__orig_class__` on a result that accepts attributes |
| `alias.name`, `union.name`, `__getattribute__(name)` | O(1) | O(1) | An alias passes most names on, so `list[int].append` is `list.append`. The first read of `__parameters__` collects the type variables: O(a·p) or O(u·p) time, O(a) or O(u) space |
| `dir(alias)`, `GenericAlias.__dir__()` | As `dir(origin)` | As `dir(origin)` | The origin's names and the alias's own |
| `isinstance(obj, alias)`, `issubclass(cls, alias)`, `GenericAlias.__instancecheck__(obj)`, `GenericAlias.__subclasscheck__(cls)` | O(1) | O(1) | Raises `TypeError` |
| `*alias`, `iter(alias)`, `GenericAlias.__iter__()` | O(1) | O(1) | Yields one item, the unpacked alias `*tuple[int, str]`; it does not walk the arguments |
| `class C(alias)`, `GenericAlias.__mro_entries__(bases)` | O(1) | O(1) | `(origin,)` |
| `GenericAlias.__reduce__()` | O(1) | O(1) | Hands over the origin and the argument tuple themselves |
| `X \| Y`, `__or__(other)`, `__ror__(other)` | O(u) from Python 3.14, O(u²) before | O(u) | Drops duplicates. Before Python 3.14 each member of one operand is compared with each of the other, so adding one type to a union is O(u) on every version |
| `union[item]`, `UnionType.__getitem__(item)` | O(u·p) from Python 3.14, O(u²) before | O(u) | Replaces the type variables and joins the results, dropping duplicates |
| `union == other`, `union != other`, `UnionType.__eq__(other)`, `UnionType.__ne__(other)` | O(u) | O(1) from Python 3.14, O(u) before | Order is ignored |
| `hash(union)`, `UnionType.__hash__()` | O(u) first call; O(1) after it on 3.14+ | O(1) from Python 3.14, O(u) before | 3.11-3.13 build a `frozenset` of the members on every call |
| `repr(alias)`, `repr(union)`, `__repr__()` | O(a) or O(u) | O(a) or O(u) | |
| `alias < other`, `union < other`, `__lt__(other)`, `__le__(other)`, `__gt__(other)`, `__ge__(other)` | O(1) | O(1) | The methods return `NotImplemented`, so the operators raise `TypeError` |

### NoneType, EllipsisType and NotImplementedType

| Operation | Time | Space | Notes |
|-----------|------|-------|-------|
| `None == x`, `None != x`, `hash(None)`, `NoneType.__eq__(other)`, `NoneType.__ne__(other)`, `NoneType.__hash__()` | O(1) | O(1) | `None` equals only itself unless `x` has its own `__eq__()`; see [None](../builtins/none.md) |
| `None < x`, `None <= x`, `None > x`, `None >= x`, `NoneType.__lt__(other)`, `NoneType.__le__(other)`, `NoneType.__gt__(other)`, `NoneType.__ge__(other)` | O(1) | O(1) | The methods return `NotImplemented`, so ordering `None` against a number raises `TypeError` |
| `bool(None)`, `NoneType.__bool__()` | O(1) | O(1) | Always `False` |
| `bool(NotImplemented)`, `NotImplementedType.__bool__()` | O(1) | O(1) | Raises `TypeError` from Python 3.14; before, `True` with a `DeprecationWarning` |
| `repr(None)`, `__repr__()`, `__getattribute__(name)` | O(1) | O(1) | |
| `EllipsisType.__reduce__()`, `NotImplementedType.__reduce__()` | O(1) | O(1) | The object's name, so unpickling returns the singleton |

### Dynamic class creation

| Operation | Time | Space | Notes |
|-----------|------|-------|-------|
| `types.new_class(name, bases=(), kwds=None, exec_body=None)` | O(b + n) | O(b + n) | n = entries `exec_body` leaves in the namespace; `exec_body`, the metaclass and the MRO cost what they cost in a `class` statement |
| `types.prepare_class(name, bases=(), kwds=None)` | O(b) | O(1) | Picks the most derived metaclass and calls its `__prepare__`; copies `kwds` rather than changing it |
| `types.resolve_bases(bases)` | O(b) | O(b) | Calls `__mro_entries__` where a base defines it; returns `bases` itself when none does |
| `types.get_original_bases(cls, /)` | O(1) | O(1) | The stored `__orig_bases__`, or `__bases__`; Python 3.12+ |

### Coroutines and descriptors

| Operation | Time | Space | Notes |
|-----------|------|-------|-------|
| `types.coroutine(gen_func)` | O(k) | O(k) | Returns the same generator function with a coroutine-flagged copy of its code object; a coroutine function comes back unchanged, and any other callable is wrapped |
| `types.DynamicClassAttribute(fget=None, fset=None, fdel=None, doc=None)` | O(1) | O(1) | A `property` on instances; on the class it raises `AttributeError` so the metaclass's `__getattr__` answers, or returns itself if the getter is abstract |
| `obj.attr`, `obj.attr = value`, `del obj.attr`, `DynamicClassAttribute.__get__(instance, ownerclass=None)`, `DynamicClassAttribute.__set__(instance, value)`, `DynamicClassAttribute.__delete__(instance)` | O(1) | O(1) | Plus one call of the getter, setter or deleter; `AttributeError` when there is none |

## Checking Types

The names exist for `isinstance()` checks against types that have no builtin name. They answer a
narrower question than `callable()`: a function written in C is not a `FunctionType`.

```python
import types

def plain():
    pass

class Widget:
    def method(self):
        pass

assert isinstance(plain, types.FunctionType)          # exact type: one comparison
assert isinstance(lambda: None, types.LambdaType)     # the same type
assert isinstance(Widget().method, types.MethodType)  # a bound method
assert isinstance(Widget.__dict__['method'], types.FunctionType)  # unbound, it is a function

assert isinstance(len, types.BuiltinFunctionType)     # written in C
assert not isinstance(len, types.FunctionType)
assert callable(len) and callable(plain)

assert isinstance(None, types.NoneType)
assert isinstance(list[int], types.GenericAlias)
```

## SimpleNamespace

### Construction Copies, vars() Does Not

Building a namespace copies its entries into a dict of its own, so it does not follow the dict it
was built from. `vars()` hands back that dict itself, at no cost.

```python
import types

settings = {'host': 'localhost', 'port': 8080}
ns = types.SimpleNamespace(**settings)  # O(n) - copies the entries
settings['port'] = 9090
assert ns.port == 8080                  # the namespace has its own dict

assert vars(ns) is ns.__dict__          # O(1) - no copy
vars(ns)['debug'] = True                # so writing to it changes the namespace
assert ns.debug is True

ns.port = 443                           # O(1)
del ns.host                             # O(1)
assert ns == types.SimpleNamespace(port=443, debug=True)  # O(n)
assert ns != {'port': 443, 'debug': True}                 # a namespace never equals a dict
assert repr(ns) == 'namespace(port=443, debug=True)'      # O(n)
```

## MappingProxyType

### A Live View, Not a Copy

A proxy wraps the mapping it is given, so building one costs nothing and every later change to the
mapping shows through. The two operations that produce something new, `copy()` and `|`, return a
plain `dict`.

```python
import types

registry = {'a': 1, 'b': 2}
view = types.MappingProxyType(registry)  # O(1) - wraps, copies nothing

registry['c'] = 3
assert view['c'] == 3 and len(view) == 3     # O(1) - changes show through
assert list(view.keys()) == ['a', 'b', 'c']  # keys() is O(1); list() is O(n)

try:
    view['d'] = 4
except TypeError as error:
    assert 'does not support item assignment' in str(error)
else:
    raise AssertionError('a proxy accepted an assignment')

snapshot = view.copy()  # O(n) - a plain dict
snapshot['d'] = 4
assert 'd' not in view

merged = view | {'e': 5}  # O(n + m) - also a plain dict
assert type(merged) is dict and 'e' not in view
```

## Building Functions and Classes Dynamically

### FunctionType

A function built from an existing code object shares that code object, its globals and its
closure cells. Two functions built over the same cells see each other's writes.

```python
import types

def scale(x, factor=2):
    return x * factor

clone = types.FunctionType(scale.__code__, scale.__globals__, 'clone', (10,))  # O(c)
assert clone(3) == 30
assert clone.__code__ is scale.__code__  # shared, not copied
assert clone.__name__ == 'clone'

def counter():
    count = 0
    def bump():
        nonlocal count
        count += 1
        return count
    return bump

bump = counter()
twin = types.FunctionType(bump.__code__, bump.__globals__, closure=bump.__closure__)  # O(c)
assert bump() == 1
assert twin() == 2  # the same cell
```

### new_class

`new_class()` is the functional form of a `class` statement. It resolves `__mro_entries__` and calls
the metaclass's `__prepare__` the way the statement does, which a direct call to `type()` does not.

```python
import types

def body(ns):
    ns['greeting'] = 'hello'

Scores = types.new_class('Scores', (list[int],), exec_body=body)  # O(b + n)
assert Scores.__bases__ == (list,)            # list[int] resolved to list
assert Scores.__orig_bases__ == (list[int],)  # the original is kept
assert Scores().greeting == 'hello'

try:
    type('Scores', (list[int],), {})
except TypeError as error:
    assert 'new_class' in str(error)
else:
    raise AssertionError('type() accepted a generic alias base')

meta, ns, kwds = types.prepare_class('Plain', (), {'metaclass': type})  # O(b)
assert meta is type and ns == {} and kwds == {}

bases = (int,)
assert types.resolve_bases(bases) is bases  # O(b) - nothing to resolve, the same tuple
```

## Coroutine Adapters

`types.coroutine()` marks a generator function as awaitable. It changes the function it is given
rather than wrapping it, so the cost is paid once, at decoration.

```python
import types

def ticker():
    yield

marked = types.coroutine(ticker)  # O(k), once
assert marked is ticker           # the same function, now awaitable

async def main():
    await ticker()
    return 'done'

coro = main()
coro.send(None)  # the bare yield suspends main()
try:
    coro.send(None)
except StopIteration as stop:
    assert stop.value == 'done'
else:
    raise AssertionError('main() did not finish')
```

## Common Patterns

### Read-Only Defaults

```python
import types

_DEFAULTS = {'timeout': 30, 'retries': 3}
DEFAULTS = types.MappingProxyType(_DEFAULTS)  # O(1)

def effective(overrides):
    return DEFAULTS | overrides  # O(n + m) - a fresh dict each call

assert effective({'retries': 5}) == {'timeout': 30, 'retries': 5}
assert DEFAULTS['retries'] == 3
```

### Attribute Access over Parsed Data

```python
import json
import types

text = '{"db": {"host": "localhost", "port": 5432}, "debug": false}'
config = json.loads(text, object_hook=lambda d: types.SimpleNamespace(**d))  # O(n) per object

assert config.db.port == 5432  # O(1) per attribute
assert config.debug is False
```

## Performance Best Practices

✅ **Do**:

- Expose a dict read-only with `MappingProxyType`: O(1), and it stays current where `dict(d)` is an
  O(n) snapshot
- Use `vars(ns)` when a namespace is needed as a mapping; it is the namespace's own dict, O(1)
- Use `types.new_class()` when bases or the metaclass are only known at run time; it runs
  `__mro_entries__` and `__prepare__` the way a `class` statement does

❌ **Avoid**:

- `dict(proxy)` or `proxy.copy()` just to read; the proxy already answers lookups in O(1)
- Logging or formatting a `MethodType` bound to a large object: `repr(obj.method)` contains `repr(obj)`
- Copying a large function frame's `f_locals`, or reading it in a loop, from Python 3.13: each name is
  an O(v) scan, so `dict(frame.f_locals)` is O(v²)
- Treating a proxy as a snapshot: it follows every later change to its mapping
- Expecting a namespace built from a dict to track that dict: construction copied it

## Version Notes

- **Python 3.11+**: `types.coroutine()` copies a generator function's bytecode when it swaps the
  code object, O(k); 3.10 shares it
- **Python 3.12+**: Added `get_original_bases()`; `hash()` of a `MappingProxyType` is its mapping's
- **Python 3.13+**: Added `CapsuleType`; `SimpleNamespace` accepts a mapping or an iterable of
  pairs as a positional argument; `SimpleNamespace` and code objects support `copy.replace()`; a
  function frame's `f_locals` is a write-through proxy
- **Python 3.14+**: `UnionType` is `typing.Union`, so `typing.Union[int, str]` is an instance too;
  joining two unions is O(u), O(u²) before; `bool(NotImplemented)` raises `TypeError`
- **Python 3.15+**: Added `FrameLocalsProxyType` and `LazyImportType`; comparing a `MappingProxyType`
  with anything but a proxy, `dict`, `frozendict` or `OrderedDict` copies its dict first

## Related Modules

- **[inspect](inspect.md)** - `isfunction()`, `ismethod()` and the other predicates test against
  these types
- **[typing](typing.md)** - annotations; `list[int]` builds a `GenericAlias` and `int | str` a
  `UnionType`
- **[collections.abc](collections.abc.md)** - check for a protocol instead of a concrete type
- **[dataclasses](dataclasses.md)** - a declared record type where `SimpleNamespace` is too loose
