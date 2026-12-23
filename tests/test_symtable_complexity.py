"""Tests for docs/stdlib/symtable.md.

The page prices `symtable()` by the source it analyses, and every method after
it by the one table it is called on: `s` names and `t` direct child tables.
The child scans behind `lookup()` and `get_symbols()` are settled by
observation, by swapping a table's raw C object for a proxy that counts how
often its child list is walked and how many children each walk visits; the
caches are settled by identity. Only `symtable()` itself needs a stopwatch.

Measurement scope:

* `symtable()` over module-level statements, an assignment and a lambda per
  pair, at 100, 1,000 and 10,000 pairs: each 10x step is asserted under 30x in
  time, where linear predicts 10x and quadratic 100x. The same statements at
  3,000 pairs inside one function are asserted more than 5x dearer than at
  module level; that is the b·f term, measured at about 30x to 45x on 3.11.17 and 3.14.8. The traced peak
  grows between 5x and 30x from 1,000 to 10,000 pairs (9.6x on 3.11.17), where
  linear predicts 10x and quadratic 100x. A table built from the larger input
  is held outside tracing to keep its names interned: the measurement covers
  fresh parsing and analysis, excluding growth of the process-wide intern
  dictionary, whose size depends on earlier work in the process.
* `symtable()` is observed to raise `SyntaxError` for a fault on the last of
  1,000 lines, and to register one wrapper for its filename in the factory's
  memo, rising to 1 + t only once `get_children()` is called and held.
* A module of 300 functions has t = 300 child tables, or 600 from 3.14,
  where each `def` adds an `__annotate__` table. `lookup()` walks the child
  list once, visiting all t children, on the first request for a name and
  not at all on the second, which returns the same `Symbol`. `get_symbols()`
  over its s = 301 names walks the list s times and visits s·t children on
  its first call, none on its second, whose symbols are the cached objects in
  a new list. The five
  `Function` getters walk it zero times and return the same tuple twice.
* `get_identifiers()` is a `dict_keys` view whose traced peak stays under
  1 KB over 10,000 names. `get_children()` returns a new list of the same
  wrappers while one is held; once every reference is gone, the next call
  builds a fresh wrapper with an empty lookup cache.
* `Class.get_methods()` returns the same tuple twice, and warns on each call
  from 3.14 only. The `Symbol` predicates are asserted on a module that
  exercises each of them, `get_namespaces()` is the same list on every call,
  and `get_namespace()` raises `ValueError` for none and for two tables.
* Version boundaries are asserted on either side: a list comprehension has a
  child table before 3.12 and none from 3.12; PEP 695 tables are named
  `'type parameter'` and `'TypeVar bound'` on 3.12 and `'type parameters'`
  and `'type variable'` from 3.13; `get_type()` is a `str` before 3.13 and a
  `SymbolTableType` from 3.13; a `def` and a variable annotation add an
  `__annotate__` table from 3.14 and nothing before, a function-local
  annotation included; the four 3.14 `Symbol`
  predicates exist from 3.14 only; `python -m symtable` prints tables from 3.13;
  lambda and generator-expression tables are named `'<lambda>'` and
  `'<genexpr>'` from 3.15 and `'lambda'` and `'genexpr'` before.
* `Function.get_cells()` (3.15+) walks the child list zero times and returns
  the same tuple twice, naming the parameter and local a nested function
  reads and the local it assigns through `nonlocal`, and not the local it
  does not use; `Symbol.is_cell()` is true for those
  and false for the same name seen free in the nested function.
* `repr()` of a module, function and class table is asserted in full, and again
  on tables whose raw C object is swapped, before their first `repr()`, for one
  that has a name and nothing else, so it reads no symbol and no child. `repr()` of a
  `Symbol` is asserted in full on either side of 3.13. For names and filenames
  of 2,000, 20,000 and 200,000 characters the text is those characters and at
  most 40 more, and the traced peak stays under 4 bytes per character shown,
  the names being ASCII.
* `pickle.dumps()` at every protocol and `copy.deepcopy()` raise `TypeError`
  for a module, function and class table, and for a `Symbol` bound to a
  function or a class. A recording object in a table's symbol cache is never
  reached before the refusal. A `Symbol` with no namespace round-trips, and its
  pickle grows by the characters its name does.
* Tables and symbols are asserted unequal across two builds of one source, and
  symbols across a dropped and refetched child.
* A `SymbolTableType` member has the `str()`, `format()` and hash of its value,
  and copies and pickles to itself. What these cost is settled in
  tests/test_enum_complexity.py.
* Every fenced Python block runs in its own subprocess, and a mutated
  assertion in one of them is asserted to fail.

Not settled here:

* The Σ s·t term of `python -m symtable` is read from `main()` in
  Lib/symtable.py, which calls `lookup()` on every identifier of every table.
  The test asserts only that the command prints the tables.
* The b·f term is read from `analyze_child_block()` in Python/symtable.c,
  which copies the enclosing `bound`, `free` and `global` sets for every child
  block. The test varies shape at one total, not b and f separately, and does
  not nest functions more than one level deep. That `compile()` pays the same
  term follows from Python/compile.c building the same symbol table before
  code generation; it is not timed, because the rest of `compile()` is not
  linear in the module-level shape on 3.11 (10x the pairs cost about 50x on
  3.11.17).
* `symtable()` space is measured as a traced peak only; what the returned
  tables retain after the AST is freed is not measured.
* Treating name hashing and comparison as O(1) is a cost-model assumption.
* A name bound by many repeated definitions gives its `Symbol` one namespace
  per table, so `lookup()` space can reach O(t). The rows price the usual
  one or two; repeated definitions are asserted only at two.

* The page does not price `copy.copy()`, which `object` supplies: it is
  asserted to give a second, unequal wrapper sharing the table and its cached
  symbols.

Intentionally undocumented: `SymbolTableFactory` and `main` are module-level
implementation details outside `__all__` and the official documentation.
"""

