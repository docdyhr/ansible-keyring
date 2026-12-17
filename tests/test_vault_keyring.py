"""
Tests for vault-keyring.py script.
"""

import getpass
import os
import sys
from unittest.mock import patch, MagicMock

import importlib
import importlib.util

import pytest

SCRIPT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _only_under(root):
    """Patch os.path.exists to see files under root only, hiding ~ and /etc."""
    real_exists = os.path.exists
    return patch(
        "os.path.exists",
        side_effect=lambda p: str(p).startswith(str(root)) and real_exists(p),
    )


def _import_vault_keyring():
    """Import vault-keyring.py as a module (handles hyphen in filename)."""
    spec = importlib.util.spec_from_file_location(
        "vault_keyring", os.path.join(SCRIPT_DIR, "vault-keyring.py")
    )
    module = importlib.util.module_from_spec(spec)
    with patch.dict("sys.modules", {"keyring": MagicMock()}):
        spec.loader.exec_module(module)
    return module


def _import_vault_keyring_client():
    """Import vault-keyring-client.py as a module."""
    spec = importlib.util.spec_from_file_location(
        "vault_keyring_client", os.path.join(SCRIPT_DIR, "vault-keyring-client.py")
    )
    module = importlib.util.module_from_spec(spec)
    with patch.dict("sys.modules", {"keyring": MagicMock()}):
        spec.loader.exec_module(module)
    return module


class TestFindAnsibleCfg:
    """Tests for _find_ansible_cfg function."""

    def test_finds_ansible_cfg_via_env_var(self, tmp_path):
        cfg_file = tmp_path / "custom_ansible.cfg"
        cfg_file.write_text("[defaults]\n")
        mod = _import_vault_keyring()
        with patch.dict(os.environ, {"ANSIBLE_CONFIG": str(cfg_file)}):
            result = mod._find_ansible_cfg()
        assert result == str(cfg_file)

    def test_env_var_missing_file_skipped(self, tmp_path):
        mod = _import_vault_keyring()
        with patch.dict(os.environ, {"ANSIBLE_CONFIG": "/nonexistent/ansible.cfg"}):
            with patch("os.getcwd", return_value=str(tmp_path)), _only_under(tmp_path):
                result = mod._find_ansible_cfg()
        assert result is None

    def test_finds_ansible_cfg_in_cwd(self, tmp_path):
        cfg_file = tmp_path / "ansible.cfg"
        cfg_file.write_text("[defaults]\n")
        mod = _import_vault_keyring()
        with patch.dict(os.environ, {}, clear=True):
            os.environ.pop("ANSIBLE_CONFIG", None)
            with patch("os.getcwd", return_value=str(tmp_path)), _only_under(tmp_path):
                result = mod._find_ansible_cfg()
        assert result == str(cfg_file)

    def test_returns_none_when_no_config(self, tmp_path):
        mod = _import_vault_keyring()
        with patch.dict(os.environ, {}, clear=True):
            os.environ.pop("ANSIBLE_CONFIG", None)
            with patch("os.getcwd", return_value=str(tmp_path)):
                with patch("os.path.exists", return_value=False):
                    result = mod._find_ansible_cfg()
        assert result is None


class TestGetVaultConfig:
    """Tests for _get_vault_config function."""

    def test_reads_vault_section(self, tmp_path):
        cfg_file = tmp_path / "ansible.cfg"
        cfg_file.write_text(
            "[defaults]\n"
            "inventory = hosts\n\n"
            "[vault]\n"
            "username = test_user\n"
            "keyname = my_vault_key\n"
        )
        mod = _import_vault_keyring()
        with patch.object(mod, "_find_ansible_cfg", return_value=str(cfg_file)):
            username, keyname = mod._get_vault_config()
        assert username == "test_user"
        assert keyname == "my_vault_key"

    def test_missing_vault_section(self, tmp_path):
        cfg_file = tmp_path / "ansible.cfg"
        cfg_file.write_text("[defaults]\ninventory = hosts\n")
        mod = _import_vault_keyring()
        with patch.object(mod, "_find_ansible_cfg", return_value=str(cfg_file)):
            username, keyname = mod._get_vault_config()
        assert username is None
        assert keyname is None

    def test_no_config_file(self):
        mod = _import_vault_keyring()
        with patch.object(mod, "_find_ansible_cfg", return_value=None):
            username, keyname = mod._get_vault_config()
        assert username is None
        assert keyname is None

    def test_partial_vault_section(self, tmp_path):
        cfg_file = tmp_path / "ansible.cfg"
        cfg_file.write_text("[vault]\nusername = only_user\n")
        mod = _import_vault_keyring()
        with patch.object(mod, "_find_ansible_cfg", return_value=str(cfg_file)):
            username, keyname = mod._get_vault_config()
        assert username == "only_user"
        assert keyname is None


