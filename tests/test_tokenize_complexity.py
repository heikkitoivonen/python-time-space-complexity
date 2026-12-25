"""Tests for docs/stdlib/tokenize.md.

The page prices tokenizing as linear in the source with memory bounded by one
line, encoding detection as the first two lines, and `untokenize()` as the
tokens plus the text they write back. Nearly every row is settled by
observation: a counting `readline`, an identity check on the shared line
string, a `tracemalloc` peak that ignores the line count, the bytes handed to
`detect_encoding()`, the length of the text `untokenize()` produces.

Measurement scope:

* Laziness is a counting `readline`. Creating the generator calls it zero
  times; the first token of line 1 costs one call and the first token of line
  2 a second, with no read-ahead. `tokenize()` on bytes calls it once for the
  `ENCODING` token and not again before the second token. Stopping after the
  first token of a 10,000-line source leaves 9,999 lines unread.
* Space is a `tracemalloc` peak over the generator drained without keeping
  its tokens. 32x the lines, at a fixed line length, leaves the peak within
  1.5x; 32x the longest line, at a fixed line count, raises it by more than
  4x and less than 64x; a triple-quoted string spanning 32x the lines does
  the same. Sizes are 1,000 and 32,000 lines or characters; the upper bound
  excludes growth that is quadratic in the line. Token width within a line, non-ASCII
  content and indentation depth are not varied.
* Time is two timing tests on ASCII sources. 8x the tokens across 8x the
  lines costs between 4x and 16x; the same token count on one line and on
  many lines costs within 2x of each other. Non-ASCII columns, which the C
  tokenizer converts from byte offsets, are not varied.
* The shared `line` string is an identity check over every token on one
  line, and the ENDMARKER's empty line is asserted separately. A triple-quoted
  string that spans two lines carries both in a `line` of its own. Over 3,201
  such strings, each starting on the line the last one ended on, the distinct
  `line` strings hold more than n characters and at most 3n.
* `repr()` of a `TokenInfo` is asserted literally, `line` included. For a
  one-character token its length is the line's plus a fixed 71 characters at 1,000 and at
  100,000 characters, and its traced peak grows between 20x and 200x; the
  same holds with the long text in `string`. 10x the names on a single line
  makes the reprs of all its tokens 80x to 120x as long, which is the O(t·L).
  A timing test takes the line from 100,000 to 1,600,000 ASCII characters and
  asserts between 4x and 64x, against 256x for quadratic. Lines that need
  escaping are not varied.
* Token equality is asserted against a plain tuple and by changing each of
  the five fields in turn. Two equal tokens with separate ten-million-character
  lines cost more than 20x two with ten-thousand-character ones, in a timing
  test, and comparing two with one-million-character lines traces under 1 KB.
* `copy.copy()` and `__getnewargs__()` are identity checks on every field;
  `_replace()` and, from 3.13, `copy.replace()` are identity checks on the
  four fields left alone when `string` changes and when `line` does. A pickle
  of the 1,000 tokens on one line and the ENDMARKER holds the line's text once
  at every protocol, and the 1,000 share it again once loaded; pickled one at a
  time, each of them holds the text.
* `detect_encoding()` is the counting `readline` again, over ten shapes of
  header ahead of a 1.2 MB body: the calls made, the bytes handed out and the
  lines returned. A byte-order mark ahead of a blank line reads the second
  line like any other blank first line. A one-megabyte first line without a cookie is handed out
  whole, which is the O(h) rather than O(1). The three `SyntaxError` paths
  are asserted on their messages.
* `open()` is a patched `_builtin_open` returning a buffered reader that
  records each line read: one line of eighteen bytes from a file of half a
  million lines, and the stream positioned at byte 0 afterwards.
* `untokenize()` is settled by length. A token placed at column 100,000
  produces 100,000 characters of output from a four-token stream, two tokens
  placed at columns 100,000 and 100,001 produce no space between them, and
  the first stream as two-tuples produces five characters. Round-tripping is asserted equal to the
  source on a nested, commented input; the compat spacing is asserted
  literally. The claim stops at a line: a backslash continuation comes back
  with the space before it from 3.12 and without it up to 3.11, which is
  asserted on both sides. The `t` term is two timing tests: 4x the tokens at a fixed
  token width, which scales c with t, costs between 2.5x and 8x; 3x the
  tokens at a fixed 200,000-character output costs more than 2x.
* `TokenError` is asserted on both sides of the 3.12 boundary: an
  unterminated single-quoted string and a NUL byte yield `ERRORTOKEN` up to
  3.11 and raise from 3.12, while an EOF inside brackets or after a
  backslash continuation raises everywhere.
  The tokens of the line before the fault are asserted yielded on every
  version. Within the faulty line the C tokenizer differs by fault: the
  unterminated string is preceded by its line's earlier tokens, the NUL byte
  rejects its whole line, and the page claims only the earlier lines.
* The f-string boundary is a token count for one f-string: one token up to
  3.11 and seven from 3.12. The t-string is the same count on 3.14 only.
* An inconsistent dedent is asserted to raise `IndentationError` on every
  version, after the tokens before it.
* The command line runs `python -m tokenize` as a subprocess on a source
  whose second line opens a triple-quoted string it never closes: with a file
  argument stdout is empty and stderr carries the error; with the same bytes
  on stdin the six tokens ahead of the fault are printed. `-e` is asserted
  on the exact names it prints.

Not settled here:

* `tok_name` and `exact_type` are dict lookups by construction; the test
  asserts only what they return.
* `TokenInfo` gets a directive of its own in the official documentation from
  3.14, so the page-scoped audit checks its members, `__repr__`,
  `__getnewargs__` and `__replace__` included, on 3.14 and later only. The
  class and the first two methods are on every supported version, and
  `__replace__` from 3.13.
* The C tokenizer's per-token column conversion for non-ASCII lines is read
  from `Python/Python-tokenize.c`, which caches the byte-to-character offset
  of the current line, and is not timed.

Intentionally undocumented: `Untokenizer`, `StopTokenizing` (up to 3.12),
`main` (up to 3.13), `single_quoted`, `triple_quoted` and the pattern helpers `group`,
`any`, `maybe`, `cookie_re`, `blank_re` and `endpats` are module-level
implementation details outside `__all__` and the official documentation.
"""

