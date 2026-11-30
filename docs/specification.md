# BNF Workbench — Implementation Specification

## 1. Project overview

Build a lightweight, open-source command-line utility for writing, validating, testing, and experimenting with context-free grammars expressed in traditional Backus–Naur Form (BNF).

The project should serve as a local alternative to BNF Playground, with one major improvement: proper native lexical analysis and whitespace handling, allowing users to validate complete source files written in programming languages defined by their grammars.

The application should be simple, fast, Unix-friendly, and entirely functional offline.

The executable should be named `bnf`.

### Core objectives

- Accept traditional BNF grammar syntax.
- Support regular expressions for lexical token definitions.
- Automatically handle whitespace between tokens.
- Validate grammar definitions.
- Interactively test input strings against a grammar.
- Validate complete source files against a grammar.
- Generate random syntactically valid inputs.
- Display human-readable parse trees.
- Provide useful grammar, lexical, and syntactic error messages.

Do not expand the project beyond these objectives without explicit approval.

---

## 2. Technology stack

Implement the application in Python 3.11 or newer.

Use existing libraries wherever practical instead of reimplementing established parsing algorithms or terminal infrastructure.

### Dependencies

| Dependency | Purpose |
|---|---|
| Lark | Earley parsing and parse tree construction |
| Prompt Toolkit | Interactive terminal input, history, and multiline editing |
| Exrex | Random generation of strings matching regular expressions |
| argparse | Command-line argument parsing |
| re | Regular expression compilation and lexical matching |
| pathlib | Filesystem operations |
| pytest | Automated development tests |

The application must not require the user to know or interact with Lark's grammar syntax.

Traditional BNF is the public grammar format. Lark is strictly an internal implementation detail.

Relevant documentation:

- Lark: https://lark-parser.readthedocs.io/
- Prompt Toolkit: https://python-prompt-toolkit.readthedocs.io/
- Exrex: https://github.com/asciimoo/exrex

Avoid adding dependencies unless they provide significant implementation value.

---

## 3. Grammar format

Grammar files should use the `.bnf` extension and UTF-8 encoding.

### 3.1 Traditional BNF productions

The fundamental grammar syntax must follow traditional BNF conventions.

```bnf
<program> ::= <declaration> <program> | E

<declaration> ::= <type> <identifier> <declaration-tail>

<declaration-tail> ::= ";"
                     | "=" <expression> ";"

<type> ::= "int" | "void"

<expression> ::= <primary> <expression-tail>

<expression-tail> ::= "+" <primary> <expression-tail>
                    | "-" <primary> <expression-tail>
                    | E

<primary> ::= <integer>
            | <identifier>
            | "(" <expression> ")"
```

Support the following syntax:

| Syntax | Meaning |
|---|---|
| `<name>` | Named grammar symbol |
| `::=` | Production definition |
| `\|` | Alternative production |
| `"text"` | Literal terminal |
| `'text'` | Literal terminal |
| `E` | Epsilon |
| `ε` | Epsilon |
| `/pattern/` | Regular expression |
| `# comment` | Grammar file comment |

Support both hyphens and underscores within rule names.

Rule names must begin with an ASCII letter or underscore. Subsequent characters may include ASCII letters, digits, underscores, and hyphens.

Rule names are case-sensitive.

### 3.2 Strict BNF requirements

Do not introduce EBNF operators into syntactic productions.

The following constructs are invalid:

```text
<program> ::= <declaration>*
<arguments> ::= <argument>+
<statement> ::= <expression>?
<expression> ::= (<integer> | <identifier>)
```

Users must represent repetition, optionality, and grouping through ordinary recursive BNF productions.

Regular expressions are exempt from this restriction.

Quoted terminals may contain characters that would otherwise have special grammatical meaning.

For example:

```bnf
<operator> ::= "*" | "+" | "?" | "|" | "::="
```

### 3.3 Epsilon productions

Support both `E` and `ε` as equivalent representations of an empty production.

```bnf
<optional-value> ::= <integer> | E
```

Epsilon must appear by itself within an alternative.

The following is invalid:

```bnf
<example> ::= "a" E "b"
```

Quoted occurrences of `"E"` and `"ε"` represent literal terminals rather than epsilon.

### 3.4 Multiline productions

Allow productions to span multiple lines.

```bnf
<operator> ::= "+"
             | "-"
             | "*"
             | "/"
```

Also allow a production's symbol sequence to continue across multiple lines.

