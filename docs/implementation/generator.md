# Bounded random generation

## Owned concern

Implement `src/bnf_workbench/generator.py`. Public boundaries are
`generate_inputs(CompiledParser, GenerationOptions) -> tuple[str, ...]` and
`serialize_tokens(tuple[str, ...], WhitespaceMode) -> str`. Expand the shared BNF
representation, generate lexical matches with Exrex, and verify every returned
source with the real parser. No semantic validation or fuzzing framework is in
scope.

## Imported contracts

`CompiledParser.grammar` is a `ValidatedGrammar` containing the selected bare
start name, ordered rules, and `RuleAnalysis` for each rule. A syntactic rule
has ordered alternatives; each alternative has references/literals; an empty
symbol tuple is epsilon. Lexical rules have original Python regex expressions.
`parser.lexer.lexical_rules` supplies compiled regexes for validation.

`RuleAnalysis.minimum_depth` is None for unproductive rules. Otherwise it counts
maximum rule applications along the shortest terminating derivation path. A
lexical, epsilon, or literal-only rule has depth 1. A syntactic rule referencing
a lexical rule needs at least depth 2. Nullable rules derive zero tokens.

`GenerationOptions(count=1, max_depth=20, seed=None)` is already implemented and
rejects nonpositive count/depth. A seed controls both grammar choices and Exrex
sampling. `CompiledParser.parse(SourceText)` returns only on full acceptance and
raises `LexicalError` or `InputSyntaxError` for candidate rejection.

Return exactly `count` verified source strings. Expected inability to produce the
batch raises `GenerationError` with a rule or limit explanation. Never return a
partial batch or mark a rejected candidate as valid.

## Expansion and termination

1. Index rules and analysis by original name once per generation request.
2. Reject a start whose minimum depth exceeds `options.max_depth` before drawing
   random choices. Validation already rejects a nonproductive selected start.
3. Use a dedicated `random.Random(options.seed)` for the whole requested batch.
   Do not iterate unordered sets when choosing alternatives or character sets.
4. Expand rule applications using an explicit work stack, tracking remaining
   depth on each path. Rule application consumes one depth level; literals and
   epsilon do not consume an additional named-rule level.
5. Before choosing an alternative, retain only alternatives whose every
   referenced rule can terminate within the remaining child depth. An empty
   alternative emits nothing. Unproductive alternatives are never selected.
6. Choose among eligible alternatives in original order using the random source.
   Emit literal values directly and sample lexical references through Exrex.
7. Count total expansions, emitted tokens, and emitted characters independently
   of depth. A binary recursive rule can grow extensively at a shallow depth.

Use named private constants for initial safety budgets: 100 attempts per requested
result, 10,000 rule expansions per candidate, 10,000 emitted tokens per candidate,
1,000,000 emitted characters per candidate, and regex repetition range limit 20.
Check budgets before allocating or expanding beyond them. Reaching a budget can
reject a candidate and retry within the finite attempt limit. Exhaustion raises a
diagnostic naming the exhausted limit. These are internal limits, not new flags.

## Exrex integration

Use the installed Exrex 0.12.0 public `getone(expression, limit=...)` interface.
The upstream [Exrex repository](https://github.com/asciimoo/exrex) documents random
regex generation. Inspection of the pinned local source shows that getone uses
module-level Python random functions and can print unsupported-operation text.
There is no public parameter for passing an independent Random instance.

Isolate one lexical-generation call in a private adapter:

- Save the process-wide random state.
- Install the request's Random state into the process-wide generator.
- Capture Exrex stdout and stderr while generating one value with a finite limit.
- Copy the advanced random state back into the request's Random instance.
- Restore the original process-wide state in a `finally` block, including errors.
- Treat unsupported-operation output or expected unsupported-pattern exceptions
  as a `GenerationError` naming the lexical rule, without leaking captured text
  into generated stdout.

This scoped state exchange assumes the current single-threaded application.
Concurrent generation requires a separate design; do not add threads or global
monkeypatches now. Test random-state restoration on success and failure.

Validate each sampled value with the original compiled regex using `fullmatch`.
Reject empty values and values exceeding character budgets. Anchors, assertions,
and advanced Python constructs may be accepted for parsing while Exrex cannot
generate them faithfully. Provide a rule-specific generation diagnostic; do not
reject such grammar definitions solely because generation is unsupported.

Exrex's repetition `limit` bounds the sampled range of counts; it is not a total
output-size bound. A fixed huge quantifier still requires explicit character and
pattern-cost protection before materializing an excessive lexical value. Inspect
and constrain the supported generation subset or reject requests whose bounds
cannot fit the candidate budget. Do not silently truncate generated lexemes.

## Serialization and verification

In IGNORE mode, `serialize_tokens` joins lexemes with one ASCII space. In
SIGNIFICANT mode, concatenate them exactly. An empty lexeme tuple produces empty
text. Do not pretty-print, normalize token interiors, or insert ignored comments.

Create `SourceText(candidate, name="<generated>")` and call the same
`CompiledParser.parse` used for user inputs. This check is mandatory for every
candidate, including epsilon and lexical starts. Keyword collisions, longest
matches, ignored patterns, and significant-whitespace boundaries can invalidate
a syntactic derivation after serialization. Retry rejected candidates using the
finite attempt budget. Do not treat derivation success alone as acceptance.

Accumulate accepted candidates and return only after the requested batch is
complete. The CLI owns blank-line separators and stdout. Generation emits no
progress text, informational banners, or diagnostic prints.

## Required tests

Create `tests/test_generator.py`. Verify deterministic batches with equal seeds,
different seeds producing variation for a varied grammar, global random-state
restoration, lexical fullmatch checks, explicit epsilon, lexical starts, minimum
depth boundaries, left/right/mutual recursion termination, unproductive branches,
expansion and size budgets, unsupported regexes, fixed large repetitions,
keyword collisions, ignored-pattern interference, significant whitespace, and
impossible requests exhausting attempts.

Generate at least several hundred accepted samples across the example grammars
and reparse each with the production parser in the tests. Assert the exact count
and that injected parser rejections never escape as accepted strings. Include
an unproductive start rejected by validation before generation. Test `count=1`
and multi-result formatting through CLI integration separately.
