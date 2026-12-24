"""Tests for docs/stdlib/typing.md.

The page prices hints where they are built and read: a subscription through a
bounded cache, a union's flattening, a runtime protocol check, an annotation
evaluated at definition time or on first read, and `get_type_hints()`
resolving an object's hints on every call. Almost every claim is settled by
observation - identity, a counting `__hash__`, `__eq__` or `__repr__`, a
recording wrapper around the helper an operation calls, or a probe function
called from inside an annotation - so nothing here needs a timing tolerance.
Space claims are settled by traced allocation at sizes three orders of
magnitude apart.

Measurement scope:

* Subscription caching: `List[int]` and `Dict[str, int]` are the same object
  on a repeat, `list[int]` is not, and `List[int]` is a different object from
  `list[int]`. After 1,000 other `Dict[...]` subscriptions through the same
  cache, `List[int]` is rebuilt: equal, not identical.
* `Tuple[...]` at 10 and 100 arguments: a hit through a freshly built
  argument tuple hashes each argument once. From 3.14 a tuple's hash is kept
  on the tuple, so a hit through the very same tuple object hashes none;
  written-out subscriptions build a fresh tuple each time.
* `Literal[1, 2, 1]` keeps two values and `Annotated[int, 1, 1]` both
  metadata items.
* `Union[...]` at 10 and 100 distinct arguments, and the same doubled:
  hashes stay between p and 20p and comparisons under 20p. With every
  argument hashing to one value, comparisons reach p(p-1)/2, which is why the
  page's cost model treats hashing as O(1).
* Type-variable collection: `Callable` over 10 and 100 distinct
  objects that define `__typing_subst__` compares them v(v-1)/2 times and
  keeps all of them in `__parameters__`.
* `get_args()`: an ordinary alias returns the identical tuple on two calls;
  `Callable` at 10 and 10,000 parameters and `Annotated` at 10 and 10,000
  metadata items return a fresh result whose traced peak grows more than 20x.
* `get_type_hints()`: a string annotation calling a probe is evaluated on
  each of two calls. A class with one annotation and 10 against 10,000
  methods peaks more than 20x higher, which is the a term; a function with 10
  against 1,000 annotations peaks more than 20x higher, which is k.
* Definition time: an annotation calling a probe, compiled without this
  file's `__future__` import, on a function and on a class, calls it when
  the statement runs before 3.14 and from 3.14 not until `__annotations__`
  is read; two reads call it once in all.
* Runtime protocols: on 3.11 a check the class has already passed
  still calls `typing._get_protocol_attrs`, which returns all 40 members.
  From 3.12 that check makes no static attribute lookup on the instance and
  does not call the protocol's `__subclasshook__`, which a new subclass then
  calls once; a failing check makes between 1 and 40 lookups on each call. A data protocol of
  1 and 40 members reads every member of the instance on each check, and
  `issubclass()` against it raises `TypeError`.
* `runtime_checkable()` iterates each of 1 and 40 members once from 3.12.2
  and records the non-method ones; before that it records nothing.
  `get_protocol_members()` returns the five members of a five-member
  protocol. Defining a protocol of 10,000 members peaks more than 20x higher
  than one of 10, and from 3.12 the protocol keeps all 10,000 names.
* `ForwardRef()` at 10 and 10,000 characters calls `compile` on the string
  before 3.14 and not from 3.14, where a syntax error is not raised at
  construction. `evaluate_forward_ref()` on 3.14 visits each of 1 and 100
  arguments of the resolved type once, and runs caller code in the
  expression as written.
* `assert_never()` calls `repr()` on all 1,000 elements of a list while its
  message stays under 200 characters. `no_type_check()` on a class whose
  base defines 1,000 methods reads all 1,000.
  `get_overloads()` returns the registered variants and `clear_overloads()`
  empties them.
* A `type` statement evaluates its value on the first `__value__` read and
  not again (3.12+). `has_default()` answers without evaluating a lazy
  default (3.13+). The `evaluate_*` attributes exist exactly from 3.14.
* The rows that carry a version are checked against the running
  interpreter: each name exists from the version its row gives and not
  before.
* 3.15: `TypeForm(x)` returns `x` itself and `TypeForm[int]` is the same
  object on a repeat; `disjoint_base(cls)` returns the class with
  `__disjoint_base__` set; a `TypedDict` without `extra_items` reports
  `NoExtraItems`. `no_type_check_decorator` exists before 3.15 and not from
  it, and reading `ByteString` warns `DeprecationWarning` and the name is
  absent from `typing.__all__` from 3.15, neither before.
* Union operations at 10 and 1,000 members that count their hashes,
  comparisons and reprs: `|` with a type, a type variable, a `NewType` or
  another union of that size hashes each counting member at least once, up to
  20p hashes and 50p comparisons, p counting both sides; substitution hashes between p and 20p times; `==` against the
  same members in reverse compares between p and 4p times; `repr()` and the
  refused `class` statement show each member once. An `==` of 10,000 equal
  members allocates under 1,000 bytes from 3.14, and before it more than 20x
  what 100 members do.
* `hash()` of a union of 1,000 members hashes each of them on every call
  before 3.14 and none from 3.14. From 3.14 the first `hash()` of a
  50,000-member union takes more than 20x the second.
* `__parameters__` of a 1,000-member union reads each member once, on the
  first access, from 3.14; before it, while the alias is built. Later
  accesses read none.
* A generic class subscripted with 10 and 100 arguments returns the same
  alias on a repeat, after hashing each argument once. The list given for a
  `ParamSpec` cannot be hashed, and builds a fresh alias each time.
* `ParamSpec.__typing_subst__` checks each of 10 and 1,000 parameters once.
  `__typing_prepare_subst__` behind 10 and 1,000 other type variables
  compares against each of them, and `TypeVarTuple`'s reads each of 10 and
  1,000 arguments once.
* `Alias[arguments]` stores the very tuple it is given, of the wrong length
  included, and neither it nor `|` nor `repr()` evaluates a lazy value.
* `SupportsInt.__subclasshook__` on a class whose `__int__` is 200 and 1,600
  bases away takes more than 4x longer for 8x the depth. At 50 bases it asks
  whether the class is a `Generic` 50 times from 3.14, each a walk of the MRO,
  and never before, when it leaves an empty `__annotations__` on all 50. The timing
  shows growth with depth; the count tells linear from quadratic. A class that
  passed calls the hook once in four checks.
* Refusals: ordering unions, `P.args` or `P.kwargs` raises `TypeError` for
  all four operators, and so does subclassing a union, a type variable, a
  `NewType`, `Annotated` or `ForwardRef`.
* Every fenced Python block runs in its own subprocess, so the
  `from __future__ import annotations` block is the first statement of its
  file, and a mutated assertion in one block is asserted to fail.

Not settled here:

* `ForwardRef()` before 3.14 is priced as a call to `compile`, not as O(s)
  in its length: the parser's cost depends on the expression's grammar as
  well as its length, which is not varied. `evaluate_forward_ref()` and
  `__value__` evaluate caller code, whose cost is the e the rows name.
* The O(1) rows for markers, aliases, `cast`, `NewType`, `final`,
  `override` and `dataclass_transform` are read from Lib/typing.py in each
  released branch (3.11.14 to 3.14.2): each returns an existing object or
  sets a fixed number of attributes.
* That `Generic[...]` and `Protocol[...]` collect their type variables the
  same way as `Callable` is read from Lib/typing.py.
* The log factor of `no_type_check()` is `dir()`'s sort, read from source;
  only the count of names visited is observed.
* `clear_overloads()` being O(o) follows from clearing a dictionary of
  every registered variant; it is observed to empty the registry, not timed.
* The O(s) of comparing, hashing and showing a `ForwardRef` is the length of
  its string, read from Lib/typing.py and, from 3.14, Lib/annotationlib.py.
* Unions are measured with hashable members. Members that cannot be hashed
  are compared pairwise, both when a union is built and in `==`.
* The second `hash()` of a union is compared with the first, not across sizes.
* Substitution is measured with one type variable, and one member generic in
  it; the depth and number of generic members are not varied.
* The walk a failing `Supports*` check continues with, over registered
  classes and subclasses, is measured in tests/test_abc_complexity.py.
* Protocol inheritance depth, hint nesting depth, `Literal` over unhashable
  values, and `get_type_hints()` over more than one level of MRO are not
  varied.
* `typing.type_check_only` is listed in the official documentation but
  exists only in stub files, so no interpreter can inspect it.
"""