class TestVaultKeyringClientArgParser:
    """Tests for vault-keyring-client.py argument parser."""

    def test_build_arg_parser_defaults(self):
        mod = _import_vault_keyring_client()
        parser = mod.build_arg_parser()
        args = parser.parse_args([])
        assert args.vault_id is None
        assert args.username is None
        assert args.set_password is False

    def test_build_arg_parser_vault_id(self):
        mod = _import_vault_keyring_client()
        parser = mod.build_arg_parser()
        args = parser.parse_args(["--vault-id", "my_vault"])
        assert args.vault_id == "my_vault"

    def test_build_arg_parser_username(self):
        mod = _import_vault_keyring_client()
        parser = mod.build_arg_parser()
        args = parser.parse_args(["--username", "admin"])
        assert args.username == "admin"

    def test_build_arg_parser_set(self):
        mod = _import_vault_keyring_client()
        parser = mod.build_arg_parser()
        args = parser.parse_args(["--set"])
        assert args.set_password is True

    def test_build_arg_parser_all_options(self):
        mod = _import_vault_keyring_client()
        parser = mod.build_arg_parser()
        args = parser.parse_args(
            ["--vault-id", "prod", "--username", "deploy", "--set"]
        )
        assert args.vault_id == "prod"
        assert args.username == "deploy"
        assert args.set_password is True


class TestVaultKeyringMain:
    """Behavioral tests for vault-keyring.py main()."""

    def test_reads_password_from_config(self, capsys, monkeypatch):
        """Default execution prints the configured secret."""
        mod = _import_vault_keyring()
        mock_keyring = MagicMock()
        mock_keyring.get_password.return_value = "vault-secret"
        monkeypatch.setattr(mod, "keyring", mock_keyring)
        monkeypatch.setattr(mod, "_get_vault_config", lambda: ("ci-user", "ci-vault"))
        monkeypatch.setattr(sys, "argv", ["vault-keyring.py"])

        with pytest.raises(SystemExit) as exc:
            mod.main()

        out, err = capsys.readouterr()
        assert exc.value.code == 0
        assert out == "vault-secret\n"
        assert err == ""
        mock_keyring.get_password.assert_called_once_with("ci-vault", "ci-user")

    def test_set_stores_password(self, capsys, monkeypatch):
        """Set mode persists the password after confirmation."""
        mod = _import_vault_keyring()
        mock_keyring = MagicMock()
        monkeypatch.setattr(mod, "keyring", mock_keyring)
        monkeypatch.setattr(
            mod, "_get_vault_config", lambda: ("test_user", "ansible_key_test")
        )
        prompts = iter(["new-secret", "new-secret"])
        monkeypatch.setattr(getpass, "getpass", lambda prompt="": next(prompts))
        monkeypatch.setattr(sys, "argv", ["vault-keyring.py", "set"])

        with pytest.raises(SystemExit) as exc:
            mod.main()

        out, err = capsys.readouterr()
        assert exc.value.code == 0
        assert "Storing password" in out
        assert err == ""
        mock_keyring.set_password.assert_called_once_with(
            "ansible_key_test", "test_user", "new-secret"
        )

    def test_set_rejects_mismatched_confirmation(self, capsys, monkeypatch):
        """Set mode fails when confirmation does not match."""
        mod = _import_vault_keyring()
        mock_keyring = MagicMock()
        monkeypatch.setattr(mod, "keyring", mock_keyring)
        monkeypatch.setattr(
            mod, "_get_vault_config", lambda: ("test_user", "ansible_key_test")
        )
        prompts = iter(["first-secret", "second-secret"])
        monkeypatch.setattr(getpass, "getpass", lambda prompt="": next(prompts))
        monkeypatch.setattr(sys, "argv", ["vault-keyring.py", "set"])

        with pytest.raises(SystemExit) as exc:
            mod.main()

        out, err = capsys.readouterr()
        assert exc.value.code == 1
        assert "Storing password" in out
        assert "Passwords do not match" in err
        mock_keyring.set_password.assert_not_called()


