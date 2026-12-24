PYTHON ?= python3

.PHONY: check lint test test-agents smoke smoke-tray

check: lint test test-agents

# Tracked shell scripts by suffix, plus extensionless ones found by a shebang
# on line 1 (bin/keystash, agents/bin/agent-link), so a new helper needs no
# edit here. Only line 1 is read, so a documentation fence quoting
# `#!/bin/bash` is not passed to shellcheck; `[/ ]` before the name keeps
# `fish` out. Built in the recipe because make 3.81 (macOS) starts a comment at
# the `#` of a shebang inside `$(shell ...)`.
lint:
	@shellcheck $$( { git ls-files '*.sh' '*.bash'; \
		git ls-files | while IFS= read -r f; do \
			head -n 1 "$$f" 2>/dev/null | grep -qE '^#!.*[/ ](ba|da|k|z)?sh([[:space:]]|$$)' \
				&& printf '%s\n' "$$f"; \
		done; } | sort -u )

test:
	$(PYTHON) -m unittest discover -s tests -v

test-agents:
	$(PYTHON) -m unittest discover -s agents/tests -v

# Opt-in: downloads the locked plugins and builds parsers in a disposable home.
smoke:
	bash tests/smoke_nvim.sh

smoke-tray:
	/usr/bin/python3 tests/smoke_tray.py
