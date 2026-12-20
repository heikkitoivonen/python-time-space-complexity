"""Tests for docs/builtins/sentinel.md.

Every row on the page acts on one fixed-size object, so the claims are
settled by observation rather than timing: identity for what construction,
`repr()`, copying and pickling hand back, `sys.getsizeof` for the object not
growing with its name, a counting `__eq__` for equality, and a counting
metaclass `__hash__` for the cost of building a union.

Measurement scope:

* `sentinel(name, repr=...)` is asserted to keep `name` and `repr` as the
  same objects, and `sys.getsizeof` to be equal for a 1-character and a
  100,000-character name. A non-`str` name or `repr` raises `TypeError`.
  `__module__` is asserted to be the calling module's name: this module's,
  a `fake` module's when the call runs in an `exec()` whose globals say so,
  and the defining module's from inside a function.
* `repr(s)` and `str(s)` are asserted to be the stored string itself, with
  and without a `repr` argument. Two sentinels with one name are asserted
  distinct and unequal; `s == other` is asserted to call the other operand's
  `__eq__` exactly once and return its answer. `hash(s)` is asserted equal to
  `object.__hash__(s)`, and `bool(s)` `True`.
* `__name__` is asserted read-only and `__module__` writable: a sentinel
  that a registered module holds under its name round-trips through pickle,
  and pointing its `__module__` at a module without the name makes pickling
  raise `PicklingError`.
* `copy.copy()` and `copy.deepcopy()` are asserted to return `s` itself, and
  a pickle round trip to return it for a module-level sentinel and for a
  class-level one named by its qualified name; one that no module holds under
  its name raises `PicklingError`. The pickle is asserted to carry the module
  and the name, and, made in one interpreter, to load in a fresh one that has
  not imported the module, importing it. A pickled `object()` is asserted to
  load as a different object.
* `s | U` and `U | s` over unions of u = 10 and 1,000 classes whose
  metaclass counts `__hash__`: the count is at least u and exactly 100 times
  larger for the 100 times larger union, in both operand orders, and the
  same for both orders at u = 100. Over unions of 50 and 500 classes whose
  metaclass counts `__eq__` and either gives every class one hash or makes
  them unhashable, the 10 times larger union makes between 50 and 200 times
  the comparisons in both orders; with distinct hashes, 500 members make
  none in either order. `s | s` is asserted to be `s`, and
  `typing.get_args(int | s)` to be `(int, s)`.
* Subclassing `sentinel` is asserted to raise `TypeError`.
* Each dunder called directly matches its operator row: `__repr__()` is the
  stored string itself; `__eq__()` is `True` for the sentinel itself and
  `NotImplemented` for another sentinel of the same name, `1` and `None`, and
  `__ne__()` is `False` and `NotImplemented` for the same operands; `s != x`
  returns what `x.__ne__` returns when that method answers.
  `__lt__()`, `__le__()`, `__gt__()` and `__ge__()` return `NotImplemented`
  for the sentinel itself, another sentinel and `1`; `<` raises `TypeError`
  and returns what a reflected `__gt__` answers. `__hash__()` equals
  `object.__hash__()`, `__copy__()` and `__deepcopy__({})` return the
  sentinel, and `__reduce__()` returns its `__name__` object.
  `__or__()` and `__ror__()` build a union holding the sentinel for a class,
  a class with a custom metaclass, `None`, another sentinel, a union,
  `list[int]`, and a `typing.TypeAliasType` made by a `type` statement and
  by calling it, and return `NotImplemented` for `1`, `'x'`,
  `typing.List[int]` and a `TypeVar`; `s | 1` and `1 | s` raise
  `TypeError`, while `s | typing.List[int]` and `typing.List[int] | s` are
  built by `typing`.
* The dunders the audit gates for `sentinel` are asserted to be the thirteen
  that `TestEveryDunderHasItsOwnMention` lists, each covered on the page only
  by its own `sentinel.__x__(` mention.
* Every fenced Python block runs in its own subprocess, and a mutated
  assertion in one of them is asserted to fail.

Not settled here:

* The O(k) pickling bound is read from Modules/_pickle.c's `save_global`,
  which writes the module and qualified name and walks the dotted name on
  load; the tests check what is written, not how its cost grows with k.
* Hashing and comparing union members is treated as O(1); members with a
  costly `__hash__` or `__eq__` add that cost for every call the build makes.
  Hashes that collide only in part are not varied. The distinct-hash case
  relies on the identity hashes of live classes differing, which
  `_Py_HashPointer` guarantees; the test does not check them.
* The type is new in Python 3.15, so this file skips on earlier versions.
"""