from __future__ import annotations

import copy
import gc
import pathlib
import pickle
import re
import subprocess
import symtable
import sys
import textwrap
import time
import tracemalloc
import types
import warnings
import weakref
from collections.abc import Callable, Iterator
from itertools import pairwise
from typing import Any

import pytest

PAGE = pathlib.Path(__file__).parent.parent / "docs" / "stdlib" / "symtable.md"
EXPECTED_BLOCKS = 6


def best_ns(func: Callable[[], Any], repeats: int = 3) -> float:
    """Fastest of `repeats` runs, in nanoseconds."""
    best: float | None = None
    for _ in range(repeats):
        start = time.perf_counter_ns()
        func()
        elapsed = time.perf_counter_ns() - start
        best = elapsed if best is None else min(best, elapsed)
    assert best is not None
    return best


def peak_bytes(func: Callable[[], Any]) -> int:
    """Peak traced allocation while func runs."""
    tracemalloc.start()
    try:
        func()
        return tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()


def build(source: str, filename: str = "<test>") -> symtable.SymbolTable:
    return symtable.symtable(source, filename, "exec")


def pairs(count: int, indent: str = "") -> str:
    return "".join(f"{indent}x{i} = 1\n{indent}g{i} = lambda: 0\n" for i in range(count))


def at_module(count: int) -> str:
    return pairs(count)


def in_function(count: int) -> str:
    return "def outer():\n" + pairs(count, "    ")


class CountingRaw:
    """Stands in for a table's C object and counts walks of its child list."""

    def __init__(self, raw: Any) -> None:
        self._raw = raw
        self.walks = 0
        self.visited = 0

    def __getattr__(self, name: str) -> Any:
        return getattr(self._raw, name)

    @property
    def children(self) -> Iterator[Any]:
        self.walks += 1
        for child in self._raw.children:
            self.visited += 1
            yield child


def counted(table: symtable.SymbolTable) -> CountingRaw:
    raw = CountingRaw(table._table)  # type: ignore[attr-defined]  # noqa: SLF001
    table._table = raw  # type: ignore[attr-defined]  # noqa: SLF001
    return raw


def memo_entries(filename: str) -> int:
    memo = symtable._newSymbolTable._SymbolTableFactory__memo  # type: ignore[attr-defined]  # noqa: SLF001
    return sum(1 for _, name in list(memo.keys()) if name == filename)


def functions(count: int) -> str:
    return "".join(f"def f{i}(): pass\n" for i in range(count)) + "total = 0\n"