from __future__ import annotations

import copy
import io
import pathlib
import pickle
import re
import subprocess
import sys
import textwrap
import time
import tokenize
import tracemalloc
from collections.abc import Callable
from typing import Any

import pytest

PAGE = pathlib.Path(__file__).parent.parent / "docs" / "stdlib" / "tokenize.md"
EXPECTED_BLOCKS = 4
C_TOKENIZER = sys.version_info >= (3, 12)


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


class CountingLines:
    """A readline that records how often it was called and how much it gave out."""

    def __init__(self, data: str | bytes) -> None:
        self.stream: io.StringIO | io.BytesIO
        self.stream = io.StringIO(data) if isinstance(data, str) else io.BytesIO(data)
        self.calls = 0
        self.handed_out = 0

    def readline(self) -> Any:
        self.calls += 1
        line = self.stream.readline()
        self.handed_out += len(line)
        return line


def drain(text: str) -> int:
    return drain_stream(io.StringIO(text))


def drain_stream(stream: io.StringIO) -> int:
    """Tokens in the stream, consumed without keeping them."""
    count = 0
    for _ in tokenize.generate_tokens(stream.readline):
        count += 1
    return count


def peak_over(text: str) -> int:
    """Peak while tokenizing text held in a stream built beforehand."""
    stream = io.StringIO(text)
    return peak_bytes(lambda: drain_stream(stream))


def names(text: str) -> list[tuple[str, str]]:
    return [
        (tokenize.tok_name[token.type], token.string)
        for token in tokenize.generate_tokens(io.StringIO(text).readline)
    ]


