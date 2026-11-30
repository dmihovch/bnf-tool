# Shared data contracts

## Installation ownership and updates

- `install.sh` and `uninstall.sh` accept no arguments except `--help` or `-h`.
  Installation management does not add commands to the four-command CLI.
- The installation root is `${XDG_DATA_HOME:-$HOME/.local/share}/bnf-workbench`.
  `current` points to an immediate `installation-*` directory with the exact
  `.bnf-workbench-install` ownership marker. Unrecognized pointers are rejected
  before changing files.
- `python-fingerprint`, `editor-fingerprint`, and `parser-fingerprint` contain
  SHA-256 input digests. Missing digests require rebuilding the affected
  component. Python inputs include package sources, metadata, README, and
  interpreter identity. Parser inputs include generated sources, Makefile,
  platform, `CC`, and `CFLAGS`; editor inputs also include Lua, queries, and its
  README.
- `venv` and `editor` are private component directories or direct symlinks to
  those directories in another marked release under the same root. A release
  that owns an active component remains installed until it is unused.
- `managed-sites` and `managed-profiles` contain NUL-delimited absolute paths.
  Updates preserve previous records and append new destinations without
  duplication. Profile records identify installer PATH setup. A preexisting
  PATH line without the installer comment remains user-owned.
- A no-change rerun performs health checks, skips builds and pip installation,
  and preserves `current`. Repairs and updates activate only after checks pass.
- Uninstall removes symlinks only when their literal targets match the managed
  `current` paths. It preserves replacement files and unrelated links.
- Uninstall removes only the exact appended PATH block, including its installer
  comment and surrounding newlines. Modified blocks remain. Other profile bytes
  and profile symlinks are preserved; empty startup files may remain.
- Uninstall removes marked installation directories and preserves unmarked
  paths. Repeated uninstall succeeds. Legacy records are inferred only for an
  active installation without path records, or an interrupted uninstall with
  no active installation.
- Source retrieval, pipx installations, and plugin-manager installations remain
  outside these scripts' ownership. Legacy custom Neovim and Zsh locations
  require their original environment settings during uninstall.

## Coordinates and ownership

| Record | Contract |
| --- | --- |
| `SourceText(text, name="<string>")` | Original decoded text. File names use display paths; stdin uses `<stdin>`; REPL input uses `<interactive>`. |
| `SourcePosition(offset, line, column)` | Zero-based Unicode character offset; one-based line and column. Tabs count as one column. |
| `SourceSpan(source, start, end)` | Half-open interval with `0 <= start.offset <= end.offset <= len(source.text)`. |

- No component translates newlines or removes source whitespace.
- EOF permits `offset == len(text)`. Epsilon and EOF spans have equal endpoints.
- CRLF, LF, and bare CR end logical lines. CRLF advances the line after LF; the
  offset between CR and LF belongs to the preceding line.
- Constructors check numeric bounds. Position producers ensure correspondence
  with the source buffer; tab expansion occurs only in diagnostic rendering.
- Grammar spans reference their grammar buffer. Token and tree spans reference
  the tested input buffer.

## Grammar model

| Record | Fields | Producer obligation |
| --- | --- | --- |
| `SymbolReference` | `name: str`, `span: SourceSpan` | Bare, case-sensitive BNF name |
| `Literal` | `value: str`, `span: SourceSpan` | Nonempty decoded terminal; span includes quotes |
| `Alternative` | `symbols: tuple[GrammarSymbol, ...]`, `span` | Ordered sequence; empty only for explicit epsilon |
| `RegexPattern` | `expression: str`, `span` | Preserve Python escapes except BNF `\/` |
| `SyntacticRule` | `name`, `alternatives: tuple[Alternative, ...]`, `span` | At least one alternative; span covers the definition |
| `LexicalRule` | `name`, `pattern: RegexPattern`, `span` | Entire right-hand side is one regex |
| `Grammar` | `source`, `rules: tuple[Rule, ...]`, `whitespace`, `ignored_patterns` | Preserve mixed declaration order and duplicates |
| `RuleAnalysis` | `name`, `is_nullable: bool`, `minimum_depth: int \| None` | One entry per unique validated rule, in declaration order |
| `ValidatedGrammar` | `grammar`, `start_symbol`, `analysis`, `warnings` | Construct through `validate_grammar`; normalized, productive start |

- `GrammarSymbol = SymbolReference | Literal`.
- `Rule = SyntacticRule | LexicalRule`. References resolve to either kind;
  syntactic alternatives contain no regex symbols or backend identifiers.
- `WhitespaceMode.IGNORE` skips space, tab, CR, and LF at token boundaries.
  `SIGNIFICANT` disables automatic skipping. Both retain `%ignore` behavior.
- Ignored patterns retain directive order and create no named rules.
- Nullable rules derive zero parser-visible tokens. Productive rules derive a
  finite terminal sequence; lexer conflicts can still prevent generation.
- `minimum_depth=None` marks an unproductive rule. Other values are the minimum
  longest-path count of named rule applications. Lexical, literal-only, and
  epsilon rules have depth `1`; references add their child's depth.
- Unproductive unreachable rules may remain. An unproductive selected start fails.

## Tokens

`TokenCategory = LiteralCategory(value: str) | LexicalCategory(rule_name: str)`.
Identities are immutable and hashable. Equality uses decoded literal text or the
original bare lexical name; internal parser names are excluded.