```bnf
<function> ::= <type>
               <identifier>
               "("
               <parameters>
               ")"
               <block>
```

A new production begins when a valid rule name followed by `::=` is encountered outside a literal, regular expression, or comment.

Blank lines and indentation must not affect the meaning of the grammar.

### 3.5 Comments

Support line comments beginning with `#`.

```bnf
# Arithmetic expressions

<expression> ::= <integer> <expression-tail>
```

Comments may also appear after productions.

```bnf
<type> ::= "int" | "void" # Supported types
```

A `#` character inside a quoted terminal or regular expression must not begin a comment.

### 3.6 Escaped characters

Support conventional escapes inside quoted terminals, including:

- `\\`
- `\"`
- `\'`
- `\n`
- `\t`
- `\r`

Regular expressions must preserve their intended escaping when read from the grammar file.

Support escaped forward slashes within regex literals using `\/`.

Reject malformed escapes and unterminated literals with useful source locations.

---

## 4. Lexical rules

Traditional BNF does not distinguish lexical analysis from syntactic analysis. Introduce a minimal extension that allows the user to define lexical tokens using regular expressions.

### 4.1 Regular expression definitions

A rule whose entire right-hand side consists of one regular expression is a lexical rule.

```bnf
<identifier> ::= /[a-zA-Z_][a-zA-Z_0-9]*/

<integer> ::= /[0-9]+/

<string> ::= /"([^"\\]|\\.)*"/
```

Lexical rules may be referenced from ordinary productions exactly like nonterminals.

```bnf
<declaration> ::= "int" <identifier> "=" <integer> ";"
```

Internally, however, lexical rules are represented as terminal token categories rather than syntactic productions.

Regex definitions must not be combined with other grammar symbols or alternatives directly.

The following is invalid:

```bnf
<value> ::= /[0-9]+/ | <identifier>
```

Instead, the user must write:

```bnf
<integer> ::= /[0-9]+/

<value> ::= <integer> | <identifier>
```

Compile regular expressions using Python's `re` module.

Reject regular expressions that can produce zero-length lexical matches. Include a runtime progress check as an additional safeguard.

### 4.2 Literal terminals

Every distinct quoted terminal appearing in the grammar should automatically become a lexer token.

For example:

```bnf
<declaration> ::= "int" <identifier> "=" <integer> ";"
```

Automatically defines literal tokens for:

- `int`
- `=`
- `;`

The user must not be required to separately declare keywords, operators, or punctuation.

### 4.3 Token matching

Implement a deterministic lexer that operates independently of the parser.

At each input position:

1. Skip ignored whitespace and applicable ignored patterns.
2. Find all literal terminals and lexical rules that match at the current position.
3. Prefer the match consuming the greatest number of characters.
4. If a literal terminal and a regex token match the same number of characters, prefer the literal terminal.
5. If multiple regex tokens match the same number of characters, prefer the lexical rule declared earliest in the grammar.
6. Emit the selected token.
7. Advance the input position.
8. Report a lexical error if no token matches.

For regular expressions, use the match returned by Python's regex engine. Document that regex alternation follows Python's matching semantics, which may not select the longest possible match within a single expression.

Tokenization must not depend on which token the parser currently expects.

Given:

```bnf
<identifier> ::= /[a-zA-Z_][a-zA-Z_0-9]*/

<integer> ::= /[0-9]+/

<declaration> ::= "int" <identifier> "=" <integer> ";"
```

The input:

```c
int x = 100;
```

Produces:

```text
LITERAL("int")
IDENTIFIER("x")
LITERAL("=")
INTEGER("100")
LITERAL(";")
```

The input:

```c
intx = 100;
```

Must tokenize `intx` as a single identifier rather than the keyword `int` followed by the identifier `x`.

Multi-character operators must also work correctly.

If both `"="` and `"=="` exist in the grammar, the input `==` must produce the latter token.

### 4.4 Token metadata

Every emitted token should contain:

- Token category.
- Original lexeme.
- Starting character offset.
- Ending character offset.
- Starting line number.
- Starting column number.
- Ending line and column numbers.

This metadata is necessary for accurate diagnostics and parse tree construction.

---

## 5. Whitespace handling

Proper whitespace handling is the primary motivation for this project.

### 5.1 Default behavior

Ignore the following characters between tokens by default:

- Spaces.
- Tabs.
- Newlines.
- Carriage returns.

The following inputs must be treated as syntactically equivalent:

```c
int x = 100;
```

