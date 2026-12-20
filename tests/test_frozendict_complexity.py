"""Tests for docs/builtins/frozendict.md.

`frozendict` is new in Python 3.15, so the whole module skips on earlier
versions. The page prices it as the same hash table as `dict` with the mutating
operations taken away; the rows that differ from `dict` are the ones that hand
back an existing object, the cached hash and `|=`. Those are settled by
identity and by counting calls, which need no tolerance. The lookup rows are
held flat by a timing test over a hundredfold size step. The dunder methods -
the refused orderings and `__ror__()`, `iter()`, `repr()`, `__sizeof__()`,
`__getnewargs__()` and `frozendict[...]` - are covered too.

Measurement scope:

* `frozendict(fd)` and `fd.copy()` are asserted to return `fd` itself for an
  exact frozendict; an instance of a subclass is asserted to come back as a
  new, equal object, which is the O(n) copy.
* `hash(fd)` is a counting `__hash__` on 200 values and 200 keys, counted
  separately: the first call hashes the values 200 times and no key (the keys' hashes are stored), and a
  second call hashes nothing. A list value is asserted to build and to raise
  `TypeError` only at `hash()`. Two frozendicts with the same items in
  opposite orders are asserted equal with equal hashes.
* Equality is a counting `__eq__` on the values: 200 comparisons between
  frozendicts of 200 equal items whose values are distinct objects, none
  when the lengths differ. A frozendict
  is asserted equal to a `dict` with the same items.
* Colliding keys (one shared hash) are a counting `__eq__`: looking up a
  missing key in a frozendict of 300 of them compares it with all 300, which
  is the O(n) worst case.
* `fd | other` is asserted to give a frozendict, `dict | fd` a dict, and a
  list operand `TypeError`. `frozendict.__or__()` refuses a
  `MappingProxyType` and an object with its own `__ror__`, and `|` then
  gives that object's `__ror__()` result (a frozendict for the proxy, 42 for
  the other); a frozendict subclass overriding `__ror__` answers
  `fd | sub` first. `fd |= other` is asserted to rebind the name to a
  new object and leave the original unchanged. That k such steps cost O(k^2)
  is settled by observation and allocation: every step returns a new object
  equal to the mapping of all items accumulated so far, and one `|=` adding a single item to 100,000
  items allocates more than 20x what it does on 1,000.
* Building from a dict of 200,000 int keys with all but 10 deleted, merging
  a 10-item frozendict with it by `|`, and `__ror__()` with it as `other`
  are each timed against the same operation on a fresh dict of the same 10
  and must cost more than 50x (locally hundreds or more).
* `fromkeys` is asserted to give a frozendict whose values are one object.
* `fd[key]`, `key in fd`, `fd.get()` and `len(fd)` are timed on frozendicts
  of 1,000 and 100,000 int keys and must stay under 5x apart.
* The views are asserted to wrap an equal mapping (`.mapping`) and, by a
  `tracemalloc` peak under 10 KB for all three over 100,000 items, not to
  copy it, and `reversed()` to give reverse insertion order. Assignment and
  deletion are asserted to raise `TypeError`, and `update`, `pop`,
  `setdefault`, `clear` and `popitem` to be absent.
* A frozendict subclass on the left of `|` is asserted to give a frozendict,
  and a dict subclass a dict.
* Each dunder named beside an operator in the frozendict table is called
  directly and asserted to give the operator's result on operands the
  operator handles itself; where the dunder refuses an operand, the refusal
  is asserted separately. Each dunder the audit
  gates on the page is asserted to be covered by its own `frozendict.__x__(`
  mention and by nothing else.
* `__lt__`, `__le__`, `__gt__` and `__ge__` return `NotImplemented` against a
  frozendict, a dict and a list, `<` between two frozendicts raises
  `TypeError`, and on two 1,000-item frozendicts of counted keys and values
  they hash and compare nothing. `__lt__()` between two frozendicts costs
  under x5 for 100x the items (1,000 and 100,000 int keys from 2,000 up).
* `__ror__()` returns `NotImplemented` for a list, a list of pairs, an int and
  a `MappingProxyType`, and `[] | fd` raises `TypeError`. With a dict `other`
  and with a frozendict `other`, each leading with a key `fd` lacks, it
  returns a result of `other | fd`'s type with `other | fd`'s items in its
  key order, and leaves both operands unchanged. On a 100,000-item
  frozendict, refusing an int traces under 1/1,000 of its size while a dict
  `other` traces over half of it, and refusing costs under x5 for 100x the
  items.
* `iter(fd)` and `reversed(fd)` cost under x5 for 100x the items, and each
  traces under 1,000 bytes on 100,000 keys.
* `repr()` of 1,000 keys and 1,000 values, each with a distinct
  five-character repr, calls each one's `__repr__` exactly once and gives
  exactly `frozendict({K0000: V0000, ...})` with every pair in order, and `str()` and `frozendict.__repr__()` give
  the same text. A frozendict whose one value has a 10,000,000-character
  repr traces between one and four times the whole result's length in bytes.
  `__sizeof__()` and `sys.getsizeof()` give the same size for ten
  one-character values as for ten 1,000,000-character ones, and for ten
  short keys as for ten 1,000,000-character ones, and over 100x that for a
  100,000-key table; both cost under x5 for 100x the items.
* `__getnewargs__()` returns a one-tuple holding a new dict equal to `fd`,
  and its traced peak on 100,000 items is over 20x that on 1,000. Pickling
  with the default protocol is asserted to call it once (through a subclass
  that counts) and to round-trip an equal frozendict, and an exact
  frozendict's `__reduce_ex__()` to carry `(frozendict, dict)` as its
  arguments; protocols 0 and 1 are not run.
  `frozendict[str, int]` is a `types.GenericAlias` equal to
  `frozendict.__class_getitem__((str, int))`.
* Every fenced Python block runs in its own subprocess, and a mutated
  assertion in one of them is asserted to fail.

Not settled here:

* That construction, `dict(fd)`, iteration and equality are linear rather
  than worse is read from Objects/dictobject.c (one insertion or one
  comparison per item), not timed.
* Key hashing and comparison are treated as O(1); a costly `__hash__` or
  `__eq__` is outside the bounds.
* `|` with an empty operand can return the other operand itself
  (`frozendict_or()` in Objects/dictobject.c); O(n + m) is an upper bound
  there, and the shortcut is not pinned.
* The `repr()` row's O(w) time follows from Objects/dictobject.c
  (`frozendict_repr()` formats the dict repr once, appending each key's and
  value's text to one Unicode writer, then wraps it); the tests count the
  reprs called and trace the peak of one long result, but do not time it.
  The O(n + m) of `__ror__()` with a dict or frozendict `other` is the
  `fd | other` row's, reached with the operands swapped, and is not timed
  separately.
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
import types
from collections.abc import Callable
from typing import Any

import pytest

from scripts import audit_documentation as audit

if sys.version_info < (3, 15):
    pytest.skip("version: frozendict is new in Python 3.15", allow_module_level=True)

PAGE = pathlib.Path(__file__).parent.parent / "docs" / "builtins" / "frozendict.md"
EXPECTED_BLOCKS = 4

frozendict: Any = __import__("builtins").frozendict


def best_ns(func: Callable[[], Any], repeats: int = 7, inner: int = 1000) -> float:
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


class Counted:
    """A hashable value that counts its `__hash__` and `__eq__` calls."""

    hashes = 0
    comparisons = 0

    def __init__(self, value: int) -> None:
        self.value = value

    def __hash__(self) -> int:
        type(self).hashes += 1
        return hash(self.value)

    def __eq__(self, other: object) -> bool:
        type(self).comparisons += 1
        return isinstance(other, Counted) and self.value == other.value


class Colliding:
    """A key whose hash collides with every other instance."""

    comparisons = 0

    def __init__(self, value: int) -> None:
        self.value = value

    def __hash__(self) -> int:
        return 7

    def __eq__(self, other: object) -> bool:
        type(self).comparisons += 1
        return isinstance(other, Colliding) and self.value == other.value


class TestConstruction:
    def test_from_a_mapping_an_iterable_and_keywords(self) -> None:
        assert frozendict({"a": 1}, b=2) == {"a": 1, "b": 2}
        assert frozendict([("a", 1), ("b", 2)]) == {"a": 1, "b": 2}
        assert frozendict() == {}

    def test_a_repeated_key_keeps_the_last_value(self) -> None:
        assert frozendict([("a", 1), ("a", 2)]) == {"a": 2}

    def test_an_exact_frozendict_is_returned_as_is(self) -> None:
        fd = frozendict(a=1)
        assert frozendict(fd) is fd
        assert fd.copy() is fd

    def test_a_subclass_instance_is_copied(self) -> None:
        class Sub(frozendict):  # type: ignore[misc, valid-type]
            pass

        sub = Sub(a=1)
        copied = sub.copy()
        assert copied is not sub and copied == sub
        assert frozendict(sub) is not sub

    def test_fromkeys_shares_one_value_object(self) -> None:
        marker = object()
        fd = frozendict.fromkeys(["x", "y"], marker)
        assert type(fd) is frozendict
        assert fd["x"] is marker and fd["y"] is marker
        assert frozendict.fromkeys("ab") == {"a": None, "b": None}

    def test_dict_of_it_is_an_independent_dict(self) -> None:
        fd = frozendict(a=1)
        mutable = dict(fd)
        mutable["b"] = 2
        assert type(mutable) is dict and fd == {"a": 1}


@pytest.mark.timing
@pytest.mark.parametrize("operation", ["construct", "or", "ror"])
def test_a_sparse_dict_operand_costs_its_former_size(operation: str) -> None:
    sparse = {i: i for i in range(200_000)}
    for i in range(10, 200_000):
        del sparse[i]
    fresh = {i: i for i in range(10)}
    fd = frozendict({-i: i for i in range(1, 11)})
    run: Callable[[dict[int, int]], Any] = {
        "construct": frozendict,
        "or": lambda other: fd | other,
        "ror": lambda other: vars(frozendict)["__ror__"](fd, other),
    }[operation]
    expected = {
        "construct": fresh,
        "or": {**fd, **fresh},
        "ror": {**fresh, **fd},
    }[operation]
    sparse_ns = best_ns(lambda: run(sparse), inner=3)
    fresh_ns = best_ns(lambda: run(fresh), inner=3)
    assert sparse_ns > fresh_ns * 50, f"{operation}: {fresh_ns:.0f}ns vs {sparse_ns:.0f}ns"
    assert list(run(sparse).items()) == list(run(fresh).items()) == list(expected.items())


class TestHash:
    def test_values_are_hashed_once_and_keys_not_at_all(self) -> None:
        class Key(Counted):
            hashes = 0

        class Value(Counted):
            hashes = 0

        fd = frozendict({Key(i): Value(-i) for i in range(200)})
        Key.hashes = Value.hashes = 0
        first = hash(fd)
        assert Key.hashes == 0, "the keys' hashes are stored, not recomputed"
        assert Value.hashes == 200, "the first hash() hashes each value"
        Value.hashes = 0
        assert hash(fd) == first
        assert Key.hashes == 0 and Value.hashes == 0, "a second hash() reads the cached value"

    def test_an_unhashable_value_fails_at_hash_time(self) -> None:
        fd = frozendict(tags=["a"])
        with pytest.raises(TypeError, match="unhashable"):
            hash(fd)

    def test_order_does_not_change_the_hash(self) -> None:
        a = frozendict((i, i) for i in range(100))
        b = frozendict((i, i) for i in reversed(range(100)))
        assert list(a) != list(b)
        assert a == b and hash(a) == hash(b)


class TestEquality:
    def test_equal_frozendicts_of_distinct_values_compare_every_value(self) -> None:
        left = frozendict((i, Counted(i)) for i in range(200))
        right = frozendict((i, Counted(i)) for i in range(200))
        Counted.comparisons = 0
        assert left == right
        assert Counted.comparisons == 200

    def test_different_lengths_compare_nothing(self) -> None:
        left = frozendict((i, Counted(i)) for i in range(200))
        right = frozendict((i, Counted(i)) for i in range(199))
        Counted.comparisons = 0
        assert left != right
        assert Counted.comparisons == 0

    def test_equal_to_a_dict_with_the_same_items(self) -> None:
        assert frozendict(x=1, y=2) == {"y": 2, "x": 1}

    def test_colliding_keys_make_a_lookup_linear(self) -> None:
        fd = frozendict((Colliding(i), i) for i in range(300))
        Colliding.comparisons = 0
        assert Colliding(-1) not in fd
        assert Colliding.comparisons == 300


class TestMerge:
    def test_result_types(self) -> None:
        fd = frozendict(a=1)
        assert type(fd | {"b": 2}) is frozendict
        assert type({"b": 2} | fd) is dict
        with pytest.raises(TypeError):
            _ = fd | [("b", 2)]

    def test_any_other_operand_is_left_to_its_ror(self) -> None:
        class Answers:
            def __ror__(self, other: object) -> int:
                return 42

        fd = frozendict(a=1)
        proxy = types.MappingProxyType({"b": 2})

        assert frozendict.__or__(fd, proxy) is NotImplemented
        assert frozendict.__or__(fd, Answers()) is NotImplemented
        assert fd | Answers() == 42

        class Overrides(frozendict):  # type: ignore[misc, valid-type]
            def __ror__(self, other: object) -> int:
                return 42

        sub = Overrides(b=2)
        accepted = frozendict.__or__(fd, sub)
        assert type(accepted) is frozendict and accepted == {"a": 1, "b": 2}
        assert fd | sub == 42, "the subclass's __ror__ answers before frozendict.__or__"
        merged = fd | proxy
        assert type(merged) is frozendict and merged == {"a": 1, "b": 2}

    def test_a_subclass_on_the_left_keeps_its_family(self) -> None:
        class FrozenSub(frozendict):  # type: ignore[misc, valid-type]
            pass

        class DictSub(dict[str, int]):
            pass

        assert isinstance(FrozenSub(a=1) | {"b": 2}, frozendict)
        assert isinstance(DictSub(a=1) | frozendict(b=2), dict)

    def test_in_place_merge_rebinds(self) -> None:
        original = frozendict(a=1)
        current = original
        current |= {"b": 2}
        assert current is not original
        assert original == {"a": 1} and current == {"a": 1, "b": 2}

    def test_each_merge_step_rebuilds_everything_so_far(self) -> None:
        current = frozendict()
        seen: list[Any] = []
        for i in range(50):
            previous = current
            current |= {i: i}
            assert current is not previous
            assert current == {j: j for j in range(i + 1)}, "step i holds every item so far"
            seen.append(current)
        assert len({id(item) for item in seen}) == 50

    def test_each_merge_step_allocates_the_whole_result(self) -> None:
        def allocated(size: int) -> int:
            current = frozendict((i, i) for i in range(size))
            tracemalloc.start()
            try:
                current |= {-1: -1}
                return tracemalloc.get_traced_memory()[1]
            finally:
                tracemalloc.stop()

        small, large = allocated(1_000), allocated(100_000)
        assert large > small * 20, f"{small} bytes vs {large} bytes for one added item"


class TestReadOnly:
    def test_assignment_and_deletion_raise(self) -> None:
        fd = frozendict(a=1)
        with pytest.raises(TypeError):
            fd["a"] = 2  # type: ignore[index]
        with pytest.raises(TypeError):
            del fd["a"]  # type: ignore[attr-defined]

    @pytest.mark.parametrize("name", ["update", "pop", "setdefault", "clear", "popitem"])
    def test_no_mutating_methods(self, name: str) -> None:
        assert not hasattr(frozendict, name)

    def test_views_are_views(self) -> None:
        fd = frozendict(a=1, b=2)
        for view in (fd.keys(), fd.values(), fd.items()):
            assert view.mapping == fd  # type: ignore[attr-defined]
        large = frozendict((i, i) for i in range(100_000))
        tracemalloc.start()
        try:
            views = (large.keys(), large.values(), large.items())
            peak = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
        assert peak < 10_000, f"three views of 100,000 items allocated {peak} bytes"
        assert all(len(view) == 100_000 for view in views)
        assert list(reversed(fd)) == ["b", "a"]
        assert fd.get("missing", 0) == 0
        with pytest.raises(KeyError):
            fd["missing"]


@pytest.mark.timing
@pytest.mark.parametrize("operation", ["getitem", "contains", "get", "len"])
def test_lookups_do_not_grow_with_size(operation: str) -> None:
    def op(fd: Any, key: int) -> Callable[[], Any]:
        return {
            "getitem": lambda: fd[key],
            "contains": lambda: key in fd,
            "get": lambda: fd.get(key),
            "len": lambda: len(fd),
        }[operation]

    small = frozendict((i, i) for i in range(1_000))
    large = frozendict((i, i) for i in range(100_000))
    small_ns = best_ns(op(small, 999))
    large_ns = best_ns(op(large, 99_999))
    assert large_ns < small_ns * 5, f"{operation}: {small_ns:.0f}ns vs {large_ns:.0f}ns"


def peak_bytes(func: Callable[[], Any]) -> int:
    """Peak traced allocation while func runs, after one untraced warm-up call."""
    func()
    tracemalloc.start()
    try:
        func()
        return tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()


def int_frozendict(size: int) -> Any:
    """`size` int keys from 2,000 up, clear of the small-int cache."""
    return frozendict({i: i for i in range(2_000, 2_000 + size)})


ORDERINGS = {name: vars(frozendict)[name] for name in ("__lt__", "__le__", "__gt__", "__ge__")}
ROR = vars(frozendict)["__ror__"]
SIZES = (1_000, 100_000)


class TestTheOperatorDundersAreTheOperators:
    """Each dunder named beside an operator in the frozendict table does what the
    operator does, on operands the operator handles without falling back."""

    def test_item_access_membership_length_and_hash(self) -> None:
        fd = frozendict(a=1, b=2)

        assert frozendict.__getitem__(fd, "b") == fd["b"] == 2
        assert frozendict.__contains__(fd, "a") is ("a" in fd) is True
        assert frozendict.__contains__(fd, "z") is ("z" in fd) is False
        assert frozendict.__len__(fd) == len(fd) == 2
        assert frozendict.__hash__(fd) == hash(fd)
        with pytest.raises(KeyError):
            frozendict.__getitem__(fd, "z")

    def test_merging_iteration_and_equality(self) -> None:
        fd = frozendict(a=1, b=2)

        merged = frozendict.__or__(fd, {"c": 3})
        assert type(merged) is frozendict and merged == fd | {"c": 3}
        assert frozendict.__or__(fd, [("c", 3)]) is NotImplemented
        assert list(frozendict.__iter__(fd)) == list(fd) == ["a", "b"]
        assert list(frozendict.__reversed__(fd)) == list(reversed(fd)) == ["b", "a"]
        for other in ({"b": 2, "a": 1}, frozendict(a=1), {"a": 1, "b": 3}):
            assert frozendict.__eq__(fd, other) is (fd == other)
            assert frozendict.__ne__(fd, other) is (fd != other)
        assert frozendict.__eq__(fd, {"b": 2, "a": 1}) is True
        assert frozendict.__ne__(fd, frozendict(a=1)) is True
        assert frozendict.__eq__(fd, frozendict(a=1)) is False
        assert frozendict.__ne__(fd, {"b": 2, "a": 1}) is False
        assert frozendict.__eq__(fd, [("a", 1)]) is NotImplemented
        assert frozendict.__ne__(fd, [("a", 1)]) is NotImplemented


class TestOrderingIsRefused:
    """`fd < other` and the other orderings | O(1): the methods return
    `NotImplemented`, so `<` between two frozendicts raises `TypeError`. Two 1,000-item
    frozendicts of counted keys and values are compared: no key or value is
    hashed or compared, and `__lt__()` on 100x the items is held under x5 in
    time."""

    @pytest.mark.parametrize("name", list(ORDERINGS))
    def test_each_ordering_returns_not_implemented(self, name: str) -> None:
        fd = frozendict(a=1)

        for other in (frozendict(a=1), {"a": 1}, [("a", 1)]):
            assert ORDERINGS[name](fd, other) is NotImplemented

    def test_ordering_two_frozendicts_raises(self) -> None:
        with pytest.raises(TypeError, match="'<' not supported"):
            _ = frozendict(a=1) < frozendict(a=2)

    @pytest.mark.parametrize("name", list(ORDERINGS))
    def test_ordering_hashes_and_compares_no_item(self, name: str) -> None:
        left = frozendict({Counted(i): Counted(i) for i in range(1_000)})
        right = frozendict({Counted(i): Counted(i) for i in range(1_000)})
        Counted.hashes = Counted.comparisons = 0

        assert ORDERINGS[name](left, right) is NotImplemented
        assert Counted.hashes == 0 and Counted.comparisons == 0

    @pytest.mark.timing
    def test_lt_does_not_scale_with_the_frozendicts(self) -> None:
        small, large = (int_frozendict(size) for size in SIZES)
        small_twin, large_twin = (int_frozendict(size) for size in SIZES)
        less = ORDERINGS["__lt__"]

        small_ns = best_ns(lambda: less(small, small_twin), inner=10_000)
        large_ns = best_ns(lambda: less(large, large_twin), inner=10_000)

        assert large_ns < small_ns * 5, f"{small_ns:.0f}ns vs {large_ns:.0f}ns on 100x"


class TestReflectedOr:
    """`frozendict.__ror__(other)` | O(1), O(n + m) when `other` is a dict or
    frozendict: returns `NotImplemented` for any other `other`, so `[] | fd`
    raises `TypeError`, and otherwise returns `other | fd`.

    The refusal is held under 1/1,000 of a 100,000-item frozendict's size in
    traced allocation, against a dict `other`, which allocates the whole
    table, and its time is held under x5 for 100x the items."""

    def test_anything_but_a_dict_or_frozendict_is_refused(self) -> None:
        fd = frozendict(a=1)

        for other in ([], [("b", 2)], 5, types.MappingProxyType({"b": 2})):
            assert ROR(fd, other) is NotImplemented
        with pytest.raises(TypeError, match="unsupported operand"):
            _ = [] | fd

    @pytest.mark.parametrize("kind", [dict, frozendict], ids=["dict", "frozendict"])
    def test_a_mapping_other_gives_other_or_fd(self, kind: Any) -> None:
        fd = frozendict(a=1, b=2)
        other = kind({"z": 9, "a": 0})

        result = ROR(fd, other)

        assert type(result) is type(other | fd) is kind
        assert list(result.items()) == list((other | fd).items()) == [("z", 9), ("a", 1), ("b", 2)]
        assert result is not other and result is not fd
        assert other == {"z": 9, "a": 0} and fd == {"a": 1, "b": 2}

    def test_the_refusal_allocates_far_less_than_the_frozendict(self) -> None:
        fd = int_frozendict(SIZES[1])
        size = sys.getsizeof(fd)

        refused = peak_bytes(lambda: ROR(fd, 5))
        merged = peak_bytes(lambda: ROR(fd, {}))

        assert refused * 1_000 < size, f"refusing peaked at {refused} bytes"
        assert merged > size // 2, f"merging peaked at {merged} of {size} bytes"

    @pytest.mark.timing
    def test_the_refusal_does_not_scale_with_the_frozendict(self) -> None:
        small, large = (int_frozendict(size) for size in SIZES)

        small_ns = best_ns(lambda: ROR(small, 5), inner=10_000)
        large_ns = best_ns(lambda: ROR(large, 5), inner=10_000)

        assert large_ns < small_ns * 5, f"{small_ns:.0f}ns vs {large_ns:.0f}ns on 100x"


class TestMakingAnIteratorIsConstant:
    """`iter(fd)`, `reversed(fd)` | O(1) | O(1): neither walks nor copies the
    frozendict. 100x the items is held under x5 in time, and each iterator's
    traced peak under 1,000 bytes on a 100,000-item frozendict."""

    @pytest.mark.timing
    @pytest.mark.parametrize("make", [iter, reversed], ids=["iter", "reversed"])
    def test_the_cost_does_not_scale_with_the_frozendict(self, make: Callable[[Any], Any]) -> None:
        small, large = (int_frozendict(size) for size in SIZES)

        small_ns = best_ns(lambda: make(small), inner=10_000)
        large_ns = best_ns(lambda: make(large), inner=10_000)

        assert large_ns < small_ns * 5, f"{small_ns:.0f}ns vs {large_ns:.0f}ns on 100x"

    @pytest.mark.parametrize("make", [iter, reversed], ids=["iter", "reversed"])
    def test_the_frozendict_is_not_copied(self, make: Callable[[Any], Any]) -> None:
        fd = int_frozendict(SIZES[1])

        peak = peak_bytes(lambda: make(fd))

        assert peak < 1_000, f"making an iterator peaked at {peak} bytes"


class CountedRepr:
    """An object whose repr() calls are counted per instance."""

    def __init__(self, text: str) -> None:
        self.text = text
        self.calls = 0

    def __repr__(self) -> str:
        self.calls += 1
        return self.text


class CountingNewArgs(frozendict):  # type: ignore[misc, valid-type]
    """A frozendict that counts its `__getnewargs__` calls; module-level so it pickles."""

    calls = 0

    def __getnewargs__(self) -> tuple[dict[Any, Any]]:
        type(self).calls += 1
        return super().__getnewargs__()


class TestObjectProtocol:
    """`repr(fd)`, `str(fd)` | O(w) | O(w), w = length of the result, plus each
    key's and value's repr(); `sys.getsizeof(fd)`, `__sizeof__()` | O(1),
    counting the table and not the keys and values; `__getnewargs__()` |
    O(n) | O(n), `(dict(fd),)` for the default pickle protocol; `frozendict[str, int]` | a
    `types.GenericAlias`."""

    def test_repr_formats_every_key_and_value_once(self) -> None:
        keys = [CountedRepr(f"K{i:04d}") for i in range(1_000)]
        values = [CountedRepr(f"V{i:04d}") for i in range(1_000)]
        fd = frozendict(zip(keys, values, strict=True))

        text = repr(fd)

        assert all(item.calls == 1 for item in keys + values)
        pairs = ", ".join(f"K{i:04d}: V{i:04d}" for i in range(1_000))
        assert text == f"frozendict({{{pairs}}})"
        assert frozendict.__repr__(fd) == str(fd) == text

    def test_repr_allocates_the_length_of_its_result(self) -> None:
        fd = frozendict({2_000: CountedRepr("x" * 10_000_000)})
        width = len(repr(fd))

        peak = peak_bytes(lambda: repr(fd))

        assert width < peak < 4 * width, f"a {width}-character repr peaked at {peak} bytes"

    def test_the_size_counts_the_table_not_the_keys_and_values(self) -> None:
        small = frozendict.fromkeys([f"{i}" for i in range(10)], "x")
        large_values = frozendict.fromkeys([f"{i}" for i in range(10)], "x" * 1_000_000)
        large_keys = frozendict.fromkeys([f"{i}" + "x" * 999_999 for i in range(10)], "x")

        for other in (large_values, large_keys):
            assert small.__sizeof__() == other.__sizeof__()
            assert sys.getsizeof(small) == sys.getsizeof(other)
        table = int_frozendict(SIZES[1])
        assert table.__sizeof__() > small.__sizeof__() * 100, "the table itself is counted"
        assert sys.getsizeof(table) > sys.getsizeof(small) * 100

    @pytest.mark.timing
    @pytest.mark.parametrize("name", ["sys.getsizeof", "__sizeof__"])
    def test_the_size_does_not_scale_with_the_frozendict(self, name: str) -> None:
        operations: dict[str, Callable[[Any], Any]] = {
            "sys.getsizeof": sys.getsizeof,
            "__sizeof__": lambda fd: fd.__sizeof__(),
        }
        op = operations[name]
        small, large = (int_frozendict(size) for size in SIZES)

        small_ns = best_ns(lambda: op(small), inner=10_000)
        large_ns = best_ns(lambda: op(large), inner=10_000)

        assert large_ns < small_ns * 5, f"{name}: {small_ns:.0f}ns vs {large_ns:.0f}ns on 100x"

    def test_getnewargs_returns_a_new_dict_of_the_items(self) -> None:
        fd = frozendict(a=1, b=[2])

        args = fd.__getnewargs__()
        again = fd.__getnewargs__()

        assert type(args) is tuple and len(args) == 1
        assert type(args[0]) is dict and args[0] == fd
        assert args[0] is not again[0]
        assert args[0]["b"] is fd["b"], "the copy is shallow"

    def test_getnewargs_allocates_the_whole_table(self) -> None:
        small, large = (int_frozendict(size) for size in SIZES)

        small_peak = peak_bytes(small.__getnewargs__)
        large_peak = peak_bytes(large.__getnewargs__)

        assert large_peak > small_peak * 20, f"{small_peak} vs {large_peak} bytes on 100x"

    def test_pickle_rebuilds_from_getnewargs(self) -> None:
        counted = CountingNewArgs(a=1, b=2)
        CountingNewArgs.calls = 0

        restored = pickle.loads(pickle.dumps(counted))

        assert CountingNewArgs.calls == 1
        assert type(restored) is CountingNewArgs and restored == counted
        fd = frozendict(a=1, b=2)
        cls, state = fd.__reduce_ex__(pickle.DEFAULT_PROTOCOL)[1]
        assert cls is frozendict and type(state) is dict and state == {"a": 1, "b": 2}
        restored_fd = pickle.loads(pickle.dumps(fd))
        assert type(restored_fd) is frozendict and restored_fd == fd

    def test_subscripting_the_class_gives_a_generic_alias(self) -> None:
        alias = frozendict[str, int]

        assert isinstance(alias, types.GenericAlias)
        assert alias.__origin__ is frozendict and alias.__args__ == (str, int)
        assert frozendict.__class_getitem__((str, int)) == alias


@pytest.mark.parametrize("dunder", sorted(audit.audited_dunders(frozendict)))
def test_the_page_covers_each_dunder_only_through_its_own_mention(dunder: str) -> None:
    assert "builtins.frozendict" in audit.DUNDER_MODULES
    name = f"builtins.frozendict.{dunder}"
    text = PAGE.read_text(encoding="utf-8")
    removed = text.replace(f"`frozendict.{dunder}(", "`removed(")

    assert removed != text, f"frozendict.{dunder}() is not on the frozendict page"
    assert audit.documents_name(text, "builtins", name, dedicated=True)
    assert not audit.documents_name(removed, "builtins", name, dedicated=True)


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
    def test_the_page_has_the_expected_blocks(self) -> None:
        assert len(_blocks()) == EXPECTED_BLOCKS

    def test_every_block_runs(self, tmp_path: pathlib.Path) -> None:
        failures: list[str] = []
        for line, source in _blocks():
            workdir = tmp_path / f"block{line}"
            workdir.mkdir()
            result = _run_block(source, workdir)
            if result.returncode != 0:
                failures.append(f"{PAGE.name}:{line}\n{result.stderr.strip()}")
        assert not failures, "\n\n".join(failures)

    def test_the_runner_notices_a_broken_assertion(self, tmp_path: pathlib.Path) -> None:
        line, source = next((n, s) for n, s in _blocks() if "assert calls == 1" in s)
        mutated = source.replace("assert calls == 1", "assert calls == 2", 1)

        assert mutated != source, f"the mutation matched nothing in {PAGE.name}:{line}"
        assert _run_block(mutated, tmp_path).returncode != 0
