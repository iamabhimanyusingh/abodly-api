import pytest
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken


@pytest.mark.django_db
def test_missing_organization_header_returns_403(user_a):
    client = APIClient()
    token = str(RefreshToken.for_user(user_a).access_token)
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")

    response = client.get("/api/v1/properties/")
    assert response.status_code == 403


@pytest.mark.django_db
def test_cross_org_header_returns_403(user_a, org_b):
    client = APIClient()
    token = str(RefreshToken.for_user(user_a).access_token)
    client.credentials(
        HTTP_AUTHORIZATION=f"Bearer {token}",
        HTTP_X_ORGANIZATION_ID=str(org_b.id),
    )

    response = client.get("/api/v1/properties/")
    assert response.status_code == 403


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("endpoint", "fixture_name"),
    [
        ("/api/v1/properties/", "property_a"),
        ("/api/v1/units/", "unit_a"),
        ("/api/v1/tenants/", "tenant_a"),
        ("/api/v1/leases/", "lease_a"),
        ("/api/v1/maintenance-requests/", "maintenance_a"),
        ("/api/v1/invoices/", "invoice_a"),
    ],
)
def test_org_b_cannot_access_org_a_resources(auth_client_b, request, endpoint, fixture_name):
    obj = request.getfixturevalue(fixture_name)

    list_resp = auth_client_b.get(endpoint)
    assert list_resp.status_code == 200
    assert list_resp.data == []

    detail_url = f"{endpoint}{obj.id}/"
    assert auth_client_b.get(detail_url).status_code == 404
    assert auth_client_b.patch(detail_url, {}, format="json").status_code == 404
    assert auth_client_b.delete(detail_url).status_code == 404


@pytest.mark.django_db
def test_org_b_cannot_attach_unit_to_org_a_property(auth_client_b, property_a):
    response = auth_client_b.post(
        "/api/v1/units/",
        {
            "property": str(property_a.id),
            "unit_number": "B-999",
            "monthly_rent": "15000.00",
        },
        format="json",
    )
    assert response.status_code == 400
    assert "property" in response.data


@pytest.mark.django_db
def test_dashboard_summary_is_org_scoped(
    auth_client_a,
    auth_client_b,
    property_a,
    unit_a,
    tenant_a,
    lease_a,
    maintenance_a,
    invoice_a,
):
    resp_a = auth_client_a.get("/api/v1/dashboard/summary/")
    assert resp_a.status_code == 200
    assert resp_a.data["properties"] == 1
    assert resp_a.data["units"]["total"] == 1
    assert resp_a.data["tenants"] == 1
    assert resp_a.data["leases"]["active"] == 1
    assert resp_a.data["maintenance"]["open"] == 1
    assert resp_a.data["billing"]["unpaid_invoices_count"] == 1

    resp_b = auth_client_b.get("/api/v1/dashboard/summary/")
    assert resp_b.status_code == 200
    assert resp_b.data["properties"] == 0
    assert resp_b.data["units"]["total"] == 0
    assert resp_b.data["units"]["occupancy_rate"] == 0.0
    assert resp_b.data["tenants"] == 0
    assert resp_b.data["leases"]["active"] == 0
    assert resp_b.data["maintenance"]["open"] == 0
    assert resp_b.data["billing"]["unpaid_invoices_count"] == 0
