"""Verify tab (owner: P4): check a signature and see exactly why it passes or fails.

Students pick a message, the signer's identity (a public key or an X.509
certificate) and a signature, press Verify and get a
big VALID / INVALID banner with the reason in plain words, plus the steps from
core.verify's trace. "Change one character" tampers with the message and checks
again, so they can watch the signature break.

By default it uses the current key from the Keys page and the last signature
from the Sign page; a key and a signature can also be pasted or loaded, a file
can be checked instead of text, and the hash can be chosen.

No math here: everything comes from core.verify / core.key_io and the trace.
"""
from __future__ import annotations

import html
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QButtonGroup, QComboBox, QFileDialog, QFormLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit,
    QPlainTextEdit, QPushButton, QScrollArea, QVBoxLayout, QWidget, QBoxLayout, QSizePolicy,
)

from ecdsa_edu.core.hashing import HASHES
from ecdsa_edu.core.key_io import load_public_key, point_from_hex
from ecdsa_edu.core.keys import validate_public_point
from ecdsa_edu.core.types import PublicKey
from ecdsa_edu.core.x509 import CERTIFICATE_EXTENSIONS, CertificateInfo, certificate_supported, load_certificate
from ecdsa_edu.core.verify import verify, verify_file
from ecdsa_edu.gui.tabs.p4_logic import fmt_number, fmt_point, parse_signature_text, tamper_text, verdict_from_trace
from ecdsa_edu.gui.tabs.p4_widgets import (
    ResultBanner, explanation, go_to, heading, make_trace_view,
)
from ecdsa_edu.gui.app_state import DEFAULT_HASH
from ecdsa_edu.gui.widgets.file_limits import FILE_LIMIT_TEXT, file_size_problem, format_size
from ecdsa_edu.gui.widgets.worker import run_in_background
from ecdsa_edu.gui.widgets.wrap import soft_wrap
from ecdsa_edu.gui.widgets.cards import Card, make_page_header

__all__ = ["VerifyTab"]

WIDE_LAYOUT_WIDTH = 980  # from this page width on, inputs and result sit side by side

# Item data for the source combos.
CURRENT, PASTE, FILE = "current", "paste", "file"
# How the signer's identity is given.
PUBLIC_KEY_MODE, CERTIFICATE_MODE = "public key", "certificate"
CERT_FILTER = "Certificates (*.pem *.crt *.cer *.der);;All files (*)"
CERT_ONLY_REAL_CURVES = ("Certificate mode is unavailable on toy and custom curves. Select secp256k1 or P-256 "
                         "using the curve picker above. Generate a key and export a certificate on the Keys page, "
                         "then load it here.")


