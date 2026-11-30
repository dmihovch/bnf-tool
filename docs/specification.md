# BNF Workbench specification

## Scope

`bnf` is an offline Python 3.11+ CLI for validating traditional BNF grammars,
testing complete inputs, displaying concrete parse trees, and generating valid
inputs. Scope changes require explicit approval.

- [Usage](../USAGE.md) defines commands, aliases, options, defaults, and exit codes.
- [Architecture](architecture.md) defines module ownership and processing boundaries.
- [Contracts](contracts.md) defines shared records and invariants.

## Grammar format

Grammar files use UTF-8 and the `.bnf` extension.

```bnf
# Integer lists
<list> ::= <integer> <tail>
<tail> ::= "," <integer> <tail>
         | E
<integer> ::= /[0-9]+/
```

| Syntax | Meaning |
| --- | --- |
| `<name>` | Case-sensitive rule reference |
| `::=` | Definition |
| `\|` | Alternative |
| `"text"` or `'text'` | Literal terminal |
| `E` or `ε` | Empty alternative |
| `/pattern/` | Regex lexical definition |
| `# text` | Comment through the end of the line |

- Rule names match `[A-Za-z_][A-Za-z0-9_-]*`.
- Productions and symbol sequences may span lines. A name followed by `::=`
  starts a definition outside literals, regexes, and comments. Definitions may
  share a line; indentation and blank lines have no grammatical meaning.
- Comments may follow productions. `#` inside literals or regexes is content.
- Epsilon occupies an entire alternative. Quoted `"E"` and `"ε"` are literals.
- Empty quoted terminals and implicit empty alternatives are invalid. Use epsilon.
- Syntactic productions use recursive BNF for repetition, optionality, and
  grouping. Unquoted EBNF `*`, `+`, `?`, and grouping parentheses are invalid.
  These characters remain available inside literals and regexes.

### Escapes

Quoted terminals accept `\\`, `\"`, `\'`, `\n`, `\t`, and `\r`.
Regexes preserve Python escaping, except `\/` decodes to `/`.
Invalid terminal escapes and unterminated delimiters produce grammar errors.
Literals and regexes cannot cross a physical line ending.

## Lexical rules

A lexical definition has exactly one regex as its entire right-hand side:

```bnf
<identifier> ::= /[a-zA-Z_][a-zA-Z_0-9]*/
<integer> ::= /[0-9]+/
<string> ::= /"([^"\\]|\\.)*"/
<declaration> ::= "int" <identifier> "=" <integer> ";"
```

- Lexical references are token categories in syntactic productions.
- Regexes cannot appear inside symbol sequences or alongside alternatives.
  Define a lexical rule and reference it from those alternatives.
- Each distinct quoted terminal becomes a literal token automatically.
- Python `re` compiles lexical and ignored patterns. Zero-width patterns are
  rejected during validation; runtime checks also require progress.

### Matching

The lexer considers the entire grammar independently of parser expectations.
At each token boundary:

1. Consume the longest matching `%ignore` pattern, or skip default whitespace.
   Repeat until neither applies.
2. Choose the longest returned match among literals and lexical rules.
3. Resolve equal lengths in favor of literals, then regex declaration order.
4. Emit the token and advance. If no token matches, report a lexical error.

Regexes contribute the match returned by Python's engine. `/a|ab/` contributes
`a` for input `ab`; alternation does not maximize length within one regex.

| Input | Required tokenization |
| --- | --- |
| `int x=100;` | `"int"`, identifier `x`, `"="`, integer `100`, `";"` |
| `intx` or `integer` | One identifier when the identifier rule matches |
| `==` | One `"=="` token when both `"="` and `"=="` are declared |
| `1 0` | Two integer tokens |
| `"hello world"` | One string token with its space preserved |

Tokens retain category, original lexeme, and start/end offsets, lines, and
columns. Source buffers retain all ignored text and original line endings.

## Whitespace and ignored input

| Directive | Behavior |
| --- | --- |
| `%whitespace ignore` | Default. Skip spaces, tabs, CR, and LF between tokens. |
| `%whitespace significant` | Require whitespace to match tokens or ignored patterns. |
| `%ignore /pattern/` | Discard matching text at token boundaries in either mode. |

Directives occupy their own logical lines. Repeated identical whitespace
settings are accepted; conflicting settings and unknown directives fail.
Multiple `%ignore` patterns are allowed.

```bnf
%ignore /\/\/[^\n]*/
%ignore /\/\*[\s\S]*?\*\//
```

Ignored patterns take precedence over tokens, never interrupt matched tokens,
and emit no tokens. The lexer preserves whitespace within tokens.

## Validation and parsing

Validation precedes testing and generation. Reject:

- Invalid BNF, unsupported EBNF, malformed escapes, and unterminated delimiters.
- Undefined symbols and duplicate definitions.
- Invalid or zero-width lexical and ignored regexes.
- Invalid directives, empty terminals, and implicit empty alternatives.
- Invalid starts and selected starts without a finite derivation.

Warn about unreachable rules. Accept left recursion and ambiguity.

- Lark Earley consumes the complete, independently produced token stream through
  a custom lexer adapter. Its dynamic and contextual lexers are unused.
- Validate the adapter against the pinned Lark version.
- Bidirectional mappings keep backend identifiers private. Diagnostics and trees
  use original BNF names.
