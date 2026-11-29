# Source coordinates

## Behavior

`SourceText` stores decoded source text and a display name without normalizing
whitespace or line endings. It builds a private tuple of logical line starts
during construction. The tuple is excluded from initialization, representation,
equality, and hashing.

`SourceText.position_at(offset)` maps every offset from zero through
`len(text)`, including EOF, to a `SourcePosition`. `SourceText.line_text(line)`
returns a one-based logical line without its line-ending sequence.

`SourcePosition` stores a zero-based Python string offset and one-based line and
column numbers. It rejects negative offsets and nonpositive line or column
numbers. `SourceSpan` stores one source buffer and a half-open pair of positions.
It accepts empty spans and rejects reversed offsets or endpoints past EOF.

## Coordinate rules

- Python string code points count as individual offset and column units.
- Tabs and combining code points each advance the column by one.
- LF, bare CR, and CRLF each end one logical line. CRLF occupies two offsets.
- An offset between CR and LF belongs to the preceding line.
- A trailing line ending creates an empty final logical line. EOF on that line
  has column one.
- Empty text contains one empty logical line.
- Source names remain display strings. This module does not resolve paths.

## Indexing

`SourceText` finds line endings with `\r\n|\r|\n` and stores offset zero plus
the offset after each ending. `position_at` uses `bisect_right` to find the last
line start not greater than the requested offset. `line_text` slices the source
buffer and removes the preceding CR when the line ending is CRLF.

## Failures and scope

`position_at` raises `ValueError` for offsets outside `0..len(text)`.
`line_text` raises `ValueError` for line numbers outside the existing logical
lines. `SourceText` performs no filesystem I/O, grammar interpretation,
tokenization, or diagnostic rendering.

## Verification

`tests/test_source.py` covers empty and unterminated text, ASCII, Unicode,
combining code points, tabs, LF, bare CR, CRLF, consecutive empty lines,
trailing line endings, offsets within CRLF, EOF, invalid bounds, span behavior,
and the frozen record contract.

The S1 integration checkpoint passed `python -m pytest` with 68 tests,
`python -m mypy`, `python -m ruff check .`, and
`python -m ruff format --check .` in `.venv` on Python 3.12.3. The implementation
plan records the integration state and evidence.
