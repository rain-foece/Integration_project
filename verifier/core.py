import base64
import binascii
import hashlib
import json
import stat
import zipfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

from gmssl import sm2

MAX_MEMBERS = 10000
MAX_TOTAL_BYTES = 512 * 1024 * 1024
MANDATORY = {"manifest.json", "audit.json", "merkle.json", "seal.json", "public_key.pem", "signature.txt"}


def canonical_json(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")


def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


def _decode_key(pem, label):
    begin = f"-----BEGIN {label}-----"
    end = f"-----END {label}-----"
    if not isinstance(pem, str) or not pem.startswith(begin) or not pem.rstrip().endswith(end):
        raise ValueError("SM2 公钥格式无效")
    try:
        return base64.b64decode(pem[len(begin):pem.rindex(end)].strip(), validate=True).decode("ascii")
    except (ValueError, UnicodeError, binascii.Error) as exc:
        raise ValueError("SM2 公钥编码无效") from exc


def sm2_verify(public_key_pem, data, signature_hex):
    try:
        public_hex = _decode_key(public_key_pem, "INTEGRITY SM2 PUBLIC KEY")
        if len(public_hex) != 130 or not public_hex.startswith("04") or len(signature_hex) != 128:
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


def _seal_payload(seal):
    when = datetime.fromisoformat(seal["sealed_at"])
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return canonical_json({
        "case_id": seal["case_id"], "merkle_root": seal["merkle_root"],
        "chain_tip": seal["chain_tip"], "sealed_at": when.astimezone(timezone.utc).isoformat(),
    })


def _record_payload(record):
    return {
        "seq": record["seq"], "case_id": record["case_id"], "action": record["action"],
        "detail": record["detail"], "operator": record["operator"], "ip_address": record["ip_address"],
        "created_at": record["created_at"], "prev_hash": record["prev_hash"],
    }


def merkle_root(leaves):
    if not leaves:
        return sha256_hex(b"")
    level = [sha256_hex(b"\x00" + leaf.encode("ascii")) for leaf in leaves]
    while len(level) > 1:
        if len(level) % 2:
            level.append(level[-1])
        level = [sha256_hex(b"\x01" + level[i].encode("ascii") + level[i + 1].encode("ascii")) for i in range(0, len(level), 2)]
    return level[0]


def verify_merkle_proof(leaf, index, siblings, root):
    value = sha256_hex(b"\x00" + leaf.encode("ascii"))
    for sibling in siblings:
        if len(sibling) != 64:
            return False
        bytes.fromhex(sibling)
        left, right = (sibling, value) if index % 2 else (value, sibling)
        value = sha256_hex(b"\x01" + left.encode("ascii") + right.encode("ascii"))
        index //= 2
    return index == 0 and value == root


@dataclass
class VerificationReport:
    status: str
    valid: bool
    errors: list[str] = field(default_factory=list)
    case_id: int | None = None
    records_checked: int = 0
    evidence_checked: int = 0
    timestamp_status: str | None = None
    trusted_key: bool = False

    def to_dict(self):
        return self.__dict__


def _safe_member(info):
    name = info.filename
    path = PurePosixPath(name)
    if not name or "\\" in name or name.startswith("/") or ":" in name or any(part in ("", ".", "..") for part in path.parts):
        raise ValueError(f"危险 ZIP 成员: {name}")
    if stat.S_ISLNK(info.external_attr >> 16):
        raise ValueError(f"ZIP 成员不能是符号链接: {name}")
    return name


def read_package(path):
    try:
        archive = zipfile.ZipFile(path)
    except (OSError, zipfile.BadZipFile) as exc:
        raise ValueError(f"无法读取封存包: {exc}") from exc
    with archive:
        infos = archive.infolist()
        if len(infos) > MAX_MEMBERS:
            raise ValueError("ZIP 成员数量超限")
        if sum(info.file_size for info in infos) > MAX_TOTAL_BYTES:
            raise ValueError("ZIP 解压大小超限")
        names = [_safe_member(info) for info in infos]
        if len(names) != len(set(names)):
            raise ValueError("ZIP 包含重复成员")
        if not MANDATORY <= set(names):
            raise ValueError("封存包缺少必要文件")
        files = {}
        for info in infos:
            if info.flag_bits & 1:
                raise ValueError("不支持加密 ZIP 成员")
            if info.file_size > MAX_TOTAL_BYTES:
                raise ValueError("ZIP 成员过大")
            files[info.filename] = archive.read(info)
        return files


def verify_package(path, public_key_pem=None):
    report = VerificationReport(status="broken", valid=False)
    try:
        files = read_package(path)
        manifest = json.loads(files["manifest.json"])
        signature = manifest.pop("package_signature")
        public_key = public_key_pem if public_key_pem is not None else files["public_key.pem"].decode("utf-8")
        if not sm2_verify(public_key, canonical_json(manifest), signature):
            raise ValueError("封存包清单签名无效")
        if manifest.get("format") != "integrity-evidence-package" or manifest.get("version") != 1:
            raise ValueError("不支持的封存包格式")
        listed = {}
        for item in manifest["files"]:
            name = item["name"]
            if name in listed or name == "manifest.json":
                raise ValueError("清单文件条目重复或无效")
            listed[name] = item
        if set(files) != set(listed) | {"manifest.json"}:
            raise ValueError("封存包存在未声明或缺失文件")
        seal = json.loads(files["seal.json"])
        report.case_id = seal["case_id"]
        report.timestamp_status = seal["timestamp_status"]
        report.trusted_key = public_key_pem is not None
        if seal["case_id"] != manifest["case_id"]:
            raise ValueError("清单案件与封存记录不一致")
        payload = _seal_payload(seal)
        if not sm2_verify(public_key, payload, seal["signature"]):
            raise ValueError("案件封存签名无效")
        if files["signature.txt"].decode("ascii").strip() != seal["signature"]:
            raise ValueError("签名文件与封存记录不一致")

        audit = json.loads(files["audit.json"])
        previous = None
        for expected, record in enumerate(audit, 1):
            if record["case_id"] != seal["case_id"]:
                raise ValueError(f"审计记录案件不匹配: seq={record['seq']}")
            if record["seq"] != expected + seal["audit_base_seq"] - 1:
                raise ValueError(f"审计记录序号不匹配: seq={record['seq']}")
            if previous is not None and record["prev_hash"] != previous:
                raise ValueError(f"审计链前序哈希不匹配: seq={record['seq']}")
            if record["record_hash"] != sha256_hex(canonical_json(_record_payload(record))):
                raise ValueError(f"审计记录哈希不匹配: seq={record['seq']}")
            previous = record["record_hash"]
            report.records_checked += 1
        if not audit or previous != seal["chain_tip"]:
            raise ValueError("审计链末端与封存记录不一致")
        leaves = [record["record_hash"] for record in audit]
        root = merkle_root(leaves)
        if root != seal["merkle_root"]:
            raise ValueError("Merkle 根与审计记录不一致")
        proof = json.loads(files["merkle.json"])
        if proof["root"] != root or not verify_merkle_proof(leaves[-1], proof["index"], proof["siblings"], root):
            raise ValueError("Merkle 包含证明无效")

        evidence = manifest["evidence"]
        for item in evidence:
            name = item["member"]
            if name not in files:
                raise ValueError(f"证据文件缺失: {name}")
            data = files[name]
            if len(data) != item["file_size"] or sha256_hex(data) != item["sha256_hash"]:
                raise ValueError(f"证据文件哈希不匹配: evidence_id={item['id']}")
            report.evidence_checked += 1

        for name, item in listed.items():
            data = files[name]
            if len(data) != item["size"] or sha256_hex(data) != item["sha256"]:
                raise ValueError(f"文件完整性校验失败: {name}")

        if seal["timestamp_status"] == "tsa":
            token = bytes.fromhex(files["timestamp.hex"].decode("ascii").strip())
            from verifier.tsa import verify_timestamp_token
            verify_timestamp_token(token, payload, files["timestamp_ca.pem"])
        elif seal["timestamp_status"] != "local" or "timestamp.hex" in files:
            raise ValueError("时间戳状态无效")
        report.valid = True
        report.status = "complete"
    except Exception as exc:
        report.errors.append(str(exc) or type(exc).__name__)
    return report
