.PHONY: push pull ready lint brewfile-lint brewfile-lint-online ansible-lint shellcheck llm-sync llm-sync-test run pyinfra-lint pyinfra-test pyinfra-dry lint-skills test-lint-skills agent-tool-usage test-agent-tool-usage secret-scan install-hooks

BOOTSTRAP_FILES := $(shell find bootstrap -name '*.yml') bootstrap/.ansible-lint bootstrap/hosts
SHELL_FILES     := install.sh bootstrap/run.sh
PYINFRA_FILES   := $(shell find bootstrap-pyinfra -name '*.py' -not -path '*/.venv/*')

# Sentinel files track last successful lint run so make skips if nothing changed
.cache/ansible-lint.ok: $(BOOTSTRAP_FILES)
	cd bootstrap && uvx ansible-lint@26.4.0 playbook.yml
	@mkdir -p .cache && touch $@

.cache/shellcheck.ok: $(SHELL_FILES)
	@command -v shellcheck >/dev/null 2>&1 || brew install shellcheck
	shellcheck $(SHELL_FILES)
	@mkdir -p .cache && touch $@

.cache/pyinfra-lint.ok: $(PYINFRA_FILES)
	cd bootstrap-pyinfra && uv run ruff check . && uv run ruff format --check . && uv run mypy .
	@mkdir -p .cache && touch $@

.cache/brewfile-lint.ok: Brewfile Brewfile.linux bootstrap-pyinfra/brewfile_lint.py
	cd bootstrap-pyinfra && uv run python brewfile_lint.py ../Brewfile ../Brewfile.linux
	@mkdir -p .cache && touch $@

# Named targets for convenience
brewfile-lint: .cache/brewfile-lint.ok
# Asks brew whether every name exists / is deprecated; needs network, so not part of `ready`
brewfile-lint-online:
	cd bootstrap-pyinfra && uv run python brewfile_lint.py --online ../Brewfile ../Brewfile.linux
ansible-lint: .cache/ansible-lint.ok
shellcheck:   .cache/shellcheck.ok
pyinfra-lint: .cache/pyinfra-lint.ok

# No sentinel — always live, since it reflects this machine's actual current state
pyinfra-dry:
	cd bootstrap-pyinfra && uv run pyinfra -y inventory.py main.py --dry

# Deterministic lint for .claude/skills, agents, commands — frontmatter name/dirname
# drift and dangling `X` skill cross-references (see the script's module docstring
# for the check list). NOT yet in `ready`: there's existing findings to triage first.
lint-skills:
	./stapler-scripts/lint-claude-kb

# Unit tests for the linter itself, against synthetic fixtures — not the live repo.
test-lint-skills:
	python3 stapler-scripts/test_lint_claude_kb.py

# Runs every test_*.py in $(1) with uv, keeps going after a failure, then exits
# non-zero naming the failed files (a bare `for` loop returns only the last status).
define run_tests
cd $(1) && failed=""; for t in test_*.py; do uv run "$$t" || failed="$$failed $$t"; done; if [ -n "$$failed" ]; then echo "FAILED:$$failed" >&2; exit 1; fi
endef

llm-sync-test:
	$(call run_tests,stapler-scripts/llm-sync)

pyinfra-test:
	$(call run_tests,bootstrap-pyinfra)

# Guards run_tests: the canary dir holds one failing test sorted before a passing one;
# the recipe must exit non-zero, name the failing file, and still run the later test.
test-runner-canary:
	@out=$$($(call run_tests,bootstrap-pyinfra/canary) 2>&1); rc=$$?; echo "$$out"; \
	if [ $$rc -eq 0 ]; then echo "canary: run_tests exited 0 despite a failing test" >&2; exit 1; fi; \
	echo "$$out" | grep -q "FAILED: test_a_fail.py" || { echo "canary: failing file not named" >&2; exit 1; }; \
	echo "$$out" | grep -q CANARY_Z_RAN || { echo "canary: later test did not run" >&2; exit 1; }; \
	echo "canary ok"

# Evidence-based tool/skill usage per agent type, mined from real session
# history across every project (~/.claude/projects) — use before deciding
# which agents to scope `tools:` for. Pass an agent name for per-invocation
# detail: ./stapler-scripts/agent-tool-usage-report code-refactoring
agent-tool-usage:
	./stapler-scripts/agent-tool-usage-report

test-agent-tool-usage:
	python3 stapler-scripts/test_agent_tool_usage_report.py

# Scans full history plus working tree; allowlists live in .gitleaks.toml
secret-scan:
	gitleaks detect --no-banner --redact --config .gitleaks.toml

# core.hooksPath is per clone; `make ready` stays the real gate
install-hooks:
	git config core.hooksPath .githooks

# Run all checks — use this before pushing
ready: .cache/ansible-lint.ok .cache/shellcheck.ok .cache/pyinfra-lint.ok .cache/brewfile-lint.ok llm-sync-test pyinfra-test test-runner-canary secret-scan
	@echo "All checks passed."

lint: ready

run: ready
	./bootstrap/run.sh

push: ready
	git push

pull:
	git pull

llm-sync:
	uv run --directory stapler-scripts/llm-sync main.py