@pytest.fixture(params=["vault-keyring", "vault-keyring-client"])
def script_mod(request):
    """Each script carries its own copy of the config helpers: test both."""
    if request.param == "vault-keyring":
        return _import_vault_keyring()
    return _import_vault_keyring_client()


class TestAnsibleConfigParity:
    """Both scripts must read ansible.cfg the way Ansible itself does."""

    def _read(self, mod, tmp_path, text):
        cfg_file = tmp_path / "ansible.cfg"
        cfg_file.write_text(text)
        with patch.object(mod, "_find_ansible_cfg", return_value=str(cfg_file)):
            return mod._get_vault_config()

    @pytest.mark.parametrize("quote", ["'", '"'])
    def test_strips_surrounding_quotes(self, script_mod, tmp_path, quote):
        text = "[vault]\nusername = {q}ansible-vault{q}\nkeyname = {q}proj{q}\n"
        username, keyname = self._read(script_mod, tmp_path, text.format(q=quote))
        assert (username, keyname) == ("ansible-vault", "proj")

    def test_keeps_unmatched_quote(self, script_mod, tmp_path):
        username, _ = self._read(script_mod, tmp_path, "[vault]\nusername = 'abc\n")
        assert username == "'abc"

    def test_strips_semicolon_inline_comment(self, script_mod, tmp_path):
        _, keyname = self._read(
            script_mod, tmp_path, "[vault]\nkeyname = proj ; note\n"
        )
        assert keyname == "proj"

    def test_percent_sign_is_literal(self, script_mod, tmp_path):
        _, keyname = self._read(script_mod, tmp_path, "[vault]\nkeyname = a%b\n")
        assert keyname == "a%b"

    def test_ansible_config_may_name_a_directory(self, script_mod, tmp_path):
        (tmp_path / "ansible.cfg").write_text("[defaults]\n")
        with patch.dict(os.environ, {"ANSIBLE_CONFIG": str(tmp_path)}):
            assert script_mod._find_ansible_cfg() == str(tmp_path / "ansible.cfg")

    def test_ignores_cfg_in_world_writable_cwd(self, script_mod, tmp_path, capsys):
        cwd = tmp_path / "shared"
        cwd.mkdir()
        (cwd / "ansible.cfg").write_text("[vault]\nkeyname = planted\n")
        cwd.chmod(0o777)
        with patch.dict(os.environ, {}, clear=True):
            with patch("os.getcwd", return_value=str(cwd)), _only_under(cwd):
                assert script_mod._find_ansible_cfg() is None
                assert "world-writable" in capsys.readouterr().err
                cwd.chmod(0o755)
                assert script_mod._find_ansible_cfg() == str(cwd / "ansible.cfg")
                assert capsys.readouterr().err == ""

    def test_no_warning_when_ansible_config_wins(self, script_mod, tmp_path, capsys):
        cwd = tmp_path / "shared"
        cwd.mkdir()
        (cwd / "ansible.cfg").write_text("[defaults]\n")
        cwd.chmod(0o777)
        env_cfg = tmp_path / "env.cfg"
        env_cfg.write_text("[defaults]\n")
        with patch.dict(os.environ, {"ANSIBLE_CONFIG": str(env_cfg)}):
            with patch("os.getcwd", return_value=str(cwd)):
                assert script_mod._find_ansible_cfg() == str(env_cfg)
        assert capsys.readouterr().err == ""

    def test_ansible_config_expands_env_vars(self, script_mod, tmp_path):
        (tmp_path / "proj.cfg").write_text("[defaults]\n")
        env = {"ANSIBLE_CONFIG": "$PROJ_DIR/proj.cfg", "PROJ_DIR": str(tmp_path)}
        with patch.dict(os.environ, env):
            assert script_mod._find_ansible_cfg() == str(tmp_path / "proj.cfg")

    def test_deleted_cwd_is_skipped(self, script_mod, tmp_path):
        with patch.dict(os.environ, {}, clear=True):
            with patch("os.getcwd", side_effect=FileNotFoundError):
                with _only_under(tmp_path):
                    assert script_mod._find_ansible_cfg() is None

    def test_unreadable_cfg_is_skipped(self, script_mod, tmp_path):
        if os.geteuid() == 0:
            pytest.skip("root can read anything")
        cfg = tmp_path / "ansible.cfg"
        cfg.write_text("[defaults]\n")
        cfg.chmod(0o000)
        try:
            with patch.dict(os.environ, {}, clear=True):
                with patch("os.getcwd", return_value=str(tmp_path)):
                    with _only_under(tmp_path):
                        assert script_mod._find_ansible_cfg() is None
        finally:
            cfg.chmod(0o644)

    def test_escaped_closing_quote_is_kept(self, script_mod, tmp_path):
        _, keyname = self._read(script_mod, tmp_path, "[vault]\nkeyname = 'abc\\'\n")
        assert keyname == "'abc\\'"


