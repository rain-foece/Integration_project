from datetime import datetime, timedelta, timezone

import pytest

from asn1crypto import cms, tsp, x509 as asn1_x509
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

from server.config import settings
from server.integrity.tsa import request_timestamp


def timestamp_response(data: bytes, non_ca_intermediate: bool = False) -> tuple[bytes, bytes]:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    root_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Test TSA")])
    root_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Test TSA CA")])
    now = datetime.now(timezone.utc)
    root = (
        x509.CertificateBuilder().subject_name(root_name).issuer_name(root_name)
        .public_key(root_key.public_key()).serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=1)).not_valid_after(now + timedelta(days=1))
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .add_extension(x509.KeyUsage(False, False, False, False, False, True, True, False, False), critical=True)
        .sign(root_key, hashes.SHA256())
    )
    issuer_key = root_key
    issuer_name = root_name
    extra_certificates = []
    if non_ca_intermediate:
        issuer_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        issuer_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Non-CA Intermediate")])
        intermediate = (
            x509.CertificateBuilder().subject_name(issuer_name).issuer_name(root_name)
            .public_key(issuer_key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(days=1)).not_valid_after(now + timedelta(days=1))
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .sign(root_key, hashes.SHA256())
        )
        extra_certificates.append(asn1_x509.Certificate.load(intermediate.public_bytes(serialization.Encoding.DER)))
    cert = (
        x509.CertificateBuilder().subject_name(name).issuer_name(issuer_name)
        .public_key(key.public_key()).serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=1)).not_valid_after(now + timedelta(days=1))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(x509.KeyUsage(True, True, False, False, False, False, False, False, False), critical=True)
        .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.TIME_STAMPING]), critical=False)
        .sign(issuer_key, hashes.SHA256())
    )
    cert_der = cert.public_bytes(serialization.Encoding.DER)
    message_imprint = tsp.MessageImprint({"hash_algorithm": {"algorithm": "sha256"}, "hashed_message": hashes.Hash(hashes.SHA256()).finalize()})
    message_imprint["hashed_message"] = __import__("hashlib").sha256(data).digest()
    info = tsp.TSTInfo({
        "version": "v1", "policy": "1.2.3.4", "message_imprint": message_imprint,
        "serial_number": 12345, "gen_time": now, "ordering": False,
        "nonce": None, "tsa": {"directory_name": cms.Name.build({"common_name": "Test TSA"})},
        "extensions": None,
    })
    signed_attrs = cms.CMSAttributes([
        cms.CMSAttribute({"type": "content_type", "values": [tsp.ContentType("1.2.840.113549.1.9.16.1.4")]}),
        cms.CMSAttribute({"type": "message_digest", "values": [__import__("hashlib").sha256(info.dump()).digest()]}),
    ])
    signature = key.sign(signed_attrs.untag().dump(), __import__("cryptography").hazmat.primitives.asymmetric.padding.PKCS1v15(), hashes.SHA256())
    parsed_cert = asn1_x509.Certificate.load(cert_der)
    signed_data = cms.SignedData({
        "version": "v3", "digest_algorithms": [{"algorithm": "sha256", "parameters": None}],
        "encap_content_info": {"content_type": "1.2.840.113549.1.9.16.1.4", "content": info},
        "certificates": [parsed_cert, *extra_certificates], "crls": None,
        "signer_infos": [{
            "version": "v1", "sid": {"issuer_and_serial_number": {"issuer": parsed_cert.issuer, "serial_number": cert.serial_number}},
            "digest_algorithm": {"algorithm": "sha256", "parameters": None},
            "signed_attrs": signed_attrs, "signature_algorithm": {"algorithm": "sha256_rsa", "parameters": None},
            "signature": signature, "unsigned_attrs": None,
        }],
    })
    response = tsp.TimeStampResp({"status": {"status": 0, "status_string": None, "fail_info": None}, "time_stamp_token": {"content_type": "signed_data", "content": signed_data}})
    return response.dump(), root.public_bytes(serialization.Encoding.PEM)


def test_verified_tsa_token_and_local_fallback(client, monkeypatch, tmp_path):
    data = b"evidence bytes"
    token, ca = timestamp_response(data)
    ca_path = tmp_path / "tsa-ca.pem"
    ca_path.write_bytes(ca)
    monkeypatch.setattr(settings, "TSA_CA_CERT", str(ca_path))

    class Response:
        content = token
        def raise_for_status(self):
            pass

    monkeypatch.setattr("httpx.post", lambda *args, **kwargs: Response())
    result = request_timestamp(data, "https://tsa.test", timeout=1)
    assert result.status == "tsa"
    assert result.token_hex
    assert result.serial_number == "12345"
    assert result.issued_at
    assert result.verified

    bad = request_timestamp(data, "not-a-url", timeout=0.01)
    assert bad.status == "local"
    assert bad.token_hex is None
    assert bad.error


def test_offline_tsa_verifier_rejects_non_ca_intermediate():
    from verifier.tsa import verify_timestamp_token
    data = b"evidence bytes"
    token, ca = timestamp_response(data, non_ca_intermediate=True)
    with pytest.raises(ValueError, match="不受信任"):
        verify_timestamp_token(token, data, ca)


def test_offline_tsa_verifier_rejects_token_tampering():
    from verifier.tsa import verify_timestamp_token
    data = b"evidence bytes"
    token, ca = timestamp_response(data)
    assert verify_timestamp_token(token, data, ca)[0] == "12345"
    tampered = token[:-1] + bytes([token[-1] ^ 1])
    try:
        verify_timestamp_token(tampered, data, ca)
    except Exception:
        pass
    else:
        raise AssertionError("tampered timestamp token was accepted")
