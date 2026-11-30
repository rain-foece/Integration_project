from server.integrity.canonical import canonical_json
from server.integrity.crypto import sm2_verify


async def test_case_seal_signature_and_read_only_guards(client, analyst_headers, admin_headers, tmp_path):
    created = await client.post("/api/v1/cases", headers=analyst_headers, json={"case_number": "SEAL-1", "name": "封存案件"})
    assert created.status_code == 201
    case_id = created.json()["id"]
    sealed = await client.post(f"/api/v1/cases/{case_id}/seal", headers=analyst_headers)
    assert sealed.status_code == 200, sealed.text
    integrity = sealed.json()
    assert len(integrity["merkle_root"]) == 64
    assert len(integrity["signature"]) == 128
    payload = canonical_json({
        "case_id": case_id,
        "merkle_root": integrity["merkle_root"],
        "chain_tip": integrity["chain_tip"],
        "sealed_at": integrity["sealed_at"],
    })
    assert sm2_verify(integrity["public_key"], payload, integrity["signature"])

    incoming = tmp_path / "storage" / "incoming"
    incoming.mkdir(parents=True, exist_ok=True)
    evidence_file = incoming / "sample.raw"
    evidence_file.write_bytes(b"evidence")
    responses = [
        await client.patch(f"/api/v1/cases/{case_id}", headers=analyst_headers, json={"name": "changed"}),
        await client.post("/api/v1/evidences", headers=analyst_headers, json={"case_id": case_id, "name": "sample", "file_path": str(evidence_file)}),
        await client.post("/api/v1/tasks", headers=analyst_headers, json={"case_id": case_id, "tool_name": "exiftool"}),
        await client.post("/api/v1/reports", headers=analyst_headers, json={"case_id": case_id, "title": "报告"}),
        await client.delete(f"/api/v1/cases/{case_id}", headers=admin_headers),
    ]
    assert [response.status_code for response in responses] == [409] * 5
    status = await client.get(f"/api/v1/cases/{case_id}/integrity", headers=analyst_headers)
    assert status.status_code == 200
    assert status.json()["sealed"] is True
    assert status.json()["chain_valid"] is True


async def test_cannot_seal_nonexistent_case(client, analyst_headers):
    response = await client.post("/api/v1/cases/999/seal", headers=analyst_headers)
    assert response.status_code == 404
