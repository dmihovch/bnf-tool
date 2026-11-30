# Command-line interface

## Owned concern and current implementation

`src/bnf_workbench/cli.py` owns argument parsing, dispatch, output streams, and
exit statuses for the installed and module entry points. C1 implements
`run_check` and extends `tests/test_cli.py`. The C1 base revision is
`b2dd777` on `codex/c1-cli-check`. F1 supplies grammar loading, V1 supplies
validation and warnings, and D1 supplies diagnostic formatting.

The CLI exposes four primary subcommands (`check`, `test`, `generate`, and
`tree`). `argparse` owns usage errors, help, version, and option validation.
C2 implements batch `run_test` and `run_tree`. I1 adds no-source interactive
dispatch, verified generation, and the process interruption policy.

The command aliases are `c`, `t`, `g`, and `tr`. Each subparser normalizes its
alias to the full command before dispatch. All commands accept `--start`/`-r`
and `--help`/`-h`; `test` and `tree` accept `--string`/`-i`; the executable
accepts `--version`/`-v`. Long-option abbreviation is disabled.
`src/bnf_workbench/arguments.py` owns shared generation option definitions and
positive integer validation for CLI and REPL use.

## Domain contracts

Load grammar with `load_grammar(Path) -> Grammar`. Validate using
`validate_grammar(grammar, start_symbol=...) -> ValidatedGrammar`. Start names
can be bare or angle-bracketed. Default start is the first syntactic rule.
`ValidatedGrammar.warnings` carries structured nonfatal diagnostics.

`compile_parser` returns a reusable `CompiledParser` with `parse(SourceText)`.
It accepts only after full tokenization and derivation. Rejection raises
LexicalError or InputSyntaxError. A success contains an immutable concrete tree
consumed by `format_tree`. Domain errors carry Diagnostic records consumed by
`format_diagnostic`. Neither formatter prints.

`generate_inputs(parser, GenerationOptions)` returns exactly count verified
strings or raises GenerationError. `run_repl(path, start_symbol=...)` owns initial
interactive loading, subsequent commands, and reload transactions.

## Command behavior

### check

`run_check(path, start_symbol=None)` loads a UTF-8 grammar and validates the
selected start through the existing grammar APIs. A successful check prints
`Grammar valid.`, a blank line, the selected `<start>`, and counts of
syntactic rules, lexical rules, and productions to stdout. Productions count
all syntactic alternatives, including epsilon. The lexical count covers regex
definitions. The check performs only grammar loading and validation.

Warnings appear on stderr in declaration order, and a valid grammar exits
with status 0. Invalid BNF, validation errors, and invalid start selections
produce a grammar diagnostic on stderr and status 2. Unreadable or non-UTF-8
files produce an operational diagnostic on stderr and status 3. These failures
leave stdout empty.

### test

`run_test` accepts keyword-only input_path, input_text, and start_symbol. Exactly
one supplied source selects batch mode. An explicit empty string is a supplied
source and can match an epsilon production. With no source, `run_test` launches
`run_repl` with the requested start and returns status 0 on normal termination.
The REPL performs the initial grammar load in interactive mode.

A Path of `-` reads stdin until EOF. Any other Path reads a UTF-8 file using a
context manager with `newline=""`. For stdin, preserve received Python text;
do not close the process-owned stream or strip trailing newlines. Files use
their display path as SourceText.name, strings use `<string>`, and stdin uses
`<stdin>`. Do not treat '-' as a filesystem path to open.

For a supplied source, load/validate/compile the grammar once and parse the
complete source once. Print VALID on acceptance. On lexical or syntax rejection,
print INVALID to stdout, emit its diagnostic to stderr, and return INPUT_REJECTED.
Keep the rejected-result marker in this handler; generic main error handling
cannot know whether a test result should be printed. Grammar and file failures leave stdout empty. Batch grammar warnings appear on
stderr in declaration order.

### generate

`run_generate` loads, validates, and compiles the selected grammar and passes
the validated options to `generate_inputs`. The generator returns the complete
verified batch before the CLI writes it. The CLI separates results with two
newlines and appends one newline after the last result. A single epsilon
result is one newline. Source strings may contain newlines, so the separators
serve human inspection.

Generated stdout contains source and its separators. Grammar warnings and
generation errors use stderr. A failed generation leaves stdout empty.

Generation controls are `--count`/`-n` (default 1), `--max-depth`/`-d`
(default 30), `--min-depth`/`-m` (default 1), `--seed`/`-s`, and
`--all-rules`/`-a` (default disabled). The CLI forwards all controls to
`GenerationOptions`. Oversized depth requests cap in the generator; a maximum
below the start's minimum remains a generation error. Every case in all-rules
mode must cover every named rule with visible token descendants in its parsed
tree. Failed coverage returns status 3 and leaves stdout empty.

### tree

`run_tree` requires exactly one file, stdin marker, or `--string` input. Both
argparse and the direct handler report usage status 2 for missing or conflicting
sources. The handler parses once and prints the concrete tree, preserving literal
punctuation, original lexical names, and epsilon. On rejection it emits the
diagnostic to stderr, returns INPUT_REJECTED, and leaves stdout empty.

## Streams, errors, and process behavior

