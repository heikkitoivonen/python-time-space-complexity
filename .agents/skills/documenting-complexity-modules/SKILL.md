---
name: documenting-complexity-modules
description: Authors, expands, or reviews Python builtin and standard-library complexity pages, including API coverage, navigation, examples, translations, audit metadata, reconciliation with CPython's official time-complexity page, and verification. Use when adding a module/type page, materially expanding one, or reviewing an existing one for correctness - a review covers what the page omits as well as what it claims.
---

# Documenting Complexity Modules

Produce a complete, evidence-backed page rather than filling a prose template.
Treat English documentation as the source of truth and complexity claims as
the repository's highest-risk content.

## Establish Scope and Evidence

1. Read `AGENTS.md`, `CONTRIBUTING.md`, and the reference pair:
   - `docs/stdlib/csv.md`
   - `tests/test_csv_complexity.py`

   That pair is the style anchor for every page and test file in this
   repository. The most recently modified pages are not a substitute: a page
   modelled on its neighbours inherits their departures from the reference
   and adds its own. Read the reference pair in full before writing, and
   compare the finished page against it, not against its neighbours.
2. Identify every public class, function, constant, and public method the page
   should cover. Use official Python documentation plus runtime inspection such
   as `dir(module)` and `dir(class)`. Filter private names, then distinguish
   callables from data attributes. Record intentional omissions in the page or
   test rationale; do not silently omit APIs. Reconcile the result with
   the shared audit gate - see *Coverage Is a Claim* below.
3. Define every size variable before using it. Avoid an ambiguous `n` when an
   operation depends on several dimensions; use terms such as input length,
   output length, fields, vertices, edges, matches, or returned items.
4. Verify implementation-specific claims against the corresponding released
   CPython branch, never `main`. Read every Python version the project
   supports - a bound can move in a middle release - but run the pinned
   interpreter unless a claim is about a particular version, in which case run
   that one for the tests asserting it; CI covers the matrix. Use official
   documentation where behavior is contractual and source where implementation
   determines the bound. The one exception is an operation CPython's own
   time-complexity page prices: on 3.15.0 and later that page is the presumed
   answer - see *The Official Time-Complexity Page Is the Presumed Answer*.
5. Diff the implementation between consecutive released branches once, before
   writing - `git diff v3.10.13:Lib/csv.py v3.11.9:Lib/csv.py`, and the same
   for each later pair across the supported range. Resolve a concrete release
   tag per supported minor version first; `v3.10.x` is a placeholder, not a
   ref. The path is whatever implements the subject: a module file, a package
   directory such as `Lib/asyncio`, or the C source behind a builtin. Listing
   which names exist per version finds added and removed APIs; it cannot
   reveal the behavioral boundaries, and the diff does - a cache that appears,
   a scan replaced by an attribute read, an argument that gains a default, a
   predicate that starts excluding a case. Those are the version claims a page
   gets wrong, and they surface one per review round if you do not look for
   them together.

Do not trust an existing claim, a plausible review comment, or a generic
complexity rule without checking the operation's actual code path.

## The Official Time-Complexity Page Is the Presumed Answer

From 3.15.0, CPython documents the time complexity of operations on built-in
types itself: `Doc/builtins/time-complexity.rst`, published at
<https://docs.python.org/3.15/builtins/time-complexity.html>. In 3.15.0 it
covers `list`, `tuple`, `dict`, `frozendict`, `set`, `frozenset`, `str`,
`bytes`, `bytearray`, `memoryview` and `range`. For every operation it prices,
treat it as correct on 3.15.0 and later. A claim here that disagrees is
presumed to be our defect, and stays only if it survives *Verifying a
Divergence From the Official Page* in `testing-complexity-claims`.

1. **Read the released text.** Take the page from the newest released tag of
   each supported line from 3.15 on, `git show v3.15.N:Doc/builtins/time-complexity.rst`
   in a CPython checkout, not from the live URL or `main`; the live page tracks
   the maintenance branch and can carry unreleased edits. If a release moves
   the file, find it with `git ls-tree -r --name-only <tag> Doc`. Each line's
   claims are compared with that line's page; where two lines' pages differ,
   the difference is a version boundary. Take the list of covered types from
   each tag's section headings, since later releases can add to it. Read the
   introduction and every footnote, not just the rows: the cost model is
   there. It prices CPython only, exact built-in types and not subclasses, `n`
   as the elements currently in the container, `k` as a numeric argument, hash
   tables in the average case with O(1) hashing and comparison, amortized
   costs where footnote 1 marks them, and per-section qualifications such as
   the frozen types, deleting at the front of a `bytearray` and `range` with
   non-int arguments.