from __future__ import annotations

import builtins
import copy
import pathlib
import pickle
import re
import subprocess
import sys
import textwrap
import types
import typing
from typing import Any

import pytest

from scripts import audit_documentation as audit

if sys.version_info < (3, 15):
    pytest.skip("version: sentinel is new in Python 3.15", allow_module_level=True)

sentinel: Any = vars(builtins)["sentinel"]

PAGE = pathlib.Path(__file__).parent.parent / "docs" / "builtins" / "sentinel.md"
EXPECTED_BLOCKS = 3

MODULE_LEVEL = sentinel("MODULE_LEVEL")


class Holder:
    INNER = sentinel("Holder.INNER")


class CountingMeta(type):
    """A metaclass whose instances count every hash taken of them."""

    hashes = 0

    def __hash__(cls) -> int:
        CountingMeta.hashes += 1
        return id(cls) >> 4

    def __eq__(cls, other: object) -> bool:
        return cls is other


def union_of(size: int) -> Any:
    classes = tuple(CountingMeta(f"Member{i}", (), {}) for i in range(size))
    return typing.Union[classes]  # noqa: UP007 - a union of runtime classes


class ComparingMeta(type):
    """A metaclass whose instances count every `==` taken of them."""

    comparisons = 0

    def __eq__(cls, other: object) -> bool:
        ComparingMeta.comparisons += 1
        return cls is other

    __hash__ = type.__hash__


class CollidingMeta(ComparingMeta):
    """Every instance hashes alike."""

    def __hash__(cls) -> int:
        return 1


class UnhashableMeta(ComparingMeta):
    """No instance can be hashed."""

    __hash__ = None  # type: ignore[assignment]


def comparisons_for(meta: type, size: int, *, sentinel_first: bool) -> int:
    classes = tuple(meta(f"Member{i}", (), {}) for i in range(size))
    members = typing.Union[classes]  # noqa: UP007 - a union of runtime classes
    mark = sentinel("MARK")
    ComparingMeta.comparisons = 0
    result = mark | members if sentinel_first else members | mark
    counted = ComparingMeta.comparisons
    assert len(typing.get_args(result)) == size + 1
    return counted


class TestConstructionKeepsWhatItIsGiven:
    """`sentinel(name, /, *, repr=None)` | O(1) | O(1): the object holds
    `name` and `repr` themselves, so its size does not follow the name's."""

    def test_the_name_and_repr_are_kept_not_copied(self) -> None:
        name = "".join(["NA", "ME"])
        text = "".join(["<", "name", ">"])
        made = sentinel(name, repr=text)

        assert made.__name__ is name
        assert repr(made) is text

    def test_the_object_does_not_grow_with_its_name(self) -> None:
        short = sentinel("x")
        long = sentinel("x" * 100_000)

        assert sys.getsizeof(short) == sys.getsizeof(long)

    def test_the_arguments_must_be_strings(self) -> None:
        with pytest.raises(TypeError, match="must be str"):
            sentinel(1)
        with pytest.raises(TypeError, match="str or None"):
            sentinel("x", repr=1)

    def test_the_module_is_the_caller_s(self) -> None:
        assert MODULE_LEVEL.__module__ == __name__
        namespace: dict[str, Any] = {"__name__": "fake", "sentinel": sentinel}
        exec("made = sentinel('made')", namespace)
        assert namespace["made"].__module__ == "fake"

    def test_inside_a_function_it_is_the_defining_module(self) -> None:
        def make() -> Any:
            return sentinel("inner")

        assert make().__module__ == __name__


class TestReprReturnsTheStoredString:
    """`repr(s)`, `str(s)` | O(1) | O(1): the stored string comes back
    itself, so `repr()` builds no string."""

    def test_repr_is_the_name_without_a_repr_argument(self) -> None:
        name = "".join(["MIS", "SING"])
        made = sentinel(name)

        assert repr(made) is name
        assert str(made) is name

    def test_repr_is_the_repr_argument_when_given(self) -> None:
        text = "".join(["<", "missing", ">"])
        made = sentinel("MISSING", repr=text)

        assert repr(made) is text
        assert str(made) is text


