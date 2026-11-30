CC ?= cc
CFLAGS ?= -O2
NVIM ?= nvim

.PHONY: all test clean

all: parser/bnf_workbench.so

parser/bnf_workbench.so: src/parser.c src/tree_sitter/parser.h
	mkdir -p parser
	$(CC) $(CFLAGS) -std=c11 -fPIC -shared -I src src/parser.c -o $@

test: all
	npm test
	$(NVIM) --headless -u NONE -i NONE -n -l test/neovim.lua
	$(NVIM) --headless -u NONE -i NONE -n -l test/runtime.lua

clean:
	rm -f parser/bnf_workbench.so
