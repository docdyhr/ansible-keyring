#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# (c) 2014, Matt Martz <matt@sivel.net>
# (c) 2016, Justin Mayer <https://justinmayer.com/>
#
# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)
#
# =============================================================================
#
# This script is to be used with ansible-vault's --vault-id arg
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
# In useage like:
#
#    ansible-vault --vault-id keyring_id@contrib/vault/vault-keyring-client.py view some_encrypted_file
#
#  --vault-id will call this script like:
#
#     contrib/vault/vault-keyring-client.py --vault-id keyring_id
#
# That will retrieve the password from users keyring for the
# keyring service 'keyring_id'. The equivalent of:
#
#      keyring get keyring_id $USER
#
# If no vault-id name is specified to ansible command line, the vault-keyring-client.py
# script will be called without a '--vault-id' and will default to the keyring service 'ansible'
# This is equivalent to:
#
#    keyring get ansible $USER
#
# You can configure the `vault_password_file` option in ansible.cfg:
#
# [defaults]
# ...
# vault_password_file = /path/to/vault-keyring-client.py
# ...
#
# To set your password, `cd` to your project directory and run:
#
#   # will use default keyring service / vault-id of 'ansible'
#   /path/to/vault-keyring-client.py --set
#
# or to specify the keyring service / vault-id of 'my_ansible_secret':
#
#  /path/to/vault-keyring-client.py --vault-id my_ansible_secret --set
#
# If you choose not to configure the path to `vault_password_file` in
# ansible.cfg, your `ansible-playbook` command might look like:
#
# ansible-playbook --vault-id=keyring_id@/path/to/vault-keyring-client.py site.yml

from __future__ import absolute_import, division, print_function

__metaclass__ = type

import argparse
import configparser
import os
import shlex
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


def build_arg_parser():
    parser = argparse.ArgumentParser(
        description="Get a vault password from user keyring"
    )

    parser.add_argument(
        "--vault-id",
        action="store",
        default=None,
        dest="vault_id",
        help="name of the vault secret to get from keyring",
    )
    parser.add_argument(
        "--username",
        action="store",
        default=None,
        help="the username whose keyring is queried",
    )
    parser.add_argument(
        "--set",
        action="store_true",
        default=False,
        dest="set_password",
        help="set the password instead of getting it",
    )
    return parser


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
            'vault-keyring-client: the keyring entry for key="%s" user="%s" is not valid UTF-8; '
            "store it again with: vault-keyring-client.py --vault-id %s --username %s --set\n"
            % (keyname, username, shlex.quote(keyname), shlex.quote(username))
        )
        sys.exit(1)


def _main():
    cfg_username, cfg_keyname = _get_vault_config()
    username = cfg_username or getpass.getuser()
    keyname = cfg_keyname or "ansible"

    arg_parser = build_arg_parser()
    args = arg_parser.parse_args()

    username = args.username or username
    keyname = args.vault_id or keyname

    # print('username: %s keyname: %s' % (username, keyname))

    if args.set_password:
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
            sys.stderr.write(
                'vault-keyring-client could not find key="%s" for user="%s" via backend="%s"\n'
                % (keyname, username, keyring.get_keyring().name)
            )
            sys.exit(KEYNAME_UNKNOWN_RC)

        # print('secret: %s' % secret)
        # Keep the locale's encoding (Ansible uses these bytes as the vault
        # password), but never let an encode error name a character of it.
        try:
            sys.stdout.write(
                "%s\n"
                % secret  # codeql[py/clear-text-logging-sensitive-data] - intentional: script purpose is to emit the vault password to stdout for Ansible
            )
        except UnicodeEncodeError:
            sys.stderr.write(
                "vault-keyring-client: the secret cannot be written in this locale's encoding "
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
            "vault-keyring-client: keyring error (%s): %s\n" % (type(exc).__name__, exc)
        )
        sys.exit(1)


if __name__ == "__main__":
    main()
