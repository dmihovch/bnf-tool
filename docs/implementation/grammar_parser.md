# Traditional BNF frontend

## Owned concern

Implement `src/bnf_workbench/grammar_parser.py`. Public functions are
`parse_grammar(SourceText) -> Grammar` and `load_grammar(Path) -> Grammar`.
Implement strict BNF scanning, structural parsing, decoded literals, regex
delimiters, directives, and source spans. Semantic name resolution, productivity,
and regex compilation belong to `grammar.validate_grammar`.

Use the standard library. Do not accept Lark syntax as an alternative grammar
language or use text replacement to translate BNF directly into backend syntax.

## Shared records

Import `SourceText`, `SourcePosition`, and `SourceSpan` for original grammar
locations. Import `Grammar`, `SyntacticRule`, `LexicalRule`, `Alternative`,
`SymbolReference`, `Literal`, `RegexPattern`, and `WhitespaceMode` from `grammar`.
Import `GrammarError`, `OperationalError`, and diagnostic records for failures.

`Grammar.rules` preserves the mixed order of rule kinds. Keep duplicate names in
the tuple for semantic validation. Store bare original names without `<` and `>`.
Syntactic symbols are references or decoded literals. Empty symbol tuples encode
explicit epsilon; lexical regex definitions are separate `LexicalRule` records.
Ignored patterns are `RegexPattern` records in directive order.

## Scanner

Use an index-based scanner with explicit normal, single-quoted, double-quoted,
regex, and comment states. Retain start/end offsets for scanner items. A single
regular expression or line splitting cannot distinguish delimiters inside
quoted terminals, regexes, and comments reliably.

Recognize `<name>`, `::=`, `|`, single/double-quoted literals, regex literals,
bare `E`, `ε`, `%whitespace`, `%ignore`, comments, and grammar whitespace.
Rule names follow `[A-Za-z_][A-Za-z0-9_-]*` and are case-sensitive. Recognize
epsilon as a complete grammar item, not as a prefix of arbitrary bare text.

A `#` outside a literal or regex starts a comment ending at the next logical
line break. Inside literals and regexes it is ordinary text. `|`, `::=`, angle
brackets, and EBNF metacharacters inside those protected contexts are ordinary
content. Reject bare `*`, `+`, `?`, grouping parentheses, and unsupported items
outside protected contexts with an unsupported-BNF diagnostic.

Decode only the quoted-terminal escapes `\\`, `\"`, `\'`, `\n`, `\t`, and `\r`.
Both quote escapes are accepted in both quote styles. Reject unknown escapes,
trailing backslashes, raw line breaks in quoted terminals, and unterminated
quotes with a span starting at the offending escape or opening quote. A decoded
empty terminal is rejected with an instruction to use explicit epsilon.

For regexes, remove outer slashes and convert the delimiter escape `\/` to `/`.
Preserve all other backslashes for Python `re`; do not apply the quoted-string
decoder or Python `unicode_escape`. Use backslash parity when deciding whether
a slash ends the regex. Slashes in character classes still require delimiter
escaping. Regex syntax errors belong to semantic validation; unterminated
delimiters belong here. Use escaped `\n` for regex newlines, rather than raw
grammar-line breaks inside a regex literal.

## Production parsing

1. Require a valid rule name followed by `::=` to start a definition.
2. Collect alternatives as ordered symbol sequences until the next definition,
   a directive, or EOF. Recognize a new definition only when the item sequence
   is a valid `<name>` followed by `::=` outside protected contexts.
3. Treat grammar line breaks as whitespace. Both `|` continuation lines and
   symbol-sequence continuation lines belong to the current rule.
4. A right-hand side consisting of exactly one regex becomes `LexicalRule`.
   Reject any combination of regex, another symbol, or another alternative.
5. Epsilon must be the sole item in an alternative. Normalize both spellings to
   an empty symbol tuple while retaining its spelling's source span.
6. Reject leading, trailing, or consecutive `|` creating an implicit empty
   alternative. Require explicit `E` or `ε` instead.
7. Retain spans covering whole rules, alternatives, individual references,
   quoted literals, and regex literals. Comments outside these items do not
   become symbols.

Blank lines and indentation have no production semantics. Do not join adjacent
quoted terminals or infer optional/repeated productions. Rule duplicates are
structurally allowed here and rejected by the validator.

## Directives

`%whitespace ignore` is the default; `%whitespace significant` disables automatic
input whitespace skipping. Accept repeated identical whitespace directives and
reject conflicting ones at the later directive. `%ignore /pattern/` appends one
input pattern. Both directives occupy a logical grammar line, with an optional
trailing comment. Reject extra arguments, missing arguments, and unknown
directives. A directive ends the preceding production and cannot be inserted
inside one alternative. Preserve each ignored pattern's source span.

## File boundary

`load_grammar` opens UTF-8 text with `newline=""` in a context manager, constructs
`SourceText(text, name=str(path))`, and invokes the frontend. Catch only expected
filesystem and Unicode decoding failures and raise `OperationalError` with the
path. Empty files yield an empty parsed Grammar; semantic validation reports no
start. Never catch an arbitrary Exception as a grammar syntax failure.

## Required tests

Extend `tests/test_grammar.py` or add `tests/test_grammar_parser.py`. Cover ordinary
and multiline productions, symbol continuation, multiple definitions on one
line, forward references, preserved duplicates, both epsilon spellings, literal
`"E"`/`"ε"`, both quote styles and all supported escapes, protected `#`/`|`/`::=`,
regex slash escaping, regex backslash parity, hyphenated/underscored names,
directives before/between/after definitions, comments, LF/CRLF coordinates,
regex-symbol mixing, implicit empty alternatives, mixed epsilon, invalid names,
EBNF rejection, unknown directives, unterminated items, and empty literals.

Test missing files, invalid UTF-8, preserved original line endings, and source
labels through `load_grammar`. Do not require a functioning Earley parser or
input lexer for frontend tests.
