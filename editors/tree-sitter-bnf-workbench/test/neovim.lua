vim.opt.runtimepath:prepend(vim.fn.getcwd())
vim.cmd("filetype plugin on")
vim.cmd("runtime plugin/bnf_workbench.lua")

local editor = require("bnf_workbench")
local checks = 0

---@param condition boolean
---@param message string
---@return nil
local function check(condition, message)
  assert(condition, message)
  checks = checks + 1
end

---@param text string
---@return TSNode
local function parse(text)
  return vim.treesitter.get_string_parser(text, "bnf_workbench"):parse()[1]:root()
end

---@param lines string[]
---@return integer
local function open_buffer(lines)
  local buffer = vim.api.nvim_create_buf(true, false)
  vim.api.nvim_set_current_buf(buffer)
  vim.api.nvim_buf_set_lines(buffer, 0, -1, false, lines)
  vim.bo[buffer].filetype = "bnf_workbench"
  return buffer
end

---@param row integer
---@param column integer
---@return string[]
local function captures_at(row, column)
  local root = vim.treesitter.get_parser():parse()[1]:root()
  local query = assert(vim.treesitter.query.get("bnf_workbench", "highlights"))
  ---@type string[]
  local names = {}
  for identifier, node, metadata in query:iter_captures(root, 0, row, row + 1) do
    local range = vim.treesitter.get_range(node, 0, metadata[identifier])
    if (row > range[1] or (row == range[1] and column >= range[2]))
        and (row < range[4] or (row == range[4] and column < range[5])) then
      names[#names + 1] = query.captures[identifier]
    end
  end
  return names
end

vim.api.nvim_set_hl(0, "@constant.builtin", { fg = "#c678dd" })
vim.api.nvim_set_hl(0, "@function", { fg = "#61afef" })
for group, foreground in pairs({
  ["@function.bnf_workbench"] = 0xc678dd,
  ["@constant.builtin.bnf_workbench"] = 0x61afef,
  ["@keyword.directive.bnf_workbench"] = 0x61afef,
}) do
  check(vim.api.nvim_get_hl(0, { name = group, link = false }).fg == foreground, "BNF color: " .. group)
end
vim.api.nvim_set_hl(0, "@function.bnf_workbench", { fg = "#123456" })
editor.register()
check(vim.api.nvim_get_hl(0, { name = "@function.bnf_workbench", link = false }).fg == 0x123456,
  "User highlight override is preserved")
vim.cmd.colorscheme("default")
for group, target in pairs({
  ["@function.bnf_workbench"] = "@constant.builtin",
  ["@constant.builtin.bnf_workbench"] = "@function",
  ["@keyword.directive.bnf_workbench"] = "@function",
}) do
  check(vim.api.nvim_get_hl(0, { name = group }).link == target, "BNF color after colorscheme: " .. group)
end

---@param row integer
---@param column integer
---@param capture string
---@return nil
local function check_highlight(row, column, capture)
  local names = captures_at(row, column)
  check(#names == 1 and names[1] == capture, "Expected " .. capture .. ": " .. vim.inspect(names))
end

for _, example in ipairs({ "arithmetic", "declarations", "simple_c" }) do
  vim.cmd("edit ../../examples/" .. example .. ".bnf")
  check(vim.bo.filetype == "bnf_workbench", ".bnf filetype detection")
  local tree = vim.treesitter.get_parser():parse()[1]
  check(not tree:root():has_error(), "Parse real example " .. example)
  check(vim.fn.maparg("gd", "n", false, true).buffer == 1, "Buffer-local gd mapping")
end

for _, ending in ipairs({ "\n", "\r\n", "\r" }) do
  local text = table.concat({
    "# <fake> ::= /no/",
    "<Root>",
    " ::= <word> | ε",
    "<word> ::= /[a-z]+/",
  }, ending)
  local root = parse(text)
  check(not root:has_error(), "Original line endings " .. vim.inspect(ending))
  check(root:named_child_count() == 3, "Comment and two definitions across line endings")
end

check(not parse('<root>\194\133::=\194\160"λ"\28<next> ::= E'):has_error(), "Python Unicode whitespace")

for _, invalid in ipairs({
  '<root> ::= <word>*',
  '<root> ::= <word>+',
  '<root> ::= <word>?',
  '<root> ::= ("x" | "y")',
  '<root> ::= | "x"',
  '<root> ::= "x" |',
  '<root> ::= E "x"',
  '<root> ::= /x/ | "y"',
  '<root> ::= "x" /y/',
  '<1bad> ::= E',
  '<bad name> ::= E',
  '<root> ::= ""',
  [[<root> ::= "\q"]],
  '<root> ::= "unterminated',
  '<root> ::= "raw\nnewline"',
  '<root> ::= /unterminated',
  '<root> ::= /raw\rnewline/',
  '%unknown /pattern/',
  '%whitespace unsupported',
  '%ignore "literal"',
}) do
  check(parse(invalid):has_error(), "Reject unsupported structure: " .. invalid)
end

local lines = {
  '# <Word> ::= /fake/ <Root> ::= E',
  '<Root> ::= "λ <Word>" <Word> <word> <later-rule> <missing>',
  '<Word> ::= /[A-Z]+/',
  '<word> ::= "lower"',
  '<later-rule>',
  '  ::= <Root> | E | ε',
  '<Word> ::= "duplicate"',
  '<fake-string> ::= "<missing> ::= /fake/"',
  '<fake-regex> ::= /<missing> ::= E/',
  '%whitespace ignore',
  [[%ignore /#[^\n]*/]],
}
local buffer = open_buffer(lines)
local lexical_column = assert(lines[2]:find("<Word>", 22, true)) - 1
local syntactic_column = assert(lines[2]:find("<word>", 1, true)) - 1
local later_column = assert(lines[2]:find("<later-rule>", 1, true)) - 1
local missing_column = assert(lines[2]:find("<missing>", 1, true)) - 1

check_highlight(1, 1, "function")
check_highlight(2, 1, "type")
check_highlight(1, lexical_column + 1, "type")
check_highlight(1, syntactic_column + 1, "function")
check_highlight(1, later_column + 1, "function")
check_highlight(1, missing_column + 1, "function")
check_highlight(0, 2, "comment")
check_highlight(1, 13, "string")
check_highlight(2, 13, "string.regexp")
check_highlight(5, 15, "constant.builtin")
check_highlight(5, 19, "constant.builtin")
check_highlight(9, 0, "keyword.directive")
check_highlight(10, 0, "keyword.directive")
check_highlight(9, 12, "keyword")
for _, position in ipairs({
  { 1, 0, #"<Root>" }, { 2, 0, #"<Word>" }, { 4, 0, #"<later-rule>" },
  { 1, lexical_column, #"<Word>" }, { 1, syntactic_column, #"<word>" },
  { 1, later_column, #"<later-rule>" }, { 1, missing_column, #"<missing>" },
}) do
  check(#captures_at(position[1], position[2]) == 0, "Opening production bracket is plain")
  check(#captures_at(position[1], position[2] + position[3] - 1) == 0, "Closing production bracket is plain")
end

local locals = assert(vim.treesitter.query.get("bnf_workbench", "locals"))
local root = vim.treesitter.get_parser():parse()[1]:root()
local definition_count, reference_count = 0, 0
for identifier in locals:iter_captures(root, buffer) do
  if locals.captures[identifier] == "local.definition" then
    definition_count = definition_count + 1
  elseif locals.captures[identifier] == "local.reference" then
    reference_count = reference_count + 1
  end
end
check(definition_count == 7 and reference_count == 5, "Locals exclude fake definitions in text")

for column = lexical_column, lexical_column + #"<Word>" - 1 do
  vim.api.nvim_win_set_cursor(0, { 2, column })
  vim.cmd("normal gd")
  check(vim.deep_equal(vim.api.nvim_win_get_cursor(0), { 3, 0 }), "gd on every name byte")
end

vim.api.nvim_win_set_cursor(0, { 2, syntactic_column + 1 })
vim.cmd("normal gd")
check(vim.deep_equal(vim.api.nvim_win_get_cursor(0), { 4, 0 }), "Case-sensitive syntactic goto")
vim.cmd([[execute "normal! \<C-o>"]])
check(vim.deep_equal(vim.api.nvim_win_get_cursor(0), { 2, syntactic_column + 1 }), "Ctrl-O returns")

vim.api.nvim_win_set_cursor(0, { 2, later_column + 1 })
check(editor.goto_definition(), "Forward goto to multiline head")
check(vim.deep_equal(vim.api.nvim_win_get_cursor(0), { 5, 0 }), "Multiline definition location")

vim.api.nvim_win_set_cursor(0, { 6, 8 })
check(editor.goto_definition(), "Recursive reference goto")
check(vim.deep_equal(vim.api.nvim_win_get_cursor(0), { 2, 0 }), "Recursive goto targets head")

---@type string[]
local notifications = {}
local original_notify = vim.notify
---@param message string
---@return nil
local function record_notification(message)
  notifications[#notifications + 1] = message
end
vim.notify = record_notification

vim.api.nvim_win_set_cursor(0, { 2, missing_column + 1 })
check(not editor.goto_definition(), "Undefined reference has no jump")
check(vim.deep_equal(vim.api.nvim_win_get_cursor(0), { 2, missing_column + 1 }), "Missing target keeps cursor")
for _, position in ipairs({ { 1, 3 }, { 2, 13 }, { 9, 20 } }) do
  vim.api.nvim_win_set_cursor(0, position)
  check(not editor.goto_definition(), "Text and comments do not navigate")
end
check(#notifications == 4, "Navigation failures explain the missing target")
vim.notify = original_notify

local other_buffer = open_buffer({ '<Word> ::= "other file"' })
vim.api.nvim_set_current_buf(buffer)
vim.api.nvim_buf_set_lines(buffer, 2, 3, false, { '<Word> ::= "now syntactic"' })
check_highlight(1, lexical_column + 1, "function")
vim.api.nvim_buf_set_lines(buffer, 0, 0, false, { "# unsaved insertion" })
vim.api.nvim_win_set_cursor(0, { 3, lexical_column + 1 })
check(editor.goto_definition(), "Goto follows unsaved edits")
check(vim.deep_equal(vim.api.nvim_win_get_cursor(0), { 4, 0 }), "Updated target position")
check(vim.api.nvim_get_current_buf() == buffer, "Goto remains in the same buffer")

vim.api.nvim_buf_set_lines(buffer, 3, 4, false, {})
vim.api.nvim_buf_set_lines(buffer, 6, 7, false, {})
vim.api.nvim_win_set_cursor(0, { 3, lexical_column + 1 })
vim.notify = record_notification
check(not editor.goto_definition(), "Removed definition does not resolve in another file")
vim.notify = original_notify

vim.api.nvim_set_current_buf(other_buffer)
vim.api.nvim_win_set_cursor(0, { 1, 1 })
check(editor.goto_definition(), "Another buffer has its own definitions")
vim.api.nvim_buf_delete(buffer, { force = true })

vim.bo.filetype = "text"
check(vim.fn.maparg("gd", "n", false, true).buffer ~= 1, "Filetype change removes gd")
check(vim.bo.commentstring ~= "# %s", "Filetype change restores commentstring")

print("Neovim behavioral checks passed: " .. checks)
vim.cmd("qa!")
