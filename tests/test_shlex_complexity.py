"""Tests for docs/stdlib/shlex.md.

The page prices the lexer per character read plus the square of each token's
length, because a token grows by one string concatenation per character. The
quadratic term is read from Lib/shlex.py's `self.token += nextchar` and
checked by counting the lengths of concatenated strings for bare and quoted
tokens at three sizes, with one-character tokens as the control. Construction,
laziness and per-token space are settled by traced allocation and stream positions, which
need no tolerance; the stack, pushback and attribute rows are settled by
observation.

Measurement scope:

* `split()` over tokens of one character grows each time the input grows 4x,
  from 40,000 to 160,000 to 640,000 characters, by under 8x per step: linear
  predicts 4x and quadratic 16x. A counting string assigned to the lexer's
  `token` records concatenation lengths for tokens of 50, 500 and 5,000
  characters, bare and double-quoted. Nonempty operands copy exactly
  sum(2..k) characters for one k-character token and none for one-character
  tokens. The peak allocation of `split()` grows more than 20x from 10,000
  to 1,000,000 characters.
* `get_token()` on a stream of 1,000,000 characters in short tokens peaks
  under 5 KB, and a 100,000-character token peaks above 100 KB, so its space is
  the token, not the input. A 100,000-character comment line before the token
  peaks above 100 KB, and 100,000 spaces before it under 5 KB. `split()` is
  observed to take one `read_token()` per token plus one for the end, which is
  why the `get_token()`, `read_token()` and iteration rows share its per-token
  bound.
* `iter()` is observed to return the lexer and leave its stream at offset 0,
  and a second loop to yield only what the first left. Each `next()` is
  observed to make one `get_token()` call, on a lexer with no source to pop,
  and to read the 1,000 spaces before a token, its 50 characters and the
  delimiter after it, out of 1,000,000 characters. Pushed tokens and a pushed
  source are observed to come out of a loop, and `''` in the input not to end
  one in POSIX or non-POSIX mode.
* A source pushed after a token that ended at the end of the input is
  observed to be closed without yielding a token, in both modes; of two
  pushed there, only the last is lost, and one pushed after a token that
  ended at whitespace is read.
* `shlex()` and `push_source()` over a 1,000,000-character stream peak under
  5 KB and leave the stream at offset 0; over the same text as a `str`, both
  peak above 1,000,000 bytes. The first `get_token()` on that stream leaves it
  a few characters in.
* `push_token()` is observed to be returned last-in first-out without moving
  the stream; `read_token()` to ignore a pushed token; `pop_source()` to close
  the stream it leaves and restore the file name, stream and line number;
  `get_token()` to pop an exhausted pushed source, and three stacked empty
  ones in a single call; `sourcehook()` to open a
  file named by the token after the `source` keyword, relative to `infile`;
  and `error_leader()` to format the file name and line.
* `quote()` returns a safe non-empty string itself, `''` for the empty
  string, and single-quotes anything else; `join()` round-trips through
  `split()`, and 1,000 empty arguments join to 1,000 `''` pairs. `quote()`
  over 30,000 to 3,000,000 characters and `join()` over 7,500 to 750,000
  three-character arguments each grow by under 30x per 10x step: linear
  predicts 10x and quadratic 100x. Only time is measured; their space bounds
  are read from Lib/shlex.py.
* `split(None)` raises `ValueError` from 3.12, and on 3.11 warns with
  `DeprecationWarning` and reads `sys.stdin`; the test is guarded on
  `sys.version_info`.
* Every fenced Python block runs in its own subprocess, and a mutated
  assertion in one of them is asserted to fail.

Not settled here:

* Pricing membership in `wordchars`, `whitespace` and the other character
  classes at O(1) is a cost-model assumption; they are scanned per input
  character, so a class grown to thousands of characters is outside the
  bounds. Changing a class is asserted to change the tokens only.
* The cost of the `open()` in `sourcehook()` belongs to the filesystem, and
  `source` inclusion is outside the lexer bounds, as the page says.
* `get_token()` recurses once per exhausted source it pops, so a deep stack
  of empty sources costs recursion space as well as time; only a stack of
  three is exercised.
* `debug` is left at 0, and the timing and allocation tests read only an
  `io.StringIO` or a `str`; a custom `read()`, `readline()` or `close()` can
  dominate every bound.
* Streams other than `io.StringIO`, non-ASCII text, comment-heavy input and
  `punctuation_chars` runs are not varied in the timing tests; the quadratic
  token is observed in POSIX mode with `whitespace_split` on, as `split()`
  runs it.
"""