class TestLaziness:
    """The generator reads one line at a time and never ahead of the token it yields."""

    def test_nothing_is_read_until_the_generator_is_advanced(self) -> None:
        lines = CountingLines("first = 1\nsecond = 2\n" * 5000)

        tokens = tokenize.generate_tokens(lines.readline)

        assert lines.calls == 0
        assert next(tokens).string == "first"
        assert lines.calls == 1

    def test_the_second_line_is_read_for_its_first_token_and_not_before(self) -> None:
        lines = CountingLines("first = 1\nsecond = 2\n" * 5000)
        tokens = tokenize.generate_tokens(lines.readline)

        line_one = [next(tokens) for _ in range(4)]
        assert [token.string for token in line_one] == ["first", "=", "1", "\n"]
        assert lines.calls == 1

        assert next(tokens).string == "second"
        assert lines.calls == 2

    def test_stopping_early_leaves_the_rest_unread(self) -> None:
        lines = CountingLines("x = 1\n" * 10_000)

        for token in tokenize.generate_tokens(lines.readline):
            if token.type == tokenize.NUMBER:
                break

        assert lines.calls == 1
        assert lines.handed_out == len("x = 1\n")

    def test_tokenize_on_bytes_reads_one_line_for_the_encoding_token(self) -> None:
        lines = CountingLines(b"x = 1\n" * 1000)
        tokens = tokenize.tokenize(lines.readline)

        first = next(tokens)
        assert (first.type, first.string) == (tokenize.ENCODING, "utf-8")
        assert lines.calls == 1
        assert next(tokens).string == "x"
        assert lines.calls == 1

    def test_tokens_on_a_line_share_its_line_string(self) -> None:
        tokens = list(tokenize.generate_tokens(io.StringIO("total = a + b\n").readline))

        assert tokens[-1].type == tokenize.ENDMARKER
        assert tokens[-1].line == ""
        assert len(tokens) == 7
        assert all(token.line is tokens[0].line for token in tokens[:-1])

    def test_a_token_that_spans_lines_has_a_line_string_of_its_own(self) -> None:
        source = 'x = """a\nb""" + y\n'
        tokens = list(tokenize.generate_tokens(io.StringIO(source).readline))
        x, _, string, plus, y, *_ = tokens

        assert (x.line, y.line) == ('x = """a\n', 'b""" + y\n')
        assert string.line == source
        assert plus.line is y.line

    def test_the_distinct_line_strings_stay_linear_in_the_source(self) -> None:
        source = "x = '''\n'''" + "; y = '''\n'''" * 3_200 + "\n"
        tokens = list(tokenize.generate_tokens(io.StringIO(source).readline))

        distinct = {id(token.line): len(token.line) for token in tokens}

        assert len(source) < sum(distinct.values()) <= 3 * len(source)


class TestSpace:
    """The peak is a line, not the source: it ignores line count and tracks line length."""

    def test_the_peak_ignores_the_line_count(self) -> None:
        few = peak_over("x = 1\n" * 1_000)
        many = peak_over("x = 1\n" * 32_000)

        assert many < few * 1.5, f"32x the lines moved the peak from {few} to {many} bytes"

    def test_the_peak_tracks_the_longest_line(self) -> None:
        def source(width: int) -> str:
            return "x = " + " + ".join(["a"] * width) + "\n" + "y = 2\n" * 100

        short = peak_over(source(1_000))
        long = peak_over(source(32_000))

        assert short * 4 < long < short * 64, (
            f"32x the longest line moved the peak from {short} to {long}"
        )

    def test_the_peak_tracks_a_token_that_spans_lines(self) -> None:
        def source(lines: int) -> str:
            return "s = '''\n" + "abc\n" * lines + "'''\n"

        assert drain(source(1_000)) == drain(source(32_000)) == 5
        short = peak_over(source(1_000))
        long = peak_over(source(32_000))

        assert short * 4 < long < short * 64, (
            f"32x the string's lines moved the peak from {short} to {long}"
        )


class TestTime:
    """Linear in the source, whether it is one line or many."""

    @pytest.mark.timing
    def test_eight_times_the_source_costs_about_eight_times(self) -> None:
        small = "value = alpha + beta\n" * 2_000
        large = small * 8
        assert drain(large) == (drain(small) - 1) * 8 + 1

        small_ns = best_ns(lambda: drain(small), inner=3)
        large_ns = best_ns(lambda: drain(large), inner=3)

        ratio = large_ns / small_ns
        assert 4 < ratio < 16, (
            f"8x the source cost x{ratio:.2f} ({small_ns:.0f}ns to {large_ns:.0f}ns)"
        )

    @pytest.mark.timing
    def test_one_long_line_costs_what_many_short_ones_do(self) -> None:
        many = "a + a\n" * 16_000
        one = "a + " * 31_999 + "a\n"
        assert drain(one) == drain(many) == 64_001

        many_ns = best_ns(lambda: drain(many), inner=3)
        one_ns = best_ns(lambda: drain(one), inner=3)

        ratio = one_ns / many_ns
        assert 0.5 < ratio < 2, (
            f"one line of 64,000 tokens cost x{ratio:.2f} of 16,000 lines of four "
            f"({many_ns:.0f}ns against {one_ns:.0f}ns)"
        )


def token_on(line: str, string: str = "a") -> tokenize.TokenInfo:
    return tokenize.TokenInfo(tokenize.NAME, string, (1, 0), (1, 1), line)


