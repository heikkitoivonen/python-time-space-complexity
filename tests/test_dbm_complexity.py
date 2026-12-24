"""Tests for docs/stdlib/dbm.md.

The page prices each backend separately: `dbm.sqlite3` as indexed lookups and
whole-table scans, `dbm.ndbm` and `dbm.gnu` as hash buckets with a cached key
count, and `dbm.dumb` as an in-memory index beside a data file. The
`dbm.sqlite3` and `dbm.ndbm` bounds are settled by timing pairs of databases
of 1,000 and 100,000 keys (500 and 4,000 for the quadratic `clear()`), space
by traced allocation against a 10,000,000-byte value, and `dbm.dumb` mostly by
observation: a recording stand-in for the module's `_io` lists every file it
opens, and a wrapper around its index commit records each rewrite. The
`dbm.sqlite3` databases are built directly through `sqlite3` in the file
`dbm.sqlite3.open()` creates, so the build does not pay one commit per key.

Measurement scope:

* `dbm.sqlite3.open()` costs under 3x at 100x the keys, and a lookup, and a
  delete followed by a store of the same key, each cost under 5x there: a scan
  would cost about 100x. `len()` and `bool()` each cost more than 10x at 100x
  the keys, measured as the fastest of five calls on one open database, so a
  cached count would have made them flat.
* Reading the 10,000,000-byte value from `dbm.sqlite3`, and `key in db` for
  its key, each peak above 9,000,000 traced bytes, where the same calls for a
  one-byte value peak under 100,000: `in` fetches the value it does not return.
* Iterating 100,000 `dbm.sqlite3` keys without keeping them peaks under
  100,000 bytes; the same database's `keys()` peaks above 1,000,000.
* `items()`, `values()` and `clear()` over 50 `dbm.sqlite3` keys are observed
  through SQLite's trace callback on the connection `dbm.sqlite3` opens: at
  least one `SELECT` per key for the first two, and exactly one value lookup
  and one `DELETE` per key for `clear()`, where one statement for the whole
  walk would be one. Comparing those 50 keys with an empty dict looks up all
  50 values. `iter()` runs no statement; walking the iterator runs one.
* `sqlite3.reorganize()` (3.15+): deleting 28 of 30 keys leaves the file its
  full size after `close()`; with `reorganize()` it is still full size before
  `close()` and under a fifth of it after, holding the two remaining pairs.
  That pair of sizes assumes write-ahead logging with SQLite's default
  checkpoint threshold. SQLite's progress handler, called every ten
  virtual-machine steps, counts 8 to 12 times the calls for 20,000 keys that
  it does for 2,000, where a statement per pair of keys would make 100 times
  as many; what one step costs is not counted. In a timing test, twenty
  2,000,000-byte values cost more than 5x twenty one-byte ones.
* `with db:` binds the database itself on `dbm.dumb`, `dbm.ndbm` and
  `dbm.sqlite3`; after the block the object reports that it is closed and the
  file holds what was stored in it.
* A `dbm.sqlite3` store is visible through a second handle on the same file
  before the first handle is closed. A store replacing a value is not seen by
  a handle opened with `flag="r"` before the writer closes, and is seen by one
  opened after. The write-ahead log file
  exists and is non-empty after 100 stores, and is gone after `close()`, and
  a new handle reads back exactly the 100 pairs stored.
* The v term in the `dbm.sqlite3` delete and store rows covers the value
  removed: in a timing test, deleting a 64,000,000-byte value, and replacing
  one with a single byte, each cost more than 5x the same operation on a
  one-byte value.
* `dbm.ndbm.open()` costs under 3x at 100x the keys. On the 100,000-key
  database, the first `len()` after a store costs more than 100x a second
  `len()`: counted once, then cached. Timed alone, right after a store and
  delete of a scratch key has emptied the cache, `bool()` costs under 1/100
  of `len()` there from 3.12, and more than 1/10 of it before 3.12, where it
  calls `len()`. The b term: a file that held 20,000 keys, all deleted, makes
  `len()` and `bool()` each cost more than 50x what they cost on a new file
  (both files have had the scratch key stored and deleted before each call).
  `key in db` for a 10,000,000-byte value costs more than 50x the same check
  for a one-byte value, and so do `del db[key]`, `clear()` (3.13+), and an
  uncached `len()`, `bool()` and `keys()` on a file holding that one key.
  Counting 32 keys with 1,000,000-byte values costs more than 8x counting one,
  so `len()` reads every value and not only the first. `clear()` (3.13+) on
  4,000 keys costs more than 20x `clear()` on 500, where linear would be 8x
  and quadratic 64x; b grows with n there, so this is the n·b term with b
  proportional to n.
* `dbm.dumb`: opening 20,000 keys peaks at more than 5x opening 200, and
  opening the 20,000 with `flag='n'` peaks at under a fifth of opening them
  with `'w'`. In a timing test, deleting one key from 20,000 costs more than
  5x deleting one from 200. By the recording `_io`: `key in db`, `len()` and
  `bool()` open no file; a lookup opens only the data file, once; storing a
  new key appends to the index file and never rewrites it, and replacing a
  value opens only the data file; a delete rewrites the index file once;
  `sync()` with nothing written opens nothing, and after a store rewrites the
  index once, as `close()` does; iterating `values()` opens the data file
  once per key. `clear()` on 50 keys reads the data file 50 times and
  commits the index 50 times, writing 50 x 49 / 2 index entries in all. A
  replacement too large for its old blocks grows the data file, and a later
  new key grows it again rather than reusing the abandoned blocks; a
  replacement that fits leaves it unchanged. Comparing 10 keys with an empty
  dict reads the data file 10 times. A database whose last reference goes
  away with a moved value unsynchronized rewrites the index once, and the
  file reopens with that value.
* `dumbdbm.reorganize()` (3.15+), on 50 keys of which 48 are deleted and one
  replaced by 2,000 bytes, opens the data file once, rewrites the index once,
  opens nothing else, and leaves exactly the five 512-byte blocks the two
  values fill. Over 40 values of 1,000,000 bytes it peaks between 900,000 and
  5,000,000 traced bytes.
* `dbm.error` is a tuple holding `OSError`, and every importable backend's
  `error` is `OSError` or a subclass of it. `dbm.sqlite3.error` is raised by
  opening a missing file read-only, and `except dbm.error` catches it.
  `dbm.whichdb()` on a 10,000,000-byte file of unknown format peaks under
  500,000 traced bytes and returns `""`.
* On 3.13+ `dbm.open(path, "c")` for a new file makes a database that
  `dbm.whichdb()` reports as `dbm.sqlite3`; before 3.13 the module does not
  exist. Opened with `"n"` over a `dbm.dumb` database, it leaves that
  database's files, which `dbm.whichdb()` and `dbm.open(path, "r")` then find.
  A `dbm.ndbm` database has `clear()` exactly from 3.13, where that
  backend is built.
* Which backends iterate: on every version a `dbm.ndbm` database is not
  iterable and has no `items()` or `values()` attribute while its `keys()`
  lists every key, and a `dbm.dumb` database iterates, and its `items()` is a
  list.
* Every fenced Python block runs in its own subprocess and working directory
  on every version, except the SQLite block, which is about `dbm.sqlite3` and
  is skipped before 3.13. The examples that use `dbm.open()` hold whichever
  backend it picks. A mutated assertion in one block is asserted to make it
  fail.

Not settled here:

* The `dbm.gnu` table. `dbm.gnu` cannot be imported on this project's builds
  (CPython has no `_gdbm` without the GDBM library), so it is listed by the
  API audit as an import error and its rows are read from the official
  documentation and Modules/_gdbmmodule.c on each supported version, not
  tested: `open()`, `open_flags`, `error`, the single-key rows, `key in`
  calling `gdbm_exists()`, the cached `len()`, `bool()`,
  `firstkey()`/`nextkey()`, `keys()`, `reorganize()`, `sync()`, `clear()` and
  `close()`. Its type's slots and method table supply the same dunders as
  `dbm.ndbm`'s: `__getitem__`, `__setitem__`, `__delitem__`, `__contains__`,
  `__len__`, `__enter__`, which returns the object, `__exit__`, which calls
  `close()`, and `__bool__` from 3.12. `bool()` and `clear()` call
  `gdbm_firstkey()`; that GDBM's first-key walk passes emptied buckets, making
  both follow b as `dbm.ndbm`'s do, is the GDBM library's behaviour, as are
  the O(1) average key search, `open()` reading the bucket directory, and the
  sync, close and reorganize costs. The v and V terms are the library's too,
  taken from calling GDBM 1.23 through ctypes: `gdbm_exists()`, `gdbm_delete()`, a
  replacing `gdbm_store()` and `gdbm_firstkey()` each cost over 50x as much
  for a 10,000,000-byte value as for a one-byte one, as does a whole
  `gdbm_firstkey()`/`gdbm_nextkey()` walk of ten such values, and each of the
  four calls grows the process by at least the length of a 100,000,000-byte
  value, while `gdbm_count()`, behind `len()`, costs the same for either.
* The `dbm.ndbm` single-key rows other than `in`, and `close()`, are the ndbm
  library's: Berkeley DB on the builds measured, GDBM's emulation or the
  system's own elsewhere. Every `dbm.ndbm` measurement is of the library this
  build reports; that a build on GDBM's emulation opens in O(b), as
  `dbm.gnu.open()` does, is not measured. The space of `key in db` on
  `dbm.ndbm` is the library's own copy of the value, which tracemalloc does
  not see; the same holds for `len()`, `bool()`, `keys()` and `clear()`, and
  for the record GDBM's emulation reads to replace or delete a key. On
  Berkeley DB the process's peak resident size grows by the length of a
  100,000,000-byte value for `in`, `len()`, `bool()` and `keys()`, and by
  nothing for `del` and for replacing that value with one byte. That deleted
  keys leave b unchanged is inferred from the emptied file's walk cost, not
  read from the file.
* The log n in the `dbm.sqlite3` lookup, store and delete rows is SQLite's
  B-tree depth; the timings exclude a scan but cannot tell O(log n) from O(1).
  Likewise the `items()` and `clear()` rows' n log n is one statement per key,
  observed as a count, not timed. The O(w) close is SQLite's checkpoint of
  its write-ahead log; the test shows the log is folded into the database on
  close, not how that cost scales. `sqlite3.reorganize()` is one `VACUUM`,
  and the disk space it takes, up to twice the database's, is from the
  official documentation.
* The O(w) space of `sqlite3.close()` is the index of log frames SQLite's
  checkpoint sorts, native memory read from its source.
* That a walk of `dbm.dumb`'s index passes the places of deleted keys is the
  dictionary's behaviour, so the page counts them in n; no test deletes many
  keys and then iterates.
* The `dbm.ndbm` tests with large values are skipped on macOS unless the
  build uses Berkeley DB: the documentation warns that macOS's own ndbm
  library corrupts a file given one, and `dbm.ndbm.library` is "GNU gdbm" for
  that library and for GDBM's emulation alike (Modules/_dbmmodule.c), so the
  two cannot be told apart.
* `reorganize()` on `dbm.dumb` is observed on an index already synchronized;
  with changes pending it first writes the index once more.
* The sort in `dumbdbm.reorganize()`, the n log n in its row, is read from
  Lib/dbm/dumb.py; keys already in file order sort in O(n).
* `==` was compared only with a plain dict; a database on the other side costs
  its own backend's `items()`.
* `dbm.dumb`'s `close()` is O(n) for releasing the index as well as for the
  rewrite; only the rewrite is observed.
* Only short keys are used, and one large value; key length is not varied.
  The `dbm.ndbm` membership test assumes the library accepts a
  10,000,000-byte value. Keys hash evenly here; hash prefixes skewed enough
  to grow GDBM's directory faster than its buckets are outside the page's
  assumption that b is O(n). Bounds read with n >= 1: `clear()` on an
  already-empty `dbm.ndbm` or `dbm.gnu` file still makes one O(b) walk.
* `dbm.ndbm.error.winerror` and `dbm.sqlite3.error.winerror`, which the audit
  lists for classification, are `OSError` attributes inherited by both
  exception classes, not `dbm` APIs.
"""

