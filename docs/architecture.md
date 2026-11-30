# Architecture

## Runtime

The package exposes four commands through the installed `bnf` script and
`python -m bnf_workbench`. `check` validates grammars. `test` accepts a complete
source or opens an interactive session. `tree` prints a concrete parse tree.
`generate` emits complete batches verified by the production parser. CLI results
use stdout. Diagnostic errors and warnings use stderr.

The BNF frontend preserves original names and grammar spans. Validation resolves
references, checks regex progress, and computes nullability and minimum depth.
The deterministic lexer classifies complete input buffers before Earley runs.
The parser returns original-token trees or structured diagnostics. Interactive
testing reloads grammar files transactionally before testing or generating.

## Ownership

| Module | Owns | Consumes |
| --- | --- | --- |
| `source` | Original buffers, offsets, lines, spans | Python standard library |
| `diagnostics` | Diagnostic records, expected exceptions, rendering | `source` |
| `grammar` | Shared BNF model, validation, fixed-point analysis | `source`, `diagnostics` |
| `grammar_parser` | BNF scanning, decoding, structural parsing, grammar file I/O | `source`, `grammar`, `diagnostics` |
| `lexer` | Token identities, regex compilation, independent matching | `source`, `grammar`, `diagnostics` |
| `tree` | Concrete-tree records and text rendering | `source`, `lexer` token records |
| `parser` | BNF-to-Lark translation, adapter, full parse, tree conversion | `grammar`, `lexer`, `tree`, `diagnostics`, Lark |
| `generator` | Bounded expansion, regex sampling, serialization, verification | `parser`, `grammar`, Exrex |
| `arguments` | Shared generation option syntax and short flags | `generator` defaults, argparse |
| `repl` | Editing, commands, session state, reload transactions | Public domain APIs, Prompt Toolkit |
| `cli` | CLI syntax, dispatch, streams, exit statuses | Public domain APIs and REPL |

Imports flow down this table's concern boundaries. Domain modules never import
`cli` or `repl`. `tree` consumes token records and never imports `parser`.
`source`, `diagnostics`, and `grammar` do not depend on third-party packages.

## Processing boundaries

```text
UTF-8 grammar -> SourceText -> parse_grammar -> Grammar
                           -> validate_grammar -> ValidatedGrammar
                           -> compile_parser -> CompiledParser

source input -> SourceText -> tokenize -> tuple[Token, ...]
                           -> custom Lark lexer adapter -> Earley
                           -> ParseResult -> format_tree

CompiledParser + GenerationOptions -> bounded expansion -> token lexemes
                                  -> serialize_tokens -> CompiledParser.parse
                                  -> verified tuple[str, ...]
```

`Grammar` can contain unresolved references and duplicates for validation.
`ValidatedGrammar` records one normalized start symbol and reusable analysis.
Only validated grammars cross into lexer compilation, parser compilation, and
generation. A different start symbol requires validation and compilation again.

The lexer uses every declared literal and lexical rule, including unreachable
ones. Selecting a different start does not change token categories or precedence.
Tokenization completes before Earley receives any tokens. A lexical error later
in the source therefore takes precedence over an earlier syntax mismatch.

## State and resources

Shared records are frozen dataclasses with tuple collections. Name mappings are
read-only mapping snapshots. Producers own construction-time invariants; public
input boundaries validate user text and options. Records are not a serialization
format or a general-purpose schema framework.

Source buffers retain decoded text and original line endings. Tokens and nodes
share references to their buffers. No stage strips source whitespace or mutates
shared grammar records. Compiled regexes and the parser are reused for repeated
inputs. Concurrent use of one compiled parser is outside the first release scope.

The CLI and grammar loader close files using context managers. The REPL hashes
and parses the same byte snapshot during reload. A rejected revision does not
replace the active parser and prevents the submitted source from being tested.

## Extensibility

New input syntax is represented in the frontend and shared grammar model before
being consumed elsewhere. New token matching behavior belongs in the lexer.
New output formatting consumes existing result records. New generation behavior
reuses validated analysis and real parse verification.

Adding a record field or union variant requires updating the producer, every
consumer's exhaustive handling, and the matching implementation guides. No
registry, plugin interface, service container, or grammar import mechanism is
introduced for hypothetical features.

## Recorded design decisions

- The first syntactic rule is the default start; a lexical-only grammar requires
  an explicit lexical start.
- Epsilon has no grammar-symbol variant. It is an empty `Alternative.symbols`
  tuple and an explicit `EpsilonNode` in the concrete tree.
- Empty quoted terminals are rejected with a request to use `E` or `ε`. The
  specification does not define them, and lexer terminals must advance input.
- Identical repeated whitespace directives are accepted; conflicting whitespace
  directives are rejected at the later directive. Other unknown directives fail.
- Lines and columns use Unicode code points; visual tab expansion belongs only
  to diagnostic formatting. CRLF is one logical line ending.
- Generation depth counts rule applications, including lexical-rule expansion.
  A lexical start, literal-only rule, or epsilon rule has minimum depth one.
- Generation defaults to maximum depth 30 and chooses a random allowance in
  the upper half of the attainable range. A requested minimum caps at the
  deepest derivation within the maximum and internal expansion budget.
- All-rules generation checks visible token descendants for every declared
  rule in each production parse tree. Empty, ignored, and whitespace-only
  expansions do not establish coverage.
- CLI and interactive generation share their option definitions in `arguments`.
  Short command and option aliases preserve the full forms' behavior.
- Generation returns a complete verified batch before the CLI prints it.
- Direct dependencies are pinned to the installed and tested versions. The
  development lock is an environment snapshot without artifact hashes.
- Project licensing is deferred because no license was specified by the user.

Source coordinates enforce the newline and code-point rules. The BNF frontend
enforces the grammar text rules for epsilon, empty literals, and directives.
