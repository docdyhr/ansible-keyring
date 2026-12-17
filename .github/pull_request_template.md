## Summary

- Describe the change
- Explain the motivation

## Validation

- [ ] `pytest`
- [ ] `ANSIBLE_VAULT_PASSWORD_FILE=<(echo syntax-check-only) ansible-playbook --syntax-check playbook_pipe.yml`
- [ ] `ANSIBLE_VAULT_PASSWORD_FILE=<(echo syntax-check-only) ansible-playbook --syntax-check playbook_keyring.yml`

## Notes

- Document any setup assumptions
- Call out security-sensitive changes
