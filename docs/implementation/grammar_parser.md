# Traditional BNF frontend

## Scope and interfaces

F1 implements `parse_grammar(SourceText) -> Grammar` and
`load_grammar(Path) -> Grammar` in `src/bnf_workbench/grammar_parser.py`.
The frontend uses the Python standard library and produces the existing
[grammar records](../contracts.md#grammar-model).

`parse_grammar` uses the supplied source buffer. `load_grammar` reads UTF-8 with
`newline=""`, closes the file, and passes the decoded text to `parse_grammar`
with `str(path)` as the source name. A missing or unreadable file or an invalid
UTF-8 sequence raises `OperationalError` with code `operational.read_failed`
and the path in the message. An empty file produces a grammar with zero rules.

## Scanner and productions

- The scanner reads grammar items by character offset. It distinguishes quoted
  terminals, regex literals, and comments before reading BNF delimiters.
  A `#` outside a quoted terminal or regex literal starts a comment that ends
  at LF, CRLF, bare CR, or EOF. Outside these constructs, grammar whitespace
  separates items.
- Rule names match `[A-Za-z_][A-Za-z0-9_-]*`. The grammar retains names with
  original casing and without angle brackets. The rules tuple preserves mixed
  lexical and syntactic declaration order, including duplicate names.
- A valid `<name>` followed by `::=` begins a definition. Definitions may share
  a line. Newlines can occur between the name and `::=`, before an alternative,
  or between symbols in an alternative.
- Syntactic alternatives contain references and quoted terminals. `E` and `ε`
  each produce an empty symbols tuple when used alone. Quoted forms produce
  ordinary literals. Leading, trailing, and consecutive bars that leave an
  alternative empty raise `GrammarError`.
- A right-hand side with exactly one regex produces a lexical rule. A regex
  combined with another symbol or alternative raises `GrammarError`.
- Single and double quotes accept the six terminal escapes `\\`, `\"`,
  `\'`, `\n`, `\t`, and `\r`. Unknown escapes, an incomplete escape, raw
  line breaks, and missing closing quotes raise `GrammarError`. Empty
  quoted terminals report that an empty alternative uses `E` or `ε`.
- Regexes use slash delimiters. The scanner converts `\/` to `/`, including in
  character classes, and preserves all other escape pairs. An unescaped slash
  after an even run of backslashes closes the regex. A raw line break or EOF
  before the closing slash raises `GrammarError`.
- Malformed rules and unsupported bare BNF items, including EBNF operators,
  raise `GrammarError` with a structured diagnostic and an original source span.

Rules and alternatives span their first through last items. References, quoted
terminals, epsilon items, and regex literals retain spans for their exact
spellings, including delimiters where present. Positions use the original
source buffer, including its line endings and Unicode code points. An EOF
diagnostic can use a zero-width span.

## Directives

Each directive occupies its own logical line with optional indentation and a
trailing comment. Directives end any preceding production.

- `%whitespace ignore` selects the default input whitespace mode.
  `%whitespace significant` selects significant whitespace. Identical repeated
  directives are accepted. Conflicts report the later directive's span.
- `%ignore /pattern/` appends one pattern and its span to the ordered
  `Grammar.ignored_patterns` tuple.
- Unknown directives and directives with invalid, missing, or extra arguments
  raise `GrammarError`.

## Verification

`tests/test_grammar_parser.py` covers production boundaries, recursion and
forward references, duplicate names, quoting and regex escaping, epsilon,
directives, structured errors, and source spans across LF, CRLF, and bare CR.
File tests cover original line endings, display paths, missing files, invalid
UTF-8, and structure errors. Example tests load the repository's
`arithmetic.bnf`, `declarations.bnf`, and `simple_c.bnf` through
`load_grammar`.

The project virtual environment used Python 3.12.3.

| Command | Result |
| --- | --- |
| `python -m pytest` | 154 passed, including 86 frontend cases |
| `python -m mypy` | Strict check passed |
| `python -m ruff check .` | Passed |
| `python -m ruff format --check .` | Passed |

A separate loader check parsed all three example files. A CRLF copy of the
arithmetic grammar retained its original bytes and reported
`grammar.unsupported_bnf` at line 9, column 28 after an EBNF optional operator
was appended in a new rule.

## Integration status

F1 is ready for integration. The existing grammar records and public
signatures are unchanged. V1 owns name resolution, duplicate checks, regex
compilation and progress checks, start selection, and productivity. D1 owns
diagnostic rendering. The frontend, validation, and diagnostics checkpoint
requires V1, D1, and a working C1 `bnf check` handler. No frontend check failed
at handoff.