from __future__ import annotations

import builtins
import copy
import functools
import gc
import inspect
import operator
import pathlib
import pickle
import re
import subprocess
import sys
import textwrap
import time
import tracemalloc
import types
import typing
import warnings
from collections.abc import Callable
from typing import (
    TYPE_CHECKING,
    Any,
    Generic,
    NamedTuple,
    NewType,
    Optional,
    Protocol,
    TypedDict,
    Union,
    cast,
    get_args,
    get_origin,
    get_type_hints,
    is_typeddict,
    runtime_checkable,
)

import pytest

PAGE = pathlib.Path(__file__).parent.parent / "docs" / "stdlib" / "typing.md"
EXPECTED_BLOCKS = 9

# Documented, but absent from 3.10. Each row naming one must give its version.
ADDED_AFTER_310 = {
    "LiteralString": "3.11",
    "Never": "3.11",
    "NotRequired": "3.11",
    "Required": "3.11",
    "Self": "3.11",
    "TypeVarTuple": "3.11",
    "Unpack": "3.11",
    "assert_never": "3.11",
    "assert_type": "3.11",
    "clear_overloads": "3.11",
    "dataclass_transform": "3.11",
    "get_overloads": "3.11",
    "reveal_type": "3.11",
    "TypeAliasType": "3.12",
    "override": "3.12",
    "NoDefault": "3.13",
    "ReadOnly": "3.13",
    "TypeIs": "3.13",
    "get_protocol_members": "3.13",
    "is_protocol": "3.13",
    "evaluate_forward_ref": "3.14",
    "NoExtraItems": "3.15",
    "TypeForm": "3.15",
    "disjoint_base": "3.15",
}


def peak_bytes(func: Callable[[], Any]) -> int:
    """Peak traced allocation while func runs."""
    tracemalloc.start()
    try:
        func()
        return tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()


def quiet_peak_bytes(func: Callable[[], Any]) -> int:
    """`peak_bytes` of a warmed callable, with no collection inside the trace."""
    func()
    enabled = gc.isenabled()
    gc.collect()
    gc.disable()
    try:
        return peak_bytes(func)
    finally:
        if enabled:
            gc.enable()


def fresh_namespace(source: str, **names: Any) -> dict[str, Any]:
    """Run `source` without inheriting this file's `__future__` imports."""
    namespace: dict[str, Any] = dict(names)
    code = compile(textwrap.dedent(source), "<probe>", "exec", dont_inherit=True)
    exec(code, namespace)  # noqa: S102 - building the shape under test is the point
    return namespace


def protocol_of(members: int, *, data: bool = False) -> type:
    """A runtime-checkable protocol with `members` methods or data members."""
    names = [f"m{index}" for index in range(members)]
    if data:
        body: dict[str, object] = {"__annotations__": dict.fromkeys(names, int)}
    else:
        body = {"__annotations__": {}, **{name: (lambda self: None) for name in names}}
    bases: tuple[type, ...] = (Protocol,)  # type: ignore[assignment]
    return runtime_checkable(type("Wide", bases, body))


def record_static_lookups(monkeypatch: pytest.MonkeyPatch, target: object) -> list[str]:
    """From 3.12, record every static attribute lookup a protocol check makes on `target`."""
    visits: list[str] = []
    lookup_module = typing if hasattr(typing, "getattr_static") else inspect
    original = lookup_module.getattr_static  # type: ignore[attr-defined]

    def record(obj: object, name: str, *args: Any) -> Any:
        if obj is target:
            visits.append(name)
        return original(obj, name, *args)

    if hasattr(typing, "_lazy_load_getattr_static"):
        monkeypatch.setattr(typing, "_lazy_load_getattr_static", lambda: record)
    else:
        monkeypatch.setattr(lookup_module, "getattr_static", record)
    return visits


class TestVersionedRows:
    """Each row for a name added after 3.10 gives its version, and the version
    is the one the running interpreter agrees with."""

    def test_every_later_addition_carries_its_version(self) -> None:
        rows = [
            line for line in PAGE.read_text(encoding="utf-8").splitlines() if line.startswith("|")
        ]

        for name, version in sorted(ADDED_AFTER_310.items()):
            owning = [row for row in rows if f"typing.{name}" in row]
            assert len(owning) == 1, f"expected one row naming {name}, found {len(owning)}"
            assert version in owning[0], f"the {name} row should say {version}+: {owning[0]}"

    def test_the_additions_match_this_interpreter(self) -> None:
        current = sys.version_info[:2]
        for name, version in ADDED_AFTER_310.items():
            introduced = tuple(int(part) for part in version.split("."))
            assert hasattr(typing, name) == (current >= introduced), f"{name} on {current}"

    def test_type_parameter_members_match_their_rows(self) -> None:
        type_var = typing.TypeVar("type_var")
        param_spec = typing.ParamSpec("param_spec")

        assert hasattr(type_var, "has_default") == (sys.version_info >= (3, 13))
        assert hasattr(param_spec, "has_default") == (sys.version_info >= (3, 13))
        for name in ("evaluate_bound", "evaluate_constraints", "evaluate_default"):
            assert hasattr(type_var, name) == (sys.version_info >= (3, 14)), name
        if sys.version_info >= (3, 12):
            alias = typing.TypeAliasType("Alias", int)  # type: ignore[attr-defined]
            assert hasattr(alias, "evaluate_value") == (sys.version_info >= (3, 14))


class TestThe315Changes:
    """`TypeForm`, `disjoint_base` and `NoExtraItems` are O(1) (3.15+);
    `no_type_check_decorator` is removed in 3.15 and `ByteString` warns on
    access and leaves `__all__` there."""

    @pytest.mark.skipif(sys.version_info < (3, 15), reason="version: added in 3.15")
    def test_the_additions(self) -> None:
        names: Any = typing
        value = [1, 2]

        assert names.TypeForm(value) is value
        assert names.TypeForm[int] is names.TypeForm[int]  # through the subscription cache

        class Plain:
            pass

        assert names.disjoint_base(Plain) is Plain
        assert Plain.__disjoint_base__ is True  # type: ignore[attr-defined]

        class Open(typing.TypedDict):
            a: int

        assert Open.__extra_items__ is names.NoExtraItems  # type: ignore[attr-defined]

    def test_no_type_check_decorator_is_gone_from_3_15(self) -> None:
        assert hasattr(typing, "no_type_check_decorator") is (sys.version_info < (3, 15))

    def test_byte_string_warns_and_leaves_all_from_3_15(self) -> None:
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            typing.ByteString  # type: ignore[attr-defined]  # noqa: B018

        later = sys.version_info >= (3, 15)
        assert any(issubclass(w.category, DeprecationWarning) for w in caught) is later
        assert ("ByteString" in typing.__all__) is not later