class TestVaultKeyringHardening:
    """vault-keyring.py must never hand Ansible a bogus password."""

    def test_missing_entry_exits_2_without_printing_none(self, capsys, monkeypatch):
        mod = _import_vault_keyring()
        mock_keyring = MagicMock()
        mock_keyring.get_password.return_value = None
        mock_keyring.get_keyring.return_value.name = "ci-backend"
        monkeypatch.setattr(mod, "keyring", mock_keyring)
        monkeypatch.setattr(mod, "_get_vault_config", lambda: ("u", "k"))
        monkeypatch.setattr(sys, "argv", ["vault-keyring.py"])

        with pytest.raises(SystemExit) as exc:
            mod.main()

        out, err = capsys.readouterr()
        assert exc.value.code == 2
        assert out == ""
        assert 'key="k"' in err and 'user="u"' in err and 'backend="ci-backend"' in err

    def test_empty_secret_is_still_returned(self, capsys, monkeypatch):
        """An existing but empty entry is the user's choice, not a missing one."""
        mod = _import_vault_keyring()
        mock_keyring = MagicMock()
        mock_keyring.get_password.return_value = ""
        monkeypatch.setattr(mod, "keyring", mock_keyring)
        monkeypatch.setattr(mod, "_get_vault_config", lambda: ("u", "k"))
        monkeypatch.setattr(sys, "argv", ["vault-keyring.py"])

        with pytest.raises(SystemExit) as exc:
            mod.main()

        assert exc.value.code == 0
        assert capsys.readouterr().out == "\n"

    @pytest.mark.parametrize(
        "argv",
        [
            ["vault-keyring.py", "--set"],
            ["vault-keyring.py", "--help"],
            ["vault-keyring.py", "set", "extra"],
        ],
    )
    def test_unknown_arguments_exit_2_without_fetching_secret(
        self, capsys, monkeypatch, argv
    ):
        """Unexpected CLI flags must print usage before reading config or keyring."""
        mod = _import_vault_keyring()
        mock_keyring = MagicMock()
        mock_keyring.get_password.return_value = "should-not-print"
        mock_get_cfg = MagicMock(return_value=("u", "k"))
        monkeypatch.setattr(mod, "keyring", mock_keyring)
        monkeypatch.setattr(mod, "_get_vault_config", mock_get_cfg)
        monkeypatch.setattr(sys, "argv", argv)

        with pytest.raises(SystemExit) as exc:
            mod.main()

        out, err = capsys.readouterr()
        assert exc.value.code == 2
        assert out == ""
        assert "usage: vault-keyring.py [set]" in err
        mock_get_cfg.assert_not_called()
        mock_keyring.get_password.assert_not_called()
        mock_keyring.set_password.assert_not_called()


@pytest.mark.parametrize(
    "argv", [["vault-keyring.py", "set"], ["vault-keyring-client.py", "--set"]]
)
def test_set_refuses_empty_password(capsys, monkeypatch, argv):
    if argv[0] == "vault-keyring.py":
        mod = _import_vault_keyring()
    else:
        mod = _import_vault_keyring_client()
    mock_keyring = MagicMock()
    monkeypatch.setattr(mod, "keyring", mock_keyring)
    monkeypatch.setattr(mod, "_get_vault_config", lambda: ("u", "k"))
    prompts = iter(["", ""])
    monkeypatch.setattr(getpass, "getpass", lambda prompt="": next(prompts))
    monkeypatch.setattr(sys, "argv", argv)

    with pytest.raises(SystemExit) as exc:
        mod.main()

    assert exc.value.code == 1
    assert "empty password" in capsys.readouterr().err
    mock_keyring.set_password.assert_not_called()


class _FakeKeyringError(Exception):
    """Stands in for keyring.errors.KeyringError: the module is mocked."""


