import pytest


@pytest.mark.django_db
@pytest.mark.parametrize("weak_password", ["12345678", "password", "Password1", "password1!"])
def test_weak_passwords_rejected_on_owner_and_tenant_register(api_client, weak_password):
    for role in ("owner", "tenant"):
        response = api_client.post(
            "/api/v1/auth/register/",
            {
                "email": f"{role}_{weak_password.replace('!', 'x')}@example.com",
                "password": weak_password,
                "full_name": "Test User",
                "organization_name": "Test Home",
                "role": role,
            },
            format="json",
        )
        assert response.status_code == 400
        assert "password" in response.data


@pytest.mark.django_db
def test_strong_password_succeeds_on_register(api_client):
    response = api_client.post(
        "/api/v1/auth/register/",
        {
            "email": "stronguser@example.com",
            "password": "Strong@123",
            "full_name": "Strong User",
            "organization_name": "Strong Estates",
            "role": "owner",
        },
        format="json",
    )
    assert response.status_code == 201
    assert "tokens" in response.data


@pytest.mark.django_db
def test_login_failure_returns_generic_message(api_client):
    api_client.post(
        "/api/v1/auth/register/",
        {
            "email": "realuser@example.com",
            "password": "Strong@123",
            "full_name": "Real User",
            "organization_name": "Real Estates",
        },
        format="json",
    )

    nonexistent = api_client.post(
        "/api/v1/auth/login/",
        {"email": "missing@example.com", "password": "Wrong@123"},
        format="json",
    )
    wrong_password = api_client.post(
        "/api/v1/auth/login/",
        {"email": "realuser@example.com", "password": "Wrong@123"},
        format="json",
    )

    assert nonexistent.status_code == 401
    assert wrong_password.status_code == 401
    assert nonexistent.data["detail"] == "Invalid email or password."
    assert wrong_password.data["detail"] == "Invalid email or password."


@pytest.mark.django_db
def test_logout_blacklists_refresh_token(api_client):
    reg = api_client.post(
        "/api/v1/auth/register/",
        {
            "email": "logoutuser@example.com",
            "password": "Strong@123",
            "full_name": "Logout User",
            "organization_name": "Logout Estates",
        },
        format="json",
    )
    assert reg.status_code == 201
    access_token = reg.data["tokens"]["access"]
    refresh_token = reg.data["tokens"]["refresh"]

    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {access_token}")
    logout_res = api_client.post(
        "/api/v1/auth/logout/",
        {"refresh": refresh_token},
        format="json",
    )
    assert logout_res.status_code == 204

    reuse_res = api_client.post(
        "/api/v1/auth/refresh/",
        {"refresh": refresh_token},
        format="json",
    )
    assert reuse_res.status_code == 401
