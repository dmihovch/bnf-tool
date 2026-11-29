# Diagnostics

## Implemented scope

D1 implements `format_diagnostic(diagnostic: Diagnostic) -> str` in
`src/bnf_workbench/diagnostics.py`. The formatter consumes existing diagnostic
records and source spans. The public records and exception classes retain their
existing interfaces.

The formatter returns plain text without a final newline. It reads source
context from the span's in-memory buffer. Callers own stream writes, exit
statuses, and expected-token inference.

## Display

Each heading includes the diagnostic category, severity, and message. A
diagnostic with a span includes the source display name, one-based line and
logical column, the first affected source line, and a caret underline.

```text
program.c:3:9: syntax error: unexpected token

int x = ;
        ^
Expected: <integer>, <identifier>
Found: ";"
```

The underline covers the half-open span on its first line. An empty span or a
span starting inside a line ending receives one caret. EOF appears after the
line contents, at column one of the final empty line if the source ends with a
line ending.

Source tabs expand at four-column stops. Caret alignment counts the displayed
spaces and escape sequences. Printable Unicode characters count as one display
column. Grapheme and wide-character display widths are outside D1.

Nonprintable characters in filenames, messages, expected labels, found text,
and source lines appear as visible escapes. The source line expands tabs in
place. Expected labels keep their first occurrence order and supplied spelling,
apart from control-character escaping. An empty expected tuple omits the
`Expected:` line. The `Found:` line quotes supplied raw text with double quotes
and escapes embedded quotes and backslashes. Syntax diagnostics with
`found=None` display `Found: end of input`. Other categories omit the
`Found:` line when `found=None`.

## Verification

`tests/test_diagnostics.py` adds 19 cases covering all categories and warning
display, locations and no-span headings, half-open and multiline highlights,
CRLF positions, EOF, tab and escape alignment, expected-label order, and found
text. Exact output assertions cover the final newline contract. The purity test
checks record and source preservation, empty output streams, and formatting
with file and terminal inspection calls disabled. Existing tests verify that
expected exceptions retain their diagnostic record.

A smoke check passed a frontend empty-alternative error to the formatter. It
rendered the grammar filename and the EOF caret at line 2, column 1.

The D1 worktree is based on `e03e34f`. Checks used the project virtual
environment on Python 3.12.3 with `PYTHONPATH` set to the D1 worktree's
absolute `src` path.

| Command | Result |
| --- | --- |
| `python -m pytest` | 173 passed |
| `python -m mypy` | Passed, 18 source files |
| `python -m ruff check .` | Passed |
| `python -m ruff format --check .` | Passed, 36 files |

D1 is ready for integration. CLI stream and exit-status behavior remains
assigned to C1 and later CLI tasks. Interactive presentation remains assigned
to R1 and I1. Python 3.11 execution remains part of Q1.
