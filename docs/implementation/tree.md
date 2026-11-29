# Concrete parse trees

## Implemented scope

T1 implements `format_tree` in `src/bnf_workbench/tree.py` and owns
`tests/test_tree.py` and this guide. The task uses base revision `d90d88e` on
`codex/t1-tree-rendering`. C0 supplies the tree and token records defined in
[the shared contracts](../contracts.md#parser-and-concrete-trees).

## Input contract

`ParseTree` is the union of three frozen records:

- `RuleNode(name, children, span)` represents one syntactic-rule expansion. The
  name is original bare BNF text. Children preserve production order and nesting.
- `TokenNode(token)` retains an actual `Token(category, lexeme, span)`.
  `LiteralCategory(value)` identifies decoded punctuation or keywords;
  `LexicalCategory(rule_name)` identifies an original lexical definition.
- `EpsilonNode(span)` represents one explicit empty alternative. Its span has
  equal endpoints at the next token start or original EOF.

All spans refer to the tested input. A syntactic nullable rule has one explicit
epsilon child. A lexical start returns a TokenNode root without an artificial
syntactic wrapper. Records contain no backend names or Lark objects.

## Output contract

`format_tree(tree: ParseTree) -> str` returns plain text without a trailing
newline, color, terminal control sequences, or stream writes. It encloses the
original names in angle brackets and uses `├──`, `└──`, and `│` for branches.

```text
<expression>
├── <integer>
│   └── "10"
├── "+"
└── <expression-tail>
    └── ε
```

A RuleNode contributes a `<name>` line and its children. A literal TokenNode
contributes one escaped double-quoted lexeme line. A lexical TokenNode contributes
a `<rule_name>` line with one escaped double-quoted lexeme child. An EpsilonNode
contributes `ε`. Literal `"ε"` and lexical text `"E"` retain their quotes.

The formatter uses JSON string escapes for tabs, line endings, quotes,
backslashes, and nonprintable characters. Each quoted lexeme occupies one
output line, with printable Unicode retained.

## Traversal

An explicit stack traverses nodes in production order. Stack entries carry the
node, its ancestor prefix, and its position among siblings. The formatter adds
each lexical token's lexeme as an output line and joins the completed lines once.
It uses names, children, token categories, and lexemes from the input records.
Source spans and source files are outside the rendering path. The renderer
expects valid tree records.

## Verification

`tests/test_tree.py` covers literal and lexical roots, original names, nested
production order, branch continuation, epsilon, quoted epsilon markers,
printable Unicode, and escaped control characters. Exact output checks include
the final line. A deep-tree test exceeds Python's recursion limit. A purity test
checks record and source preservation, empty streams, and formatting with file
opens disabled. The fixtures use existing contract records.

Checks ran in the project `.venv` on Python 3.12.3.

| Command | Result |
| --- | --- |
| `python -m pytest` | 254 passed, including 9 T1 cases |
| `python -m mypy` | Strict check passed, 20 source files |
| `python -m ruff check .` | Passed |
| `python -m ruff format --check .` | Passed, 38 files |

## Integration handoff

T1 is ready for integration. There are no unresolved contract questions or
verification failures. P1 owns conversion and verification of real parser
results. C2 and R1 consume `format_tree` for batch and interactive output.
Q1 owns verification across the supported Python versions.