class TestSubscriptionIsCached:
    """`List[X]`, `Dict[K, V]` | O(1): a repeat returns the alias already
    built, the cache keeps only recent entries, and the builtin generics are
    not cached.

    `typing.List` and `list` are the two sides of this comparison, so neither
    may be rewritten into the other - see the per-file ruff ignore.
    """

    def test_the_same_parameters_give_the_same_object(self) -> None:
        assert typing.List[int] is typing.List[int]
        assert typing.Dict[str, int] is typing.Dict[str, int]
        assert typing.Dict[str, typing.List[int]] is typing.Dict[str, typing.List[int]]

    def test_different_parameters_do_not(self) -> None:
        assert typing.List[int] is not typing.List[str]

    def test_the_builtin_form_is_not_cached(self) -> None:
        assert list[int] is not list[int]
        assert list[int] == list[int]

    def test_the_two_forms_are_genuinely_different_objects(self) -> None:
        """So the contrast above is not comparing a thing with itself."""
        assert typing.List[int] is not list[int]

    def test_the_cache_keeps_only_recent_subscriptions(self) -> None:
        first = typing.List[int]
        for index in range(1_000):
            typing.Dict[str, type(f"C{index}", (), {})]  # noqa: B018 - filling the cache

        again = typing.List[int]

        assert again == first
        assert again is not first, "an alias survived 1,000 later subscriptions"


class TestVariableAritySubscriptions:
    """`Tuple[...]` and `Union[...]` | O(p): a hit still hashes the arguments,
    and a union deduplicates by hashing."""

    @pytest.mark.parametrize("count", [10, 100])
    def test_a_tuple_hit_hashes_each_argument(self, count: int) -> None:
        hashes = 0

        class Meta(type):
            def __hash__(cls) -> int:
                nonlocal hashes
                hashes += 1
                return type.__hash__(cls)

        params = tuple(Meta(f"T{i}", (), {}) for i in range(count))
        alias = typing.Tuple[params]
        hashes = 0
        assert typing.Tuple[params] is alias
        assert hashes == (0 if sys.version_info >= (3, 14) else count)
        fresh = tuple(list(params))  # noqa: C414 - force a distinct, unhashed tuple
        assert fresh == params and fresh is not params
        hashes = 0
        assert typing.Tuple[fresh] is alias
        assert hashes == count

    @pytest.mark.parametrize("count", [10, 100])
    def test_collecting_type_variables_compares_each_with_those_found(self, count: int) -> None:
        """The O(v²) term of the introduction, and of the `Generic` and
        `Protocol` rows: v distinct type variables cost v(v-1)/2 comparisons."""
        comparisons = 0

        class Variable:
            def __typing_subst__(self, arg: Any) -> Any:
                return arg

            def __call__(self) -> None: ...

            def __eq__(self, other: object) -> bool:
                nonlocal comparisons
                comparisons += 1
                return self is other

            __hash__ = object.__hash__

        variables = tuple(Variable() for _ in range(count))
        alias = typing.Callable[list(variables), int]  # type: ignore[misc]

        assert alias.__parameters__ == variables  # type: ignore[attr-defined]
        assert comparisons == count * (count - 1) // 2

    @pytest.mark.parametrize("count", [10, 100])
    @pytest.mark.parametrize("duplicates", [False, True])
    def test_a_union_uses_linear_hash_work(self, count: int, duplicates: bool) -> None:
        hashes = comparisons = 0

        class Meta(type):
            def __hash__(cls) -> int:
                nonlocal hashes
                hashes += 1
                return type.__hash__(cls)

            def __eq__(cls, other: object) -> bool:
                nonlocal comparisons
                comparisons += 1
                return cls is other

        params = tuple(Meta(f"T{i}", (), {}) for i in range(count))
        result = Union[params * (2 if duplicates else 1)]
        assert get_args(result) == params
        assert count <= hashes <= 20 * count, hashes
        assert comparisons < 20 * count, comparisons

    @pytest.mark.parametrize("count", [10, 100])
    def test_colliding_hashes_are_why_hashing_is_assumed_constant(self, count: int) -> None:
        comparisons = 0

        class Meta(type):
            def __hash__(cls) -> int:
                return 1

            def __eq__(cls, other: object) -> bool:
                nonlocal comparisons
                comparisons += 1
                return cls is other

        params = tuple(Meta(f"T{i}", (), {}) for i in range(count))
        assert get_args(Union[params]) == params
        assert comparisons >= count * (count - 1) // 2


class TestUnionNormalises:
    """Unions flatten and deduplicate their arguments; from 3.14 they are the
    `X | Y` object and are not cached."""

    def test_duplicates_are_dropped(self) -> None:
        assert Union[int, str, int] == Union[int, str]
        assert len(get_args(Union[int, str, int])) == 2

    def test_nested_unions_are_flattened(self) -> None:
        assert Union[int, Union[str, float]] == Union[int, str, float]
        assert len(get_args(Union[int, str | float])) == 3

    def test_optional_is_a_union_with_none(self) -> None:
        assert Optional[int] == Union[int, None]
        assert type(None) in get_args(Optional[int])

    def test_a_single_argument_collapses(self) -> None:
        assert Union[int] is int

    def test_literal_drops_duplicate_values(self) -> None:
        assert get_args(typing.Literal[1, 2, 1]) == (1, 2)
        assert get_args(typing.Annotated[int, 1, 1]) == (int, 1, 1)

    @pytest.mark.skipif(sys.version_info >= (3, 14), reason="3.14 drops the union cache")
    def test_unions_are_cached_before_314(self) -> None:
        assert Union[int, str] is Union[int, str]

    @pytest.mark.skipif(sys.version_info < (3, 14), reason="the change lands in 3.14")
    def test_from_314_a_union_is_the_pipe_form(self) -> None:
        assert Union[int, str] == int | str
        assert type(Union[int, str]) is type(int | str)
        assert Union[int, str] is not Union[int, str]
        assert type(Optional[int]) is type(int | None)


class TestTakingAliasesApart:
    """`get_origin` | O(1); `get_args` | O(1), O(p) for `Callable` and
    `Annotated`, which build their result on each call."""

    def test_an_ordinary_alias_hands_back_its_stored_tuple(self) -> None:
        alias = typing.Dict[str, int]

        assert get_args(alias) is get_args(alias)
        assert get_args(alias) == (str, int)
        assert get_origin(alias) is dict
        assert get_origin(int) is None
        assert get_args(int) == ()

    @pytest.mark.parametrize("kind", ["callable", "annotated"])
    def test_callable_and_annotated_rebuild_their_result(self, kind: str) -> None:
        peaks = []
        for count in (10, 10_000):
            alias = (
                typing.Callable[[int] * count, str]  # type: ignore[misc]
                if kind == "callable"
                else typing.Annotated[(int, *range(count))]
            )
            first = get_args(alias)
            peaks.append(peak_bytes(lambda alias=alias: get_args(alias)))
            second = get_args(alias)
            assert first == second and first is not second
            if kind == "callable":
                assert first[0] is not second[0]
                assert len(second[0]) == count
            else:
                assert len(second) == count + 1
        assert peaks[1] > peaks[0] * 20, peaks


class TestGetTypeHints:
    """`get_type_hints` | O(k) for a function, O(k + a) for a class: nothing
    is cached, and a class's namespaces are copied along the MRO."""

    def test_it_resolves_every_annotation(self) -> None:
        def transform(rows: typing.Dict[str, typing.List[int]], limit: int) -> typing.List[int]:
            return []

        hints = get_type_hints(transform)

        assert hints["limit"] is int
        assert hints["return"] == typing.List[int]
        assert hints["rows"] == typing.Dict[str, typing.List[int]]

    def test_a_class_merges_its_whole_mro(self) -> None:
        class Base:
            base_field: int

        class Derived(Base):
            own_field: str

        assert get_type_hints(Derived) == {"base_field": int, "own_field": str}

    def test_string_annotations_are_evaluated_on_every_call(self) -> None:
        calls: list[int] = []

        def probe() -> type:
            calls.append(1)
            return int

        namespace = fresh_namespace("def later(value: 'probe()'): pass", probe=probe)

        get_type_hints(namespace["later"])
        get_type_hints(namespace["later"])

        assert len(calls) == 2

    def test_a_class_pays_for_its_methods_not_only_its_hints(self) -> None:
        peaks = []
        for methods in (10, 10_000):
            body: dict[str, object] = {"__annotations__": {"x": int}}
            body.update({f"m{index}": (lambda self: None) for index in range(methods)})
            cls = type("Wide", (), body)
            assert get_type_hints(cls) == {"x": int}
            peaks.append(peak_bytes(lambda cls=cls: get_type_hints(cls)))

        assert peaks[1] > peaks[0] * 20, f"one hint, 1,000x the methods: {peaks}"

    def test_a_function_pays_for_its_hints(self) -> None:
        peaks = []
        for count in (10, 1_000):
            parameters = ", ".join(f"a{index}: int" for index in range(count))
            function = fresh_namespace(f"def f({parameters}): pass")["f"]
            assert len(get_type_hints(function)) == count
            peaks.append(peak_bytes(lambda function=function: get_type_hints(function)))

        assert peaks[1] > peaks[0] * 20, f"100x the annotations: {peaks}"


