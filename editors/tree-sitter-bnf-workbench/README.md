# BNF Workbench for Neovim

This package provides a Tree-sitter grammar and a Neovim runtime for BNF
Workbench's `.bnf` files. Neovim 0.11+ and a C compiler are required. The
generated parser sources are committed; installation does not require Node.js,
the Tree-sitter CLI, or a language server.

## Installation

To install the CLI and this editor package into user directories, run from the
BNF Workbench checkout:

```sh
./install.sh
```

The Bash installer requires Bash 4.4+, GNU coreutils, Python 3.11+ with `venv`
and pip support, Neovim 0.11+, `make`, and a C compiler. It builds the parser
and links the plugin's actual runtime files into Neovim's standard data site,
`~/.local/share/nvim/site/` by default. The links cover `plugin/bnf_workbench.lua`,
`lua/bnf_workbench.lua`, `ftplugin/bnf_workbench.lua`, `parser/bnf_workbench.so`,
and `queries/bnf_workbench/`.
`XDG_DATA_HOME` and `NVIM_APPNAME` are respected. Restart Neovim and open a
`.bnf` file. No `init.lua` change is required. Rerun the installer to update
both components. The installed files work independently of the checkout.
It also adds `~/.local/bin` to Bash or Zsh startup files for new terminals.

Neovim and lazy.nvim load these files from the existing runtime. Installation
requires no custom loader, `runtimepath` change, or lazy.nvim specification.
Updates remove the previous installer's managed loader and native package link.
Open a `.bnf` file and run `:set filetype?`; the active filetype is `bnf_workbench`.

The [repository installation instructions](../../README.md#installation)
describe PATH setup, offline wheels, and application locations.

## Manual plugin-manager installation

From the BNF Workbench checkout:

```sh
make -C editors/tree-sitter-bnf-workbench
```

Add this entry to your existing lazy.nvim plugin specification. Set `dir` to
the editor package's absolute path in your checkout.

```lua
{
  dir = "/home/dan/projects/bnf-tool/editors/tree-sitter-bnf-workbench",
  lazy = false,
  build = "make",
}
```

Restart Neovim and open a `.bnf` file. The plugin assigns the `bnf_workbench`
filetype and starts the parser. This filetype and parser name are separate from
generic BNF plugins. The runtime uses Neovim's built-in Tree-sitter support and
works alongside nvim-treesitter.

For a configuration without a plugin manager, add the package to `runtimepath`
in `init.lua`, before startup plugins load:

```lua
vim.opt.runtimepath:prepend("/home/dan/projects/bnf-tool/editors/tree-sitter-bnf-workbench")
```

The Makefile builds a Unix shared library at `parser/bnf_workbench.so`. Linux
is verified. Native Windows builds and installation are outside this package's
verified setup.

## Highlighting

| Construct | Capture | Default color source |
| --- | --- | --- |
| Syntactic production names and references | `@function` | `@constant.builtin` (purple in onedark_dark) |
| Lexical production names and references | `@type` | `@type` |
| Quoted terminals | `@string` | `@string` |
| Slash-delimited patterns | `@string.regexp` | `@string.regexp` |
| Comments | `@comment` | `@comment` |
| `E` and `ε` | `@constant.builtin` | `@function` (blue in onedark_dark) |
| `%whitespace` and `%ignore` | `@keyword.directive` | `@function` (blue in onedark_dark) |
| Whitespace modes | `@keyword` | `@keyword` |
| `::=` | `@operator` | `@operator` |
| `|` | `@punctuation.delimiter` | `@punctuation.delimiter` |

A regex-only right-hand side identifies a lexical production. References use
the kind of their first matching definition in the current buffer, including
forward definitions and unsaved edits. Undefined references use `@function`.
Angle brackets around production names have no syntax highlight. The parser
and definition navigation retain the complete bracketed names.

The plugin supplies BNF-specific default highlight links and reapplies them
after colorscheme changes. Global captures and explicit user overrides are
preserved. Colors follow the linked groups in your colorscheme. To set explicit
BNF colors, place these calls after your colorscheme setup:

```lua
vim.api.nvim_set_hl(0, "@function.bnf_workbench", { fg = "#c678dd" })
vim.api.nvim_set_hl(0, "@constant.builtin.bnf_workbench", { fg = "#61afef" })
vim.api.nvim_set_hl(0, "@keyword.directive.bnf_workbench", { fg = "#61afef" })
vim.api.nvim_set_hl(0, "@type.bnf_workbench", { fg = "#e0af68" })
```

The highlight query uses the `bnf-lexical?` predicate registered by this
package's Lua plugin. Load the runtime along with its queries. `:Inspect`
shows captures; `:InspectTree` shows the parse tree.

## Definition jumps

Place the cursor anywhere on a `<production-name>` and press `gd`. The
buffer-local mapping jumps to the first exact, case-sensitive definition in
the current buffer. `Ctrl+O` returns to the previous cursor position.

Names containing hyphens or underscores, multiline heads, recursive rules,
lexical rules, and forward references use the same navigation. Text inside
comments, literals, or regexes is excluded. A missing target leaves the cursor
in place and displays a message. Other buffers and files are never searched.

`locals.scm` also exposes file scope, definitions, and references to consumers
of Tree-sitter locals queries. The included `gd` mapping uses the parsed rules
and requires no separate navigation plugin.

## Grammar and validation

The parser recognizes the BNF frontend's production forms, delimiters,
escapes, directives, epsilon spellings, Unicode whitespace, and LF, CRLF, or
bare CR line endings. It supports same-line definitions and multiline symbol
sequences. It rejects EBNF operators, mixed regex alternatives, empty terminals,
invalid terminal escapes, and unterminated delimiters as syntax errors.

The editor parser does not perform semantic validation. Duplicate definitions,
undefined references, regex validity and progress, conflicting directives, and
directive line placement remain checks performed by `bnf check`. The editor
grammar permits directives without enforcing their own-line requirement.

## Development checks

Node.js and npm are required to regenerate the parser and run corpus tests:

```sh
cd editors/tree-sitter-bnf-workbench
npm ci
npm run generate
make test
```

`npm run generate` targets Tree-sitter ABI 14. `make test` runs eight corpus
cases and the headless Neovim behavioral checks, including all three repository
examples, highlights, plain production brackets, color defaults and overrides,
colorscheme changes, navigation, unsaved edits, and unsupported syntax.
It also verifies installed startup with native package loading enabled and
disabled, registration on repeated plugin execution, and an unchanged
`runtimepath`.
Set `NVIM` to select a different Neovim executable.

The project license remains unselected. This package is private and is not
configured for publishing.

The runtime paths and highlight captures follow the
[Neovim Tree-sitter documentation](https://neovim.io/doc/user/treesitter/).
Generated artifacts and the ABI option follow the
[Tree-sitter generate documentation](https://tree-sitter.github.io/tree-sitter/cli/generate.html).
