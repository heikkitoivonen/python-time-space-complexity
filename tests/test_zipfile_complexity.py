"""Tests for docs/stdlib/zipfile.md.

The page prices the module around the central directory: opening reads it,
closing after a change writes it, and member data is touched only by the
operations that read or write a member. Most claims are settled by counting
the bytes a wrapped file object reads or writes, which separates "the
directory" from "the data" with no tolerance; space claims by traced
allocation; the `zipfile.Path` index and scans by counting calls and the names
an iterator takes. Two claims need a stopwatch: `getinfo()` against
`namelist()`, and `ZipExtFile.readline()`.

Measurement scope:

* Opening in mode `'r'` reads the same number of bytes whether ten members
  hold 10 bytes or 1 MB each, and 100x the members (100 to 10,000) reads more
  than 50x the bytes and peaks at more than 20x the allocation. Mode `'w'`
  reads nothing from a 10,000-member archive and truncates it on disk; mode
  `'a'` reads more than 50x the bytes for 100x the members.
* `close()` after one added member writes more than 50x the bytes for 100x
  the existing members (10 to 1,000 and 100 to 10,000), and the bytes before
  the old central directory are unchanged, so member data is not rewritten. In
  mode `'r'`, and in mode `'a'` with nothing changed, it writes nothing;
  assigning `comment` alone makes it write the directory in mode `'a'`, and
  not in mode `'r'`.
* `ZipFile.__enter__()` returns the archive and moves no byte. Leaving a
  `with` block and dropping the last reference each write what `close()`
  does: more than 50x the bytes for 100x the existing members (100 to
  10,000) after one is added, and nothing from an unchanged archive, for
  `ZipFile` and `PyZipFile`. Writing the directory of 100 or 10,000 members
  through `__exit__()` or `__del__()` to a sink that keeps nothing peaks
  under 20,000 bytes. A file opened by name is closed and one passed in is
  not, with no `ResourceWarning`. A block that raises leaves a readable
  archive of the members written, and its exception propagates; an open
  `open(name, 'w')` stream, and a file object that fails, each make
  `close()` raise an error that replaces it. The same file failure under
  `__del__()` reaches only `sys.unraisablehook`, and leaves no readable
  archive. A cycle holding a writer and the only reference to its file
  leaves no archive either; without the cycle, or with the file opened by
  name, the archive is whole.
* `repr()` of an archive calls its file object's `__repr__()` once, and
  contains the 1,000,000-character result; opened by name it is
  under 200 characters longer than the path, and closed it names no file. `repr()` of a `ZipInfo`, a
  `ZipExtFile` and a `Path` are asserted against the fields the page names.
* `infolist()` is the same list object on every call and after
  `namelist()`, which is a new list each time. `getinfo()` is timed at 100
  and 100,000 members and asserted to stay within 3x; `namelist()` over the
  same pair is asserted above 100x.
* `open()` reads fewer than 1,000 bytes of a 4 MB member. `read()` peaks
  above the member's 4 MB; reading the same member in 4,096-byte chunks peaks
  under 256 KB, stored and deflated. `readline()` on one line of 10,000 and
  1,000,000 bytes is timed: 100x the line costs under 400x, where a
  quadratic scan would cost about 10,000x.
* `seek()` on a stored member reads no bytes forward or backward on 3.12+;
  before 3.12 it reads at least the distance. On a deflated, incompressible
  4 MB member a forward seek of 3 MB reads at least 3 MB, and a backward seek
  to 1 MB reads at least 1 MB, so it restarts from the start; a backward seek
  of five bytes within what the last read buffered reads nothing.
* `write(filename)` of a 20 MB file to an archive on disk peaks under 1 MB,
  stored and deflated. Writing 20 MB through `open(name, 'w')` in 64 KiB
  pieces peaks under 1 MB. `writestr()` of a 4 MB `str` peaks above 4 MB,
  and of the same bytes, stored, under 64 KB: the encoded copy is the `str`
  case's cost. A member written through `open(name, 'w')` is absent from
  `namelist()` until its stream closes.
* `extract()` of a 20 MB member and `testzip()` over it peak under 4 MB.
  `extractall()` without `members` calls `namelist()` once and creates
  missing parent directories. `testzip()` returns `None` for a sound archive
  and, with the second and third of three members altered, the second's name.
  With two entries under one name, altering the first leaves `testzip()`
  returning `None`, and altering the last makes it return the name.
* `is_zipfile()` reads the same number of bytes, under 1,000, from archives of
  10 and 10,000 members, and the same from one whose members hold 1 MB each;
  on 3.14+ it restores a file object's position. It is `False` for other
  data.
* `ZipInfo.from_file()` succeeds with the built-in `open` replaced by one that
  raises, so it does not read the file. `ZipInfo` fields are asserted against
  what was written. `ZipInfo.compress_level` is asserted on 3.13+ to be the
  archive's `compresslevel`, and `ZipInfo._for_archive()` on 3.14+ to copy
  the archive's compression.
* `zipfile.Path` builds its name index once for a read-mode archive across
  many `exists()`, `is_file()` and `joinpath()` calls, and once per call on a
  writable one; the index-building helper is counted. Five `iterdir()` calls
  build no name list on a read-mode archive whose index exists, and five on a
  writable one. `iterdir()` on a directory of 20 entries, and `glob()` for a
  pattern with one match, are handed a counting iterable in place of the name
  list of 210 names and take every name. `is_dir()` is asserted to
  follow a trailing slash, and `joinpath()` to add one only for a directory in
  the archive. A read-mode `ZipFile` given to `Path` is asserted to return
  the same `namelist()` object afterwards, with implied directories in it.
  `path / other` is `joinpath()` under another name. On 10,000 members its
  first call peaks above 500,000 bytes, a later one under 10,000 on a
  read-mode archive and above 500,000 again on a writable one. `str()`,
  `repr()`, `==` and `hash()` build no index on a writable archive. Equality
  and hashing by archive and name are asserted from 3.12, and by identity on
  3.11; `str()` of a path with no archive filename from 3.14.10 and 3.15.2,
  and its `TypeError` before.
  Version-gated attributes are asserted on the versions that have them;
  `is_symlink()` on an entry with symlink mode bits is `False` on 3.12 and
  `True` from 3.13.
* `PyZipFile.writepy()` on a package with a subpackage adds one `.pyc` per
  module, recursively.
* The exception aliases are asserted identical, `ZIP_STORED` the default,
  `LargeZipFile` raised for a ZIP64-sized member with `allowZip64=False`, and
  `BadZipFile` for other data and for a failed CRC. `ZIP_ZSTANDARD` is
  asserted on 3.14+.
* Every fenced Python block runs in its own subprocess and working directory,
  and a mutated assertion in one of them is asserted to fail.

Not settled here:

* `PyZipFile.writepy()` is priced O(e log e + s) time and O(e + s) space by
  reading Lib/zipfile/__init__.py: each directory is listed and sorted, and each
  module's `.pyc` is written by `write()`. Compilation by `py_compile` is left
  out of the bound, as the page says, and is not measured.
* `testzip()` is priced O(n + t) from source: one `open()` per entry plus
  its data. Only the data term's memory is measured.
* Only archives without an archive comment are measured. With a comment,
  opening and `is_zipfile()` search up to 64 KiB at the end of the file for
  the end record, a bounded read the page folds into O(1).
* Opening sorts the members by header offset to bound each one's data. The
  sort is linear on a central directory already in offset order, which is
  what `zipfile` and ordinary tools write; only such archives are measured.
* `ZipExtFile.read1()` and `peek()` take `read()`'s bound from
  Lib/zipfile/__init__.py: `peek()` calls `read()`, and `read1()` the same
  decompression step `read()` loops over. They are not measured separately.
* `ZipFile.__del__()` is priced as the `close()` it calls. When an
  unreferenced archive is collected is the interpreter's to decide; the tests
  drop the last reference and call `gc.collect()`. Freeing the archive is not
  priced. The cycle test pins the order CPython 3.11 to 3.15 finalizes a file
  created before its archive in; no version promises it, which is why the
  page says the file can be closed first.
* What the file object's own `flush()`, `close()` and `__repr__()` cost is
  its business; the page prices what `zipfile` does with the string.
* A `Path` built from a filename pickles from 3.12, and loading it reopens
  the archive, through state methods of an undocumented base class; the page
  does not price it.
* `Path` equality across subclasses, which compare unequal, and entry names
  starting with `/`, which `str()` gives without the archive's filename, are
  not varied.
* Encrypted members, ZIP64 archives, `ZIP_BZIP2`, `ZIP_LZMA` and
  `ZIP_ZSTANDARD` data, non-seekable output streams and long member names are
  not varied. Names, the archive's included, and directory depth are held short, as the page's cost
  model assumes.
* `zipfile.CompleteDirs`, `zipfile.LZMACompressor`,
  `zipfile.LZMADecompressor`, `zipfile.compressor_names` and `zipfile.main`
  are internals or the command line, outside the documented API, and are not
  priced; nor are the undocumented attributes `ZipFile.fp`,
  `ZipInfo.FileHeader`, `ZipInfo.orig_filename` and `ZipExtFile.raw`. The page audit lists `ZipInfo._for_archive` as documented
  but unresolved; the method exists on 3.14, and its row is tested above.
"""