from __future__ import annotations

import dbm
import dbm.dumb
import importlib
import importlib.util
import io
import os
import pathlib
import re
import sqlite3
import subprocess
import sys
import textwrap
import time
import tracemalloc
from collections.abc import Callable
from typing import Any

import pytest

PAGE = pathlib.Path(__file__).parent.parent / "docs" / "stdlib" / "dbm.md"
EXPECTED_BLOCKS = 10
HAS_SQLITE_BACKEND = sys.version_info >= (3, 13)


def importable_ndbm() -> Any:
    if sys.platform == "win32":
        pytest.skip("platform: Windows builds have no dbm.ndbm")
    try:
        return importlib.import_module("dbm.ndbm")
    except ImportError:
        pytest.skip("missing ndbm: this build has no ndbm")


def ndbm_for_large_values() -> Any:
    ndbm = importable_ndbm()
    if sys.platform == "darwin" and ndbm.library != "Berkeley DB":
        pytest.skip("platform: macOS's own ndbm library corrupts a file given a large value")
    return ndbm


SQLITE_ONLY = pytest.mark.skipif(not HAS_SQLITE_BACKEND, reason="dbm.sqlite3 is 3.13+")
REORGANIZE_ONLY = pytest.mark.skipif(
    sys.version_info < (3, 15), reason="reorganize() on dbm.sqlite3 and dbm.dumb is 3.15+"
)
BIG = 10_000_000


