#!/usr/bin/env python3

# Ansible-vault python keyring / keychain script
# https://docs.ansible.com/ansible/latest/user_guide/vault.html#storing-passwords-in-third-party-tools-with-vault-password-client-scripts

import logging
import sys
import keyring

# Configure logging
logging.basicConfig(
    level=logging.ERROR, format="%(levelname)s: %(message)s", stream=sys.stderr
)
logger = logging.getLogger(__name__)

LABEL = "test"
ACCOUNT_NAME = "test"


def _get_secret(label, account_name):
    """Fetch the password without letting decode errors leak secret bytes."""
    keyring.get_keyring()
    try:
        return keyring.get_password(label, account_name)
    except UnicodeDecodeError:
        logger.error(
            "Keyring entry for service '%s' and account '%s' is not valid UTF-8; "
            "store it again with: keyring set %s %s",
            label,
            account_name,
            label,
            account_name,
        )
        sys.exit(1)


def main():
    """Retrieve the demo password from the OS keyring and write it to stdout."""
    try:
        passwd = _get_secret(LABEL, ACCOUNT_NAME)
    except Exception as exc:  # SystemExit is not an Exception: exits pass through
        if not isinstance(exc, keyring.errors.KeyringError):
            raise
        logger.error("Keyring error (%s): %s", type(exc).__name__, exc)
        sys.exit(1)

    if passwd is None:
        logger.error(
            "Password not found for service '%s' and account '%s'",
            LABEL,
            ACCOUNT_NAME,
        )
        logger.error(
            "Please set the password using: keyring set %s %s", LABEL, ACCOUNT_NAME
        )
        sys.exit(1)

    try:
        print(passwd)  # codeql[py/clear-text-logging-sensitive-data] - intentional
    except UnicodeEncodeError:
        logger.error(
            "Password cannot be written in this locale's encoding (%s); "
            "use a UTF-8 locale",
            getattr(sys.stdout, "encoding", "unknown"),
        )
        sys.exit(1)


if __name__ == "__main__":
    main()
