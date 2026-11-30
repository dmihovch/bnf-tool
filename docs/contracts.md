# Shared data contracts

## Coordinates and ownership

`SourceText(text, name="<string>")` retains original decoded text. Files use their
display path as `name`; stdin uses `<stdin>`; REPL submissions use `<interactive>`.
No component performs newline translation or whitespace removal.

`SourcePosition(offset, line, column)` uses zero-based character offsets and
one-based lines and columns. Tabs advance the logical column by one. An offset
equal to `len(text)` is valid for EOF. CRLF, LF, and bare CR are logical line
endings. CRLF advances the line after LF. The offset between CR and LF belongs
to the preceding logical line.

`SourceSpan(source, start, end)` is half-open. Offsets must satisfy
`0 <= start.offset <= end.offset <= len(source.text)`. Epsilon and EOF use equal
endpoints. Source positions must correspond to the source buffer; record
constructors check numeric bounds, while position producers check correspondence.
Every grammar span refers to its grammar buffer. Every token and parse-tree span
refers to its tested input buffer.

## Grammar model

| Record | Fields | Producer obligation |
| --- | --- | --- |
| `SymbolReference` | `name: str`, `span: SourceSpan` | Bare, case-sensitive name without angle brackets |
| `Literal` | `value: str`, `span: SourceSpan` | Nonempty decoded terminal; span includes quotes |
| `Alternative` | `symbols: tuple[GrammarSymbol, ...]`, `span` | Ordered sequence; empty only for explicit epsilon |
| `RegexPattern` | `expression: str`, `span` | Preserve Python escaping except BNF `\/` delimiter escape |
| `SyntacticRule` | `name`, `alternatives: tuple[Alternative, ...]`, `span` | At least one alternative; span covers the complete definition |
| `LexicalRule` | `name`, `pattern: RegexPattern`, `span` | Whole right-hand side consists of this regex |
| `Grammar` | `source`, `rules: tuple[Rule, ...]`, `whitespace`, `ignored_patterns` | Preserve mixed declaration order and all duplicate definitions |
| `RuleAnalysis` | `name`, `is_nullable: bool`, `minimum_depth: int \| None` | One result per unique validated rule in declaration order |
| `ValidatedGrammar` | `grammar`, `start_symbol`, `analysis`, `warnings` | Construct through `validate_grammar`; start is normalized and productive |

`GrammarSymbol = SymbolReference | Literal`. `Rule = SyntacticRule | LexicalRule`.
There is no regex symbol inside syntactic alternatives. A reference may resolve
to either kind of rule. No backend identifier appears in this representation.

`WhitespaceMode.IGNORE` skips only space, tab, CR, and LF at boundaries.
`WhitespaceMode.SIGNIFICANT` disables that behavior; `%ignore` remains active.
Ignored regexes retain directive order. They do not produce named grammar rules.

Nullable means a rule can derive zero parser-visible tokens. Productive means a
rule can derive a finite terminal sequence at the grammar level. Lexer conflicts
can still make a productive grammar impossible to generate successfully.
`minimum_depth=None` denotes an unproductive rule. Otherwise depth is the minimum
maximum count of rule applications on a derivation path. Epsilon and literal-only
syntactic rules have depth 1; lexical rules have depth 1; references add their
child depth to the current syntactic-rule application. Unproductive unreachable
rules may remain; a nonproductive selected start is an error.

## Tokens

`TokenCategory = LiteralCategory(value: str) | LexicalCategory(rule_name: str)`.
These immutable identities are hashable. Literal identity is decoded text;
lexical identity is the original bare rule name. Equal identities compare equal
across repeated occurrences. They contain no internal parser token names.

`Token(category, lexeme: str, span: SourceSpan)` obeys:

- `lexeme == span.source.text[span.start.offset:span.end.offset]`.
- `span.end.offset > span.start.offset`.
- Literal tokens have `lexeme == category.value`.
- Tokens are ordered, nonoverlapping, and exclude all ignored input.
- Gaps in offsets represent ignored text, never removed source characters.

`LexerSpecification` owns unique `literal_values`, ordered `lexical_rules`, ordered
compiled `ignored_patterns`, and `whitespace`. Each `CompiledLexicalRule` has its
original name and a `re.Pattern[str]`. The tuple order resolves regex ties.
`tokenize` returns the complete token tuple or raises `LexicalError`.

## Parser and concrete trees

`ParserNames` contains mutually inverse `rule_to_internal` / `internal_to_rule`
maps and `terminal_to_internal` / `internal_to_terminal` maps. Each map is a
read-only snapshot. Internal rule names use `rule_N`; lexical names use `TOKEN_N`;
literal names use `LITERAL_N`. User names never become generated identifiers.

`TranslatedGrammar(text, names, start_name)` is internal backend input.
`CompiledParser(grammar, lexer, names, _backend)` holds the validated grammar,
compiled lexer, name maps, and a private Lark object. Only `parser.py` uses
`_backend`. A lexical start uses a private `start` wrapper without exposing it.

