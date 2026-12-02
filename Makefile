PYTHON ?= python3

.PHONY: check lint test test-agents smoke

check: lint test test-agents

# Tracked shell scripts by suffix, plus extensionless ones found by a shebang
# on line 1 (bin/keystash, agents/bin/agent-link), so a new helper needs no
# edit here. awk stops at line 1 so a documentation fence quoting `#!/bin/bash`
# is not passed to shellcheck; the `[/ ]` before the name keeps `fish` out.
# The list is built in the recipe: make 3.81 (macOS) starts a comment at the
# `#` of a shebang inside `$(shell ...)`.
lint:
	@shellcheck $$({ git ls-files '*.sh' '*.bash'; \
		git ls-files -z | xargs -0 awk 'FNR == 1 && /^#!.*[/ ](ba|da|k|z)?sh([[:space:]]|$$)/ { print FILENAME }'; \
		} | sort -u)

test:
	$(PYTHON) -m unittest discover -s tests -v

test-agents:
	$(PYTHON) -m unittest discover -s agents/tests -v

# Opt-in: downloads the locked plugins and builds parsers in a disposable home.
smoke:
	bash tests/smoke_nvim.sh
