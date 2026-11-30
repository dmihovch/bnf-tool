if vim.g.loaded_bnf_workbench then
  return
end
vim.g.loaded_bnf_workbench = true

vim.filetype.add({ extension = { bnf = "bnf_workbench" } })
require("bnf_workbench").register()