| Condition | ExitStatus | stdout | stderr |
| --- | --- | --- | --- |
| Help/version or successful operation | 0 | Requested result | Warnings if any |
| Rejected test input | 1 | INVALID | Lexical/syntax diagnostic |
| Rejected tree input | 1 | Empty | Lexical/syntax diagnostic |
| Invalid grammar | 2 | Empty | Grammar diagnostic |
| Invalid command usage | 2 | Empty | Argparse usage and error |
| File, encoding, terminal, generation failure | 3 | Empty | Operational/generation diagnostic |

The current main catches WorkbenchError and maps categories to these statuses.
Do not catch every Exception or hide programming bugs as invalid user input.
Translate expected OSError/UnicodeError at the owning I/O boundary. Preserve
standard argparse SystemExit behavior for help/version/usage. Treat direct handler
source conflicts consistently with usage status 2.

Both entry points share the outer `main` process boundary. A Ctrl+C that reaches
the CLI returns status 3 and prints `operational error: Interrupted.` to stderr.
The prompt editor consumes Ctrl+C during an edit and opens the next prompt.
A broken output pipe returns status 3 silently, including when a buffered write
fails during an explicit flush. Other output failures return status 3 and report
an operational error when stderr is writable.

## C1 verification

`tests/test_cli.py` runs the installed `bnf` and `python -m bnf_workbench`
outside the repository to verify help, version, and exact summaries for all
three example grammars. Additional subprocess cases verify bare and bracketed
start overrides, lexical-only grammars, warning order and stream routing,
malformed BNF, undefined rules, invalid regexes and starts, missing files,
and invalid UTF-8.

Checks ran in the project `.venv` on Python 3.12.3.

| Command | Result |
| --- | --- |
| `python -m pytest` | 303 passed, including 43 CLI cases |
| `python -m mypy` | Strict check passed, 21 source files |
| `python -m ruff check .` | Passed |
| `python -m ruff format --check .` | Passed, 39 files |

C1 integrated through [PR #9](https://github.com/dmihovch/bnf-tool/pull/9) at
`06c83186841d8f47622d25d507bb96e2b63838ee`. The coordinator reran the four
checks above on that commit in the integration worktree. C2 owns the batch
handlers. I1 owns generation, interactive dispatch, and Unix interruptions.

## C2 verification

C2 started at accepted P1 commit `58f5a3eeb112f0fd1a515ad9e69aba7cd38e4ff9`.
Its editable installation in the C2 worktree used Python 3.12.3.

| Command | Result |
| --- | --- |
| `python -m pytest` | 360 passed, including 72 CLI cases |
| `python -m mypy` | Strict check passed, 22 source files |
| `python -m ruff check .` | Passed |
| `python -m ruff format --check .` | Passed, 40 files |

The CLI cases cover both installed entry points, UTF-8 and CRLF preservation
through file, string, and stdin inputs, explicit empty strings, epsilon trees,
literal punctuation, both start-name forms, and stderr warning routing. The
rejection cases exercise unexpected tokens, original CRLF EOF positions, and
lexical errors with the source name appropriate to each input mode. Missing and
non-UTF-8 input files produce status 3. Invalid grammar and direct-handler source
conflicts produce status 2. The integration merge `1d7b126` passed all four
checks with 360 tests. C2 has no unresolved check failures.

## I1 CLI verification

The I1 CLI worktree started at `a3b3d300686e82d580b1c8791dc5bcd2bc483f5e`.
Its editable installation used Python 3.12.3.

| Command | Result |
| --- | --- |
| `python -m pytest` | 439 passed, including 84 CLI cases |
| `python -m mypy` | Strict check passed, 24 source files |
| `python -m ruff check .` | Passed |
| `python -m ruff format --check .` | Passed, 42 files |

Subprocess cases exercise both CLI entry points with seeded generation,
exact output boundaries, grammar warnings, depth and verification failures,
and a closed stdout pipe. A subprocess delivers SIGINT while reading stdin.
A Prompt Toolkit pipe session exercises no-source dispatch, start selection,
source testing, tree display, and normal exit. Initial grammar and file errors
return their documented statuses before prompting.

CLI topic head `e34e88dc776157b89594732a54ec4fca7641485b` and REPL topic head
`85f9cb2d80aacf38699ba50835cadcda97e9b487` were combined by `b472729`. The
combined test launches a no-source session with a lexical start, enables
trees, submits a source, generates two verified inputs, and quits. The
integration checkout passed all four checks again after scaffold removal,
with 449 tests, 24 mypy source files, and 42 formatted files. Q1 owns final
distribution verification. The CLI has no unresolved check failures.

## Depth controls and alias verification

Subprocess tests compare full and short commands through both installed entry
points for check, test, tree, and generation. Generation comparisons use every
short option, visible rule coverage, and oversized minimum and maximum depths.
Other cases cover short help and version options, invalid minimum depths, and
coverage failures with empty stdout.

The project `.venv` on Python 3.12.3 passed `python -m pytest` with 529 tests,
`python -m mypy` with 26 checked source files, `python -m ruff check .`, and
`python -m ruff format --check .` with 48 formatted files. The extension has no
unresolved check failures.
