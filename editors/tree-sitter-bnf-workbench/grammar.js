/// <reference types="tree-sitter-cli/dsl" />
// @ts-check

module.exports = grammar({
  name: "bnf_workbench",

  extras: (symbols) => [
    /[\s\u001c-\u001f\u0085\u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000]+/,
    symbols.comment,
  ],

  // A name begins either another reference or a definition, depending on the next token.
  conflicts: (symbols) => [[symbols.alternative]],

  rules: {
    source_file: (symbols) => repeat(choice(
      symbols.syntactic_rule,
      symbols.lexical_rule,
      symbols.whitespace_directive,
      symbols.ignore_directive,
    )),

    syntactic_rule: (symbols) => seq(
      field("name", symbols.rule_name),
      "::=",
      symbols.alternatives,
    ),

    lexical_rule: (symbols) => seq(
      field("name", symbols.rule_name),
      "::=",
      field("pattern", symbols.regex),
    ),

    alternatives: (symbols) => seq(symbols.alternative, repeat(seq("|", symbols.alternative))),

    alternative: (symbols) => choice(
      symbols.epsilon,
      repeat1(choice(symbols.reference, symbols.literal)),
    ),

    reference: (symbols) => symbols.rule_name,

    rule_name: () => token(/<[A-Za-z_][A-Za-z0-9_-]*>/),

    epsilon: () => choice("E", "ε"),

    literal: () => token(choice(
      /"([^"\\\r\n]|\\[\\"'ntr])+"/,
      /'([^'\\\r\n]|\\[\\"'ntr])+'/,
    )),

    regex: () => token(/\/([^/\\\r\n]|\\[^\r\n])*\//),

    whitespace_directive: () => seq(
      "%whitespace",
      field("mode", choice("ignore", "significant")),
    ),

    ignore_directive: (symbols) => seq("%ignore", field("pattern", symbols.regex)),

    comment: () => token(/#[^\r\n]*/),
  },
});
