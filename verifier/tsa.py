import hashlib

from asn1crypto import cms, tsp as asn1_tsp
from cryptography import x509
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa
from cryptography.x509.oid import ExtendedKeyUsageOID


def _is_ca(certificate):
    try:
        constraints = certificate.extensions.get_extension_for_class(x509.BasicConstraints).value
        usage = certificate.extensions.get_extension_for_class(x509.KeyUsage).value
        return constraints.ca and usage.key_cert_sign
    except x509.ExtensionNotFound:
        return False


def _valid_at(certificate, when):
    return certificate.not_valid_before_utc <= when <= certificate.not_valid_after_utc


def _timestamp_leaf(certificate, when):
    if not _valid_at(certificate, when):
        return False
    try:
        eku = certificate.extensions.get_extension_for_class(x509.ExtendedKeyUsage).value
        usage = certificate.extensions.get_extension_for_class(x509.KeyUsage).value
        return ExtendedKeyUsageOID.TIME_STAMPING in eku and usage.digital_signature
    except x509.ExtensionNotFound:
        return False


def _trusted_chain(leaf, certificates, roots, when):
    if not _timestamp_leaf(leaf, when):
        return False
    trusted = {root.fingerprint(hashes.SHA256()): root for root in roots if _is_ca(root) and _valid_at(root, when)}
    pending = [(leaf, 0)]
    seen = set()
    while pending:
        certificate, depth = pending.pop()
        fingerprint = certificate.fingerprint(hashes.SHA256())
        if fingerprint in trusted:
            return True
        if fingerprint in seen or depth > 8 or not _valid_at(certificate, when):
            continue
        seen.add(fingerprint)
        if certificate != leaf and not _is_ca(certificate):
            continue
        for issuer in list(trusted.values()) + certificates:
            try:
                certificate.verify_directly_issued_by(issuer)
            except (InvalidSignature, ValueError, TypeError):
                continue
            pending.append((issuer, depth + 1))
    return False


def verify_timestamp_token(token: bytes, data: bytes, root_pem: bytes) -> tuple[str, str]:
    response = asn1_tsp.TimeStampResp.load(token)
    if response["status"]["status"].native != "granted" or response["time_stamp_token"].native is None:
        raise ValueError("TSA 未授予时间戳")
    content = response["time_stamp_token"]
    if content["content_type"].native != "signed_data":
        raise ValueError("时间戳不是 CMS SignedData")
    signed_data = content["content"]
    info = signed_data["encap_content_info"]["content"].parsed
    imprint = info["message_imprint"]
    if imprint["hash_algorithm"]["algorithm"].native != "sha256":
        raise ValueError("时间戳摘要算法不是 SHA-256")
    if imprint["hashed_message"].native != hashlib.sha256(data).digest():
        raise ValueError("时间戳与数据不匹配")
    signer = signed_data["signer_infos"][0]
    attributes = {attribute["type"].native: attribute["values"] for attribute in signer["signed_attrs"]}
    if "content_type" not in attributes or "message_digest" not in attributes:
        raise ValueError("时间戳缺少签名属性")
    if attributes["message_digest"][0].native != hashlib.sha256(signed_data["encap_content_info"]["content"].contents).digest():
        raise ValueError("时间戳内容摘要不匹配")
    certificates = [x509.load_der_x509_certificate(choice.chosen.dump()) for choice in signed_data["certificates"] if choice.name == "certificate"]
    sid = signer["sid"].chosen
    leaf = next((cert for cert in certificates if cert.issuer.public_bytes() == sid["issuer"].dump() and cert.serial_number == sid["serial_number"].native), None)
    if leaf is None:
        raise ValueError("找不到时间戳签名证书")
    signature = signer["signature"].native
    signed_bytes = signer["signed_attrs"].untag().dump()
    digest = {"sha256": hashes.SHA256, "sha384": hashes.SHA384, "sha512": hashes.SHA512}.get(signer["digest_algorithm"]["algorithm"].native)
    if digest is None:
        raise ValueError("不支持的时间戳签名摘要")
    key = leaf.public_key()
    if isinstance(key, rsa.RSAPublicKey):
        key.verify(signature, signed_bytes, padding.PKCS1v15(), digest())
    elif isinstance(key, ec.EllipticCurvePublicKey):
        key.verify(signature, signed_bytes, ec.ECDSA(digest()))
    else:
        raise ValueError("不支持的时间戳签名密钥")
    roots = x509.load_pem_x509_certificates(root_pem)
    when = info["gen_time"].native
    if not _trusted_chain(leaf, certificates, roots, when):
        raise ValueError("时间戳证书链不受信任")
    return str(info["serial_number"].native), when.isoformat()