def best_ns(func: Callable[[], Any], repeats: int = 5) -> float:
    """Fastest of `repeats` runs, in nanoseconds."""
    best: float | None = None
    for _ in range(repeats):
        start = time.perf_counter_ns()
        func()
        elapsed = time.perf_counter_ns() - start
        best = elapsed if best is None else min(best, elapsed)
    assert best is not None
    return best


def cost_ratio(func: Callable[[], Any], baseline: Callable[[], Any], rounds: int = 50) -> float:
    """Fastest run of `func` over the fastest of `baseline`, taking turns.

    Alternating puts a slow spell of the machine on both sides, where timing one
    after the other can put all of it on a call that lasts microseconds.
    """
    pairs = [(best_ns(func, 1), best_ns(baseline, 1)) for _ in range(rounds)]
    return min(pair[0] for pair in pairs) / min(pair[1] for pair in pairs)


def peak_bytes(func: Callable[[], Any]) -> int:
    """Peak traced allocation while func runs."""
    tracemalloc.start()
    try:
        func()
        return tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()


def sqlite_backend() -> Any:
    return importlib.import_module("dbm.sqlite3")


def build(path: pathlib.Path, keys: int) -> pathlib.Path:
    """A dbm.sqlite3 file holding `keys` short pairs plus b"big" and b"small"."""
    with sqlite_backend().open(path, "c"):
        pass
    connection = sqlite3.connect(path)
    try:
        (table,) = connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchone()
        columns = [row[1] for row in connection.execute(f'PRAGMA table_info("{table}")')]
        assert columns == ["key", "value"], columns
        rows = [(b"k%d" % i, b"v") for i in range(keys)]
        rows += [(b"big", b"x" * BIG), (b"small", b"x")]
        connection.executemany(f'INSERT INTO "{table}" VALUES (?, ?)', rows)
        connection.commit()
    finally:
        connection.close()
    return path


@pytest.fixture(scope="module")
def databases(tmp_path_factory: pytest.TempPathFactory) -> tuple[pathlib.Path, pathlib.Path]:
    if not HAS_SQLITE_BACKEND:
        pytest.skip("version: dbm.sqlite3 is 3.13+")
    directory = tmp_path_factory.mktemp("dbm")
    return build(directory / "small.sqlite", 1_000), build(directory / "large.sqlite", 100_000)


