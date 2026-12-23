"""Tests for docs/stdlib/sqlite3.md.

The page separates the module's own work - compiling, binding, converting and
building rows - from what SQLite's planner does with a query. The module's
rows are settled by observation wherever SQLite exposes a hook for it: an
authorizer runs only while a statement compiles, so counting its calls shows
the statement cache; a progress handler counts virtual-machine steps, so it
shows how much of a query a fetch runs; a trace callback shows which
statements a Python call issued. Query rows are read off `EXPLAIN QUERY PLAN`.
Allocation claims use traced peaks, and only the Blob, `close()`, binding and
index rows need a stopwatch.

Measurement scope:

* Statement cache: with an authorizer counting compiles, one SQL text run ten
  times compiles once and ten distinct texts compile ten times. Running a set
  of distinct `SELECT i` texts and then running them all again recompiles
  nothing at the default size, 128 texts, and recompiles something at one
  more. The cache evicts the least recently used statement; only the
  capacity is on the page. While a cursor is still reading the cached
  statement, each `execute()` of the text on another cursor compiles, and one
  on the same cursor does not; once it has read its
  last row they hit again, even with a separately compiled copy unread. `executescript()`
  compiles its statement again on every run. After `set_authorizer()`, a
  statement compiled before it compiles once more and then hits the cache;
  `set_authorizer()` with 10,000 statements held costs more than 50x
  the call with 10 (about 1,300x on the dev box).
* `connect()` succeeds on a 14,000-byte file that is not a database and the
  first statement raises `DatabaseError`, so the file is checked only then.
* `close()` over 100 against 10,000 cached statements (`cached_statements`
  raised to fit) costs more than 20x (about 110x measured), with the statements
  prepared outside the timing. Closing over an uncommitted UPDATE of 5,000
  rows of 3,500 bytes, about a page each, costs more than 10x closing over
  one of 50 (about 900x measured between 100 and 10,000). 500 blob handles
  opened and closed leave 500 dead weak references in a list the connection
  refers to. Opening and closing
  100,000 blob handles leaves more than 32 bytes held for each, and makes
  `close()` cost more than 20x what 100 do. A cursor part way through a SELECT
  keeps an uncommitted transaction's file lock past `close()`, until the
  cursor is deleted. Uncommitted rows in
  a file database are gone after `close()`.
* Dropping an unclosed connection: with the collector off, a weak reference
  to a `Connection` subclass outlives `del` with `cached_statements` at 128
  and at 0, and dies at `gc.collect()`; a closed one dies at `del`. The file
  lock and the uncommitted row go at the collection. One `ResourceWarning`
  from 3.13, none before; `Connection.__del__` is present from 3.12.
* `Connection.__call__()`: a subclass recording its calls sees one for three
  runs of one SQL text, and an authorizer sees each direct call compile, and
  the first `execute()` of the same text after them compile again. The
  returned statement has no public attribute, and `execute()` refuses it.
* `with connection:`: a trace callback records nothing on entry, `COMMIT` on
  success and `ROLLBACK` on an exception. A commit that fails on a deferred
  foreign key is followed by `ROLLBACK`. With `autocommit=True` (3.12+) a
  transaction the block began is still open afterwards, success or not.
* Commit: a trace callback records no statement for `commit()` outside a
  transaction and `COMMIT` inside one. Setting `isolation_level = None`, and
  `autocommit = True` on 3.12+, closes an open transaction with a traced
  `COMMIT`. `executescript()` issues `COMMIT` for an open transaction before
  its own statement. 100 inserts into a file database under tmp_path, with
  the default journal mode and synchronous setting, cost more than 10x with
  a commit per row as with one commit for the batch (about 400x measured at
  300 rows). WAL and `synchronous=OFF` are not measured, and the ratio
  assumes tmp_path is disk-backed: on a memory-backed filesystem a sync
  costs next to nothing.
* Fetching: a fixed `SELECT x FROM t WHERE x = 0` fetch runs more than 50x the
  VM steps at 10,000 rows as at 100, for every fetch form and for a fixed-SQL
  script. One-column TEXT and BLOB rows of 1,000 and 1,000,000 bytes retain
  more than 100x the traced memory. `fetchall()` over 20,000 100-character
  rows peaks more than 100x iteration's peak, and `fetchmany(100)` under a
  hundredth of `fetchall()`. Each fetch converts its own row, observed by a
  counting `text_factory`.
* Binding: 1 KB against 1 MB of TEXT or BLOB with one parameter, through
  `execute()` and `executemany()`, with SQL that returns or stores only
  `typeof(?)`: more than 5x the time. A `bytearray` changed after binding does
  not change the fetched value, so SQLite holds a copy.
* `executemany()` takes one parameter set, runs it, then takes the next, seen
  by a generator and a registered SQL function logging into one list. A
  SELECT raises `ProgrammingError`.
* `description` is the same object on every access and after `fetchall()`, a
  fresh equal object after re-executing a cached statement, and seven-tuples
  of which six fields are `None`, over 1 and 100 columns of 10- and
  1,000-character names.
* `Row`: a `str` subclass counting `__eq__` makes 1 comparison for the first
  of 60 columns and 60 for the last, including for an ASCII case mismatch; a
  case mismatch raises `IndexError` in a name that is not all ASCII, whichever
  letter it is in. `keys()` is a new list each call. `Row(cursor, data)` over a
  100,000-item tuple peaks under 1 KB, and so does taking its first item
  through `iter()`. Values counting `__eq__` and `__hash__`, 10 and 1,000 to a
  row, are each compared once by `==` and `!=`, not at all when the column
  names differ, and hashed once by `hash()`; a second `hash()` of the same row
  hashes them again before 3.14 only. A `Row` is unequal to a tuple of its
  values, and ordering raises `TypeError`.
* Converters: one registered as `wibble` after `execute()` does not apply to
  the rows that execution returns and does apply, through a `WiBbLe` column,
  to the next `execute()`, so the lookup is per execution and ignores case.
  NULL, empty TEXT and empty BLOB values come back as `None` and never reach
  the converter. `PARSE_COLNAMES` converts through a `"v [shout]"` alias.
* Callbacks: a function registered with `create_function()` runs once per row
  over 1,000 rows; an aggregate's `step()` runs once per row and `finalize()`
  once per group over 1,000 rows in 10 groups; a collation sorting 1,000 rows
  is called between 999 and 2 * 1,000 * log2(1,000) times. The authorizer is
  not called again for a cached statement. `interrupt()` from a progress
  handler raises `OperationalError`.
* `backup(pages=10)` on a database of P pages calls `progress` ceil(P / 10)
  times, the last with 0 remaining. `iterdump()` over 20,000 and 200,000 rows
  peaks at under 100 KB both times, while `list()` of it peaks more than 100x
  higher at 200,000; statements are counted for one table. `serialize()`
  grows past 1 MB for 1 MB of rows and `deserialize()` round-trips it with a
  traced peak under 10 KB.
* Blob: on a 20,000,000-byte blob, a fresh handle's first 100-byte
  read at the end costs more than 20x one at the start (about 220x measured),
  while repeated reads through one handle cost within 3x at both ends, and
  `blobopen()` on it costs within 3x of `blobopen()` on a 100-byte blob. A
  stepped slice returning 10 bytes of a 4,000,000-byte span peaks over
  4,000,000 bytes and costs more than 20x one of a 4,000-byte span; a stepped
  assignment peaks as high, while a plain one peaks under 10 KB. A write past
  the end raises `ValueError`.
* Blob indexing on the same blob: a fresh handle's first `blob[i]`, read or
  assigned, costs more than 20x at the end as at the start and more than 20x
  a repeat at the end; after an INSERT into the same table the walk is paid
  again. The first byte of a blob behind a 20,000,000-byte column costs more
  than 20x that of a blob behind a NULL. `len(blob)` costs within 3x at
  20,000,000 and 100 bytes. `del` raises `TypeError` for an index in range, one
  out of range and two slices.
* Blob closing: a second connection to the file sees a write only once the
  second of two writable handles closes, and not at all when the handle was
  opened inside a transaction that is rolled back. `with blob:` leaves the
  connection open and keeps the write when the block raises.
* Query rows: `EXPLAIN QUERY PLAN` shows SEARCH for a rowid or indexed lookup,
  SCAN without an index, a temporary B-tree for ORDER BY without one,
  `COVERING INDEX` when the index holds every column read and plain
  `USING INDEX` when it does not; an index on the column is timed more than
  10x faster than the scan over 5,000 rows. `LIMIT 1` on a scan of 5,000 rows
  runs under a fiftieth of the VM steps of the unlimited query. UPDATE over
  20,000 rows: five indexes on other columns leave it within 3x of an
  unindexed table, and changing an indexed column costs more than 3x. INSERT
  cost with five indexes is measured in tests/test_complexity_caveats.py.
* Version-gated names are checked with `hasattr` on this interpreter against
  the version their row names, and `sqlite3.version` is asserted to warn on
  3.12 and 3.13; the constant families are counted by prefix
  against the 37, 103, 12 and 16 on the page. `SQLITE_KEYWORDS` (3.15+) is
  asserted to be a tuple, the same object on each read, holding `SELECT`
  without duplicates. On 3.15, `connect()` with a positional `timeout`, and
  `create_function()`, `create_aggregate()`, `set_authorizer()`,
  `set_progress_handler()` and `set_trace_callback()` with their leading
  parameters by keyword, raise `TypeError`; `set_progress_handler(None, n=1)`
  is accepted. Builds against SQLite older than 3.24, which lack
  `SQLITE_KEYWORDS`, are not covered: every supported build bundles a newer
  SQLite.
* Every fenced block runs in its own subprocess; the Blob and `serialize()`
  blocks are skipped where the interpreter lacks `blobopen()` or
  `serialize()`, and a mutated assertion in one block is asserted to fail.

Not settled here:

* Query costs beyond the plan: B-tree depth as O(log n), a sort as
  O(r log r), one table lookup per match through a non-covering index, and
  O((1 + i) log n) per changed row are SQLite's documented structure, not
  measured growth. That changing the rowid updates every index is SQLite's
  index layout, not measured. Partial indexes are not considered.
* `iterdump()`'s schema term e is read from Lib/sqlite3/dump.py, which
  fetches the CREATE statements into lists; the tests use one table and vary
  only its rows. Commit cost in dirty pages, WAL and its checkpoints, busy
  timeouts and concurrent connections are not measured.
* Compile cost as a function of SQL text or join count, and SQLite's own
  workspace, are outside the tests; so are `sqlite3.complete_statement()`'s
  O(q), which is read from SQLite's tokenizer, and `blobopen()`'s O(log n),
  which is the rowid lookup.
* `enable_load_extension()` and `load_extension()` depend on a build that
  allows extensions and on the extension loaded; nothing is loaded here.
* `SQLITE_DBCONFIG_*` presence depends on the SQLite headers of the build, so
  only a subset of the 16 known names is required; a runtime SQLite version
  need not match those headers.
* The `sqlite3.dump` module the audit discovers is the private helper behind
  `iterdump()`, not a public API.
* The first-reach walk in a Blob is SQLite's overflow-page chain; only the
  20 MB zero blob is measured, and not at other page sizes. The first access
  past a blob's first page also zeroes a page list of four bytes per overflow
  page, too small a cost to appear on the page. SQLite's own page list for the
  walk is native memory that tracemalloc cannot see, as is all of SQLite's
  workspace.
* `row == other` and `hash(row)` are O(c + v) from Modules/_sqlite/row.c,
  which compares and hashes the description and value tuples; the tests count
  the c values visited, and the v term, the bytes of long TEXT and BLOB
  values, is what comparing or hashing a `str` or `bytes` costs.
* `Connection.__call__()` is not in CPython's sqlite3 documentation; the row
  follows pysqlite_connection_call() in Modules/_sqlite/connection.c.
* An open writable handle makes `commit()` raise `OperationalError`, and
  leaving a `with` block whose blob is already closed raises
  `ProgrammingError`; neither is on the page.
"""

