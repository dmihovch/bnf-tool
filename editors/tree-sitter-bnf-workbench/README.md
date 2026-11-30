# BNF Workbench for Neovim

Tree-sitter highlighting and same-file `gd` navigation for BNF Workbench `.bnf`
files. Requires Neovim 0.11+ and a C compiler. Generated parser sources are
committed.

## Installation

The [repository installer](../../README.md#installation) includes this package
and requires no Neovim configuration. Restart Neovim and open a `.bnf` file.
`:set filetype?` reports `filetype=bnf_workbench` when active.

### Plugin-manager installation

Use the package directory in a lazy.nvim specification:

```lua
{
  dir = "/absolute/path/to/bnf-tool/editors/tree-sitter-bnf-workbench",
  lazy = false,
  build = "make",
}
```

Build the parser from the checkout:

```sh
make -C editors/tree-sitter-bnf-workbench
```

Without a plugin manager, add the package before startup plugins load:

```lua
vim.opt.runtimepath:prepend("/absolute/path/to/bnf-tool/editors/tree-sitter-bnf-workbench")
```

The runtime uses Neovim's built-in Tree-sitter support and works alongside
nvim-treesitter. Its filetype and parser name are `bnf_workbench`.
The build produces `parser/bnf_workbench.so`. Linux is verified; native Windows
builds are unverified.

## Highlighting

| Construct | Capture | Default link |
| --- | --- | --- |
| Syntactic names and references | `@function` | `@constant.builtin` |
| Lexical names and references | `@type` | `@type` |
| Quoted terminals | `@string` | `@string` |
| Regexes | `@string.regexp` | `@string.regexp` |
| Comments | `@comment` | `@comment` |
| `E` and `ε` | `@constant.builtin` | `@function` |
| `%whitespace` and `%ignore` | `@keyword.directive` | `@function` |
| Whitespace modes | `@keyword` | `@keyword` |
| `::=` | `@operator` | `@operator` |
| `\|` | `@punctuation.delimiter` | `@punctuation.delimiter` |

- A regex-only right-hand side identifies a lexical definition. References use
  their first matching definition, including forward references and unsaved edits.
  Undefined references use `@function`.
- Production angle brackets have no syntax highlight.
- Default links are reapplied after colorscheme changes. Global captures and
  explicit user overrides are preserved.
- Queries require the runtime's `bnf-lexical?` predicate. Load both together.
  `:Inspect` shows captures; `:InspectTree` shows the tree.

Set BNF-specific colors after colorscheme setup:

```lua
vim.api.nvim_set_hl(0, "@function.bnf_workbench", { fg = "#c678dd" })
vim.api.nvim_set_hl(0, "@constant.builtin.bnf_workbench", { fg = "#61afef" })
vim.api.nvim_set_hl(0, "@keyword.directive.bnf_workbench", { fg = "#61afef" })
vim.api.nvim_set_hl(0, "@type.bnf_workbench", { fg = "#e0af68" })
```

## Definition jumps

- `gd` on a bracketed production name jumps to its first exact, case-sensitive
  definition in the current buffer. `Ctrl+O` returns.
- Navigation includes multiline heads, hyphens, underscores, recursion, and
  forward references. Comments, literals, and regex contents are excluded.
- Missing targets leave the cursor in place and display a message. Other files
  and buffers are excluded.
- `locals.scm` exposes file scope, definitions, and references. The included
  buffer-local `gd` mapping requires no navigation plugin.

## Validation

The parser accepts the frontend's production forms, escapes, directives,
epsilon, Unicode whitespace, and LF, CRLF, or bare CR endings. It supports
same-line definitions and multiline sequences.

| Editor syntax errors | Checks performed by `bnf check` |
| --- | --- |
| EBNF operators, mixed regex alternatives, empty terminals, invalid terminal escapes, unterminated delimiters | Duplicate definitions, undefined references, regex validity and progress, conflicting directives, directives outside their own lines |

## Development

Regeneration and corpus tests require Node.js and npm. From this directory:

```sh
npm run generate
make test
```

Generation targets Tree-sitter ABI 14. Tests cover the grammar corpus, example
parsing, highlighting, navigation, unsaved edits, and Neovim runtime loading.
`NVIM` selects the Neovim executable.

No license has been selected; this package is private and has no publishing configuration.
