# Independent deterministic lexer

## Owned concern

Implement `src/bnf_workbench/lexer.py`. Public boundaries are
`compile_lexer(ValidatedGrammar) -> LexerSpecification` and
`tokenize(SourceText, LexerSpecification) -> tuple[Token, ...]`. This module
classifies the complete original input without parser state. It does not import
Lark or inspect expected terminals.

## Contracts required from other modules

The validated grammar has unique names, resolved references, nonempty decoded
literals, valid lexical/ignored regexes, and a selected productive start. Rules
retain original mixed declaration order. Literal symbols occur in syntactic
alternatives; lexical definitions are separate rules. Whitespace defaults to
IGNORE; SIGNIFICANT disables automatic space, tab, CR, and LF skipping.

Source positions count Python characters with one-based lines and columns.
Retain the exact original `SourceText` in each span. Obtain coordinates through
`SourceText.position_at` or an equivalent tested index using the same rules.

Token identities are `LiteralCategory(value)` and `LexicalCategory(rule_name)`.
`Token(category, lexeme, span)` must have a nonempty lexeme equal to its original
source slice. Literal identity is decoded terminal text; lexical identity is
the original bare rule name. Return immutable tuples, not Lark tokens.

## Compilation

1. Visit every syntactic rule, alternative, and symbol in declaration order.
   Collect each distinct decoded literal once in first-appearance order.
2. Visit lexical rules in mixed rule declaration order. Compile each expression
   using `re.compile` with no implicit flags. Keep `CompiledLexicalRule(name,
   pattern)` records in that order.
3. Compile ignored patterns in directive order with the same regex semantics.
4. Return a `LexerSpecification` containing the literal tuple, lexical tuple,
   ignored pattern tuple, and whitespace mode.

Include all definitions, including rules unreachable from the selected start.
Otherwise changing the start could change lexical meaning. Runtime literal
matching can use `str.startswith`; no need to convert literals into regexes.
Do not reinterpret escapes or enable regex flags that the frontend did not
specify. Known invalid patterns raise `GrammarError` at grammar source spans.

## Boundary matching algorithm

At offset zero and after every consumed segment:

1. Try all ignored patterns at the current original-string offset. Select the
   longest returned match. An equal-length ignored tie uses declaration order.
   Advance over it without emitting a token, then repeat boundary processing.
2. If no ignored pattern matches and automatic whitespace is enabled, skip the
   run of space, tab, CR, or LF and repeat. No other Unicode whitespace is
   implicitly ignored. Explicit ignore patterns may consume broader sets.
3. At EOF, finish. Otherwise try every literal and lexical pattern at this
   offset. Regex matching uses `pattern.match(source.text, offset)`, not a slice,
   so anchors and lookbehind see the original context.
4. Compare lengths of the matches returned by Python. The greatest length wins.
   Equal-length literal/regex ties go to the literal. Equal-length regex ties
   go to the earliest declared lexical rule.
5. Emit the original slice with its selected category and full start/end span.
   Advance by the matched length and repeat.
6. With no matching token, raise one `LexicalError` at the current character.

Ignored patterns take precedence at boundaries, including patterns that begin
with whitespace. They never interrupt a token already selected and consumed.
For significant whitespace, step 2 is disabled; step 1 remains enabled.

Python alternation is ordered within a single regex. `/a|ab/` can return `a` at
the start of `ab`; do not search alternate branches to invent a longer match.
Longest matching compares returned matches across definitions. Document this
behavior in user syntax documentation when this module is completed.

Any actual zero-length match from a lexical or ignored pattern must fail with
`lexical.zero_length_match`, naming the offending definition. This runtime guard
is required even after grammar validation and must precede offset advancement.
Never loop on empty ignored matches. Pattern compilation and progress analysis
do not justify removing this safeguard.

## Metadata and error behavior

Record starting/ending offsets, lines, and columns through `SourceSpan`. Multiline
tokens, comments, and whitespace retain their original characters and line
endings. `"hello world"` remains one token when a regex matches the full string.
Whitespace is skipped at boundaries only; `1 0` remains two integer tokens.

`tokenize` eagerly builds the full token tuple. If any position fails, raise and
return no partial token stream. A lexical error later in a source is found before
the parser can reject an earlier token. Do not add error recovery or diagnostics
printing here. Include an unrecognized character's raw value in `found`.

## Required tests

Create `tests/test_lexer.py` using small validated grammars. Cover `int x = 10;`,
`int x=10;`, repeated/multiline whitespace, `intx`, `integer`, `=` versus `==`,
literal/regex ties, earliest-regex ties, reversed declaration order, same literal
in multiple rules, retained quoted-string spaces, `1 0`, unknown characters,
full token slices, significant whitespace, ignored comments, comments adjacent
to tokens, longest ignored patterns, ignored-pattern precedence over tokens,
inline regex flags, ordered regex alternation, and CRLF/Unicode positions.

Inject a compiled zero-width lexical or ignored pattern into a specification to
exercise the runtime guard separately from frontend validation. Include
context-dependent zero-width matches. Test end-of-input after ignored comments
and an input consisting only of ignored text. Verify changing the parser start
does not change the lexer specification or token categories.
