# BNF Workbench usage

Run `bnf --help` or `bnf COMMAND --help`. [Installation](README.md#installation)

## Commands

| Syntax | Result |
| --- | --- |
| `bnf check GRAMMAR` | Validate the grammar. Print its start rule and rule counts. |
| `bnf test GRAMMAR [SOURCE]` | Print `VALID` or `INVALID` for the input. Omit `SOURCE` for an interactive prompt. |
| `bnf tree GRAMMAR SOURCE` | Print the concrete parse tree for accepted input. |
| `bnf generate GRAMMAR` | Print generated inputs that pass the parser. Blank lines separate results. |

- `GRAMMAR` is a UTF-8 BNF file path. Square brackets mark optional arguments.
- Add `--start RULE` to any command to select a rule. Use a bare name such as `expression` or quote the bracketed name as `'<expression>'`.
- The first syntactic rule is the default. A regex-only grammar requires `--start`.

## Input sources

Use one source per batch `test` or `tree` command.

| Source | Reads |
| --- | --- |
| `FILE` | A UTF-8 input file. |
| `-` | Standard input through EOF. |
| `--string 'TEXT'` | Literal text. Use `--string ''` for empty input. |

## Generation options

| Option | Meaning |
| --- | --- |
| `--count N` | Number of results as a positive integer. Default `1`. |
| `--max-depth N` | Maximum expansion depth as a positive integer. Default `20`. |
| `--seed N` | Integer seed for repeatable runs in the same environment. |

## Interactive testing

Run `bnf test GRAMMAR`.

- Enter submits the buffer. Alt+Enter inserts a newline.
- Ctrl+C clears the edit. Ctrl+D exits.
- The session checks the grammar file before testing or generating. An invalid edit blocks both until the file is fixed.

| Prompt command | Action |
| --- | --- |
| `:help` | Show commands and keys. |
| `:rules` | List rule names. |
| `:start RULE` | Select a start rule. |
| `:reload` | Reload and compile the grammar. |
| `:tree` | Toggle tree output for accepted inputs. |
| `:generate [N]` | Generate `N` inputs. Use a positive integer. Default `1`. |
| `:quit` | Exit. |

## Examples

Run from the repository root.

```sh
bnf check examples/arithmetic.bnf
bnf test examples/simple_c.bnf examples/program.c
bnf test examples/simple_c.bnf - < examples/program.c
bnf tree examples/arithmetic.bnf --start term --string '(2 + 3) * 4'
bnf generate examples/arithmetic.bnf --count 3 --max-depth 12 --seed 42
```

## Exit codes

Results go to stdout. Warnings and diagnostics go to stderr.

| Code | Meaning |
| --- | --- |
| `0` | Success. |
| `1` | Batch input rejected. |
| `2` | Invalid grammar or command usage. |
| `3` | I/O, terminal, interruption, or generation failure. |