2. **Scope every restatement.** A row priced by the official page may be
   claimed in many places here: the type's own page and its `_func`
   constructor page, `docs/builtins/index.md`, `len.md`, `min.md`, `max.md`,
   `sorted.md`, `docs/implementations/cpython.md`, stdlib pages that compare
   against a builtin, Do and Avoid items, example comments and translations.
   Search for the operation, not for the type's page.
3. **Map row by row, in both directions.** Pair each official row with the
   rows here that price it, and each row here on a covered type with its
   official row, if any. Classify each pair:
   - **Agrees** - the same bound under the official cost model. Spelling a
     bound with a named variable instead of `n - k` agrees when the variables
     count the same thing.
   - **Prices what the official page assumes away** - the cost of hashing or
     comparing a key, a user `__eq__`. Not a divergence: the bound here must
     reduce to the official one when its extra variable is O(1), and the
     page's size-variable paragraph must say what it adds.
   - **Outside the official page's scope** - a subclass of a built-in type,
     another Python implementation. Not compared; the page states its own
     scope for the row.
   - **Looser, or missing a case the official page gives** - O(n) where it
     gives O(n - k), no amortized O(1) for `del b[:k]` on a `bytearray`, no
     caveat that a hash table is not shrunk by removal, no O(n) for `x in r`
     with a non-int `x`. A defect here: adopt
     the official bound or case, at the altitude *Document the Common Case*
     sets, unless verification shows otherwise.
   - **Conflicts** - under the official cost model the two give different
     bounds. Presumed defect here; verify it before anything else on the page
     rests on it.
4. **Keep the presumption to the versions it covers.** It holds on 3.15.0 and
   later. A bound that differs on an earlier supported version is a version
   boundary, not a divergence: settle it from the source diff in *Establish
   Scope and Evidence* step 5, and give it a Version Notes entry only when a
   documented bound moved. Never read the official page back onto versions
   that predate it.
5. **Close each conflict one of three ways.**
   - Our claim was wrong: correct it to the official bound at every site *A
     Claim Lives in Several Places* lists.
   - It was a cost-model mismatch: state the added variable or assumption in
     the size-variable paragraph so the row visibly reduces to the official
     one.
   - It survived verification: keep the evidenced bound, say in one clause of
     its Notes what the official table gives, and record the divergence in
     the registry described in `testing-complexity-claims`. A page never
     differs from the official table silently, and never differs from it
     without a registry entry.

## Write the Page

Use `docs/stdlib/csv.md` as the structural reference. The rules below
describe its shape; where a rule allows a choice, choose what the csv page
did:

1. Title: `# <name> Module Complexity` or the established builtin equivalent.
2. Give a short performance-focused introduction: what the module does, what
   its unit of work is, and what it does or does not hold in memory. Two
   paragraphs at most.
3. Define every size variable in prose right after the introduction, before
   the table, in one place: "`n` is rows, `k` is the characters in one row".
   State any cost-model assumption there too, such as treating key hashing as
   O(1). A variable used by a single subsection's table may instead be defined
   in that table's Notes, as `s = sample length` is in the Sniffer rows.
   Say what the variables count - items such as lines, names, parameters and
   frames, or characters - and which operations the model prices at O(1).
   That sentence is what makes a bound scoped rather than merely loose, and
   it answers every later "you did not price the length of this string" at
   once. Give each letter one meaning across the whole page: a letter reused
   for two dimensions is a defect even when both bounds are right, and a
   lowercase and an uppercase form of the same letter are two spellings a
   reader cannot keep apart.