from __future__ import annotations

import builtins
import gc
import io
import os
import pathlib
import random
import re
import stat
import subprocess
import sys
import textwrap
import time
import tracemalloc
import warnings
import zipfile
from collections.abc import Callable, Iterator
from typing import Any, Literal

import pytest

PAGE = pathlib.Path(__file__).parent.parent / "docs" / "stdlib" / "zipfile.md"
EXPECTED_BLOCKS = 11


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


class CountingBytesIO(io.BytesIO):
    """A BytesIO that counts the bytes read from it and written to it."""

    bytes_read = 0
    bytes_written = 0

    def read(self, size: int | None = -1) -> bytes:
        data = super().read(size)
        self.bytes_read += len(data)
        return data

    def write(self, data: Any) -> int:
        written = super().write(data)
        self.bytes_written += written
        return written


class CountingIterable:
    """An iterable over names that records how many were taken."""

    def __init__(self, names: list[str]) -> None:
        self._names = names
        self.taken = 0

    def __iter__(self) -> Iterator[str]:
        for name in self._names:
            self.taken += 1
            yield name


def archive_bytes(members: int, size: int = 10, compression: int = zipfile.ZIP_STORED) -> bytes:
    """An archive of `members` entries of `size` bytes each, spread over ten folders."""
    buffer = io.BytesIO()
    payload = b"x" * size
    with zipfile.ZipFile(buffer, "w", compression) as archive:
        for index in range(members):
            archive.writestr(f"d{index % 10}/f{index}.txt", payload)
    return buffer.getvalue()


def random_bytes(size: int) -> bytes:
    return random.Random(size).randbytes(size)


class TestOpeningReadsTheDirectory:
    """`ZipFile(file, 'r')` | O(n) | O(n), and no member data.

    Bytes read are counted, so "the directory" and "the data" separate by
    orders of magnitude with no tolerance.
    """

    @staticmethod
    def _bytes_read_opening(data: bytes, mode: Literal["r", "w", "a"] = "r") -> int:
        source = CountingBytesIO(data)
        zipfile.ZipFile(source, mode)
        return source.bytes_read

    def test_member_size_does_not_change_what_opening_reads(self) -> None:
        small = self._bytes_read_opening(archive_bytes(10, size=10))
        large = self._bytes_read_opening(archive_bytes(10, size=1_000_000))

        assert small == large, f"opening read {small} bytes for 10 B members, {large} for 1 MB"

    def test_opening_reads_the_directory_of_every_member(self) -> None:
        few = self._bytes_read_opening(archive_bytes(100))
        many = self._bytes_read_opening(archive_bytes(10_000))

        assert many > few * 50, f"100x the members read {few} then {many} bytes"

    def test_opening_holds_one_entry_per_member(self) -> None:
        few, many = archive_bytes(100), archive_bytes(10_000)

        few_peak = peak_bytes(lambda: zipfile.ZipFile(io.BytesIO(few)))
        many_peak = peak_bytes(lambda: zipfile.ZipFile(io.BytesIO(many)))

        assert many_peak > few_peak * 20, f"100x the members peaked {few_peak} then {many_peak}"
        assert len(zipfile.ZipFile(io.BytesIO(many)).infolist()) == 10_000

    def test_write_mode_reads_nothing_and_truncates(self, tmp_path: pathlib.Path) -> None:
        assert self._bytes_read_opening(archive_bytes(10_000), "w") == 0

        path = tmp_path / "existing.zip"
        path.write_bytes(archive_bytes(100))
        zipfile.ZipFile(path, "w").close()

        assert zipfile.ZipFile(path).namelist() == []

    def test_append_mode_reads_the_directory(self) -> None:
        few = self._bytes_read_opening(archive_bytes(100), "a")
        many = self._bytes_read_opening(archive_bytes(10_000), "a")

        assert many > few * 50, f"100x the members read {few} then {many} bytes in 'a'"


