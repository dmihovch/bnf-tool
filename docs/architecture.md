# Architecture

## Module ownership

| Module | Owns | Consumes |
| --- | --- | --- |
| `source` | Buffers, offsets, lines, spans | Standard library |
| `diagnostics` | Diagnostics, expected exceptions, rendering | `source` |
| `grammar` | Shared BNF model, validation, fixed-point analysis | `source`, `diagnostics` |
| `grammar_parser` | BNF scanning, decoding, parsing, grammar file I/O | `source`, `grammar`, `diagnostics` |
| `lexer` | Token identities, regex compilation, deterministic matching | `source`, `grammar`, `diagnostics` |
| `tree` | Concrete-tree records and text rendering | `source`, lexer token records |
| `parser` | Lark translation, lexer adapter, full parsing, tree conversion | `grammar`, `lexer`, `tree`, `diagnostics`, Lark |
| `generator` | Bounded expansion, regex sampling, serialization, verification | `parser`, `grammar`, Exrex |
| `arguments` | Shared generation options and aliases | `generator` defaults, argparse |
| `repl` | Editing, commands, session state, reloads | Domain APIs, Prompt Toolkit |
| `cli` | Arguments, dispatch, streams, exit statuses | Domain APIs, REPL |

- Domain modules never import `cli` or `repl`.
- `tree` consumes token records and never imports `parser`.
- `source`, `diagnostics`, and `grammar` have no third-party dependencies.
- Lark names, objects, and exceptions remain inside `parser.py`.
- Both `bnf` and `python -m bnf_workbench` use the same CLI.

## Processing

```text
UTF-8 grammar -> SourceText -> parse_grammar -> Grammar
                           -> validate_grammar -> ValidatedGrammar
                           -> compile_parser -> CompiledParser

source input -> SourceText -> tokenize -> tuple[Token, ...]
                           -> Lark lexer adapter -> Earley -> ParseResult

CompiledParser + GenerationOptions -> bounded expansion -> token lexemes
                                  -> serialize_tokens -> CompiledParser.parse
                                  -> verified tuple[str, ...]
```

- `Grammar` retains unresolved references and duplicates for validation.
- `ValidatedGrammar` contains a normalized start and reusable analysis.
  Changing the start requires validation and compilation again.
- Lexer and parser compilation require a validated grammar.
- The lexer considers every declared literal and lexical rule, including
  unreachable rules. Start selection never changes token precedence.
- Tokenization finishes before Earley runs. A later lexical error takes
  precedence over an earlier syntax mismatch.
- Generation returns a complete verified batch before the CLI prints it.

## State

- Shared records are frozen dataclasses with tuple collections and read-only
  name mappings. Producers enforce construction invariants; public boundaries
  validate user text and options. See [contracts](contracts.md).
- Tokens and nodes reference original source buffers, preserving whitespace,
  line endings, and BNF names.
- Compiled regexes and parsers are reused. Concurrent calls to one compiled
  parser are unsupported.
- Reloads hash and parse the same byte snapshot. A rejected revision preserves
  the previous session state and blocks testing and generation.

## Changes across modules

- Grammar syntax belongs in `grammar_parser` and `grammar`.
- Token matching belongs in `lexer`.
- Output formatters consume shared result records.
- Generation uses validated analysis and production parse verification.
- Record fields and union variants require producer, consumer, and contract
  updates.

## Installation

- `install.sh` installs, updates from the local source revision, and repairs
  managed links and PATH setup. It does not fetch source revisions.
- Content fingerprints track Python packaging inputs and interpreter identity,
  editor inputs, and parser build inputs separately.
- Changed components are staged in a new per-user installation directory.
  Unchanged components are reused through direct symlinks to their owning
  release. Lua and query updates copy the existing parser binary.
- CLI grammar validation and Neovim parsing and definition-mapping checks run
  before reuse or activation. Python reuse also requires `pip check` to pass.
- CLI and Neovim runtime links use a shared `current` symlink.
- A fully current installation retains its active release. Successful updates
  remove releases that no longer own active components. Rollback backups are
  retained if restoration fails.
- Failed builds preserve the active installation. Activation failures restore
  managed links and shell startup files.
- Installed files work without the checkout or network. Installation requires
  Python dependencies from pip or an offline wheelhouse when rebuilding Python.
- Releases record managed Neovim sites and shell profiles as NUL-delimited
  paths. Updates carry these records forward. Records are never sourced.
- Each release includes both management scripts. `uninstall.sh` removes owned
  releases and matching links, then removes only exact installer PATH blocks
  from recorded profiles. Other profile edits and symlinked profiles survive.
- Legacy installations without records use the current Neovim data location
  and standard Bash and Zsh profile locations during uninstall.