```c
int x=100;
```

```c
int    x
    =
    100
    ;
```

Whitespace must be handled by the lexer.

Do not remove whitespace from the original source string before tokenization.

The following must not be treated as equivalent:

```c
int x = 100;
```

```c
i n t x = 1 0 0;
```

Whitespace contained within a matched token must be preserved.

For example, if a string literal token matches:

```c
"hello world"
```

The space inside the string must remain part of its lexeme.

### 5.2 Significant whitespace

Provide one optional directive for disabling automatic whitespace handling.

```bnf
%whitespace significant
```

The default is equivalent to:

```bnf
%whitespace ignore
```

When whitespace is significant, whitespace characters must be matched by literal terminals or lexical definitions.

Do not implement indentation-sensitive parsing or automatic indentation tokens.

### 5.3 Ignored input patterns

Allow the user to explicitly define input patterns that the lexer should discard.

```bnf
%ignore /\/\/[^\n]*/

%ignore /\/\*[\s\S]*?\*\//
```

This allows the grammar to accept C-style comments without incorporating comments into every syntactic production.

Multiple `%ignore` directives must be supported.

Ignored patterns should:

- Be matched only at the current token boundary.
- Never interrupt an already matched token.
- Preserve accurate line and column information.
- Never produce parser-visible tokens.
- Never consume zero characters.

When multiple ignored patterns match, prefer the longest returned match.

Ignored patterns take precedence over ordinary tokens at a token boundary.

The `%ignore` directive should remain functional even when automatic whitespace handling is disabled.

---

## 6. Grammar validation

Before testing or generating inputs, validate the grammar definition.

Report errors for:

- Invalid BNF syntax.
- Undefined grammar symbols.
- Duplicate rule definitions.
- Invalid regular expressions.
- Zero-length lexical patterns.
- Unterminated literals.
- Unterminated regex definitions.
- Invalid directives.
- Invalid start symbols.
- Unsupported EBNF syntax.
- Empty alternatives that do not explicitly contain epsilon.
- Grammars whose selected start symbol cannot derive any finite input.

Report warnings for unreachable rules and other obvious, nonfatal issues if inexpensive to implement.

Do not reject left-recursive grammars merely because they are left-recursive.

Do not reject ambiguous grammars.

The application is intended to support general context-free grammars, not exclusively LL(1) grammars.

Example diagnostic:

```text
language.bnf:14:18: error: undefined symbol <value>

<assignment> ::= <value> "=" <expression>
                 ^^^^^^^
```

Invalid grammar files must produce readable diagnostics rather than Python tracebacks.

---

## 7. Parser implementation

Use Lark's Earley parser as the underlying syntactic parsing engine.

Earley parsing is appropriate because it supports general context-free grammars, including grammars containing left recursion and ambiguity.

### 7.1 Processing pipeline

```text
Grammar file
    |
    v
BNF frontend
    |
    v
Internal grammar representation
    |
    +----------------------+
    |                      |
    v                      v
Lexer configuration    Lark grammar
    |                      |
    v                      |
Source text                |
    |                      |
    v                      v
Token stream ----------> Earley parser
                           |
                           v
                    Parse result/tree
```

Implement a custom BNF frontend that converts the user-defined grammar into a shared internal representation.

Translate syntactic productions into a Lark-compatible grammar.

Create a custom lexer adapter that supplies the independently generated tokens to Lark.

Do not rely on Lark's dynamic or contextual lexer to determine the meaning of input tokens.

Preserve all literal tokens in parse trees.

Use Lark's supported custom lexer interface and verify its compatibility with the selected dependency version.

### 7.2 Internal symbol names

Lark imposes different naming conventions for terminals and nonterminals.

Do not require users to follow these conventions.

Map user-defined names into safe, unique internal names.

For example:

```text
<expression-tail> -> rule_0
<declaration>     -> rule_1
<identifier>      -> TOKEN_0
<integer>         -> TOKEN_1
"+"               -> LITERAL_0
```

Maintain bidirectional mappings.

All user-facing diagnostics and trees must display original BNF symbol names rather than internal Lark names.

### 7.3 Start symbol

Use the first syntactic production in the grammar as the default start symbol.

Lexical definitions appearing before syntactic productions do not affect the default start symbol.

Allow users to override the starting symbol through `--start`.

The override may refer to either a syntactic or lexical rule.

### 7.4 Acceptance criteria

Input is valid only if:

