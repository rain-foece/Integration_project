from pathlib import Path


def test_frontend_evidence_chain_contract():
    html = (Path(__file__).resolve().parents[2] / "web" / "index.html").read_text(encoding="utf-8")
    for value in [
        'data-page="integrity"', 'id="page-integrity"', "证据链",
        "封存案件", "下载封存包", "/integrity", "/seal", "/package",
        "timestamp_status", "merkle_root", "chain_valid",
    ]:
        assert value in html