4. Put `## Complexity Reference` next and include a table with exactly these
   semantic columns:

   ```markdown
   | Operation | Time | Space | Notes |
   |-----------|------|-------|-------|
   ```

   Split the reference into `###` subsections, one per class or natural group
   (`### reader`, `### DictReader`, `### Dialects and field limits`,
   `### Constants and exceptions`), each with its own table. Head a subsection
   with the class name where there is one. Write the Operation cell as the
   qualified call with its signature (`csv.DictReader(f, fieldnames=None, ...)`,
   `DictWriter.writerow(rowdict)`), the qualified name for an attribute or
   constant (`DictReader.fieldnames`, `csv.QUOTE_ALL`), and for a protocol the
   operation as a reader writes it, then its dunder qualified by its own class
   (`next(dict_reader)`, `DictReader.__next__()`, iterating a `DictReader`), so
   the audit can match the name. Spell a dunder under its class's name or the
   owner spelling `RETURNED_TYPES` gives (`reader.__next__()`). The audit also
   accepts a bare dunder beneath a heading naming the class, but never one
   qualified by another class under a shared heading - beneath
   `### Lock and RLock`, `Lock.__enter__()` does not cover `RLock` - and never an
   instance alias: the page's `reader = csv.DictReader(...)` would otherwise
   let `reader.__iter__()` in the reader table cover `DictReader.__iter__`.
   Price every row, including constants and exception
   classes: reading a constant is O(1) attribute access, so say O(1) rather
   than leaving a dash, and a class whose construction does work gets that
   cost instead.
5. Follow the reference with topic sections whose headings name the subject in
   Title Case (`## Reading CSV Files`, `### Lazy vs Eager Reading`,
   `## Sniffing an Unknown Format`), not a sentence stating the claim. Each
   opens with one or two sentences saying what the cost is and why, then a
   runnable example; where the sentences would only restate the table, go
   straight to the example. Nest `###` under a `##` topic where a topic has
   several facets.
6. Close with, in this order: `## Common Patterns` where a realistic
   read-transform-write or aggregation example helps; `## Performance Best
   Practices` as a ✅ **Do** list and a ❌ **Avoid** list, each item tied to a
   cost on this page; `## Version Notes` as a bulleted list of
   `**Python 3.x+**: ...` entries, admitting only the changes *Document the
   Common Case* lists and nothing else, with `**All Python 3**: ...` for a
   caveat that holds on every one; and `## Related Modules` as
   `**[name](name.md)** - why a reader would go there`.
   Omit a closing section only when the module has nothing to put in it.
7. Cover all scoped operations at the altitude set by *Document the Common
   Case* below: one bound per operation, with its size variables defined.
   Distinguish best, average, amortized and worst only where they differ
   asymptotically and ordinary use can reach the difference; state eager versus
   lazy work, cache effects, output-sensitive terms, and version boundaries
   where they change the result on a version this project supports.
8. Add topic sections only where a non-obvious cost changes a practical
   choice. Exclude generic usage advice unrelated to complexity, and prefer no
   section to one that restates the table in sentences.
9. Include runnable examples that demonstrate the documented operation or a
   performance consequence. Write them the way the csv page does: `import` at
   the top, self-contained inputs (in memory, such as `io.StringIO` or a
   literal, where the API allows; a temporary resource the block creates and
   removes where it does not), a trailing `# O(...)` comment on the
   operations whose cost the example demonstrates (repeated calls and
   incidental setup need not each carry one), and `assert` statements that
   pin the result so the block proves something when the test suite runs it.
   Where the result is an exception, catch it, assert on its message, and
   add an `else` that raises, so a block that stops raising fails. No
   `print()` output to read by eye. Avoid huge allocations or slow
   benchmark-style examples in docs.
10. Link related operations when the comparison helps readers choose between
    different costs.

Every table row, annotation, caption, example comment, explanatory sentence,
warning, and recommendation that describes cost or behavior is a claim. Make a
claim inventory while writing; do not review only text containing `O(...)`.

## Document the Common Case

The page exists so a reader can choose between operations. Its subject is the
Big-O characteristic that governs that choice, not a full account of the CPython
code path that produced it. A row that is correct but exhaustive costs more than
it returns: it reads worse, it goes stale sooner, and every added clause is one
more claim to test.

Keep these off the page:

- **Measured constant factors.** "roughly 1,400x dearer", "some 50x", "wins by
  eight times". A ratio is a property of one machine, one input shape and one
  release. The page cannot re-run it, the reader cannot act on it, and nothing
  fails when it drifts. Where a magnitude really does drive a choice, say which
  side wins and why, not by how much; the number stays in the test that guards
  it.
- **Pathological-input costs.** An argument whose `__hash__` scans 100,000
  elements does make hashing dominate a cache hit, but pricing that into the
  cache's row teaches nothing about the cache. Document the cost the operation
  itself controls; where caller-supplied cost dominates, name it once as a
  variable (h, f, the callback) and move on.