from __future__ import annotations

import gc
import math
import operator
import pathlib
import re
import sqlite3
import subprocess
import sys
import textwrap
import time
import tracemalloc
import warnings
import weakref
from collections.abc import Callable, Iterator
from functools import partial
from typing import Any

import pytest

PAGE = pathlib.Path(__file__).parent.parent / "docs" / "stdlib" / "sqlite3.md"
EXPECTED_BLOCKS = 13

# The authorizer constant set: authorizer action codes, the three authorizer return
# values, and SQLITE_DONE.
AUTHORIZER_CODES = {
    "SQLITE_ALTER_TABLE",
    "SQLITE_ANALYZE",
    "SQLITE_ATTACH",
    "SQLITE_CREATE_INDEX",
    "SQLITE_CREATE_TABLE",
    "SQLITE_CREATE_TEMP_INDEX",
    "SQLITE_CREATE_TEMP_TABLE",
    "SQLITE_CREATE_TEMP_TRIGGER",
    "SQLITE_CREATE_TEMP_VIEW",
    "SQLITE_CREATE_TRIGGER",
    "SQLITE_CREATE_VIEW",
    "SQLITE_CREATE_VTABLE",
    "SQLITE_DELETE",
    "SQLITE_DENY",
    "SQLITE_DETACH",
    "SQLITE_DONE",
    "SQLITE_DROP_INDEX",
    "SQLITE_DROP_TABLE",
    "SQLITE_DROP_TEMP_INDEX",
    "SQLITE_DROP_TEMP_TABLE",
    "SQLITE_DROP_TEMP_TRIGGER",
    "SQLITE_DROP_TEMP_VIEW",
    "SQLITE_DROP_TRIGGER",
    "SQLITE_DROP_VIEW",
    "SQLITE_DROP_VTABLE",
    "SQLITE_FUNCTION",
    "SQLITE_IGNORE",
    "SQLITE_INSERT",
    "SQLITE_OK",
    "SQLITE_PRAGMA",
    "SQLITE_READ",
    "SQLITE_RECURSIVE",
    "SQLITE_REINDEX",
    "SQLITE_SAVEPOINT",
    "SQLITE_SELECT",
    "SQLITE_TRANSACTION",
    "SQLITE_UPDATE",
}

DBCONFIG_NAMES = {
    "SQLITE_DBCONFIG_DEFENSIVE",
    "SQLITE_DBCONFIG_DQS_DDL",
    "SQLITE_DBCONFIG_DQS_DML",
    "SQLITE_DBCONFIG_ENABLE_FKEY",
    "SQLITE_DBCONFIG_ENABLE_FTS3_TOKENIZER",
    "SQLITE_DBCONFIG_ENABLE_LOAD_EXTENSION",
    "SQLITE_DBCONFIG_ENABLE_QPSG",
    "SQLITE_DBCONFIG_ENABLE_TRIGGER",
    "SQLITE_DBCONFIG_ENABLE_VIEW",
    "SQLITE_DBCONFIG_LEGACY_ALTER_TABLE",
    "SQLITE_DBCONFIG_LEGACY_FILE_FORMAT",
    "SQLITE_DBCONFIG_NO_CKPT_ON_CLOSE",
    "SQLITE_DBCONFIG_RESET_DATABASE",
    "SQLITE_DBCONFIG_TRIGGER_EQP",
    "SQLITE_DBCONFIG_TRUSTED_SCHEMA",
    "SQLITE_DBCONFIG_WRITABLE_SCHEMA",
}

# Documented names whose rows carry the version that added or removed them, as
# (owner, name, first version with it, first version without it, row marker).
VERSION_GATED: list[tuple[Any, str, tuple[int, int] | None, tuple[int, int] | None, str]] = [
    (sqlite3, "Blob", (3, 11), None, "Python 3.11+"),
    (sqlite3, "LEGACY_TRANSACTION_CONTROL", (3, 12), None, "Python 3.12+"),
    (sqlite3, "enable_shared_cache", None, (3, 12), "Removed in Python 3.12"),
    (sqlite3, "version", None, (3, 14), "removed in Python 3.14"),
    (sqlite3.Connection, "create_window_function", (3, 11), None, "Python 3.11+"),
    (sqlite3.Connection, "blobopen", (3, 11), None, "Python 3.11+"),
    (sqlite3.Connection, "setlimit", (3, 11), None, "Python 3.11+"),
    (sqlite3.Connection, "getconfig", (3, 12), None, "Python 3.12+"),
    (sqlite3.Connection, "autocommit", (3, 12), None, "Python 3.12+"),
    (sqlite3.Connection, "__del__", (3, 12), None, "Python 3.12+"),
    (sqlite3, "SQLITE_KEYWORDS", (3, 15), None, "Python 3.15+"),
]


def best_ns(func: Callable[[], Any], repeats: int = 7, inner: int = 1) -> float:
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


def peak_bytes(func: Callable[[], Any]) -> int:
    """Peak traced allocation while func runs."""
    tracemalloc.start()
    try:
        func()
        return tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()


def count_compiles(connection: sqlite3.Connection) -> list[int]:
    """Install an authorizer and return the list of SELECT actions it sees.

    SQLite consults the authorizer only while compiling. The callers compile
    simple SELECTs, each of which produces exactly one SELECT action.
    """
    selects: list[int] = []

    def authorizer(action: int, *details: Any) -> int:
        if action == sqlite3.SQLITE_SELECT:
            selects.append(action)
        return sqlite3.SQLITE_OK

    connection.set_authorizer(authorizer)
    return selects


def trace(connection: sqlite3.Connection) -> list[str]:
    statements: list[str] = []
    connection.set_trace_callback(statements.append)
    return statements


@pytest.fixture
def rows() -> Iterator[sqlite3.Connection]:
    """A five-thousand-row table in memory, closed afterwards."""
    connection = sqlite3.connect(":memory:")
    connection.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, name TEXT, age INTEGER)")
    connection.executemany(
        "INSERT INTO t VALUES (?, ?, ?)", [(i, f"n{i}", i % 100) for i in range(5_000)]
    )
    connection.commit()
    yield connection
    connection.close()


class TestVersionGatedNames:
    """Each gated row carries its version, and this interpreter agrees."""

    def test_each_gated_row_names_its_version(self) -> None:
        table_rows = [
            line for line in PAGE.read_text(encoding="utf-8").splitlines() if line.startswith("|")
        ]
        for owner, name, _, _, marker in VERSION_GATED:
            prefix = "sqlite3" if owner is sqlite3 else "Connection"
            subject = re.compile(rf"`{prefix}\.{name}[`(]")
            owning = [row for row in table_rows if subject.search(row.split("|")[1])]
            assert len(owning) == 1, f"expected one row naming {prefix}.{name}: {owning}"
            assert marker in owning[0], f"the {name} row should say {marker}"

    @pytest.mark.skipif(
        not (3, 12) <= sys.version_info < (3, 14), reason="deprecated on 3.12 and 3.13 only"
    )
    def test_version_warns_before_its_removal(self) -> None:
        with pytest.warns(DeprecationWarning):
            sqlite3.version  # noqa: B018

    def test_the_gated_names_match_this_interpreter(self) -> None:
        """`hasattr`, not `dir()`: `sqlite3.version` is absent from `dir()`
        from 3.12 while a module `__getattr__` still answers for it."""
        current = sys.version_info[:2]
        for owner, name, introduced, removed, _ in VERSION_GATED:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", DeprecationWarning)
                present = hasattr(owner, name)
            expected = (introduced is None or current >= introduced) and (
                removed is None or current < removed
            )
            assert present is expected, f"{name} on {current}: expected {expected}"


class TestConstantFamilies:
    """The four `SQLITE_*` families and their counts on the page."""

    @staticmethod
    def _constants() -> set[str]:
        return {
            name
            for name in dir(sqlite3)
            if name.startswith("SQLITE_") and name != "SQLITE_KEYWORDS"
        }

    def test_every_constant_falls_into_a_family(self) -> None:
        constants = self._constants()
        limits = {name for name in constants if name.startswith("SQLITE_LIMIT_")}
        dbconfig = {name for name in constants if name.startswith("SQLITE_DBCONFIG_")}
        authorizer = constants & AUTHORIZER_CODES
        results = constants - limits - dbconfig - authorizer

        assert authorizer == AUTHORIZER_CODES
        assert len(limits) == 12
        assert len(results) == 103
        assert dbconfig <= DBCONFIG_NAMES, f"unreviewed: {dbconfig - DBCONFIG_NAMES}"
        if sys.version_info < (3, 12):
            assert not dbconfig
        assert all(isinstance(getattr(sqlite3, name), int) for name in constants)

    def test_the_counts_match_the_page(self) -> None:
        text = PAGE.read_text(encoding="utf-8")

        assert "Authorizer codes and `SQLITE_DONE`, 37 names" in text
        assert "Result codes, 103 names" in text
        assert "Limit categories, 12 names" in text
        assert f"Configuration options, up to {len(DBCONFIG_NAMES)} names" in text


class TestKeywordsAreATuple:
    """`SQLITE_KEYWORDS` | O(1) | O(1): an attribute holding a tuple, so `in`
    scans it; the keywords are distinct, so a frozenset of them loses none."""

    @pytest.mark.skipif(sys.version_info < (3, 15), reason="added in 3.15")
    def test_it_is_one_tuple_read_each_time(self) -> None:
        keywords = sqlite3.SQLITE_KEYWORDS  # type: ignore[attr-defined]

        assert type(keywords) is tuple
        assert sqlite3.SQLITE_KEYWORDS is keywords  # type: ignore[attr-defined]
        assert "SELECT" in keywords and "select" not in keywords
        assert len(set(keywords)) == len(keywords)


