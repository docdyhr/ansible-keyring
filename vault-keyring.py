#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# (c) 2014, Matt Martz <matt@sivel.net>
# (c) 2016, Justin Mayer <https://justinmayer.com/>
#
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)
#
# =============================================================================
#
# This script is to be used with vault_password_file or --vault-password-file
# to retrieve the vault password via your OS's native keyring application.
#
# This file *MUST* be saved with executable permissions. Otherwise, Ansible
# will try to parse as a password file and display: "ERROR! Decryption failed"
#
# The `keyring` Python module is required: https://pypi.org/project/keyring/
#
# By default, this script will store the specified password in the keyring of
# the user that invokes the script. To specify a user keyring, add a [vault]
# section to your ansible.cfg file with a 'username' option. Example:
#
# [vault]
# username = 'ansible-vault'
#
# Another optional setting is for the key name, which allows you to use this
# script to handle multiple project vaults with different passwords:
#
# [vault]
# keyname = 'ansible-vault-yourproject'
#
# You can configure the `vault_password_file` option in ansible.cfg:
#
# [defaults]
# ...
# vault_password_file = /path/to/vault-keyring.py
# ...
#
# To set your password, `cd` to your project directory and run:
#
# python /path/to/vault-keyring.py set
#
# If you choose not to configure the path to `vault_password_file` in
# ansible.cfg, your `ansible-playbook` command might look like:
#
# ansible-playbook --vault-password-file=/path/to/vault-keyring.py site.yml

from __future__ import absolute_import, division, print_function

__metaclass__ = type

import configparser
import os
import stat
import sys
import getpass
import keyring

KEYNAME_UNKNOWN_RC = 2


def _find_ansible_cfg():
    """Find ansible.cfg the way Ansible does (ansible.config.manager.find_ini_config_file).

    Order: ANSIBLE_CONFIG (a file or a directory), ./ansible.cfg, ~/.ansible.cfg,
    /etc/ansible/ansible.cfg; the first readable file wins. An ansible.cfg in a
    world-writable working directory is skipped with a warning, because anyone
    could have planted it there.
    """
    candidates = []
    env_config = os.environ.get("ANSIBLE_CONFIG")
    if env_config is not None:
        env_config = os.path.normpath(
            os.path.abspath(os.path.expanduser(os.path.expandvars(env_config)))
        )
        if os.path.isdir(env_config):
            env_config = os.path.join(env_config, "ansible.cfg")
        candidates.append(env_config)

    skipped_cwd = None
    try:
        cwd = os.getcwd()
        cwd_cfg = os.path.join(cwd, "ansible.cfg")
        if os.stat(cwd).st_mode & stat.S_IWOTH:
            if os.path.exists(cwd_cfg):
                skipped_cwd = cwd
        else:
            candidates.append(cwd_cfg)
    except OSError:
        pass  # cwd is gone or unreadable: Ansible skips it too

    candidates.append(os.path.expanduser("~/.ansible.cfg"))
    candidates.append("/etc/ansible/ansible.cfg")

    found = None
    for path in candidates:
        if os.path.exists(path) and os.access(path, os.R_OK):
            found = path
            break

    if skipped_cwd is not None and (env_config is None or found != env_config):
        sys.stderr.write(
            "[WARNING]: ignoring ansible.cfg in world-writable directory %s\n"
            % skipped_cwd
        )
    return found


def _get_vault_config():
    """Read vault username and keyname from ansible.cfg [vault] section."""
    cfg_path = _find_ansible_cfg()
    if cfg_path is None:
        return None, None
    # Parse the way Ansible does: ';' inline comments, no '%' interpolation,
    # and one pair of surrounding quotes stripped from each value.
    config = configparser.ConfigParser(inline_comment_prefixes=(";",))
    config.read(cfg_path, encoding="utf-8")
    username = _unquote(config.get("vault", "username", raw=True, fallback=None))
    keyname = _unquote(config.get("vault", "keyname", raw=True, fallback=None))
    return username, keyname


def _unquote(value):
    """Strip one pair of matching surrounding quotes, as Ansible does."""
    if (
        value
        and len(value) > 1
        and value[0] == value[-1]
        and value[0] in "\"'"
        and value[-2] != "\\"
    ):
        return value[1:-1]
    return value


def _get_secret(keyname, username):
    """Fetch the secret; a stored value that is not UTF-8 exits 1 without detail.

    Backends decode the stored bytes strictly (macOS: cfstr_to_str), and the
    UnicodeDecodeError text names a byte of the secret and its position. Only
    this call is wrapped, so a non-UTF-8 ansible.cfg still reports its own error.
    The backend is set up first, outside the guard, so that a non-UTF-8
    keyringrc.cfg is not misreported as a bad entry.
    """
    keyring.get_keyring()
    try:
        return keyring.get_password(keyname, username)
    except UnicodeDecodeError:
        sys.stderr.write(
            'vault-keyring: the keyring entry for key="%s" user="%s" is not valid UTF-8; '
            "store it again with: vault-keyring.py set\n" % (keyname, username)
        )
        sys.exit(1)


def _main():
    if len(sys.argv) == 2 and sys.argv[1] == "set":
        set_mode = True
    elif len(sys.argv) == 1:
        set_mode = False
    else:
        sys.stderr.write("usage: vault-keyring.py [set]\n")
        sys.exit(2)

    cfg_username, cfg_keyname = _get_vault_config()
    username = cfg_username or getpass.getuser()
    keyname = cfg_keyname or "ansible"

    if set_mode:
        intro = 'Storing password in "{}" user keyring using key name: {}\n'
        sys.stdout.write(intro.format(username, keyname))
        password = getpass.getpass()
        if not password:
            sys.stderr.write("Refusing to store an empty password\n")
            sys.exit(1)
        confirm = getpass.getpass("Confirm password: ")
        if password == confirm:
            keyring.set_password(keyname, username, password)
        else:
            sys.stderr.write("Passwords do not match\n")
            sys.exit(1)
    else:
        secret = _get_secret(keyname, username)
        if secret is None:
            # Never print "None": Ansible would take it as the vault password and
            # `ansible-vault encrypt` would encrypt with it without complaint.
            sys.stderr.write(
                'vault-keyring could not find key="%s" for user="%s" via backend="%s"\n'
                % (keyname, username, keyring.get_keyring().name)
            )
            sys.exit(KEYNAME_UNKNOWN_RC)
        # Keep the locale's encoding (Ansible uses these bytes as the vault
        # password), but never let an encode error name a character of it.
        try:
            sys.stdout.write(
                "%s\n"
                % secret  # codeql[py/clear-text-logging-sensitive-data] - intentional: script purpose is to emit the vault password to stdout for Ansible
            )
        except UnicodeEncodeError:
            sys.stderr.write(
                "vault-keyring: the secret cannot be written in this locale's encoding "
                "(%s); use a UTF-8 locale\n"
                % getattr(sys.stdout, "encoding", "unknown")
            )
            sys.exit(1)

    sys.exit(0)


def main():
    try:
        _main()
    except Exception as exc:  # SystemExit is not an Exception: exits pass through
        if not isinstance(exc, keyring.errors.KeyringError):
            raise
        # A missing or locked backend, or a denied Keychain prompt: one line,
        # not a traceback. The message names the backend problem, never a secret.
        sys.stderr.write(
            "vault-keyring: keyring error (%s): %s\n" % (type(exc).__name__, exc)
        )
        sys.exit(1)


if __name__ == "__main__":
    main()