class TestTokenInfo:
    """`repr(token)` writes out `string` and the whole `line`; equality is a tuple's;
    a copy, a replacement and a pickled list all share what the token shares."""

    def test_the_repr_carries_the_whole_line(self) -> None:
        tokens = list(tokenize.generate_tokens(io.StringIO("total = a + b\n").readline))

        assert repr(tokens[0]) == (
            "TokenInfo(type=1 (NAME), string='total', start=(1, 0), end=(1, 5), "
            "line='total = a + b\\n')"
        )

    @pytest.mark.parametrize("field", ["line", "string"])
    def test_the_repr_is_as_long_as_the_text(self, field: str) -> None:
        small, large = (
            token_on("x", "x")._replace(**{field: "b" * size}) for size in (1_000, 100_000)
        )

        assert len(repr(small)) - 1_000 == len(repr(large)) - 100_000 == 71
        small_peak = peak_bytes(lambda: repr(small))
        large_peak = peak_bytes(lambda: repr(large))
        assert small_peak * 20 < large_peak < small_peak * 200, (
            f"100x the {field} moved the peak from {small_peak} to {large_peak} bytes"
        )

    def test_printing_a_line_token_by_token_repeats_the_line(self) -> None:
        def written(width: int) -> int:
            line = " + ".join(["a"] * width) + "\n"
            tokens = list(tokenize.generate_tokens(io.StringIO(line).readline))
            return sum(len(repr(token)) for token in tokens)

        small, large = written(1_000), written(10_000)

        assert small * 80 < large < small * 120, (
            f"10x the names on one line took the reprs from {small} to {large} characters"
        )

    @pytest.mark.timing
    def test_the_repr_is_linear_in_the_line(self) -> None:
        small, large = token_on("b" * 100_000), token_on("b" * 1_600_000)

        small_ns = best_ns(lambda: repr(small), inner=20)
        large_ns = best_ns(lambda: repr(large), inner=5)

        ratio = large_ns / small_ns
        assert 4 < ratio < 64, (
            f"16x the line cost x{ratio:.2f} ({small_ns:.0f}ns to {large_ns:.0f}ns)"
        )

    def test_a_token_equals_a_plain_tuple_of_its_fields(self) -> None:
        token = token_on("a\n")

        assert token == (tokenize.NAME, "a", (1, 0), (1, 1), "a\n")

    @pytest.mark.parametrize(
        ("field", "value"),
        [
            ("type", tokenize.OP),
            ("string", "b"),
            ("start", (2, 0)),
            ("end", (1, 2)),
            ("line", "a + b\n"),
        ],
    )
    def test_every_field_takes_part_in_equality(self, field: str, value: Any) -> None:
        token = token_on("a\n")

        changed = token._replace(**{field: value})

        assert (token == changed) is False

    @staticmethod
    def equal_pair(size: int) -> tuple[tokenize.TokenInfo, tokenize.TokenInfo]:
        """Two equal tokens whose lines are separate strings."""
        first, second = token_on("b" * size), token_on("b" * size)
        assert first == second and first.line is not second.line
        return first, second

    def test_equality_allocates_nothing_that_grows(self) -> None:
        first, second = self.equal_pair(1_000_000)

        assert peak_bytes(lambda: first == second) < 1_000

    @pytest.mark.timing
    def test_equality_reads_the_line(self) -> None:
        small, other_small = self.equal_pair(10_000)
        large, other_large = self.equal_pair(10_000_000)

        small_ns = best_ns(lambda: small == other_small, inner=1_000)
        large_ns = best_ns(lambda: large == other_large, inner=5)

        ratio = large_ns / small_ns
        assert ratio > 20, (
            f"1,000x the line cost x{ratio:.2f} ({small_ns:.0f}ns to {large_ns:.0f}ns)"
        )

    def test_a_copy_shares_every_field(self) -> None:
        token = token_on("a + b\n")

        args = token.__getnewargs__()  # pyright: ignore[reportAttributeAccessIssue]
        copied = copy.copy(token)

        assert type(args) is tuple
        assert type(copied) is tokenize.TokenInfo and copied is not token
        assert len(args) == len(copied) == 5
        assert all(mine is its for mine, its in zip(args, token, strict=True))
        assert all(mine is its for mine, its in zip(copied, token, strict=True))

    @pytest.mark.parametrize("protocol", range(pickle.HIGHEST_PROTOCOL + 1))
    def test_a_pickled_list_writes_a_shared_line_once(self, protocol: int) -> None:
        text = " + ".join(["a"] * 500)
        tokens = list(tokenize.generate_tokens(io.StringIO(text + "\n").readline))
        assert len(tokens) == 1_001

        together = pickle.dumps(tokens, protocol)
        apart = [pickle.dumps(token, protocol) for token in tokens[:-1]]

        assert together.count(text.encode()) == 1
        assert all(data.count(text.encode()) == 1 for data in apart)
        loaded = pickle.loads(together)
        assert loaded == tokens
        assert all(type(token) is tokenize.TokenInfo for token in loaded)
        assert all(token.line is loaded[0].line for token in loaded[:-1])

    @staticmethod
    def assert_only_one_field_changed(
        token: tokenize.TokenInfo, changed: tokenize.TokenInfo, field: str
    ) -> None:
        assert type(changed) is tokenize.TokenInfo
        assert getattr(changed, field) == "new"
        others = {"type", "string", "start", "end", "line"} - {field}
        assert len(others) == 4
        for other in others:
            assert getattr(changed, other) is getattr(token, other)

    @pytest.mark.parametrize("field", ["string", "line"])
    def test_underscore_replace_shares_the_other_fields(self, field: str) -> None:
        token = token_on("a + b\n")

        self.assert_only_one_field_changed(token, token._replace(**{field: "new"}), field)

    @pytest.mark.skipif(sys.version_info < (3, 13), reason="copy.replace() added in 3.13")
    @pytest.mark.parametrize("field", ["string", "line"])
    def test_copy_replace_shares_the_other_fields(self, field: str) -> None:
        token = token_on("a + b\n")

        change = {field: "new"}
        replaced = copy.replace(token, **change)  # pyright: ignore[reportAttributeAccessIssue]
        self.assert_only_one_field_changed(token, replaced, field)
        replaced = token.__replace__(**change)  # pyright: ignore[reportAttributeAccessIssue]
        self.assert_only_one_field_changed(token, replaced, field)


