import pytest


async def test_viewer_cannot_create_case(client, viewer_headers):
    response = await client.post("/api/v1/cases", headers=viewer_headers, json={"case_number": "V-1", "name": "禁止"})
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


async def test_analyst_cannot_delete_case(client, analyst_headers):
    created = await client.post("/api/v1/cases", headers=analyst_headers, json={"case_number": "A-1", "name": "测试"})
    assert created.status_code == 201
    response = await client.delete(f"/api/v1/cases/{created.json()['id']}", headers=analyst_headers)
    assert response.status_code == 403


async def test_admin_can_delete_case(client, admin_headers):
    created = await client.post("/api/v1/cases", headers=admin_headers, json={"case_number": "D-1", "name": "测试"})
    assert created.status_code == 201
    response = await client.delete(f"/api/v1/cases/{created.json()['id']}", headers=admin_headers)
    assert response.status_code == 200


async def test_public_registration_cannot_grant_analyst_role(client):
    response = await client.post("/api/v1/auth/register", json={"username": "attacker", "password": "password123"})
    assert response.status_code == 401


async def test_unknown_role_is_denied(client):
    from tests.conftest import auth_headers
    response = await client.get("/api/v1/cases", headers=auth_headers("superuser"))
    assert response.status_code == 403


@pytest.mark.parametrize("method,path", [
    ("get", "/api/v1/cases"),
    ("get", "/api/v1/evidences"),
    ("get", "/api/v1/tasks"),
    ("get", "/api/v1/reports"),
    ("get", "/api/v1/tools"),
])
async def test_read_endpoints_allow_viewer(client, viewer_headers, method, path):
    response = await getattr(client, method)(path, headers=viewer_headers)
    assert response.status_code == 200