class TestPorting315Signatures:
    """The Version Notes' 3.15 signature changes: keyword-only `connect()`
    parameters and positional-only callback registration."""

    @pytest.mark.skipif(sys.version_info < (3, 15), reason="keyword-only from 3.15")
    def test_connect_rejects_a_positional_timeout(self) -> None:
        with pytest.raises(TypeError):
            sqlite3.connect(":memory:", 5.0)  # type: ignore[misc]

    @pytest.mark.skipif(sys.version_info < (3, 15), reason="positional-only from 3.15")
    def test_registration_rejects_keywords(self) -> None:
        connection = sqlite3.connect(":memory:")
        try:
            with pytest.raises(TypeError):
                connection.create_function(name="f", narg=0, func=lambda: 1)  # type: ignore[call-arg]
            with pytest.raises(TypeError):
                connection.create_aggregate(name="g", n_arg=0, aggregate_class=None)  # type: ignore[call-arg]
            with pytest.raises(TypeError):
                connection.set_authorizer(authorizer_callback=None)  # type: ignore[call-arg]
            with pytest.raises(TypeError):
                connection.set_progress_handler(progress_handler=None, n=1)  # type: ignore[call-arg]
            with pytest.raises(TypeError):
                connection.set_trace_callback(trace_callback=None)  # type: ignore[call-arg]
            connection.set_progress_handler(None, n=1)
        finally:
            connection.close()


class TestConnectDefersTheCheck:
    """`connect()` opens the file; SQLite checks it is a database only at the
    first statement."""

    def test_a_non_database_file_fails_on_the_first_statement(self, tmp_path: Any) -> None:
        path = tmp_path / "junk.db"
        path.write_bytes(b"not a database" * 1_000)

        connection = sqlite3.connect(path)
        try:
            with pytest.raises(sqlite3.DatabaseError):
                connection.execute("SELECT 1")
        finally:
            connection.close()


class TestStatementCache:
    """Up to 128 compiled statements by SQL text, counted by an
    authorizer, which SQLite consults only while compiling."""

    def test_one_text_compiles_once(self, rows: sqlite3.Connection) -> None:
        selects = count_compiles(rows)

        for wanted in range(10):
            rows.execute("SELECT name FROM t WHERE id = ?", (wanted,)).fetchone()

        assert len(selects) == 1

    def test_a_text_still_being_read_compiles_again(self, rows: sqlite3.Connection) -> None:
        selects = count_compiles(rows)
        sql = "SELECT name FROM t"

        reading = rows.execute(sql)
        reading.fetchone()
        assert len(selects) == 1
        reading.execute(sql)
        reading.fetchone()
        assert len(selects) == 1, "a cursor does not get in its own way"
        rows.execute(sql).fetchall()
        assert len(selects) == 2
        rows.execute(sql).fetchall()
        assert len(selects) == 3, "the text is still being read"

        second = rows.execute(sql)
        second.fetchone()
        assert len(selects) == 4
        reading.fetchall()
        rows.execute(sql).fetchall()
        assert len(selects) == 4, "only the cached statement being read matters"

    def test_distinct_texts_compile_every_time(self, rows: sqlite3.Connection) -> None:
        selects = count_compiles(rows)

        for wanted in range(10):
            rows.execute(f"SELECT name FROM t WHERE id = {wanted}").fetchone()

        assert len(selects) == 10

    @staticmethod
    def _recompiles_after(texts: int, **kwargs: Any) -> int:
        connection = sqlite3.connect(":memory:", **kwargs)
        try:
            selects = count_compiles(connection)
            sql = [f"SELECT {i}" for i in range(texts)]
            for text in sql:
                connection.execute(text).fetchone()
            before = len(selects)
            for text in sql:
                connection.execute(text).fetchone()
            return len(selects) - before
        finally:
            connection.close()

    def test_the_default_capacity(self) -> None:
        assert self._recompiles_after(128) == 0
        assert self._recompiles_after(129) > 0

    def test_the_capacity_is_a_connection_argument(self) -> None:
        assert self._recompiles_after(8, cached_statements=8) == 0
        assert self._recompiles_after(9, cached_statements=8) > 0

    def test_the_page_gives_the_default(self) -> None:
        text = PAGE.read_text(encoding="utf-8")

        assert "cached_statements=128" in text
        assert "up to 128 compiled statements," in text

    def test_setting_an_authorizer_expires_compiled_statements(
        self, rows: sqlite3.Connection
    ) -> None:
        rows.execute("SELECT name FROM t WHERE id = 1").fetchone()

        selects = count_compiles(rows)
        rows.execute("SELECT name FROM t WHERE id = 1").fetchone()
        rows.execute("SELECT name FROM t WHERE id = 1").fetchone()

        assert len(selects) == 1, "the cached statement should compile once more, then hit"

    @pytest.mark.timing
    def test_setting_an_authorizer_grows_with_the_statements_held(self) -> None:
        def set_ns(statements: int) -> float:
            connection = sqlite3.connect(":memory:", cached_statements=statements)
            try:
                for i in range(statements):
                    connection.execute(f"SELECT {i}")
                allow = lambda *details: sqlite3.SQLITE_OK  # noqa: E731
                return best_ns(lambda: connection.set_authorizer(allow), repeats=5)
            finally:
                connection.close()

        small = set_ns(10)
        large = set_ns(10_000)

        ratio = large / small
        assert ratio > 50, f"1,000x the statements cost x{ratio:.1f} ({small:.0f}ns)"

    def test_executescript_compiles_on_every_run(self, rows: sqlite3.Connection) -> None:
        selects = count_compiles(rows)

        rows.executescript("SELECT name FROM t WHERE id = 1;")
        first = len(selects)
        rows.executescript("SELECT name FROM t WHERE id = 1;")

        assert first == 1
        assert len(selects) == 2


class TestClose:
    """`Connection.close()` | O(s + h + d): it finalizes each cached statement,
    visits a reference to each blob handle ever opened, and rolls back."""

    @staticmethod
    def _close_ns(statements: int) -> float:
        best: float | None = None
        for _ in range(5):
            connection = sqlite3.connect(":memory:", cached_statements=max(statements, 1))
            for i in range(statements):
                connection.execute(f"SELECT {i}")
            start = time.perf_counter_ns()
            connection.close()
            elapsed = float(time.perf_counter_ns() - start)
            best = elapsed if best is None else min(best, elapsed)
        assert best is not None
        return best

    @pytest.mark.timing
    def test_close_grows_with_the_cache(self) -> None:
        small = self._close_ns(100)
        large = self._close_ns(10_000)

        ratio = large / small
        assert ratio > 20, f"100x the statements cost x{ratio:.1f} to close ({small:.0f}ns)"

    @pytest.mark.timing
    def test_close_pays_for_the_rollback(self, tmp_path: pathlib.Path) -> None:
        """One UPDATE over every row, uncommitted, in a file of about a page
        per row: the UPDATE is the one cached statement at both sizes."""

        def close_ns(rows: int) -> float:
            path = tmp_path / f"{rows}.db"
            connection = sqlite3.connect(path)
            connection.execute("CREATE TABLE t (a, b)")
            connection.executemany(
                "INSERT INTO t VALUES (?, ?)", ((i, b"x" * 3_500) for i in range(rows))
            )
            connection.commit()
            connection.close()
            best: float | None = None
            for _ in range(3):
                connection = sqlite3.connect(path)
                connection.execute("UPDATE t SET a = a + 1")
                start = time.perf_counter_ns()
                connection.close()
                elapsed = float(time.perf_counter_ns() - start)
                best = elapsed if best is None else min(best, elapsed)
            assert best is not None
            return best

        small = close_ns(50)
        large = close_ns(5_000)

        ratio = large / small
        assert ratio > 10, f"100x the changed pages cost x{ratio:.1f} to close ({small:.0f}ns)"

    def test_every_blob_handle_leaves_a_dead_weak_reference(self) -> None:
        connection: Any = sqlite3.connect(":memory:")

        def dead_references() -> int:
            """In the lists the connection itself refers to."""
            return sum(
                type(item) is weakref.ref and item() is None
                for held in gc.get_referents(connection)
                if type(held) is list
                for item in held
            )

        try:
            connection.execute("CREATE TABLE b (data BLOB)")
            connection.execute("INSERT INTO b VALUES (zeroblob(1))")
            before = dead_references()
            for _ in range(500):
                connection.blobopen("b", "data", 1).close()
            assert dead_references() == before + 500
        finally:
            connection.close()

    @pytest.mark.timing
    def test_blob_handles_opened_add_memory_and_time_to_close(self) -> None:
        def held_and_close_ns(handles: int) -> tuple[int, float]:
            connection: Any = sqlite3.connect(":memory:")
            connection.execute("CREATE TABLE b (data BLOB)")
            connection.execute("INSERT INTO b VALUES (zeroblob(1))")
            connection.commit()
            tracemalloc.start()
            try:
                for _ in range(handles):
                    connection.blobopen("b", "data", 1).close()
                held = tracemalloc.get_traced_memory()[0]
            finally:
                tracemalloc.stop()
            start = time.perf_counter_ns()
            connection.close()
            return held, float(time.perf_counter_ns() - start)

        few_held, few_ns = min((held_and_close_ns(100) for _ in range(5)), key=lambda r: r[1])
        many_held, many_ns = min((held_and_close_ns(100_000) for _ in range(2)), key=lambda r: r[1])

        assert many_held > 100_000 * 32, f"100,000 closed handles hold {many_held} bytes"
        assert many_held > few_held * 100, (few_held, many_held)
        assert many_ns > few_ns * 20, f"100 handles: {few_ns:.0f}ns, 100,000: {many_ns:.0f}ns"

    def test_an_unfinished_cursor_keeps_the_database_locked(self, tmp_path: pathlib.Path) -> None:
        path = tmp_path / "db.sqlite"
        connection = sqlite3.connect(path)
        other = sqlite3.connect(path, timeout=0)
        try:
            connection.execute("CREATE TABLE t (a)")
            connection.executemany("INSERT INTO t VALUES (?)", [(1,), (2,), (3,)])
            cursor = connection.execute("SELECT a FROM t")
            assert cursor.fetchone() is not None

            connection.close()
            with pytest.raises(sqlite3.OperationalError, match="locked"):
                other.execute("BEGIN IMMEDIATE")

            del cursor
            other.execute("BEGIN IMMEDIATE")
            assert other.execute("SELECT count(*) FROM t").fetchone() == (0,)
        finally:
            connection.close()
            other.close()

    def test_uncommitted_changes_are_lost(self, tmp_path: Any) -> None:
        path = tmp_path / "db.sqlite"
        connection = sqlite3.connect(path)
        connection.execute("CREATE TABLE t (a)")
        connection.commit()
        connection.execute("INSERT INTO t VALUES (1)")
        connection.close()

        reopened = sqlite3.connect(path)
        try:
            assert reopened.execute("SELECT count(*) FROM t").fetchone() == (0,)
        finally:
            reopened.close()