- **Per-release micro-changes.** A version boundary earns a Version Notes entry
  on three grounds: a public API a reader would reach for was added or removed,
  a documented bound moved, or documented behavior changed - a predicate that
  starts answering differently, an argument an example on the page needs. A
  constant-factor shift does not qualify, however large and however carefully
  you measured it: a second walk over a table the release already traversed
  once, a shorter route to the same answer. Nor does an obscure member arriving
  or leaving - a flag constant, a helper nobody calls, a keyword argument no
  example uses. Neither does an implementation detail stated so precisely that
  the next release falsifies it. The measurement behind a rejected entry belongs
  in the test, where a later release breaks it loudly instead of leaving a stale
  line on the page.
- **Restated mechanism.** The C function reached, the struct field consulted,
  the order of two statements: that is evidence for the test file, not content
  for the page, unless the reader must do something differently because of it.

Apply one test to every note: would removing it change how someone uses the
operation? If not, cut it. An empty Notes cell beside a correct bound is a good
outcome, not an unfinished one.

Count the cost of keeping one honestly. A marginal clause is not one line: it is
a line, a variable in the size paragraph, a test, a review round that finds it
imprecise, and the propagation of whatever that round concludes. Compare the
finished page's notes against the reference page's - if they are markedly
denser, the difference is usually clauses that failed the removal test and were
corrected rather than cut.

A deliberately loose bound fails that test even when it is honest about being
loose. Bounding a recursive tree walk by the whole tree's metadata is true, and
tells the reader that shape does not matter - when two trees of equal entry
count differ eightfold by shape. Give the tight bound and its size variables;
"conservative" is a bound no release can ever falsify, which is the same as one
no reader can use.

## A Claim Lives in Several Places

A bound is not stated once. It appears in the Time cell and the Space cell, in
the Notes beside them, in the prose section that explains it, in the trailing
comment on the example that demonstrates it, in any Do or Avoid item resting on
it, in the Version Notes where it moves, and in the test docstring recording how
it was settled. Change one and the rest are wrong.

So when a bound changes - from your own measurement or from a review finding -
search the page and the test file for the operation's name and fix every site in
the same edit. Correcting the row alone leaves the page contradicting itself,
and each contradiction is a later finding that costs another round and another
edit. Most findings after the first round are sites missed here.

The same applies across rows. Where the cause is shared - an attribute the
module reads, a cache it consults, a helper every path calls - find that
mechanism's callers in the CPython source before writing the fix, and price them
together. A bound corrected on one row and left wrong on the four rows that
share its mechanism is the most common way a page stays wrong after review.

## Coverage Is a Claim

Use the shared public API audit as the completeness gate for the page being
written or reviewed. Run it before the claim review and again on the final page:

```bash
uv run python scripts/audit_documentation.py --page docs/stdlib/os.md --check --include-review
```

Replace the path with the actual English page. Scope by page, including submodule
APIs assigned to it (such as `os.path` in `os.md`), rather than filtering output
by a module-name prefix. The audit uses the current interpreter's versioned
Python API inventory and deduplicates aliases across the full audit. Use that
shared inventory instead of writing another `dir(module)` completeness test.
Runtime inspection and official documentation still supplement inventory gaps.

Resolve every reported miss with substantive documentation or correct an audit
classification/matching defect with a regression test. Group related APIs when
they share a bound. Do not add token mentions to obtain a pass, silently suppress
names, or treat an inspection failure or empty inventory as zero misses. A page
whose modules have no names in the official inventory (`sre_parse.md`) passes
with "no official API names checked for this page": the gate then checks nothing, and
the needs-classification list is the whole inventory the page must account for.

The gate checks name coverage, not complexity correctness. Review the scoped
unresolved/unavailable and unclassified diagnostics too; record explicit names
and reasons for intentional exclusions or platform/version limitations in the
module test rationale. A successful exit does not discharge those diagnostics.
Inspect the official inventory for relevant supported-version APIs absent from
the running interpreter; run another version only when resolving a claim about
that version. One platform's successful audit does not establish all-platform
coverage.

### Dunder Methods

A page documents its classes' dunder methods like any other API, and the audit
reports a missing one like any other miss. Only the discovery differs: the
manifests carry no dunders, so the audit reads them from each documented class
at runtime. A new module needs no registration.

