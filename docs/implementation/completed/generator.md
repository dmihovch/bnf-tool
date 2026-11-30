# Bounded random generation

## Public interface

`generate_inputs(parser, GenerationOptions(count=1, max_depth=30, seed=None,
min_depth=1, all_rules=False))`
returns a tuple of exactly `count` strings or raises `GenerationError`. The
generator verifies each candidate with the supplied `CompiledParser.parse`
using a `SourceText` named `<generated>`. A failed request raises before any
of the accepted samples can be returned to the CLI or REPL.

`serialize_tokens(lexemes, whitespace)` joins lexemes with one ASCII space in
ignore mode and concatenates them in significant mode. It preserves characters
inside lexemes. An empty tuple serializes to empty text.

## Expansion and sampling

- The generator indexes V1 minimum depths and BNF rules by original name.
  It rejects a depth smaller than the selected start's minimum before
  initializing randomness.
- A work stack visits symbols in source order. At each syntactic rule it
  selects from alternatives whose references can all terminate within the
  remaining path depth. Each named application, including
  a lexical rule or epsilon production, consumes one level. Epsilon emits
  zero lexemes.
- An iterative, request-local analysis caches the maximum terminating depth
  and potentially visible rule names for reachable rule/depth pairs. Rule names
  use bit sets during expansion. The analysis uses validated minimum depths to
  exclude nonterminating alternatives.
- Each candidate draws a depth allowance from the upper half of the attainable
  range, bounded below by the requested minimum and the start's minimum. One
  randomly chosen child path is guided toward that depth. Alternative and
  child selection use the request's random stream.
- Minimum-depth requests cap at the deepest derivation allowed by the maximum
  and the rule expansion budget. Finite grammars accept oversized requests.
  A maximum below the start's minimum remains an error.
- All-rules mode prefers alternatives that can reach more unvisited rules.
  Each first occurrence must produce visible text. A postorder traversal of
  the production parse tree verifies minimum and maximum depth and coverage
  of every declared rule. Coverage requires a printable, non-whitespace token
  descendant; lexical rules use their own token. Epsilon, ignored text,
  whitespace-only leaves, and discarded ambiguous derivations do not count.
  Coverage applies separately to every requested case and covers named rules,
  not every alternative.
- A request-local `Random` controls both alternative selection and Exrex 0.12.0
  sampling. Equal seeds reproduce full batches with equal grammar, options
  and dependency versions.
- The Exrex adapter exchanges random state for one call to `getone`, captures
  both output streams, advances the request state, and restores the process
  state on success or failure. The adapter assumes single-threaded use.
- The generator checks each sampled lexeme against the production lexer's
  compiled regex using `fullmatch` and requires a nonempty value.
- Regex preflight bounds the supported Exrex operations before allocation.
  It accounts for concatenation, alternation, bounded sampling of repetitions,
  class construction, captures and backreference length. Exrex supports
  literal and wildcard operations, its defined categories and character
  classes, and sampling with zero-width anchors. Python assertions,
  conditionals, atomic groups and possessive quantifiers may compile for
  parsing and receive a generator diagnostic when selected.

## Limits and diagnostics

| Boundary | Limit |
| --- | --- |
| Candidate attempts | 100 per requested result |
| Named rule applications | 10,000 per candidate |
| Emitted lexemes | 10,000 per candidate |
| Serialized characters, including inserted spaces | 1,000,000 per candidate |
| Regex sampling work | 2,000,000 units per candidate |
| Regex repetition range | Up to 20 possible counts, starting at the regex minimum |

Regex preflight uses conservative upper bounds for sampled length and work.
A fixed giant repetition, repeated zero-width operation or large character
range can fail before Exrex runs. The generator tries fresh expansions after
budget failures, unsupported or invalid samples, and production lexical or
syntax rejections.

| Diagnostic code | Condition |
| --- | --- |
| `generation.max_depth` | The start requires more rule levels than requested. |
| `generation.depth_verification` | The parsed tree or selected production cannot satisfy the capped depth requirement. |
| `generation.rule_coverage` | A declared rule cannot produce visible text in the selected start/depth, or bounded attempts fail visible coverage. |
| `generation.expansion_limit`, `generation.token_limit`, `generation.character_limit`, `generation.regex_work_limit` | The candidate exceeds a named resource budget. |
| `generation.unsupported_regex` | Preflight or Exrex cannot handle the selected lexical pattern. |
| `generation.invalid_lexeme` | Exrex returns an empty or nonmatching value. |
| `generation.attempt_limit` | The final attempt failed production lexer or parser verification. |

An exhausted result reports its position in the batch and the final rejection
reason. Preflight and sampling failures retain the lexical rule name and
regex span. An attempt limit after parser rejection uses the start rule's
grammar span. The generator writes no output.

## Verification

Initial base `06c83186841d8f47622d25d507bb96e2b63838ee`.
Accepted P1 base `58f5a3eeb112f0fd1a515ad9e69aba7cd38e4ff9`.

| Command | Interpreter | Result |
| --- | --- | --- |
| `python -m pytest` | Project `.venv`, Python 3.12.3 | 371 passed, including 40 generator tests |
| `python -m mypy` | Project `.venv`, Python 3.12.3 | No issues in 23 source files |
| `python -m ruff check .` | Project `.venv`, Python 3.12.3 | Passed |
| `python -m ruff format --check .` | Project `.venv`, Python 3.12.3 | 41 files already formatted |
| `python -m pytest` | Project `.venv/py311`, Python 3.11.14 | 371 passed |

Tests reparse 150 generated strings from each of `arithmetic.bnf`,
`declarations.bnf`, and `simple_c.bnf` with the production parser. Other cases
cover seeded batches, random-state restoration, the depth boundary, a
1,200-rule derivation, recursive grammars, unproductive branches, epsilon,
lexical starts, allocator bounds, an unsupported regex accepted by the parser,
keyword collisions, ignored patterns, significant whitespace and rejected
batches.

## Depth and coverage extension verification

Behavioral tests check recursive depth diversity, exact minimum/maximum bounds,
capping oversized requests for finite and lexical-start grammars, nullable rule
coverage, per-case coverage of every example rule, seeded reproducibility,
unreachable and unproductive rules, incompatible alternatives, whitespace-only
rules, ignored text, and ambiguity resolution. CLI and REPL tests verify the
same generation controls and short aliases through production generation.

The extension checks ran in the project `.venv` on Python 3.12.3:

| Command | Result |
| --- | --- |
| `python -m pytest` | 529 passed, including 61 generator cases |
| `python -m mypy` | Strict check passed for 26 source files |
| `python -m ruff check .` | Passed |
| `python -m ruff format --check .` | Passed, 48 files |

A separate production run generated and verified 60 all-rules C-like cases
across 20 seeds. The extension has no unresolved check failures.

## Limits outside the delivered behavior

Generation uses at most 100 candidate attempts per case. Coverage guidance does
not exhaustively search all derivations. A feasible request can exhaust attempts
because of lexer conflicts, ambiguity, resource limits, or randomized choices.
Concurrent generation remains outside the single-threaded design.