class TestDroppingAnUnclosedConnection:
    """`Connection.__del__()`: closing waits for the garbage collector, rolls
    back, and warns from 3.13. The collector is off inside each test, so
    only the explicit `gc.collect()` can run it."""

    class Weak(sqlite3.Connection):
        """A subclass, because a plain Connection takes no weak reference."""

    @pytest.fixture(autouse=True)
    def _collector_off(self) -> Iterator[None]:
        enabled = gc.isenabled()
        gc.collect()
        gc.disable()
        try:
            yield
        finally:
            if enabled:
                gc.enable()

    @pytest.mark.parametrize("cached_statements", [128, 0])
    def test_it_waits_for_the_collector(self, cached_statements: int) -> None:
        connection = sqlite3.connect(
            ":memory:", factory=self.Weak, cached_statements=cached_statements
        )
        alive = weakref.ref(connection)

        del connection
        assert alive() is not None, "reference counting alone freed it"

        with warnings.catch_warnings():
            warnings.simplefilter("ignore", ResourceWarning)
            gc.collect()
        assert alive() is None

    def test_a_closed_connection_does_not_wait_or_warn(self) -> None:
        connection = sqlite3.connect(":memory:", factory=self.Weak)
        alive = weakref.ref(connection)
        connection.close()

        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            del connection
            assert alive() is None
        assert caught == []

    def test_collection_rolls_back_and_releases_the_file(self, tmp_path: pathlib.Path) -> None:
        path = tmp_path / "db.sqlite"
        connection = sqlite3.connect(path)
        other = sqlite3.connect(path, timeout=0)
        try:
            connection.execute("CREATE TABLE t (a)")
            connection.commit()
            connection.execute("INSERT INTO t VALUES (1)")

            del connection
            with pytest.raises(sqlite3.OperationalError, match="locked"):
                other.execute("BEGIN IMMEDIATE")

            with warnings.catch_warnings():
                warnings.simplefilter("ignore", ResourceWarning)
                gc.collect()
            other.execute("BEGIN IMMEDIATE")
            assert other.execute("SELECT count(*) FROM t").fetchone() == (0,)
        finally:
            other.close()

    def test_it_warns_from_3_13(self) -> None:
        connection = sqlite3.connect(":memory:")

        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            del connection
            gc.collect()

        messages = [str(w.message) for w in caught if w.category is ResourceWarning]
        unclosed = [message for message in messages if message.startswith("unclosed database")]
        assert len(unclosed) == (1 if sys.version_info >= (3, 13) else 0), messages

    def test_the_method_exists_from_3_12_and_closes(self) -> None:
        assert ("__del__" in vars(sqlite3.Connection)) is (sys.version_info >= (3, 12))
        if sys.version_info < (3, 12):
            pytest.skip("version: Connection.__del__ is Python 3.12+")
        connection: Any = sqlite3.connect(":memory:")
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", ResourceWarning)
            connection.__del__()
        with pytest.raises(sqlite3.ProgrammingError, match="closed database"):
            connection.execute("SELECT 1")


class TestCallingAConnection:
    """`Connection.__call__(sql)` compiles; the statement cache calls it on a
    miss and never sees what a direct call returns."""

    def test_the_cache_calls_it_only_on_a_miss(self) -> None:
        compiled: list[str] = []

        class Recording(sqlite3.Connection):
            def __call__(self, sql: str) -> Any:
                compiled.append(sql)
                return super().__call__(sql)  # type: ignore[misc]

        connection = sqlite3.connect(":memory:", factory=Recording)
        try:
            for _ in range(3):
                connection.execute("SELECT 1").fetchone()
            assert compiled == ["SELECT 1"]
        finally:
            connection.close()

    def test_a_direct_call_compiles_every_time(self) -> None:
        connection: Any = sqlite3.connect(":memory:")
        try:
            selects = count_compiles(connection)

            statement = connection("SELECT 1")
            connection("SELECT 1")
            assert len(selects) == 2

            connection.execute("SELECT 1").fetchone()
            assert len(selects) == 3, "a direct call should not have filled the cache"
            connection.execute("SELECT 1").fetchone()
            assert len(selects) == 3

            for refuses in (connection.execute, connection.cursor().execute, connection):
                with pytest.raises(TypeError):
                    refuses(statement)
            assert [name for name in dir(statement) if not name.startswith("_")] == []
        finally:
            connection.close()


class TestTransactions:
    """Commit is a no-op outside a transaction; several setters commit."""

    def test_commit_outside_a_transaction_issues_nothing(self) -> None:
        connection = sqlite3.connect(":memory:")
        try:
            issued = trace(connection)
            connection.commit()
            connection.rollback()
            assert issued == []

            connection.execute("CREATE TABLE t (a)")
            connection.execute("INSERT INTO t VALUES (1)")
            assert connection.in_transaction
            connection.commit()
            assert issued[-1] == "COMMIT"
            assert not connection.in_transaction
        finally:
            connection.close()

    @pytest.mark.parametrize("setter", ["isolation_level", "autocommit"])
    def test_switching_to_autocommit_commits(self, setter: str) -> None:
        if setter == "autocommit" and sys.version_info < (3, 12):
            pytest.skip("version: Connection.autocommit is Python 3.12+")
        connection = sqlite3.connect(":memory:")
        try:
            issued = trace(connection)
            connection.execute("CREATE TABLE t (a)")
            connection.execute("INSERT INTO t VALUES (1)")
            assert connection.in_transaction

            if setter == "isolation_level":
                connection.isolation_level = None
            else:
                connection.autocommit = True  # type: ignore[attr-defined]

            assert issued[-1] == "COMMIT"
            assert not connection.in_transaction
        finally:
            connection.close()

    def test_executescript_commits_first(self) -> None:
        connection = sqlite3.connect(":memory:")
        try:
            issued = trace(connection)
            connection.execute("CREATE TABLE t (a)")
            connection.execute("INSERT INTO t VALUES (1)")

            connection.executescript("SELECT 1;")

            assert issued[-2:] == ["COMMIT", "SELECT 1;"]
        finally:
            connection.close()

    def test_the_context_manager_commits_rolls_back_and_stays_open(
        self, rows: sqlite3.Connection
    ) -> None:
        with rows:
            rows.execute("INSERT INTO t VALUES (?, ?, ?)", (99_999, "new", 1))
        assert rows.execute("SELECT name FROM t WHERE id = 99999").fetchone() == ("new",)

        with pytest.raises(RuntimeError):
            with rows:
                rows.execute("INSERT INTO t VALUES (?, ?, ?)", (99_998, "gone", 1))
                raise RuntimeError("abandon")
        assert rows.execute("SELECT count(*) FROM t WHERE id = 99998").fetchone() == (0,)

        assert rows.execute("SELECT 1").fetchone() == (1,)

    def test_entering_returns_the_connection_and_begins_nothing(self) -> None:
        connection = sqlite3.connect(":memory:")
        try:
            issued = trace(connection)
            with connection as entered:
                assert entered is connection
                assert not connection.in_transaction
            assert issued == []
        finally:
            connection.close()

    def test_leaving_commits_or_rolls_back(self, rows: sqlite3.Connection) -> None:
        issued = trace(rows)

        with rows:
            rows.execute("DELETE FROM t WHERE id = 1")
        assert issued[-2:] == ["DELETE FROM t WHERE id = 1", "COMMIT"]
        assert not rows.in_transaction

        with pytest.raises(RuntimeError, match="abandon"):
            with rows:
                rows.execute("DELETE FROM t WHERE id = 2")
                raise RuntimeError("abandon")
        assert issued[-2:] == ["DELETE FROM t WHERE id = 2", "ROLLBACK"]
        assert not rows.in_transaction

    def test_a_failing_commit_rolls_back_and_raises(self) -> None:
        """A deferred foreign key is checked by COMMIT itself."""
        connection = sqlite3.connect(":memory:")
        try:
            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute("CREATE TABLE parent (id INTEGER PRIMARY KEY)")
            connection.execute(
                "CREATE TABLE child (p REFERENCES parent(id) DEFERRABLE INITIALLY DEFERRED)"
            )
            issued = trace(connection)

            with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
                with connection:
                    connection.execute("INSERT INTO child VALUES (5)")

            assert issued[-2:] == ["COMMIT", "ROLLBACK"]
            assert not connection.in_transaction
            assert connection.execute("SELECT count(*) FROM child").fetchone() == (0,)
        finally:
            connection.close()

    @pytest.mark.skipif(sys.version_info < (3, 12), reason="autocommit is Python 3.12+")
    @pytest.mark.parametrize("fails", [False, True])
    def test_autocommit_true_neither_commits_nor_rolls_back(self, fails: bool) -> None:
        """Even a transaction the block opened itself is left as it was."""
        connection: Any = sqlite3.connect(":memory:", autocommit=True)  # type: ignore[call-arg]
        try:
            connection.execute("CREATE TABLE t (a)")
            issued = trace(connection)
            try:
                with connection:
                    connection.execute("BEGIN")
                    connection.execute("INSERT INTO t VALUES (1)")
                    if fails:
                        raise RuntimeError("abandon")
            except RuntimeError:
                assert fails
            else:
                assert not fails

            assert issued == ["BEGIN", "INSERT INTO t VALUES (1)"]
            assert connection.in_transaction
            assert connection.execute("SELECT count(*) FROM t").fetchone() == (1,)
        finally:
            connection.close()

    @pytest.mark.timing
    def test_one_commit_beats_one_commit_per_row(self, tmp_path: pathlib.Path) -> None:
        def run(commit_each: bool, attempt: int) -> float:
            path = tmp_path / f"{commit_each}-{attempt}.db"
            connection = sqlite3.connect(path)
            connection.execute("CREATE TABLE t (a)")
            connection.commit()
            start = time.perf_counter()
            for value in range(100):
                connection.execute("INSERT INTO t VALUES (?)", (value,))
                if commit_each:
                    connection.commit()
            connection.commit()
            elapsed = time.perf_counter() - start
            connection.close()
            return elapsed

        batched = min(run(False, attempt) for attempt in range(3))
        per_row = min(run(True, attempt) for attempt in range(3))

        assert per_row > batched * 10, (
            f"a commit per row should wait for the disk 100 times: "
            f"batched={batched:.2e}s per_row={per_row:.2e}s"
        )


class TestConnectionShortcuts:
    """`Connection.execute()` makes a cursor and returns it."""

    def test_each_call_returns_a_new_cursor(self) -> None:
        connection = sqlite3.connect(":memory:")
        try:
            first = connection.execute("SELECT 1")
            second = connection.execute("SELECT 1")
            assert isinstance(first, sqlite3.Cursor)
            assert first is not second
            assert first.connection is connection
        finally:
            connection.close()

    def test_a_cursor_copies_row_factory_when_created(self) -> None:
        connection = sqlite3.connect(":memory:")
        try:
            before = connection.cursor()
            connection.row_factory = sqlite3.Row
            after = connection.cursor()

            assert before.row_factory is None
            assert after.row_factory is sqlite3.Row
            assert type(before.execute("SELECT 1 AS a").fetchone()) is tuple
        finally:
            connection.close()

    def test_the_exception_classes_are_reachable_from_a_connection(self) -> None:
        connection = sqlite3.connect(":memory:")
        try:
            assert connection.Error is sqlite3.Error
            assert connection.IntegrityError is sqlite3.IntegrityError
        finally:
            connection.close()