class TestBuildingAnalysesTheWholeSource:
    """`symtable()` | O(n + b·f) | O(n); only the top table is wrapped."""

    def test_a_fault_on_the_last_line_raises_at_the_call(self) -> None:
        source = at_module(500) + "def (:\n"

        with pytest.raises(SyntaxError):
            build(source)

    def test_only_the_top_table_is_wrapped(self) -> None:
        name = "<only-the-top>"
        table = build(functions(50), name)

        assert memo_entries(name) == 1
        children = table.get_children()
        assert len(children) >= 50
        assert memo_entries(name) == 1 + len(children)

    def test_the_peak_follows_the_source(self) -> None:
        small, large = at_module(1_000), at_module(10_000)
        # Keep the names alive so neither build resizes the global intern dictionary.
        warm = build(large)

        peaks = [peak_bytes(lambda: build(small)), peak_bytes(lambda: build(large))]
        del warm

        assert peaks[0] * 5 < peaks[1] < peaks[0] * 30, f"10x the source peaked at {peaks}"

    @pytest.mark.timing
    def test_module_level_code_is_linear(self) -> None:
        sources = [at_module(count) for count in (100, 1_000, 10_000)]
        for source in sources:
            build(source)

        durations = [best_ns(lambda s=source: build(s)) for source in sources]
        ratios = [later / earlier for earlier, later in pairwise(durations)]

        assert all(ratio < 30 for ratio in ratios), (
            f"10x steps cost {[f'x{r:.1f}' for r in ratios]} ({durations} ns); "
            "linear predicts x10, quadratic x100"
        )

    @pytest.mark.timing
    def test_the_same_statements_in_a_function_cost_their_product(self) -> None:
        flat, nested = at_module(3_000), in_function(3_000)
        build(flat)
        build(nested)

        ratio = best_ns(lambda: build(nested)) / best_ns(lambda: build(flat))

        assert ratio > 5, (
            f"3,000 locals and lambdas in one function cost x{ratio:.1f} the same "
            "statements at module level; O(n) alone predicts about x1"
        )


class TestLookupScansTheChildren:
    """`lookup()` | O(t) first time, O(1) after; `get_symbols()` | O(s·t) first
    time, O(s) after; the `Function` getters scan no children."""

    SOURCE = functions(300)

    def test_the_first_lookup_walks_every_child_once(self) -> None:
        table = build(self.SOURCE)
        children = len(table.get_children())
        raw = counted(table)

        first = table.lookup("total")

        assert children == (600 if sys.version_info >= (3, 14) else 300)
        assert (raw.walks, raw.visited) == (1, children)
        assert table.lookup("total") is first
        assert (raw.walks, raw.visited) == (1, children)

    def test_a_name_the_table_lacks_raises_key_error(self) -> None:
        with pytest.raises(KeyError):
            build(self.SOURCE).lookup("missing")

    def test_get_symbols_is_one_lookup_per_name(self) -> None:
        table = build(self.SOURCE)
        names = len(list(table.get_identifiers()))
        children = len(table.get_children())
        raw = counted(table)

        first = table.get_symbols()

        assert names == 301
        assert (raw.walks, raw.visited) == (names, names * children)
        second = table.get_symbols()
        assert (raw.walks, raw.visited) == (names, names * children)
        assert second is not first
        assert all(a is b for a, b in zip(first, second, strict=True))

    def test_function_getters_scan_nothing_and_cache_their_tuple(self) -> None:
        source = "def f(a, b):\n    global g\n    c = a\n    def h():\n        return b\n"
        table = build(source)
        function = table.lookup("f").get_namespace()
        assert isinstance(function, symtable.Function)
        raw = counted(function)
        getters = [
            function.get_parameters,
            function.get_locals,
            function.get_globals,
            function.get_nonlocals,
            function.get_frees,
        ]

        for getter in getters:
            assert getter() is getter()

        assert raw.walks == 0
        assert function.get_parameters() == ("a", "b")
        assert function.get_globals() == ("g",)

    def test_get_identifiers_is_a_view_not_a_copy(self) -> None:
        table = build("".join(f"x{i} = 1\n" for i in range(10_000)))
        table.get_identifiers()

        peak = peak_bytes(table.get_identifiers)

        assert type(table.get_identifiers()).__name__ == "dict_keys"
        assert len(table.get_identifiers()) == 10_000
        assert peak < 1_000, f"get_identifiers() allocated {peak} bytes over 10,000 names"


