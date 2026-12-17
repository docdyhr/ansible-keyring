"""
Behavioral tests for get_pass.py script.
"""

import importlib.util
import io
import logging
import os
import subprocess
import sys
from unittest.mock import MagicMock, patch

import pytest

SCRIPT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class _FakeKeyringError(Exception):
    """Stands in for keyring.errors.KeyringError when keyring is mocked."""


def _import_get_pass():
    """Import get_pass.py with a mocked keyring module."""
    spec = importlib.util.spec_from_file_location(
        "get_pass_mod", os.path.join(SCRIPT_DIR, "get_pass.py")
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    with patch.dict("sys.modules", {"keyring": MagicMock()}):
        spec.loader.exec_module(module)
    return module


def _non_utf8_decode_error():
    """Return a real UnicodeDecodeError matching strict UTF-8 decoding."""
    try:
        b"secret\xffval".decode("utf-8")
    except UnicodeDecodeError as exc:
        return exc
    raise AssertionError("decode unexpectedly succeeded")


def test_main_prints_password_on_success(capsys, monkeypatch):
    """Prints the retrieved secret to stdout and exits normally."""
    mod = _import_get_pass()
    mock_keyring = MagicMock()
    mock_keyring.errors.KeyringError = _FakeKeyringError
    mock_keyring.get_password.return_value = "demo-secret"
    monkeypatch.setattr(mod, "keyring", mock_keyring)

    mod.main()

    out, err = capsys.readouterr()
    assert out == "demo-secret\n"
    assert err == ""
    mock_keyring.get_password.assert_called_once_with(mod.LABEL, mod.ACCOUNT_NAME)


def test_main_exits_1_when_password_not_found(capsys, caplog, monkeypatch):
    """Logs an error and exits 1 when the keyring entry is absent."""
    mod = _import_get_pass()
    mock_keyring = MagicMock()
    mock_keyring.errors.KeyringError = _FakeKeyringError
    mock_keyring.get_password.return_value = None
    monkeypatch.setattr(mod, "keyring", mock_keyring)

    with caplog.at_level(logging.ERROR):
        with pytest.raises(SystemExit) as exc:
            mod.main()

    assert exc.value.code == 1
    assert capsys.readouterr().out == ""
    assert "Password not found" in caplog.text
    assert f"keyring set {mod.LABEL} {mod.ACCOUNT_NAME}" in caplog.text


def test_main_exits_1_on_keyring_error(capsys, caplog, monkeypatch):
    """Logs a concise error and exits 1 when the keyring backend fails."""
    mod = _import_get_pass()
    mock_keyring = MagicMock()
    mock_keyring.errors.KeyringError = _FakeKeyringError
    mock_keyring.get_password.side_effect = _FakeKeyringError("keychain locked")
    monkeypatch.setattr(mod, "keyring", mock_keyring)

    with caplog.at_level(logging.ERROR):
        with pytest.raises(SystemExit) as exc:
            mod.main()

    assert exc.value.code == 1
    assert capsys.readouterr().out == ""
    assert "Keyring error (_FakeKeyringError): keychain locked" in caplog.text


def test_main_propagates_non_keyring_errors(monkeypatch):
    """Unrelated exceptions are not swallowed as keyring errors."""
    mod = _import_get_pass()
    mock_keyring = MagicMock()
    mock_keyring.errors.KeyringError = _FakeKeyringError
    mock_keyring.get_password.side_effect = ValueError("unexpected bug")
    monkeypatch.setattr(mod, "keyring", mock_keyring)

    with pytest.raises(ValueError, match="unexpected bug"):
        mod.main()


def test_main_hides_secret_bytes_on_unicode_decode_error(capsys, caplog, monkeypatch):
    """A non-UTF-8 stored value exits 1 without leaking secret bytes."""
    mod = _import_get_pass()
    mock_keyring = MagicMock()
    mock_keyring.errors.KeyringError = _FakeKeyringError
    mock_keyring.get_password.side_effect = _non_utf8_decode_error()
    monkeypatch.setattr(mod, "keyring", mock_keyring)

    with caplog.at_level(logging.ERROR):
        with pytest.raises(SystemExit) as exc:
            mod.main()

    assert exc.value.code == 1
    assert capsys.readouterr().out == ""
    assert "not valid UTF-8" in caplog.text
    for leak in ("0xff", "position", "secret"):
        assert leak not in caplog.text


def test_main_does_not_blame_entry_when_get_keyring_fails_decode(monkeypatch):
    """A UnicodeDecodeError during backend setup propagates untouched."""
    mod = _import_get_pass()
    mock_keyring = MagicMock()
    mock_keyring.errors.KeyringError = _FakeKeyringError
    mock_keyring.get_keyring.side_effect = _non_utf8_decode_error()
    monkeypatch.setattr(mod, "keyring", mock_keyring)

    with pytest.raises(UnicodeDecodeError):
        mod.main()
    mock_keyring.get_password.assert_not_called()


def test_main_hides_secret_char_on_unicode_encode_error(caplog, monkeypatch):
    """An unencodable secret on stdout exits 1 without writing or leaking chars."""
    mod = _import_get_pass()
    mock_keyring = MagicMock()
    mock_keyring.errors.KeyringError = _FakeKeyringError
    mock_keyring.get_password.return_value = "p\xe4ss"
    monkeypatch.setattr(mod, "keyring", mock_keyring)
    raw = io.BytesIO()
    ascii_stdout = io.TextIOWrapper(raw, encoding="ascii")
    monkeypatch.setattr(sys, "stdout", ascii_stdout)

    with caplog.at_level(logging.ERROR):
        with pytest.raises(SystemExit) as exc:
            mod.main()

    ascii_stdout.flush()
    assert exc.value.code == 1
    assert raw.getvalue() == b""
    assert "locale's encoding (ascii)" in caplog.text
    for leak in ("\\xe4", "\xe4", "position", "p\xe4ss"):
        assert leak not in caplog.text


def test_cli_routes_errors_to_stderr_not_stdout():
    """Real script execution writes error logs to stderr and keeps stdout empty."""
    env = os.environ.copy()
    env["PYTHON_KEYRING_BACKEND"] = "keyring.backends.null.Keyring"
    result = subprocess.run(
        [sys.executable, os.path.join(SCRIPT_DIR, "get_pass.py")],
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )
    assert result.returncode == 1
    assert result.stdout == ""
    assert "Password not found" in result.stderr
