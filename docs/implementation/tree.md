# Concrete parse trees

## Owned concern

Implement the pure renderer in `src/bnf_workbench/tree.py`. The public records
already exist. `parser.py` owns conversion from backend trees to these records.
This module must not import Lark, build an AST, collapse recursive productions,
or perform semantic transformations.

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

`format_tree(tree) -> str` returns a plain-text string without a trailing newline,
color, terminal control sequences, or stream writes. Use original names enclosed
in angle brackets and branch glyphs `├──`, `└──`, and `│`.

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
contributes `ε`. Quoted literal `"ε"` and lexical text `"E"` remain quoted text;
they must not be rendered as epsilon expansions.

Use a standard string-escaping facility such as `json.dumps(...,
ensure_ascii=False)` for token values. Escape tabs, newlines, quotes, backslashes,
and control characters so every displayed value occupies one logical output line.
Do not reinterpret lexeme contents or display regex source instead of a match.

## Traversal

Use an explicit traversal stack or another approach that handles deeply nested
valid inputs without introducing a Python recursion-depth failure. Each stack
entry can hold the node, prefix, and whether it is the final sibling. Virtual
display children for lexical tokens do not require new parse-tree records.
Preserve child order while producing the correct continuation bars for ancestors.

Build output lines and join once. Source span text is not needed for formatting;
do not read files from span source names or reconstruct missing punctuation.
Malformed records are programming mistakes. Do not hide them under a syntax
error or invent replacement branches.

## Required tests

Create `tests/test_tree.py` using hand-built contract records. Tests must not
depend on Lark or the grammar frontend. Assert exact output for one literal root,
one lexical root, nested productions, multiple and final siblings, epsilon,
literal epsilon characters, escaped token values, and non-ASCII lexemes.

Test a deeply nested tree without recursive renderer failure. Verify source
buffers and records are unchanged and no trailing newline or stream output is
produced. Parser integration tests separately verify that real parses produce
these nodes with correct spans and punctuation.