@pytest.fixture
def statements(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Every SQL statement run on a connection opened while the test runs."""
    seen: list[str] = []
    real_connect = sqlite3.connect

    def connect(*args: Any, **kwargs: Any) -> sqlite3.Connection:
        connection = real_connect(*args, **kwargs)
        connection.set_trace_callback(seen.append)
        return connection

    monkeypatch.setattr(sqlite3, "connect", connect)
    return seen


@SQLITE_ONLY
class TestSingleKeyOperationsAreIndexed:
    """`open()` O(1); `db[key]`, `del db[key]` O(log n + v): no scan of the keys."""

    @pytest.mark.timing
    def test_opening_does_not_follow_the_keys(
        self, databases: tuple[pathlib.Path, pathlib.Path]
    ) -> None:
        small, large = databases
        backend = sqlite_backend()

        def opening(path: pathlib.Path) -> Callable[[], None]:
            return lambda: backend.open(path, "r").close()

        ratio = cost_ratio(opening(large), opening(small))

        assert ratio < 3, f"100x the keys cost x{ratio:.1f} to open"

    @pytest.mark.timing
    def test_a_lookup_does_not_follow_the_keys(
        self, databases: tuple[pathlib.Path, pathlib.Path]
    ) -> None:
        backend = sqlite_backend()
        small, large = (backend.open(path, "r") for path in databases)
        try:
            ratio = best_ns(lambda: large[b"k500"]) / best_ns(lambda: small[b"k500"])
        finally:
            small.close()
            large.close()

        assert ratio < 5, f"100x the keys cost x{ratio:.1f} per lookup"

    @pytest.mark.timing
    def test_a_delete_does_not_follow_the_keys(
        self, databases: tuple[pathlib.Path, pathlib.Path]
    ) -> None:
        backend = sqlite_backend()
        small, large = (backend.open(path, "w") for path in databases)

        def replacing(db: Any) -> Callable[[], None]:
            def step() -> None:
                del db[b"k500"]
                db[b"k500"] = b"v"

            return step

        try:
            ratio = best_ns(replacing(large)) / best_ns(replacing(small))
        finally:
            small.close()
            large.close()

        assert ratio < 5, f"100x the keys cost x{ratio:.1f} per delete and store"


@SQLITE_ONLY
class TestRemovingAValueCostsItsLength:
    """`del db[key]` and replacing `db[key]`: the v term includes the old value."""

    @pytest.mark.timing
    @pytest.mark.parametrize("operation", ["delete", "replace"])
    def test_a_large_old_value_costs_more_to_remove(
        self, tmp_path: pathlib.Path, operation: str
    ) -> None:
        db = sqlite_backend().open(tmp_path / "values.sqlite", "c")

        def cost(size: int) -> float:
            best: float | None = None
            for _ in range(3):
                db[b"key"] = b"x" * size
                start = time.perf_counter_ns()
                if operation == "delete":
                    del db[b"key"]
                else:
                    db[b"key"] = b"y"
                elapsed = time.perf_counter_ns() - start
                best = elapsed if best is None else min(best, elapsed)
            assert best is not None
            return best

        try:
            cost(1)
            ratio = cost(64_000_000) / cost(1)
        finally:
            db.close()

        assert ratio > 5, f"a 64 MB old value cost only x{ratio:.1f} to {operation}"


@SQLITE_ONLY
class TestReadsCostTheValue:
    """`db[key]` and `key in db`: O(v) space, and `in` fetches the value."""

    @pytest.mark.serial
    @pytest.mark.parametrize("probe", ["subscript", "contains"])
    def test_the_peak_follows_the_value(
        self, databases: tuple[pathlib.Path, pathlib.Path], probe: str
    ) -> None:
        db = sqlite_backend().open(databases[0], "r")
        try:

            def read(key: bytes) -> Callable[[], Any]:
                return (lambda: db[key]) if probe == "subscript" else (lambda: key in db)

            read(b"small")()
            small = peak_bytes(read(b"small"))
            big = peak_bytes(read(b"big"))
        finally:
            db.close()

        assert small < 100_000, f"a one-byte value peaked at {small} B"
        assert big > 9_000_000, f"a {BIG}-byte value peaked at only {big} B"


@SQLITE_ONLY
class TestWholeDatabaseOperationsScan:
    """`len(db)` and `bool(db)` O(n), iteration O(n) time and O(1) space,
    `keys()` O(n) space."""

    @pytest.mark.timing
    @pytest.mark.parametrize("count", [len, bool], ids=["len", "bool"])
    def test_counting_scans_the_keys_on_every_call(
        self, databases: tuple[pathlib.Path, pathlib.Path], count: Callable[[Any], object]
    ) -> None:
        backend = sqlite_backend()
        small, large = (backend.open(path, "r") for path in databases)
        try:
            ratio = best_ns(lambda: count(large)) / best_ns(lambda: count(small))
        finally:
            small.close()
            large.close()

        assert ratio > 10, f"100x the keys cost only x{ratio:.1f} per {count.__name__}()"

    @pytest.mark.serial
    def test_iteration_streams_and_keys_builds_a_list(
        self, databases: tuple[pathlib.Path, pathlib.Path]
    ) -> None:
        db = sqlite_backend().open(databases[1], "r")

        def walk() -> None:
            for _ in db:
                pass

        try:
            walk()
            streamed = peak_bytes(walk)
            listed = peak_bytes(db.keys)
        finally:
            db.close()

        assert streamed < 100_000, f"iterating 100,000 keys peaked at {streamed} B"
        assert listed > 1_000_000, f"keys() of 100,000 keys peaked at only {listed} B"


@SQLITE_ONLY
class TestStatementsPerKey:
    """`items()` and `values()` look up each key on top of the key scan, and
    `clear()` runs one `DELETE` per key. `==` looks up every value, and `iter()`
    waits for the first `next()` to run its query."""

    @staticmethod
    def _fifty(path: pathlib.Path) -> Any:
        db = sqlite_backend().open(path, "c")
        for index in range(50):
            db[b"k%d" % index] = b"v"
        return db

    @pytest.mark.parametrize("view", ["items", "values"])
    def test_one_select_per_key(
        self, tmp_path: pathlib.Path, statements: list[str], view: str
    ) -> None:
        with self._fifty(tmp_path / "fifty.sqlite") as db:
            statements.clear()
            walked = list(getattr(db, view)())
            selects = [text for text in statements if text.lstrip().upper().startswith("SELECT")]

        assert len(walked) == 50
        assert len(selects) >= 50, f"{len(selects)} SELECT statements for 50 keys"

    def test_clear_deletes_key_by_key(self, tmp_path: pathlib.Path, statements: list[str]) -> None:
        with self._fifty(tmp_path / "fifty.sqlite") as db:
            statements.clear()
            db.clear()
            assert len(db) == 0

        def starting(prefix: str) -> int:
            return sum(text.lstrip().upper().startswith(prefix) for text in statements)

        assert starting("DELETE") == 50, f"{starting('DELETE')} DELETE statements for 50 keys"
        assert starting("SELECT VALUE") == 50, f"{starting('SELECT VALUE')} lookups for 50 keys"

    def test_equality_reads_every_value(
        self, tmp_path: pathlib.Path, statements: list[str]
    ) -> None:
        """`db == {}` looks up all 50 values, though the sizes already differ."""
        with self._fifty(tmp_path / "fifty.sqlite") as db:
            statements.clear()
            assert db != {}
            lookups = [text for text in statements if text.startswith("SELECT value")]
            assert db == {b"k%d" % index: b"v" for index in range(50)}

        assert len(lookups) == 50, f"{len(lookups)} lookups for 50 keys"

    def test_iter_runs_no_query_until_the_first_key(
        self, tmp_path: pathlib.Path, statements: list[str]
    ) -> None:
        with self._fifty(tmp_path / "fifty.sqlite") as db:
            statements.clear()
            walk = iter(db)
            assert statements == []
            assert len(list(walk)) == 50
            assert len(statements) == 1


@SQLITE_ONLY
class TestSqliteReorganize:
    """`sqlite3.reorganize()`: O(n + V), gives back the space deleted keys left."""

    @REORGANIZE_ONLY
    def test_the_file_shrinks_by_close_and_keeps_its_pairs(self, tmp_path: pathlib.Path) -> None:
        def deleted(name: str, *, reorganize: bool) -> tuple[int, int, int]:
            """File sizes full, after the deletes, and after closing."""
            path = tmp_path / name
            with sqlite_backend().open(path, "n") as db:
                for index in range(30):
                    db[b"k%d" % index] = b"%d" % index * 5_000
            full = path.stat().st_size
            with sqlite_backend().open(path, "w") as db:
                for index in range(28):
                    del db[b"k%d" % index]
                if reorganize:
                    db.reorganize()
                before_close = path.stat().st_size
            with sqlite_backend().open(path, "r") as db:
                assert dict(db.items()) == {b"k28": b"28" * 5_000, b"k29": b"29" * 5_000}
            return full, before_close, path.stat().st_size

        full, _, kept = deleted("kept", reorganize=False)
        assert kept == full, "deleting alone does not shrink the file"

        full, before_close, closed = deleted("rebuilt", reorganize=True)
        assert before_close == full, "the rebuilt copy is still in the write-ahead log"
        assert closed * 5 < full, f"{full} B with 30 keys, {closed} B rebuilt with 2"

    @REORGANIZE_ONLY
    def test_the_steps_are_linear_in_the_keys(
        self, tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Counts SQLite's virtual-machine steps, ten at a time, not the cost of each."""
        ticks = 0
        real_connect = sqlite3.connect

        def tick() -> int:
            nonlocal ticks
            ticks += 1
            return 0

        def steps(keys: int) -> int:
            nonlocal ticks
            path = tmp_path / f"steps{keys}.sqlite"
            sqlite_backend().open(path, "c").close()
            connection = real_connect(path)
            rows = ((b"k%d" % index, b"v") for index in range(keys))
            connection.executemany("INSERT INTO Dict VALUES (?, ?)", rows)
            connection.commit()
            connection.close()
            with sqlite_backend().open(path, "w") as db:
                ticks = 0
                db.reorganize()
                return ticks

        def connect(*args: Any, **kwargs: Any) -> sqlite3.Connection:
            connection = real_connect(*args, **kwargs)
            connection.set_progress_handler(tick, 10)
            return connection

        monkeypatch.setattr(sqlite3, "connect", connect)
        small, large = steps(2_000), steps(20_000)

        assert small > 200, f"only {small} ticks for 2,000 keys"
        assert 8 < large / small < 12, f"10x the keys: {small} ticks, then {large}"

    @pytest.mark.timing
    @REORGANIZE_ONLY
    def test_the_cost_follows_the_values(self, tmp_path: pathlib.Path) -> None:
        def cost(size: int) -> float:
            with sqlite_backend().open(tmp_path / f"values{size}.sqlite", "c") as db:
                for index in range(20):
                    db[b"k%d" % index] = b"x" * size
                return best_ns(db.reorganize, 3)

        ratio = cost(2_000_000) / cost(1)

        assert ratio > 5, f"40 MB of values cost only x{ratio:.1f} what 20 bytes do"


class TestContextManager:
    """`with db:` returns the database itself, and leaving the block closes it."""

    @pytest.mark.parametrize("name", ["dbm.dumb", "dbm.ndbm", "dbm.sqlite3"])
    def test_the_block_closes_what_it_was_given(self, tmp_path: pathlib.Path, name: str) -> None:
        if name == "dbm.sqlite3" and not HAS_SQLITE_BACKEND:
            pytest.skip("version: dbm.sqlite3 is 3.13+")
        backend = importable_ndbm() if name == "dbm.ndbm" else importlib.import_module(name)
        db = backend.open(str(tmp_path / "context"), "c")
        with db as entered:
            assert entered is db
            db[b"key"] = b"value"
            assert len(db) == 1

        with pytest.raises(backend.error, match="already been closed"):
            len(db)
        with backend.open(str(tmp_path / "context"), "r") as reopened:
            assert reopened[b"key"] == b"value"


@SQLITE_ONLY
class TestWritesAndClose:
    """A store is committed immediately; `close()` folds the write-ahead log back."""

    def test_a_store_is_visible_to_another_handle_before_close(
        self, tmp_path: pathlib.Path
    ) -> None:
        backend = sqlite_backend()
        path = tmp_path / "shared.sqlite"
        writer = backend.open(path, "c")
        try:
            writer[b"key"] = b"value"
            with backend.open(path, "w") as reader:
                assert reader[b"key"] == b"value"
        finally:
            writer.close()

    def test_a_read_only_handle_can_miss_a_store_until_close(self, tmp_path: pathlib.Path) -> None:
        backend = sqlite_backend()
        path = tmp_path / "stale.sqlite"
        with backend.open(path, "c") as db:
            db[b"key"] = b"old"

        with backend.open(path, "w") as writer:
            writer[b"key"] = b"new"
            with backend.open(path, "r") as reader:
                assert reader[b"key"] == b"old"

        with backend.open(path, "r") as reader:
            assert reader[b"key"] == b"new"

    def test_close_folds_the_write_ahead_log_into_the_file(self, tmp_path: pathlib.Path) -> None:
        backend = sqlite_backend()
        path = tmp_path / "wal.sqlite"
        log = tmp_path / "wal.sqlite-wal"
        db = backend.open(path, "c")
        for index in range(100):
            db[b"%d" % index] = b"x" * 100
        assert log.exists() and log.stat().st_size > 0, "the stores went to the log"

        db.close()

        assert not log.exists()
        with backend.open(path, "r") as reopened:
            assert dict(reopened.items()) == {b"%d" % i: b"x" * 100 for i in range(100)}


class TestErrors:
    """`dbm.error` catches every backend's error; `dbm.sqlite3.error` is an `OSError`."""

    def test_every_backend_error_is_an_oserror(self) -> None:
        assert isinstance(dbm.error, tuple) and OSError in dbm.error
        names = ["dbm.dumb", "dbm.ndbm", "dbm.gnu", "dbm.sqlite3"]
        backends = [m for m in names if importlib.util.find_spec(m) is not None]
        checked = 0
        for name in backends:
            try:
                module = importlib.import_module(name)
            except ImportError:
                continue
            assert issubclass(module.error, OSError), name
            checked += 1
        assert checked >= 1
        assert dbm.dumb.error is OSError

    @SQLITE_ONLY
    def test_a_missing_file_opened_read_only_raises_it(self, tmp_path: pathlib.Path) -> None:
        backend = sqlite_backend()
        assert issubclass(backend.error, OSError)

        with pytest.raises(dbm.error) as caught:
            backend.open(tmp_path / "missing.sqlite")

        assert isinstance(caught.value, backend.error)


class TestWhichdbReadsAHeader:
    """`dbm.whichdb()` O(1): it reads at most 16 bytes of a file."""

    @pytest.mark.serial
    def test_a_large_unknown_file_is_not_read(self, tmp_path: pathlib.Path) -> None:
        path = tmp_path / "unknown"
        path.write_bytes(b"\x01" * BIG)

        result: list[str | None] = []
        peak = peak_bytes(lambda: result.append(dbm.whichdb(str(path))))

        assert result == [""]
        assert peak < BIG // 20, f"whichdb() of a {BIG}-byte file peaked at {peak} B"


@pytest.fixture(scope="module")
def ndbm_databases(tmp_path_factory: pytest.TempPathFactory) -> tuple[str, str]:
    """dbm.ndbm files of 1,000 and 100,000 short pairs."""
    ndbm = importable_ndbm()
    directory = tmp_path_factory.mktemp("ndbm")
    paths: list[str] = []
    for keys in (1_000, 100_000):
        path = str(directory / f"ndbm{keys}")
        with ndbm.open(path, "n") as db:
            for index in range(keys):
                db[b"k%d" % index] = b"v"
        paths.append(path)
    return paths[0], paths[1]


def probe_after_a_write(db: Any, probe: Callable[[Any], object], repeats: int = 3) -> float:
    """Fastest `probe(db)`, in nanoseconds, each timed right after a store and
    delete of a scratch key has emptied the cached key count."""
    best: float | None = None
    for _ in range(repeats):
        db[b"scratch"] = b"v"
        del db[b"scratch"]
        start = time.perf_counter_ns()
        probe(db)
        elapsed = time.perf_counter_ns() - start
        best = elapsed if best is None else min(best, elapsed)
    assert best is not None
    return best


class TestNdbm:
    """`dbm.ndbm`: O(1) open, an O(b + V) key count cached until the next write,
    `bool()` stopping at the first key from 3.12 but still walking emptied
    buckets, `in`, a key walk and a delete each reaching the value, and
    `clear()` quadratic in the keys."""

    @pytest.mark.timing
    def test_opening_does_not_follow_the_keys(self, ndbm_databases: tuple[str, str]) -> None:
        ndbm = importable_ndbm()
        small, large = ndbm_databases

        def opening(path: str) -> Callable[[], None]:
            return lambda: ndbm.open(path, "r").close()

        ratio = cost_ratio(opening(large), opening(small))

        assert ratio < 3, f"100x the keys cost x{ratio:.1f} to open"

    @pytest.mark.timing
    def test_len_counts_once_then_caches(self, ndbm_databases: tuple[str, str]) -> None:
        ndbm = importable_ndbm()
        with ndbm.open(ndbm_databases[1], "w") as db:
            db[b"k1"] = b"v"
            start = time.perf_counter_ns()
            first = len(db)
            counted = time.perf_counter_ns() - start
            cached = best_ns(lambda: len(db))

        assert first == 100_000
        assert counted > 100 * cached, f"first len() {counted} ns, cached {cached} ns"

    @pytest.mark.timing
    def test_bool_counts_only_before_312(self, ndbm_databases: tuple[str, str]) -> None:
        ndbm = importable_ndbm()
        with ndbm.open(ndbm_databases[1], "w") as db:
            counting = probe_after_a_write(db, len)
            truth = probe_after_a_write(db, bool)

        if sys.version_info >= (3, 12):
            assert truth < counting / 100, f"bool() {truth} ns, len() {counting} ns"
        else:
            assert truth > counting / 10, f"bool() {truth} ns, len() {counting} ns"

    @pytest.mark.timing
    @pytest.mark.parametrize("probe", [len, bool], ids=["len", "bool"])
    def test_an_emptied_file_is_still_walked(
        self, tmp_path: pathlib.Path, probe: Callable[[Any], object]
    ) -> None:
        ndbm = importable_ndbm()

        def emptied(keys: int) -> float:
            with ndbm.open(str(tmp_path / f"emptied{keys}"), "n") as db:
                for index in range(keys):
                    db[b"k%d" % index] = b"v"
                for key in db.keys():
                    del db[key]
                assert len(db) == 0
                return probe_after_a_write(db, probe)

        ratio = emptied(20_000) / emptied(0)

        assert ratio > 50, f"20,000 deleted keys cost only x{ratio:.1f} per {probe.__name__}()"

    @pytest.mark.timing
    def test_membership_fetches_the_value(self, tmp_path: pathlib.Path) -> None:
        ndbm = ndbm_for_large_values()
        path = str(tmp_path / "values")
        with ndbm.open(path, "n") as db:
            db[b"big"] = b"x" * BIG
            db[b"small"] = b"x"
        with ndbm.open(path, "r") as db:
            assert b"big" in db and b"small" in db
            ratio = best_ns(lambda: b"big" in db) / best_ns(lambda: b"small" in db)

        assert ratio > 50, f"a {BIG}-byte value cost only x{ratio:.1f} to test for"

    @pytest.mark.timing
    @pytest.mark.parametrize(
        "probe", [len, bool, lambda db: db.keys()], ids=["len", "bool", "keys"]
    )
    def test_reaching_a_key_reads_its_value(
        self, tmp_path: pathlib.Path, probe: Callable[[Any], object]
    ) -> None:
        """One key: the v that `bool()` pays, and one key's share of V in a walk."""
        ndbm = ndbm_for_large_values()

        def cost(size: int) -> float:
            with ndbm.open(str(tmp_path / f"one{size}"), "n") as db:
                db[b"key"] = b"x" * size
                return probe_after_a_write(db, probe)

        ratio = cost(BIG) / cost(1)

        assert ratio > 50, f"a {BIG}-byte value cost only x{ratio:.1f}"

    @pytest.mark.timing
    def test_counting_reads_every_value(self, tmp_path: pathlib.Path) -> None:
        ndbm = ndbm_for_large_values()

        def cost(keys: int) -> float:
            with ndbm.open(str(tmp_path / f"every{keys}"), "n") as db:
                for index in range(keys):
                    db[b"k%d" % index] = b"x" * 1_000_000
                return probe_after_a_write(db, len)

        ratio = cost(32) / cost(1)

        assert ratio > 8, f"32 values of 1 MB cost only x{ratio:.1f} what one does to count"

    @pytest.mark.timing
    @pytest.mark.parametrize("operation", ["delete", "clear"])
    def test_removing_a_key_costs_its_value(self, tmp_path: pathlib.Path, operation: str) -> None:
        if operation == "clear" and sys.version_info < (3, 13):
            pytest.skip("version: ndbm.clear() is 3.13+")
        ndbm = ndbm_for_large_values()

        def cost(size: int) -> float:
            best: float | None = None
            with ndbm.open(str(tmp_path / f"delete{size}"), "n") as db:
                for _ in range(3):
                    db[b"key"] = b"x" * size
                    start = time.perf_counter_ns()
                    if operation == "delete":
                        del db[b"key"]
                    else:
                        db.clear()
                    elapsed = time.perf_counter_ns() - start
                    best = elapsed if best is None else min(best, elapsed)
            assert best is not None
            return best

        ratio = cost(BIG) / cost(1)

        assert ratio > 50, f"a {BIG}-byte value cost only x{ratio:.1f} to {operation}"

    @pytest.mark.timing
    @pytest.mark.skipif(sys.version_info < (3, 13), reason="ndbm.clear() is 3.13+")
    def test_clear_is_quadratic(self, tmp_path: pathlib.Path) -> None:
        ndbm = importable_ndbm()

        def clearing(keys: int) -> float:
            path = str(tmp_path / f"clear{keys}")
            with ndbm.open(path, "n") as db:
                for index in range(keys):
                    db[b"k%d" % index] = b"v"
            with ndbm.open(path, "w") as db:
                start = time.perf_counter_ns()
                db.clear()
                elapsed = time.perf_counter_ns() - start
                assert len(db) == 0
            return elapsed

        ratio = clearing(4_000) / clearing(500)

        assert ratio > 20, f"8x the keys cost only x{ratio:.1f} to clear"

    def test_it_lists_keys_but_does_not_iterate(self, tmp_path: pathlib.Path) -> None:
        ndbm = importable_ndbm()
        with ndbm.open(str(tmp_path / "ndbm"), "c") as db:
            db[b"a"] = b"1"
            db[b"b"] = b"2"
            assert sorted(db.keys()) == [b"a", b"b"]
            with pytest.raises(TypeError):
                iter(db)
            assert not hasattr(db, "items") and not hasattr(db, "values")


class RecordingIO:
    """Stands in for `dbm.dumb`'s `_io`, recording each file it opens."""

    def __init__(self) -> None:
        self.opened: list[tuple[str, str]] = []

    def open(self, file: Any, mode: str = "r", *args: Any, **kwargs: Any) -> Any:
        self.opened.append((os.fsdecode(file).rsplit(".", 1)[-1], mode))
        return io.open(file, mode, *args, **kwargs)  # noqa: UP020 - mirrors _io.open

    def take(self) -> list[tuple[str, str]]:
        opened, self.opened = self.opened, []
        return opened


@pytest.fixture
def recorded(monkeypatch: pytest.MonkeyPatch) -> RecordingIO:
    """Record every file `dbm.dumb` opens, through the module and the class."""
    recorder = RecordingIO()
    monkeypatch.setattr(dbm.dumb, "_io", recorder)
    monkeypatch.setattr(dbm.dumb._Database, "_io", recorder)  # noqa: SLF001
    return recorder


class TestDumb:
    """`dbm.dumb`: an in-memory index read at open, rewritten on delete and
    sync, and appended to on store. `==` reads every value, `reorganize()`
    compacts the data file in place, and `__del__()` closes."""

    @staticmethod
    def _dumb(path: pathlib.Path, keys: int) -> str:
        with dbm.dumb.open(str(path), "n") as db:
            db.update({b"k%d" % i: b"v" for i in range(keys)})
        return str(path)

    @pytest.mark.serial
    def test_opening_reads_the_whole_index(self, tmp_path: pathlib.Path) -> None:
        small = self._dumb(tmp_path / "small", 200)
        large = self._dumb(tmp_path / "large", 20_000)
        dbm.dumb.open(small, "r").close()

        def opening(path: str, flag: str = "r") -> Callable[[], None]:
            return lambda: dbm.dumb.open(path, flag).close()

        small_peak, large_peak = peak_bytes(opening(small)), peak_bytes(opening(large))
        reading = peak_bytes(opening(large, "w"))
        discarding = peak_bytes(opening(large, "n"))

        assert large_peak > 5 * small_peak, f"100x the keys: {small_peak} B, {large_peak} B"
        assert discarding * 5 < reading, f"'n' peaked at {discarding} B, 'w' at {reading} B"

    @pytest.mark.timing
    def test_a_delete_rewrites_the_index(self, tmp_path: pathlib.Path) -> None:
        def delete_cost(path: str) -> float:
            db = dbm.dumb.open(path, "w")
            try:
                best: float | None = None
                for _ in range(5):
                    start = time.perf_counter_ns()
                    del db[b"k1"]
                    elapsed = time.perf_counter_ns() - start
                    db[b"k1"] = b"v"
                    best = elapsed if best is None else min(best, elapsed)
                assert best is not None
                return best
            finally:
                db.close()

        small = self._dumb(tmp_path / "small", 200)
        large = self._dumb(tmp_path / "large", 20_000)
        ratio = delete_cost(large) / delete_cost(small)

        assert ratio > 5, f"100x the keys cost only x{ratio:.1f} per delete"

    def test_the_files_each_operation_opens(
        self, tmp_path: pathlib.Path, recorded: RecordingIO
    ) -> None:
        db = dbm.dumb.open(self._dumb(tmp_path / "files", 10), "w")
        try:
            recorded.take()
            assert b"k1" in db and len(db) == 10 and bool(db)
            assert recorded.take() == []

            assert db[b"k1"] == b"v"
            assert recorded.take() == [("dat", "rb")]

            db[b"new"] = b"v"
            assert recorded.take() == [("dat", "rb+"), ("dir", "a")]

            db[b"k1"] = b"w"
            assert recorded.take() == [("dat", "rb+")]

            db.sync()
            assert recorded.take() == [("dir", "w")]

            del db[b"new"]
            assert recorded.take() == [("dir", "w")]

            assert sorted(db.values()) == [b"v"] * 9 + [b"w"]
            assert recorded.take() == [("dat", "rb")] * 10
        finally:
            db.close()

    def test_sync_with_nothing_written_opens_nothing(
        self, tmp_path: pathlib.Path, recorded: RecordingIO
    ) -> None:
        db = dbm.dumb.open(self._dumb(tmp_path / "clean", 10), "w")
        recorded.take()
        db.sync()
        assert recorded.take() == []
        db[b"k1"] = b"w"
        recorded.take()
        db.close()
        assert recorded.take() == [("dir", "w")]

    def test_clear_rewrites_the_rest_of_the_index_per_key(
        self, tmp_path: pathlib.Path, recorded: RecordingIO
    ) -> None:
        db: Any = dbm.dumb.open(self._dumb(tmp_path / "clear", 50), "w")
        recorded.take()
        written: list[int] = []
        commit = db._commit  # noqa: SLF001

        def recording_commit() -> None:
            written.append(len(db._index))  # noqa: SLF001
            commit()

        db._commit = recording_commit  # noqa: SLF001
        try:
            db.clear()
        finally:
            del db._commit  # noqa: SLF001
            db.close()

        assert len(written) == 50
        assert sum(written) == 50 * 49 // 2
        assert recorded.take().count(("dat", "rb")) == 50

    def test_abandoned_blocks_are_not_reused(self, tmp_path: pathlib.Path) -> None:
        path = tmp_path / "blocks"
        data = tmp_path / "blocks.dat"
        with dbm.dumb.open(str(path), "n") as db:
            db[b"a"] = b"x"
            one_block = data.stat().st_size
            db[b"a"] = b"x" * 2_000
            grown = data.stat().st_size
            db[b"a"] = b"y" * 1_000
            assert data.stat().st_size == grown
            db[b"b"] = b"x"
            assert data.stat().st_size > grown

        assert grown > one_block

    def test_equality_reads_every_value(
        self, tmp_path: pathlib.Path, recorded: RecordingIO
    ) -> None:
        """`db == {}` reads all 10 values, though the sizes already differ."""
        with dbm.dumb.open(self._dumb(tmp_path / "equal", 10), "r") as db:
            recorded.take()
            assert db != {}
            assert recorded.take() == [("dat", "rb")] * 10
            assert db == {b"k%d" % index: b"v" for index in range(10)}

    def test_a_collected_database_is_closed(
        self, tmp_path: pathlib.Path, recorded: RecordingIO
    ) -> None:
        """A value that moved is only in the in-memory index until `__del__()`."""
        path = self._dumb(tmp_path / "collected", 10)
        db = dbm.dumb.open(path, "w")
        db[b"k1"] = b"x" * 2_000
        recorded.take()

        del db

        assert recorded.take() == [("dir", "w")]
        with dbm.dumb.open(path, "r") as reopened:
            assert reopened[b"k1"] == b"x" * 2_000

    @REORGANIZE_ONLY
    def test_reorganize_compacts_the_data_file_in_place(
        self, tmp_path: pathlib.Path, recorded: RecordingIO
    ) -> None:
        data = tmp_path / "compact.dat"
        db: Any = dbm.dumb.open(self._dumb(tmp_path / "compact", 50), "w")
        try:
            for index in range(48):
                del db[b"k%d" % index]
            db[b"k48"] = b"x" * 2_000
            full = data.stat().st_size
            db.sync()
            recorded.take()

            db.reorganize()

            assert recorded.take() == [("dat", "rb+"), ("dir", "w")]
            assert dict(db.items()) == {b"k48": b"x" * 2_000, b"k49": b"v"}
        finally:
            db.close()

        assert full > 50 * 512
        assert data.stat().st_size == 5 * 512, "one block for k49, four for k48"

    @pytest.mark.serial
    @REORGANIZE_ONLY
    def test_reorganize_does_not_hold_every_value(self, tmp_path: pathlib.Path) -> None:
        db: Any = dbm.dumb.open(str(tmp_path / "peak"), "n")
        try:
            for index in range(41):
                db[b"k%d" % index] = b"x" * 1_000_000
            del db[b"k0"]
            peak = peak_bytes(db.reorganize)
        finally:
            db.close()

        assert 900_000 < peak < 5_000_000, f"40 values of 1 MB peaked at {peak} B"

    def test_it_iterates_and_its_items_is_a_list(self, tmp_path: pathlib.Path) -> None:
        with dbm.dumb.open(str(tmp_path / "dumb"), "c") as db:
            db[b"a"] = b"1"
            db[b"b"] = b"2"
            assert sorted(db) == [b"a", b"b"]
            items = db.items()
            assert isinstance(items, list)
            assert sorted(items) == [(b"a", b"1"), (b"b", b"2")]
            assert not isinstance(db.values(), list)


class TestVersionNotes:
    """Python 3.13+: `dbm.sqlite3` is added and is `dbm.open()`'s first choice
    for a new database, and `dbm.ndbm` databases gain `clear()`. The 3.12
    `bool()` boundary is `TestNdbm.test_bool_counts_only_before_312`. Python
    3.15+: `dbm.sqlite3` and `dbm.dumb` databases gain `reorganize()`."""

    def test_the_sqlite_backend_exists_from_313(self) -> None:
        assert (importlib.util.find_spec("dbm.sqlite3") is not None) == HAS_SQLITE_BACKEND

    @SQLITE_ONLY
    def test_dbm_open_creates_a_sqlite_database(self, tmp_path: pathlib.Path) -> None:
        path = tmp_path / "default"
        with dbm.open(str(path), "c") as db:
            db[b"key"] = b"value"

        assert dbm.whichdb(str(path)) == "dbm.sqlite3"

    def test_reorganize_arrives_in_315(self, tmp_path: pathlib.Path) -> None:
        backends: list[Any] = [dbm.dumb]
        if HAS_SQLITE_BACKEND:
            backends.append(sqlite_backend())
        for backend in backends:
            with backend.open(str(tmp_path / backend.__name__), "c") as db:
                assert hasattr(db, "reorganize") == (sys.version_info >= (3, 15))

    @SQLITE_ONLY
    def test_a_new_database_can_leave_another_backends_files(self, tmp_path: pathlib.Path) -> None:
        """`dbm.open(path, "n")` on a `dbm.dumb` database makes a `dbm.sqlite3` one."""
        path = str(tmp_path / "switched")
        with dbm.dumb.open(path, "c") as db:
            db[b"old"] = b"value"
        with dbm.open(path, "n") as db:
            assert type(db).__module__ == "dbm.sqlite3"
            assert db.keys() == []

        assert dbm.whichdb(path) == "dbm.dumb"
        with dbm.open(path, "r") as db:
            assert db.keys() == [b"old"]

    def test_ndbm_gains_clear_in_313(self, tmp_path: pathlib.Path) -> None:
        ndbm = importable_ndbm()
        with ndbm.open(str(tmp_path / "ndbm"), "c") as db:
            assert hasattr(db, "clear") == HAS_SQLITE_BACKEND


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


def _skipped(source: str) -> bool:
    return "dbm.sqlite3.open" in source and not HAS_SQLITE_BACKEND


class TestDocumentedExamples:
    """Each block runs in its own subprocess and working directory, so the
    database files one block creates cannot reach another."""

    def test_the_page_has_the_expected_blocks(self) -> None:
        assert len(_blocks()) == EXPECTED_BLOCKS

    def test_every_runnable_block_runs(self, tmp_path: pathlib.Path) -> None:
        failures: list[str] = []
        ran = 0
        for line, source in _blocks():
            if _skipped(source):
                continue
            ran += 1
            workdir = tmp_path / f"block{line}"
            workdir.mkdir()
            result = _run_block(source, workdir)
            if result.returncode != 0:
                failures.append(f"{PAGE.name}:{line}\n{result.stderr.strip()}")

        assert ran == (EXPECTED_BLOCKS if HAS_SQLITE_BACKEND else EXPECTED_BLOCKS - 1)
        assert not failures, "\n\n".join(failures)

    def test_the_runner_notices_a_broken_assertion(self, tmp_path: pathlib.Path) -> None:
        line, source = next((n, s) for n, s in _blocks() if "== b'Bob'" in s)
        mutated = source.replace("== b'Bob'", "== b'Eve'", 1)

        assert mutated != source, f"the mutation matched nothing in {PAGE.name}:{line}"
        assert _run_block(mutated, tmp_path).returncode != 0
