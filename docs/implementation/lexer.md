# Independent deterministic lexer

## Implemented scope

L1 implements `compile_lexer(ValidatedGrammar) -> LexerSpecification` and
`tokenize(SourceText, LexerSpecification) -> tuple[Token, ...]` in
`src/bnf_workbench/lexer.py`. L1 also owns `tests/test_lexer.py` and this guide.
The base revision is `c098061` on `codex/l1-independent-lexer`. The lexer
classifies the complete original input independently of parser state.

## Contracts required from other modules

V1 provides the validated grammar with unique names, resolved references,
nonempty decoded literals, valid lexical and ignored regexes, and a productive
start. S1 provides source positions with Unicode code-point offsets and one-based
lines and columns. The lexer retains the exact original `SourceText` in each
span and obtains coordinates from `SourceText.position_at`.

The lexer uses the existing [token contracts](../contracts.md#tokens).
`LiteralCategory(value)` contains decoded terminal text.
`LexicalCategory(rule_name)` contains the original bare rule name. Every
`Token` has a nonempty lexeme equal to the corresponding original source slice.

## Compilation

`compile_lexer` collects each distinct decoded literal in order of first
appearance across syntactic rules and alternatives. It compiles lexical rules
in declaration order and ignored patterns in directive order using `re.compile`
with no implicit flags. All rules participate, including unreachable rules.
The returned `LexerSpecification` contains the three ordered tuples and the
grammar's whitespace mode. A compilation failure raises `GrammarError` with
`grammar.invalid_regex` at the original grammar pattern span.

## Boundary matching algorithm

At offset zero and after every consumed segment:

1. The lexer tries ignored patterns at the boundary. It skips the longest
   returned match and repeats boundary processing. Declaration order resolves
   equal lengths, which advance by the same amount.
2. Automatic whitespace mode skips a run of spaces, tabs, CRs, or LFs when no
   ignored pattern matches. Significant mode uses explicit ignores and token
   definitions for whitespace.
3. At EOF, the lexer returns the accumulated tuple. At other offsets it
   compares matching literals and lexical patterns. The longest match wins.
   A literal wins a tie with a regex, and the first declared lexical rule
   wins a regex tie.
4. The lexer emits the original slice with its selected category and full span,
   then resumes at the end of the token.

Regex matching uses `pattern.match(source.text, offset)` so anchors and
lookbehind retain original context. Python alternation is ordered within an
expression. For example, `/a|ab/` returns `a` at the start of `ab`. Length
comparison uses each definition's returned match. Ignored patterns act at
boundaries, including boundaries that start with whitespace.

## Metadata and error behavior

Offsets, lines, and columns refer to the original buffer, including ignored
input and original line endings. Spaces within a matched token remain in its
lexeme. Whitespace between `1` and `0` produces two integer tokens.

`tokenize` returns tokens only after it processes the whole buffer. An
unrecognized character raises `LexicalError` with `lexical.unrecognized`, a
one-character span, and the raw character in `found`. An actual zero-width
match raises `lexical.zero_length_match` before any match is accepted at that
boundary. The diagnostic identifies the lexical rule or numbered `%ignore`
directive and points to a zero-width span. Its `found` value is the next
character or `None` at EOF.

## Verification

`tests/test_lexer.py` covers declaration and literal ordering, start
independence, token and ignore precedence, default and significant whitespace,
comments and EOF, regex flags and original-text context, and ordered alternation.
Span assertions cover CRLF, Unicode, and multiline lexemes. Failure cases cover
an unrecognized character after valid tokens, regex compilation diagnostics,
and injected context-dependent zero-width patterns at source positions and EOF.
The example test tokenizes `examples/program.c` using `examples/simple_c.bnf`.

Checks ran in the project `.venv` on Python 3.12.3.

| Command | Result |
| --- | --- |
| `python -m pytest` | 286 passed, including 32 L1 cases |
| `python -m mypy` | Strict check passed, 21 source files |
| `python -m ruff check .` | Passed |
| `python -m ruff format --check .` | Passed, 39 files |

## Integration handoff

L1 is ready for integration. All L1 checks passed. P1 owns feeding the completed
tuple to Earley and verifying lexical failure precedence through the parser.
CLI stream handling and supported-interpreter execution belong to later tasks.
