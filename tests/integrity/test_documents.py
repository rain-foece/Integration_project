import pytest

from server.integrity.templates import render_examination_record, render_integrity_report


@pytest.mark.parametrize("renderer", [render_examination_record, render_integrity_report])
def test_legal_templates_include_required_integrity_fields(renderer):
    html = renderer({
        "case_number": "CASE-2026-001", "case_name": "测试案件",
        "merkle_root": "a" * 64, "chain_tip": "b" * 64, "signature": "c" * 128,
        "timestamp_status": "local", "sealed_at": "2026-11-30T00:00:00+00:00",
        "verification_method": "SM2/SM3 + SHA-256 + Merkle",
    })
    for value in ["CASE-2026-001", "a" * 64, "b" * 64, "c" * 128, "local", "SM2/SM3", "只读"]:
        assert value in html


@pytest.mark.parametrize("renderer", [render_examination_record, render_integrity_report])
def test_legal_templates_escape_untrusted_context(renderer):
    html = renderer({"case_number": '<script>alert("x")</script>', "case_name": "<img src=x onerror=1>"})
    assert "<script>" not in html
    assert "<img" not in html
    assert "&lt;script&gt;" in html
