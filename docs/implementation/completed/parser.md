# Earley parser integration

## Public behavior

`translate_grammar(ValidatedGrammar)` returns backend grammar text, the generated
start name, and read-only forward and inverse maps. Syntactic productions use
`rule_N` in syntactic declaration order. Lexical definitions use `TOKEN_N` in
lexical declaration order. Distinct decoded literals use `LITERAL_N` in order of
first appearance. The translation declares terminal names without inserting
literal text or regexes into the backend grammar. Empty alternatives produce
empty right-hand sides. Equivalent translated alternatives share one backend
expansion. The original validated grammar retains every alternative.

`compile_parser(ValidatedGrammar)` compiles the production lexer and one reusable
Earley parser with a per-parser custom lexer bound to its name maps. The optional
lexical start uses a private single-terminal production. Lark 1.3.1 receives
`parser="earley"`, `ambiguity="resolve"`, `keep_all_tokens=True`, and
`propagate_positions=True`. The custom lexer uses interface version 2 and accepts
an immutable pre-tokenized stream.

`CompiledParser.parse(SourceText)` tokenizes the entire original buffer before
calling Earley. The adapter copies token categories, lexemes, and full positions
from the production lexer. A later lexical error takes precedence over an earlier
syntax mismatch. Earley requires consumption of the full stream and selects one
derivation for ambiguous input.

A successful `ParseResult` retains the original source object, normalized start
name, and complete token tuple. Syntactic starts return a `RuleNode` with original
BNF rule names and nesting. Token leaves reuse the original `Token` records,
including punctuation. A lexical start returns its single `TokenNode` as the
root. Concrete tree conversion uses an explicit stack for recursive grammars.

An empty expansion contains one `EpsilonNode` anchored at the next token's start
or at original EOF. The enclosing empty rule has the same zero-width span. A
nonempty rule covers its first through last child. A final epsilon child at
original EOF extends its parent's span through that EOF position, including any
ignored text between the last consumed token and the anchor.

## Diagnostics

`syntax.unexpected_token` uses the offending token's original span and raw lexeme.
`syntax.unexpected_eof` uses a zero-width span at original EOF and a `None` found
value. The expected labels are deduplicated and display original lexical
definitions in declaration order, then quoted literals in first-appearance
order. A trailing token after a complete derivation can have no expected
terminal. Both diagnostics use `InputSyntaxError`. Backend grammar compilation
errors become `GrammarError` diagnostics at the selected start definition. Lark
types and identifiers stay inside the parser adapter and translation boundary.

## Verification

The worktree started at `06c83186841d8f47622d25d507bb96e2b63838ee`. These checks
used the worktree's editable installation in `.venv`, with Python 3.12.3.

| Command | Result |
| --- | --- |
| `python -m pytest tests/test_dependency_compatibility.py` | 5 passed before adapter implementation |
| `python -m pytest` | 331 passed, including 28 parser cases |
| `python -m mypy` | Strict check passed for 22 source files |
| `python -m ruff check .` | Passed |
| `python -m ruff format --check .` | 40 files already formatted |

`tests/test_parser.py` exercises read-only name maps, duplicate alternatives,
LL(1), recursion in both directions, mutual recursion, a recursive cycle,
ambiguity, nullable composition, lexical starts, and parser reuse across
independent grammars. A left-recursive case verifies 1,100 original rule
applications. The source and tree cases verify original names, token record
identity, punctuation, Unicode, comments, CRLF, and epsilon spans. The error
cases verify keyword precedence, full-input rejection, original EOF and token
spans, expected labels, and lexical error precedence.

`examples/program.c` accepts against `examples/simple_c.bnf`. Missing
expressions, joined keywords, split integers, missing semicolons, and premature
EOF reject with structured syntax diagnostics.

## Deferred work

C2 owns batch test and tree commands. G1 owns generation and parse verification.
R1 owns REPL testing, start changes, and transactional reloads. I1 owns the
remaining CLI and REPL integration. Q1 owns release and interpreter verification.
P1 has no unresolved check failures.