@pytest.mark.parametrize(
    "argv,prefix",
    [
        (["vault-keyring.py"], "vault-keyring:"),
        (["vault-keyring.py", "set"], "vault-keyring:"),
        (["vault-keyring-client.py"], "vault-keyring-client:"),
        (["vault-keyring-client.py", "--set"], "vault-keyring-client:"),
    ],
)
def test_keyring_error_is_one_line_not_a_traceback(capsys, monkeypatch, argv, prefix):
    if argv[0] == "vault-keyring.py":
        mod = _import_vault_keyring()
    else:
        mod = _import_vault_keyring_client()
    mock_keyring = MagicMock()
    mock_keyring.errors.KeyringError = _FakeKeyringError
    mock_keyring.get_password.side_effect = _FakeKeyringError("keychain locked")
    mock_keyring.set_password.side_effect = _FakeKeyringError("keychain locked")
    monkeypatch.setattr(mod, "keyring", mock_keyring)
    monkeypatch.setattr(mod, "_get_vault_config", lambda: ("u", "k"))
    prompts = iter(["pw", "pw"])
    monkeypatch.setattr(getpass, "getpass", lambda prompt="": next(prompts))
    monkeypatch.setattr(sys, "argv", argv)

    with pytest.raises(SystemExit) as exc:
        mod.main()

    out, err = capsys.readouterr()
    assert exc.value.code == 1
    assert err == prefix + " keyring error (_FakeKeyringError): keychain locked\n"
    if "set" not in argv[-1]:
        assert out == ""  # nothing that Ansible could take for a password


def test_non_keyring_errors_still_propagate(monkeypatch):
    """The wrapper must not swallow unrelated bugs."""
    mod = _import_vault_keyring()
    mock_keyring = MagicMock()
    mock_keyring.errors.KeyringError = _FakeKeyringError
    mock_keyring.get_password.side_effect = ValueError("bug")
    monkeypatch.setattr(mod, "keyring", mock_keyring)
    monkeypatch.setattr(mod, "_get_vault_config", lambda: ("u", "k"))
    monkeypatch.setattr(sys, "argv", ["vault-keyring.py"])

    with pytest.raises(ValueError):
        mod.main()


def _non_utf8_decode_error():
    """The exact error a backend raises for stored bytes that are not UTF-8."""
    try:
        b"hunter\xff2".decode("utf-8")
    except UnicodeDecodeError as exc:
        return exc
    raise AssertionError("decode unexpectedly succeeded")


@pytest.mark.parametrize(
    "argv,hint",
    [
        (["vault-keyring.py"], "vault-keyring.py set"),
        (
            ["vault-keyring-client.py"],
            "vault-keyring-client.py --vault-id k --username u --set",
        ),
    ],
)
def test_non_utf8_entry_reveals_no_byte_of_the_secret(capsys, monkeypatch, argv, hint):
    if argv[0] == "vault-keyring.py":
        mod = _import_vault_keyring()
    else:
        mod = _import_vault_keyring_client()
    mock_keyring = MagicMock()
    mock_keyring.errors.KeyringError = _FakeKeyringError
    mock_keyring.get_password.side_effect = _non_utf8_decode_error()
    monkeypatch.setattr(mod, "keyring", mock_keyring)
    monkeypatch.setattr(mod, "_get_vault_config", lambda: ("u", "k"))
    monkeypatch.setattr(sys, "argv", argv)

    with pytest.raises(SystemExit) as exc:
        mod.main()

    out, err = capsys.readouterr()
    assert exc.value.code == 1
    assert out == ""
    assert 'key="k" user="u" is not valid UTF-8' in err and hint in err
    for leak in ("0xff", "position", "hunter", "\\xff"):
        assert leak not in err
    assert err.count("\n") == 1


def test_non_utf8_ansible_cfg_is_not_blamed_on_the_keyring(tmp_path, monkeypatch):
    """Only get_password is guarded: a bad config keeps its own error."""
    mod = _import_vault_keyring()
    cfg = tmp_path / "ansible.cfg"
    cfg.write_bytes(b"[vault]\nkeyname = caf\xe9\n")
    mock_keyring = MagicMock()
    mock_keyring.errors.KeyringError = _FakeKeyringError
    monkeypatch.setattr(mod, "keyring", mock_keyring)
    monkeypatch.setattr(mod, "_find_ansible_cfg", lambda: str(cfg))
    monkeypatch.setattr(sys, "argv", ["vault-keyring.py"])

    with pytest.raises(UnicodeDecodeError):
        mod.main()
    mock_keyring.get_password.assert_not_called()


