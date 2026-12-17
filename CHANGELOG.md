# Changelog

All notable changes to this project will be documented in this file.

## [Unreleased]

### Fixed
- `vault-keyring.py` now rejects unexpected CLI arguments (anything other than no arguments or `set`) with a usage message on stderr and exit code 2 instead of silently fetching and printing the vault password
- `get_pass.py` now wraps execution in `main()`, catches `KeyringError` and `UnicodeDecodeError`/`UnicodeEncodeError` without leaking secret bytes, and has behavioral tests in `tests/test_get_pass.py` (replacing mock-only tests and clearing flake8 unused-import warnings)
- CI `Security Scan` now installs both `requirements.txt` and `requirements-dev.txt` and runs `pip-audit` against the joint environment
- Fixed stale `CONTRIBUTING.md` prerequisites (`Python 3.12+`, `Ansible 14.5+` / `ansible-core 2.21+`) and replaced the deprecated `ConfigManager` / broad-`Exception` snippet; fixed minor typos in `README.md` and `playbook_pipe.yml` and documented per-file MIT vs GPL-3.0-or-later licensing
- Moved coverage configuration from `pytest.ini` (which `coverage.py` does not auto-discover) into `.coveragerc`, omitting `tests/*`, `private_*`, `.venv/*`, and `.claude/*`; removed unused fixtures in `tests/conftest.py` and added an explicit `.claude/` rule to `.gitignore`
- A keyring entry whose stored bytes are not valid UTF-8 no longer produces a `UnicodeDecodeError` traceback that names one byte of the secret and its position; both vault scripts exit 1 with a one-line message instead (the client's message repeats its `--vault-id`/`--username`). A broken `keyringrc.cfg` still reports its own error rather than blaming the entry
- A secret that the stdout encoding cannot represent (a non-ASCII password under an ASCII locale) no longer raises a `UnicodeEncodeError` naming one of its characters and its position; both scripts exit 1 with a one-line message. Output bytes are unchanged otherwise: the locale's encoding is kept, since Ansible uses those bytes as the vault password
- Both vault scripts turn a keyring backend error (no backend, locked keychain, denied prompt) into one stderr line and exit 1, instead of a traceback
- `vault-keyring.py` no longer prints `None` and exits 0 when the keyring entry is missing; it now exits 2 with an error on stderr, like `vault-keyring-client.py`. Before, `ansible-vault encrypt` silently encrypted with the literal password `None`
- Both vault scripts read `ansible.cfg` as Ansible does: surrounding quotes are stripped (the scripts' own header examples quote values), `;` inline comments are dropped, `%` no longer raises `InterpolationSyntaxError`, `ANSIBLE_CONFIG` may name a directory, and an `ansible.cfg` in a world-writable working directory is ignored with a warning. **Upgrade note:** if your `[vault]` values were quoted (as the scripts' header examples showed) or carried a `; comment`, the old scripts stored the keychain entry under the literal name, quotes or comment included. The lookup now exits 2 naming the unquoted key: run `set` / `--set` again, or rename the keychain item
- `--set` / `set` refuse an empty password
- Playbook syntax checks (CI, pytest, AGENTS.md, CONTRIBUTING.md) pass a dummy vault password, so they no longer depend on a keychain entry; CI's syntax job is blocking again and also checks `playbook_vault.yml`, and the pytest check now asserts success instead of passing on any non-syntax error
- Replace deprecated `lgtm[]` CodeQL suppression annotations with `codeql[]` format in `get_pass.py` and `vault-keyring-client.py`
- Drop Python 3.11 from CI matrix — `ansible>=13.6.0` requires Python ≥3.12; add Python 3.14

### Changed
- `PROJECT_REVIEW.md` marked historical, with a status table for each 2025-11-08 recommendation
- Agent instructions moved to `AGENTS.md` (trimmed from 179 to 28 lines); `CLAUDE.md` now only imports it
- Migrated virtual environment from Homebrew Python 3.14.3 to pyenv Python 3.14.4
- Bumped dependency version floors to match current installed versions:
  - `keyring` >=25.6.0 → >=25.7.0
  - `ansible` >=11.0.0 → >=13.6.0
  - `pytest` >=8.0.0 → >=9.0.3
  - `pytest-cov` >=6.0.0 → >=7.1.0
  - `pytest-mock` >=3.14.0 → >=3.15.1
  - `black` >=25.1.0 → >=26.3.1
  - `flake8` >=7.0.0 → >=7.3.0
  - `pylint` >=3.0.0 → >=4.0.5
  - `pip-audit` >=2.7.0 → >=2.10.0
  - `mypy` >=1.8.0 → >=1.20.2
- pip-audit clean: no known vulnerabilities

## [Earlier changes]

- fix: move CodeQL suppression comments to flagged expression lines
- ci: drop Python 3.10, fix Black formatting, restore Ansible syntax check
- Fix 6 CodeQL code scanning alerts
- Fix test capture, add behavioral tests, bump GitHub Actions to Node 24
- Fix Issue #3: replace Ansible private API with configparser, fix CI/CD pipeline
- Fix CVE: update black to >=26.3.1 to patch arbitrary file write vulnerability
- Add testing infrastructure and contribution guidelines
