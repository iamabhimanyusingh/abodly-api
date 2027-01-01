import pytest


@pytest.mark.django_db
def test_register_and_me_profile_update(api_client):
    reg = api_client.post(
        "/api/v1/auth/register/",
        {
            "email": "newowner@example.com",
            "password": "StrongPassword123",
            "full_name": "Priya Patel",
            "phone": "9876500000",
            "organization_name": "Priya Estates",
        },
        format="json",
    )
    assert reg.status_code == 201
    token = reg.data["tokens"]["access"]
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")

    me = api_client.get("/api/v1/auth/me/")
    assert me.status_code == 200
    assert me.data["email"] == "newowner@example.com"
    assert len(me.data["memberships"]) == 1

    updated = api_client.patch(
        "/api/v1/auth/me/",
        {"full_name": "Priya K Patel", "phone": "9999911111"},
        format="json",
    )
    assert updated.status_code == 200
    assert updated.data["full_name"] == "Priya K Patel"


@pytest.mark.django_db
def test_organization_settings_update(auth_client_a):
    get_resp = auth_client_a.get("/api/v1/auth/organization/")
    assert get_resp.status_code == 200

    patch_resp = auth_client_a.patch(
        "/api/v1/auth/organization/",
        {"name": "Alpha Updated", "currency": "USD"},
        format="json",
    )
    assert patch_resp.status_code == 200
    assert patch_resp.data["name"] == "Alpha Updated"
    assert patch_resp.data["currency"] == "USD"


@pytest.mark.django_db
def test_staff_invite_create_accept_and_revoke(auth_client_a, api_client):
    # Create invite to accept
    inv = auth_client_a.post(
        "/api/v1/auth/invites/",
        {"email": "manager@example.com", "role": "admin"},
        format="json",
    )
    assert inv.status_code == 201
    token = inv.data["token"]

    # Public preview
    preview = api_client.get(f"/api/v1/auth/invites/accept/?token={token}")
    assert preview.status_code == 200
    assert preview.data["email"] == "manager@example.com"

    # Accept invite
    accepted = api_client.post(
        "/api/v1/auth/invites/accept/",
        {
            "token": token,
            "full_name": "New Manager",
            "password": "StrongPassword123",
        },
        format="json",
    )
    assert accepted.status_code == 200
    assert accepted.data["tokens"]["access"]

    # Cannot accept twice
    again = api_client.post(
        "/api/v1/auth/invites/accept/",
        {"token": token, "full_name": "X", "password": "StrongPassword123"},
        format="json",
    )
    assert again.status_code == 400

    # Create and revoke another invite
    inv2 = auth_client_a.post(
        "/api/v1/auth/invites/",
        {"email": "revoked@example.com", "role": "staff"},
        format="json",
    )
    assert inv2.status_code == 201
    rev = auth_client_a.post(f"/api/v1/auth/invites/{inv2.data['id']}/revoke/")
    assert rev.status_code == 200
    assert rev.data["status"] == "revoked"


@pytest.mark.django_db
def test_forgot_and_reset_password_flow(api_client, user_a, settings):
    settings.DEBUG = True
    forgot = api_client.post(
        "/api/v1/auth/forgot-password/",
        {"email": user_a.email},
        format="json",
    )
    assert forgot.status_code == 200
    dev_token = forgot.data["dev_token"]

    reset = api_client.post(
        "/api/v1/auth/reset-password/",
        {"token": dev_token, "password": "BrandNewPassword99"},
        format="json",
    )
    assert reset.status_code == 200

    user_a.refresh_from_db()
    assert user_a.check_password("BrandNewPassword99")

    # Token cannot be reused
    reused = api_client.post(
        "/api/v1/auth/reset-password/",
        {"token": dev_token, "password": "AnotherPassword99"},
        format="json",
    )
    assert reused.status_code == 400
