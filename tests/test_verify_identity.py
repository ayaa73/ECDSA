"""Verify with a public key supplied directly or read from an issued certificate."""
from __future__ import annotations

import pytest
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QFileDialog, QPushButton

from ecdsa_edu.core.curves_registry import get_curve
from ecdsa_edu.core.key_io import point_to_hex
from ecdsa_edu.core.keys import generate_keypair
from ecdsa_edu.core.sign import sign
from ecdsa_edu.core.types import PrivateKey
from ecdsa_edu.gui.app_state import AppState
from ecdsa_edu.gui.tabs.keys_tab import KeysTab
from ecdsa_edu.gui.tabs.verify_tab import CERTIFICATE_MODE, PASTE, PUBLIC_KEY_MODE, VerifyTab
from ecdsa_edu.gui.widgets.file_limits import MAX_FILE_BYTES

WAIT = 15_000


def _verdict(qtbot, tab) -> str:
    tab.banner.show_message("info", "", "")
    tab.run_verify()
    qtbot.waitUntil(lambda: not tab._busy and tab.banner.headline != "", timeout=WAIT)
    return tab.banner.headline


@pytest.fixture
def p256_state(qapp):
    return AppState(curve=get_curve("P-256"), settings=QSettings())


def test_keys_has_no_certificate_export(qtbot, p256_state):
    keys = KeysTab(p256_state)
    qtbot.addWidget(keys)
    keys.generate()
    qtbot.waitUntil(lambda: not keys._busy, timeout=WAIT)
    assert keys.btn_save_pub.isEnabled()
    assert not any("certificate" in button.text().lower() for button in keys.findChildren(QPushButton))


def test_verify_uses_the_key_from_an_issued_certificate(qtbot, p256_state, tmp_path, monkeypatch, issue_certificate):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    verify = VerifyTab(p256_state)
    qtbot.addWidget(verify)
    subject_key = ec.generate_private_key(ec.SECP256R1())
    cert = issue_certificate(subject_key)
    path = tmp_path / "alice.der"
    path.write_bytes(cert.public_bytes(serialization.Encoding.DER))

    priv = PrivateKey(subject_key.private_numbers().private_value, p256_state.curve)
    p256_state.set_signature(sign(priv, b"Hello Bob", "sha512"), b"Hello Bob", "sha512")
    assert p256_state.pub is None
    verify.certificate_button.click()
    assert verify.identity_mode() == CERTIFICATE_MODE
    assert verify.cert_panel.isVisibleTo(verify) and not verify.key_panel.isVisibleTo(verify)
    assert _verdict(qtbot, verify) == "Not ready yet" and "certificate first" in verify.banner.text()

    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, **k: (str(path), ""))
    verify.cert_button.click()
    assert verify.banner.headline == "Certificate loaded"
    text = verify.cert_status.text()
    assert "Alice" in text and "P-256" in text and "Example CA" in text
    assert "Issuer trust is not checked" in text
    assert _verdict(qtbot, verify) == "VALID"
    verify._set_message("Hello Eve")
    assert _verdict(qtbot, verify) == "INVALID"


def test_expired_certificate_is_explained(qtbot, p256_state, tmp_path, monkeypatch, issue_certificate):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    verify = VerifyTab(p256_state)
    qtbot.addWidget(verify)
    verify.certificate_button.click()
    cert = issue_certificate(ec.generate_private_key(ec.SECP256R1()), expired=True)
    path = tmp_path / "expired.pem"
    path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, **k: (str(path), ""))
    verify.cert_button.click()
    assert verify.banner.headline == "Not a valid certificate" and verify._certificate is None
    assert "expired" in verify.banner.text()


def test_certificate_mode_is_greyed_out_on_toy_curves(qtbot):
    state = AppState(curve=get_curve("toy-17"), settings=QSettings())
    verify = VerifyTab(state)
    qtbot.addWidget(verify)
    assert not verify.certificate_button.isEnabled() and not verify.cert_note.isHidden()
    assert "secp256k1 and P-256" in verify.cert_note.text()
    state.set_curve(get_curve("secp256k1"))
    verify.set_curve(state.curve)
    assert verify.certificate_button.isEnabled() and verify.cert_note.isHidden()


@pytest.mark.parametrize("name, content, headline", [
    ("notes.txt", b"hello", "Not a certificate file"),
    ("broken.pem", b"-----BEGIN CERTIFICATE-----\nAAAA\n-----END CERTIFICATE-----\n", "Not a valid certificate"),
    ("random.der", b"\x30\x03\x01\x02", "Not a valid certificate"),
])
def test_wrong_or_corrupt_certificate_files_are_explained(qtbot, p256_state, tmp_path, monkeypatch,
                                                         name, content, headline):
    verify = VerifyTab(p256_state)
    qtbot.addWidget(verify)
    verify.certificate_button.click()
    path = tmp_path / name
    path.write_bytes(content)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, **k: (str(path), ""))
    verify._load_certificate()
    assert verify.banner.headline == headline and verify._certificate is None


def test_certificate_over_10_mb_is_refused(qtbot, p256_state, tmp_path, monkeypatch):
    verify = VerifyTab(p256_state)
    qtbot.addWidget(verify)
    path = tmp_path / "huge.pem"
    with open(path, "wb") as f:
        f.truncate(MAX_FILE_BYTES + 1)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, **k: (str(path), ""))
    verify._load_certificate()
    assert verify.banner.headline == "File too large" and verify._certificate is None


def test_certificate_on_another_curve_asks_to_switch(qtbot, tmp_path, monkeypatch, issue_certificate):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    subject_key = ec.generate_private_key(ec.SECP256K1())
    k1 = get_curve("secp256k1")
    priv = PrivateKey(subject_key.private_numbers().private_value, k1)
    path = tmp_path / "alice.crt"
    path.write_bytes(issue_certificate(subject_key).public_bytes(serialization.Encoding.PEM))
    state = AppState(curve=get_curve("P-256"), settings=QSettings())
    verify = VerifyTab(state)
    qtbot.addWidget(verify)
    verify.certificate_button.click()
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, **k: (str(path), ""))
    verify._load_certificate()
    state.set_signature(sign(priv, b"hi", "sha512"), b"hi", "sha512")
    verify._set_message("hi")
    verify.run_verify()
    assert "secp256k1" in verify.banner.text() and "Select that curve" in verify.banner.text()


def test_someone_elses_public_key_can_be_pasted(qtbot):
    state = AppState(curve=get_curve("toy-97"), settings=QSettings())
    verify = VerifyTab(state)
    qtbot.addWidget(verify)
    priv, pub = generate_keypair(state.curve)  # Bob's key: not the app's own
    state.set_signature(sign(priv, b"from Bob", "sha512"), b"from Bob", "sha512")
    assert verify.identity_mode() == PUBLIC_KEY_MODE
    verify.key_source.setCurrentIndex(verify.key_source.findData(PASTE))
    verify._on_key_source()
    assert "Someone else" in verify.key_source.currentText() and verify.key_hex.isVisibleTo(verify)
    verify.key_hex.setText(point_to_hex(state.curve, pub.Q, compressed=True))
    assert _verdict(qtbot, verify) == "VALID"
    verify.key_hex.setText("040102")  # (1, 2) is not a point on toy-97
    assert _verdict(qtbot, verify) == "Check your input"
