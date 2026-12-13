import pytest

pytestmark = pytest.mark.anyio


async def test_users_routes_require_authentication(client):
    assert (await client.get("/users/me")).status_code == 401
    assert (await client.get("/users/1")).status_code == 401
    assert (await client.patch("/users/1", json={"name": "x"})).status_code == 401
    assert (await client.delete("/users/1")).status_code == 401


async def test_list_all_users_is_not_exposed(client):
    assert (await client.get("/users")).status_code == 405


async def test_user_cannot_access_or_change_other_users(authenticated_client, user):
    response = await authenticated_client.post(
        "/users",
        json={
            "name": "Outro usuário",
            "email": "outro@example.com",
            "password": "SenhaTeste123",
        },
    )
    assert response.status_code == 201
    other_id = response.json()["id"]

    assert (await authenticated_client.get(f"/users/{other_id}")).status_code == 404
    assert (
        await authenticated_client.patch(f"/users/{other_id}", json={"name": "Invasor"})
    ).status_code == 404
    assert (await authenticated_client.delete(f"/users/{other_id}")).status_code == 404

    me = await authenticated_client.get("/users/me")
    assert me.status_code == 200
    assert me.json()["id"] == user["id"]


async def test_user_can_manage_own_account(authenticated_client, user):
    response = await authenticated_client.patch(
        f"/users/{user['id']}", json={"name": "Nome novo"}
    )
    assert response.status_code == 200
    assert response.json()["name"] == "Nome novo"

    response = await authenticated_client.delete(f"/users/{user['id']}")
    assert response.status_code == 204