# Grammar representation and validation

## Owned concern

Implement semantic validation and fixed-point analysis in
`src/bnf_workbench/grammar.py`. The records already exist. `validate_grammar`
remains a stub. BNF scanning belongs to `grammar_parser.py`; input matching belongs
to `lexer.py`. This module does not import Lark, Prompt Toolkit, or Exrex.

## Required input and output

`Grammar` contains its original `SourceText`, a tuple of syntactic and lexical
rules in mixed declaration order, a whitespace mode, and ordered ignored regex
patterns. A `SymbolReference` has a bare case-sensitive name and a grammar span.
A `Literal` has decoded nonempty text and a span including quotes. An
`Alternative` contains an ordered tuple of these symbols; an empty tuple means
the frontend encountered explicit `E` or `ε`.

`SyntacticRule(name, alternatives, span)` defines one or more alternatives.
`LexicalRule(name, RegexPattern(expression, span), span)` defines one regex.
The parser preserves duplicate definitions; validation reports the second one.

`validate_grammar(grammar, *, start_symbol=None)` returns
`ValidatedGrammar(grammar, normalized_start, analysis, warnings)`. Analysis is a
tuple of `RuleAnalysis(name, is_nullable, minimum_depth)` in declaration order.
Minimum depth is None for an unproductive rule. Warnings contain structured
`Diagnostic` records. Expected failures raise `GrammarError` with source spans.

## Validation order

1. Build a name index while preserving declaration order. Validate rule names
   against `[A-Za-z_][A-Za-z0-9_-]*`. Reject duplicate definitions at the later
   rule and cite the earlier position in the explanation where useful.
2. Validate record structure: syntactic rules need alternatives; literal values
   are nonempty; symbol references and alternative spans belong to this grammar.
   The public model is typed, but callers can construct semantically invalid
   records without using the frontend.
3. Resolve every reference against the complete index, including forward
   references. Report the original reference span for an undefined name.
4. Compile lexical and ignored regexes with Python `re` and no implicit flags.
   Translate `re.error` into `grammar.invalid_regex` at the pattern span.
5. Reject patterns capable of zero-character lexical matches. Include empty
   patterns, optional-only patterns, anchors, and context-dependent lookarounds.
6. Select and normalize the start symbol, then calculate analysis and warnings.

The regex progress implementation must not claim `pattern.match("") is None`
proves progress. `(?=a)` is zero-width only in a nonempty context. Investigate a
minimum-consumed-width analysis with explicit Python-version coverage; isolate
any unavoidable regex-parser inspection behind one private implementation seam.
Do not add a second regex engine. The lexer must also reject an actual
zero-length match at runtime. Regexes consuming characters around assertions must
remain usable when their minimum consumed width is positive.

Validation may recompile regexes that the lexer later compiles into its reusable
configuration. Do not add a global compilation cache or backend state to the
shared grammar model solely to avoid this load-time work.

## Start selection

Accept a bare rule name or exactly one matching pair of angle brackets, with
outer command-argument whitespace trimmed. Reject malformed names and missing
symbols with `grammar.invalid_start`. Preserve case. Explicit starts may select
syntactic or lexical rules.

Without an override, choose the first syntactic rule. Earlier lexical rules do
not affect that selection. A lexical-only grammar without an override has no
default start and fails with a diagnostic requesting `--start`.

## Fixed-point analyses

Calculate facts over named references without recursive Python traversal:

- Lexical rules are nonnullable with minimum depth 1 after progress validation.
- A syntactic rule is nullable if any alternative consists entirely of nullable
  references and contains no literal. Empty alternatives are nullable.
- A syntactic alternative is productive when every referenced rule has a known
  finite minimum depth. Literals need no rule application.
- Its candidate depth is `1 + max(referenced minimum depths, default=0)`.
- A rule's minimum depth is the minimum candidate among productive alternatives.
  Iterate until no value changes. Cycles without a terminating alternative
  remain unproductive; cycles with a base case obtain finite values.

Reject the selected start only if it has no finite derivation. Do not reject
left recursion, mutual recursion, ambiguity, nullable rules, or unproductive
rules that cannot prevent the chosen start from terminating. Add unreachable
rule warnings using graph reachability from the selected start. Do not compute
FIRST/FOLLOW sets, LL(1) tables, or ambiguity analysis.

## Errors and tests

Return one useful error per validation call. Use codes for duplicate names,
undefined symbols, invalid regexes, zero-length regexes, invalid starts, and
nonproductive starts. Preserve user BNF names and exact source positions.

Extend `tests/test_grammar.py` with forward references, duplicate definitions,
case-sensitive names, hyphen/underscore names, lexical default-start exclusion,
both override forms, lexical-only starts, no-start grammars, invalid patterns,
`a*`, `(?=a)`, `(?<=a)`, nullable/mutually recursive cycles, left recursion with a
base case, ambiguous productive grammars, unreachable warnings, and nonproductive
selected starts. Assert minimum depths for epsilon, lexical, literal-only, and
nested rules; a rule referencing a lexical rule has minimum depth at least 2.

For grammar-level productivity, treat nonzero-width regex tokens as lexical
leaves. Exhaustive regex-language satisfiability and lexer-conflict analysis are
outside this validation pass; generation must handle exhausted retries safely.
