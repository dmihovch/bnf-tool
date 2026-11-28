# Diagnostics

## Owned concern

Implement `src/bnf_workbench/diagnostics.py`. The diagnostic records, categories,
severities, and expected exception classes already exist. Implement
`format_diagnostic` as a pure plain-text formatter. Grammar interpretation,
expected-token inference, stream routing, and exit statuses belong to callers.

## Boundary contracts

`Diagnostic` contains a stable dotted `code`, `DiagnosticCategory`, message,
severity, optional source span, ordered expected-token labels, and optional raw
found text. Its messages contain original BNF names, never Lark identifiers.
Examples of categories are grammar, lexical, syntax, operational, and generation.

`SourceSpan` provides original source text, its display name, and one-based
coordinates. Offsets are half-open and count Unicode code points. `line_text`
returns a line without its ending. Zero-width spans identify EOF or epsilon.

`WorkbenchError` and its subclasses retain exactly one diagnostic. Domain modules
raise these errors without printing. The CLI translates grammar errors to status
2, lexical/syntax errors to 1, and generation/operational errors to 3. A warning
does not raise an exception and does not change success status.

## Formatting behavior

With a span, use this layout:

```text
program.c:3:9: syntax error: unexpected token

int x = ;
        ^
Expected: <integer>, <identifier>
Found: ";"
```

Use the category and severity to distinguish `grammar error`, `lexical error`,
`syntax error`, `generation error`, `operational error`, and warnings. A message
without a span still includes category, severity, and explanation. Do not invent
a line number for a missing file.

Render the start line and underline at least one position. For a span crossing
multiple lines, underline only the remainder of its first line. An EOF span uses
one caret immediately after the line contents. A final empty line can therefore
display an empty source line and a column-one caret.

Expected labels arrive preformatted as `<name>` or quoted literal labels. Preserve
their order, removing duplicates if a producer has not already done so. Quote
found raw text using escaped double quotes, with `\n`, `\r`, and `\t` rendered
as visible escapes. `found=None` in a syntax diagnostic means end of input; the
formatter must not confuse it with the raw empty string. Operational and grammar
diagnostics with no found value omit the Found line.

Logical columns count tabs as one. For display, expand tabs to a fixed documented
tab stop, such as 4, and calculate caret indentation from the expanded prefix of
the actual source line. Escape other terminal control characters in source and
message display so user text cannot inject terminal commands. Keep caret display
consistent with any escaping. Full grapheme-width typography is outside scope.

Return the complete string without a trailing newline. Do not add color,
terminal detection, stream writes, logging, or traceback text.

## Diagnostic codes

Producers own the code namespace for their concern. Use descriptive stable
values, including `grammar.undefined_symbol`, `grammar.duplicate_rule`,
`grammar.invalid_regex`, `grammar.nonproductive_start`, `lexical.unrecognized`,
`lexical.zero_length_match`, `syntax.unexpected_token`, `syntax.unexpected_eof`,
`generation.limit_exhausted`, and `operational.read_failed`.

Tests should assert codes and structured fields when validating producers.
Reserve full-string assertions for formatter behavior and CLI output contracts.

## Required tests

Create `tests/test_diagnostics.py`. Cover each category, warnings, filename labels,
no-span failures, single and multiline highlights, EOF on an ordinary and empty
final line, tabs before a caret, raw control characters, escaped found values,
expected-label order, empty expected tuples, and no trailing newline.

Verify formatting does not mutate the diagnostic, print to either stream, inspect
the filesystem, or require terminal initialization. Existing exception retention
tests must remain valid. Unexpected formatter programming failures must not be
silently converted into unrelated grammar errors.
