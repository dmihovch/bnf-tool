local M = {}

---@class bnf_workbench.Definition
---@field row integer Zero-based row.
---@field column integer Zero-based byte column.
---@field is_lexical boolean

---@class bnf_workbench.Index
---@field changedtick integer
---@field definitions table<string, bnf_workbench.Definition>

---@type table<integer, bnf_workbench.Index>
local indexes = {}

---@return nil
local function set_highlights()
  vim.api.nvim_set_hl(0, "@function.bnf_workbench", { default = true, link = "@constant.builtin" })
  vim.api.nvim_set_hl(0, "@constant.builtin.bnf_workbench", { default = true, link = "@function" })
  vim.api.nvim_set_hl(0, "@keyword.directive.bnf_workbench", { default = true, link = "@function" })
end

---@param root TSNode
---@param buffer integer
---@return table<string, bnf_workbench.Definition>
local function definitions_for(root, buffer)
  local changedtick = vim.api.nvim_buf_get_changedtick(buffer)
  local cached = indexes[buffer]
  if cached and cached.changedtick == changedtick then
    return cached.definitions
  end

  ---@type table<string, bnf_workbench.Definition>
  local definitions = {}
  for child in root:iter_children() do
    local kind = child:type()
    if kind == "syntactic_rule" or kind == "lexical_rule" then
      local name = child:field("name")[1]
      if name then
        local spelling = vim.treesitter.get_node_text(name, buffer)
        if not definitions[spelling] then
          local row, column = name:start()
          definitions[spelling] = {
            row = row,
            column = column,
            is_lexical = kind == "lexical_rule",
          }
        end
      end
    end
  end
  indexes[buffer] = { changedtick = changedtick, definitions = definitions }
  return definitions
end

---@param match TSQueryMatch
---@param _pattern integer
---@param source integer|string
---@param predicate (string|integer)[]
---@return boolean
local function is_lexical_reference(match, _pattern, source, predicate)
  local capture = predicate[2]
  if type(source) ~= "number" or type(capture) ~= "number" then
    return false
  end
  local nodes = match[capture]
  if not nodes or not nodes[1] then
    return false
  end
  local name = nodes[1]
  local root = name
  local parent = root:parent()
  while parent do
    root = parent
    parent = root:parent()
  end
  local definition = definitions_for(root, source)[vim.treesitter.get_node_text(name, source)]
  return definition ~= nil and definition.is_lexical
end

---@return boolean
function M.goto_definition()
  local buffer = vim.api.nvim_get_current_buf()
  local parser = vim.treesitter.get_parser(buffer, "bnf_workbench")
  local tree = parser:parse()[1]
  local name = vim.treesitter.get_node({ bufnr = buffer })
  if not name or name:type() ~= "rule_name" then
    vim.notify("BNF Workbench: cursor is not on a production name.", vim.log.levels.INFO)
    return false
  end

  local spelling = vim.treesitter.get_node_text(name, buffer)
  local definition = definitions_for(tree:root(), buffer)[spelling]
  if not definition then
    vim.notify("BNF Workbench: no definition for " .. spelling .. ".", vim.log.levels.WARN)
    return false
  end

  vim.cmd("normal! m'")
  vim.api.nvim_win_set_cursor(0, { definition.row + 1, definition.column })
  vim.cmd("normal! zv")
  return true
end

---@return nil
function M.register()
  vim.treesitter.query.add_predicate("bnf-lexical?", is_lexical_reference, { force = true })
  local group = vim.api.nvim_create_augroup("bnf_workbench", { clear = true })
  set_highlights()
  vim.api.nvim_create_autocmd("ColorScheme", { group = group, callback = set_highlights })
  vim.api.nvim_create_autocmd("BufWipeout", {
    group = group,
    ---@param event vim.api.keyset.create_autocmd.callback_args
    ---@return nil
    callback = function(event)
      indexes[event.buf] = nil
    end,
  })
end

return M
