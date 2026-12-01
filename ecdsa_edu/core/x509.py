"""Read X.509 certificates to extract EC public keys and display metadata.

The loader supports the two named curves available in ECDSA Lab, secp256k1
and P-256. It reads the certificate fields without validating issuer trust.
"""
from __future__ import annotations

import base64
import binascii
import datetime as _dt
from dataclasses import dataclass

from ecdsa_edu.core.curve import Curve
from ecdsa_edu.core.curves_registry import CURVES
from ecdsa_edu.core.key_io import point_from_hex
from ecdsa_edu.core.keys import validate_public_point
from ecdsa_edu.core.types import PublicKey

__all__ = [
    "CERTIFICATE_EXTENSIONS", "CertificateInfo", "certificate_supported", "load_certificate",
]

CERTIFICATE_EXTENSIONS = (".pem", ".crt", ".cer", ".der")

# Object identifiers (OIDs) used below.
_OID_EC_PUBLIC_KEY = "1.2.840.10045.2.1"
_OID_COMMON_NAME = "2.5.4.3"
_CURVE_OIDS = {"secp256k1": "1.3.132.0.10", "P-256": "1.2.840.10045.3.1.7"}
_PEM_BEGIN, _PEM_END = "-----BEGIN CERTIFICATE-----", "-----END CERTIFICATE-----"


def certificate_supported(curve: Curve) -> bool:
    """True if the app can load certificate keys on ``curve``."""
    return curve.name in _CURVE_OIDS and CURVES.get(curve.name) == curve


# ---------------------------------------------------------------- DER reading
class _Reader:
    """Walks through DER bytes one TLV at a time."""

    def __init__(self, data: bytes) -> None:
        self.data, self.pos = data, 0

    def done(self) -> bool:
        return self.pos >= len(self.data)

    def read(self, expected_tag: int | None = None) -> tuple[int, bytes]:
        """Return the tag and content."""
        if self.pos + 2 > len(self.data):
            raise ValueError("the file ends in the middle of the certificate")
        tag, first = self.data[self.pos], self.data[self.pos + 1]
        self.pos += 2
        if first & 0x80:
            count = first & 0x7F
            if count == 0 or count > 4 or self.pos + count > len(self.data):
                raise ValueError("the certificate has a broken length field")
            length = int.from_bytes(self.data[self.pos:self.pos + count], "big")
            self.pos += count
        else:
            length = first
        end = self.pos + length
        if end > len(self.data):
            raise ValueError("the file ends in the middle of the certificate")
        if expected_tag is not None and tag != expected_tag:
            raise ValueError("this is not the structure of an X.509 certificate")
        content = self.data[self.pos:end]
        self.pos = end
        return tag, content


