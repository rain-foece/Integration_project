from html import escape


def _body(title: str, context: dict) -> str:
    values = {key: escape(str(context.get(key, "-"))) for key in (
        "case_number", "case_name", "merkle_root", "chain_tip", "signature",
        "timestamp_status", "timestamp_serial", "timestamp_time", "sealed_at",
        "sealed_by", "verification_method",
    )}
    values["verification_method"] = escape(str(context.get(
        "verification_method", "SM2/SM3 签名、SHA-256 审计链、Merkle 包含证明、RFC 3161 时间戳（local 表示未获得可信 TSA）",
    )))
    timestamp_note = (
        "本地降级时间，不代表可信 TSA 时间戳。" if values["timestamp_status"] == "local"
        else "可信 TSA 时间戳已通过证书链、签名、摘要和有效期验证。"
    )
    return f"""<h1>{escape(title)}</h1><p class="notice">本案件已封存，证据、任务和报告内容只读；任何修改均应重新取证并生成新的封存包。</p>
<table><tr><th>案件编号</th><td>{values['case_number']}</td></tr><tr><th>案件名称</th><td>{values['case_name']}</td></tr>
<tr><th>Merkle 根</th><td>{values['merkle_root']}</td></tr><tr><th>审计链末端</th><td>{values['chain_tip']}</td></tr>
<tr><th>SM2 签名</th><td>{values['signature']}</td></tr><tr><th>封存时间</th><td>{values['sealed_at']}</td></tr>
<tr><th>封存人</th><td>{values['sealed_by']}</td></tr><tr><th>时间戳状态</th><td>{values['timestamp_status']}</td></tr>
<tr><th>时间戳序列号</th><td>{values['timestamp_serial']}</td></tr><tr><th>时间戳时间</th><td>{values['timestamp_time']}</td></tr>
<tr><th>验证方法</th><td>{values['verification_method']}</td></tr></table>
<p>{timestamp_note}</p><p>验证时应使用独立离线验证器核验封存包，并妥善保管签名公钥与原始封存包。</p>"""


def _render(title: str, context: dict) -> str:
    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="UTF-8"><title>{escape(title)}</title>
<style>body{{font-family:'Microsoft YaHei',serif;max-width:900px;margin:40px auto;color:#172033;line-height:1.8}}h1{{text-align:center}}table{{border-collapse:collapse;width:100%}}th,td{{border:1px solid #667085;padding:8px;text-align:left;word-break:break-all}}th{{width:180px;background:#eef2f6}}.notice{{border:2px solid #9f1239;padding:12px;font-weight:bold}}</style></head>
<body>{_body(title, context)}</body></html>"""


def render_examination_record(context: dict) -> str:
    return _render("电子数据取证检查记录", context)


def render_integrity_report(context: dict) -> str:
    return _render("证据完整性与封存验证报告", context)


def render_integrity_fragment(context: dict) -> str:
    return _body("证据完整性与封存验证报告", context)
