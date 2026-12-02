PYTHON ?= python3
SHELL_SCRIPTS := $(wildcard *.sh shell/*.sh tests/*.sh evals/*.sh .github/scripts/*.sh)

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