class TestClosingWritesTheDirectory:
    """`ZipFile.close()` | O(n) | O(1): the whole central directory after a change.

    Bytes written by `close()` alone are counted.
    """

    @staticmethod
    def _close_after_adding_one(existing: int) -> tuple[int, bytes, bytes]:
        before = archive_bytes(existing)
        target = CountingBytesIO(before)
        archive = zipfile.ZipFile(target, "a")
        archive.writestr("new.txt", b"new")
        target.bytes_written = 0
        archive.close()
        return target.bytes_written, before, target.getvalue()

    @pytest.mark.parametrize("few", [10, 100])
    def test_close_writes_every_members_entry(self, few: int) -> None:
        small, _, _ = self._close_after_adding_one(few)
        large, _, _ = self._close_after_adding_one(few * 100)

        assert large > small * 50, f"100x the members: close() wrote {small} then {large}"

    def test_appending_leaves_member_data_alone(self) -> None:
        _, before, after = self._close_after_adding_one(1_000)
        directory_start = before.index(b"PK\x01\x02")

        assert after[:directory_start] == before[:directory_start]
        assert zipfile.ZipFile(io.BytesIO(after)).namelist()[-1] == "new.txt"

    def test_an_unchanged_archive_writes_nothing(self) -> None:
        for mode in ("r", "a"):
            target = CountingBytesIO(archive_bytes(100))
            zipfile.ZipFile(target, mode).close()

            assert target.bytes_written == 0, f"close() in {mode!r} wrote {target.bytes_written}"

    def test_a_read_mode_comment_is_not_written(self) -> None:
        target = CountingBytesIO(archive_bytes(100))
        archive = zipfile.ZipFile(target)
        archive.comment = b"note"
        archive.close()

        assert target.bytes_written == 0
        assert zipfile.ZipFile(target).comment == b""

    def test_assigning_the_comment_rewrites_the_directory(self) -> None:
        target = CountingBytesIO(archive_bytes(100))
        archive = zipfile.ZipFile(target, "a")
        archive.comment = b"note"
        archive.close()

        assert target.bytes_written > 100 * 46
        assert zipfile.ZipFile(target).comment == b"note"


class FailingBytesIO(io.BytesIO):
    """A BytesIO whose writes raise once `broken` is set."""

    broken = False

    def write(self, data: Any) -> int:
        if self.broken:
            raise OSError("disk full")
        return super().write(data)


class DiscardingSink:
    """A write-only file object that keeps nothing it is given."""

    written = 0

    def write(self, data: bytes) -> int:
        self.written += len(data)
        return len(data)

    def flush(self) -> None:
        pass


@pytest.fixture
def reported(monkeypatch: pytest.MonkeyPatch) -> list[BaseException | None]:
    """What finalizers could not raise, recorded from `sys.unraisablehook`."""
    errors: list[BaseException | None] = []
    gc.collect()  # earlier tests' finalizers run before the hook is replaced
    monkeypatch.setattr(sys, "unraisablehook", lambda u: errors.append(u.exc_value))
    return errors


class TestContextManagerAndFinalizer:
    """`ZipFile.__enter__()` returns the archive; `__exit__()` and `__del__()`
    are `close()` | O(n) after a change, O(1) otherwise | O(1), and only the
    finalizer keeps an error from the caller."""

    @pytest.mark.parametrize("kind", [zipfile.ZipFile, zipfile.PyZipFile])
    def test_entering_returns_the_archive_and_does_no_io(self, kind: type[zipfile.ZipFile]) -> None:
        target = CountingBytesIO(archive_bytes(10))
        archive = kind(target, "a")
        archive.writestr("new.txt", b"new")
        before = (target.bytes_read, target.bytes_written)

        assert archive.__enter__() is archive
        assert (target.bytes_read, target.bytes_written) == before

    @staticmethod
    def _finish(archives: list[zipfile.ZipFile], ending: str) -> None:
        """Leave a `with` block on the one archive in the list, which stays
        alive there, or drop the list's reference to it, which is the last."""
        if ending == "with":
            with archives[0]:
                pass
        else:
            archives.clear()
            gc.collect()

    @pytest.mark.parametrize("ending", ["with", "del"])
    @pytest.mark.parametrize("kind", [zipfile.ZipFile, zipfile.PyZipFile])
    def test_the_directory_is_written_only_after_a_change(
        self, kind: type[zipfile.ZipFile], ending: str
    ) -> None:
        def written(existing: int, change: bool) -> int:
            target = CountingBytesIO(archive_bytes(existing))
            archives: list[zipfile.ZipFile] = [kind(target, "a")]
            if change:
                archives[0].writestr("new.txt", b"new")
            target.bytes_written = 0
            self._finish(archives, ending)
            total = target.bytes_written
            assert len(archives) == (1 if ending == "with" else 0)
            assert len(zipfile.ZipFile(target).infolist()) == existing + change
            return total

        few, many = written(100, True), written(10_000, True)

        assert many > few * 50, f"100x the members: {ending} wrote {few} then {many} bytes"
        assert written(100, False) == written(10_000, False) == 0

    @pytest.mark.parametrize("ending", ["with", "del"])
    def test_writing_the_directory_holds_one_entry(self, ending: str) -> None:
        def leave(archive: zipfile.ZipFile) -> None:
            archive.__exit__(None, None, None)

        def peak(members: int) -> int:
            sink: Any = DiscardingSink()
            archive = zipfile.ZipFile(sink, "w")
            for index in range(members):
                archive.writestr(f"f{index}", b"")
            before = sink.written
            result = peak_bytes(archive.__del__ if ending == "del" else lambda: leave(archive))
            assert sink.written - before > members * 46, "the directory was written"
            return result

        gc.collect()
        enabled = gc.isenabled()
        gc.disable()
        try:
            peak(10)  # warm the code paths first
            few, many = peak(100), peak(10_000)
        finally:
            if enabled:
                gc.enable()

        assert max(few, many) < 20_000, f"100x the members peaked at {few} then {many}"

    @pytest.mark.parametrize("ending", ["with", "del"])
    @pytest.mark.parametrize("mode", ["r", "w"])
    def test_only_a_file_opened_by_name_is_closed(
        self, ending: str, mode: Literal["r", "w"], tmp_path: pathlib.Path
    ) -> None:
        path = tmp_path / "a.zip"
        path.write_bytes(archive_bytes(3))
        passed = io.BytesIO(archive_bytes(3))
        gc.collect()  # earlier tests' unclosed files stay out of the record

        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            for source in (path, passed):
                archives = [zipfile.ZipFile(source, mode)]
                held: Any = archives[0].fp
                assert not held.closed
                self._finish(archives, ending)
                assert held.closed is (source is path)

        assert [w for w in caught if w.category is ResourceWarning] == []

    def test_a_block_that_raises_keeps_the_members_written(self) -> None:
        buffer = io.BytesIO()
        error = KeyError("raised in the block")

        with pytest.raises(KeyError) as caught, zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("first.txt", b"first")
            raise error

        assert caught.value is error
        assert zipfile.ZipFile(buffer).read("first.txt") == b"first"

    def test_an_error_from_close_replaces_the_one_from_the_block(self) -> None:
        error = KeyError("raised in the block")
        buffer = io.BytesIO()
        archive = zipfile.ZipFile(buffer, "w")
        stream = archive.open("member", "w")

        with pytest.raises(ValueError, match="open writing handle") as unclosed, archive:
            raise error
        assert unclosed.value.__context__ is error
        stream.close()
        archive.close()
        assert zipfile.ZipFile(buffer).namelist() == ["member"]

        failing = FailingBytesIO()
        with pytest.raises(OSError, match="disk full") as failed:
            with zipfile.ZipFile(failing, "w") as archive:
                archive.writestr("member", b"data")
                failing.broken = True
                raise error
        assert failed.value.__context__ is error

    def test_the_finalizer_does_not_raise(self, reported: list[BaseException | None]) -> None:
        failing = FailingBytesIO()
        archives = [zipfile.ZipFile(failing, "w")]
        archives[0].writestr("member", b"data")
        failing.broken = True
        self._finish(archives, "del")

        assert [str(error) for error in reported] == ["disk full"]
        with pytest.raises(zipfile.BadZipFile):
            zipfile.ZipFile(failing)

    @pytest.mark.parametrize(("passed", "in_a_cycle"), [(True, True), (True, False), (False, True)])
    def test_a_cycle_holding_the_file_too_can_lose_the_directory(
        self,
        passed: bool,
        in_a_cycle: bool,
        tmp_path: pathlib.Path,
        reported: list[BaseException | None],
    ) -> None:
        path = tmp_path / "a.zip"

        def write_and_drop() -> None:
            archive = zipfile.ZipFile(open(path, "wb") if passed else path, "w")  # noqa: SIM115
            archive.writestr("member", b"data")
            if in_a_cycle:
                cycle: list[object] = [archive]
                cycle.append(cycle)

        with warnings.catch_warnings():
            warnings.simplefilter("ignore", ResourceWarning)
            enabled = gc.isenabled()
            gc.disable()  # an early collection would change the order files are finalized in
            try:
                write_and_drop()
                gc.collect()
            finally:
                if enabled:
                    gc.enable()

        if passed and in_a_cycle:
            assert [type(error) for error in reported] == [ValueError]
            assert str(reported[0]) == "seek of closed file"
            assert not zipfile.is_zipfile(path)
        else:
            assert reported == []
            with zipfile.ZipFile(path) as archive:
                assert archive.namelist() == ["member"]
                assert archive.read("member") == b"data"


