from dataclasses import dataclass
from typing import Sequence

from server.integrity.canonical import sha256_hex


@dataclass(frozen=True)
class MerkleProof:
    index: int
    siblings: tuple[str, ...]


def _node(left: bytes, right: bytes) -> bytes:
    return sha256_hex(b"\x01" + left + right).encode("ascii")


def _levels(leaves: Sequence[bytes]) -> list[list[bytes]]:
    level = [sha256_hex(b"\x00" + leaf).encode("ascii") for leaf in leaves]
    levels = [level]
    while len(level) > 1:
        if len(level) % 2:
            level = level + [level[-1]]
        level = [_node(level[i], level[i + 1]) for i in range(0, len(level), 2)]
        levels.append(level)
    return levels


def merkle_root(leaves: Sequence[bytes]) -> str:
    if not leaves:
        return sha256_hex(b"")
    return _levels(leaves)[-1][0].decode("ascii")


def merkle_proof(leaves: Sequence[bytes], index: int) -> MerkleProof:
    if not 0 <= index < len(leaves):
        raise IndexError("Merkle leaf index out of range")
    levels = _levels(leaves)
    original_index = index
    siblings = []
    for level in levels[:-1]:
        sibling_index = index ^ 1
        siblings.append(level[min(sibling_index, len(level) - 1)].decode("ascii"))
        index //= 2
    return MerkleProof(index=original_index, siblings=tuple(siblings))


def verify_merkle_proof(leaf: bytes, proof: MerkleProof, root: str) -> bool:
    value = sha256_hex(b"\x00" + leaf).encode("ascii")
    index = proof.index
    for sibling in proof.siblings:
        try:
            raw_sibling = bytes.fromhex(sibling)
            sibling_bytes = sibling.encode("ascii")
        except (ValueError, TypeError):
            return False
        if len(raw_sibling) != 32 or sibling.lower() != raw_sibling.hex():
            return False
        if index % 2:
            value = _node(sibling_bytes, value)
        else:
            value = _node(value, sibling_bytes)
        index //= 2
    return value.decode("ascii") == root
