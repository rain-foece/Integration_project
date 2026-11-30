import base64
import secrets

from gmssl import sm2, sm3

P = int("FFFFFFFEFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF00000000FFFFFFFFFFFFFFFF", 16)
A = int("FFFFFFFEFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF00000000FFFFFFFFFFFFFFFC", 16)
B = int("28E9FA9E9D9F5E344D5A9E4BCF6509A7F39789F515AB8F92DDBCBD414D940E93", 16)
N = int("FFFFFFFEFFFFFFFFFFFFFFFFFFFFFFFF7203DF6B21C6052B53BBF40939D54123", 16)
G = (
    int("32C4AE2C1F1981195F9904466A39C9948FE30BBFF2660BE1715A4589334C74C7", 16),
    int("BC3736A2F4F6779C59BDCEE36B692153D0A9877CC62A474002DF32E52139F0A0", 16),
)


def sm3_hash(data: bytes) -> str:
    return sm3.sm3_hash(list(data))


def _add(p, q):
    if p is None:
        return q
    if q is None:
        return p
    if p[0] == q[0] and (p[1] + q[1]) % P == 0:
        return None
    if p == q:
        slope = (3 * p[0] ** 2 + A) * pow(2 * p[1], -1, P) % P
    else:
        slope = (q[1] - p[1]) * pow(q[0] - p[0], -1, P) % P
    x = (slope ** 2 - p[0] - q[0]) % P
    return x, (slope * (p[0] - x) - p[1]) % P


def _public_point(private_hex: str):
    result = None
    addend = G
    scalar = int(private_hex, 16)
    while scalar:
        if scalar & 1:
            result = _add(result, addend)
        addend = _add(addend, addend)
        scalar >>= 1
    return f"04{result[0]:064X}{result[1]:064X}"


def _encode(label: str, value: str) -> str:
    payload = base64.b64encode(value.encode("ascii")).decode("ascii")
    return f"-----BEGIN {label}-----\n{payload}\n-----END {label}-----"


def _decode(expected: str, pem: str) -> str:
    begin = f"-----BEGIN {expected}-----"
    end = f"-----END {expected}-----"
    if not pem.startswith(begin) or not pem.rstrip().endswith(end):
        raise ValueError("SM2 key 格式无效")
    try:
        return base64.b64decode(pem[len(begin):pem.rindex(end)].strip(), validate=True).decode("ascii")
    except (ValueError, UnicodeError) as exc:
        raise ValueError("SM2 key 编码无效") from exc


def generate_sm2_keypair() -> tuple[str, str]:
    private_hex = f"{secrets.randbelow(N - 1) + 1:064X}"
    public_hex = _public_point(private_hex)
    return (
        _encode("INTEGRITY SM2 PRIVATE KEY", private_hex),
        _encode("INTEGRITY SM2 PUBLIC KEY", public_hex),
    )


def public_key_for_private(private_key_pem: str) -> str:
    private_hex = _decode("INTEGRITY SM2 PRIVATE KEY", private_key_pem)
    if len(private_hex) != 64 or not 0 < int(private_hex, 16) < N:
        raise ValueError("SM2 私钥无效")
    return _encode("INTEGRITY SM2 PUBLIC KEY", _public_point(private_hex))


def sm2_sign(private_key_pem: str, data: bytes) -> str:
    private_hex = _decode("INTEGRITY SM2 PRIVATE KEY", private_key_pem)
    if len(private_hex) != 64 or not 0 < int(private_hex, 16) < N:
        raise ValueError("SM2 私钥无效")
    public_hex = _public_point(private_hex)
    signer = sm2.CryptSM2(private_key=private_hex, public_key=public_hex)
    # gmssl's lstrip("04") can remove leading coordinate digits; restore the fixed-width point.
    signer.public_key = public_hex[2:]
    signature = signer.sign_with_sm3(data, secrets.token_hex(32))
    if signature is None:
        raise ValueError("SM2 签名失败")
    return signature.upper()


def sm2_verify(public_key_pem: str, data: bytes, signature_hex: str) -> bool:
    try:
        public_hex = _decode("INTEGRITY SM2 PUBLIC KEY", public_key_pem)
        if len(public_hex) != 130 or not public_hex.startswith("04"):
            return False
        if len(signature_hex) != 128:
            return False
        int(public_hex[2:66], 16)
        int(public_hex[66:], 16)
        int(signature_hex[:64], 16)
        int(signature_hex[64:], 16)
        verifier = sm2.CryptSM2(private_key=None, public_key=public_hex)
        verifier.public_key = public_hex[2:]
        return verifier.verify_with_sm3(signature_hex, data) is True
    except (ValueError, TypeError):
        return False