@pytest.mark.parametrize("script", ["vault-keyring.py", "vault-keyring-client.py"])
def test_backend_setup_decode_error_is_not_blamed_on_the_entry(monkeypatch, script):
    """A non-UTF-8 keyringrc.cfg fails in get_keyring(), outside the guard."""
    if script == "vault-keyring.py":
        mod = _import_vault_keyring()
    else:
        mod = _import_vault_keyring_client()
    mock_keyring = MagicMock()
    mock_keyring.errors.KeyringError = _FakeKeyringError
    mock_keyring.get_keyring.side_effect = _non_utf8_decode_error()
    monkeypatch.setattr(mod, "keyring", mock_keyring)
    monkeypatch.setattr(mod, "_get_vault_config", lambda: ("u", "k"))
    monkeypatch.setattr(sys, "argv", [script])

    with pytest.raises(UnicodeDecodeError):
        mod.main()
    mock_keyring.get_password.assert_not_called()


@pytest.mark.parametrize("script", ["vault-keyring.py", "vault-keyring-client.py"])
def test_unencodable_secret_reveals_no_character(capsys, monkeypatch, script):
    """On an ASCII stdout, a non-ASCII secret must not leak through the error."""
    import io

    if script == "vault-keyring.py":
        mod = _import_vault_keyring()
    else:
        mod = _import_vault_keyring_client()
    mock_keyring = MagicMock()
    mock_keyring.errors.KeyringError = _FakeKeyringError
    mock_keyring.get_password.return_value = "hunter\u20ac2"
    monkeypatch.setattr(mod, "keyring", mock_keyring)
    monkeypatch.setattr(mod, "_get_vault_config", lambda: ("u", "k"))
    monkeypatch.setattr(sys, "argv", [script])
    raw = io.BytesIO()
    ascii_stdout = io.TextIOWrapper(raw, encoding="ascii")
    monkeypatch.setattr(sys, "stdout", ascii_stdout)

    with pytest.raises(SystemExit) as exc:
        mod.main()

    ascii_stdout.flush()
    err = capsys.readouterr().err
    assert exc.value.code == 1
    assert raw.getvalue() == b""
    assert "cannot be written in this locale's encoding (ascii)" in err
    for leak in ("\u20ac", "\\u20ac", "position", "hunter"):
        assert leak not in err
    assert err.count("\n") == 1


@pytest.mark.parametrize("encoding", ["latin-1", "utf-8"])
def test_secret_bytes_follow_the_locale_encoding(monkeypatch, encoding):
    """Bytes stay what they were before: changing them would re-key vaults."""
    import io

    mod = _import_vault_keyring()
    mock_keyring = MagicMock()
    mock_keyring.get_password.return_value = "caf\u00e9"
    monkeypatch.setattr(mod, "keyring", mock_keyring)
    monkeypatch.setattr(mod, "_get_vault_config", lambda: ("u", "k"))
    monkeypatch.setattr(sys, "argv", ["vault-keyring.py"])
    raw = io.BytesIO()
    stdout = io.TextIOWrapper(raw, encoding=encoding)
    monkeypatch.setattr(sys, "stdout", stdout)

    with pytest.raises(SystemExit) as exc:
        mod.main()

    stdout.flush()
    assert exc.value.code == 0
    assert raw.getvalue() == "caf\u00e9\n".encode(encoding)


def test_client_hint_quotes_hostile_names(capsys, monkeypatch):
    """A key name from a repo's ansible.cfg must not become shell code."""
    mod = _import_vault_keyring_client()
    mock_keyring = MagicMock()
    mock_keyring.errors.KeyringError = _FakeKeyringError
    mock_keyring.get_password.side_effect = _non_utf8_decode_error()
    monkeypatch.setattr(mod, "keyring", mock_keyring)
    monkeypatch.setattr(mod, "_get_vault_config", lambda: ("u", "k"))
    monkeypatch.setattr(
        sys, "argv", ["vault-keyring-client.py", "--vault-id", "x$(touch pwned)"]
    )

    with pytest.raises(SystemExit):
        mod.main()

    assert "--vault-id 'x$(touch pwned)' --username u --set" in capsys.readouterr().err
