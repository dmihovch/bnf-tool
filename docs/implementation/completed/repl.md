# Interactive testing and grammar reloads

## Public behavior

`run_repl(grammar_path, *, start_symbol=None)` reads a single byte snapshot,
decodes it as UTF-8 with original line endings, and parses, validates, and
compiles the grammar through the production pipeline. Initial grammar and read
failures propagate to the caller as `GrammarError` or `OperationalError`.
After a successful load, the session prints its name, grammar path, selected
start, and help hint. Grammar warnings use stderr.

Prompt Toolkit uses a multiline buffer and in-memory history. Enter submits the
full buffer, including empty input. Alt+Enter inserts a newline. Ctrl+C cancels
the edit. Ctrl+D exits even with an edit in progress. Terminal EOF also exits.
Ordinary cursor editing and history navigation use Prompt Toolkit bindings.

Source submissions run `reload_grammar` before parsing. A valid replacement
produces a reload notice and a start change notice if applicable. A rejected
revision produces a diagnostic and a skipped-submission message on stderr.
Each source tested against the current parser prints `VALID` or `INVALID` on
stdout. Input diagnostics use `<interactive>` as the source name and go to
stderr. When tree display is enabled, a valid result also prints its concrete
parse tree.

## Session state and reloads

`SessionState` stores the grammar path, last successful `CompiledParser`, its
SHA-256 digest, and the tree preference. `reload_grammar(session, *, force=False)`
reads and hashes the current file bytes. Matching bytes reuse the parser unless
`force=True`. A candidate uses the current start when it remains productive.
If that start was removed or became unproductive, normal default-start
selection applies. A lexical-only replacement without a usable preserved start
requires `:start RULE`.

The candidate replaces the parser and digest only after compilation succeeds.
On a rejected revision, the previous parser, digest, start, and tree preference
remain active in memory. Restoring the original valid bytes permits submissions
to resume immediately.

| `ReloadResult` | `is_current` | `was_reloaded` | Diagnostic |
| --- | --- | --- | --- |
| Same valid bytes | True | False | None |
| New parser committed | True | True | None |
| Invalid or unreadable bytes | False | False | One error |

## Commands

A submission whose first non-whitespace character is `:` invokes
`execute_command(session, command)`. The function returns `False` for a valid
`:quit`. Other commands return `True`. Invalid commands and argument counts
produce a message on stderr. Commands that operate on session preferences or
show help remain available during invalid on-disk revisions.

| Command | Alias | Behavior |
| --- | --- | --- |
| `:help` | `:h` | Show commands and editing bindings |
| `:start RULE` | `:s RULE` | Validate and compile the requested start from the current bytes before committing a new parser |
| `:reload` | `:r` | Force recompilation of the current revision |
| `:rules` | `:rl` | Display original rule names in declaration order |
| `:tree` | `:t` | Toggle tree display |
| `:generate [N] [OPTIONS]` | `:g [N] [OPTIONS]` | Generate a verified batch from the current grammar |
| `:quit` | `:q` | Exit the session |

`:generate` accepts an optional positive integer count and defaults to one
result. It shares option definitions with CLI generation through `arguments.py`:
`--count`/`-n`, `--max-depth`/`-d` (default 30), `--min-depth`/`-m` (default 1),
`--seed`/`-s`, and `--all-rules`/`-a`. A positional count conflicts with
`--count`. Invalid options, counts, and depths produce usage text before any
grammar reload. Oversized depth requests cap in the generator. Each all-rules
case covers every named rule with visible token descendants in its parsed tree.
It checks the current on-disk revision before calling the production
generator. An invalid revision blocks generation and preserves session state.
Grammar warnings and generation diagnostics appear on stderr. A completed
batch appears on stdout, with a blank line between results and one final
newline. The generator verifies each result through the current parser.

## Verification

R1 starts from accepted P1 revision `58f5a3eeb112f0fd1a515ad9e69aba7cd38e4ff9`.
The `tests/test_repl.py` pipe-input and dummy-output fixtures verify actual
Prompt Toolkit submissions, newline insertion, history and editing, empty input,
Ctrl+C, Ctrl+D, commands, lexical and syntax diagnostics, and concrete trees.
Reload tests cover unchanged bytes, changed bytes at the same modification time
and size, forced reload, start preservation and fallback, unreadable and invalid
revisions, and restoration. The live submission test records parser calls before,
during, and after invalid bytes are present on disk.

Checks used the R1 worktree's editable `.venv` on Python 3.12.3.

| Command | Result |
| --- | --- |
| `python -m pytest` | 358 passed, including 27 REPL cases |
| `python -m mypy` | Strict check passed for 23 source files |
| `python -m ruff check .` | Passed |
| `python -m ruff format --check .` | Passed, 41 files |

The R1 integration merge `c8a4b13` passed the same checks in the integration
worktree with 387 tests, 23 mypy source files, and 41 formatted files.

## I1 verification

I1 starts from shared base `a3b3d300686e82d580b1c8791dc5bcd2bc483f5e`.
The generation tests cover default and explicit counts, invalid arguments,
grammar warnings, generation diagnostics, stale-revision rejection, recovery
with different valid bytes, and reparsing the complete batch. A pipe-input
case submits source text before and after `:generate` in one session.

Checks used the I1 REPL worktree's editable `.venv` on Python 3.12.3.

| Command | Result |
| --- | --- |
| `python -m pytest` | 437 passed, including 37 REPL cases |
| `python -m mypy` | Strict check passed for 24 source files |
| `python -m ruff check .` | Passed |
| `python -m ruff format --check .` | Passed, 42 files |

I1 REPL head `85f9cb2d80aacf38699ba50835cadcda97e9b487` passed all topic
checks. The combined I1 checkpoint passed 449 tests, strict mypy, and both
Ruff checks. Its no-source CLI session tests source, trees, and generation
in one prompt session.

## Generation controls and alias verification

Tests compare each interactive alias with its full command's output, return
value, and session preferences. Generation tests compare full CLI-style options
with short flags and the positional count, verify depth capping and seeded
batches, and reject invalid controls before reading a stale grammar. A live
Prompt Toolkit session runs short help, rules, tree, generation, and quit
commands around a source submission.

The project `.venv` on Python 3.12.3 passed `python -m pytest` with 529 tests,
`python -m mypy` with 26 checked source files, `python -m ruff check .`, and
`python -m ruff format --check .` with 48 formatted files. The extension has no
unresolved check failures.
