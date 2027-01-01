from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.maintenance.models import VendorMagicLink


@pytest.mark.django_db
def test_vendor_assign_and_magic_link_portal(auth_client_a, api_client, maintenance_a):
    vendor_resp = auth_client_a.post(
        "/api/v1/vendors/",
        {
            "name": "Kaveri Plumbing",
            "company": "Kaveri Services",
            "specialty": "plumbing",
            "email": "kaveri@example.com",
            "phone": "9876543211",
        },
        format="json",
    )
    assert vendor_resp.status_code == 201
    vendor_id = vendor_resp.data["id"]

    assign = auth_client_a.post(
        f"/api/v1/maintenance-requests/{maintenance_a.id}/assign-vendor/",
        {"vendor_id": vendor_id},
        format="json",
    )
    assert assign.status_code == 200
    token = assign.data["token"]

    # Public vendor portal GET
    portal_get = api_client.get(f"/api/v1/vendor-portal/{token}/")
    assert portal_get.status_code == 200
    assert portal_get.data["vendor_name"] == "Kaveri Plumbing"

    # Public vendor portal PATCH
    portal_patch = api_client.patch(
        f"/api/v1/vendor-portal/{token}/",
        {"status": "resolved", "actual_cost": "1200.00"},
        format="json",
    )
    assert portal_patch.status_code == 200
    assert portal_patch.data["status"] == "resolved"

    # Expire the link and verify 410 Gone
    link = VendorMagicLink.objects.get(token=token)
    link.expires_at = timezone.now() - timedelta(minutes=1)
    link.save(update_fields=["expires_at"])

    expired = api_client.get(f"/api/v1/vendor-portal/{token}/")
    assert expired.status_code == 410


@pytest.mark.django_db
def test_rent_credit_request_and_approval_reduces_invoice(auth_client_a, invoice_a, tenant_a):
    credit_resp = auth_client_a.post(
        "/api/v1/rent-credits/",
        {
            "invoice": str(invoice_a.id),
            "tenant": str(tenant_a.id),
            "amount": "1500.00",
            "reason": "Paid plumber out of pocket",
        },
        format="json",
    )
    assert credit_resp.status_code == 201
    credit_id = credit_resp.data["id"]
    assert credit_resp.data["status"] == "pending"

    review = auth_client_a.post(
        f"/api/v1/rent-credits/{credit_id}/review/",
        {"decision": "approved", "review_notes": "Receipt verified"},
        format="json",
    )
    assert review.status_code == 200
    assert review.data["status"] == "approved"

    invoice_a.refresh_from_db()
    assert invoice_a.amount_due == Decimal("23500.00")
