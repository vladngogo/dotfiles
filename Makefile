PYTHON ?= python3

.PHONY: check lint test test-agents smoke

check: lint test test-agents

# Tracked shell scripts by suffix, plus extensionless ones found by shebang
# (bin/keystash, agents/bin/agent-link), so a new helper needs no edit here.
# The list is built in the recipe: make 3.81 (macOS) starts a comment at the
# `#` of a shebang inside `$(shell ...)`.
lint:
	@shellcheck $$({ git ls-files '*.sh' '*.bash'; \
		git grep -lIE '^#!.*(ba|da|k|z)?sh' -- .; } | sort -u)

test:
	$(PYTHON) -m unittest discover -s tests -v

test-agents:
	$(PYTHON) -m unittest discover -s agents/tests -v

# Opt-in: downloads the locked plugins and builds parsers in a disposable home.
smoke:
	bash tests/smoke_nvim.sh