class TestChildTablesKeepTheirCachesWhileHeld:
    """`get_children()` | O(t) | O(t): a new list each time, the same wrapper
    only while something holds it."""

    SOURCE = "def f():\n    x = 1\n"

    @staticmethod
    def child(table: symtable.SymbolTable) -> symtable.SymbolTable:
        return next(c for c in table.get_children() if c.get_name() == "f")

    def test_a_new_list_of_the_same_wrappers(self) -> None:
        table = build(self.SOURCE)

        first, second = table.get_children(), table.get_children()

        assert first is not second
        assert all(a is b for a, b in zip(first, second, strict=True))

    def test_a_dropped_child_comes_back_without_its_cache(self) -> None:
        table = build(self.SOURCE)
        f = self.child(table)
        f.lookup("x")
        assert f._symbols  # type: ignore[attr-defined]  # noqa: SLF001
        alive = weakref.ref(f)

        del f
        gc.collect()

        assert alive() is None
        assert not self.child(table)._symbols  # type: ignore[attr-defined]  # noqa: SLF001


class TestClassAndSymbol:
    """`Class.get_methods()` caches and, from 3.14, warns; the `Symbol` rows
    are flag tests on one integer."""

    SOURCE = textwrap.dedent(
        """
        import os
        from sys import argv
        counter: int = 0
        def outer(step):
            total = 0
            def inner():
                nonlocal total
                global counter
                total += step
                counter += 1
            return inner
        class C:
            def m(self):
                pass
        def twice(): pass
        def twice(): pass
        """
    )

    def test_get_methods_caches_and_warns_from_314(self) -> None:
        cls = build(self.SOURCE).lookup("C").get_namespace()
        assert isinstance(cls, symtable.Class)

        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            first = cls.get_methods()
            second = cls.get_methods()

        assert first == ("m",)
        assert second is first
        deprecations = [w for w in caught if issubclass(w.category, DeprecationWarning)]
        assert len(deprecations) == (2 if sys.version_info >= (3, 14) else 0)

    def test_the_predicates(self) -> None:
        table = build(self.SOURCE)
        outer = table.lookup("outer").get_namespace()
        inner = outer.lookup("inner").get_namespace()

        assert table.lookup("os").is_imported() and table.lookup("argv").is_imported()
        assert table.lookup("counter").is_annotated()
        assert table.lookup("counter").is_assigned() and table.lookup("counter").is_global()
        assert table.lookup("counter").is_local()
        assert outer.lookup("step").is_parameter() and inner.lookup("step").is_referenced()
        assert not outer.lookup("step").is_referenced()
        assert inner.lookup("counter").is_declared_global()
        assert inner.lookup("total").is_nonlocal() and inner.lookup("total").is_free()
        assert not outer.lookup("total").is_free()
        assert inner.is_nested() and not outer.is_nested()
        assert outer.is_optimized() and not table.is_optimized()
        assert table.get_name() == "top" and table.get_lineno() == 0
        assert isinstance(table.get_id(), int)

    def test_namespaces(self) -> None:
        table = build(self.SOURCE)
        outer = table.lookup("outer")

        assert outer.is_namespace()
        assert outer.get_namespaces() is outer.get_namespaces()
        assert outer.get_namespace().get_name() == "outer"
        with pytest.raises(ValueError):
            table.lookup("os").get_namespace()
        assert len(table.lookup("twice").get_namespaces()) == 2
        with pytest.raises(ValueError):
            table.lookup("twice").get_namespace()

    @pytest.mark.skipif(sys.version_info < (3, 14), reason="added in 3.14")
    def test_the_predicates_added_in_314(self) -> None:
        generic = build("def f[T]():\n    return [x for x in T]\n")
        scope = next(t for t in generic.get_children() if t.get_name() == "f")
        function = next(t for t in scope.get_children() if t.get_type() == "function")
        closure = build(
            "def outer():\n    y = 1\n    class C:\n        y = 2\n"
            "        def m(self):\n            return y\n"
        )
        cls = closure.lookup("outer").get_namespace().lookup("C").get_namespace()

        assert scope.lookup("T").is_type_parameter()  # type: ignore[attr-defined]
        assert not function.lookup("T").is_type_parameter()  # type: ignore[attr-defined]
        assert function.lookup("x").is_comp_iter()  # type: ignore[attr-defined]
        assert not function.lookup("x").is_comp_cell()  # type: ignore[attr-defined]
        captured = build("def g():\n    return [lambda: y for y in range(3)]\n")
        g = captured.lookup("g").get_namespace()
        assert g.lookup("y").is_comp_cell()  # type: ignore[attr-defined]
        assert cls.lookup("y").is_free_class()  # type: ignore[attr-defined]

    @pytest.mark.skipif(sys.version_info < (3, 15), reason="added in 3.15")
    def test_get_cells_scans_no_children_and_caches_and_is_cell_agrees(self) -> None:
        source = (
            "def outer(a):\n    b = 1\n    c = 2\n    d = 3\n"
            "    def inner():\n        nonlocal d\n        d = 4\n        return a + b\n"
        )
        outer = build(source).lookup("outer").get_namespace()
        assert isinstance(outer, symtable.Function)
        raw = counted(outer)

        cells = outer.get_cells()  # type: ignore[attr-defined]

        assert sorted(cells) == ["a", "b", "d"]  # d is only assigned, through nonlocal
        assert outer.get_cells() is cells  # type: ignore[attr-defined]
        assert raw.walks == 0
        lookup: Any = outer.lookup
        assert lookup("a").is_cell() and lookup("b").is_cell() and lookup("d").is_cell()
        assert not lookup("c").is_cell()
        inner = outer.lookup("inner").get_namespace()
        assert inner.lookup("b").is_free() and not inner.lookup("b").is_cell()  # type: ignore[attr-defined]

    @pytest.mark.skipif(sys.version_info >= (3, 15), reason="added in 3.15")
    def test_the_315_methods_are_absent_before(self) -> None:
        assert not hasattr(symtable.Function, "get_cells")
        assert not hasattr(symtable.Symbol, "is_cell")

    @pytest.mark.skipif(sys.version_info >= (3, 14), reason="added in 3.14")
    def test_the_314_predicates_are_absent_before(self) -> None:
        for name in ("is_type_parameter", "is_free_class", "is_comp_iter", "is_comp_cell"):
            assert not hasattr(symtable.Symbol, name)