class VerifyTab(QWidget):
    """Check a signature: message + public key + signature -> VALID / INVALID."""

    HELP = ("Check whether a signature is genuine. Bob only needs the message, the signer's identity and the "
            "signature. The identity is either a public key (yours, someone else's pasted in hex, or a key file) "
            "or an X.509 certificate (.pem, .crt, .cer, .der; secp256k1 and P-256 only), which also shows who "
            "the key belongs to. Press Verify: a green VALID means this exact message was signed with the "
            "matching private key. Then press \"Change one character\" to see that even a tiny change makes the "
            "signature normally INVALID. On toy curves, different messages may still verify because the effective hash is small.")

    def __init__(self, state: Any) -> None:
        """Build the message, identity, signature and result cards, then follow the shared app state."""
        super().__init__()
        self.state = state
        self._file_path: Path | None = None
        self._loaded_pub: PublicKey | None = None
        self._certificate: CertificateInfo | None = None
        self._loaded_sig_text: str | None = None
        self._autofilled = True  # message box still holds the last signed message
        self._busy = False
        self._input_revision = 0
        self._has_verdict = False
        self._tamper_note = ""  # set by "Change one character", shown with the next result

        # ---- message
        self.msg_edit = QPlainTextEdit()
        self.msg_edit.setPlaceholderText("Type or paste the message that was signed.")
        self.msg_edit.setFixedHeight(120)
        self.msg_edit.textChanged.connect(self._on_message_edited)
        self.file_button = QPushButton("Use a file instead…")
        self.file_button.clicked.connect(self._choose_file)
        self.file_limit_label = QLabel(FILE_LIMIT_TEXT)
        self.file_limit_label.setProperty("muted", True)
        self.file_label = QLabel()
        self.file_label.setWordWrap(True)
        self.file_clear = QPushButton("Back to text")
        self.file_clear.clicked.connect(self._clear_file)
        file_row = QHBoxLayout()
        for w in (self.file_button, self.file_limit_label, self.file_label, self.file_clear):
            file_row.addWidget(w)
        file_row.addStretch(1)
        msg_box = Card("The message", "periwinkle", "1")
        msg_layout = msg_box.body
        msg_layout.addWidget(self.msg_edit)
        msg_layout.addLayout(file_row)

        # ---- signer's identity: a public key or a certificate
        self.public_key_button = QPushButton("Public key")
        self.certificate_button = QPushButton("Certificate")
        self.identity_group = QButtonGroup(self)
        for button, tip in ((self.public_key_button, "Use the signer's public key (yours, pasted, or from a file)"),
                            (self.certificate_button, "Load the signer's X.509 certificate and use the key inside")):
            button.setCheckable(True)
            button.setProperty("chip", True)
            button.setToolTip(tip)
            self.identity_group.addButton(button)
        self.public_key_button.setChecked(True)
        self.identity_group.buttonClicked.connect(lambda *_: self._on_identity_mode())
        mode_row = QHBoxLayout()
        mode_row.addWidget(QLabel("Use:"))
        mode_row.addWidget(self.public_key_button)
        mode_row.addWidget(self.certificate_button)
        mode_row.addStretch(1)

        self.key_source = QComboBox()
        self.key_source.addItem("My current public key (from the Keys page)", CURRENT)
        self.key_source.addItem("Someone else's public key (paste hex)", PASTE)
        self.key_source.addItem("Load a public key file…", FILE)
        self.key_source.activated.connect(self._key_source_chosen)
        self.key_hex = QLineEdit()
        self.key_hex.setPlaceholderText("02… or 03… (compressed) or 04… (uncompressed)")
        self.key_status = QLabel()
        self.key_status.setWordWrap(True)
        self.key_status.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.key_go = QPushButton("Go to Keys")
        self.key_go.setProperty("primary", True)
        self.key_go.clicked.connect(lambda *_: go_to(self, self.state, "Keys"))
        self.key_panel = QWidget()
        key_panel_layout = QVBoxLayout(self.key_panel)
        key_panel_layout.setContentsMargins(0, 0, 0, 0)
        key_panel_layout.addWidget(self.key_source)
        key_panel_layout.addWidget(self.key_hex)
        key_panel_layout.addWidget(self.key_status)
        key_panel_layout.addWidget(self.key_go, alignment=Qt.AlignmentFlag.AlignLeft)

        self.cert_button = QPushButton("Load certificate…")
        self.cert_button.setToolTip("An X.509 certificate file: .pem, .crt, .cer or .der")
        self.cert_button.clicked.connect(self._load_certificate)
        cert_types = QLabel(".pem .crt .cer .der · max 10 MB")
        cert_types.setProperty("muted", True)
        cert_row = QHBoxLayout()
        cert_row.addWidget(self.cert_button)
        cert_row.addWidget(cert_types, 1)
        self.cert_status = QLabel("No certificate loaded. The Keys page can export one for your own key.")
        self.cert_status.setWordWrap(True)
        self.cert_status.setTextFormat(Qt.TextFormat.RichText)
        self.cert_status.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.cert_panel = QWidget()
        cert_panel_layout = QVBoxLayout(self.cert_panel)
        cert_panel_layout.setContentsMargins(0, 0, 0, 0)
        cert_panel_layout.addLayout(cert_row)
        cert_panel_layout.addWidget(self.cert_status)
        self.cert_note = QLabel(CERT_ONLY_REAL_CURVES)
        self.cert_note.setWordWrap(True)
        self.cert_note.setProperty("muted", True)

        key_box = Card("Signer's identity", "periwinkle", "2")
        key_layout = key_box.body
        key_layout.addLayout(mode_row)
        key_layout.addWidget(self.cert_note)
        key_layout.addWidget(self.key_panel)
        key_layout.addWidget(self.cert_panel)

        # ---- signature
        self.sig_source = QComboBox()
        self.sig_source.addItem("My last signature (from the Sign page)", CURRENT)
        self.sig_source.addItem("Paste a signature", PASTE)
        self.sig_source.addItem("Load a signature file…", FILE)
        self.sig_source.activated.connect(self._sig_source_chosen)
        for combo in (self.key_source, self.sig_source):
            combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumContentsLength(8)
        self.sig_text = QLineEdit()
        self.sig_text.setPlaceholderText("r, s   for example: 7, 17   (or the hex / DER from the Sign page)")
        self.sig_status = QLabel()
        self.sig_status.setWordWrap(True)
        self.sig_status.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.sig_go = QPushButton("Go to Sign")
        self.sig_go.clicked.connect(lambda *_: go_to(self, self.state, "Sign"))
        sig_box = Card("Signature (r, s)", "periwinkle", "3")
        sig_layout = sig_box.body
        sig_layout.addWidget(self.sig_source)
        sig_layout.addWidget(self.sig_text)
        sig_layout.addWidget(self.sig_status)
        sig_layout.addWidget(self.sig_go, alignment=Qt.AlignmentFlag.AlignLeft)

        # ---- options
        self.hash_combo = QComboBox()
        for name in HASHES:
            label = name.upper().replace("SHA", "SHA-")
            if name == DEFAULT_HASH:
                label += " (recommended)"
            elif name == "sha1":
                label += " (insecure; comparison only)"
            self.hash_combo.addItem(label, name)
        self.hash_combo.setCurrentIndex(self.hash_combo.findData(DEFAULT_HASH))
        self.hash_combo.setToolTip("Must be the same hash that was used to sign. Your last signature's hash is "
                                   "chosen for you.")
        for combo in (self.key_source, self.sig_source, self.hash_combo):
            combo.setProperty("verifyCombo", True)
        self.options_box = QGroupBox("Options")
        opt = QFormLayout(self.options_box)
        opt.addRow("Hash used when signing:", self.hash_combo)

        # ---- actions + result
        self.verify_button = QPushButton("Verify")
        self.verify_button.setMinimumHeight(52)
        self.verify_button.setProperty("big", True)
        self.verify_button.setProperty("primary", True)
        self.verify_button.setToolTip("Check the signature (Ctrl+Shift+V)")
        self.verify_button.clicked.connect(self.run_verify)
        QShortcut(QKeySequence("Ctrl+Shift+V"), self, activated=self.run_verify)
        self.tamper_button = QPushButton("Change one character")
        self.tamper_button.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.tamper_button.clicked.connect(self.tamper_and_verify)
        self.banner = ResultBanner()
        self.show_math = QPushButton("Show calculations")
        self.show_math.setCheckable(True)
        self.show_math.setEnabled(False)
        self.show_math.toggled.connect(lambda on: self._toggle_trace(on))
        self.trace_view = make_trace_view(paginated=False)
        self.trace_view.hide()

        # ---- page layout
        content = QWidget()
        page = QVBoxLayout(content)
        page.setContentsMargins(12, 12, 12, 24)
        page.setSpacing(24)
        page.addWidget(make_page_header("Verify a signature", "Check that this exact message was signed with the matching private key."))
        self.columns = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.columns.setSpacing(24)
        left = QVBoxLayout()
        left.setSpacing(24)
        left.addWidget(msg_box)
        self.inputs = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.inputs.setSpacing(24)
        self.inputs.addWidget(key_box)
        self.inputs.addWidget(sig_box)
        left.addLayout(self.inputs)
        left.addWidget(self.options_box)
        left.addStretch()
        self.columns.addLayout(left, 3)
        self.result_card = Card("Result", "olive")
        self.result_card.body.addWidget(self.verify_button)
        self.result_card.body.addWidget(self.banner)
        self.toy_warning = QLabel("Toy curve warning: different messages can share an effective hash and pass verification. Teaching only — not secure.")
        self.toy_warning.setWordWrap(True)
        self.toy_warning.setProperty("muted", True)
        self.result_card.body.addWidget(self.toy_warning)
        self.result_card.body.addWidget(self.tamper_button)
        self.result_card.body.addWidget(self.show_math)
        self.result_card.body.addStretch()
        self.columns.addWidget(self.result_card, 2)
        page.addLayout(self.columns)
        # The steps get the full page width below the inputs: a trace inside the
        # narrow Result column used to force the page sideways.
        self.trace_card = Card("How the signature was checked", "white")
        self.trace_card.body.addWidget(self.trace_view)
        self.trace_view.show()
        self.trace_card.hide()
        page.addWidget(self.trace_card)
        page.addStretch(1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(content)
        self.page_scroll = scroll
        if hasattr(self.trace_view, "use_page_scrolling"):
            self.trace_view.use_page_scrolling(scroll)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)

        # ---- state wiring
        self.certificate_button.toggled.connect(self._invalidate_verdict)
        for combo in (self.key_source, self.sig_source, self.hash_combo):
            combo.currentIndexChanged.connect(self._invalidate_verdict)
        for field in (self.key_hex, self.sig_text):
            field.textChanged.connect(self._invalidate_verdict)
        for name, slot in (("keysChanged", self._on_keys_changed), ("signatureChanged", self._on_new_signature),
                           ("curveChanged", self._invalidate_verdict)):
            signal = getattr(state, name, None)
            if signal is not None:
                signal.connect(slot)
        self._clear_file()
        self._on_key_source()
        self._on_identity_mode()
        self._on_new_signature()
        self._refresh_key_status()

    def resizeEvent(self, event) -> None:  # noqa: N802
        """Put the cards side by side on wide pages and stack them on narrow ones."""
        super().resizeEvent(event)
        if hasattr(self, "columns"):
            # Decide on the page's own width: the window also holds the sidebar.
            wide = self.width() >= WIDE_LAYOUT_WIDTH
            direction = QBoxLayout.Direction.LeftToRight if wide else QBoxLayout.Direction.TopToBottom
            self.columns.setDirection(direction)
            self.inputs.setDirection(direction)

    # ------------------------------------------------------------ tab contract
    def set_curve(self, curve: Any) -> None:
        """New curve: keys and signatures from the old curve no longer apply."""
        self._invalidate_verdict()
        self._loaded_pub = None
        self._loaded_sig_text = None
        self.key_hex.clear()
        self.sig_text.clear()
        self._on_identity_mode()
        self._refresh_key_status()
        self._on_new_signature()
        name = getattr(curve, "name", "the new curve")
        self.banner.show_message("info", f"Curve changed to {name}",
                                 "Keys and signatures from the old curve were cleared.")

    # ------------------------------------------------------------ identity: key or certificate
    def identity_mode(self) -> str:
        """Whether the signer is given by a public key or by a certificate."""
        return CERTIFICATE_MODE if self.certificate_button.isChecked() else PUBLIC_KEY_MODE

    def _on_identity_mode(self) -> None:
        """Show the inputs of the chosen mode. Certificates need a curve X.509 can name."""
        curve = getattr(self.state, "curve", None)
        supported = curve is not None and certificate_supported(curve)
        self.certificate_button.setEnabled(supported)
        self.certificate_button.setToolTip(
            "Load the signer's X.509 certificate and use the key inside" if supported else CERT_ONLY_REAL_CURVES)
        self.cert_note.setVisible(not supported)
        self.toy_warning.setVisible(curve is not None and curve.n.bit_length() < 128)
        if not supported and self.certificate_button.isChecked():
            self.public_key_button.setChecked(True)
        certificate = self.identity_mode() == CERTIFICATE_MODE
        self.key_panel.setVisible(not certificate)
        self.cert_panel.setVisible(certificate)

    def _load_certificate(self, *_: Any) -> None:
        """Ask for a certificate file, check it and keep it for the next verification."""
        path, _ = QFileDialog.getOpenFileName(self, "Load a certificate", "", CERT_FILTER)
        if not path:
            return
        name = Path(path).name
        if Path(path).suffix.lower() not in CERTIFICATE_EXTENSIONS:
            self.banner.show_message("bad", "Not a certificate file",
                                     f"{name}: choose a certificate file (.pem, .crt, .cer or .der).")
            return
        problem = file_size_problem(path)
        if problem:
            self.banner.show_message("bad", "File too large" if "limit" in problem else "Could not use the file",
                                     f"{name}: {problem}")
            return
        try:
            info = load_certificate(Path(path).read_bytes())
        except OSError as exc:
            self.banner.show_message("bad", "Could not read the file", f"{name}: {exc.strerror or exc}")
            return
        except ValueError as exc:  # keep the previous certificate
            self.banner.show_message("bad", "Not a valid certificate", f"{name}: {exc}")
            return
        self._certificate = info
        self._invalidate_verdict()
        self.banner.show_message("info", "Certificate loaded", f"{name}: press Verify to check the signature.")
        self._show_certificate()

    def _show_certificate(self) -> None:
        """Show the loaded certificate's subject, curve, key, dates and self-signature check."""
        info = self._certificate
        if info is None:
            return
        Q = info.public_key.Q
        if info.signature_valid is True:
            check = "✔ its own signature is valid (self-signed)"
        elif info.signature_valid is False:
            check = "✘ its own signature is NOT valid: the certificate was changed"
        else:
            check = f"issued by “{html.escape(info.issuer)}”: that signature is not checked here"
        dates = f"{info.not_before:%Y-%m-%d} to {info.not_after:%Y-%m-%d}"
        if not info.is_current():
            dates += " (<b>not valid today</b>)"
        self.cert_status.setText(soft_wrap(
            f"<b>Subject:</b> {html.escape(info.subject or '(no name)')}<br>"
            f"<b>Curve:</b> {html.escape(info.curve.name)}<br>"
            f"<b>Public key Q:</b> {fmt_point(Q, info.curve)}<br>"
            f"<b>Valid:</b> {dates}<br>{check}"))

    def _set_key_status(self, text: str) -> None:
        """Show a message under the public-key inputs."""
        self.key_status.setText(soft_wrap(text))  # long hex keys wrap inside the card

    def _set_sig_status(self, text: str) -> None:
        """Show a message under the signature inputs."""
        self.sig_status.setText(soft_wrap(text))

    def _toggle_trace(self, visible: bool) -> None:
        """Show the recorded verification steps only when requested."""
        self.show_math.setText("Hide calculations" if visible else "Show calculations")
        self.trace_card.setVisible(visible)

    # ------------------------------------------------------------ inputs
    def _on_message_edited(self) -> None:
        """The user typed, so stop auto-filling and drop the old result."""
        self._autofilled = False
        self._invalidate_verdict()

    def _set_message(self, text: str) -> None:
        """Replace the message without counting it as typing by the user."""
        self.msg_edit.blockSignals(True)
        self.msg_edit.setPlainText(text)
        self.msg_edit.blockSignals(False)
        self._invalidate_verdict()

    def _choose_file(self, *_: Any) -> None:
        """Verify a file instead of the typed text, if it is within the size limit."""
        path, _ = QFileDialog.getOpenFileName(self, "Choose the file that was signed", "", "All files (*)")
        if not path:
            return
        problem = file_size_problem(path)
        if problem:  # keep whatever was selected before
            self.banner.show_message("bad", "File too large" if "limit" in problem else "Could not use the file",
                                     f"{Path(path).name}: {problem}")
            return
        self._file_path = Path(path)
        self._invalidate_verdict()
        self.file_label.setText(f"File: <b>{html.escape(self._file_path.name)}</b> "
                                f"({format_size(self._file_path.stat().st_size)})")
        self.msg_edit.setEnabled(False)
        self.file_clear.setVisible(True)
        self._update_tamper_button()

    def _clear_file(self, *_: Any) -> None:
        """Go back to verifying the typed text."""
        self._file_path = None
        self._invalidate_verdict()
        self.file_label.setText("")
        self.msg_edit.setEnabled(True)
        self.file_clear.setVisible(False)
        self._update_tamper_button()

    def _on_new_signature(self) -> None:
        """Pre-fill the message with the one just signed (unless the user typed their own)."""
        if self.sig_source.currentData() == CURRENT:
            self._invalidate_verdict()
        last_msg = getattr(self.state, "last_msg", None)
        if last_msg is not None and (self._autofilled or not self.msg_edit.toPlainText()):
            self._set_message(last_msg.decode("utf-8", errors="replace"))
            self._autofilled = True
        if getattr(self.state, "last_sig", None) is not None:
            # Verify with the hash the signature was made with.
            index = self.hash_combo.findData(getattr(self.state, "last_hash", DEFAULT_HASH))
            if index >= 0:
                self.hash_combo.setCurrentIndex(index)
        self._on_sig_source()

    def _on_keys_changed(self) -> None:
        """The app's keys changed: drop a result that used them and refresh the status."""
        if self.identity_mode() == PUBLIC_KEY_MODE and self.key_source.currentData() == CURRENT:
            self._invalidate_verdict()
        self._refresh_key_status()

    def _key_source_chosen(self, *_: Any) -> None:
        """The user picked where the public key comes from."""
        if self.key_source.currentData() == FILE:
            self._load_key_file()
        self._on_key_source()

    def _on_key_source(self, *_: Any) -> None:
        """Show the paste box only when pasting a key."""
        self.key_hex.setVisible(self.key_source.currentData() == PASTE)
        self._refresh_key_status()

    def _load_key_file(self) -> None:
        """Load a public key file; fall back to the current key if that fails."""
        path, _ = QFileDialog.getOpenFileName(self, "Load a public key", "", "Key files (*.json);;All files (*)")
        if not path:
            if self._loaded_pub is None:
                self.key_source.setCurrentIndex(0)
            return
        try:
            self._loaded_pub = load_public_key(path)
        except (ValueError, OSError) as exc:
            self._loaded_pub = None
            self.key_source.setCurrentIndex(0)
            self.banner.show_message("bad", "Could not load the key", str(exc))
        else:
            self._invalidate_verdict()

    def _refresh_key_status(self, *_: Any) -> None:
        """Say which public key will be used."""
        source = self.key_source.currentData()
        pub = getattr(self.state, "pub", None)
        curve = getattr(self.state, "curve", None)
        self.key_go.setVisible(False)
        if source == CURRENT:
            if pub is None:
                self._set_key_status("You don't have a key yet.")
                self.key_go.setVisible(True)
            else:
                self._set_key_status(f"Using your public key Q = {fmt_point(pub.Q, curve)}")
        elif source == FILE:
            self._set_key_status(
                f"Loaded key Q = {fmt_point(self._loaded_pub.Q, curve)} on {self._loaded_pub.curve.name}"
                if self._loaded_pub else "No key file loaded.")
        else:
            self._set_key_status("Paste the public key exactly as the Keys page shows it.")

    def _sig_source_chosen(self, *_: Any) -> None:
        """The user picked where the signature comes from."""
        if self.sig_source.currentData() == FILE:
            self._load_sig_file()
        self._on_sig_source()

    def _on_sig_source(self, *_: Any) -> None:
        """Show the inputs and status for the chosen signature source."""
        source = self.sig_source.currentData()
        self.sig_text.setVisible(source == PASTE)
        self.sig_go.setVisible(False)
        sig = getattr(self.state, "last_sig", None)
        if source == CURRENT:
            if sig is None:
                self._set_sig_status("You haven't signed anything yet.")
                self.sig_go.setVisible(True)
            else:
                curve = getattr(self.state, "curve", None)
                self._set_sig_status(f"Using your last signature: r = {fmt_number(sig.r, curve)}, "
                                        f"s = {fmt_number(sig.s, curve)}")
        elif source == FILE:
            self._set_sig_status("Signature loaded from file." if self._loaded_sig_text else "")
        else:
            self._set_sig_status("Type r, s (two numbers), or paste the hex or DER from the Sign page.")

    def _load_sig_file(self) -> None:
        """Read a signature file (text, or binary DER turned into hex)."""
        path, _ = QFileDialog.getOpenFileName(self, "Load a signature")
        if not path:
            if self._loaded_sig_text is None:
                self.sig_source.setCurrentIndex(0)
            return
        try:
            raw = Path(path).read_bytes()[:10_000]
        except OSError as exc:
            self.sig_source.setCurrentIndex(0)
            self.banner.show_message("bad", "Could not read the file", exc.strerror or str(exc))
            return
        try:
            self._loaded_sig_text = raw.decode("ascii").strip()
        except UnicodeDecodeError:
            self._loaded_sig_text = raw.hex()  # binary DER: hand it over as hex
        self._invalidate_verdict()

    def _invalidate_verdict(self, *_: Any) -> None:
        """Clear the displayed result and invalidate any worker using older inputs."""
        self._input_revision += 1
        self._tamper_note = ""
        if self._has_verdict:
            self._has_verdict = False
            self.trace_view.set_trace([])
            self.show_math.setChecked(False)
            self.show_math.setEnabled(False)
            self._set_result_card_color("olive")
        elif not self._busy:
            return
        self.banner.show_message("info", "Inputs changed", "Press Verify to check the current inputs.")

    # ------------------------------------------------------------ collect + verify
    def _collect(self) -> tuple[PublicKey, Any, Any, str]:
        """Gather the inputs, or raise ValueError with a message a student can act on."""
        curve = getattr(self.state, "curve", None)
        if curve is None:
            raise ValueError("Choose a curve first (toolbar at the top).")

        source = self.key_source.currentData()
        if self.identity_mode() == CERTIFICATE_MODE:
            info = self._certificate
            if info is None:
                raise ValueError("Load the signer's certificate first.")
            if info.signature_valid is False:
                raise ValueError("The certificate's own signature is not valid, so the key inside cannot be "
                                 "trusted.")
            pub = info.public_key
            if pub.curve != curve:
                raise ValueError(f"This certificate's key is on {pub.curve.name}. Select that curve at the top "
                                 "first.")
        elif source == CURRENT:
            pub = getattr(self.state, "pub", None)
            if pub is None:
                raise ValueError("You need a public key first: make one on the Keys page.")
        elif source == PASTE:
            text = self.key_hex.text().strip()
            if not text:
                raise ValueError("Paste the public key in hex first.")
            Q = point_from_hex(curve, text)
            validate_public_point(curve, Q)  # the same checks as for a key file
            pub = PublicKey(Q, curve)
        else:
            pub = self._loaded_pub
            if pub is None:
                raise ValueError("Load a public key file first.")
            if pub.curve != curve:
                raise ValueError(f"This key belongs to the curve {pub.curve.name}. Select that curve at the top "
                                 "first.")

        source = self.sig_source.currentData()
        if source == CURRENT:
            sig = getattr(self.state, "last_sig", None)
            if sig is None:
                raise ValueError("There is no signature yet: sign a message on the Sign page, or paste one.")
        elif source == PASTE:
            sig = parse_signature_text(self.sig_text.text(), curve)
        else:
            if not self._loaded_sig_text:
                raise ValueError("Load a signature file first.")
            sig = parse_signature_text(self._loaded_sig_text, curve)

        message: Any = self._file_path if self._file_path is not None else \
            self.msg_edit.toPlainText().encode("utf-8")
        return pub, message, sig, self.hash_combo.currentData() or DEFAULT_HASH

    def run_verify(self, *_: Any) -> None:
        """Check the inputs, then verify on a background thread so the window stays responsive."""
        if self._busy:
            return
        try:
            pub, message, sig, hash_name = self._collect()
        except ValueError as exc:
            self._tamper_note = ""
            text = str(exc)
            # "...first" messages mean a missing step; anything else is input that can't be used.
            missing_step = "first" in text
            self.banner.show_message("info" if missing_step else "bad",
                                     "Not ready yet" if missing_step else "Check your input",
                                     text[:1].upper() + text[1:])
            return
        trace: list = []
        fn = verify_file if isinstance(message, Path) else verify
        # Remember which inputs this run used, so a late result for old inputs is ignored.
        revision = self._input_revision
        self._set_busy(True)

        def on_done(ok: bool) -> None:
            """Show the result, unless the inputs changed while verifying."""
            self._set_busy(False)
            if revision == self._input_revision:
                self._show_result(ok, trace)

        def on_error(exc: Exception) -> bool:
            """Report the error in the banner, unless the inputs changed meanwhile."""
            self._set_busy(False)
            if revision == self._input_revision:
                self._tamper_note = ""
                self.banner.show_message("bad", "Could not verify", str(exc))
            return True  # The page handles errors for both current and stale requests.

        run_in_background(fn, pub, message, sig, hash_name, trace, on_done=on_done, on_error=on_error)

    def tamper_and_verify(self, *_: Any) -> None:
        """Change one character of the message and verify again."""
        if self._busy:
            return
        if self._file_path is not None:
            self.banner.show_message("info", "Tamper works on typed messages",
                                     "Switch back to text to try it, or edit the file and verify again.")
            return
        new_text, what = tamper_text(self.msg_edit.toPlainText())
        self._set_message(new_text)
        self._autofilled = False
        self._tamper_note = what
        self.run_verify()

    def _show_result(self, ok: bool, trace: list) -> None:
        """Fill the banner and the step list, and tell the app a verification finished."""
        verdict = verdict_from_trace(ok, trace)
        self._has_verdict = True
        note = self._tamper_note
        self._tamper_note = ""
        detail = (f"We {note}. " if note else "") + verdict.reason
        curve = getattr(self.state, "curve", None)
        if verdict.valid and curve is not None and curve.n.bit_length() < 128:
            detail = (f"We {note}. " if note else "") + "The signature passes the mathematical check. On a toy curve, this does not prove the exact message is unchanged."
        self.banner.show_message("good" if verdict.valid else "bad", verdict.headline, detail)
        self._set_result_card_color("olive" if verdict.valid else "pink")
        self.trace_view.set_trace(trace)
        self.show_math.setEnabled(bool(trace))
        signal = getattr(self.state, "verificationCompleted", None)
        if signal is not None:
            signal.emit(bool(ok))

    def _set_result_card_color(self, color: str) -> None:
        """Recolour the result card."""
        self.result_card.setProperty("card", color)
        self.result_card.style().unpolish(self.result_card)
        self.result_card.style().polish(self.result_card)

    def _set_busy(self, busy: bool) -> None:
        """Disable the buttons while a verification is running."""
        self._busy = busy
        self.verify_button.setEnabled(not busy)
        self._update_tamper_button()

    def _update_tamper_button(self) -> None:
        """Tampering only works on typed text, not on files."""
        typed = self._file_path is None
        self.tamper_button.setEnabled(typed and not self._busy)
        self.tamper_button.setToolTip(
            "Changes one character of the message, then verifies again" if typed else
            "Choose Back to text to change a character of the typed message."
        )