def _read_oid(content: bytes) -> str:
    if not content:
        raise ValueError("empty object identifier")
    numbers = [content[0] // 40, content[0] % 40]
    value = 0
    for byte in content[1:]:
        value = (value << 7) | (byte & 0x7F)
        if not byte & 0x80:
            numbers.append(value)
            value = 0
    return ".".join(map(str, numbers))


def _read_name(content: bytes) -> str:
    """The common name (CN) of a Name, or the empty string if it has none."""
    names = _Reader(content)
    while not names.done():
        _, rdn = names.read(0x31)
        attributes = _Reader(rdn)
        while not attributes.done():
            _, pair = attributes.read(0x30)
            inner = _Reader(pair)
            _, oid = inner.read(0x06)
            _, value = inner.read()
            if _read_oid(oid) == _OID_COMMON_NAME:
                return value.decode("utf-8", errors="replace")
    return ""


def _read_time(tag: int, content: bytes) -> _dt.datetime:
    text = content.decode("ascii", errors="replace")
    if tag not in (0x17, 0x18):
        raise ValueError("the certificate has an invalid date format")
    if tag == 0x17:
        # X.509 UTCTime represents 1950–2049.
        year = text[:2]
        text = ("19" if year >= "50" else "20") + text
    fmt = "%Y%m%d%H%M%SZ"
    try:
        return _dt.datetime.strptime(text, fmt).replace(tzinfo=_dt.timezone.utc)
    except ValueError:
        raise ValueError(f"unreadable date in the certificate: {text!r}") from None


# ---------------------------------------------------------------- public API
@dataclass(frozen=True)
class CertificateInfo:
    subject: str
    issuer: str
    not_before: _dt.datetime
    not_after: _dt.datetime
    public_key: PublicKey

    @property
    def curve(self) -> Curve:
        return self.public_key.curve

    def is_current(self, now: _dt.datetime | None = None) -> bool:
        now = now or _dt.datetime.now(_dt.timezone.utc)
        return self.not_before <= now <= self.not_after


def _der_from_file_bytes(data: bytes) -> bytes:
    text = data.lstrip()
    if text.startswith(b"-----BEGIN"):
        decoded = data.decode("ascii", errors="replace")
        if _PEM_BEGIN not in decoded:
            raise ValueError("this PEM file does not contain a certificate (it may be a key file)")
        body, end, _ = decoded.split(_PEM_BEGIN, 1)[1].partition(_PEM_END)
        if not end:
            raise ValueError("the PEM certificate is missing its end marker")
        try:
            return base64.b64decode("".join(body.split()), validate=True)
        except (binascii.Error, ValueError):
            raise ValueError("the PEM text is damaged (invalid base64)") from None
    if not data or data[0] != 0x30:
        raise ValueError("this is not a certificate: expected PEM text or DER bytes")
    return data


def load_certificate(data: bytes) -> CertificateInfo:
    """Read a PEM or DER certificate. Raises ValueError with a readable reason."""
    der = _der_from_file_bytes(data)
    outer = _Reader(der)
    _, certificate = outer.read(0x30)
    if not outer.done():
        raise ValueError("unexpected extra data after the certificate")
    parts = _Reader(certificate)
    _, tbs_content = parts.read(0x30)
    _, algorithm = parts.read(0x30)
    _, signature_bits = parts.read(0x03)
    _Reader(algorithm).read(0x06)
    if not parts.done() or len(signature_bits) < 2 or signature_bits[0] != 0:
        raise ValueError("the certificate has a malformed signature field")

    fields = _Reader(tbs_content)
    tag, _ = fields.read()
    if tag == 0xA0:  # optional version; the serial number follows
        fields.read(0x02)
    elif tag != 0x02:
        raise ValueError("this is not the structure of an X.509 certificate")
    fields.read(0x30)  # signature algorithm (repeated inside the signed part)
    _, issuer = fields.read(0x30)
    _, validity = fields.read(0x30)
    _, subject = fields.read(0x30)
    _, key_info = fields.read(0x30)

    times = _Reader(validity)
    tag1, start = times.read()
    tag2, end = times.read()

    key_parts = _Reader(key_info)
    _, key_algorithm = key_parts.read(0x30)
    _, key_bits = key_parts.read(0x03)
    algorithm_parts = _Reader(key_algorithm)
    _, key_type = algorithm_parts.read(0x06)
    if _read_oid(key_type) != _OID_EC_PUBLIC_KEY:
        raise ValueError("this certificate does not hold an elliptic-curve (ECDSA) key; it may be an RSA "
                         "certificate")
    tag, curve_oid = algorithm_parts.read()
    curve_name = next((name for name, oid in _CURVE_OIDS.items() if tag == 0x06 and oid == _read_oid(curve_oid)),
                      None)
    if curve_name is None:
        shown = _read_oid(curve_oid) if tag == 0x06 else "explicit parameters"
        raise ValueError(f"the key uses a curve this app does not support ({shown}); secp256k1 and P-256 are "
                         "supported")
    curve = CURVES[curve_name]
    if not key_bits or key_bits[0] != 0:
        raise ValueError("the public key in the certificate is damaged")
    Q = point_from_hex(curve, key_bits[1:].hex())
    validate_public_point(curve, Q)
    public_key = PublicKey(Q, curve)

    return CertificateInfo(_read_name(subject), _read_name(issuer),
                           _read_time(tag1, start), _read_time(tag2, end), public_key)