class TestReprs:
    """`ZipFile.__repr__()` | O(u): it holds the passed file object's `repr()`.
    `ZipInfo.__repr__()` and `ZipExtFile.__repr__()` | O(1)."""

    def test_an_archive_includes_the_repr_of_a_passed_file(self, tmp_path: pathlib.Path) -> None:
        class Verbose(io.BytesIO):
            calls = 0

            def __repr__(self) -> str:
                self.calls += 1
                return "r" * 1_000_000

        source = Verbose(archive_bytes(2))
        archive = zipfile.ZipFile(source)

        assert "r" * 1_000_000 in repr(archive)
        assert source.calls == 1
        archive.close()
        assert repr(archive) == "<zipfile.ZipFile [closed]>"
        assert source.calls == 1

        path = tmp_path / "a.zip"
        path.write_bytes(archive_bytes(2))
        with zipfile.ZipFile(path) as named:
            assert f"filename={str(path)!r} mode='r'" in repr(named)
            assert len(repr(named)) < 200 + len(str(path))

    def test_a_zipinfo_shows_what_applies(self) -> None:
        archive = zipfile.ZipFile(io.BytesIO(), "w")
        archive.writestr("plain", b"x" * 99)
        archive.writestr("packed", b"x" * 99, zipfile.ZIP_DEFLATED)
        archive.mkdir("folder")
        plain, packed, folder = map(repr, archive.infolist())

        assert plain == "<ZipInfo filename='plain' filemode='?rw-------' file_size=99>"
        assert "compress_type=deflate" in packed and "compress_size=" in packed
        assert "filename='folder/' filemode='drwxrwxrwx'" in folder
        assert "size" not in folder

    def test_a_stream_shows_its_member(self) -> None:
        with zipfile.ZipFile(io.BytesIO(archive_bytes(1))).open("d0/f0.txt") as stream:
            assert "name='d0/f0.txt'" in repr(stream)

        assert repr(stream) == "<zipfile.ZipExtFile [closed]>"

    def test_io_supplies_a_streams_iteration_and_with(self) -> None:
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("lines", b"one\ntwo\n")
        stream = zipfile.ZipFile(buffer).open("lines")

        for name in ("__iter__", "__next__", "__enter__", "__exit__"):
            assert getattr(zipfile.ZipExtFile, name) is getattr(io.IOBase, name)
        with stream as entered:
            assert entered is stream and iter(stream) is stream
            assert list(stream) == [b"one\n", b"two\n"]
        assert stream.closed


class TestListingAndLookup:
    """`namelist()` O(n), `infolist()` O(1), `getinfo()` O(1)."""

    def test_infolist_is_the_archives_own_list(self) -> None:
        archive = zipfile.ZipFile(io.BytesIO(archive_bytes(100)))
        first = archive.infolist()

        assert archive.namelist() is not archive.namelist(), "namelist() is a new list"
        assert archive.infolist() is first
        assert peak_bytes(archive.infolist) < 1_000

    def test_getinfo_raises_key_error_for_a_missing_name(self) -> None:
        archive = zipfile.ZipFile(io.BytesIO(archive_bytes(10)))

        assert archive.getinfo("d3/f3.txt").filename == "d3/f3.txt"
        with pytest.raises(KeyError, match="missing"):
            archive.getinfo("missing")

    @pytest.mark.timing
    def test_getinfo_does_not_grow_with_the_archive_and_namelist_does(self) -> None:
        few = zipfile.ZipFile(io.BytesIO(archive_bytes(100)))
        many = zipfile.ZipFile(io.BytesIO(archive_bytes(100_000)))

        lookup_few = best_ns(lambda: few.getinfo("d5/f55.txt"), inner=1_000)
        lookup_many = best_ns(lambda: many.getinfo("d5/f55.txt"), inner=1_000)
        list_few = best_ns(few.namelist, inner=100)
        list_many = best_ns(many.namelist, inner=3)

        assert lookup_many < lookup_few * 3, (
            f"getinfo cost {lookup_few:.0f}ns then {lookup_many:.0f}ns for 1,000x the members"
        )
        assert list_many > list_few * 100, (
            f"namelist cost {list_few:.0f}ns then {list_many:.0f}ns for 1,000x the members"
        )