- The first syntactic rule is the default start. An explicit start may select
  either rule kind; a lexical-only grammar requires one.
- Acceptance requires full tokenization and a complete derivation from the start.
  One derivation is sufficient for ambiguous input.
- Concrete trees retain rule names, lexical values, punctuation, nesting, and
  explicit epsilon expansions.

## Interactive testing

Prompt Toolkit provides history, cursor editing, and multiline input.
[Interactive commands and keys](../USAGE.md#interactive-testing) define the
session controls.

- Check the grammar file before each test or generation request; no background
  watcher is required.
- A valid revision replaces the parser, preserves the selected start when
  possible, and reports the reload.
- An invalid or unreadable revision displays a diagnostic, preserves the previous
  state, and blocks the requested operation until a valid revision is available.

## Generation

Options, depth bounds, rule coverage, and seed guarantees follow the
[generation contract](contracts.md#generation).

- Expand the shared grammar from the selected start. Emit literals, sample
  lexical rules with Exrex, and emit no text for epsilon.
- Compute terminating depths and reachable visible rules. Restrict choices to
  terminating alternatives within the remaining depth.
- Choose an allowance in the upper half of the attainable depth range and guide
  a random branch toward it. All-rules mode prefers uncovered rules.
- Bound tokens, characters, expansions, regex repetitions, and attempts. Requests
  that exhaust these limits produce generation errors.
- Validate sampled lexemes against their original regexes. Patterns unsupported
  by Exrex remain available for parsing; generation errors identify the rule.
- Separate tokens with spaces in default whitespace mode. In significant mode,
  concatenate lexemes without inserting whitespace.
- Verify every candidate with the production lexer and parser. Check depth and
  coverage on the returned tree. Retry rejected candidates within the attempt
  limit; return a complete verified batch or an error.

## Diagnostics and terminal behavior

| Category | Failure |
| --- | --- |
| Grammar | Invalid grammar text or definitions |
| Lexical | Input cannot be tokenized |
| Syntax | Tokens cannot form a complete derivation, including unexpected EOF |

Diagnostics include a filename, line, column, source line, and position marker
when available. Input errors include encountered text or EOF and available
expected labels. Expected failures expose no Python traceback or backend identifiers.
One error per input is sufficient; automatic recovery is outside scope.

- Results use stdout; warnings and diagnostics use stderr.
- Generated stdout contains only source text.
- Plain output supports terminals, shell scripts, Makefiles, and CI. Optional
  color must preserve redirected output.
- Runtime commands require no network, browser, server, or graphical interface.

## Testing requirements

Use pytest behavioral checks for each feature.

| Area | Required coverage |
| --- | --- |
| Frontend | Alternatives, recursion, forward references, multiline definitions and sequences, epsilon, quote styles, escapes, regexes, comments, directives, and validation errors |
| Lexer | Token-boundary whitespace, multiline positions, ignored comments, keyword prefixes, longest operators, preserved token contents, unknown characters, and parser-independent choices |
| Parser | LL(1), left/right/mutual recursion, ambiguity, nullability, empty input, selected starts, and rejected trailing tokens |
| Generator | Parser acceptance, termination, depth bounds, visible coverage, epsilon, regex sampling, keyword collisions, repeatable seeds, unsupported patterns, and bounded failures |
| CLI | All commands, file/string/stdin sources, starts, aliases, streams, exit codes, missing files, and invalid arguments |
| REPL | Single/multiline input, start changes, manual/automatic reloads, invalid revisions, exit, and tree toggling |

Generate and parse several hundred inputs from the example grammars.

### Acceptance examples

[examples/simple_c.bnf](../examples/simple_c.bnf) defines the reference C-like
grammar. It must accept [examples/program.c](../examples/program.c).

```sh
bnf test examples/simple_c.bnf examples/program.c
bnf generate examples/simple_c.bnf --start expression --count 10
bnf tree examples/simple_c.bnf --start expression --string '10 + (20 - 5)'
```

Reject these inputs at the `program` start:

| Input | Failure |
| --- | --- |
| `int x = ;` | Missing expression |
| `intx = 10;` | Missing type |
| `int x = 1 0;` | Adjacent integers |
| `int main() { return 10 }` | Missing semicolon |

## Packaging and development constraints

- Preserve the `src/bnf_workbench` layout and typed Python 3.11-compatible APIs.
- Use Lark, Prompt Toolkit, Exrex, and standard-library argparse, re, and pathlib.
  Add dependencies only when existing ones cannot provide the required behavior.
- Pin dependencies to tested versions. Install them through package metadata.
- Expose `bnf` as a console script available outside the checkout.
- Keep grammar interpretation in the frontend and shared model.
- Installation and development commands are in the [README](../README.md).
- No license has been selected. Package publication requires a user request.

## Non-goals

- EBNF, grammar imports, modules, plugins, and indentation-sensitive parsing.
- Parser source generation, grammar transformations, LL(1) checks, FIRST/FOLLOW
  sets, predictive tables, general ambiguity analysis, and exhaustive parse trees.
- Compiler construction, ASTs, semantic analysis or constraints, type checking,
  symbol tables, and semantically valid program generation.
- Coverage-guided fuzzing, differential testing, compiler execution, and test-case
  minimization.
- Full-screen terminals, graphical or web interfaces, and language servers.