class TestReprShowsNamesOnly:
    """`SymbolTable.__repr__()` and `Symbol.__repr__()` | O(k) | O(k), where k is
    the characters shown: a repr that listed symbols or children would grow with
    the table, and would walk its child list."""

    def test_a_table_shows_its_name_and_filename(self) -> None:
        table = build("def f(): pass\nclass C: pass\n", "app.py")
        function = table.lookup("f").get_namespace()
        cls = table.lookup("C").get_namespace()

        assert repr(table) == "<SymbolTable for module app.py>"
        assert repr(function) == "<Function SymbolTable for f in app.py>"
        assert repr(cls) == "<Class SymbolTable for C in app.py>"

    def test_neither_symbols_nor_children_are_read(self) -> None:
        table = build("def f(a):\n    return lambda: a\nclass C:\n    def m(self): pass\n")
        function = table.lookup("f").get_namespace()
        cls = table.lookup("C").get_namespace()

        for subject, expected in (
            (table, "<SymbolTable for module <test>>"),
            (function, "<Function SymbolTable for f in <test>>"),
            (cls, "<Class SymbolTable for C in <test>>"),
        ):
            name_only = types.SimpleNamespace(name=subject.get_name())
            subject._table = name_only  # type: ignore[attr-defined]  # noqa: SLF001

            with pytest.raises(AttributeError):
                subject.get_identifiers()
            with pytest.raises(AttributeError):
                subject.get_children()
            assert repr(subject) == expected

    def test_a_symbol_shows_its_scope_and_flags_from_313(self) -> None:
        table = build("import os\ndef f(a):\n    global g\n    return lambda: a\n")
        function = table.lookup("f").get_namespace()
        shown = [repr(table.lookup("os")), *(repr(function.lookup(n)) for n in ("a", "g"))]

        if sys.version_info >= (3, 13):
            assert shown == [
                "<symbol 'os': LOCAL, DEF_IMPORT>",
                "<symbol 'a': CELL, DEF_PARAM>",
                "<symbol 'g': GLOBAL_EXPLICIT, DEF_GLOBAL>",
            ]
        else:
            assert shown == ["<symbol 'os'>", "<symbol 'a'>", "<symbol 'g'>"]

    @pytest.mark.parametrize("size", [2_000, 20_000, 200_000])
    def test_the_text_and_its_peak_follow_the_characters(self, size: int) -> None:
        name = "n" * size
        table = build(f"def {name}(): pass\n", "F" * size)
        symbol = table.lookup(name)
        shown = {table: size, symbol.get_namespace(): 2 * size, symbol: size}

        for subject, characters in shown.items():
            text = repr(subject)
            peak = peak_bytes(lambda s=subject: repr(s))

            assert characters < len(text) <= characters + 40
            assert characters < peak < 4 * len(text), f"{len(text)} characters peaked at {peak}"