class TestIdentityAndEquality:
    """`s is MISSING`, `s == other`, `hash(s)`, `bool(s)` | O(1): every
    call makes a new object, equal only to itself unless the other operand's
    `__eq__` answers."""

    def test_two_calls_make_two_sentinels(self) -> None:
        first, second = sentinel("SAME"), sentinel("SAME")

        assert first is not second
        assert first != second
        assert first == first

    def test_the_other_operand_s_eq_can_answer(self) -> None:
        calls = 0

        class Agreeable:
            def __eq__(self, other: object) -> bool:
                nonlocal calls
                calls += 1
                return True

            __hash__ = object.__hash__

        assert MODULE_LEVEL == Agreeable()
        assert calls == 1

    def test_the_other_operand_s_ne_can_answer(self) -> None:
        answer = object()

        class Different:
            def __ne__(self, other: object) -> Any:
                return answer

            __hash__ = object.__hash__

        assert (MODULE_LEVEL != Different()) is answer

    def test_hash_is_the_identity_hash(self) -> None:
        assert hash(MODULE_LEVEL) == object.__hash__(MODULE_LEVEL)
        assert {MODULE_LEVEL: 1}[MODULE_LEVEL] == 1

    def test_it_is_always_true(self) -> None:
        assert bool(sentinel("FALSE")) is True