1. The entire input can be tokenized successfully.
2. The entire resulting token stream can be derived from the selected start symbol.

Partial matches are not sufficient.

For ambiguous inputs, accepting one valid derivation is sufficient.

Displaying every possible parse tree is outside the initial project scope.

---

## 8. Command-line interface

Provide exactly four primary subcommands:

```text
bnf check
bnf test
bnf generate
bnf tree
```

Use `argparse` for command-line parsing.

All commands must provide `--help`.

The executable must also support `--version`.

The four commands accept aliases `c`, `t`, `g`, and `tr` for `check`, `test`,
`generate`, and `tree`. Every command accepts `-h` for `--help` and `-r` for
`--start`. `test` and `tree` accept `-i` for `--string`. The executable accepts
`-v` for `--version`.

### 8.1 Check

Validate a grammar file without testing any input.

```bash
bnf check language.bnf
```

Example output:

```text
Grammar valid.

Start symbol: <program>
Syntactic rules: 12
Lexical rules: 3
Productions: 27
```

If the grammar is invalid, display the relevant diagnostic and exit with a nonzero status.

### 8.2 Test

Validate a complete source file.

```bash
bnf test language.bnf program.c
```

Validate a literal string.

```bash
bnf test language.bnf --string 'int x = 10;'
```

Validate input supplied through standard input.

```bash
cat program.c | bnf test language.bnf -
```

Validate input against a particular production.

```bash
bnf test language.bnf --start expression \
    --string '10 + 20'
```

Accept both bare and angle-bracketed start symbol names.

Successful output:

```text
VALID
```

Unsuccessful output:

```text
INVALID

program.c:4:9: syntax error

int x = ;
        ^
Expected: <integer>, <identifier>, "("
Found: ";"
```

Invoking `bnf test` without specifying an input source must launch interactive mode.

```bash
bnf test language.bnf
```

### 8.3 Generate

Generate random syntactically valid inputs.

```bash
bnf generate language.bnf
```

Supported options:

```text
--count N       -n N
--start RULE    -r RULE
--seed N        -s N
--max-depth N   -d N
--min-depth N   -m N
--all-rules     -a
```

Examples:

```bash
bnf generate language.bnf --count 10
```

```bash
bnf generate language.bnf \
    --start expression \
    --seed 42 \
    --max-depth 15
```

Default values:

- Count: 1.
- Maximum derivation depth: 30.
- Minimum derivation depth: 1, with a random depth allowance in the upper half
  of the attainable range for each candidate.
- All-rules coverage: disabled.
- Seed: randomly selected unless explicitly supplied.

Depth counts named rule applications along the longest path, including lexical
rules. `--min-depth` is capped at the deepest terminating derivation within
`--max-depth` and the internal expansion budget. Requests above a finite
grammar's longest depth succeed at that depth. A maximum below the start's
minimum terminating depth produces an error.

`--all-rules` requires each generated case's parsed tree to contain every
declared syntactic and lexical rule with a printable, non-whitespace token
descendant. Epsilon and ignored text do not count. The option covers named
rules, not every alternative. Unavailable rules and exhausted coverage attempts
produce a diagnostic and no partial batch.

One generated input should be written directly to standard output, making it possible to redirect the output into a source file.

```bash
bnf generate language.bnf > generated.c
```

When multiple inputs are requested, separate them with a blank line. Document that this is intended for human inspection and is not an unambiguous machine-readable framing format.

### 8.4 Tree

Parse an input and display its concrete parse tree.

```bash
bnf tree language.bnf program.c
```

```bash
bnf tree language.bnf --string '10 + 20' \
    --start expression
```

Example:

```text
<expression>
├── <integer>
│   └── "10"
├── "+"
└── <integer>
    └── "20"
```

The tree must preserve:

- Original nonterminal names.
- Lexical rule names.
- Matched token values.
- Literal punctuation.
- Production nesting.
- Epsilon expansions.

For example:

```text
<expression-tail>
└── ε
```

Do not construct an abstract syntax tree or perform semantic simplification.

---

## 9. Interactive testing mode

Interactive testing should provide functionality comparable to entering strings into BNF Playground.

Launch using:

```bash
bnf test language.bnf
```

Example session:

```text
BNF Workbench

Grammar: language.bnf
Start symbol: <program>

Type :help for available commands.

> int x = 10;
VALID

> int x = ;
INVALID: line 1, column 9
Expected: <integer>
Found: ";"

> :start expression
Start symbol: <expression>

> 10 + 20
VALID

> :tree
Parse tree display enabled.

> 10 + 20
VALID
<expression>
├── <integer>
│   └── "10"
├── "+"
└── <integer>
    └── "20"

> :quit
```