class TestDetectEncoding:
    """At most two lines are read, and every byte of them is decoded."""

    BODY = b"x = 1\n" * 200_000

    @pytest.mark.parametrize(
        ("header", "encoding", "calls", "handed_out"),
        [
            (b"", "utf-8", 1, 0),
            (b"# -*- coding: latin-1 -*-\n", "iso-8859-1", 1, 26),
            (b"import os\n", "utf-8", 1, 10),
            (b"\n# coding: latin-1\n", "iso-8859-1", 2, 19),
            (b"\n", "utf-8", 2, 7),
            (b"#!/usr/bin/python\n# hello\n", "utf-8", 2, 26),
            (b"\xef\xbb\xbf", "utf-8-sig", 1, 9),
            (b"\xef\xbb\xbf# coding: utf-8\n", "utf-8-sig", 1, 19),
            (b"\xef\xbb\xbf\n# coding: utf-8\n", "utf-8-sig", 2, 20),
            (b"x = " + b"1" * 1_000_000 + b"\n", "utf-8", 1, 1_000_005),
        ],
        ids=[
            "empty",
            "cookie",
            "code",
            "blank-then-cookie",
            "blank-then-code",
            "two-comments",
            "bom",
            "bom-and-cookie",
            "bom-then-blank",
            "megabyte-first-line",
        ],
    )
    def test_reads_at_most_two_lines(
        self, header: bytes, encoding: str, calls: int, handed_out: int
    ) -> None:
        lines = CountingLines(header + (self.BODY if header else b""))

        found, consumed = tokenize.detect_encoding(lines.readline)

        assert found == encoding
        assert lines.calls == calls
        assert lines.handed_out == handed_out
        assert sum(len(line) for line in consumed) == handed_out - (
            3 if found == "utf-8-sig" else 0
        )

    @pytest.mark.parametrize(
        ("header", "message"),
        [
            (b"\xef\xbb\xbf# coding: latin-1\n", "encoding problem: utf-8"),
            (b"# coding: no-such-codec\n", "unknown encoding: no-such-codec"),
            (b"x = '\xff'\n", "invalid or missing encoding declaration"),
        ],
        ids=["bom-disagrees-with-cookie", "unknown-codec", "undecodable-line"],
    )
    def test_the_three_syntax_errors(self, header: bytes, message: str) -> None:
        with pytest.raises(SyntaxError, match=re.escape(message)):
            tokenize.detect_encoding(io.BytesIO(header).readline)

    def test_the_first_line_that_settles_it_ends_the_read(self) -> None:
        third_line_cookie = b"#!/usr/bin/python\nimport os\n# coding: latin-1\n"
        lines = CountingLines(third_line_cookie)

        assert tokenize.detect_encoding(lines.readline)[0] == "utf-8"
        assert lines.calls == 2


