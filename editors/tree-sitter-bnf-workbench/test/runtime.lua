local editor_directory = vim.fn.getcwd()
local test_directory = vim.fn.tempname() .. " startup with spaces 'λ'"
local data_directory = test_directory .. "/data/bnf-startup-check"
local site_directory = data_directory .. "/site"
local check_path = test_directory .. "/check.lua"
local example_path = test_directory .. "/example.bnf"

---@return nil
local function run_startup_checks()
  for _, relative_path in ipairs({
    "plugin/bnf_workbench.lua", "lua/bnf_workbench.lua", "ftplugin/bnf_workbench.lua",
    "parser/bnf_workbench.so", "queries/bnf_workbench",
  }) do
    local destination = site_directory .. "/" .. relative_path
    vim.fn.mkdir(vim.fn.fnamemodify(destination, ":h"), "p")
    assert(vim.uv.fs_symlink(editor_directory .. "/" .. relative_path, destination))
  end
  vim.fn.writefile({ "<root> ::= <word>", "<word> ::= /[a-z]+/" }, example_path)
  vim.fn.writefile(vim.split([=[
assert(vim.g.loaded_bnf_workbench, "The installed runtime was not loaded")
assert(vim.bo.filetype == "bnf_workbench", "BNF filetype was not detected")
assert(not vim.treesitter.get_parser():parse()[1]:root():has_error(), "Parser rejected the grammar")
assert(vim.treesitter.highlighter.active[vim.api.nvim_get_current_buf()], "Highlighter did not start")
assert(vim.treesitter.get_captures_at_pos(0, 0, 1)[1].capture == "function", "Syntactic capture missing")
assert(vim.treesitter.get_captures_at_pos(0, 1, 1)[1].capture == "type", "Lexical capture missing")
vim.api.nvim_win_set_cursor(0, {1, 13})
vim.cmd("normal gd")
assert(vim.api.nvim_win_get_cursor(0)[1] == 2, "Definition jump failed")
local registrations = #vim.api.nvim_get_autocmds({group = "bnf_workbench"})
dofile(vim.fn.stdpath("data") .. "/site/plugin/bnf_workbench.lua")
assert(#vim.api.nvim_get_autocmds({group = "bnf_workbench"}) == registrations, "Plugin loaded twice")
assert(not vim.tbl_contains(vim.opt.runtimepath:get(), vim.env.BNF_EDITOR_DIRECTORY), "Runtime path was patched")
]=], "\n", { plain = true }), check_path)

  local configurations = {
    native = "",
    disabled_native = [[
vim.opt.packpath = vim.env.VIMRUNTIME
vim.opt.loadplugins = false
vim.cmd("filetype plugin on")
vim.cmd("runtime! plugin/*.lua")
]],
  }
  for name, configuration in pairs(configurations) do
    local configuration_path = test_directory .. "/" .. name .. ".lua"
    vim.fn.writefile(vim.split(configuration, "\n", { plain = true }), configuration_path)
    local result = vim.system({
      vim.v.progpath, "--headless", "-u", configuration_path, "-i", "NONE", "-n", example_path,
      "-c", "lua local success, failure = pcall(dofile, vim.env.BNF_STARTUP_CHECK); "
        .. "if not success then io.stderr:write(tostring(failure)..'\\n'); vim.cmd('cquit 1') end",
      "-c", "qa!",
    }, {
      text = true,
      env = {
        XDG_DATA_HOME = test_directory .. "/data",
        XDG_CONFIG_HOME = test_directory .. "/config",
        XDG_STATE_HOME = test_directory .. "/state",
        XDG_CACHE_HOME = test_directory .. "/cache",
        NVIM_APPNAME = "bnf-startup-check",
        NVIM_LOG_FILE = test_directory .. "/nvim.log",
        BNF_STARTUP_CHECK = check_path,
        BNF_EDITOR_DIRECTORY = editor_directory,
      },
    }):wait()
    assert(result.code == 0, name .. ": " .. (result.stdout or "") .. (result.stderr or ""))
  end
end

local success, failure = pcall(run_startup_checks)
vim.fn.delete(test_directory, "rf")
assert(success, failure)
print("Neovim startup modes passed: 2")
vim.cmd("qa!")
