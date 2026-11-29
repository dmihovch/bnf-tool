# Source coordinates

## Owned concern

Implement `src/bnf_workbench/source.py`. This module retains original text and
maps character offsets to logical lines and columns. It performs no filesystem
I/O, grammar interpretation, tokenization, or diagnostic rendering. Standard
library dependencies are sufficient.

The frozen records are the shared API. Their numeric bounds checks,
`SourceText.position_at`, and `SourceText.line_text` are implemented. A private
immutable line-start index is built during construction. Position lookup uses
binary search; line retrieval slices the original buffer without its ending.

## Imported and exported contracts

- `SourceText(text: str, name: str = "<string>")` contains decoded text with
  original newlines. Do not normalize tabs, Unicode, CRLF, or whitespace.
- `SourcePosition(offset: int, line: int, column: int)` uses zero-based Python
  string offsets and one-based lines and columns. Every code point, including a
  tab, advances one logical column.
- `SourceSpan(source, start, end)` uses a half-open interval. Empty spans are
  valid for epsilon and EOF. Endpoints belong to the same source object.
- `position_at(offset)` accepts every offset from 0 through `len(text)`.
- `line_text(line_number)` returns the requested logical line without its
  newline sequence. Its parameter is one-based.

Source names are opaque display strings. Never resolve them as filesystem paths.

## Indexing algorithm

1. Identify line endings with the equivalent of `\r\n|\r|\n`, in that order.
2. Record offset 0 and every offset immediately after a complete line ending as
   line starts. An empty buffer still has one logical line.
3. Locate the greatest line-start offset less than or equal to the requested
   offset. Its index plus one is the line number.
4. Calculate column as `offset - line_start + 1`.
5. A trailing newline creates a final empty logical line. EOF after that newline
   has column 1 on the final line.
6. An offset between CR and LF in a CRLF sequence belongs to the previous line;
   the new line starts after LF. CRLF counts as two characters and one break.
7. For line retrieval, end at the start of the line-ending sequence, or EOF for
   the final unterminated line.

Choose an index strategy that avoids rescanning an entire source for every token
endpoint. A private immutable line-start tuple calculated during construction is
compatible with the public frozen record. Do not add global source caches.
Keep index fields out of the constructor and source equality if added.

## Failures and resources

Negative offsets, offsets past EOF, line zero, and nonexistent line numbers raise
`ValueError` with a useful range description. These are caller mistakes, not
user grammar errors. This module does not print or raise `WorkbenchError`.
No files, sockets, terminal state, or third-party objects are owned here.

## Required tests

Create `tests/test_source.py` for the implemented methods. Cover empty text,
ordinary ASCII, Unicode code points, combining code points counted separately,
tabs, LF, bare CR, CRLF, consecutive empty lines, trailing and missing final
newlines, every offset inside a CRLF, EOF, and invalid bounds.

For `"a\r\nb\n"`, require offsets 0 -> (1,1), 1 -> (1,2), 2 -> (1,3),
3 -> (2,1), 4 -> (2,2), and 5 -> (3,1). Require line strings `"a"`, `"b"`,
and `""`. Verify offsets refer to original Python strings after non-ASCII text.

## Completion criteria

Both methods return the defined coordinates and line strings under the tests.
Existing constructors and their public field names remain compatible. Type
checking and linting pass without weakening strict project settings.
