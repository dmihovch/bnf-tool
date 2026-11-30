((syntactic_rule name: (rule_name) @function)
  (#offset! @function 0 1 0 -1))
((lexical_rule name: (rule_name) @type)
  (#offset! @type 0 1 0 -1))

((reference (rule_name) @function)
  (#not-bnf-lexical? @function)
  (#offset! @function 0 1 0 -1))
((reference (rule_name) @type)
  (#bnf-lexical? @type)
  (#offset! @type 0 1 0 -1))

(literal) @string
(regex) @string.regexp
(comment) @comment
(epsilon) @constant.builtin

["%whitespace" "%ignore"] @keyword.directive
["ignore" "significant"] @keyword
"::=" @operator
"|" @punctuation.delimiter
