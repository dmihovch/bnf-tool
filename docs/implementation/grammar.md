# Grammar representation and validation

## Public boundary

V1 implements `validate_grammar(grammar, *, start_symbol=None)` in
`src/bnf_workbench/grammar.py`. It accepts `Grammar` records from the BNF
frontend or from typed callers. A successful `ValidatedGrammar` retains the
original grammar, a normalized start name, and tuples of `RuleAnalysis` and
warning diagnostics in declaration order. See the
[grammar record contract](../contracts.md#grammar-model).

## Validation and diagnostics

Validation raises one `GrammarError` with a `grammar` category and a source span.
Checks run in this order.

1. Index rules in mixed declaration order. Names match
   `[A-Za-z_][A-Za-z0-9_-]*`. `grammar.duplicate_rule` points to the later
   declaration and reports the line and column of the first one.
2. Check record structure. Syntactic definitions require alternatives, with an
   empty symbol sequence representing epsilon. Literal terminals require nonempty
   text. All spans must refer to the original `SourceText` instance. A foreign
   span produces `grammar.invalid_span` at its enclosing record or grammar EOF.
3. Resolve all references, including forward references and references in
   unreachable rules. `grammar.undefined_symbol` points to the original
   reference and preserves its case-sensitive name.
4. Compile lexical patterns in rule order, then compile `%ignore` patterns in
   directive order, using `re.compile` with no implicit flags. Compilation
   failures produce `grammar.invalid_regex` at the pattern span.
5. Require a positive lower bound on consumed characters for each pattern.
   `grammar.zero_length_regex` points to the responsible pattern, including
   assertion-only patterns that require nonempty context such as `(?=a)` and
   `(?<=a)`. A pattern with positive width can use assertions, inline flags,
   backreferences, atomic groups, and possessive quantifiers.
6. Select the start, compute rule analysis, and report reachability warnings.

The width check uses CPython's private `re._parser` inside `_validate_patterns`.
It rejects any pattern whose computed lower bound is zero, including cases
where the engine's width calculation includes an infeasible branch. Validation
does not solve regex-language satisfiability or check conflicts between tokens.

## Start selection and rule analysis

An explicit start can name a syntactic or lexical rule. The validator trims
outer argument whitespace and removes one matching pair of angle brackets.
Names inside the brackets preserve case and spacing. The first syntactic rule
is the default. A lexical-only grammar requires an explicit start.
`grammar.invalid_start` is anchored at grammar EOF because the selection is
external to the grammar text.

The fixed-point work queue revisits a syntactic rule when one of its referenced
rules gains nullability or a better minimum depth. Lexical rules are nonnullable
with depth one. An alternative is nullable when each symbol is a nullable
reference. Epsilon is nullable, and a literal prevents its alternative from being
nullable. A productive alternative has a finite depth for every referenced rule.
Its depth is one plus the maximum referenced depth, or one when it contains no
references. Each rule receives the lowest depth among its productive
alternatives, or `None` if it has none.

`grammar.nonproductive_start` points to the selected rule when it has no finite
derivation. Recursive and ambiguous grammars are accepted when the selected
start is productive. A separate traversal follows all references from the
selected start, including references in unproductive alternatives. Each
unreachable declaration receives a `grammar.unreachable_rule` warning at its
own span, in declaration order.

## Verification

`tests/test_grammar.py` covers directly constructed records, reference resolution,
diagnostic locations, lexical and ignored regex progress, start overrides,
recursive fixed points, unreachable warnings, and a 1,200-rule chain. The tests
load and validate all three repository example grammars through `load_grammar`.

| Environment | Command | Result |
| --- | --- | --- |
| Project `.venv`, Python 3.12.3 | `python -m pytest` | 226 passed, including 72 V1 cases |
| Project `.venv`, Python 3.12.3 | `python -m mypy` | Strict check passed |
| Project `.venv`, Python 3.12.3 | `python -m ruff check .` | Passed |
| Project `.venv`, Python 3.12.3 | `python -m ruff format --check .` | Passed |
| Temporary virtual environment with the local package installed, Python 3.11.14 | `python -m pytest` | 226 passed, including the console entry point |

## Integration status

V1 is ready for integration using the existing public signatures and records.
L1 owns the lexer runtime guard against actual zero-character matches. D1 owns
diagnostic rendering, and C1 owns `bnf check` dispatch. The frontend, validation,
and diagnostics checkpoint requires those C1 and D1 implementations. No V1
verification failure remains at handoff.