### 9.1 Interactive commands

| Command | Alias | Behavior |
|---|---|---|
| `:help` | `:h` | Display interactive commands |
| `:start RULE` | `:s RULE` | Select a different start symbol |
| `:reload` | `:r` | Reload the grammar file |
| `:rules` | `:rl` | List available rule names |
| `:tree` | `:t` | Toggle parse tree display |
| `:generate [N] [OPTIONS]` | `:g [N] [OPTIONS]` | Generate valid inputs |
| `:quit` | `:q` | Exit the session |

Interactive generation accepts `--count`/`-n`, `--max-depth`/`-d`,
`--min-depth`/`-m`, `--seed`/`-s`, and `--all-rules`/`-a` with the same defaults
and validation as CLI generation. A positional count conflicts with `--count`.
For example, `:g 3 -m 15 -d 25 -a -s 42` generates three cases.

Keep this command set small.

### 9.2 Input editing

Use Prompt Toolkit to provide:

- Command history.
- Arrow-key navigation.
- Cursor movement and text editing.
- Multiline input.
- Standard terminal editing behavior.
- Graceful handling of Ctrl+C and Ctrl+D.

Single-line input should submit when Enter is pressed.

Provide a documented keybinding for inserting additional lines without submitting the input, such as Alt+Enter.

Do not require the user to explicitly indicate that an input is complete using a special source-language terminator.

### 9.3 Automatic grammar reloading

Automatically detect grammar file modifications before processing each newly submitted input.

Use filesystem metadata or a content hash to determine whether the grammar changed.

A background filesystem watcher is unnecessary.

If the updated grammar is valid:

- Replace the current compiled grammar.
- Preserve the current start symbol when possible.
- Notify the user that the grammar was reloaded.

If the updated grammar is invalid:

- Display the grammar error.
- Retain the last successfully loaded grammar.
- Clearly indicate that the current input was not tested against the invalid revision.

The user must not unknowingly test against an outdated grammar.

---

## 10. Random input generation

Implement a simple grammar-based random generator comparable to BNF Playground's generation functionality.

This is not intended to be a full fuzzing framework.

### 10.1 Generation algorithm

Starting from the selected start symbol:

1. Select one of its available productions.
2. Recursively expand syntactic nonterminals.
3. Emit literal terminals directly.
4. Generate matching strings for lexical rules using Exrex.
5. Emit nothing for epsilon.
6. Continue until all syntactic symbols are expanded.

Operate on the internal grammar representation rather than parsing the grammar file again.

### 10.2 Recursive grammar termination

The generator must not expand recursive productions indefinitely.

Before generation, determine which rules can terminate and calculate the minimum derivation depth required by each productive rule.

As generation approaches its depth limit, restrict production selection to alternatives capable of terminating within the remaining depth.

Compute the deepest terminating derivation and potentially visible named rules
for the reachable rule/depth pairs. Select a candidate depth allowance from the
upper half of the attainable range, subject to the requested minimum. Guide a
randomly chosen path toward that depth. Other production choices remain random.
All-rules mode prefers alternatives that can reach additional uncovered rules.

Also impose reasonable internal limits on generated token counts, total expansions, and generation attempts.

If the requested start symbol cannot produce an input within the configured limits, report an error rather than hanging.

### 10.3 Lexical generation

Given:

```bnf
<integer> ::= /[0-9]+/

<identifier> ::= /[a-zA-Z_][a-zA-Z_0-9]*/
```

The generator should produce values such as:

```text
42
819
foo
x17
_test
```

Use Exrex rather than implementing a general regex generator.

Apply finite limits to generated regex repetitions.

Validate generated lexemes using the original compiled regular expressions.

Some Python regular expression constructs may be unsupported by Exrex. Such patterns may still be used for parsing. If generation requires an unsupported pattern, provide a useful error identifying the lexical rule.

### 10.4 Token serialization

Generated token sequences must be converted back into source text without unintentionally merging tokens.

For example, the token sequence:

```text
"int", "x", "=", "10", ";"
```

Could be serialized as:

```c
int x = 10 ;
```

Pretty formatting is not required.

When automatic whitespace handling is enabled, initially separate adjacent generated tokens with spaces.

When whitespace is significant, preserve the exact generated terminal sequence without inserting additional whitespace.