class TestReadingMembers:
    """`open()` O(1), `read()` O(m) memory, a chunked stream O(k) memory."""

    SIZE = 4_000_000

    def _archive(self, compression: int) -> tuple[CountingBytesIO, bytes]:
        payload = random_bytes(self.SIZE)
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", compression) as archive:
            archive.writestr("member", payload)
        return CountingBytesIO(buffer.getvalue()), payload

    def test_open_reads_only_the_local_header(self) -> None:
        source, _ = self._archive(zipfile.ZIP_DEFLATED)
        archive = zipfile.ZipFile(source)
        source.bytes_read = 0

        with archive.open("member"):
            opened = source.bytes_read

        assert opened < 1_000, f"open() read {opened} bytes of a {self.SIZE}-byte member"

    @pytest.mark.parametrize("compression", [zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED])
    def test_read_holds_the_member_and_a_stream_holds_a_chunk(self, compression: int) -> None:
        source, payload = self._archive(compression)
        archive = zipfile.ZipFile(source)

        def stream() -> None:
            with archive.open("member") as handle:
                while handle.read(4096):
                    pass

        whole = peak_bytes(lambda: archive.read("member"))
        chunked = peak_bytes(stream)

        assert whole > self.SIZE, f"read() peaked at {whole} for a {self.SIZE}-byte member"
        assert chunked < 256_000, f"a 4,096-byte chunk loop peaked at {chunked}"
        assert archive.read("member") == payload

    @pytest.mark.timing
    @pytest.mark.parametrize("compression", [zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED])
    def test_readline_is_linear_in_the_line(self, compression: int) -> None:
        def cost(length: int) -> float:
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, "w", compression) as archive:
                archive.writestr("line", b"a" * length + b"\n")
            archive = zipfile.ZipFile(buffer)

            def one_line() -> None:
                with archive.open("line") as handle:
                    assert len(handle.readline()) == length + 1

            return best_ns(one_line)

        short, long = cost(10_000), cost(1_000_000)

        assert long < short * 400, (
            f"100x the line cost {short:.0f}ns then {long:.0f}ns; linear is ~100x"
        )


class TestSeeking:
    """`ZipExtFile.seek()` | O(1) stored (3.12+), O(d) compressed.

    Bytes read from the archive during each seek are counted.
    """

    SIZE = 4_000_000

    def _seek_reads(self, compression: int) -> tuple[int, int]:
        payload = random_bytes(self.SIZE)
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", compression) as archive:
            archive.writestr("member", payload)
        source = CountingBytesIO(buffer.getvalue())
        with zipfile.ZipFile(source).open("member") as handle:
            handle.read(10)
            source.bytes_read = 0
            handle.seek(3_000_000)
            forward = source.bytes_read
            source.bytes_read = 0
            handle.seek(1_000_000)
            backward = source.bytes_read
            assert handle.read(4) == payload[1_000_000:1_000_004]
        return forward, backward

    @pytest.mark.skipif(sys.version_info < (3, 12), reason="fast stored seek is 3.12+")
    def test_a_stored_member_seeks_without_reading(self) -> None:
        assert self._seek_reads(zipfile.ZIP_STORED) == (0, 0)

    @pytest.mark.skipif(sys.version_info >= (3, 12), reason="3.12+ seeks stored members")
    def test_a_stored_member_reads_through_before_3_12(self) -> None:
        forward, backward = self._seek_reads(zipfile.ZIP_STORED)

        assert forward >= 2_990_000
        assert backward >= 1_000_000

    def test_a_compressed_member_decompresses_what_it_skips(self) -> None:
        forward, backward = self._seek_reads(zipfile.ZIP_DEFLATED)

        assert forward >= 3_000_000, f"a 3 MB forward seek read {forward} bytes"
        assert backward >= 1_000_000, f"a backward seek to 1 MB read {backward} bytes"

    def test_a_backward_seek_inside_the_buffer_reads_nothing(self) -> None:
        payload = random_bytes(100_000)
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("member", payload)
        source = CountingBytesIO(buffer.getvalue())
        with zipfile.ZipFile(source).open("member") as handle:
            handle.read(10)
            source.bytes_read = 0
            handle.seek(5)

            assert source.bytes_read == 0
            assert handle.read(5) == payload[5:10]


class TestWriting:
    """`write()` streams, `writestr()` holds the data, `open(name, 'w')` streams."""

    SIZE = 20_000_000

    @pytest.mark.parametrize("compression", [zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED])
    def test_write_streams_a_file_from_disk(self, tmp_path: pathlib.Path, compression: int) -> None:
        source = tmp_path / "source.bin"
        source.write_bytes(random_bytes(self.SIZE))

        with zipfile.ZipFile(tmp_path / "out.zip", "w", compression) as archive:
            peak = peak_bytes(lambda: archive.write(source, "member"))

        assert peak < 1_000_000, f"write() of a {self.SIZE}-byte file peaked at {peak}"
        assert zipfile.ZipFile(tmp_path / "out.zip").getinfo("member").file_size == self.SIZE

    @pytest.mark.parametrize("compression", [zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED])
    def test_a_write_stream_holds_one_piece(self, tmp_path: pathlib.Path, compression: int) -> None:
        payload = random_bytes(self.SIZE)
        pieces = [payload[start : start + 65_536] for start in range(0, self.SIZE, 65_536)]

        with zipfile.ZipFile(tmp_path / "out.zip", "w", compression) as archive:

            def stream() -> None:
                with archive.open("member", "w") as handle:
                    for piece in pieces:
                        handle.write(piece)

            peak = peak_bytes(stream)

        assert peak < 1_000_000, f"streaming {self.SIZE} bytes peaked at {peak}"

    def test_a_str_is_encoded_to_a_copy(self, tmp_path: pathlib.Path) -> None:
        text = "x" * 4_000_000
        data = text.encode()

        with zipfile.ZipFile(tmp_path / "out.zip", "w") as archive:
            text_peak = peak_bytes(lambda: archive.writestr("text", text))
            bytes_peak = peak_bytes(lambda: archive.writestr("bytes", data))

        assert text_peak > 4_000_000, f"writestr(str) peaked at {text_peak}"
        assert bytes_peak < 64_000, f"writestr(bytes), stored, peaked at {bytes_peak}"

    def test_a_write_stream_joins_the_directory_when_closed(self) -> None:
        archive = zipfile.ZipFile(io.BytesIO(), "w")
        handle = archive.open("member", "w")
        handle.write(b"data")

        assert archive.namelist() == []
        handle.close()
        assert archive.namelist() == ["member"]

    def test_mkdir_adds_an_empty_directory_entry(self) -> None:
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.mkdir("folder")

        info = zipfile.ZipFile(buffer).getinfo("folder/")
        assert info.is_dir() and info.file_size == 0

    def test_a_duplicate_name_is_a_second_entry(self) -> None:
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("name", b"first")
            with pytest.warns(UserWarning, match="Duplicate name"):
                archive.writestr("name", b"second")

        archive = zipfile.ZipFile(buffer)
        assert archive.namelist() == ["name", "name"]
        assert archive.read("name") == b"second"