from __future__ import annotations

import io
import itertools
import pathlib
import re
import shlex
import subprocess
import sys
import textwrap
import time
import tracemalloc
from collections.abc import Callable
from typing import Any

import pytest

PAGE = pathlib.Path(__file__).parent.parent / "docs" / "stdlib" / "shlex.md"
EXPECTED_BLOCKS = 7


def best_ns(func: Callable[[], Any], repeats: int = 5, inner: int = 1) -> float:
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


def short_tokens(length: int) -> str:
    """`length` characters of one-character tokens."""
    return "x " * (length // 2)


class TestSplitIsLinearForShortTokens:
    """`split(s)` | O(n + Σk²) | O(n): with k fixed at one, only n moves."""

    @pytest.mark.timing
    def test_four_times_the_input_is_far_from_sixteen_times(self) -> None:
        texts = [short_tokens(size) for size in (40_000, 160_000, 640_000)]
        durations = [best_ns(lambda t=text: shlex.split(t)) for text in texts]
        ratios = [later / earlier for earlier, later in itertools.pairwise(durations)]

        assert all(ratio < 8 for ratio in ratios), (
            f"4x steps of short tokens took {durations} ns, ratios {ratios}; "
            "linear predicts 4x and quadratic 16x"
        )

    def test_the_peak_follows_the_input(self) -> None:
        small = short_tokens(10_000)
        large = short_tokens(1_000_000)

        peaks = [peak_bytes(lambda: shlex.split(small)), peak_bytes(lambda: shlex.split(large))]

        assert peaks[1] > peaks[0] * 20, f"100x the input peaked at {peaks}"

    def test_split_takes_one_raw_read_per_token(self, monkeypatch: pytest.MonkeyPatch) -> None:
        reads: list[object] = []
        original = shlex.shlex.read_token

        def counting(self: shlex.shlex) -> Any:
            token = original(self)
            reads.append(token)
            return token

        monkeypatch.setattr(shlex.shlex, "read_token", counting)

        assert shlex.split("a bb 'c c'") == ["a", "bb", "c c"]
        assert reads == ["a", "bb", "c c", None]


class TestALongTokenIsQuadratic:
    """A growing token concatenates its whole prefix once per character.

    Count the characters in nonempty concatenations, excluding the empty
    operand fast path. The stream and the token values retain str behavior.
    """

    @pytest.mark.parametrize("quoted", [False, True], ids=["bare", "quoted"])
    def test_one_token_copies_its_growing_prefix(
        self, quoted: bool, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        copied = 0

        class CountingToken(str):
            def __add__(self, other: str) -> str:
                nonlocal copied
                if self and other:
                    copied += len(self) + len(other)
                return super().__add__(other)

        class CountingLexer(shlex.shlex):
            def __setattr__(self, name: str, value: Any) -> None:
                if name == "token":
                    value = CountingToken(value)
                super().__setattr__(name, value)

        monkeypatch.setattr(shlex, "shlex", CountingLexer)
        for size in (50, 500, 5_000):
            token = "x" * size
            one = '"' + token + '"' if quoted else token
            many = ('"x" ' if quoted else "x ") * size
            copied = 0
            assert shlex.split(one) == [token]
            assert copied == size * (size + 1) // 2 - 1, (size, copied)

            copied = 0
            assert shlex.split(many) == ["x"] * size
            assert copied == 0


class TestTheLexerHoldsOneToken:
    """`shlex()` | O(1) for a stream, O(n) for a `str`; `get_token()` |
    O(k + m) space, stopping once it has a token."""

    TEXT = "run --fast target\n" * 55_556  # about 1,000,000 characters

    def test_a_stream_is_not_read_at_construction(self) -> None:
        stream = io.StringIO(self.TEXT)

        peak = peak_bytes(lambda: shlex.shlex(stream, posix=True))

        assert stream.tell() == 0
        assert peak < 5_000, f"shlex() over a stream allocated {peak} bytes"

    def test_a_str_is_copied_at_construction(self) -> None:
        text = self.TEXT

        peak = peak_bytes(lambda: shlex.shlex(text, posix=True))

        assert peak > len(text), f"shlex() over {len(text)} characters allocated {peak} bytes"

    def test_the_first_token_reads_only_that_token(self) -> None:
        stream = io.StringIO(self.TEXT)
        lexer = shlex.shlex(stream, posix=True)
        lexer.whitespace_split = True

        assert lexer.get_token() == "run"
        assert stream.tell() < 10

    def test_get_token_space_follows_the_token_not_the_input(self) -> None:
        lexer = shlex.shlex(io.StringIO(self.TEXT), posix=True)
        lexer.whitespace_split = True
        lexer.get_token()
        short_peak = peak_bytes(lexer.get_token)

        long_lexer = shlex.shlex(io.StringIO("y" * 100_000), posix=True)
        long_peak = peak_bytes(long_lexer.get_token)

        assert short_peak < 5_000, f"a short token over a 1 MB stream peaked at {short_peak}"
        assert long_peak > 100_000, f"a 100,000-character token peaked at {long_peak}"

    def test_a_skipped_comment_line_is_read_whole(self) -> None:
        commented = shlex.shlex(io.StringIO("#" + "c" * 100_000 + "\nabc"), posix=True)
        spaced = shlex.shlex(io.StringIO(" " * 100_000 + "abc"), posix=True)

        commented_peak = peak_bytes(commented.get_token)
        spaced_peak = peak_bytes(spaced.get_token)

        assert commented_peak > 100_000, f"a 100,000-character comment peaked at {commented_peak}"
        assert spaced_peak < 5_000, f"100,000 skipped spaces peaked at {spaced_peak}"

    def test_iteration_stops_at_eof(self) -> None:
        assert list(shlex.shlex("a b", posix=True)) == ["a", "b"]
        assert list(shlex.shlex("a b")) == ["a", "b"]
        assert shlex.shlex("a", posix=True).eof is None
        assert shlex.shlex("a").eof == ""


class TestIteration:
    """`iter(lexer)` | O(1) and `next(lexer)` | O(c + k²) per token: the lexer is
    its own iterator, and a step is one `get_token()` that stops at `eof`."""

    def test_iter_returns_the_lexer_and_reads_nothing(self) -> None:
        stream = io.StringIO("a b c")
        lexer = shlex.shlex(stream)

        assert iter(lexer) is lexer
        assert stream.tell() == 0

    def test_a_second_loop_resumes_where_the_first_stopped(self) -> None:
        lexer = shlex.shlex("a b c")
        for token in lexer:
            assert token == "a"
            break

        assert list(lexer) == ["b", "c"]
        assert list(lexer) == []

    @pytest.mark.parametrize("posix", [False, True])
    def test_each_step_is_one_get_token_until_eof(self, posix: bool) -> None:
        returned: list[str | None] = []

        class Recording(shlex.shlex):
            def get_token(self) -> Any:
                token = super().get_token()
                returned.append(token)
                return token

        lexer = Recording("a b", posix=posix)

        assert next(lexer) == "a"
        assert returned == ["a"]
        assert next(lexer) == "b"
        assert returned == ["a", "b"]
        with pytest.raises(StopIteration):
            next(lexer)
        assert returned == ["a", "b", None if posix else ""]

    def test_a_step_reads_the_skipped_characters_and_one_token(self) -> None:
        stream = io.StringIO(" " * 1_000 + "x" * 50 + " " + "y" * 998_949)
        lexer = shlex.shlex(stream)

        assert next(lexer) == "x" * 50
        assert stream.tell() == 1_000 + 50 + 1

    @pytest.mark.parametrize("whitespace_split", [False, True])
    @pytest.mark.parametrize(("posix", "empty"), [(False, "''"), (True, "")])
    def test_a_quoted_empty_string_does_not_end_the_loop(
        self, posix: bool, empty: str, whitespace_split: bool
    ) -> None:
        lexer = shlex.shlex("a '' b", posix=posix)
        lexer.whitespace_split = whitespace_split

        assert list(lexer) == ["a", empty, "b"]

    def test_pushed_tokens_and_sources_come_through(self) -> None:
        lexer = shlex.shlex("outer1 outer2")
        assert next(lexer) == "outer1"
        lexer.push_source("inner1 inner2")
        lexer.push_token("pushed")

        assert list(lexer) == ["pushed", "inner1", "inner2", "outer2"]


class TestPushbackAndSources:
    """The pushback and source-stack rows: what `push_token`, `read_token`,
    `push_source`, `pop_source`, `sourcehook` and `error_leader` do, and that
    `push_source` reads nothing from a stream but copies a `str`."""

    def test_pushed_tokens_come_back_last_in_first_out_without_reading(self) -> None:
        stream = io.StringIO("a b")
        lexer = shlex.shlex(stream)
        lexer.push_token("z")
        lexer.push_token("y")

        assert lexer.get_token() == "y"
        assert lexer.get_token() == "z"
        assert stream.tell() == 0
        assert lexer.get_token() == "a"

    def test_read_token_ignores_pushback(self) -> None:
        lexer = shlex.shlex("a b")
        lexer.push_token("pushed")

        assert lexer.read_token() == "a"
        assert lexer.get_token() == "pushed"

    def test_push_source_does_not_read_a_stream_and_copies_a_str(self) -> None:
        lexer = shlex.shlex("outer")
        stream = io.StringIO(TestTheLexerHoldsOneToken.TEXT)
        text = TestTheLexerHoldsOneToken.TEXT

        stream_peak = peak_bytes(lambda: lexer.push_source(stream))
        str_peak = peak_bytes(lambda: lexer.push_source(text))

        assert stream.tell() == 0
        assert stream_peak < 5_000, f"push_source() of a stream allocated {stream_peak} bytes"
        assert str_peak > len(text), f"push_source() of a str allocated {str_peak} bytes"

    @pytest.mark.parametrize("posix", [False, True])
    @pytest.mark.parametrize(("text", "expected"), [("outer ", ["inner"]), ("outer", [])])
    def test_a_source_pushed_at_the_end_of_the_input_is_lost(
        self, text: str, expected: list[str], posix: bool
    ) -> None:
        lexer = shlex.shlex(text, posix=posix)
        assert lexer.get_token() == "outer"
        inner = io.StringIO("inner")

        lexer.push_source(inner)

        assert list(lexer) == expected
        assert inner.closed

    def test_only_the_last_source_pushed_at_the_end_is_lost(self) -> None:
        lexer = shlex.shlex("outer")
        assert lexer.get_token() == "outer"

        lexer.push_source("first")
        lexer.push_source("second")

        assert list(lexer) == ["first"]

    def test_pop_source_closes_the_stream_and_restores_state(self) -> None:
        lexer = shlex.shlex("a\nb\nc", infile="outer.txt")
        lexer.get_token()
        lexer.get_token()
        outer = lexer.instream
        inner = io.StringIO("x")

        lexer.push_source(inner, "inner.txt")
        assert (lexer.infile, lexer.lineno) == ("inner.txt", 1)
        lexer.pop_source()

        assert inner.closed
        assert lexer.instream is outer
        assert (lexer.infile, lexer.lineno) == ("outer.txt", 3)

    def test_an_exhausted_source_is_popped_by_get_token(self) -> None:
        lexer = shlex.shlex("outer1 outer2", posix=True)
        assert lexer.get_token() == "outer1"

        lexer.push_source("inner", "included.txt")

        assert lexer.get_token() == "inner"
        assert lexer.error_leader() == '"included.txt", line 1: '
        assert lexer.get_token() == "outer2"
        assert lexer.infile is None
        assert lexer.get_token() is None

    def test_get_token_pops_every_exhausted_source_on_the_way(self) -> None:
        lexer = shlex.shlex("outer", posix=True)
        empties = [io.StringIO("") for _ in range(3)]
        for stream in empties:
            lexer.push_source(stream)

        assert lexer.get_token() == "outer"
        assert all(stream.closed for stream in empties)

    def test_a_source_keyword_opens_the_named_file(self, tmp_path: pathlib.Path) -> None:
        (tmp_path / "inc").write_text("included", encoding="utf-8")
        outer = tmp_path / "main.txt"
        with outer.open("w+", encoding="utf-8") as handle:
            handle.write("before source inc after")
            handle.seek(0)
            lexer = shlex.shlex(handle, infile=str(outer))
            lexer.source = "source"

            assert list(lexer) == ["before", "included", "after"]

    @pytest.mark.parametrize("posix", [False, True])
    @pytest.mark.parametrize(
        ("name", "lost_in"),
        [("inc", {False, True}), ("inc\n", set()), ("inc ", set()), ('"inc"', {True})],
    )
    def test_a_file_name_read_up_to_the_end_of_the_input_loses_the_file(
        self, tmp_path: pathlib.Path, name: str, lost_in: set[bool], posix: bool
    ) -> None:
        (tmp_path / "inc").write_text("included", encoding="utf-8")
        opened: list[Any] = []

        class Recording(shlex.shlex):
            def sourcehook(self, newfile: str) -> Any:
                result: Any = super().sourcehook(newfile)
                opened.append(result[1])
                return result

        lexer = Recording(f"source {name}", infile=str(tmp_path / "main.txt"), posix=posix)
        lexer.source = "source"

        assert list(lexer) == ([] if posix in lost_in else ["included"])
        assert [stream.closed for stream in opened] == [True]

    def test_error_leader_formats_the_file_and_line(self) -> None:
        lexer = shlex.shlex("a\nb", infile="conf.txt")
        lexer.get_token()
        lexer.get_token()

        assert lexer.error_leader() == '"conf.txt", line 2: '
        assert lexer.error_leader("other", 9) == '"other", line 9: '


class TestCharacterClasses:
    """The character-class attributes change which tokens come out, and
    `punctuation_chars` is fixed at construction."""

    def test_wordchars_decides_what_joins_a_word(self) -> None:
        default = shlex.shlex("user@example.com")
        widened = shlex.shlex("user@example.com")
        widened.wordchars += "@."

        assert list(default) == ["user", "@", "example", ".", "com"]
        assert list(widened) == ["user@example.com"]

    def test_commenters_and_quotes_are_configurable(self) -> None:
        lexer = shlex.shlex("a ; b", posix=True)
        lexer.commenters = ";"
        assert list(lexer) == ["a"]

        lexer = shlex.shlex("|a b|", posix=True)
        lexer.quotes = "|"
        assert list(lexer) == ["a b"]

    def test_punctuation_chars_is_read_only(self) -> None:
        lexer = shlex.shlex("a;b", punctuation_chars=True)

        assert lexer.punctuation_chars == "();<>|&"
        assert list(lexer) == ["a", ";", "b"]
        with pytest.raises(AttributeError):
            lexer.punctuation_chars = "x"  # type: ignore[misc]

    def test_lineno_counts_lines_read(self) -> None:
        lexer = shlex.shlex("a\nb\nc")
        assert lexer.lineno == 1
        list(lexer)
        assert lexer.lineno == 3


class TestQuoteAndJoin:
    """`quote(s)` | O(n) | O(n) and `join(args)` | O(n + a) | O(n + a)."""

    def test_a_safe_string_is_returned_itself(self) -> None:
        safe = "file_name-1.0/path:x=y@z%+,"

        assert shlex.quote(safe) is safe

    def test_anything_else_is_single_quoted(self) -> None:
        assert shlex.quote("") == "''"
        assert shlex.quote("a b") == "'a b'"
        assert shlex.quote("it's") == "'it'\"'\"'s'"
        assert shlex.quote("é") == "'é'"

    def test_join_pays_for_each_argument_even_an_empty_one(self) -> None:
        assert shlex.join([""] * 1_000) == " ".join(["''"] * 1_000)

    def test_join_round_trips_through_split(self) -> None:
        args = ["echo", "Hello World", "$HOME", "it's", ""]

        assert shlex.split(shlex.join(args)) == args

    @pytest.mark.timing
    @pytest.mark.parametrize("name", ["quote", "join"])
    def test_ten_times_the_input_is_far_from_a_hundred_times(self, name: str) -> None:
        operations: list[Callable[[], Any]] = []
        for size in (30_000, 300_000, 3_000_000):
            if name == "quote":
                text = "a'b " * (size // 4)
                operations.append(lambda t=text: shlex.quote(t))
            else:
                args = ["a b"] * (size // 4)
                operations.append(lambda a=args: shlex.join(a))
        durations = [best_ns(operation, repeats=3) for operation in operations]
        ratios = [later / earlier for earlier, later in itertools.pairwise(durations)]

        assert all(ratio < 30 for ratio in ratios), (
            f"{name}: 10x steps took {durations} ns, ratios {ratios}; "
            "linear predicts 10x and quadratic 100x"
        )


class TestSplitNone:
    """Version Notes: `split(None)` raises from 3.12; earlier it warns and
    reads `sys.stdin`."""

    @pytest.mark.skipif(sys.version_info < (3, 12), reason="raises from 3.12")
    def test_it_raises(self) -> None:
        with pytest.raises(ValueError, match="must not be None"):
            shlex.split(None)  # type: ignore[arg-type]

    @pytest.mark.skipif(sys.version_info >= (3, 12), reason="warns before 3.12")
    def test_it_warns_and_reads_stdin(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(sys, "stdin", io.StringIO("from stdin"))

        with pytest.warns(DeprecationWarning):
            assert shlex.split(None) == ["from", "stdin"]  # type: ignore[arg-type]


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
        line, source = next((n, s) for n, s in _blocks() if "stream.tell() < 10" in s)
        mutated = source.replace("stream.tell() < 10", "stream.tell() < 2", 1)

        assert mutated != source, f"the mutation matched nothing in {PAGE.name}:{line}"
        assert _run_block(mutated, tmp_path).returncode != 0