class TestIndexesDecideThePlan:
    """The query rows, asserted through SQLite's own EXPLAIN QUERY PLAN:
    SEARCH is a B-tree descent, SCAN the whole table."""

    @staticmethod
    def _plan(connection: sqlite3.Connection, sql: str, parameters: tuple[Any, ...] = ()) -> str:
        found = connection.execute(f"EXPLAIN QUERY PLAN {sql}", parameters).fetchall()
        return " ".join(str(row[3]) for row in found)

    def test_the_rowid_is_searched(self, rows: sqlite3.Connection) -> None:
        assert "SEARCH" in self._plan(rows, "SELECT * FROM t WHERE id = ?", (4_999,))

    def test_an_unindexed_column_is_scanned(self, rows: sqlite3.Connection) -> None:
        assert "SCAN" in self._plan(rows, "SELECT * FROM t WHERE name = ?", ("n4999",))

    def test_an_index_turns_the_scan_into_a_search(self, rows: sqlite3.Connection) -> None:
        rows.execute("CREATE INDEX idx_name ON t(name)")

        assert "SEARCH" in self._plan(rows, "SELECT * FROM t WHERE name = ?", ("n4999",))

    def test_a_covering_index_is_named_as_such(self, rows: sqlite3.Connection) -> None:
        rows.execute("CREATE INDEX idx_name ON t(name)")

        covering = self._plan(rows, "SELECT name FROM t WHERE name = ?", ("n1",))
        other = self._plan(rows, "SELECT * FROM t WHERE name = ?", ("n1",))

        assert "COVERING INDEX" in covering, covering
        assert "USING INDEX" in other and "COVERING" not in other, other

    def test_a_limit_stops_a_scan_early(self, rows: sqlite3.Connection) -> None:
        def steps(sql: str) -> int:
            count = 0

            def progress() -> int:
                nonlocal count
                count += 1
                return 0

            rows.set_progress_handler(progress, 1)
            try:
                rows.execute(sql).fetchall()
            finally:
                rows.set_progress_handler(None, 0)
            return count

        limited = steps("SELECT * FROM t WHERE age = 1 LIMIT 1")
        full = steps("SELECT * FROM t WHERE age = 1")

        assert limited * 50 < full, (limited, full)

    def test_order_by_without_an_index_sorts(self, rows: sqlite3.Connection) -> None:
        assert "TEMP B-TREE" in self._plan(rows, "SELECT * FROM t ORDER BY name")
        rows.execute("CREATE INDEX idx_name ON t(name)")
        assert "TEMP B-TREE" not in self._plan(rows, "SELECT * FROM t ORDER BY name")

    def test_update_and_delete_inherit_the_same_split(self, rows: sqlite3.Connection) -> None:
        assert "SEARCH" in self._plan(rows, "DELETE FROM t WHERE id = ?", (1,))
        assert "SCAN" in self._plan(rows, "DELETE FROM t WHERE name = ?", ("n1",))
        assert "SEARCH" in self._plan(rows, "UPDATE t SET age = 0 WHERE id = ?", (1,))
        assert "SCAN" in self._plan(rows, "UPDATE t SET age = 0 WHERE name = ?", ("n1",))

    @pytest.mark.timing
    def test_the_index_is_worth_what_the_plan_says(self, rows: sqlite3.Connection) -> None:
        scan_ns = best_ns(
            lambda: rows.execute("SELECT * FROM t WHERE name = ?", ("n4999",)).fetchone(),
            inner=3,
        )
        rows.execute("CREATE INDEX idx_name ON t(name)")
        search_ns = best_ns(
            lambda: rows.execute("SELECT * FROM t WHERE name = ?", ("n4999",)).fetchone(),
            inner=20,
        )

        ratio = scan_ns / search_ns
        assert ratio > 10, f"the index was worth x{ratio:.2f} over 5,000 rows"


class TestUpdateTouchesOnlyChangedIndexes:
    """UPDATE pays for the indexes on the columns it changes, not the rest.

    20,000 rows; every row updated. Five indexes on b..f leave an update of the
    unindexed column a within 3x of the same update on an unindexed table,
    while updating the indexed b costs more than 3x updating a (about 15x on
    the dev box).
    """

    @staticmethod
    def _update_s(column: str, indexes: int) -> float:
        connection = sqlite3.connect(":memory:")
        try:
            connection.execute("CREATE TABLE t (a, b, c, d, e, f)")
            for position, indexed in enumerate("bcdef"[:indexes]):
                connection.execute(f"CREATE INDEX i{position} ON t({indexed})")
            connection.executemany(
                "INSERT INTO t VALUES (?, ?, ?, ?, ?, ?)", ((i,) * 6 for i in range(20_000))
            )
            best: float | None = None
            for _ in range(3):
                start = time.perf_counter()
                connection.execute(f"UPDATE t SET {column} = {column} + 1")
                elapsed = time.perf_counter() - start
                best = elapsed if best is None else min(best, elapsed)
            assert best is not None
            return best
        finally:
            connection.close()

    @pytest.mark.timing
    def test_an_unindexed_column_skips_the_indexes(self) -> None:
        bare = self._update_s("a", 0)
        indexed_table = self._update_s("a", 5)
        indexed_column = self._update_s("b", 5)

        assert indexed_table < bare * 3, (bare, indexed_table)
        assert indexed_column > indexed_table * 3, (indexed_table, indexed_column)


class TestFetchingHoldsWhatYouAskFor:
    """Fixed-width values isolate the retained row-count dimension."""

    @pytest.fixture
    def payloads(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(":memory:")
        connection.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, payload TEXT)")
        connection.executemany(
            "INSERT INTO t VALUES (?, ?)", [(i, "x" * 100) for i in range(20_000)]
        )
        yield connection
        connection.close()

    def test_fetchall_holds_the_result_and_iteration_does_not(
        self, payloads: sqlite3.Connection
    ) -> None:
        collected = peak_bytes(lambda: payloads.execute("SELECT * FROM t").fetchall())
        streamed = peak_bytes(lambda: sum(1 for _ in payloads.execute("SELECT * FROM t")))

        assert collected > 1_000_000, f"fetchall peaked at only {collected} bytes"
        assert streamed * 100 < collected, f"streaming peaked at {streamed} bytes"

    def test_fetchmany_holds_the_batch(self, payloads: sqlite3.Connection) -> None:
        batch = peak_bytes(lambda: payloads.execute("SELECT * FROM t").fetchmany(100))
        collected = peak_bytes(lambda: payloads.execute("SELECT * FROM t").fetchall())

        assert batch < collected / 100

    def test_fetchmany_defaults_to_arraysize(self, payloads: sqlite3.Connection) -> None:
        cursor = payloads.execute("SELECT id FROM t")
        assert cursor.arraysize == 1
        assert len(cursor.fetchmany()) == 1
        cursor.arraysize = 500
        assert len(cursor.fetchmany()) == 500

    def test_a_cursor_is_its_own_iterator(self, payloads: sqlite3.Connection) -> None:
        cursor = payloads.execute("SELECT id FROM t WHERE id < 3 ORDER BY id")
        assert iter(cursor) is cursor

        for row in cursor:
            assert row == (0,)
            break
        assert list(cursor) == [(1,), (2,)]
        with pytest.raises(StopIteration):
            next(cursor)

    def test_fetchone_returns_none_at_the_end(self) -> None:
        connection = sqlite3.connect(":memory:")
        try:
            cursor = connection.execute("SELECT 1")
            assert cursor.fetchone() == (1,)
            assert cursor.fetchone() is None
        finally:
            connection.close()

    @pytest.mark.parametrize(
        "operation", ["script", "fetchone", "fetchmany", "fetchall", "iterate"]
    )
    def test_fixed_sql_does_more_work_as_the_table_grows(self, operation: str) -> None:
        """Each fetch runs the query to the next row, so a fetch returning one
        row scans every nonmatching row after it."""
        work = []
        for count in (100, 10_000):
            connection = sqlite3.connect(":memory:")
            try:
                connection.execute("CREATE TABLE t (x INTEGER)")
                connection.executemany("INSERT INTO t VALUES (?)", ((i,) for i in range(count)))
                steps = 0

                def progress() -> int:
                    nonlocal steps
                    steps += 1
                    return 0

                if operation == "script":
                    connection.set_progress_handler(progress, 1)
                    connection.executescript("SELECT sum(x) FROM t;")
                else:
                    cursor = connection.execute("SELECT x FROM t WHERE x = 0")
                    connection.set_progress_handler(progress, 1)
                    if operation == "fetchone":
                        assert cursor.fetchone() == (0,)
                    elif operation == "fetchmany":
                        assert cursor.fetchmany(1) == [(0,)]
                    elif operation == "fetchall":
                        assert cursor.fetchall() == [(0,)]
                    else:
                        assert next(cursor) == (0,)
                work.append(steps)
                connection.set_progress_handler(None, 0)
            finally:
                connection.close()
        assert work[1] > work[0] * 50, work

    @pytest.mark.parametrize("operation", ["fetchone", "fetchmany", "fetchall", "iterate"])
    @pytest.mark.parametrize("kind", [str, bytes])
    def test_one_column_payload_controls_fetch_allocation(self, operation: str, kind: type) -> None:
        retained = []
        connection = sqlite3.connect(":memory:")
        try:
            for length in (1_000, 1_000_000):
                value = "x" * length if kind is str else b"x" * length
                cursor = connection.execute("SELECT ? UNION ALL SELECT ?", (value, value))
                tracemalloc.start()
                try:
                    if operation == "fetchone":
                        result = cursor.fetchone()
                    elif operation == "fetchmany":
                        result = cursor.fetchmany(1)
                    elif operation == "fetchall":
                        result = cursor.fetchall()
                    else:
                        result = next(cursor)
                    retained.append(tracemalloc.get_traced_memory()[0])
                finally:
                    tracemalloc.stop()
                row = result[0] if operation in ("fetchmany", "fetchall") else result
                assert len(row) == 1 and row[0] == value
                assert row[0] is not value
        finally:
            connection.close()
        assert retained[1] > retained[0] * 100, retained

    def test_each_fetch_converts_its_own_row(self) -> None:
        connection = sqlite3.connect(":memory:")
        conversions = []

        def text_factory(raw: bytes) -> str:
            conversions.append(len(raw))
            return raw.decode("utf-8")

        connection.text_factory = text_factory
        try:
            cursor = connection.execute("SELECT 'first' UNION ALL SELECT 'second'")
            assert conversions == []
            assert cursor.fetchone() == ("first",)
            assert conversions == [5]
            assert cursor.fetchall() == [("second",)]
            assert conversions == [5, 6]
        finally:
            connection.close()