A dunder counts when the class defines it, or resolves it to a definition
outside `builtins` - one it inherits from a stdlib base. What `object`,
`dict` or `Exception` supply belongs on their own pages, data such as `__doc__`,
`__dict__` or `__hash__ = None` is not a method, `__init__` and `__new__` are
priced by the constructor row, and `__annotate__` is annotation machinery. Only
classes the official inventory documents under the module, and the types in
`RETURNED_TYPES`, contribute, so a re-exported class (`csv.StringIO`) adds
nothing.

A module that hands out objects it never binds, as `csv.reader()` and
`csv.writer()` do, needs a `RETURNED_TYPES` entry: the inventory's spelling
(`csv.csvreader`), the binding of the type (`_csv.Reader`), and the owner name
the page uses (`reader`). Where nothing binds the type at all, give the qualified
name it reports for itself (`zlib.Compress`), which finds it among the loaded
classes that derive directly from `object`. A type reached through an attribute needs an entry
per inventory path, even when the paths resolve to one type:
`csv.csvreader.dialect` and `csv.csvwriter.dialect` are both `_csv.Dialect`.
Without one, the gate stays green over the type: the audit names it under
"documented types not inspected" and checks neither its methods nor its
dunders, so read that list before trusting a pass. An abstract interface
(`xml.dom.Node`'s family) or another platform's type (`select.kqueue`) belongs
there; a type this interpreter hands out does not.

Name a dunder in the row that already prices its operation, or give it a row of
its own. An inherited dunder may be named under the non-builtin class that
defines it, when the audit resolves that class: `_SimpleCData.__repr__()` covers
each simple ctypes type that inherits it. The audit also resolves an extension
type's C methods while nothing is bound under the type's name, so
`_CData.__reduce__()` covers each ctypes type that inherits it. A dunder that
refuses work is often the most useful row about it:
`reader.dialect.__reduce_ex__(protocol)` raising `TypeError` is what tells a reader the
dialect cannot be pickled or copied. A dunder added in a later release
(`DictReader.__class_getitem__`, 3.12) carries the version in its Notes, earns
a Version Notes entry only on the grounds *Document the Common Case* lists, and
stays out of the examples, which run on the oldest supported Python too.

### A Foreign Platform's Gap Is Not This Platform's Blocker

Some modules cannot be imported where the work is happening: `winreg`, `msvcrt`
and `asyncio.windows_events` on Linux, and their equivalents elsewhere. The
audit lists each under import errors, apart from inspection errors, and import
errors do not fail `--check`. A green exit therefore does not say which of two
different things an import error is, and only one of them is yours to fix.

Sort each import error into one of three classes:

- **Imports here.** The ordinary case, including your own platform's APIs. A
  miss or a failing test is a blocker.
- **Belongs to another platform.** `winreg` on Linux. Nothing you write makes
  it inspectable, and no build of this interpreter would, so it is not a
  coverage defect. Name it and its reason in the module test rationale, and
  move on.
- **Belongs to this platform but is missing from this build.** `dbm.gnu`
  without `_gdbm`. You cannot inspect it here either, so it does not block
  finishing - but it is *not* discharged, because an interpreter built with it
  would surface real misses. Record it as unresolved, under that name, and do
  not report the module's coverage as established.

So a `--check` run reporting **zero missing names** whose only import errors
are foreign-platform modules has met the coverage bar. Report it that way - "0
missing; these two modules are Windows-only and were not inspected" - rather
than letting a green exit imply they were covered. Never quote the exit status
alone as evidence: read the missing-name count and both error lists. Where a
missing-build module is among the import errors, say that the count is
provisional on that build. Any error under inspection errors - a timeout, a
binding that raises - fails the gate and is yours to fix.

What this does not license: a reachable module that fails to import is a real
failure even though the gate stays green, and an import error is never a reason
to skip reading the official inventory for that module's APIs. A page still documents the APIs its module
exposes on platforms you are not running, sourced from the official docs, with
the platform named in the row.

A full review is complete only when the scoped gate reports no missing names,
every remaining coverage diagnostic is accounted for - fixed if it imports
here, discharged if it belongs to another platform, carried as an explicit
unresolved item if this build simply lacks it - and every documented claim has
evidence.
Report API completeness and claim correctness separately. If the work is an
explicitly scoped correction, report remaining API gaps rather than describing
the whole page as reviewed. Newly documented APIs need the same claim inventory,
behavioral tests, and example verification as the existing rows.

## Test Every Claim

Use the `testing-complexity-claims` skill if available. Otherwise apply its core
contract directly:

- A module-specific `tests/test_<module>_complexity.py` covers the page's table.
- Explanatory claims beyond the table receive focused tests, preferably based on
  observable behavior rather than elapsed time.
- Claims that execution cannot settle are listed with the reason in a relevant
  test module's docstring; do not add a fake or permanently skipped test.
- Test or explicitly account for every fenced code block using the code-section
  rules below.
- Maintain a one-to-one claim inventory showing a test or an explicit
  untestable rationale for each claim.

Do not write documentation first and defer its evidence to later work.

## Test Every Code Section

Account for every fenced code block in the English page, not just blocks that
contain complexity annotations. Test each block when safely and meaningfully
possible; for a block that cannot be executed, record the block's location and
the concrete reason, such as required network access, interactive input,
deliberately incomplete names, destructive behavior, or an intentional
exception without an established marker. Translations do not need duplicate
execution because their code fences must be byte-for-byte identical to English.

Follow the isolation lessons from repository issue #7 when building or extending
a documentation-code runner:

- dedent each extracted block so fences nested in admonitions compile correctly;
- run each block independently in a subprocess with a hard timeout, a fresh
  namespace, closed stdin, and a temporary working directory;
- do not rely on text matching for unsafe or interactive calls: `breakpoint()`,
  `help()`, `pdb.set_trace()`, `sys.stdin.read()`, and `getpass.getpass()` are
  pitfalls alongside obvious `input()` calls;
- isolate or explicitly exclude process, thread, network, browser, system,
  signal, destructive filesystem, and indefinitely blocking examples;
- support intentional exceptions through an explicit convention rather than
  treating all raised exceptions as broken examples;
- report every failure with its Markdown file and fence line number, and restore
  captured output before emitting diagnostics;
- assert the expected block count or accounted-for locations so extraction
  cannot silently test nothing;
- mutation-test the runner with a known broken example and first assert that the
  mutation actually changed its target.

Execution proves only that a block does not crash; it does not prove that the
block demonstrates what its prose, comments, or output claims. Add semantic
assertions for results, exceptions, state changes, operation counts, and
complexity behavior wherever those claims can be tested. Retain claim-specific
unit tests even when a generic code-block runner also executes the example.

## Integrate the Page

1. Add the English page to the appropriate alphabetized navigation section in
   `mkdocs.yml`.
2. Run `make audit` to check live coverage without writing files; it fails
   unless every builtin, stdlib module and public API name is covered, and
   `make check` runs it. Coverage tests compare the current interpreter with
   the English documentation tree; CI runs the audit on every supported
   version, so a name only an older version has fails there. Preserve navigation targets
   for historical modules even when the current interpreter no longer has them.
3. Look for existing translations at the equivalent `docs/<locale>/...` path.
   If they exist, faithfully mirror the English change and run:

   ```bash
   uv run python scripts/validate_translations.py --update-hashes <locale>
   ```

   Never hand-edit `source_sha`. Keep fenced code byte-for-byte identical to
   English, and preserve heading levels, table shape, links, and complexity
   notation. Missing translations may continue to fall back to English.

## Verify

Run the narrowest useful checks while iterating, then finish with:

```bash
make check
```

Also inspect the final diff for:

- a scoped public API audit reporting no missing names, with every remaining
  coverage diagnostic accounted for and any unreachable-platform module named
  as such rather than left looking like a gap;
- defined size variables and bounds qualified only where the qualification
  changes a decision;
- notes that survive the removal test, carrying no measured constants,
  pathological-input pricing, or restated mechanism;
- the same section order, heading style, table layout and example shape as
  `docs/stdlib/csv.md`, checked against that page rather than against the
  pages edited most recently;
- every claim mapped to evidence;
- every row on a type the official time-complexity page covers reconciled with
  it, and each divergence that survived verification in the registry;
- every fenced code section tested or explicitly accounted for, with semantic
  assertions where execution alone is insufficient;
- alphabetized navigation and passing live coverage checks;
- translations updated where an equivalent page exists;
- no unrelated formatting or content changes.

If a claim remains unverified, describe the missing evidence and do not present
the page as complete.
