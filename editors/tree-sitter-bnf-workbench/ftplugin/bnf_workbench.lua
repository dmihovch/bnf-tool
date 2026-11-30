if vim.b.did_bnf_workbench_ftplugin then
  return
end
local is_started, failure = pcall(vim.treesitter.start, 0, "bnf_workbench")
if not is_started then
  vim.notify("BNF Workbench: build the editor parser with make. " .. tostring(failure), vim.log.levels.ERROR)
  return
end
vim.b.did_bnf_workbench_ftplugin = true

vim.bo.commentstring = "# %s"
vim.keymap.set("n", "gd", require("bnf_workbench").goto_definition, {
  buffer = true,
  desc = "Go to BNF production definition",
})
vim.b.undo_ftplugin = (vim.b.undo_ftplugin and (vim.b.undo_ftplugin .. " | ") or "")
  .. "setlocal commentstring<"
  .. " | lua pcall(vim.keymap.del, 'n', 'gd', { buffer = 0 });"
  .. " vim.treesitter.stop(); vim.b.did_bnf_workbench_ftplugin = nil"