class TestBinding:
    """`execute()` and `executemany()` pay for the bound bytes, one set at a
    time."""

    @pytest.mark.timing
    @pytest.mark.parametrize("kind", [str, bytes])
    @pytest.mark.parametrize("many", [False, True])
    def test_binding_cost_grows_at_fixed_parameter_count(self, kind: type, many: bool) -> None:
        """SQL returns or stores only the fixed-size type name, so result
        copying and table storage do not grow with the parameter bytes."""
        times = []
        connection = sqlite3.connect(":memory:")
        try:
            connection.execute("CREATE TABLE t (v TEXT)")
            cursor = connection.cursor()
            for length in (1_000, 1_000_000):
                value = "x" * length if kind is str else b"x" * length
                params = (value,)
                sets = [params] * 3
                if many:
                    call = partial(cursor.executemany, "INSERT INTO t VALUES (typeof(?))", sets)
                else:
                    call = partial(cursor.execute, "SELECT typeof(?)", params)
                call()
                times.append(best_ns(call, inner=10))
        finally:
            connection.close()
        assert times[1] > times[0] * 5, times

    def test_binding_copies_mutable_blob_contents(self) -> None:
        connection = sqlite3.connect(":memory:")
        try:
            for length in (1_000, 1_000_000):
                value = bytearray(b"x" * length)
                cursor = connection.execute("SELECT ?", (value,))
                value[:] = b"y" * length
                assert cursor.fetchone() == (b"x" * length,)
        finally:
            connection.close()

    def test_executemany_takes_one_set_at_a_time(self) -> None:
        log: list[tuple[str, int]] = []
        connection = sqlite3.connect(":memory:")
        try:
            connection.execute("CREATE TABLE t (a)")
            connection.create_function("record", 1, lambda v: log.append(("run", v)) or v)

            def sets() -> Iterator[tuple[int]]:
                for i in range(3):
                    log.append(("take", i))
                    yield (i,)

            connection.executemany("INSERT INTO t VALUES (record(?))", sets())

            assert log == [
                ("take", 0),
                ("run", 0),
                ("take", 1),
                ("run", 1),
                ("take", 2),
                ("run", 2),
            ]
        finally:
            connection.close()

    def test_executemany_refuses_a_query(self) -> None:
        connection = sqlite3.connect(":memory:")
        try:
            with pytest.raises(sqlite3.ProgrammingError):
                connection.executemany("SELECT ?", [(1,)])
        finally:
            connection.close()


class TestDescription:
    """Built by `execute()`, the same tuple on each access."""

    @pytest.mark.parametrize("count", [1, 100])
    @pytest.mark.parametrize("name_length", [10, 1_000])
    def test_execution_builds_it_and_access_reuses_it(self, count: int, name_length: int) -> None:
        connection = sqlite3.connect(":memory:")
        try:
            names = [f"c{i}" + "x" * name_length for i in range(count)]
            sql = "SELECT " + ", ".join(f'1 AS "{name}"' for name in names)
            cursor: Any = connection.cursor()
            assert cursor.description is None
            cursor.execute(sql)
            first: Any = cursor.description
            assert [column[0] for column in first] == names
            assert all(len(column) == 7 and column[1:] == (None,) * 6 for column in first)
            assert cursor.description is first
            cursor.fetchall()
            assert cursor.description is first
            cursor.execute(sql)
            assert cursor.description == first and cursor.description is not first
        finally:
            connection.close()


class TestRow:
    """`row[name]` compares with each column name in turn; the rest is tuple
    work on the row's values."""

    class CountingKey(str):
        comparisons = 0

        def __eq__(self, other: object) -> bool:
            type(self).comparisons += 1
            return str.__eq__(self, other)

        __hash__ = str.__hash__

    @pytest.fixture
    def wide(self) -> Iterator[sqlite3.Row]:
        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        columns = ", ".join(f"{index} AS c{index}" for index in range(60))
        yield connection.execute(f"SELECT {columns}").fetchone()
        connection.close()

    def _lookup(self, row: sqlite3.Row, name: str) -> tuple[Any, int]:
        self.CountingKey.comparisons = 0
        value = row[self.CountingKey(name)]
        return value, self.CountingKey.comparisons

    def test_the_first_column_takes_one_comparison(self, wide: sqlite3.Row) -> None:
        assert self._lookup(wide, "c0") == (0, 1)

    def test_the_last_column_takes_one_per_column(self, wide: sqlite3.Row) -> None:
        assert self._lookup(wide, "c59") == (59, 60)
        assert self._lookup(wide, "C59") == (59, 60)

    def test_a_missing_name_tries_every_column(self, wide: sqlite3.Row) -> None:
        self.CountingKey.comparisons = 0
        with pytest.raises(IndexError):
            wide[self.CountingKey("absent")]
        assert self.CountingKey.comparisons == 60

    def test_only_ascii_letters_fold_case(self) -> None:
        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        try:
            row = connection.execute('SELECT 1 AS "Äb", 2 AS "Cd"').fetchone()
            assert row["cD"] == 2
            with pytest.raises(IndexError):
                row["äb"]
            with pytest.raises(IndexError):
                row["ÄB"]
        finally:
            connection.close()

    def test_keys_is_a_new_list_each_call(self, wide: sqlite3.Row) -> None:
        assert wide.keys() == [f"c{index}" for index in range(60)]
        assert wide.keys() is not wide.keys()

    def test_the_tuple_operations(self, wide: sqlite3.Row) -> None:
        assert wide[0] == 0 and wide[-1] == 59
        assert wide[10:13] == (10, 11, 12)
        assert type(wide[10:13]) is tuple
        assert len(wide) == 60
        assert list(wide) == list(range(60))

    def test_equal_rows_compare_and_hash_equal(self) -> None:
        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        try:
            first = connection.execute("SELECT 1 AS a, 2 AS b").fetchone()
            second = connection.execute("SELECT 1 AS a, 2 AS b").fetchone()
            renamed = connection.execute("SELECT 1 AS a, 2 AS c").fetchone()
            assert first == second and hash(first) == hash(second)
            assert first != renamed
            assert not first != second and not first == renamed
            assert first != (1, 2) and not first == (1, 2)
        finally:
            connection.close()

    class CountingValue:
        """Equal to its own kind, counting what is compared and hashed."""

        compared = 0
        hashed = 0

        def __eq__(self, other: object) -> bool:
            type(self).compared += 1
            return isinstance(other, type(self))

        def __hash__(self) -> int:
            type(self).hashed += 1
            return 7

    @pytest.mark.parametrize("count", [10, 1_000])
    def test_equality_and_hash_visit_every_value(self, count: int) -> None:
        connection = sqlite3.connect(":memory:")
        counter = self.CountingValue
        try:
            same = connection.execute("SELECT 1 AS a")
            left = sqlite3.Row(same, tuple(counter() for _ in range(count)))
            right = sqlite3.Row(same, tuple(counter() for _ in range(count)))
            renamed = sqlite3.Row(
                connection.execute("SELECT 1 AS b"), tuple(counter() for _ in range(count))
            )

            for compare, expected in ((operator.eq, True), (operator.ne, False)):
                counter.compared = 0
                assert compare(left, right) is expected
                assert counter.compared == count

            counter.compared = 0
            assert left != renamed
            assert not left == renamed
            assert counter.compared == 0, "different names should settle it"

            counter.hashed = 0
            hash(left)
            assert counter.hashed == count
            hash(left)
            repeat = 0 if sys.version_info >= (3, 14) else count
            assert counter.hashed == count + repeat
        finally:
            connection.close()

    @pytest.mark.parametrize(
        ("compare", "dunder"),
        [
            (operator.lt, "__lt__"),
            (operator.le, "__le__"),
            (operator.gt, "__gt__"),
            (operator.ge, "__ge__"),
        ],
    )
    def test_rows_are_not_ordered(
        self, wide: sqlite3.Row, compare: Callable[[Any, Any], Any], dunder: str
    ) -> None:
        with pytest.raises(TypeError, match="not supported between instances"):
            compare(wide, wide)
        assert getattr(wide, dunder)(wide) is NotImplemented

    def test_iterating_does_not_copy_the_values(self) -> None:
        connection = sqlite3.connect(":memory:")
        try:
            row = sqlite3.Row(connection.execute("SELECT 1"), tuple(range(100_000)))
            assert next(iter(row)) == 0

            peak = peak_bytes(lambda: next(iter(row)))

            assert peak < 1_000, f"iterating a 100,000-item row peaked at {peak} bytes"
        finally:
            connection.close()

    def test_construction_does_not_copy_the_values(self) -> None:
        connection = sqlite3.connect(":memory:")
        try:
            cursor = connection.execute("SELECT 1")
            data = tuple(range(100_000))
            sqlite3.Row(cursor, data)

            peak = peak_bytes(lambda: sqlite3.Row(cursor, data))

            assert peak < 1_000, f"wrapping a 100,000-item tuple peaked at {peak} bytes"
        finally:
            connection.close()