class TestAttributes:
    """`s.__name__`, `s.__module__` | O(1): `__name__` is read-only and
    `__module__` can be reassigned, which changes where pickling looks."""

    def test_name_is_read_only(self) -> None:
        made = sentinel("FIXED")
        with pytest.raises(AttributeError):
            made.__name__ = "OTHER"

    def test_module_can_be_reassigned_and_pickling_follows_it(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        home = types.ModuleType("sentinel_home")
        made = sentinel("MODULE_LEVEL")
        made.__module__ = "sentinel_home"
        home.MODULE_LEVEL = made  # type: ignore[attr-defined]
        monkeypatch.setitem(sys.modules, "sentinel_home", home)
        assert pickle.loads(pickle.dumps(made)) is made

        made.__module__ = "types"
        assert made.__module__ == "types"
        assert not hasattr(types, "MODULE_LEVEL")

        with pytest.raises(pickle.PicklingError):
            pickle.dumps(made)


class TestCopyAndPickleReturnTheSameObject:
    """`copy.copy(s)`, `copy.deepcopy(s)` | O(1), and `pickle.dumps(s)`,
    `pickle.loads(data)` | O(k): copies are `s` itself, and a pickle is a
    reference by module and name."""

    def test_copies_are_the_object_itself(self) -> None:
        assert copy.copy(MODULE_LEVEL) is MODULE_LEVEL
        assert copy.deepcopy(MODULE_LEVEL) is MODULE_LEVEL
        assert copy.deepcopy([MODULE_LEVEL])[0] is MODULE_LEVEL

    @pytest.mark.parametrize("protocol", range(pickle.HIGHEST_PROTOCOL + 1))
    def test_a_module_level_sentinel_round_trips(self, protocol: int) -> None:
        assert pickle.loads(pickle.dumps(MODULE_LEVEL, protocol)) is MODULE_LEVEL

    def test_a_class_level_sentinel_round_trips_under_its_qualified_name(self) -> None:
        assert pickle.loads(pickle.dumps(Holder.INNER)) is Holder.INNER

    def test_a_sentinel_no_module_holds_cannot_be_pickled(self) -> None:
        with pytest.raises(pickle.PicklingError, match="LOCAL"):
            pickle.dumps(sentinel("LOCAL"))

    def test_the_pickle_carries_the_module_and_name_only(self) -> None:
        data = pickle.dumps(MODULE_LEVEL)

        assert __name__.encode() in data
        assert b"MODULE_LEVEL" in data
        assert len(data) < len(__name__) + len("MODULE_LEVEL") + 32

    def test_loading_imports_the_module(self, tmp_path: pathlib.Path) -> None:
        (tmp_path / "marks.py").write_text("DONE = sentinel('DONE')\n", encoding="utf-8")
        dump = "import pickle, sys, marks\nsys.stdout.buffer.write(pickle.dumps(marks.DONE))\n"
        load = (
            "import pickle, sys\n"
            "assert 'marks' not in sys.modules\n"
            "loaded = pickle.loads(sys.stdin.buffer.read())\n"
            "assert loaded is sys.modules['marks'].DONE\n"
        )
        data = subprocess.run(
            [sys.executable, "-c", dump],
            cwd=tmp_path,
            capture_output=True,
            timeout=60,
            stdin=subprocess.DEVNULL,
            check=True,
        ).stdout
        result = subprocess.run(
            [sys.executable, "-c", load],
            cwd=tmp_path,
            input=data,
            capture_output=True,
            timeout=60,
            check=False,
        )
        assert result.returncode == 0, result.stderr.decode()

    def test_a_pickled_object_marker_is_a_different_object(self) -> None:
        marker = object()
        assert pickle.loads(pickle.dumps(marker)) is not marker


class TestUnionHashesEachMember:
    """`s | t`, `t | s` | O(u): building the union hashes the members to
    drop duplicates. A counting metaclass shows the work follows u, the
    same in either operand order."""

    @staticmethod
    def hashes_for(size: int, *, sentinel_first: bool) -> int:
        members = union_of(size)
        mark = sentinel("MARK")
        CountingMeta.hashes = 0
        result = mark | members if sentinel_first else members | mark
        counted = CountingMeta.hashes
        assert len(typing.get_args(result)) == size + 1
        return counted

    @pytest.mark.parametrize("sentinel_first", [True, False])
    def test_the_hashes_follow_the_union_s_size(self, sentinel_first: bool) -> None:
        small = self.hashes_for(10, sentinel_first=sentinel_first)
        large = self.hashes_for(1_000, sentinel_first=sentinel_first)

        assert small >= 10
        assert large == small * 100, f"10 members took {small} hashes, 1,000 took {large}"

    @pytest.mark.parametrize("sentinel_first", [True, False])
    @pytest.mark.parametrize("meta", [CollidingMeta, UnhashableMeta])
    def test_the_worst_case_build_is_quadratic(self, meta: type, sentinel_first: bool) -> None:
        small = comparisons_for(meta, 50, sentinel_first=sentinel_first)
        large = comparisons_for(meta, 500, sentinel_first=sentinel_first)

        assert small > 0
        assert small * 50 < large < small * 200, (
            f"50 members took {small} comparisons, 500 took {large}"
        )

    @pytest.mark.parametrize("sentinel_first", [True, False])
    def test_distinct_hashes_need_no_comparisons(self, sentinel_first: bool) -> None:
        assert comparisons_for(ComparingMeta, 500, sentinel_first=sentinel_first) == 0

    def test_both_orders_cost_the_same(self) -> None:
        assert self.hashes_for(100, sentinel_first=True) == self.hashes_for(
            100, sentinel_first=False
        )

    def test_a_sentinel_or_itself_is_itself(self) -> None:
        assert (MODULE_LEVEL | MODULE_LEVEL) is MODULE_LEVEL

    def test_it_can_appear_in_an_annotation(self) -> None:
        assert typing.get_args(int | MODULE_LEVEL) == (int, MODULE_LEVEL)


class TestTheTypeIsClosed:
    """`type(s)`, `isinstance(x, sentinel)` | O(1): the type cannot be
    subclassed."""

    def test_subclassing_raises(self) -> None:
        with pytest.raises(TypeError, match="not an acceptable base type"):
            type("Special", (sentinel,), {})

    def test_the_type_and_isinstance(self) -> None:
        assert type(MODULE_LEVEL) is sentinel
        assert isinstance(MODULE_LEVEL, sentinel)
        assert not isinstance(object(), sentinel)


CUSTOM = CountingMeta("Custom", (), {})
OTHER = sentinel("OTHER")


class TestDundersMatchTheirOperators:
    """Each dunder called directly answers as its operator row says."""

    def test_repr_returns_the_stored_string(self) -> None:
        name = "".join(["DIR", "ECT"])
        text = "".join(["<", "direct", ">"])

        assert sentinel(name).__repr__() is name
        assert sentinel(name, repr=text).__repr__() is text

    def test_eq_and_ne_answer_only_for_the_sentinel_itself(self) -> None:
        mark = sentinel("MARK")

        assert mark.__eq__(mark) is True
        assert mark.__ne__(mark) is False
        for other in (sentinel("MARK"), 1, None):
            assert mark.__eq__(other) is NotImplemented
            assert mark.__ne__(other) is NotImplemented

    @pytest.mark.parametrize("dunder", ["__lt__", "__le__", "__gt__", "__ge__"])
    def test_ordering_dunders_return_not_implemented(self, dunder: str) -> None:
        mark = sentinel("MARK")
        for other in (mark, sentinel("MARK"), 1):
            assert getattr(mark, dunder)(other) is NotImplemented

    def test_ordering_raises_unless_the_other_operand_answers(self) -> None:
        class Above:
            def __gt__(self, other: object) -> str:
                return "answered"

        with pytest.raises(TypeError, match="not supported"):
            _ = MODULE_LEVEL < MODULE_LEVEL
        with pytest.raises(TypeError, match="not supported"):
            _ = MODULE_LEVEL >= 1
        assert (MODULE_LEVEL < Above()) == "answered"

    def test_hash_is_object_s(self) -> None:
        assert MODULE_LEVEL.__hash__() == object.__hash__(MODULE_LEVEL)

    def test_copy_dunders_return_the_sentinel(self) -> None:
        assert MODULE_LEVEL.__copy__() is MODULE_LEVEL
        assert MODULE_LEVEL.__deepcopy__({}) is MODULE_LEVEL

    def test_reduce_returns_the_name_itself(self) -> None:
        name = "".join(["RED", "UCED"])
        made = sentinel(name)

        assert made.__reduce__() is made.__name__ is name

    @pytest.mark.parametrize(
        ("other", "members"),
        [
            (int, (int,)),
            (CUSTOM, (CUSTOM,)),
            (None, (type(None),)),
            (OTHER, (OTHER,)),
            (int | str, (int, str)),
            (list[int], (list[int],)),
        ],
        ids=["class", "metaclass", "None", "sentinel", "union", "generic-alias"],
    )
    def test_or_dunders_build_a_union(self, other: Any, members: tuple[Any, ...]) -> None:
        built = MODULE_LEVEL.__or__(other)
        reflected = MODULE_LEVEL.__ror__(other)

        assert isinstance(built, typing.Union)
        assert typing.get_args(built) == (MODULE_LEVEL, *members)
        assert isinstance(reflected, typing.Union)
        assert typing.get_args(reflected) == (*members, MODULE_LEVEL)

    def test_or_dunders_accept_a_type_alias(self) -> None:
        alias_type = vars(typing)["TypeAliasType"]
        namespace: dict[str, Any] = {}
        exec("type Alias = int", namespace)

        for alias in (namespace["Alias"], alias_type("Direct", int)):
            built = MODULE_LEVEL.__or__(alias)
            reflected = MODULE_LEVEL.__ror__(alias)

            assert type(alias) is alias_type
            assert isinstance(built, typing.Union)
            assert typing.get_args(built) == (MODULE_LEVEL, alias)
            assert isinstance(reflected, typing.Union)
            assert typing.get_args(reflected) == (alias, MODULE_LEVEL)

    @pytest.mark.parametrize(
        "other",
        [1, "x", typing.List[int], typing.TypeVar("T")],  # noqa: UP006 - typing's own alias
        ids=["int", "str", "typing-alias", "typevar"],
    )
    def test_or_dunders_refuse_anything_else(self, other: Any) -> None:
        assert not isinstance(other, types.GenericAlias)
        assert MODULE_LEVEL.__or__(other) is NotImplemented
        assert MODULE_LEVEL.__ror__(other) is NotImplemented

    def test_or_raises_unless_the_other_operand_answers(self) -> None:
        with pytest.raises(TypeError, match="unsupported operand"):
            _ = MODULE_LEVEL | 1
        with pytest.raises(TypeError, match="unsupported operand"):
            _ = 1 | MODULE_LEVEL
        alias = typing.List[int]  # noqa: UP006 - typing's own alias answers `|`
        assert not isinstance(alias, types.GenericAlias)
        assert typing.get_args(MODULE_LEVEL | alias) == (MODULE_LEVEL, alias)
        assert typing.get_args(alias | MODULE_LEVEL) == (alias, MODULE_LEVEL)


class TestEveryDunderHasItsOwnMention:
    """Each dunder the audit gates for `sentinel` is covered by the page only
    through its own `sentinel.__x__(` mention."""

    def test_sentinel_is_gated_for_every_dunder_it_defines(self) -> None:
        expected = {
            "__copy__",
            "__deepcopy__",
            "__eq__",
            "__ge__",
            "__gt__",
            "__hash__",
            "__le__",
            "__lt__",
            "__ne__",
            "__or__",
            "__reduce__",
            "__repr__",
            "__ror__",
        }

        assert "builtins.sentinel" in audit.DUNDER_MODULES
        assert audit.audited_dunders(sentinel) == expected

    @pytest.mark.parametrize("dunder", sorted(audit.audited_dunders(sentinel)))
    def test_the_page_covers_it_only_through_its_own_mention(self, dunder: str) -> None:
        name = f"builtins.sentinel.{dunder}"
        text = PAGE.read_text(encoding="utf-8")
        removed = text.replace(f"`sentinel.{dunder}(", "`removed(")

        assert removed != text, f"sentinel.{dunder}() is not on the sentinel page"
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
    """Each block runs in its own subprocess as a script, so a module-level
    sentinel pickles from `__main__`, and asserts its own result."""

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
        line, source = next((n, s) for n, s in _blocks() if "MISSING | MISSING is MISSING" in s)
        mutated = source.replace("MISSING | MISSING is MISSING", "MISSING | MISSING is int", 1)

        assert mutated != source, f"the mutation matched nothing in {PAGE.name}:{line}"
        result = _run_block(mutated, tmp_path)
        assert result.returncode != 0
        assert "AssertionError" in result.stderr
