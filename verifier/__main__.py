import argparse
import json
import sys
from pathlib import Path

from verifier.core import verify_package


def main(argv=None):
    parser = argparse.ArgumentParser(description="离线验证电子数据取证封存包")
    parser.add_argument("package", help="封存包 ZIP 路径")
    parser.add_argument("--json", action="store_true", help="输出 JSON 报告")
    parser.add_argument("--public-key", type=Path, help="独立保管的可信 SM2 公钥文件")
    args = parser.parse_args(argv)
    public_key = args.public_key.read_text(encoding="utf-8") if args.public_key else None
    report = verify_package(args.package, public_key_pem=public_key)
    if args.json:
        print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(f"验证状态: {report.status}")
        print(f"案件 ID: {report.case_id}")
        print(f"审计记录: {report.records_checked}, 证据文件: {report.evidence_checked}")
        print(f"时间戳状态: {report.timestamp_status}")
        print(f"信任来源: {'外部固定公钥' if report.trusted_key else '封存包自带公钥（仅验证自洽性）'}")
        for error in report.errors:
            print(f"错误: {error}")
    return 0 if report.valid else 1


if __name__ == "__main__":
    sys.exit(main())
