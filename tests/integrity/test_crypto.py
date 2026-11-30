import json

import pytest

from server.integrity.canonical import canonical_json, sha256_hex
from server.integrity.crypto import (
    generate_sm2_keypair,
    sm2_sign,
    sm2_verify,
)


def test_canonical_json_is_order_independent_and_utf8():
    left = canonical_json({"z": "中文", "a": {"y": 2, "x": 1}})
    right = canonical_json({"a": {"x": 1, "y": 2}, "z": "中文"})
    assert left == right == '{"a":{"x":1,"y":2},"z":"中文"}'.encode()
    assert json.loads(left)["z"] == "中文"


def test_sha256_known_vector():
    assert sha256_hex(b"abc") == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"


def test_sm2_sign_and_verify_round_trip():
    private_key, public_key = generate_sm2_keypair()
    assert private_key != public_key
    data = b"trusted evidence"
    signature = sm2_sign(private_key, data)
    assert len(signature) == 128
    assert sm2_verify(public_key, data, signature)
    assert not sm2_verify(public_key, data + b"!", signature)


def test_sm2_preserves_public_coordinate_prefix():
    private_key = """-----BEGIN INTEGRITY SM2 PRIVATE KEY-----
MUQ2Qjg4ODI3RDFEQURFOTFBRkI1MjFENDBDRTE5MzhCNzhDNzc5MTEwN0FFRTEzQTY1QTBGMzA1NzkwMjIyMQ==
-----END INTEGRITY SM2 PRIVATE KEY-----"""
    public_key = """-----BEGIN INTEGRITY SM2 PUBLIC KEY-----
MDQ0MEFFMDczNzIyMjBBMUMzRDdEMDI2QzlFMjg5OTRDODM0NEZBOUU5NTczRTdGMDFGNzc4Q0Q3NTg4QjExMjE0RjlEMjdFRDg1ODU3QjNDNjU5QTc1NDBBMkEwRkY5MzJGRkZBOEI3OTJBRkYzNjQyNjZEMTZFRjg1NjAzNjcxQw==
-----END INTEGRITY SM2 PUBLIC KEY-----"""
    signature = sm2_sign(private_key, b"prefix")
    assert len(signature) == 128
    assert sm2_verify(public_key, b"prefix", signature)


def test_sm2_rejects_malformed_signature():
    _, public_key = generate_sm2_keypair()
    assert not sm2_verify(public_key, b"data", "not-a-signature")
    with pytest.raises(ValueError):
        sm2_sign("invalid", b"data")