class TestCopyingAndPickling:
    """Tables, and symbols that are namespaces, hold the compiler's own object,
    which refuses; other symbols pickle in O(k)."""

    PROTOCOLS = range(pickle.HIGHEST_PROTOCOL + 1)
    SOURCE = "import os\ndef f(): pass\nclass C: pass\n"

    def refuses(self, subject: object) -> None:
        for protocol in self.PROTOCOLS:
            with pytest.raises(TypeError, match="cannot pickle 'symtable entry' object"):
                pickle.dumps(subject, protocol)
        with pytest.raises(TypeError, match="cannot pickle 'symtable entry' object"):
            copy.deepcopy(subject)

    def test_tables_refuse(self) -> None:
        table = build(self.SOURCE)
        function = table.lookup("f").get_namespace()
        cls = table.lookup("C").get_namespace()

        for subject in (table, function, cls):
            self.refuses(subject)

    def test_the_refusal_comes_before_the_cached_symbols(self) -> None:
        reached: list[int] = []

        class Recorder:
            def __reduce_ex__(self, protocol: Any) -> tuple[Any, ...]:
                reached.append(protocol)
                return (Recorder, ())

        table = build(self.SOURCE)
        table._symbols["os"] = Recorder()  # type: ignore[attr-defined]  # noqa: SLF001
        self.refuses(table)

        assert reached == []
        copy.deepcopy(table._symbols)  # type: ignore[attr-defined]  # noqa: SLF001
        assert len(reached) == 1, "the recorder does not notice being copied"

    def test_a_namespace_symbol_refuses(self) -> None:
        table = build(self.SOURCE)

        self.refuses(table.lookup("f"))
        self.refuses(table.lookup("C"))

    def test_other_symbols_round_trip(self) -> None:
        symbol = build(self.SOURCE).lookup("os")

        restored = [pickle.loads(pickle.dumps(symbol, p)) for p in self.PROTOCOLS]
        for other in [*restored, copy.deepcopy(symbol)]:
            assert vars(other) == vars(symbol)
            assert other.is_imported()
            assert other != symbol

    def test_a_symbol_pickle_grows_with_its_name(self) -> None:
        sizes = (2_000, 20_000, 200_000)
        pickles = [len(pickle.dumps(build("n" * s + " = 1\n").lookup("n" * s))) for s in sizes]

        for size, length in zip(sizes, pickles, strict=True):
            assert size < length < size + 500

    def test_a_shallow_copy_shares_the_table_and_its_symbols(self) -> None:
        table = build(self.SOURCE)
        duplicate = copy.copy(table)

        assert duplicate is not table and duplicate != table
        assert duplicate._table is table._table  # type: ignore[attr-defined]  # noqa: SLF001
        assert duplicate.lookup("os") is table.lookup("os")


class TestTablesAndSymbolsCompareByIdentity:
    """Equal content is not enough: only the cached object equals itself."""

    SOURCE = "def f():\n    x = 1\n"

    def test_two_builds_share_nothing(self) -> None:
        first, second = build(self.SOURCE), build(self.SOURCE)

        assert first != second
        assert first.lookup("f") != second.lookup("f")
        assert first.lookup("f").get_namespace() != second.lookup("f").get_namespace()

    def test_a_symbol_outlives_its_dropped_table_unequal_to_the_next(self) -> None:
        table = build(self.SOURCE)
        child = TestChildTablesKeepTheirCachesWhileHeld.child
        kept = child(table).lookup("x")
        gc.collect()

        again = child(table).lookup("x")

        assert vars(again) == vars(kept)
        assert again != kept


def walk(table: symtable.SymbolTable) -> list[tuple[str, str]]:
    found = [(table.get_name(), str(table.get_type()))]
    for child in table.get_children():
        found.extend(walk(child))
    return found