### 10.5 Generated input verification

Every generated input must be reprocessed by the application's lexer and parser before being returned.

Verify the returned tree's named-rule depth against the capped minimum and the
maximum. In all-rules mode, verify visible rule coverage in the returned tree.
Choices discarded by ambiguity resolution do not count as rule coverage.

This is mandatory.

For example, a generated identifier could accidentally match a reserved keyword, changing its token category.

If the generated input is rejected, retry generation within a finite attempt limit.

Never label an invalid input as valid.

When `--seed` is specified, both grammar expansion and lexical generation must be reproducible for the same grammar, options, and dependency versions.

The generator does not need to produce semantically valid programs.

---

## 11. Diagnostics

Differentiate between three major error categories.

### 11.1 Grammar errors

Errors in the `.bnf` file itself.

```text
language.bnf:8:15: grammar error:
undefined symbol <parameter>
```

### 11.2 Lexical errors

Input characters that cannot be recognized as any valid token.

```text
program.c:2:9: lexical error

int x = @;
        ^
Unrecognized character "@"
```

### 11.3 Syntax errors

Valid tokens appearing in an invalid grammatical sequence.

```text
program.c:3:9: syntax error

int x = ;
        ^
Expected: <integer>, <identifier>
Found: ";"
```

Unexpected end-of-input must also be handled.

```text
syntax error: unexpected end of input

int x = 10
          ^
Expected: ";"
```

Diagnostics should include:

- Filename, when available.
- Line number.
- Column number.
- Relevant source line.
- Error position indicator.
- Expected tokens, when available.
- Actual token or character encountered.

Do not implement automatic error recovery.

One useful error per tested input is sufficient.

---

## 12. Unix behavior

The application must behave like a conventional Unix command-line utility.

### Exit statuses

| Status | Meaning |
|---|---|
| 0 | Successful operation or valid input |
| 1 | Input rejected |
| 2 | Invalid grammar or command usage |
| 3 | Operational or generation failure |

Normal results should be written to standard output.

Errors and diagnostics should be written to standard error.

Generated source must not be contaminated with informational output.

The application must work when invoked from:

- Bash.
- Zsh.
- Makefiles.
- Shell scripts.
- Editor-integrated terminals.
- CI environments.

Use plain terminal output by default. Color is optional and must not interfere with redirected output.

No graphical interface, browser, server, or internet connection should be required.

---

## 13. Repository structure

Use a conventional Python package structure.

```text
bnf-workbench/
├── pyproject.toml
├── README.md
├── LICENSE
├── src/
│   └── bnf_workbench/
│       ├── __init__.py
│       ├── __main__.py
│       ├── cli.py
│       ├── grammar.py
│       ├── grammar_parser.py
│       ├── lexer.py
│       ├── parser.py
│       ├── generator.py
│       ├── repl.py
│       ├── tree.py
│       └── diagnostics.py
├── examples/
│   ├── arithmetic.bnf
│   ├── declarations.bnf
│   └── simple_c.bnf
└── tests/
    ├── test_grammar.py
    ├── test_lexer.py
    ├── test_parser.py
    ├── test_generator.py
    └── test_cli.py
```

The structure is a guideline rather than a requirement to create unnecessary modules.

### Module responsibilities

**grammar.py**

Define the shared internal grammar representation.

**grammar_parser.py**

Read traditional BNF syntax and construct the internal representation.

**lexer.py**

Compile lexical rules, perform deterministic tokenization, skip ignored patterns, and track source locations.

**parser.py**

Translate the internal grammar representation into Lark productions and expose the parsing interface.

**generator.py**

Perform bounded randomized grammar expansion and verify generated inputs.

**repl.py**

Implement interactive input testing and grammar reloading.

**tree.py**

Convert internal parse trees into human-readable representations.

**diagnostics.py**

Provide shared error types and diagnostic formatting.

**cli.py**

Handle argument parsing and command dispatch.

Avoid duplicating grammar interpretation logic between components.

---

## 14. Testing requirements

Use pytest.

Every major feature must have automated tests before the project is considered complete.

### 14.1 Grammar frontend tests

Test:

- Ordinary productions.
- Multiple alternatives.
- Recursive rules.
- Forward references.
- Multiline productions.
- Both epsilon notations.
- Single- and double-quoted literals.
- Escaped characters.
- Regex lexical definitions.
- Grammar comments.
- Ignore directives.
- Invalid syntax.
- Undefined symbols.
- Duplicate definitions.
- Invalid regex patterns.
- Unsupported EBNF constructs.

