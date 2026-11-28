# Command-line interface

## Owned concern and current implementation

Implement command handlers in `src/bnf_workbench/cli.py`. Argument parsing,
positive-number validation, dispatch, installed `bnf`, module invocation, help,
version, and scaffold failure status are already implemented. The four handlers
`run_check`, `run_test`, `run_generate`, and `run_tree` remain stubs.

Keep exactly four primary subcommands: check, test, generate, tree. `argparse`
owns usage errors. Do not add alternate grammar syntax, output formats, color,
configuration files, plugin registration, or new commands.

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

`run_check(path, start_symbol=None)` loads and validates without testing source
or requiring parser compilation. Print `Grammar valid.`, selected `<start>`,
syntactic count, lexical count, and production count. Production count is the
sum of syntactic alternatives; lexical regex definitions are counted separately.
Write warnings to stderr. Return SUCCESS on valid grammar, including warnings.

### test

`run_test` accepts keyword-only input_path, input_text, and start_symbol. Exactly
one supplied source is allowed. No source launches run_repl and returns SUCCESS
on normal session termination. Test for `input_text is not None`, because an
empty string is an explicitly supplied input to an epsilon grammar.

A Path of `-` reads stdin until EOF. Any other Path reads a UTF-8 file using a
context manager with `newline=""`. For stdin, preserve received Python text;
do not close the process-owned stream or strip trailing newlines. Files use
their display path as SourceText.name, strings use `<string>`, and stdin uses
`<stdin>`. Do not treat '-' as a filesystem path to open.

For a supplied source, load/validate/compile the grammar once and parse the
complete source once. Print VALID on acceptance. On lexical or syntax rejection,
print INVALID to stdout, emit its diagnostic to stderr, and return INPUT_REJECTED.
Keep the rejected-result marker in this handler; generic main error handling
cannot know whether a test result should be printed. Grammar and file failures
do not print VALID or INVALID.

### generate

Load/validate/compile and call generate_inputs with the already validated
GenerationOptions. Write only the complete verified batch to stdout. Separate
multiple results with `\n\n` and terminate output with one newline. A single
epsilon output is therefore one newline. Source strings can contain newlines;
blank separators are a human presentation convention, not machine framing.

No banner, seed notice, grammar summary, Exrex warning, or progress indicator
belongs in generated stdout. Emit grammar warnings to stderr. On failed
generation, do not print an accumulated partial batch.

### tree

Require exactly one file, stdin marker, or --string input. The argument parser
already enforces this; direct API calls must reject missing/conflicting sources
as usage errors rather than launching interactive mode. Parse once and print the
concrete tree. Retain all literal punctuation and epsilon through the tree API.
Rejected tree input emits its diagnostic to stderr and returns INPUT_REJECTED;
it does not print the test command's INVALID marker or a partial tree.

## Streams, errors, and process behavior

| Condition | ExitStatus | stdout | stderr |
| --- | --- | --- | --- |
| Help/version or successful operation | 0 | Requested result | Warnings if any |
| Rejected test input | 1 | INVALID | Lexical/syntax diagnostic |
| Rejected tree input | 1 | Empty | Lexical/syntax diagnostic |
| Invalid grammar | 2 | Empty | Grammar diagnostic |
| Invalid command usage | 2 | Empty | Argparse usage and error |
| File, encoding, terminal, generation failure | 3 | Empty | Operational/generation diagnostic |
| Pending scaffold handler | 3 | Empty | Implementation notice |

The current main catches WorkbenchError and maps categories to these statuses.
Do not catch every Exception or hide programming bugs as invalid user input.
Translate expected OSError/UnicodeError at the owning I/O boundary. Preserve
standard argparse SystemExit behavior for help/version/usage. Treat direct handler
source conflicts consistently with usage status 2.

Define a deliberate Unix policy for BrokenPipeError and Ctrl+C before final
release. Handle expected interruptions at the outer CLI boundary without Python
tracebacks. Preserve the specification's four statuses unless a user authorizes
conventional signal statuses. Do not introduce a new exit code implicitly.

Extract source-reading or load/compile functions only if completed handlers
contain real duplication; do not create generic command classes or forwarding
service layers. Remove the scaffold-specific NotImplementedError catch and help
epilog only after all domain handlers have working implementations.

## Required tests

Extend `tests/test_cli.py` with subprocess tests for installed bnf and
`python -m bnf_workbench`: check summaries, file/string/stdin acceptance, empty
--string, stdin '-', alternate starts, VALID/INVALID routing, syntax and lexical
errors, missing files, invalid UTF-8, grammar failures, generation counts,
reproducible seeds, no generation contamination, concrete trees, warnings,
missing/conflicting sources, and malformed numbers/options.

Retain help/version tests outside the repository directory. Replace scaffold
notice assertions with real command acceptance tests as each handler is completed.
Never make help or version depend on loading a grammar or starting a terminal.