`Token(category, lexeme: str, span: SourceSpan)` requires:

- `lexeme == span.source.text[span.start.offset:span.end.offset]`.
- `span.end.offset > span.start.offset`.
- Literal `lexeme == category.value`.
- Ordered, nonoverlapping tokens with ignored input excluded.
- Offset gaps representing ignored text in the unchanged source buffer.

`LexerSpecification` contains unique `literal_values`, ordered `lexical_rules`,
ordered compiled `ignored_patterns`, and `whitespace`. A `CompiledLexicalRule`
contains its original name and `re.Pattern[str]`; tuple order resolves regex ties.
`tokenize` returns the complete token tuple or raises `LexicalError`.

## Parser and concrete trees

| Record | Contract |
| --- | --- |
| `ParserNames` | Read-only, mutually inverse `rule_to_internal`/`internal_to_rule` and `terminal_to_internal`/`internal_to_terminal` maps |
| `TranslatedGrammar(text, names, start_name)` | Internal backend input |
| `CompiledParser(grammar, lexer, names, _backend)` | Validated grammar, compiled lexer, name maps, private Lark backend |
| `ParseResult(source, start_symbol, tokens, tree)` | Full acceptance; contains no Lark tree or token types |

Internal names use `rule_N`, `TOKEN_N`, and `LITERAL_N`. User names never become
backend identifiers. Only `parser.py` accesses `_backend`. Lexical starts use a
private `start` wrapper.

| Node | Fields | Meaning |
| --- | --- | --- |
| `RuleNode` | `name`, `children: tuple[ParseTree, ...]`, `span` | Original syntactic expansion |
| `TokenNode` | `token: Token` | Literal or named lexical token |
| `EpsilonNode` | `span: SourceSpan` | Explicit zero-width empty alternative |

- `ParseTree = RuleNode | TokenNode | EpsilonNode`.
- Syntactic starts produce `RuleNode` roots; lexical starts produce `TokenNode`.
- Empty alternatives have one `EpsilonNode` child. Nullable reference chains
  retain their rule nodes.
- Rule spans cover the first through last child. Epsilon anchors at the next
  token's start or original EOF. Boundary epsilon children can extend parent
  spans across ignored text; text outside the child bounds remains excluded.
- Trees preserve punctuation and recursion. Ambiguity requires one derivation.

## Diagnostics and failures

```python
Diagnostic(code, category, message, severity=ERROR, span=None, expected=(), found=None)
```

- Codes are stable names such as `grammar.undefined_symbol` and
  `syntax.unexpected_eof`. Messages contain user-facing text.
- `expected` contains unique display labels in deterministic grammar order.
- `found` contains raw source text. `None` means EOF for input errors or no found
  value for other categories.
- `GrammarError`, `LexicalError`, `InputSyntaxError`, `GenerationError`, and
  `OperationalError` extend `WorkbenchError` and retain one `Diagnostic`.
- Constructor option violations raise `ValueError`. Argparse rejects invalid
  user options as usage errors before dispatch.
- `format_diagnostic` and `format_tree` return text without a trailing newline or
  I/O. CLI and REPL callers write it to streams.
- [Exit codes and streams](../USAGE.md#exit-codes-and-streams) apply to both entry
  points. Rejected `test` input prints `INVALID` on stdout and its diagnostic on
  stderr.

## Generation

```python
GenerationOptions(count=1, max_depth=30, seed=None, min_depth=1, all_rules=False)
```

- Count and depths must be positive. `None` seeds nondeterministically.
- Depth counts named applications on the longest path, including lexical rules.
  The minimum caps at the deepest terminating derivation within the maximum and
  internal expansion budget. A maximum below the start's minimum depth fails.
- Candidates choose a random allowance from the upper half of the attainable
  range, subject to the minimum, and guide a random path toward it.
- Internal safety budgets are constants with no CLI options.
- `generate_inputs(CompiledParser, GenerationOptions)` returns exactly `count`
  strings verified by that parser. Failure raises `GenerationError` and returns
  no partial batch.
- Each returned tree satisfies the capped minimum and maximum depth.
- Equal seeds reproduce batches for equal grammars, options, and dependency
  versions.
- `all_rules=True` requires every declared rule in each returned tree to have a
  printable, non-whitespace token descendant. Lexical rules use their own token.
- Epsilon, whitespace-only leaves, ignored text, and derivations discarded during
  ambiguity resolution do not establish coverage. Alternatives need not all occur.
- Infeasible or exhausted coverage raises `generation.rule_coverage` with original
  BNF names and a grammar span.
- CLI and REPL generation share the [option syntax](../USAGE.md#generation).
  A REPL positional count conflicts with `--count`. Command and option aliases
  preserve validation, streams, and exit behavior.

## Session state

`SessionState(grammar_path, parser, grammar_digest, is_tree_enabled=False)` is the
only mutable shared application record. `grammar_digest` is SHA-256 over the
exact bytes that produced the last valid parser. The selected start is
`session.parser.grammar.start_symbol`.

`ReloadResult(is_current, was_reloaded, diagnostic=None)` permits three states:

| State | `is_current` | `was_reloaded` | `diagnostic` |
| --- | --- | --- | --- |
| Unchanged valid file | True | False | None |
| Valid replacement compiled | True | True | None |
| Invalid or unreadable file | False | False | One error |

Rejected reloads preserve the complete previous state and block testing and
generation until a valid on-disk revision is available.