### 14.2 Lexer tests

The following behavior is mandatory.

| Input | Expected behavior |
|---|---|
| `int x = 10;` | Correct tokenization |
| `int x=10;` | Equivalent tokenization |
| `int   x = 10;` | Equivalent tokenization |
| Multiline declaration | Equivalent tokenization |
| `intx` | Single identifier token |
| `integer` | Identifier rather than keyword prefix |
| `==` | Longest matching operator |
| `"hello world"` | Preserved string contents |
| `1 0` | Two integer tokens |
| Unknown characters | Lexical error |
| Ignored comments | No emitted comment tokens |

Verify line and column calculations after multiline whitespace and comments.

### 14.3 Parser tests

Include grammars that are:

- LL(1).
- Left-recursive.
- Right-recursive.
- Ambiguous.
- Nullable.
- Mutually recursive.
- Capable of accepting empty input.

Verify that trailing unconsumed tokens cause rejection.

Verify that the selected start symbol controls parsing.

Verify that lexer decisions are independent of parser expectations.

### 14.4 Generator tests

Verify that:

- Generated strings are accepted by the parser.
- Recursive grammars terminate.
- Maximum depth restrictions are respected.
- Epsilon expansions work.
- Regex-generated values match their definitions.
- Reserved keyword collisions are handled.
- Identical seeds produce identical output.
- Nonproductive grammars fail gracefully.
- Unsupported regex-generation patterns produce diagnostics.
- Impossible generation requests do not hang.

Generate and validate at least several hundred inputs from the example grammars during automated testing.

### 14.5 CLI integration tests

Test:

- Grammar validation.
- File-based parsing.
- String-based parsing.
- Standard input.
- Parse tree output.
- Custom start symbols.
- Random generation.
- Correct exit statuses.
- Separation of standard output and standard error.
- Missing files.
- Invalid arguments.

### 14.6 Interactive tests

Verify:

- Single-line input.
- Multiline input.
- Start symbol changes.
- Manual grammar reloading.
- Automatic grammar reloading.
- Invalid grammar revisions.
- Session termination.
- Parse tree toggling.

---

## 15. Reference acceptance example

Include the following grammar in the examples directory.

```bnf
# Simple C-like language

<program> ::= <declaration> <program> | E

<declaration> ::= <type> <identifier> <declaration-tail>

<declaration-tail> ::= ";"
                     | "=" <expression> ";"
                     | "(" <parameters> ")" <block>

<type> ::= "int" | "void"

<parameters> ::= <parameter> <parameter-tail> | E

<parameter> ::= <type> <identifier>

<parameter-tail> ::= "," <parameter> <parameter-tail> | E

<block> ::= "{" <statements> "}"

<statements> ::= <statement> <statements> | E

<statement> ::= <type> <identifier> <local-declaration-tail>
              | <identifier> "=" <expression> ";"
              | "return" <expression> ";"

<local-declaration-tail> ::= ";"
                           | "=" <expression> ";"

<expression> ::= <primary> <expression-tail>

<expression-tail> ::= "+" <primary> <expression-tail>
                    | "-" <primary> <expression-tail>
                    | E

<primary> ::= <integer>
            | <identifier>
            | "(" <expression> ")"

<identifier> ::= /[a-zA-Z_][a-zA-Z_0-9]*/

<integer> ::= /[0-9]+/

%ignore /\/\/[^\n]*/

%ignore /\/\*[\s\S]*?\*\//
```

The application must successfully validate the following complete source file:

```c
int global = 10;

int main() {
    // Local declaration
    int x = 20;

    int y = global + x;

    y = y - 5;

    return y;
}
```

The following command must succeed:

```bash
bnf test examples/simple_c.bnf program.c
```

The following command must generate valid expressions:

```bash
bnf generate examples/simple_c.bnf \
    --start expression \
    --count 10
```

The following command must display a concrete parse tree:

```bash
bnf tree examples/simple_c.bnf \
    --start expression \
    --string '10 + (20 - 5)'
```

The following inputs must be rejected when tested against the program start symbol:

```c
int x = ;
```

```c
intx = 10;
```

```c
int x = 1 0;
```

```c
int main() {
    return 10
}
```

---

## 16. Implementation phases

### Phase 1 — Project foundation