class TestOpen:
    """Detection, a seek back to zero, and no further reading."""

    def test_reads_one_line_of_a_large_file_then_rewinds(
        self, tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        path = tmp_path / "latin.py"
        path.write_bytes(b"# coding: latin-1\n" + b"y = 2\n" * 500_000)
        reads: list[int] = []

        class RecordingReader(io.BufferedReader):
            def readline(self, size: int | None = -1) -> bytes:
                line = super().readline(size)
                reads.append(len(line))
                return line

        monkeypatch.setattr(
            tokenize, "_builtin_open", lambda name, mode: RecordingReader(io.FileIO(name, "r"))
        )

        with tokenize.open(path) as text:
            assert reads == [18]
            assert text.buffer.tell() == 0
            assert text.encoding == "iso-8859-1"
            assert text.readline() == "# coding: latin-1\n"

    def test_the_stream_decodes_with_the_detected_encoding(self, tmp_path: pathlib.Path) -> None:
        path = tmp_path / "latin.py"
        path.write_bytes(b"# coding: latin-1\nname = '\xe9'\n")

        with tokenize.open(path) as text:
            assert text.read() == "# coding: latin-1\nname = '\u00e9'\n"


class TestUntokenize:
    """Output length is the text written back, which the positions decide."""

    @staticmethod
    def far_apart() -> list[tokenize.TokenInfo]:
        info = tokenize.TokenInfo
        return [
            info(tokenize.NAME, "a", (1, 0), (1, 1), ""),
            info(tokenize.NAME, "b", (1, 100_000), (1, 100_001), ""),
            info(tokenize.NEWLINE, "\n", (1, 100_001), (1, 100_002), ""),
            info(tokenize.ENDMARKER, "", (2, 0), (2, 0), ""),
        ]

    def test_five_tuples_pay_for_the_columns(self) -> None:
        text = tokenize.untokenize(self.far_apart())

        assert isinstance(text, str)
        assert len(text) == 100_002
        assert text == "a" + " " * 99_999 + "b\n"

    def test_the_gap_is_what_costs_not_the_column(self) -> None:
        info = tokenize.TokenInfo
        adjacent = [
            info(tokenize.NAME, "a", (1, 100_000), (1, 100_001), ""),
            info(tokenize.OP, "+", (1, 100_001), (1, 100_002), ""),
            info(tokenize.NEWLINE, "\n", (1, 100_002), (1, 100_003), ""),
            info(tokenize.ENDMARKER, "", (2, 0), (2, 0), ""),
        ]

        assert tokenize.untokenize(adjacent) == " " * 100_000 + "a+\n"

    def test_two_tuples_ignore_the_columns(self) -> None:
        text = tokenize.untokenize(token[:2] for token in self.far_apart())

        assert text == "a b \n"

    def test_a_token_behind_the_previous_one_is_refused(self) -> None:
        first, second, *_ = self.far_apart()

        with pytest.raises(ValueError, match="precedes previous end"):
            tokenize.untokenize([second, first])

    def test_round_trip_and_the_compat_spacing(self) -> None:
        source = "if x:\n    y = 1  # note\n"
        tokens = list(tokenize.generate_tokens(io.StringIO(source).readline))

        assert tokenize.untokenize(tokens) == source
        kept = [token for token in tokens if token.type != tokenize.COMMENT]
        assert tokenize.untokenize(kept) == "if x:\n    y = 1        \n"
        loose = tokenize.untokenize((token.type, token.string) for token in tokens)
        assert loose == "if x :\n    y =1 # note\n"

    def test_a_tab_between_tokens_comes_back_as_one_space(self) -> None:
        tokens = list(tokenize.generate_tokens(io.StringIO("x\t=\t1\n").readline))

        assert tokenize.untokenize(tokens) == "x = 1\n"

    def test_a_continuation_keeps_its_space_from_3_12(self) -> None:
        tokens = list(tokenize.generate_tokens(io.StringIO("x = \\\n    1\n").readline))

        joined = "x = \\\n    1\n" if C_TOKENIZER else "x =\\\n    1\n"
        assert tokenize.untokenize(tokens) == joined

    def test_a_stream_that_began_with_encoding_comes_back_as_bytes(self) -> None:
        raw = list(tokenize.tokenize(io.BytesIO(b"x = 1\n").readline))

        assert raw[0].type == tokenize.ENCODING
        assert tokenize.untokenize(raw) == b"x = 1\n"
        assert tokenize.untokenize(raw[1:]) == "x = 1\n"

    @pytest.mark.timing
    def test_four_times_the_tokens_costs_about_four_times(self) -> None:
        small = list(tokenize.generate_tokens(io.StringIO("a = b + c\n" * 5_000).readline))
        large = list(tokenize.generate_tokens(io.StringIO("a = b + c\n" * 20_000).readline))
        assert len(large) == (len(small) - 1) * 4 + 1

        small_ns = best_ns(lambda: tokenize.untokenize(small), inner=3)
        large_ns = best_ns(lambda: tokenize.untokenize(large), inner=3)

        ratio = large_ns / small_ns
        assert 2.5 < ratio < 8, (
            f"4x the tokens cost x{ratio:.2f} ({small_ns:.0f}ns to {large_ns:.0f}ns)"
        )

    @pytest.mark.timing
    def test_more_tokens_cost_more_at_a_fixed_output_length(self) -> None:
        dense = list(tokenize.generate_tokens(io.StringIO("a = b + c\n" * 20_000).readline))
        sparse = list(tokenize.generate_tokens(io.StringIO("abcdefghi\n" * 20_000).readline))
        assert (len(dense), len(sparse)) == (120_001, 40_001)
        assert len(tokenize.untokenize(dense)) == len(tokenize.untokenize(sparse)) == 200_000

        dense_ns = best_ns(lambda: tokenize.untokenize(dense), inner=3)
        sparse_ns = best_ns(lambda: tokenize.untokenize(sparse), inner=3)

        ratio = dense_ns / sparse_ns
        assert ratio > 2, (
            f"3x the tokens for the same output cost x{ratio:.2f} "
            f"({sparse_ns:.0f}ns to {dense_ns:.0f}ns); a cost in c alone would give x1"
        )


class TestTokenTypes:
    """`tok_name` and `exact_type` name a token; f-strings split from 3.12."""

    def test_exact_type_names_the_operator(self) -> None:
        tokens = list(tokenize.generate_tokens(io.StringIO("x += 1\n").readline))
        name, op = tokens[0], tokens[1]

        assert tokenize.tok_name[name.type] == "NAME"
        assert name.exact_type == name.type
        assert tokenize.tok_name[op.type] == "OP"
        assert tokenize.tok_name[op.exact_type] == "PLUSEQUAL"

    def test_an_fstring_is_one_token_or_seven(self) -> None:
        found = names('f"a{x}b"\n')

        if C_TOKENIZER:
            assert [name for name, _ in found] == [
                "FSTRING_START",
                "FSTRING_MIDDLE",
                "OP",
                "NAME",
                "OP",
                "FSTRING_MIDDLE",
                "FSTRING_END",
                "NEWLINE",
                "ENDMARKER",
            ]
        else:
            assert found == [("STRING", 'f"a{x}b"'), ("NEWLINE", "\n"), ("ENDMARKER", "")]

    @pytest.mark.skipif(sys.version_info < (3, 14), reason="t-strings are 3.14")
    def test_a_tstring_splits_the_same_way(self) -> None:
        found = [name for name, _ in names('t"a{x}b"\n')]

        assert found[:7] == [
            "TSTRING_START",
            "TSTRING_MIDDLE",
            "OP",
            "NAME",
            "OP",
            "TSTRING_MIDDLE",
            "TSTRING_END",
        ]


class TestTokenError:
    """Raised from inside the stream, and for more shapes from 3.12."""

    def test_the_tokens_before_the_fault_are_yielded_first(self) -> None:
        seen: list[str] = []

        with pytest.raises(tokenize.TokenError, match="EOF in multi-line statement"):
            for token in tokenize.generate_tokens(io.StringIO("total = (1,\n").readline):
                seen.append(token.string)

        assert seen == ["total", "=", "(", "1", ",", "\n"]

    def test_a_continuation_at_eof_raises_everywhere(self) -> None:
        with pytest.raises(tokenize.TokenError, match="EOF in multi-line statement"):
            names("x = 1 \\\n")

    def test_an_inconsistent_dedent_is_an_indentation_error(self) -> None:
        seen: list[str] = []

        with pytest.raises(IndentationError):
            for token in tokenize.generate_tokens(io.StringIO("if x:\n    y\n  z\n").readline):
                seen.append(token.string)

        assert seen == ["if", "x", ":", "\n", "    ", "y", "\n"]

    @pytest.mark.parametrize(
        ("faulty_line", "message", "errortoken"),
        [("y = 'abc\n", "unterminated string literal", "'"), ("y = 1\0\n", "null bytes", "\0")],
        ids=["unterminated-string", "nul-byte"],
    )
    def test_a_malformed_token_raises_from_3_12(
        self, faulty_line: str, message: str, errortoken: str
    ) -> None:
        source = "x = 1\n" + faulty_line
        seen: list[tuple[str, str]] = []

        if C_TOKENIZER:
            with pytest.raises(tokenize.TokenError, match=message):
                for token in tokenize.generate_tokens(io.StringIO(source).readline):
                    seen.append((tokenize.tok_name[token.type], token.string))
            assert seen[:4] == [("NAME", "x"), ("OP", "="), ("NUMBER", "1"), ("NEWLINE", "\n")]
        else:
            seen = names(source)
            assert ("ERRORTOKEN", errortoken) in seen
            assert seen[-1] == ("ENDMARKER", "")


def shell_commands() -> list[tuple[list[str], bool]]:
    """The page's bash block: argv per command with `python` as this interpreter, and
    whether the command reads the file from standard input."""
    text = PAGE.read_text(encoding="utf-8")
    shell = re.search(r"```bash\n(.*?)```", text, re.DOTALL)
    assert shell is not None
    commands = []
    for line in shell.group(1).splitlines():
        if not line.startswith("python"):
            continue
        argv = line.split()
        from_stdin = "<" in argv
        argv = [part for part in argv if part != "<"]
        commands.append(([sys.executable, *argv[1:]], from_stdin))
    assert len(commands) == 3
    return commands


class TestCommandLine:
    """`python -m tokenize` lists a file before printing and streams standard input."""

    SOURCE = b"x = 1\ns = '''open\n"

    def run(self, cwd: pathlib.Path, argv: list[str], from_stdin: bool) -> Any:
        if from_stdin:
            argv = [part for part in argv if part != "script.py"]
        return subprocess.run(
            argv,
            cwd=cwd,
            input=self.SOURCE if from_stdin else None,
            capture_output=True,
            timeout=60,
        )

    def test_a_file_prints_nothing_before_the_error(self, tmp_path: pathlib.Path) -> None:
        (tmp_path / "script.py").write_bytes(self.SOURCE)
        (argv, from_stdin), _, _ = shell_commands()
        assert not from_stdin

        result = self.run(tmp_path, argv, from_stdin)

        assert result.returncode == 1
        assert result.stdout == b""
        assert b"script.py:2:" in result.stderr
        assert b"EOF in multi-line string" in result.stderr

    def test_standard_input_prints_the_tokens_before_the_error(
        self, tmp_path: pathlib.Path
    ) -> None:
        _, _, (argv, from_stdin) = shell_commands()
        assert from_stdin

        result = self.run(tmp_path, argv, from_stdin)

        assert result.returncode == 1
        assert b"EOF in multi-line string" in result.stderr
        printed = [line.split()[1] for line in result.stdout.decode().splitlines()]
        assert printed == ["NAME", "OP", "NUMBER", "NEWLINE", "NAME", "OP"]

    def test_exact_names_the_operators(self, tmp_path: pathlib.Path) -> None:
        (tmp_path / "script.py").write_bytes(b"x = (1)\n")
        _, (argv, from_stdin), _ = shell_commands()
        assert "-e" in argv and not from_stdin

        result = self.run(tmp_path, argv, from_stdin)

        assert result.returncode == 0, result.stderr
        printed = [line.split()[1] for line in result.stdout.decode().splitlines()]
        assert printed == [
            "ENCODING",
            "NAME",
            "EQUAL",
            "LPAR",
            "NUMBER",
            "RPAR",
            "NEWLINE",
            "ENDMARKER",
        ]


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
        [sys.executable, str(script)], cwd=cwd, capture_output=True, text=True, timeout=120
    )


class TestDocumentedExamples:
    """Each block asserts its own result and runs in a temporary directory."""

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
        line, source = next((n, s) for n, s in _blocks() if "assert calls == 2" in s)
        mutated = source.replace("assert calls == 2", "assert calls == 3", 1)

        assert mutated != source, f"the mutation matched nothing in {PAGE.name}:{line}"
        assert _run_block(mutated, tmp_path).returncode != 0
