# Changelog

All notable changes to this project will be documented in this file.

## [Unreleased]

## [1.0.0] - 2026-12-30

First tagged release. If you copied the scripts from `main` before 2026-12-17, read the
upgrade notes first.

### Upgrading to 1.0.0

**Quoted or commented `[vault]` values: move the keychain entry.** If `username` or `keyname`
in your `ansible.cfg` was quoted (as the scripts' header examples showed) or carried a
`; comment`, the old scripts stored the keychain entry under the literal text, quotes or
comment included. The scripts now look for the plain name and exit 2 when it is missing.

For example, with `username = 'me'` and `keyname = 'proj'`:

```bash
keyring get "'proj'" "'me'"   # prints the password stored under the old, quoted names
./vault-keyring.py set        # store it again under the plain names
keyring del "'proj'" "'me'"   # optional: remove the old entry once the new one works
```

With the client script, store it again with
`./vault-keyring-client.py --vault-id proj --username me --set`.

**Files encrypted while the keychain entry was missing.** The old `vault-keyring.py` handed
Ansible the literal password `None` in that case. If a vault file no longer decrypts, store
a real password with `./vault-keyring.py set`, then rekey the file:

```bash
echo None > /tmp/none-pass
ANSIBLE_VAULT_PASSWORD_FILE=/tmp/none-pass ansible-vault rekey --new-vault-password-file ./vault-keyring.py FILE
```

**Other changes that can affect an existing setup**
- `vault-keyring.py` accepts only no argument or `set`; anything else, `get` included, exits 2
- An `ansible.cfg` in a world-writable working directory is ignored, as Ansible itself does
- `requirements.txt` needs Python 3.12 or newer, because `ansible>=14.5.0` does

### Fixed
- `vault-keyring.py` now rejects unexpected CLI arguments (anything other than no arguments or `set`) with a usage message on stderr and exit code 2 instead of silently fetching and printing the vault password
- `get_pass.py` now wraps execution in `main()`, catches `KeyringError` and `UnicodeDecodeError`/`UnicodeEncodeError` without leaking secret bytes, and has behavioral tests in `tests/test_get_pass.py` (replacing mock-only tests and clearing flake8 unused-import warnings)
- CI `Security Scan` now installs both `requirements.txt` and `requirements-dev.txt` and runs `pip-audit` against the joint environment
- Fixed stale `CONTRIBUTING.md` prerequisites (`Python 3.12+`, `Ansible 14.5+` / `ansible-core 2.21+`) and replaced the deprecated `ConfigManager` / broad-`Exception` snippet; fixed minor typos in `README.md` and `playbook_pipe.yml` and documented per-file MIT vs GPL-3.0-or-later licensing
- Moved coverage configuration from `pytest.ini` (which `coverage.py` does not auto-discover) into `.coveragerc`, omitting `tests/*`, `private_*`, `.venv/*`, and `.claude/*`; removed `tests/conftest.py`, whose fixtures were unused, and added an explicit `.claude/` rule to `.gitignore`
- A keyring entry whose stored bytes are not valid UTF-8 no longer produces a `UnicodeDecodeError` traceback that names one byte of the secret and its position; both vault scripts exit 1 with a one-line message instead (the client's message repeats its `--vault-id`/`--username`). A broken `keyringrc.cfg` still reports its own error rather than blaming the entry
- A secret that the stdout encoding cannot represent (a non-ASCII password under an ASCII locale) no longer raises a `UnicodeEncodeError` naming one of its characters and its position; both scripts exit 1 with a one-line message. Output bytes are unchanged otherwise: the locale's encoding is kept, since Ansible uses those bytes as the vault password
- Both vault scripts turn a keyring backend error (no backend, locked keychain, denied prompt) into one stderr line and exit 1, instead of a traceback
- `vault-keyring.py` no longer prints `None` and exits 0 when the keyring entry is missing; it now exits 2 with an error on stderr, like `vault-keyring-client.py`. Before, `ansible-vault encrypt` silently encrypted with the literal password `None`
- Both vault scripts read `ansible.cfg` as Ansible does: surrounding quotes are stripped (the scripts' own header examples quote values), `;` inline comments are dropped, `%` no longer raises `InterpolationSyntaxError`, `ANSIBLE_CONFIG` may name a directory, and an `ansible.cfg` in a world-writable working directory is ignored with a warning. Entries stored under a quoted name must be stored again: see [Upgrading to 1.0.0](#upgrading-to-100)
- `--set` / `set` refuse an empty password
- Playbook syntax checks (CI, pytest, AGENTS.md, CONTRIBUTING.md) pass a dummy vault password, so they no longer depend on a keychain entry; CI's syntax job is blocking again and also checks `playbook_vault.yml`, and the pytest check now asserts success instead of passing on any non-syntax error
- Replace deprecated `lgtm[]` CodeQL suppression annotations with `codeql[]` format in `get_pass.py` and `vault-keyring-client.py`

### Changed
- CI tests Python 3.12, 3.13 and 3.14; 3.10 and 3.11 were dropped because `ansible` no longer supports them
- Added Dependabot for pip and GitHub Actions, limited to security updates
- Updated the GitHub Actions used in CI to their current major versions
- `PROJECT_REVIEW.md` marked historical, with a status table for each 2025-11-08 recommendation
- Agent instructions moved to `AGENTS.md` (trimmed from 179 to 28 lines); `CLAUDE.md` now only imports it
- Migrated virtual environment from Homebrew Python 3.14.3 to pyenv Python 3.14.4
- Bumped dependency version floors:
  - `keyring` >=25.6.0 → >=25.7.0
  - `ansible` >=11.0.0 → >=14.5.0
  - `pytest` >=8.0.0 → >=9.2.0
  - `pytest-cov` >=6.0.0 → >=7.1.0
  - `pytest-mock` >=3.14.0 → >=3.17.0
  - `black` >=25.1.0 → >=26.10.1
  - `flake8` >=7.0.0 → >=7.5.0
  - `pylint` >=3.0.0 → >=4.1.3
  - `pip-audit` >=2.7.0 → >=2.10.1
  - `mypy` >=1.8.0 → >=2.4.1
- pip-audit clean: no known vulnerabilities

## Earlier changes

- fix: move CodeQL suppression comments to flagged expression lines
- ci: drop Python 3.10, fix Black formatting, restore Ansible syntax check
- Fix 6 CodeQL code scanning alerts
- Fix test capture, add behavioral tests, bump GitHub Actions to Node 24
- Fix Issue #3: replace Ansible private API with configparser, fix CI/CD pipeline
- Fix CVE: update black to >=26.3.1 to patch arbitrary file write vulnerability
- Add testing infrastructure and contribution guidelines

[Unreleased]: https://github.com/docdyhr/ansible-keyring/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/docdyhr/ansible-keyring/releases/tag/v1.0.0