- Initialize the Python package.
- Configure `pyproject.toml`.
- Configure the `bnf` executable entry point.
- Establish pytest infrastructure.
- Define the internal grammar representation.
- Define shared diagnostic types.

### Phase 2 — BNF frontend

- Implement grammar-file tokenization.
- Implement traditional BNF production parsing.
- Support multiline productions.
- Support epsilon and quoted terminals.
- Support lexical regex definitions.
- Support whitespace and ignore directives.
- Validate grammar definitions.
- Implement `bnf check`.

### Phase 3 — Lexical analysis

- Collect literal terminals.
- Compile regex token definitions.
- Implement deterministic token matching.
- Implement whitespace handling.
- Implement ignored input patterns.
- Track source positions.
- Add comprehensive lexer tests.

This phase is especially important. Correct whitespace and token handling are the project's principal requirements.

### Phase 4 — Parser integration

- Verify Lark Earley compatibility with custom token streams.
- Translate internal productions into Lark grammar definitions.
- Implement the custom lexer adapter.
- Preserve original grammar symbol names.
- Implement full-input validation.
- Implement file, string, and standard-input testing.
- Implement syntax diagnostics.
- Implement concrete parse tree output.

### Phase 5 — Interactive testing

- Integrate Prompt Toolkit.
- Implement the interactive command loop.
- Add history and multiline editing.
- Implement start symbol selection.
- Implement grammar reloading.
- Implement parse tree toggling.

### Phase 6 — Generation

- Calculate productive grammar rules.
- Calculate minimum derivation depths.
- Implement bounded randomized expansion.
- Integrate Exrex.
- Serialize generated tokens.
- Validate every generated input.
- Implement deterministic seed handling.
- Implement `bnf generate`.

### Phase 7 — Documentation and completion

- Add example grammars.
- Document the complete grammar syntax.
- Document lexical precedence.
- Document installation and command usage.
- Document supported regex features and generation limitations.
- Run all automated tests.
- Remove unnecessary dependencies and unused code.
- Verify operation on Linux.

---

## 17. Installation and distribution

The application should be installable directly from its repository.

```bash
git clone <repository-url>
cd bnf-workbench
pipx install .
```

For development:

```bash
python -m venv .venv
source .venv/bin/activate

pip install -e '.[dev]'

pytest
```

Configure a standard console script entry point in `pyproject.toml`.

The user must be able to invoke:

```bash
bnf --help
```

from any directory after installation.

Do not require users to manually install or configure individual runtime dependencies.

Pin or constrain dependency versions to a tested compatible range.

---

## 18. Explicit non-goals

Do not implement the following:

- EBNF syntax.
- Parser source-code generation.
- Compiler construction.
- Semantic analysis.
- Type checking.
- Symbol tables.
- AST generation.
- LL(1) verification.
- FIRST and FOLLOW set calculation.
- Predictive parsing tables.
- Automatic grammar transformations.
- General grammar ambiguity analysis.
- Coverage-guided fuzzing.
- Differential compiler testing.
- External compiler execution.
- Test-case minimization.
- Full-screen terminal interfaces.
- Graphical interfaces.
- Web interfaces.
- Language servers.
- Plugin systems.
- Semantic constraints.
- Grammar imports or module systems.
- Indentation-sensitive parsing.

These are potentially useful features but are outside the intended project scope.

---

## 19. Development principles

Prioritize correctness, simplicity, maintainability, and usability.

Prefer established dependencies over custom implementations of complicated parsing algorithms.

Do not introduce unnecessary abstraction layers, configuration systems, design patterns, or architectural complexity.

Use type annotations throughout the Python implementation.

Write descriptive function and variable names.

Keep grammar loading, lexical analysis, parsing, and generation logically separated.

Ensure expected errors do not expose internal implementation details or Python tracebacks.

Every component must operate on the same internal grammar representation.

The application should remain small enough that a single developer can comfortably understand and maintain the entire codebase.

## 20. Definition of done

The project is complete when a user can:

1. Install the application locally.
2. Write a grammar using genuine BNF with optional regex lexical definitions.
3. Validate that grammar from the command line.
4. Interactively enter strings and receive accurate validation results.
5. Validate complete, normally formatted source files.
6. Modify the grammar without restarting the interactive session.
7. Display concrete parse trees.
8. Generate random syntactically valid inputs.
9. Use the application entirely offline.
10. Run all automated tests successfully.

The final product should feel like a small, native Unix utility implementing the essential functionality of BNF Playground, with a proper lexer and native whitespace handling.