class TestConversion:
    """Adapters and converters: one dict entry each, then a call per value."""

    def test_a_round_trip_through_both(self) -> None:
        class Point:
            def __init__(self, x: float, y: float) -> None:
                self.x, self.y = x, y

        sqlite3.register_adapter(Point, lambda p: f"{p.x};{p.y}")
        sqlite3.register_converter(
            "point", lambda raw: Point(*(float(part) for part in raw.split(b";")))
        )
        connection = sqlite3.connect(":memory:", detect_types=sqlite3.PARSE_DECLTYPES)
        try:
            assert (Point, sqlite3.PrepareProtocol) in sqlite3.adapters
            assert "POINT" in sqlite3.converters
            connection.execute("CREATE TABLE places (location point)")
            connection.execute("INSERT INTO places VALUES (?)", (Point(1.0, 2.0),))

            restored = connection.execute("SELECT location FROM places").fetchone()[0]

            assert (restored.x, restored.y) == (1.0, 2.0)
        finally:
            connection.close()
            sqlite3.adapters.pop((Point, sqlite3.PrepareProtocol), None)
            sqlite3.converters.pop("POINT", None)

    def test_converters_are_looked_up_once_per_execute(self) -> None:
        connection = sqlite3.connect(":memory:", detect_types=sqlite3.PARSE_DECLTYPES)
        try:
            connection.execute("CREATE TABLE t (v WiBbLe)")
            connection.executemany("INSERT INTO t VALUES (?)", [("a",), ("b",)])
            cursor = connection.execute("SELECT v FROM t")

            sqlite3.register_converter("wibble", lambda raw: b"converted")
            assert cursor.fetchall() == [("a",), ("b",)]
            assert connection.execute("SELECT v FROM t").fetchall() == [(b"converted",)] * 2
        finally:
            connection.close()
            sqlite3.converters.pop("WIBBLE", None)

    def test_null_never_reaches_a_converter(self) -> None:
        seen: list[bytes] = []
        sqlite3.register_converter("tracked", lambda raw: seen.append(raw) or raw)
        connection = sqlite3.connect(":memory:", detect_types=sqlite3.PARSE_DECLTYPES)
        try:
            connection.execute("CREATE TABLE t (v tracked)")
            connection.executemany("INSERT INTO t VALUES (?)", [(None,), ("a",)])

            assert connection.execute("SELECT v FROM t").fetchall() == [(None,), (b"a",)]
            assert seen == [b"a"]
        finally:
            connection.close()
            sqlite3.converters.pop("TRACKED", None)

    def test_an_empty_value_never_reaches_a_converter(self) -> None:
        seen: list[bytes] = []
        sqlite3.register_converter("tracked", lambda raw: seen.append(raw) or raw)
        connection = sqlite3.connect(":memory:", detect_types=sqlite3.PARSE_DECLTYPES)
        try:
            connection.execute("CREATE TABLE t (v tracked)")
            connection.executemany("INSERT INTO t VALUES (?)", [("",), (b"",), ("x",)])

            assert connection.execute("SELECT v FROM t").fetchall() == [(None,), (None,), (b"x",)]
            assert seen == [b"x"]
        finally:
            connection.close()
            sqlite3.converters.pop("TRACKED", None)

    def test_parse_colnames_converts_by_column_alias(self) -> None:
        sqlite3.register_converter("shout", lambda raw: raw.upper())
        connection = sqlite3.connect(":memory:", detect_types=sqlite3.PARSE_COLNAMES)
        try:
            row = connection.execute("SELECT 'abc' AS \"v [shout]\"").fetchone()
            assert row == (b"ABC",)
        finally:
            connection.close()
            sqlite3.converters.pop("SHOUT", None)

    def test_the_registries_and_aliases(self) -> None:
        import datetime

        assert isinstance(sqlite3.adapters, dict)
        assert isinstance(sqlite3.converters, dict)
        assert sqlite3.Date is datetime.date
        assert sqlite3.Time is datetime.time  # type: ignore[attr-defined]
        assert sqlite3.Timestamp is datetime.datetime  # type: ignore[attr-defined]
        assert sqlite3.Binary is memoryview
        assert sqlite3.DateFromTicks(0) == datetime.date.fromtimestamp(0)
        assert sqlite3.PARSE_DECLTYPES & sqlite3.PARSE_COLNAMES == 0

    def test_adapt_uses_the_registry_then_the_fallback(self) -> None:
        class Money:
            pass

        sqlite3.register_adapter(Money, lambda value: "1.00")
        try:
            adapt: Any = sqlite3.adapt
            assert adapt(Money()) == "1.00"
            assert adapt(object(), sqlite3.PrepareProtocol, "alt") == "alt"
        finally:
            sqlite3.adapters.pop((Money, sqlite3.PrepareProtocol), None)


class TestCallbacks:
    """Registration is O(1); the callable runs once per call, row or
    comparison the SQL makes."""

    @pytest.fixture
    def names(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(":memory:")
        connection.execute("CREATE TABLE t (name TEXT, grp INTEGER)")
        connection.executemany(
            "INSERT INTO t VALUES (?, ?)", [(f"n{(i * 7919) % 1000}", i % 10) for i in range(1000)]
        )
        yield connection
        connection.close()

    def test_a_function_runs_once_per_row(self, names: sqlite3.Connection) -> None:
        calls: list[str] = []
        names.create_function("shout", 1, lambda text: calls.append(text) or text.upper())

        names.execute("SELECT shout(name) FROM t").fetchall()

        assert len(calls) == 1000

    def test_an_aggregate_steps_per_row_and_finalizes_per_group(
        self, names: sqlite3.Connection
    ) -> None:
        events: list[str] = []

        class Count:
            def __init__(self) -> None:
                self.total = 0

            def step(self, value: Any) -> None:
                events.append("step")
                self.total += 1

            def finalize(self) -> int:
                events.append("finalize")
                return self.total

        names.create_aggregate("tally", 1, Count)  # type: ignore[arg-type]

        result = names.execute("SELECT grp, tally(name) FROM t GROUP BY grp").fetchall()

        assert result == [(group, 100) for group in range(10)]
        assert events.count("step") == 1000
        assert events.count("finalize") == 10

    def test_a_collation_runs_once_per_comparison(self, names: sqlite3.Connection) -> None:
        comparisons: list[int] = []

        def compare(left: str, right: str) -> int:
            comparisons.append(1)
            return (left > right) - (left < right)

        names.create_collation("counted", compare)

        names.execute("SELECT name FROM t ORDER BY name COLLATE counted").fetchall()

        assert 999 <= len(comparisons) <= 2 * 1000 * math.log2(1000), len(comparisons)

    def test_the_authorizer_is_not_asked_again_for_a_cached_statement(
        self, names: sqlite3.Connection
    ) -> None:
        actions: list[int] = []
        names.set_authorizer(lambda action, *details: actions.append(action) or 0)

        names.execute("SELECT name FROM t WHERE grp = ?", (1,)).fetchall()
        compiled = len(actions)
        names.execute("SELECT name FROM t WHERE grp = ?", (2,)).fetchall()

        assert compiled > 0
        assert len(actions) == compiled

    def test_interrupt_aborts_the_running_query(self, names: sqlite3.Connection) -> None:
        names.set_progress_handler(lambda: names.interrupt() or 0, 100)
        try:
            with pytest.raises(sqlite3.OperationalError, match="interrupted"):
                names.execute("SELECT count(*) FROM t a, t b").fetchone()
        finally:
            names.set_progress_handler(None, 0)

    def test_limits_round_trip(self) -> None:
        connection: Any = sqlite3.connect(":memory:")
        try:
            category = sqlite3.SQLITE_LIMIT_SQL_LENGTH  # type: ignore[attr-defined]
            previous = connection.setlimit(category, 1_000)
            assert connection.getlimit(category) == 1_000
            assert previous >= 1_000
        finally:
            connection.close()


class TestCopyingADatabase:
    """`backup()` steps through pages; `iterdump()` yields a row at a time."""

    @staticmethod
    def _filled(rows: int, width: int = 20) -> sqlite3.Connection:
        connection = sqlite3.connect(":memory:")
        connection.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, payload TEXT)")
        connection.executemany(
            "INSERT INTO t VALUES (?, ?)", ((i, "x" * width) for i in range(rows))
        )
        connection.commit()
        return connection

    def test_backup_reports_once_per_step(self) -> None:
        source = self._filled(1_000, width=1_000)
        target = sqlite3.connect(":memory:")
        try:
            pages = source.execute("PRAGMA page_count").fetchone()[0]
            remaining: list[int] = []

            source.backup(
                target, pages=10, progress=lambda status, left, total: remaining.append(left)
            )

            assert len(remaining) == math.ceil(pages / 10)
            assert remaining[-1] == 0
            assert target.execute("SELECT count(*) FROM t").fetchone() == (1_000,)
        finally:
            source.close()
            target.close()

    def test_iterdump_yields_one_statement_per_row(self) -> None:
        connection = self._filled(100)
        try:
            statements = list(connection.iterdump())
            assert statements[0] == "BEGIN TRANSACTION;"
            assert statements[-1] == "COMMIT;"
            assert sum(s.startswith('INSERT INTO "t"') for s in statements) == 100
        finally:
            connection.close()

    def test_iterdump_memory_does_not_grow_with_the_table(self) -> None:
        peaks = []
        listed = 0
        for count in (20_000, 200_000):
            connection = self._filled(count)
            try:

                def consume(dumped: sqlite3.Connection = connection) -> None:
                    for _ in dumped.iterdump():
                        pass

                consume()
                peaks.append(peak_bytes(consume))
                if count == 200_000:
                    listed = peak_bytes(partial(list, connection.iterdump()))
            finally:
                connection.close()

        assert max(peaks) < 100_000, peaks
        assert listed > peaks[1] * 100, (listed, peaks)

    def test_serialize_returns_the_whole_database(self) -> None:
        connection: Any = self._filled(1_000, width=1_000)
        if not hasattr(connection, "serialize"):
            connection.close()
            pytest.skip("missing sqlite-serialize: this SQLite has no serialize API")
        copy: Any = sqlite3.connect(":memory:")
        try:
            image = connection.serialize()
            assert len(image) > 1_000_000
            assert image.startswith(b"SQLite format 3\x00")

            peak = peak_bytes(lambda: copy.deserialize(image))
            assert peak < 10_000, f"deserialize() peaked at {peak} bytes in Python"
            assert copy.execute("SELECT count(*) FROM t").fetchone() == (1_000,)
        finally:
            connection.close()
            copy.close()


