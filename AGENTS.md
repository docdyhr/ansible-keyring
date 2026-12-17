# AGENTS.md

Example scripts and playbooks that fetch Ansible Vault passwords from the macOS Keychain
through Python `keyring`. Usage and troubleshooting live in README.md.

## Commands

Run from the repo root with the venv active: `ansible.cfg` makes `ansible-playbook` and
`ansible-vault` run `vault-keyring.py`, whose `#!/usr/bin/env python3` must find `keyring`.

```bash
pip install -r requirements.txt -r requirements-dev.txt
pytest                                              # CI runs Python 3.12, 3.13, 3.14
black --check --diff *.py tests/
flake8 *.py tests/ --count --select=E9,F63,F7,F82 --show-source --statistics
# vault-keyring.py exits 2 without a keychain entry; a syntax check needs only a dummy password
ANSIBLE_VAULT_PASSWORD_FILE=<(echo syntax-check-only) ansible-playbook --syntax-check playbook_pipe.yml
ANSIBLE_VAULT_PASSWORD_FILE=<(echo syntax-check-only) ansible-playbook --syntax-check playbook_keyring.yml
```

Smoke, after the user has run the interactive
`./vault-keyring-client.py --vault-id ansible_key_test --username test_user --set`:
`./vault-keyring-client.py --vault-id ansible_key_test --username test_user` prints the
password, or exits 2 with an error on stderr if the entry is missing (`./vault-keyring.py` too).

## Boundaries

- Read `ansible.cfg` with `configparser`. Never import Ansible's private config API: its
  removal of `get_ini_config_value` broke both vault scripts (#3).
