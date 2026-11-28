# Earley parser integration

## Owned concern

Implement `src/bnf_workbench/parser.py`. Public functions are
`translate_grammar(ValidatedGrammar) -> TranslatedGrammar`,
`compile_parser(ValidatedGrammar) -> CompiledParser`, and
`CompiledParser.parse(SourceText) -> ParseResult`. Own all Lark identifiers,
adapter classes, backend exceptions, and conversion into concrete-tree records.
Do not implement BNF scanning, parser-dependent lexing, or a parsing algorithm.

## Imported contracts

`ValidatedGrammar` contains the original ordered grammar, normalized selected
start, fixed-point rule analysis, and warnings. Syntactic alternatives contain
original-name references and decoded literals; an empty alternative is epsilon.
Lexical definitions are token categories, not syntactic rules.

`compile_lexer` returns a reusable `LexerSpecification`. `tokenize` returns the
complete tuple of original `Token` records or raises `LexicalError`. Tokens have
`LiteralCategory(value)` or `LexicalCategory(rule_name)`, raw lexemes, and
half-open original-input spans. This classification has already been decided
independently of Earley expectations.

Concrete output uses `RuleNode`, `TokenNode`, and `EpsilonNode` from `tree.py`.
No Lark object or generated identifier belongs in `ParseResult` or a diagnostic.
`ParseResult(source, start_symbol, tokens, tree)` represents complete acceptance.

## Translation

1. Assign deterministic syntactic names `rule_0`, `rule_1`, and so on in
   syntactic declaration order. Assign lexical token names `TOKEN_0`, etc., in
   lexical declaration order. Assign `LITERAL_0`, etc., by distinct literal
   first appearance. These namespaces are disjoint and do not encode user text.
2. Create forward and inverse maps in `ParserNames`. Wrap completed dictionaries
   as read-only mappings; do not expose mutable maps behind the frozen record.
3. Translate references according to their resolved kind. Emit generated rule
   names for syntactic references and generated terminal names for lexical ones.
4. Translate quoted literal values to their generated named terminal identifiers.
   Declare terminals through `%declare`; do not embed user regexes or unescaped
   quoted text into backend grammar definitions.
5. Emit empty right-hand-side alternatives for epsilon. Preserve all user rule
   nesting. If identical alternatives require deduplication for Lark, deduplicate
   only equivalent backend expansions; retain the original grammar for summaries.
6. For a syntactic start, set the generated corresponding rule as `start_name`.
   For a lexical start, emit a private `start: TOKEN_N` wrapper and use `start`.
   Never expose that wrapper in user trees or diagnostics.

The returned `TranslatedGrammar` contains backend text, complete maps, and its
backend start name. It contains no parser instance and performs no source parsing.

## Selected dependency interface

Lark 1.3.1 is pinned. The foundation's
`tests/test_dependency_compatibility.py` verifies Earley with pre-tokenized tuples,
left recursion, ambiguity resolution, nullable productions, metadata retention,
and rejection of trailing tokens. Run that test before changing adapter code or
upgrading Lark. The official [custom lexer example](https://lark-parser.readthedocs.io/en/stable/examples/advanced/custom_lexer.html)
describes object-stream lexing; its example uses a different parser configuration.
The local test establishes the Earley configuration required here.

The tested modern adapter subclasses `lark.lexer.Lexer`, sets
`__future_interface__ = 2`, accepts `LexerConf` at construction, and implements
`lex(lexer_state: LexerState, parser_state: object) -> Iterator[LarkToken]`.
Lark passes custom input in `lexer_state.text`. Validate that boundary with
runtime type checks because Lark's annotation models text-oriented lexer state.
Do not weaken project-wide typing, use private parser feeding APIs, or call
`parse_interactive`, which is not the selected Earley interface.

Create a per-compilation adapter class or equivalent isolated configuration so
the adapter receives this parser's name map without global mutable state. Pass
an immutable pre-tokenized input object to `Lark.parse`. The adapter emits each
supplied token exactly once, mapping its category to the generated identifier
and copying all start/end positions into the Lark token. Ignore parser_state
when selecting categories. Do not re-tokenize source in the adapter.

Build Lark with `parser="earley"`, the custom lexer, the generated start,
`ambiguity="resolve"`, `keep_all_tokens=True`, and `propagate_positions=True`.
There is no dynamic or contextual lexer and no literal token filtering.

## Parsing and tree conversion

First call the independent lexer on the entire SourceText. Then pass the full
token tuple through the adapter to Earley. Require backend full acceptance.
Translate one resolved derivation into immutable concrete nodes. Preserve
recursive productions and every token. Use the original token tuple and its
positions to recover TokenNode records rather than reconstituting source text.

For a syntactic epsilon expansion, add one EpsilonNode and a zero-width rule
span. Anchor to the next consumed/lookahead token or original EOF, accounting
for leading and trailing ignored input. Backend empty-node metadata may lack
positions; assign these using an ordered token cursor during conversion.
Nonempty rule spans cover their children. Remove only the synthetic lexical-start
wrapper. A lexical start produces a TokenNode root for exactly one accepted token.

## Failure conversion

Backend unexpected-token failures become `InputSyntaxError` with the offending
original token's span, raw lexeme, and expected labels translated through the
inverse terminal map. Unexpected EOF uses a zero-width span at `len(source.text)`.
Order expected labels by original definition/literal order, deduplicate them,
and display original lexical names and quoted literal values.

Do not expose backend generated text or traceback details as user diagnostics.
Catch specific backend input exceptions. Unexpected programming errors remain
visible to developers. A backend compilation failure for validated input is a
`GrammarError` with an explanation and original grammar location where possible;
add a regression test if translation produced unsupported backend grammar.

## Required tests

Create `tests/test_parser.py`. Cover LL(1), left and right recursion, ambiguity,
mutual recursion, nullable rules, empty input, lexical starts, both start-name
forms through validation, trailing token rejection, punctuation retention,
epsilon children/spans, user names with uppercase/hyphen/underscore, and source
metadata after comments and CRLF.

Include `<start> ::= "if" <identifier>` with a general identifier regex to verify
keyword ties; include a grammar expecting an identifier where the independent
lexer selects an equal-length keyword and require syntax rejection. Check
unrecognized later characters yield lexical errors before syntax parsing.
Test map bijection and read-only behavior, EOF labels, and absence of `rule_N`,
`TOKEN_N`, or `LITERAL_N` in rendered errors and trees. Accept the complete
`examples/program.c` against `examples/simple_c.bnf` and reject the specification's
missing-expression, joined-keyword, split-integer, and missing-semicolon inputs.
