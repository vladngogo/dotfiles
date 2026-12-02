PYTHON ?= python3
# Suffixed scripts plus extensionless ones found by shebang (bin/keystash,
# agents/bin/agent-link), so a new helper is linted without editing this list.
SHELL_SCRIPTS := $(shell { git ls-files '*.sh' '*.bash'; \
	git grep -lIE '^#!.*(ba|da|k|z)?sh' -- .; } | sort -u)

.PHONY: check lint test test-agents smoke

check: lint test test-agents

lint:
	shellcheck $(SHELL_SCRIPTS)

test:
	$(PYTHON) -m unittest discover -s tests -v

test-agents:
	$(PYTHON) -m unittest discover -s agents/tests -v

# Opt-in: downloads the locked plugins and builds parsers in a disposable home.
smoke:
	bash tests/smoke_nvim.sh