class TestVersionBoundaries:
    """The Version Notes, asserted on either side of each boundary."""

    def test_list_comprehensions_are_inlined_from_312(self) -> None:
        names = [name for name, _ in walk(build("def f(y):\n    return [x for x in y]\n"))]

        assert ("listcomp" in names) == (sys.version_info < (3, 12))

    def test_generator_expressions_keep_a_table(self) -> None:
        names = [name for name, _ in walk(build("g = (x for x in y)\n"))]

        assert ("<genexpr>" if sys.version_info >= (3, 15) else "genexpr") in names

    def test_lambda_and_genexpr_tables_are_bracketed_from_315(self) -> None:
        names = [name for name, _ in walk(build("f = lambda: 0\ng = (x for x in y)\n"))]

        if sys.version_info >= (3, 15):
            assert names == ["top", "<lambda>", "<genexpr>"]
        else:
            assert names == ["top", "lambda", "genexpr"]

    @pytest.mark.skipif(sys.version_info < (3, 12), reason="PEP 695 syntax is 3.12+")
    def test_pep_695_table_kinds(self) -> None:
        kinds = {kind for _, kind in walk(build("type A[U] = list[U]\ndef g[V: int](): pass\n"))}

        if sys.version_info >= (3, 13):
            assert {"type parameters", "type alias", "type variable"} <= kinds
        else:
            assert {"type parameter", "type alias", "TypeVar bound"} <= kinds

    def test_get_type_is_a_string_or_an_equal_enum_member(self) -> None:
        kind = build("x = 1\n").get_type()

        assert kind == "module"
        if sys.version_info >= (3, 13):
            assert kind is symtable.SymbolTableType.MODULE  # type: ignore[attr-defined]
            assert [m.value for m in symtable.SymbolTableType] == [  # type: ignore[attr-defined]
                "module",
                "function",
                "class",
                "annotation",
                "type alias",
                "type parameters",
                "type variable",
            ]
        else:
            assert type(kind) is str
            assert not hasattr(symtable, "SymbolTableType")

    @pytest.mark.skipif(sys.version_info < (3, 13), reason="added in 3.13")
    def test_a_member_behaves_as_its_string(self) -> None:
        for member in symtable.SymbolTableType:  # type: ignore[attr-defined]
            assert str(member) == format(member) == member.value
            assert type(str(member)) is str
            assert hash(member) == hash(member.value)
            assert copy.copy(member) is copy.deepcopy(member) is member
            for protocol in range(pickle.HIGHEST_PROTOCOL + 1):
                assert pickle.loads(pickle.dumps(member, protocol)) is member

    def test_annotate_tables_from_314(self) -> None:
        with_def = walk(build("def f(): pass\n"))
        annotated_class = walk(build("class C:\n    x: int\n"))
        local_annotation = build("def f():\n    x: int = 1\n").lookup("f").get_namespace()
        plain = walk(build("x = 1\nclass D: pass\n"))

        expected = sys.version_info >= (3, 14)
        assert (("__annotate__", "annotation") in with_def) == expected
        assert (("__annotate__", "annotation") in annotated_class) == expected
        inside = [(c.get_name(), str(c.get_type())) for c in local_annotation.get_children()]
        assert inside == ([("__annotate__", "annotation")] if expected else [])
        assert all(name != "__annotate__" for name, _ in plain)

    def test_the_command_line(self, tmp_path: pathlib.Path) -> None:
        script = tmp_path / "sample.py"
        script.write_text("def f(a):\n    return a\n", encoding="utf-8")

        result = subprocess.run(
            [sys.executable, "-m", "symtable", str(script)],
            capture_output=True,
            text=True,
            timeout=60,
            stdin=subprocess.DEVNULL,
            check=False,
        )

        if sys.version_info >= (3, 13):
            assert result.returncode == 0, result.stderr
            assert "symbol table for function 'f'" in result.stdout
            assert "local symbol 'a'" in result.stdout
        else:
            assert "symbol table for" not in result.stdout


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
    """Each block runs in its own subprocess and asserts its own result."""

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
        line, source = next((n, s) for n, s in _blocks() if "== ('step',)" in s)
        mutated = source.replace("== ('step',)", "== ('total',)", 1)

        assert mutated != source, f"the mutation matched nothing in {PAGE.name}:{line}"
        assert _run_block(mutated, tmp_path).returncode != 0