`ParseResult(source, start_symbol, tokens, tree)` exists only on full acceptance.
The successful root is a `RuleNode` for syntactic starts and `TokenNode` for
lexical starts. It contains no Lark tree or token types.

| Node | Fields | Meaning |
| --- | --- | --- |
| `RuleNode` | `name`, `children: tuple[ParseTree, ...]`, `span` | One original syntactic production expansion |
| `TokenNode` | `token: Token` | Literal leaf or named lexical token |
| `EpsilonNode` | `span: SourceSpan` | Explicit zero-width empty alternative |

`ParseTree` is the union of those three records. A nullable expansion has one
`EpsilonNode` child, never a missing branch. Nonempty rule spans cover their first
through last child. Epsilon is anchored at the next token start or original EOF.
A zero-width child at either boundary can extend its parent's span across
ignored source. Ignored text outside the child bounds stays outside the parent
span. Original punctuation and recursive nesting are preserved. One derivation
is sufficient for ambiguity.

## Diagnostics and failure handling

`Diagnostic(code, category, message, severity=ERROR, span=None, expected=(), found=None)`
contains user-facing text. Codes use stable names such as `grammar.undefined_symbol`
and `syntax.unexpected_eof`. `expected` contains display labels in deterministic
grammar order, without duplicates. `found` is raw source text; None denotes EOF
for input errors and absence of a found value for other categories.

`GrammarError`, `LexicalError`, `InputSyntaxError`, `GenerationError`, and
`OperationalError` extend `WorkbenchError` and retain one `Diagnostic`. Expected
failures use these exceptions. Constructor option violations use `ValueError`.
Argparse translates user option errors into usage errors before dispatch.

`format_diagnostic` and `format_tree` return plain text without a trailing newline.
They perform no I/O. The CLI or REPL owns stream writes. Stable exit statuses are
0 for success, 1 for rejected source, 2 for invalid grammar or usage, and 3 for
operational or generation failure. `INVALID` is a normal test result on stdout;
its accompanying diagnostic belongs on stderr.

## Generation and session state

`GenerationOptions(count=1, max_depth=30, seed=None, min_depth=1, all_rules=False)`
requires positive count, maximum depth, and minimum depth. The minimum is capped
at the deepest terminating derivation within the maximum and internal expansion
budget. A maximum below the start's minimum terminating depth raises an error.
Depth counts named applications on the longest path, including lexical rules.
Candidates choose a random allowance from the upper half of the attainable
range, subject to the minimum, and guide a randomly chosen path toward it.
Internal safety budgets are implementation constants, not new CLI options.
`generate_inputs(CompiledParser, GenerationOptions)` returns exactly `count`
strings after all pass the same compiled parser. Failure raises `GenerationError`
and returns no partial batch. Equal seeds reproduce the full batch when grammar,
options, and dependency versions are equal.

The returned parse tree must satisfy the capped minimum and maximum depth.
With `all_rules=True`, every declared rule must occur with a printable,
non-whitespace token descendant in every returned parse tree. Syntactic rules
count through their token descendants; lexical rules count through their own
token. Epsilon, whitespace-only leaves, ignored text, and rule choices discarded
by ambiguity resolution do not establish coverage. The mode covers named rules,
not every alternative. Infeasible coverage or exhausted attempts raises
`generation.rule_coverage` with original BNF names and a grammar span.

CLI generation and interactive `:generate [N] [OPTIONS]` share option syntax:
`--count`/`-n`, `--max-depth`/`-d`, `--min-depth`/`-m`, `--seed`/`-s`, and
`--all-rules`/`-a`. An interactive positional count conflicts with `--count`.
CLI command aliases are `c`, `t`, `g`, and `tr` for `check`, `test`, `generate`,
and `tree`. CLI options also support `--start`/`-r`, `--string`/`-i`,
`--help`/`-h`, and `--version`/`-v` on their existing command surfaces.
Interactive command aliases are `:h`, `:s`, `:r`, `:rl`, `:t`, `:g`, and `:q`
for help, start, reload, rules, tree, generate, and quit. Aliases preserve argument
validation, stream routing, and exit behavior.

`SessionState(grammar_path, parser, grammar_digest, is_tree_enabled=False)` is the
only mutable shared application record. Its digest is SHA-256 over the exact
grammar bytes that produced its last valid parser. The selected start is
`session.parser.grammar.start_symbol`.

`ReloadResult(is_current, was_reloaded, diagnostic=None)` has three valid states:

| State | `is_current` | `was_reloaded` | `diagnostic` |
| --- | --- | --- | --- |
| Unchanged valid file | True | False | None |
| Valid replacement compiled | True | True | None |
| Invalid or unreadable file | False | False | One error |

Rejected reloads leave the complete previous state intact. Input testing is
skipped until a valid on-disk revision is available. The old parser remains usable
for session recovery; it must never silently validate a submission against an
invalid newer file.
