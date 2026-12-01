"""Load certificates issued independently of ECDSA Lab."""
from __future__ import annotations

import pytest

from ecdsa_edu.core.curves_registry import get_curve
from ecdsa_edu.core.x509 import certificate_supported, load_certificate


def test_only_named_curves_are_supported():
    assert certificate_supported(get_curve("secp256k1")) and certificate_supported(get_curve("P-256"))
    assert not certificate_supported(get_curve("toy-17")) and not certificate_supported(get_curve("toy-97"))


@pytest.mark.parametrize("curve_name", ["secp256k1", "P-256"])
@pytest.mark.parametrize("encoding_name", ["PEM", "DER"])
def test_loads_the_subject_key_from_an_issued_certificate(issue_certificate, curve_name, encoding_name):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    curves = {"secp256k1": ec.SECP256K1(), "P-256": ec.SECP256R1()}
    key = ec.generate_private_key(curves[curve_name])
    cert = issue_certificate(key)
    info = load_certificate(cert.public_bytes(getattr(serialization.Encoding, encoding_name)))
    numbers = key.public_key().public_numbers()
    assert info.curve == get_curve(curve_name) and info.public_key.Q == (numbers.x, numbers.y)
    assert info.subject == "Alice" and info.issuer == "Example CA" and info.is_current()


@pytest.mark.parametrize("data, reason", [
    (b"", "not a certificate"),
    (b"hello world", "not a certificate"),
    (b"\x30\x82\xff\xff\x01", "ends in the middle"),
    (b"-----BEGIN CERTIFICATE-----\n!!!!\n-----END CERTIFICATE-----\n", "damaged"),
    (b"-----BEGIN PRIVATE KEY-----\nAAAA\n-----END PRIVATE KEY-----\n", "does not contain a certificate"),
])
def test_bad_files_give_clear_errors(data, reason):
    with pytest.raises(ValueError, match=reason):
        load_certificate(data)


def test_rsa_and_unsupported_curves_are_refused(issue_certificate):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec, rsa

    rsa_cert = issue_certificate(rsa.generate_private_key(public_exponent=65537, key_size=2048))
    with pytest.raises(ValueError, match="RSA"):
        load_certificate(rsa_cert.public_bytes(serialization.Encoding.DER))
    unsupported_cert = issue_certificate(ec.generate_private_key(ec.SECP384R1()))
    with pytest.raises(ValueError, match="does not support"):
        load_certificate(unsupported_cert.public_bytes(serialization.Encoding.DER))