class TestBlob:
    """`Blob` reads and writes part of a value without loading it."""

    SIZE = 20_000_000

    @pytest.fixture
    def blobs(self) -> Iterator[Any]:
        connection = sqlite3.connect(":memory:")
        connection.execute("CREATE TABLE b (data BLOB)")
        connection.execute("INSERT INTO b VALUES (zeroblob(?))", (self.SIZE,))
        connection.execute("INSERT INTO b VALUES (zeroblob(100))")
        yield connection
        connection.close()

    @pytest.mark.timing
    def test_a_fresh_handle_walks_to_a_deep_offset(self, blobs: Any) -> None:
        def fresh_read(offset: int) -> Callable[[], None]:
            def read() -> None:
                with blobs.blobopen("b", "data", 1) as blob:
                    blob.seek(offset)
                    blob.read(100)

            return read

        shallow = best_ns(fresh_read(0))
        deep = best_ns(fresh_read(self.SIZE - 100))

        ratio = deep / shallow
        assert ratio > 20, f"a first read at the end cost x{ratio:.1f} one at the start"

    @pytest.mark.timing
    @pytest.mark.parametrize("writes", [False, True])
    def test_indexing_pays_the_walk_once_per_handle(self, blobs: Any, writes: bool) -> None:
        """The first index at an offset walks to it; repeats do not, until a
        statement writes to the same table."""
        last = self.SIZE - 1

        def index(blob: Any, offset: int) -> None:
            if writes:
                blob[offset] = 7
            else:
                blob[offset]

        def once(blob: Any, offset: int) -> float:
            return best_ns(lambda: index(blob, offset), repeats=1)

        first: dict[int, list[float]] = {0: [], last: []}
        for _ in range(5):
            for offset, samples in first.items():
                with blobs.blobopen("b", "data", 1) as blob:
                    samples.append(once(blob, offset))
        shallow, deep = min(first[0]), min(first[last])
        assert deep > shallow * 20, f"first index: start={shallow:.0f}ns end={deep:.0f}ns"

        with blobs.blobopen("b", "data", 1, readonly=not writes) as blob:
            index(blob, last)
            warm = best_ns(lambda: index(blob, last), inner=200)
            assert deep > warm * 20, f"end: first={deep:.0f}ns repeat={warm:.0f}ns"

            again: list[float] = []
            for _ in range(5):
                blobs.execute("INSERT INTO b VALUES (NULL)")
                again.append(once(blob, last))
            assert min(again) > warm * 20, f"after a write: {again}, warm={warm:.0f}ns"

    @pytest.mark.timing
    def test_earlier_columns_count_towards_the_walk(self) -> None:
        connection: Any = sqlite3.connect(":memory:")
        try:
            connection.execute("CREATE TABLE w (before BLOB, data BLOB)")
            connection.execute("INSERT INTO w VALUES (NULL, zeroblob(100))")
            connection.execute("INSERT INTO w VALUES (zeroblob(?), zeroblob(100))", (self.SIZE,))

            def first_byte_ns(rowid: int) -> float:
                samples = []
                for _ in range(5):
                    with connection.blobopen("w", "data", rowid) as blob:
                        samples.append(best_ns(lambda opened=blob: opened[0], repeats=1))
                return min(samples)

            alone, behind = first_byte_ns(1), first_byte_ns(2)
        finally:
            connection.close()
        assert behind > alone * 20, f"first={alone:.0f}ns, after 20 MB={behind:.0f}ns"

    @pytest.mark.timing
    def test_length_does_not_depend_on_the_size(self, blobs: Any) -> None:
        with blobs.blobopen("b", "data", 1) as large, blobs.blobopen("b", "data", 2) as small:
            large_ns = best_ns(lambda: len(large), inner=1_000)
            small_ns = best_ns(lambda: len(small), inner=1_000)

        assert large_ns < small_ns * 3, (small_ns, large_ns)

    @pytest.mark.timing
    def test_one_handle_reads_any_offset_at_the_same_cost(self, blobs: Any) -> None:
        with blobs.blobopen("b", "data", 1) as blob:
            blob.seek(self.SIZE - 100)
            blob.read(100)

            def read_at(offset: int) -> Callable[[], Any]:
                return lambda: (blob.seek(offset), blob.read(100))

            shallow = best_ns(read_at(0), inner=200)
            deep = best_ns(read_at(self.SIZE - 100), inner=200)

        ratio = deep / shallow
        assert ratio < 3, f"a repeated read at the end cost x{ratio:.1f} one at the start"

    @pytest.mark.timing
    def test_opening_cost_does_not_grow_with_the_value(self, blobs: Any) -> None:
        large = best_ns(lambda: blobs.blobopen("b", "data", 1).close(), inner=50)
        small = best_ns(lambda: blobs.blobopen("b", "data", 2).close(), inner=50)

        ratio = large / small
        assert ratio < 3, f"opening a 20 MB blob cost x{ratio:.1f} opening a 100-byte one"

    def test_a_stepped_slice_reads_the_whole_span(self, blobs: Any) -> None:
        with blobs.blobopen("b", "data", 1) as blob:
            blob[0:10]
            span = 4_000_000

            peak = peak_bytes(lambda: blob[0 : span : span // 10])

            assert blob[0 : span : span // 10] == bytes(10)
            assert peak > span, f"a 10-byte stepped slice peaked at {peak} bytes"

    @pytest.mark.timing
    def test_a_stepped_slice_costs_its_span(self, blobs: Any) -> None:
        """Ten bytes returned either way, through a handle that has already
        reached the end of the longer span."""
        with blobs.blobopen("b", "data", 1) as blob:
            blob[4_000_000]
            narrow = best_ns(lambda: blob[0:4_000:400], inner=50)
            wide = best_ns(lambda: blob[0:4_000_000:400_000])

        assert wide > narrow * 20, f"4 KB span: {narrow:.0f}ns, 4 MB span: {wide:.0f}ns"

    def test_only_a_stepped_assignment_buffers_the_span(self, blobs: Any) -> None:
        with blobs.blobopen("b", "data", 1) as blob:
            span = 4_000_000
            whole = b"x" * span
            sparse = b"y" * 10
            blob[0:10] = b"z" * 10

            plain = peak_bytes(lambda: blob.__setitem__(slice(0, span), whole))
            stepped = peak_bytes(lambda: blob.__setitem__(slice(0, span, span // 10), sparse))

            assert plain < 10_000, f"assigning a prebuilt buffer peaked at {plain} bytes"
            assert stepped >= span, f"a 10-byte stepped assignment peaked at {stepped} bytes"
            assert blob[0:3] == b"yxx" and blob[0 : span : span // 10] == sparse
            with pytest.raises(IndexError, match="wrong size"):
                blob[0:4] = b"ab"

    def test_a_negative_step_raises(self, blobs: Any) -> None:
        with blobs.blobopen("b", "data", 2) as blob:
            with pytest.raises((SystemError, ValueError)):
                blob[8:2:-1]
            assert blob[2:8:-1] == b""

    @pytest.mark.parametrize("item", [0, 500, slice(0, 3), slice(None)])
    def test_nothing_can_be_deleted(self, blobs: Any, item: Any) -> None:
        with blobs.blobopen("b", "data", 2) as blob:
            with pytest.raises(TypeError, match="doesn't support"):
                del blob[item]
            assert len(blob) == 100

    def test_the_context_manager_closes_only_the_blob(self, blobs: Any) -> None:
        blobs.commit()
        blob = blobs.blobopen("b", "data", 2)
        with pytest.raises(RuntimeError):
            with blob as entered:
                assert entered is blob
                blob[0] = 65
                raise RuntimeError("abandon")

        with pytest.raises(sqlite3.ProgrammingError, match="closed blob"):
            len(blob)
        first = blobs.execute("SELECT substr(data, 1, 1) FROM b WHERE rowid = 2").fetchone()
        assert first == (b"A",), "the write should survive the exception"

    def test_closing_the_last_writable_handle_commits(self, tmp_path: pathlib.Path) -> None:
        """Seen by a second connection, which reads only what is committed."""
        path = tmp_path / "db.sqlite"
        writer: Any = sqlite3.connect(path)
        reader = sqlite3.connect(path)

        def committed() -> bytes:
            return reader.execute("SELECT data FROM b").fetchall()[0][0]

        try:
            writer.execute("CREATE TABLE b (data BLOB)")
            writer.execute("INSERT INTO b VALUES (zeroblob(1))")
            writer.commit()

            first = writer.blobopen("b", "data", 1)
            second = writer.blobopen("b", "data", 1)
            first[0] = 65
            assert not writer.in_transaction
            first.close()
            assert committed() == b"\x00"
            second.close()
            assert committed() == b"A"

            writer.execute("BEGIN")
            with writer.blobopen("b", "data", 1) as blob:
                blob[0] = 66
            assert committed() == b"A", "inside a transaction, closing commits nothing"
            writer.rollback()
            assert committed() == b"A"
        finally:
            writer.close()
            reader.close()

    def test_length_position_and_fixed_size(self, blobs: Any) -> None:
        with blobs.blobopen("b", "data", 2) as blob:
            assert len(blob) == 100
            blob.seek(98)
            assert blob.tell() == 98
            with pytest.raises(ValueError):
                blob.write(b"abc")
            blob[0] = 7
            assert blob[0] == 7 and type(blob[0]) is int


class TestErrors:
    """The DB-API hierarchy, and the result code carried on the exception."""

    def test_the_hierarchy(self) -> None:
        assert issubclass(sqlite3.IntegrityError, sqlite3.DatabaseError)
        assert issubclass(sqlite3.DatabaseError, sqlite3.Error)
        assert issubclass(sqlite3.InterfaceError, sqlite3.Error)
        assert issubclass(sqlite3.Error, Exception)
        assert issubclass(sqlite3.Warning, Exception)

    def test_a_constraint_violation_carries_its_code(self) -> None:
        connection = sqlite3.connect(":memory:")
        try:
            connection.execute("CREATE TABLE t (id INTEGER PRIMARY KEY)")
            connection.execute("INSERT INTO t VALUES (1)")

            with pytest.raises(sqlite3.IntegrityError) as caught:
                connection.execute("INSERT INTO t VALUES (1)")

            assert caught.value.sqlite_errorname == "SQLITE_CONSTRAINT_PRIMARYKEY"
            assert caught.value.sqlite_errorcode == sqlite3.SQLITE_CONSTRAINT_PRIMARYKEY
        finally:
            connection.close()


class TestModuleMetadata:
    """The DB-API constants and the helper that is not about a query."""

    def test_the_dbapi_metadata(self) -> None:
        assert sqlite3.apilevel == "2.0"
        assert sqlite3.paramstyle == "qmark"
        assert isinstance(sqlite3.threadsafety, int)

    def test_the_version_reported_is_sqlite_s(self) -> None:
        assert sqlite3.sqlite_version_info == tuple(
            int(part) for part in sqlite3.sqlite_version.split(".")
        )

    def test_complete_statement_wants_the_semicolon(self) -> None:
        assert sqlite3.complete_statement("SELECT 1;") is True
        assert sqlite3.complete_statement("SELECT 1") is False
        assert sqlite3.complete_statement("SELECT * FROM no_such_table;") is True

    def test_the_submodule_re_exports_the_module(self) -> None:
        from sqlite3 import dbapi2

        assert dbapi2.connect is sqlite3.connect
        assert dbapi2.Row is sqlite3.Row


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


def _missing_api(source: str) -> str | None:
    """The Connection method a block needs that this interpreter lacks."""
    for name in ("blobopen", "serialize"):
        if f".{name}(" in source and not hasattr(sqlite3.Connection, name):
            return name
    return None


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
    """Each block runs in its own subprocess against `:memory:` databases, so
    adapter registrations cannot leak between them and no files are left."""

    def test_the_page_has_the_expected_blocks(self) -> None:
        assert len(_blocks()) == EXPECTED_BLOCKS

    def test_no_block_opens_a_database_on_disk(self) -> None:
        for line, source in _blocks():
            for target in re.findall(r"connect\(([^,)]*)", source):
                assert target == "':memory:'", f"{PAGE.name}:{line} connects to {target}"

    def test_every_block_runs(self, tmp_path: pathlib.Path) -> None:
        failures: list[str] = []
        ran = 0
        skipped = 0
        for line, source in _blocks():
            if _missing_api(source):
                skipped += 1
                continue
            ran += 1
            workdir = tmp_path / f"block{line}"
            workdir.mkdir()
            result = _run_block(source, workdir)
            if result.returncode != 0:
                failures.append(f"{PAGE.name}:{line}\n{result.stderr.strip()}")

        assert ran + skipped == EXPECTED_BLOCKS
        assert not failures, "\n\n".join(failures)

    def test_the_runner_notices_a_broken_assertion(self, tmp_path: pathlib.Path) -> None:
        line, source = next(
            (n, s) for n, s in _blocks() if "actions.count(sqlite3.SQLITE_SELECT) == 1\n" in s
        )
        mutated = source.replace(
            "actions.count(sqlite3.SQLITE_SELECT) == 1\n",
            "actions.count(sqlite3.SQLITE_SELECT) == 10\n",
            1,
        )

        assert mutated != source, f"the mutation matched nothing in {PAGE.name}:{line}"
        assert _run_block(mutated, tmp_path).returncode != 0
