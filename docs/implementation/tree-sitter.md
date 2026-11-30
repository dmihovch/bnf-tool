# Tree-sitter and Neovim support

## Assignment

This task owns `editors/tree-sitter-bnf-workbench/`, its editor checks, and
links from the repository README and implementation guide index. The existing
frontend and validation contracts define the BNF syntax. Python domain modules,
shared records, runtime dependencies, and the four-command CLI remain outside
this assignment.

The assigned behavior is a generated Tree-sitter parser, distinct highlighting
for syntactic and lexical productions, and same-buffer definition navigation
in Neovim. Verification requires parser corpus cases, real example grammars,
headless Neovim checks, and the four repository checks in `.venv`.

## Delivered behavior

`editors/tree-sitter-bnf-workbench/grammar.js` defines the editor grammar.
Tree-sitter CLI 0.27.2 generates the committed C parser, headers, grammar JSON,
and node types at ABI 14. `make` builds `parser/bnf_workbench.so` using a C
compiler. Installation uses the generated sources without npm or Node.js.

The grammar recognizes syntactic and lexical productions, references, quoted
terminals, epsilon, regexes, comments, and the two directives. It supports mixed
declaration order, same-line definitions, multiline heads and alternatives,
the frontend's escapes and Unicode whitespace, and LF, CRLF, and bare CR.

The Neovim runtime assigns `.bnf` files the `bnf_workbench` filetype and starts
the parser. Queries highlight syntactic definitions with `@function` and lexical
definitions with `@type`. The `bnf-lexical?` predicate classifies references by
their first matching definition in the current buffer. A buffer-change counter
invalidates the definition index after edits. Buffer wipeout removes the index.

Highlight offsets exclude the surrounding angle brackets from production
names and references. The full parser nodes and navigation targets retain
those brackets. BNF-specific default links give syntactic names the theme's
`@constant.builtin` color and epsilon and `%` directives its `@function` color.
These are purple and blue in the user's onedark_dark theme. Lexical names
retain the `@type` color. The defaults preserve explicit user overrides,
reapply on `ColorScheme`, and leave global highlight groups unchanged.

The buffer-local `gd` mapping finds exact, case-sensitive names in that index.
It supports forward references, recursion, lexical rules, multiline heads,
hyphens, underscores, and unsaved changes. It records the previous cursor
position for `Ctrl+O` and opens folds at the target. Missing definitions and
positions outside production names leave the cursor unchanged and display a
message. Comments, quoted text, and regex text do not create navigation targets.
Changing filetype removes the mapping, restores `commentstring`, and stops the
highlighter. `locals.scm` exposes file scope, definitions, and references.

The [editor README](../../editors/tree-sitter-bnf-workbench/README.md) contains
the build command, lazy.nvim entry, direct runtime-path setup, captures, and
color overrides. No user Neovim configuration was edited.

The [per-user installer](installation.md) builds a copied parser and installs
the actual Lua files, parser, and queries in Neovim's standard data `site`
runtime alongside the CLI. Neovim and lazy.nvim load those files through their
existing runtime support. The installer adds no custom loader and makes no
runtimepath or Neovim configuration changes. The editor
README documents this installation path before the manual plugin-manager
instructions. Its separate installation guide records those checks.

## Verification

The editor checks ran on Linux with Neovim 0.11.6, Tree-sitter CLI 0.27.2,
Node.js 24.21.0, and the system C compiler. Repository checks used Python 3.12.3
in `.venv` after installation of the existing pinned development dependencies.
No Python dependency declarations changed.

| Command | Result |
| --- | --- |
| `npm run generate` in the editor package | Generated the ABI 14 parser |
| `make test` in the editor package | Eight corpus cases, 98 Neovim behavioral checks, and two installed startup modes passed |
| `node --check grammar.js` in the editor package | Passed |
| `cc -std=c11 -Wall -Wextra -Werror -fsyntax-only -I src src/parser.c` in the editor package | Passed |
| `.venv/bin/python -m pytest` | 538 passed |
| `.venv/bin/python -m mypy` | Strict check passed for 26 source files |
| `.venv/bin/python -m ruff check .` | Passed |
| `.venv/bin/python -m ruff format --check .` | 48 files already formatted |

The corpus contains mixed declarations, case-sensitive duplicate names,
same-line boundaries, multiline rules, both epsilon spellings, escaped quotes
and regex delimiters, comment shielding, directives, empty regexes, and an empty
grammar. A separate check passed all eight corpus inputs through the production
`parse_grammar` frontend.

Headless Neovim checks parse all three repository examples and verify filetype
detection, highlight captures and effective ranges excluding brackets, BNF
color links, user overrides, colorscheme reloads, local-definition queries,
byte-column handling
after Unicode text, forward and recursive jumps, first-definition selection,
`Ctrl+O`, missing targets, same-buffer isolation, unsaved edits, and filetype
cleanup. Twenty malformed or unsupported inputs produce syntax errors,
including EBNF operators, mixed regex alternatives, empty quoted terminals,
invalid escapes, invalid names, unknown directives, and unterminated delimiters.

`test/runtime.lua` starts isolated Neovim processes with the standard site
runtime links. One process uses native loading; the other disables it and
resets packpath to the built-in runtime before sourcing ordinary runtime
plugins, matching the lazy.nvim startup conditions. Both detect `.bnf`, parse
the input, activate highlighting, distinguish syntactic and lexical captures,
and resolve `gd`. Repeated plugin execution preserves the registration count.
Both verify that the editor package directory was not added to runtimepath.
A separate real lazy.nvim installation check passed with native loading disabled.

The installed copy passed the highlight checks with the user's normal
onedark_dark configuration. Syntactic names resolved to purple `#d55fde`;
both epsilon spellings and both `%` directives resolved to blue `#61afef`.
All production-name ranges excluded their angle brackets, and `gd` still
resolved a reference. The installer updated its managed runtime without
editing the user's Neovim configuration.

The test environment set `XDG_CACHE_HOME` and `NVIM_LOG_FILE` to paths under
`/tmp`. Its AppImage Neovim executable required `APPIMAGE_EXTRACT_AND_RUN=1`.
These settings are environment-specific and are not package requirements.

## Deferred behavior and handoff

The editor parser does not perform semantic validation of references, duplicate
names, regex validity or progress, productivity, or conflicting directives.
It also permits directive placement without enforcing the frontend's own-line
requirement. `bnf check` remains the authority for grammar acceptance. Cross-file
navigation, completion, renaming, language-server integration, native Windows
installation, and distribution publishing are outside the assigned scope.

The installation assumes all `.bnf` files loaded with this runtime use the
Workbench dialect. The requested purple and blue refer to the user's existing
theme palette; other themes supply their own linked colors. The editor README
provides explicit color overrides. All requested highlighting changes are
implemented without a parser regeneration. No coding-standard conflict was
required. The project license remains
unselected. There are no unresolved check failures.

This task is ready for integration. The guide remains in its active location
until integration acceptance; no acceptance or archival has been recorded.