class TestAnnotationsAndDefinitionTime:
    """Before 3.14 an annotation is evaluated when the `def` runs; from 3.14
    on the first read of `__annotations__`, and the result is kept."""

    @pytest.mark.parametrize("source", ["def f(x: probe()): return x", "class f:\n    x: probe()"])
    def test_when_an_annotation_is_evaluated(self, source: str) -> None:
        calls: list[int] = []

        def probe() -> type:
            calls.append(1)
            return int

        namespace = fresh_namespace(source, probe=probe)
        at_definition = len(calls)
        first = namespace["f"].__annotations__
        second = namespace["f"].__annotations__

        assert at_definition == (0 if sys.version_info >= (3, 14) else 1)
        assert len(calls) == 1
        assert first == second == {"x": int}

    def test_calling_checks_nothing(self) -> None:
        def transform(rows: typing.Dict[str, typing.List[int]], limit: Optional[int]) -> int:
            return 0

        assert transform("not a dict", "not an int") == 0  # type: ignore[arg-type]

    def test_type_checking_is_false_at_runtime(self) -> None:
        assert TYPE_CHECKING is False


class TestRuntimeProtocols:
    """`isinstance()` against a runtime-checkable protocol walks its m members
    on 3.11; from 3.12 a class that has passed is answered from a cache,
    while failing checks and data members still read the instance."""

    def test_a_matching_object_passes(self) -> None:
        @runtime_checkable
        class Closeable(Protocol):
            def close(self) -> None: ...

        class Handle:
            def close(self) -> None: ...

        assert isinstance(Handle(), Closeable)
        assert not isinstance(object(), Closeable)

    def test_an_unmarked_protocol_refuses(self) -> None:
        class Unmarked(Protocol):
            def close(self) -> None: ...

        with pytest.raises(TypeError, match="runtime_checkable"):
            isinstance(object(), Unmarked)  # type: ignore[misc]

    def test_it_checks_names_and_not_signatures(self) -> None:
        @runtime_checkable
        class Closeable(Protocol):
            def close(self) -> None: ...

        class WrongSignature:
            def close(self, how: str, when: int) -> None: ...

        assert isinstance(WrongSignature(), Closeable)

    @pytest.mark.skipif(sys.version_info >= (3, 12), reason="cached from 3.12")
    def test_a_passing_check_walks_every_member_before_312(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        wide = protocol_of(40)
        obj = type("Impl", (), {f"m{index}": (lambda self: None) for index in range(40)})()
        assert isinstance(obj, wide)
        walks: list[int] = []
        original = typing._get_protocol_attrs  # type: ignore[attr-defined]

        def record(cls: type) -> Any:
            attrs = original(cls)
            walks.append(len(attrs))
            return attrs

        monkeypatch.setattr(typing, "_get_protocol_attrs", record)

        assert isinstance(obj, wide)
        assert walks and all(walk == 40 for walk in walks), walks

    @pytest.mark.skipif(sys.version_info < (3, 12), reason="walks the members before 3.12")
    def test_a_class_that_passed_is_answered_from_the_cache(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        wide = protocol_of(40)
        obj = type("Impl", (), {f"m{index}": (lambda self: None) for index in range(40)})()
        assert isinstance(obj, wide)
        visits = record_static_lookups(monkeypatch, obj)
        hooks: list[type] = []
        structural_check = wide.__subclasshook__

        def record_hook(other: type) -> Any:
            hooks.append(other)
            return structural_check(other)

        monkeypatch.setattr(wide, "__subclasshook__", record_hook)

        assert isinstance(obj, wide)
        assert visits == [] and hooks == [], "the answer came from the cache"
        subclass = type("Sub", (type(obj),), {})
        assert isinstance(subclass(), wide)
        assert len(hooks) == 1, "a new class runs the structural check"

    @pytest.mark.skipif(sys.version_info < (3, 12), reason="walks the members before 3.12")
    def test_a_failing_check_reads_the_instance_every_time(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        wide = protocol_of(40)
        obj = object()
        assert not isinstance(obj, wide)
        visits = record_static_lookups(monkeypatch, obj)

        for _ in range(2):
            before = len(visits)
            assert not isinstance(obj, wide)
            assert 1 <= len(visits) - before <= 40, visits

    @pytest.mark.parametrize("count", [1, 40])
    def test_a_data_protocol_reads_every_member_each_time(
        self, count: int, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        proto = protocol_of(count, data=True)
        names = {f"m{index}" for index in range(count)}
        obj = type("Impl", (), {})()
        for name in names:
            setattr(obj, name, 1)
        assert isinstance(obj, proto)
        visits: list[str] = []
        if sys.version_info >= (3, 12):
            visits = record_static_lookups(monkeypatch, obj)
        else:

            def record_attr(target: object, name: str) -> Any:
                if target is obj and name in names:
                    visits.append(name)
                return object.__getattribute__(target, name)

            monkeypatch.setattr(type(obj), "__getattribute__", record_attr)

        assert isinstance(obj, proto)
        assert names <= set(visits)
        assert count <= len([name for name in visits if name in names]) <= 2 * count
        with pytest.raises(TypeError):
            issubclass(type(obj), proto)


class TestDeclaringProtocols:
    """`class P(Protocol)` | O(p² + m); `runtime_checkable` | O(m) from 3.12.2;
    `get_protocol_members` | O(m)."""

    def test_defining_a_protocol_pays_for_its_members(self) -> None:
        bases: tuple[type, ...] = (Protocol,)  # type: ignore[assignment]
        peaks = []
        for members in (10, 10_000):
            body = {f"m{index}": (lambda self: None) for index in range(members)}
            peaks.append(peak_bytes(lambda body=body: type("P", bases, dict(body))))
            if sys.version_info >= (3, 12):
                proto = type("P", bases, dict(body))
                assert len(proto.__protocol_attrs__) == members  # type: ignore[attr-defined]

        assert peaks[1] > peaks[0] * 20, peaks

    @pytest.mark.parametrize("count", [1, 40])
    def test_decoration_visits_each_member_from_3122(self, count: int) -> None:
        names = {f"field{i}" for i in range(count)}
        bases: tuple[type, ...] = (Protocol,)  # type: ignore[assignment]
        proto = type("Data", bases, {"__annotations__": dict.fromkeys(names, int)})
        visits: list[str] = []

        class Members(set[str]):
            def __iter__(self):  # noqa: ANN204
                for name in super().__iter__():
                    visits.append(name)
                    yield name

        if sys.version_info >= (3, 12, 2):
            proto.__protocol_attrs__ = Members(names)
        assert runtime_checkable(proto) is proto
        if sys.version_info >= (3, 12, 2):
            assert set(visits) == names and len(visits) == count
            assert proto.__non_callable_proto_members__ == names
        else:
            assert not hasattr(proto, "__non_callable_proto_members__")

    @pytest.mark.skipif(sys.version_info < (3, 13), reason="get_protocol_members is 3.13+")
    def test_the_members_can_be_read_back(self) -> None:
        wide = protocol_of(5)

        members = typing.get_protocol_members(wide)  # type: ignore[attr-defined]

        assert members == {f"m{index}" for index in range(5)}
        assert typing.is_protocol(wide) is True  # type: ignore[attr-defined]


class Member:
    """A type argument that counts how often it is hashed, compared and shown.

    `typing` accepts its instances as type arguments. Two built from one index
    are equal without being identical, so comparing them cannot stop at
    identity.
    """

    hashes = comparisons = reprs = parameter_reads = 0

    def __init__(self, index: int) -> None:
        self.index = index

    def __call__(self) -> None: ...

    def __hash__(self) -> int:
        Member.hashes += 1
        return hash(self.index)

    def __eq__(self, other: object) -> bool:
        Member.comparisons += 1
        return isinstance(other, Member) and self.index == other.index

    def __repr__(self) -> str:
        Member.reprs += 1
        return f"M{self.index}"

    @property
    def __parameters__(self) -> tuple[Any, ...]:
        Member.parameter_reads += 1
        return ()

    @classmethod
    def reset(cls) -> None:
        cls.hashes = cls.comparisons = cls.reprs = cls.parameter_reads = 0


def members(count: int, start: int = 2_000) -> tuple[Any, ...]:
    """`count` distinct members, by default starting past the small-int cache."""
    return tuple(Member(start + index) for index in range(count))


def union_of(count: int, start: int = 2_000) -> Any:
    return Union[members(count, start)]


# Annotated `Any` because these tests use them as runtime objects, not as types.
T: Any = typing.TypeVar("T")  # type: ignore[misc]
S: Any = typing.TypeVar("S")  # type: ignore[misc]
P: Any = typing.ParamSpec("P")  # type: ignore[misc]
Q: Any = typing.ParamSpec("Q")  # type: ignore[misc]
Ts: Any = typing.TypeVarTuple("Ts")  # type: ignore[misc]
UserId: Any = NewType("UserId", int)  # type: ignore[misc]
PlainAlias: Any = None
if sys.version_info >= (3, 12):
    PlainAlias = typing.TypeAliasType("PlainAlias", int)  # type: ignore[misc]


def subclass_of(base: object) -> type:
    """What `class C(base)` does, `__mro_entries__` included."""
    return types.new_class("C", (base,))  # type: ignore[arg-type]


ORDERINGS = {
    "__lt__": operator.lt,
    "__le__": operator.le,
    "__gt__": operator.gt,
    "__ge__": operator.ge,
}


def assert_unordered(first: Any, second: Any) -> None:
    for name, compare in ORDERINGS.items():
        assert getattr(first, name)(second) is NotImplemented, name
        with pytest.raises(TypeError, match="not supported between instances"):
            compare(first, second)


class TestUnionOperations:
    """The Union table: `|`, `==`, substitution, `repr()` and subclassing are
    O(p); from 3.14 a union keeps its hash and compares without allocating;
    ordering is refused."""

    @pytest.mark.parametrize("count", [10, 1_000])
    def test_pipe_flattens_and_hashes_both_sides(self, count: int) -> None:
        other = union_of(count, start=500_000)
        for build, added in (
            (lambda u: u | float, 1),
            (lambda u: float | u, 1),
            (lambda u: u | other, count),
            (lambda u: other | u, count),
            (lambda u: T | u, 1),
            (lambda u: u | T, 1),
            (lambda u: P | u, 1),
            (lambda u: UserId | u, 1),
            (lambda u: u | UserId, 1),
        ):
            union = union_of(count)
            Member.reset()
            result = build(union)
            total = count + added
            assert len(get_args(result)) == total
            counting = 2 * count if added == count else count
            assert counting <= Member.hashes <= 20 * total, Member.hashes
            assert Member.comparisons <= 50 * total, Member.comparisons

        assert get_args(Union[int, str] | Union[str, float]) == (int, str, float)

    @pytest.mark.parametrize("count", [10, 1_000])
    def test_equality_compares_each_member_once_in_any_order(self, count: int) -> None:
        union = union_of(count)
        reverse = Union[tuple(reversed(members(count)))]
        Member.reset()

        assert union == reverse
        assert count <= Member.comparisons <= 4 * count, Member.comparisons
        assert not (union != reverse)
        assert union != union_of(count + 1)

    def test_equality_allocates_only_before_314(self) -> None:
        peaks = []
        for count in (100, 10_000):
            first = union_of(count)
            second = Union[tuple(reversed(members(count)))]
            assert first is not second and first == second
            peaks.append(quiet_peak_bytes(lambda a=first, b=second: a == b))

        if sys.version_info >= (3, 14):
            assert peaks[1] < 1_000, peaks
        else:
            assert peaks[1] > peaks[0] * 20, peaks

    def test_from_314_the_hash_is_built_from_stored_member_hashes(self) -> None:
        union = union_of(1_000)
        Member.reset()

        assert hash(union) == hash(union)

        # Before 3.14 each call builds a frozenset of the members.
        assert Member.hashes == (0 if sys.version_info >= (3, 14) else 2_000)
        assert quiet_peak_bytes(lambda: hash(union)) < 1_000 or sys.version_info < (3, 14)

    @pytest.mark.timing
    @pytest.mark.skipif(sys.version_info < (3, 14), reason="version: unions keep a hash from 3.14")
    def test_from_314_a_second_hash_does_not_depend_on_the_members(self) -> None:
        def fastest(count: int, *, warm: bool) -> int:
            best = 10**12
            for _ in range(5):
                union = union_of(count)
                if warm:
                    hash(union)
                start = time.perf_counter_ns()
                hash(union)
                best = min(best, time.perf_counter_ns() - start)
            return best

        first, again = fastest(50_000, warm=False), fastest(50_000, warm=True)

        assert first > again * 20, f"first {first} ns, again {again} ns"

    def test_an_unhashable_member_makes_the_union_unhashable(self) -> None:
        with pytest.raises(TypeError, match="unhashable"):
            hash(Union[typing.Annotated[int, []], str])

    @pytest.mark.parametrize("count", [10, 1_000])
    def test_substitution_rebuilds_the_union(self, count: int) -> None:
        union = Union[(T, typing.List[T], *members(count))]
        Member.reset()

        result = union[int]

        assert get_args(result)[:2] == (int, typing.List[int])
        assert len(get_args(result)) == count + 2
        assert count <= Member.hashes <= 20 * count, Member.hashes
        collapsing: Any = Union[T, int]
        assert collapsing[int] is int
        plain: Any = Union[int, str]
        with pytest.raises(TypeError, match="not a generic class"):
            plain[int]

    def test_repr_and_subclassing_show_every_member(self) -> None:
        for count in (10, 1_000):
            union = union_of(count)
            Member.reset()
            assert repr(union).count("M") == count
            assert Member.reprs == count
            with pytest.raises(TypeError, match="Cannot subclass"):
                subclass_of(union)
            assert Member.reprs == 2 * count

    def test_arguments_are_handed_back(self) -> None:
        union = union_of(1_000)
        assert union.__args__ is union.__args__

        arguments = members(1_000, start=700_000)
        Member.reset()
        fresh = Union[arguments]
        at_build = Member.parameter_reads
        assert fresh.__parameters__ == ()
        assert Member.parameter_reads == 1_000
        assert at_build == (0 if sys.version_info >= (3, 14) else 1_000)
        assert fresh.__parameters__ == ()
        assert Member.parameter_reads == 1_000

    def test_unions_have_no_order(self) -> None:
        assert_unordered(Union[int, str], Union[int, float])

    def test_union_defines_its_methods_from_314(self) -> None:
        defined = "__class_getitem__" in getattr(Union, "__dict__", {})
        assert defined == (sys.version_info >= (3, 14))


class TestGenericSubscription:
    """`C[X, ...]` for a user's generic class | O(p), through the cache;
    `Annotated` cannot be subclassed."""

    @pytest.mark.parametrize("count", [10, 100])
    def test_a_repeat_hashes_each_argument_and_returns_the_alias(self, count: int) -> None:
        class Box(Generic[*Ts]):  # type: ignore[misc, valid-type]
            pass

        alias = Box[members(count)]  # type: ignore[misc]
        again = members(count)
        Member.reset()

        assert Box[again] is alias  # type: ignore[misc]
        assert Member.hashes == count

    def test_a_param_spec_list_bypasses_the_cache(self) -> None:
        class Call(Generic[P]):  # type: ignore[misc]
            pass

        subscript: Any = Call
        assert subscript[[int, str]] == subscript[[int, str]]
        assert subscript[[int, str]] is not subscript[[int, str]]
        assert subscript[int, str] is subscript[int, str]

    def test_the_arguments_replace_the_type_variables(self) -> None:
        class Pair(Generic[T, S]):  # type: ignore[misc]
            pass

        assert Pair.__parameters__ == (T, S)  # type: ignore[attr-defined]
        assert get_args(Pair[int, S]) == (int, S)
        partial: Any = Pair[int, S]
        assert get_args(partial[str]) == (int, str)
        with pytest.raises(TypeError, match="Too many arguments"):
            Pair[int, str, float]  # type: ignore[misc]

    def test_annotated_cannot_be_subclassed(self) -> None:
        with pytest.raises(TypeError, match="Cannot subclass"):
            subclass_of(typing.Annotated)
        special = "__class_getitem__" not in getattr(typing.Annotated, "__dict__", {})
        assert special == (sys.version_info >= (3, 13))


class TestTypeVariableOperations:
    """The dunder rows of TypeVar, ParamSpec and TypeVarTuple."""

    def test_args_and_kwargs_compare_by_their_param_spec(self) -> None:
        assert P.args is not P.args and P.kwargs is not P.kwargs
        assert P.args == P.args and not (P.args != P.args)
        assert P.kwargs == P.kwargs and not (P.kwargs != P.kwargs)
        assert P.args != Q.args and P.kwargs != Q.kwargs
        assert P.args != P.kwargs

    def test_args_and_kwargs_have_no_order(self) -> None:
        assert_unordered(P.args, Q.args)
        assert_unordered(P.kwargs, Q.kwargs)

    @pytest.mark.parametrize("variable", [T, P], ids=["TypeVar", "ParamSpec"])
    def test_pipe_builds_the_union(self, variable: Any) -> None:
        assert variable | int == Union[variable, int]
        assert int | variable == Union[int, variable]

    def test_unpacking_a_type_var_tuple_yields_one_item(self) -> None:
        assert list(Ts) == [typing.Unpack[Ts]]

    def test_repr_is_the_name(self) -> None:
        assert repr(T) == "~T" and repr(P) == "~P"
        assert repr(Ts) in ("Ts", "~Ts")
        assert (repr(P.args), repr(P.kwargs)) == ("P.args", "P.kwargs")

    @pytest.mark.parametrize("variable", [T, P, Ts], ids=["TypeVar", "ParamSpec", "TypeVarTuple"])
    def test_copies_are_the_object_and_pickles_its_name(self, variable: Any) -> None:
        assert copy.copy(variable) is variable
        assert copy.deepcopy(variable) is variable
        assert variable.__reduce__() == variable.__name__
        assert pickle.loads(pickle.dumps(variable)) is variable
        assert hasattr(variable, "__copy__") == (sys.version_info < (3, 12))
        assert hasattr(variable, "__deepcopy__") == (sys.version_info < (3, 12))
        with pytest.raises(pickle.PicklingError):
            pickle.dumps(type(variable)("nowhere"))

    def test_none_of_them_can_be_a_base(self) -> None:
        for base in (T, P, Ts, P.args, P.kwargs):
            with pytest.raises(TypeError):
                subclass_of(base)
            assert hasattr(base, "__mro_entries__") == (sys.version_info >= (3, 12))


class TestSubstitutionHooks:
    """`__typing_subst__` | O(1), O(p) for `ParamSpec`;
    `__typing_prepare_subst__` | O(v + p)."""

    @staticmethod
    def alias_with(variables: int, last: Any) -> Any:
        """Stands in for an alias whose last type variable is `last`."""
        return types.SimpleNamespace(__parameters__=(*members(variables), last))

    def test_a_type_var_returns_its_argument(self) -> None:
        argument = Member(2_000)

        assert T.__typing_subst__(argument) is argument
        assert T.__typing_subst__("Missing") == typing.ForwardRef("Missing")
        with pytest.raises(TypeError):
            Ts.__typing_subst__(argument)

    @pytest.mark.parametrize("count", [10, 1_000])
    def test_a_param_spec_checks_and_copies_each_parameter(
        self, count: int, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        checked: list[object] = []
        original = typing._type_check  # type: ignore[attr-defined]

        def record(arg: object, *args: Any, **kwargs: Any) -> Any:
            checked.append(arg)
            return original(arg, *args, **kwargs)

        monkeypatch.setattr(typing, "_type_check", record)

        parameters = [type(f"C{index}", (), {}) for index in range(count)]
        assert P.__typing_subst__(parameters) == tuple(parameters)
        assert checked == parameters
        assert P.__typing_subst__(Q) is Q
        assert P.__typing_subst__(...) is ...

    @pytest.mark.parametrize("variables", [10, 1_000])
    @pytest.mark.parametrize("name", ["T", "P", "Ts"])
    def test_preparing_searches_the_type_variables(self, name: str, variables: int) -> None:
        variable: Any = {"T": T, "P": P, "Ts": Ts}[name]
        if name == "T" and sys.version_info < (3, 13):
            assert not hasattr(variable, "__typing_prepare_subst__")
            return
        alias = self.alias_with(variables, variable)
        arguments = (*(int for _ in range(variables)), [int, str])
        Member.reset()

        prepared = variable.__typing_prepare_subst__(alias, arguments)

        assert variables <= Member.comparisons <= 2 * variables, Member.comparisons
        gathered = {"T": [int, str], "P": (int, str), "Ts": ([int, str],)}[name]
        assert prepared == (*arguments[:-1], gathered)

    @pytest.mark.parametrize("count", [10, 1_000])
    def test_a_type_var_tuple_gathers_every_argument(self, count: int) -> None:
        reads = 0

        class Argument:
            @property
            def __typing_unpacked_tuple_args__(self) -> None:
                nonlocal reads
                reads += 1

        arguments = tuple(Argument() for _ in range(count))
        alias = types.SimpleNamespace(__parameters__=(Ts,))

        assert Ts.__typing_prepare_subst__(alias, arguments) == (arguments,)
        assert reads == count

    @pytest.mark.skipif(sys.version_info < (3, 13), reason="version: defaults are 3.13+")
    def test_a_default_is_filled_in(self) -> None:
        optional: Any = typing.TypeVar("optional", default=int)  # type: ignore[call-arg]
        alias = types.SimpleNamespace(__parameters__=(T, optional))

        assert optional.__typing_prepare_subst__(alias, (str,)) == (str, int)

        class Pair(Generic[T, optional]):  # type: ignore[misc, valid-type]
            pass

        assert get_args(Pair[str]) == (str, int)  # type: ignore[misc]


class TestNewTypeOperations:
    """The NewType table: a call returns its argument, a copy is the object."""

    def test_call_returns_the_argument(self) -> None:
        value = [1, 2]
        assert UserId(value) is value  # type: ignore[arg-type]
        assert UserId.__call__(value) is value  # type: ignore[arg-type]

    def test_pipe_repr_copy_and_pickle(self) -> None:
        assert UserId | str == Union[UserId, str]  # type: ignore[operator]
        assert str | UserId == Union[str, UserId]  # type: ignore[operator]
        assert repr(UserId) == f"{__name__}.UserId"
        assert copy.copy(UserId) is UserId
        assert UserId.__reduce__() == "UserId"
        assert pickle.loads(pickle.dumps(UserId)) is UserId

    def test_subclassing_suggests_another_new_type(self) -> None:
        with pytest.raises(TypeError, match=r"NewType\('C', UserId\)"):
            subclass_of(UserId)


@pytest.mark.skipif(sys.version_info < (3, 12), reason="version: TypeAliasType is 3.12+")
class TestTypeAliasTypeOperations:
    """The dunder rows of TypeAliasType; none evaluates the alias's value."""

    @staticmethod
    def lazy(source: str) -> tuple[Any, list[int]]:
        calls: list[int] = []

        def probe() -> type:
            calls.append(1)
            return int

        return fresh_namespace(source, probe=probe)["Alias"], calls

    def test_subscription_keeps_the_argument_tuple(self) -> None:
        alias, calls = self.lazy("type Alias[X] = probe()")
        arguments = (int, str, float)

        assert alias[arguments].__args__ is arguments
        assert calls == []
        with pytest.raises(TypeError, match="Only generic type aliases"):
            PlainAlias[int]

    def test_unpacking_yields_one_item_from_314(self) -> None:
        if sys.version_info >= (3, 14):
            assert list(PlainAlias) == [typing.Unpack[PlainAlias]]  # type: ignore[call-overload]
        else:
            with pytest.raises(TypeError, match="not iterable"):
                iter(PlainAlias)  # type: ignore[call-overload]

    def test_pipe_and_repr_do_not_evaluate_the_value(self) -> None:
        alias, calls = self.lazy("type Alias = probe()")

        assert get_args(alias | str) == (alias, str)
        assert get_args(str | alias) == (str, alias)
        assert repr(alias).endswith("Alias")
        assert calls == []

    def test_pipe_keeps_an_alias_of_a_union_as_one_member(self) -> None:
        alias = typing.TypeAliasType("alias", Union[int, str])  # type: ignore[attr-defined]
        assert get_args(alias | float) == (alias, float)

    @pytest.mark.parametrize("count", [10, 1_000])
    def test_pipe_copies_the_other_unions_members(self, count: int) -> None:
        classes = tuple(type(f"C{index}", (), {}) for index in range(count))
        union = functools.reduce(operator.or_, classes)
        assert get_args(PlainAlias | union) == (PlainAlias, *classes)
        assert get_args(union | PlainAlias) == (*classes, PlainAlias)

    def test_copies_are_the_alias_and_pickles_its_name(self) -> None:
        assert copy.copy(PlainAlias) is PlainAlias
        assert PlainAlias.__reduce__() == "PlainAlias"
        assert pickle.loads(pickle.dumps(PlainAlias)) is PlainAlias


class TestForwardRefOperations:
    """The ForwardRef table: comparing, hashing and `|` evaluate nothing."""

    def test_an_undefined_name_compares_hashes_and_joins_a_union(self) -> None:
        first, second = typing.ForwardRef("Missing"), typing.ForwardRef("Missing")

        assert first is not second and first == second and hash(first) == hash(second)
        assert first != typing.ForwardRef("Other")
        assert get_args(first | int) == (first, int)
        assert get_args(int | first) == (int, first)
        assert repr(first) == "ForwardRef('Missing')"

    def test_it_cannot_be_subclassed(self) -> None:
        with pytest.raises(TypeError, match="Cannot subclass"):
            subclass_of(typing.ForwardRef)


SUPPORTS = {
    "SupportsAbs": "__abs__",
    "SupportsBytes": "__bytes__",
    "SupportsComplex": "__complex__",
    "SupportsFloat": "__float__",
    "SupportsIndex": "__index__",
    "SupportsInt": "__int__",
    "SupportsRound": "__round__",
}


class TestAbstractStubs:
    """`Supports*` and `IO` methods are abstract with empty bodies; the first
    check of a class searches its MRO, and a pass is then cached."""

    @pytest.mark.parametrize(("name", "method"), SUPPORTS.items())
    def test_supports_methods_have_empty_bodies(self, name: str, method: str) -> None:
        protocol = getattr(typing, name)
        assert protocol.__abstractmethods__ == {method}
        assert getattr(protocol, method)(None) is None

    def test_io_methods_have_empty_bodies(self) -> None:
        for cls in (typing.IO, typing.TextIO, typing.BinaryIO):
            assert cls.__enter__(None) is None  # type: ignore[arg-type, func-returns-value]
        assert typing.IO.__exit__(None, None, None, None) is None  # type: ignore[arg-type, func-returns-value]
        with open(__file__, encoding="utf-8") as file:
            assert not isinstance(file, typing.IO)

    @pytest.mark.parametrize(("name", "method"), SUPPORTS.items())
    def test_the_hook_looks_for_the_method(self, name: str, method: str) -> None:
        protocol = getattr(typing, name)
        having = type("Having", (), {method: lambda self: None})
        lacking = type("Lacking", (), {})

        assert protocol.__subclasshook__(having) is True
        assert protocol.__subclasshook__(lacking) is NotImplemented
        assert isinstance(having(), protocol) and issubclass(having, protocol)
        assert not isinstance(lacking(), protocol) and not issubclass(lacking, protocol)

    @staticmethod
    def chain(depth: int) -> type:
        """`depth` classes in a line; only the last one searched has `__int__`."""
        cls = type("Base", (), {"__int__": lambda self: 1})
        for index in range(depth):
            cls = type(f"Level{index}", (cls,), {})
        return cls

    @pytest.mark.timing
    def test_the_hook_walks_the_mro(self) -> None:
        def fastest(depth: int) -> int:
            cls = self.chain(depth)
            best = 10**12
            for _ in range(7):
                start = time.perf_counter_ns()
                assert typing.SupportsInt.__subclasshook__(cls) is True
                best = min(best, time.perf_counter_ns() - start)
            return best

        costs = [fastest(depth) for depth in (200, 1_600)]
        growth = costs[1] / costs[0]

        # 8x the depth: 8x where the walk is linear, 64x where it is quadratic.
        assert growth > 4, costs

    def test_each_class_lacking_the_method_repeats_the_walk_from_314(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        cls = self.chain(50)
        checks = 0

        def record(target: Any, bases: Any) -> bool:
            nonlocal checks
            checks += target is cls and bases is Generic
            return issubclass(target, bases)

        monkeypatch.setattr(typing, "issubclass", record, raising=False)

        assert typing.SupportsInt.__subclasshook__(cls) is True
        assert checks == (50 if sys.version_info >= (3, 14) else 0)

    def test_before_314_each_class_searched_keeps_empty_annotations(self) -> None:
        cls = self.chain(50)

        def stored() -> list[Any]:
            found = [vars(base).get("__annotations__") for base in cls.__mro__]
            return [annotations for annotations in found if annotations is not None]

        assert stored() == []
        assert typing.SupportsInt.__subclasshook__(cls) is True
        assert stored() == ([] if sys.version_info >= (3, 14) else [{}] * 50)

    def test_a_class_that_passed_is_not_searched_again(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        cls = self.chain(1)
        protocol: Any = typing.SupportsInt
        hooks: list[type] = []
        structural_check = typing.SupportsInt.__subclasshook__

        def record(other: type) -> Any:
            hooks.append(other)
            return structural_check(other)

        monkeypatch.setattr(typing.SupportsInt, "__subclasshook__", record)

        for _ in range(2):
            assert isinstance(cls(), protocol)
            assert issubclass(cls, protocol)
        assert hooks == [cls]


class TestAliasesAtRuntime:
    """Unparameterized aliases work with `isinstance()`; parameterized ones
    raise `TypeError`."""

    def test_bare_aliases_check_and_parameterized_ones_raise(self) -> None:
        assert isinstance([], typing.List)
        assert isinstance({}, typing.Mapping)
        for obj, alias in (([], typing.List[int]), ({}, typing.Mapping[str, int])):
            with pytest.raises(TypeError):
                isinstance(obj, alias)  # type: ignore[arg-type]
        assert get_origin(typing.TypeGuard[int]) is typing.TypeGuard


class TestDeclaringTypes:
    """`NamedTuple`, `TypedDict` | O(k); `NewType` returns its argument;
    `TypeVar` keeps its c constraints."""

    class Point(NamedTuple):
        x: float
        y: float

    class Config(TypedDict):
        name: str
        retries: int

    def test_a_named_tuple_is_a_tuple(self) -> None:
        point = self.Point(1.0, 2.0)

        assert point.x == 1.0
        assert isinstance(point, tuple)
        assert tuple(point) == (1.0, 2.0)

    def test_a_typed_dict_counts_inherited_fields(self) -> None:
        class Extended(self.Config):  # type: ignore[name-defined, misc]
            timeout: float

        assert is_typeddict(self.Config) is True
        assert is_typeddict(self.Point) is False
        assert set(Extended.__annotations__) == {"name", "retries", "timeout"}

    def test_new_type_returns_its_argument(self) -> None:
        UserId = NewType("UserId", int)
        value = 7

        assert UserId(value) is value
        assert UserId.__supertype__ is int  # type: ignore[attr-defined]

    def test_a_type_var_keeps_its_constraints(self) -> None:
        constrained = typing.TypeVar("constrained", int, str, bytes)

        assert constrained.__constraints__ == (int, str, bytes)

    def test_param_spec_args_and_kwargs(self) -> None:
        spec = typing.ParamSpec("spec")

        assert isinstance(spec.args, typing.ParamSpecArgs)
        assert isinstance(spec.kwargs, typing.ParamSpecKwargs)
        assert spec.args.__origin__ is spec


class TestLazyTypeParameterValues:
    """A `type` statement evaluates its value on the first read and keeps it;
    `has_default()` does not evaluate a lazy default."""

    @pytest.mark.skipif(sys.version_info < (3, 12), reason="the type statement is 3.12+")
    def test_an_alias_value_is_evaluated_once_on_first_read(self) -> None:
        calls: list[int] = []

        def probe() -> type:
            calls.append(1)
            return int

        alias = fresh_namespace("type Alias = probe()", probe=probe)["Alias"]
        before = len(calls)

        assert alias.__value__ is alias.__value__ is int
        assert (before, len(calls)) == (0, 1)

    @pytest.mark.skipif(sys.version_info < (3, 13), reason="type parameter defaults are 3.13+")
    def test_has_default_does_not_evaluate_the_default(self) -> None:
        calls: list[int] = []

        def probe() -> type:
            calls.append(1)
            return int

        function = fresh_namespace("def f[T = probe()](): pass", probe=probe)["f"]
        parameter = function.__type_params__[0]

        assert parameter.has_default() is True
        assert calls == []
        assert parameter.__default__ is int
        assert len(calls) == 1


class TestForwardReferences:
    """`ForwardRef(arg)` compiles `arg` before 3.14 and keeps the string from
    3.14; `evaluate_forward_ref` | O(e + t)."""

    @pytest.mark.parametrize("count", [10, 10_000])
    def test_construction_compiles_before_314(
        self, count: int, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        compiled = []
        original = builtins.compile

        def record(source: Any, *args: Any, **kwargs: Any) -> Any:
            compiled.append(source)
            return original(source, *args, **kwargs)

        monkeypatch.setattr(builtins, "compile", record)
        source = "T" * count
        ref = typing.ForwardRef(source)
        assert ref.__forward_arg__ is source
        assert compiled == ([source] if sys.version_info < (3, 14) else [])
        if sys.version_info < (3, 14):
            with pytest.raises(SyntaxError):
                typing.ForwardRef("int[")
        else:
            assert typing.ForwardRef("int[").__forward_arg__ == "int["

    @pytest.mark.skipif(sys.version_info < (3, 14), reason="evaluate_forward_ref is 3.14+")
    @pytest.mark.parametrize("count", [1, 100])
    def test_evaluation_walks_the_resolved_type(
        self, count: int, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        original = typing._eval_type  # type: ignore[attr-defined]
        visits = 0

        def record(value: Any, *args: Any, **kwargs: Any) -> Any:
            nonlocal visits
            if value is int:
                visits += 1
            return original(value, *args, **kwargs)

        monkeypatch.setattr(typing, "_eval_type", record)
        alias = tuple[(int,) * count]
        result = typing.evaluate_forward_ref(  # type: ignore[attr-defined]
            typing.ForwardRef("Alias"),
            globals={"Alias": alias},
            # typeshed declares a heterogeneous 3-tuple here; CPython iterates
            # any tuple of type params, so the empty tuple is valid.
            type_params=(),  # pyright: ignore[reportArgumentType]
        )
        assert result == alias
        assert visits == count

    @pytest.mark.skipif(sys.version_info < (3, 14), reason="evaluate_forward_ref is 3.14+")
    def test_evaluation_runs_the_expression_as_written(self) -> None:
        work: list[int] = []

        def resolve() -> type:
            work.extend(range(100))
            return int

        result = typing.evaluate_forward_ref(  # type: ignore[attr-defined]
            typing.ForwardRef("resolve()"),
            globals={"resolve": resolve},
            type_params=(),  # pyright: ignore[reportArgumentType]
        )

        assert result is int
        assert len(work) == 100


class TestHelpers:
    """`cast` returns its argument; `assert_never` | O(r) builds the whole
    repr; `no_type_check` visits inherited names; the overload
    registry is per process."""

    def test_cast_returns_the_same_object_unexamined(self) -> None:
        values = [1, 2, 3]

        assert cast(typing.List[str], values) is values
        assert cast("anything at all", values) is values  # type: ignore[misc]

    def test_assert_never_builds_the_whole_repr_before_cutting_it(self) -> None:
        reprs = 0

        class Counted:
            def __repr__(self) -> str:
                nonlocal reprs
                reprs += 1
                return "c"

        with pytest.raises(AssertionError) as caught:
            typing.assert_never([Counted() for _ in range(1_000)])  # type: ignore[arg-type]

        assert reprs == 1_000
        assert len(str(caught.value)) < 200

    def test_no_type_check_visits_inherited_names(self) -> None:
        reads: list[str] = []

        class Meta(type):
            def __getattribute__(cls, name: str) -> Any:
                if name.startswith("inherited"):
                    reads.append(name)
                return type.__getattribute__(cls, name)

        methods = {f"inherited{index}": (lambda self: None) for index in range(1_000)}
        base = Meta("Base", (), methods)

        class Child(base):  # type: ignore[valid-type, misc]
            def own(self) -> None: ...

        assert typing.no_type_check(Child) is Child
        assert Child.own.__no_type_check__ is True  # type: ignore[attr-defined]
        assert len(reads) == 1_000

    def test_overloads_are_registered(self) -> None:
        namespace = fresh_namespace(
            """
            from typing import overload

            @overload
            def f(x: int) -> int: ...
            @overload
            def f(x: str) -> str: ...
            def f(x):
                return x
            """
        )
        assert len(typing.get_overloads(namespace["f"])) == 2  # type: ignore[attr-defined]
        typing.clear_overloads()  # type: ignore[attr-defined]
        assert typing.get_overloads(namespace["f"]) == []  # type: ignore[attr-defined]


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
    """Each block runs in its own subprocess, so the `__future__` import is
    the first statement of its file, and asserts its own result."""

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
        line, source = next((n, s) for n, s in _blocks() if "UserId(value) is value" in s)
        mutated = source.replace("UserId(value) is value", "UserId(value) is not value", 1)

        assert mutated != source, f"the mutation matched nothing in {PAGE.name}:{line}"
        assert _run_block(mutated, tmp_path).returncode != 0