class TestExtractingAndTesting:
    """`extract()` O(m) time, O(1) memory; `extractall()` O(n) memory; `testzip()`."""

    SIZE = 20_000_000

    def _big_archive(self, tmp_path: pathlib.Path) -> zipfile.ZipFile:
        path = tmp_path / "big.zip"
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("member", random_bytes(self.SIZE))
        return zipfile.ZipFile(path)

    def test_extract_and_testzip_stream(self, tmp_path: pathlib.Path) -> None:
        archive = self._big_archive(tmp_path)
        out = tmp_path / "out"

        extract_peak = peak_bytes(lambda: archive.extract("member", out))
        test_peak = peak_bytes(archive.testzip)

        assert extract_peak < 4_000_000, f"extract() peaked at {extract_peak}"
        assert test_peak < 4_000_000, f"testzip() peaked at {test_peak}"
        assert (out / "member").stat().st_size == self.SIZE

    def test_extractall_takes_one_namelist_and_makes_directories(
        self, tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        archive = zipfile.ZipFile(io.BytesIO(archive_bytes(50)))
        calls: list[int] = []
        original = zipfile.ZipFile.namelist

        def counting(self: zipfile.ZipFile) -> list[str]:
            calls.append(1)
            return original(self)

        monkeypatch.setattr(zipfile.ZipFile, "namelist", counting)
        archive.extractall(tmp_path)

        assert calls == [1]
        assert len(list(tmp_path.rglob("*.txt"))) == 50
        assert (tmp_path / "d3" / "f13.txt").read_bytes() == b"x" * 10

    @staticmethod
    def _corrupt(data: bytearray, info: zipfile.ZipInfo) -> None:
        """Flip the first data byte of a stored member."""
        data[info.header_offset + 30 + len(info.filename)] ^= 0xFF

    def test_testzip_names_the_first_bad_member(self) -> None:
        data = bytearray(archive_bytes(3, size=100))
        assert zipfile.ZipFile(io.BytesIO(bytes(data))).testzip() is None

        infos = zipfile.ZipFile(io.BytesIO(bytes(data))).infolist()
        self._corrupt(data, infos[2])
        self._corrupt(data, infos[1])

        assert zipfile.ZipFile(io.BytesIO(bytes(data))).testzip() == "d1/f1.txt"
        with pytest.raises(zipfile.BadZipFile, match="CRC"):
            zipfile.ZipFile(io.BytesIO(bytes(data))).read("d2/f2.txt")

    def test_testzip_checks_only_the_last_duplicate(self) -> None:
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive, warnings.catch_warnings():
            warnings.simplefilter("ignore")
            archive.writestr("name", b"a" * 100)
            archive.writestr("name", b"b" * 100)
        data = bytearray(buffer.getvalue())

        first, last = zipfile.ZipFile(io.BytesIO(bytes(data))).infolist()
        self._corrupt(data, first)
        assert zipfile.ZipFile(io.BytesIO(bytes(data))).testzip() is None

        self._corrupt(data, last)
        assert zipfile.ZipFile(io.BytesIO(bytes(data))).testzip() == "name"


class TestIsZipfileReadsTheEnd:
    """`zipfile.is_zipfile(filename)` | O(1) | O(1): the end record, not the members."""

    @staticmethod
    def _read_by_check(data: bytes) -> tuple[bool, int]:
        source = CountingBytesIO(data)
        source.seek(5)
        result = zipfile.is_zipfile(source)
        if sys.version_info >= (3, 14):
            assert source.tell() == 5, "is_zipfile moved the file position"
        return result, source.bytes_read

    def test_the_bytes_read_do_not_depend_on_the_archive(self) -> None:
        few = self._read_by_check(archive_bytes(10))
        many = self._read_by_check(archive_bytes(10_000))
        large = self._read_by_check(archive_bytes(10, size=1_000_000))

        assert few == many == large, f"read {few}, {many} and {large}"
        assert few[0] is True and few[1] < 1_000

    def test_other_data_is_not_a_zip_file(self) -> None:
        assert self._read_by_check(b"not an archive" * 100)[0] is False


class TestZipInfo:
    """`ZipInfo` construction, `from_file()`, `is_dir()` and parsed fields: O(1)."""

    def test_from_file_does_not_open_the_file(
        self, tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        path = tmp_path / "file.bin"
        path.write_bytes(b"x" * 1_000)

        def refuse(*args: Any, **kwargs: Any) -> Any:
            raise AssertionError("from_file opened the file")

        monkeypatch.setattr(builtins, "open", refuse)
        monkeypatch.setattr(io, "open", refuse)
        info = zipfile.ZipInfo.from_file(path, "file.bin")

        assert info.file_size == 1_000
        assert not info.is_dir()
        assert zipfile.ZipInfo("folder/").is_dir()

    def test_fields_come_from_the_directory(self) -> None:
        info = zipfile.ZipInfo("member.txt", date_time=(2020, 5, 17, 12, 30, 10))
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr(info, b"hello" * 100, compress_type=zipfile.ZIP_DEFLATED)

        parsed = zipfile.ZipFile(buffer).getinfo("member.txt")
        assert parsed.date_time == (2020, 5, 17, 12, 30, 10)
        assert parsed.file_size == 500
        assert parsed.compress_type == zipfile.ZIP_DEFLATED
        assert parsed.compress_size < parsed.file_size
        assert parsed.header_offset == 0

    @pytest.mark.skipif(sys.version_info < (3, 13), reason="compress_level is 3.13+")
    def test_compress_level_is_the_level_written_with(self) -> None:
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
            archive.writestr("member", b"x" * 100)
            written: Any = archive.infolist()[0]

        assert written.compress_level == 9

    @pytest.mark.skipif(sys.version_info < (3, 14), reason="_for_archive is 3.14+")
    def test_for_archive_takes_the_archives_compression(self) -> None:
        archive = zipfile.ZipFile(io.BytesIO(), "w", zipfile.ZIP_DEFLATED, compresslevel=3)
        info: Any = zipfile.ZipInfo("name")

        assert info._for_archive(archive) is info
        assert info.compress_type == zipfile.ZIP_DEFLATED
        assert info.compress_level == 3


class TestPathIndexesOnce:
    """`zipfile.Path` lookups | O(n) first, then O(1); `iterdir()` and `glob()` O(n).

    The helper that lists implied directories is counted, and a counting
    iterable stands in for the name list the scans walk.
    """

    @staticmethod
    def _archive(mode: Literal["r", "a"] = "r") -> zipfile.ZipFile:
        buffer = io.BytesIO(archive_bytes(200))
        return zipfile.ZipFile(buffer, mode)

    @staticmethod
    def _count_index_builds(monkeypatch: pytest.MonkeyPatch) -> list[int]:
        path_module: Any = sys.modules[zipfile.Path.__module__]
        builds: list[int] = []
        original = path_module.CompleteDirs._implied_dirs

        def counting(names: Any) -> Any:
            builds.append(1)
            return original(names)

        monkeypatch.setattr(path_module.CompleteDirs, "_implied_dirs", staticmethod(counting))
        return builds

    def test_a_read_mode_archive_is_indexed_once(self, monkeypatch: pytest.MonkeyPatch) -> None:
        builds = self._count_index_builds(monkeypatch)
        root = zipfile.Path(self._archive())

        assert builds == []
        for index in range(50):
            assert (root / f"d{index % 10}" / f"f{index}.txt").is_file()
            assert (root / f"d{index % 10}").exists()

        assert len(builds) == 1, f"{len(builds)} index builds over 150 lookups"

    def test_a_writable_archive_is_indexed_on_every_call(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        builds = self._count_index_builds(monkeypatch)
        root = zipfile.Path(self._archive("a"))

        for index in range(10):
            assert (root / f"d{index}").exists()

        assert len(builds) >= 20, f"{len(builds)} index builds over 10 joins and 10 checks"

    def test_joining_with_a_slash_builds_the_index_as_joinpath_does(self) -> None:
        def peak_of_a_join(root: Any) -> int:
            return peak_bytes(lambda: root / "d3")

        assert zipfile.Path.__truediv__ is zipfile.Path.joinpath
        data = io.BytesIO(archive_bytes(10_000))
        read = zipfile.Path(zipfile.ZipFile(data))
        first, later = peak_of_a_join(read), peak_of_a_join(read)
        writable = zipfile.Path(zipfile.ZipFile(data, "a"))
        writable_peaks = [peak_of_a_join(writable) for _ in range(2)]

        assert first > 500_000 and later < 10_000, f"read mode peaked {first} then {later}"
        assert min(writable_peaks) > 500_000, f"mode 'a' peaked {writable_peaks}"

    def test_text_equality_and_hash_do_not_consult_the_index(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: pathlib.Path
    ) -> None:
        path = tmp_path / "a.zip"
        path.write_bytes(archive_bytes(20))
        with zipfile.ZipFile(path, "a") as archive:
            member = zipfile.Path(archive, "d2/f12.txt")
            builds = self._count_index_builds(monkeypatch)

            assert str(member) == f"{path}/d2/f12.txt"
            assert repr(member) == f"Path({str(path)!r}, 'd2/f12.txt')"
            assert member == member  # noqa: PLR0124
            hash(member)
            assert builds == []

    def test_equality_is_by_archive_and_name_from_3_12(self, tmp_path: pathlib.Path) -> None:
        path = tmp_path / "a.zip"
        path.write_bytes(archive_bytes(20))
        by_value = sys.version_info >= (3, 12)
        root = zipfile.Path(path)
        one, two, other = root / "d1", root / "d1", root / "d2"

        assert one is not two
        assert (one == two) is by_value
        assert hash(one) == (hash((one.root, one.at)) if by_value else object.__hash__(one))
        assert len({one, two}) == (1 if by_value else 2)
        assert one != other
        assert zipfile.Path(path) != zipfile.Path(path)

    def test_an_archive_without_a_filename_has_a_repr_and_a_late_str(self) -> None:
        archive = zipfile.ZipFile(io.BytesIO(archive_bytes(20)))
        member = zipfile.Path(archive, "d2/f12.txt")

        assert repr(member) == "Path(None, 'd2/f12.txt')"
        if (3, 14, 10) <= sys.version_info < (3, 15) or sys.version_info >= (3, 15, 2):
            assert str(member) == ":zipfile:/d2/f12.txt"
        else:
            with pytest.raises(TypeError):
                str(member)

    def test_iterdir_reuses_the_read_mode_name_list(self, monkeypatch: pytest.MonkeyPatch) -> None:
        builds = self._count_index_builds(monkeypatch)
        folder = zipfile.Path(self._archive()) / "d3"
        builds.clear()

        for _ in range(5):
            assert len(list(folder.iterdir())) == 20

        assert builds == [], f"{len(builds)} name-list builds over 5 iterdir() calls"

    def test_iterdir_rebuilds_the_name_list_when_writable(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        builds = self._count_index_builds(monkeypatch)
        folder = zipfile.Path(self._archive("a")) / "d3"
        builds.clear()

        for _ in range(5):
            assert len(list(folder.iterdir())) == 20

        assert len(builds) == 5, f"{len(builds)} name-list builds over 5 iterdir() calls"

    def test_iterdir_takes_every_name_for_a_small_directory(self) -> None:
        archive = zipfile.ZipFile(io.BytesIO(archive_bytes(200)))
        folder = zipfile.Path(archive) / "d3"
        names = CountingIterable(list(archive.namelist()))
        wrapped: Any = folder.root
        wrapped.namelist = lambda: names

        children = list(folder.iterdir())

        assert len(children) == 20
        assert names.taken == len(names._names) > 200

    @pytest.mark.skipif(sys.version_info < (3, 12), reason="Path.glob is 3.12+")
    def test_glob_takes_every_name(self) -> None:
        archive = zipfile.ZipFile(io.BytesIO(archive_bytes(200)))
        root: Any = zipfile.Path(archive)
        names = CountingIterable(list(archive.namelist()))
        root.root.namelist = lambda: names

        matches = root.glob("d3/f3.txt")

        assert names.taken == 0, "glob() is lazy"
        assert [match.at for match in matches] == ["d3/f3.txt"]
        assert names.taken == len(names._names)

    def test_is_dir_follows_the_trailing_slash(self) -> None:
        archive = zipfile.ZipFile(io.BytesIO(archive_bytes(20)))
        root = zipfile.Path(archive)

        assert (root / "d1").at == "d1/"
        assert (root / "d1").is_dir()
        assert (root / "absent").at == "absent"
        assert not (root / "absent").is_dir()
        absent_folder = zipfile.Path(archive, "absent/")
        assert absent_folder.is_dir() and not absent_folder.exists()

    def test_a_read_mode_zipfile_starts_caching(self) -> None:
        archive = zipfile.ZipFile(io.BytesIO(archive_bytes(20)))
        assert archive.namelist() is not archive.namelist()

        zipfile.Path(archive)

        assert isinstance(archive, zipfile.ZipFile) and type(archive) is not zipfile.ZipFile
        assert archive.namelist() is archive.namelist()
        assert "d1/" in archive.namelist()

    def test_a_filename_is_opened(self, tmp_path: pathlib.Path) -> None:
        path = tmp_path / "a.zip"
        path.write_bytes(archive_bytes(20))
        root = zipfile.Path(path)

        assert isinstance(root.root, zipfile.ZipFile)
        assert (root / "d2" / "f12.txt").read_bytes() == b"x" * 10
        assert (root / "d2" / "f12.txt").read_text(encoding="utf-8") == "x" * 10
        assert root.joinpath("d2").name == "d2"
        parent: Any = (root / "d2" / "f12.txt").parent
        assert parent.at == "d2/"

    def test_name_parts(self) -> None:
        member: Any = zipfile.Path(zipfile.ZipFile(io.BytesIO(archive_bytes(20))), "d2/f12.txt")

        assert (member.stem, member.suffix, member.suffixes) == ("f12", ".txt", [".txt"])

    @pytest.mark.skipif(sys.version_info < (3, 12), reason="match, relative_to, is_symlink 3.12+")
    def test_string_only_operations(self, tmp_path: pathlib.Path) -> None:
        path = tmp_path / "a.zip"
        path.write_bytes(archive_bytes(20))
        root: Any = zipfile.Path(path)
        member = root / "d2" / "f12.txt"

        assert member.match("*.txt")
        assert member.relative_to(root / "d2") == "f12.txt"
        assert member.is_symlink() is False

    @pytest.mark.skipif(sys.version_info < (3, 12), reason="is_symlink is 3.12+")
    def test_is_symlink_reads_the_mode_bits_from_3_13(self) -> None:
        link = zipfile.ZipInfo("link")
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr(link, b"target")
        member: Any = zipfile.Path(zipfile.ZipFile(buffer), "link")

        assert member.is_symlink() is (sys.version_info >= (3, 13))


class TestPyZipFile:
    """`PyZipFile.writepy()` adds a compiled module per source, recursively."""

    def test_a_package_is_added_recursively(self, tmp_path: pathlib.Path) -> None:
        package = tmp_path / "pkg"
        (package / "sub").mkdir(parents=True)
        for relative in ("__init__.py", "mod.py", "sub/__init__.py", "sub/leaf.py"):
            (package / relative).write_text("VALUE = 1\n", encoding="utf-8")

        buffer = io.BytesIO()
        with zipfile.PyZipFile(buffer, "w") as archive:
            archive.writepy(str(package))

        names = sorted(zipfile.ZipFile(buffer).namelist())
        assert names == [
            "pkg/__init__.pyc",
            "pkg/mod.pyc",
            "pkg/sub/__init__.pyc",
            "pkg/sub/leaf.pyc",
        ]


class TestConstantsAndExceptions:
    """Compression constants, the `BadZipFile` aliases and `LargeZipFile`."""

    def test_the_aliases_are_one_class(self) -> None:
        legacy: Any = zipfile

        assert zipfile.error is zipfile.BadZipFile
        assert legacy.BadZipfile is zipfile.BadZipFile

    def test_stored_is_the_default(self) -> None:
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("member", b"x" * 1_000)

        assert archive.compression == zipfile.ZIP_STORED
        assert zipfile.ZipFile(buffer).getinfo("member").compress_type == zipfile.ZIP_STORED

    def test_the_methods_are_distinct(self) -> None:
        methods = {
            zipfile.ZIP_STORED,
            zipfile.ZIP_DEFLATED,
            zipfile.ZIP_BZIP2,
            zipfile.ZIP_LZMA,
        }
        assert len(methods) == 4

    @pytest.mark.skipif(sys.version_info < (3, 14), reason="ZIP_ZSTANDARD is 3.14+")
    def test_zstandard_is_a_method(self) -> None:
        module: Any = zipfile

        assert module.ZIP_ZSTANDARD == 93

    def test_large_zip_file_without_zip64(self) -> None:
        archive = zipfile.ZipFile(io.BytesIO(), "w", allowZip64=False)
        info = zipfile.ZipInfo("huge")
        info.file_size = zipfile.ZIP64_LIMIT + 1

        with pytest.raises(zipfile.LargeZipFile):
            archive.open(info, "w")

    def test_other_data_is_a_bad_zip_file(self) -> None:
        with pytest.raises(zipfile.BadZipFile):
            zipfile.ZipFile(io.BytesIO(b"not an archive" * 100))

    def test_printdir_writes_a_line_per_member(self) -> None:
        archive = zipfile.ZipFile(io.BytesIO(archive_bytes(25)))
        out = io.StringIO()
        archive.printdir(out)

        assert len(out.getvalue().splitlines()) == 26

    def test_setpassword_sets_the_default(self) -> None:
        archive = zipfile.ZipFile(io.BytesIO(archive_bytes(1)))
        archive.setpassword(b"secret")

        assert archive.pwd == b"secret"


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
    """Each block runs in its own subprocess and working directory, and asserts
    its own result; the blocks that touch disk do so under a temporary
    directory they create."""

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
            assert os.listdir(workdir) == ["block.py"], f"{PAGE.name}:{line} left files behind"

        assert ran == EXPECTED_BLOCKS
        assert not failures, "\n\n".join(failures)

    def test_the_runner_notices_a_broken_assertion(self, tmp_path: pathlib.Path) -> None:
        line, source = next((n, s) for n, s in _blocks() if "payload[10:13]" in s)
        mutated = source.replace("payload[10:13]", "payload[11:14]", 1)

        assert mutated != source, f"the mutation matched nothing in {PAGE.name}:{line}"
        assert _run_block(mutated, tmp_path).returncode != 0
