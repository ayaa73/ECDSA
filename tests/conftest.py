"""Shared pytest setup: run Qt without a display so GUI tests work everywhere."""
import datetime as dt
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # must be set before Qt starts


import pytest
from PySide6.QtCore import QSettings


@pytest.fixture(autouse=True)
def _isolated_settings(tmp_path):
    """Every test gets its own empty settings store, so the remembered curve or
    window size of one test (or of your own use of the app) never leaks into another."""
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(tmp_path / "settings"))
    # Nothing should use the native format (the registry on Windows), but isolate it too.
    QSettings.setPath(QSettings.Format.NativeFormat, QSettings.Scope.UserScope, str(tmp_path / "native"))
    yield


@pytest.fixture(autouse=True)
def _no_blocking_message_boxes(monkeypatch):
    """A real message box waits for a click, which would freeze a test forever.
    Replace them with versions that return at once. A test that wants to check a
    message box patches it again itself (that patch wins)."""
    from PySide6.QtWidgets import QMessageBox

    ok = QMessageBox.StandardButton.Ok
    for name in ("information", "warning", "critical", "question"):
        monkeypatch.setattr(QMessageBox, name, lambda *args, **kwargs: ok)
    monkeypatch.setattr(QMessageBox, "about", lambda *args, **kwargs: None)
    monkeypatch.setattr(QMessageBox, "exec", lambda self: ok)
    yield


@pytest.fixture(autouse=True)
def _delete_windows_after_each_test():
    """pytest-qt closes the widgets a test made but does not delete them. Hidden
    windows from earlier tests would pile up, and every theme switch restyles all
    of them, which made later tests very slow. Delete them for real."""
    yield
    from PySide6.QtCore import QCoreApplication, QEvent
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    if app is None:
        return
    for widget in app.topLevelWidgets():
        if not widget.isVisible():
            widget.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


@pytest.fixture
def issue_certificate():
    """Make a signer certificate with a separate issuer key, using test-only cryptography."""
    pytest.importorskip("cryptography")
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID

    def issue(subject_key, *, expired=False):
        issuer_key = ec.generate_private_key(ec.SECP256R1())
        now = dt.datetime.now(dt.timezone.utc)
        return (x509.CertificateBuilder()
                .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Alice")]))
                .issuer_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Example CA")]))
                .public_key(subject_key.public_key())
                .serial_number(x509.random_serial_number())
                .not_valid_before(now - dt.timedelta(days=2))
                .not_valid_after(now + dt.timedelta(days=-1 if expired else 1))
                .sign(issuer_key, hashes.SHA256()))

    return issue
