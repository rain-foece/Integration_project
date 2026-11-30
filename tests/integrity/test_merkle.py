import time

import pytest

from server.integrity.canonical import sha256_hex
from server.integrity.merkle import merkle_proof, merkle_root, verify_merkle_proof


def test_merkle_root_changes_when_any_leaf_changes():
    leaves = [f"leaf-{i}".encode() for i in range(1000)]
    root = merkle_root(leaves)
    for index in (0, 127, 999):
        changed = leaves.copy()
        changed[index] += b"!"
        assert merkle_root(changed) != root


def test_merkle_proof_is_fast_and_binds_index():
    leaves = [f"leaf-{i}".encode() for i in range(1000)]
    proof = merkle_proof(leaves, 731)
    start = time.perf_counter()
    assert verify_merkle_proof(leaves[731], proof, merkle_root(leaves))
    assert time.perf_counter() - start < 0.005
    wrong = type(proof)(index=730, siblings=proof.siblings)
    assert not verify_merkle_proof(leaves[731], wrong, merkle_root(leaves))


def test_empty_and_single_leaf_behavior():
    assert merkle_root([]) == sha256_hex(b"")
    assert merkle_root([b"one"]) == sha256_hex(b"\x00one")
    proof = merkle_proof([b"one"], 0)
    assert verify_merkle_proof(b"one", proof, merkle_root([b"one"]))
    with pytest.raises(IndexError):
        merkle_proof([b"one"], 1)
