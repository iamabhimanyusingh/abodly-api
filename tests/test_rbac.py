from datetime import date, timedelta
from decimal import Decimal

import pytest
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import OrganizationMember, User
from apps.billing.models import Invoice, Payment, RentCredit
from apps.leases.models import Lease, Tenant
from apps.maintenance.models import MaintenanceRequest, Vendor
from apps.properties.models import Unit


@pytest.fixture
def tenant_user(org_a):
    user = User.objects.create_user(
        email="tenant_one@example.com",
        full_name="Tenant One",
        password="password123",
    )
    OrganizationMember.objects.create(
        organization=org_a,
        user=user,
        role=OrganizationMember.Role.TENANT,
        is_active=True,
    )
    return user


@pytest.fixture
def tenant_client(tenant_user, org_a):
    client = APIClient()
    token = str(RefreshToken.for_user(tenant_user).access_token)
    client.credentials(
        HTTP_AUTHORIZATION=f"Bearer {token}",
        HTTP_X_ORGANIZATION_ID=str(org_a.id),
    )
    return client


@pytest.fixture
def tenant_records(org_a, property_a, unit_a, tenant_user):
    today = date.today()
    unit_b = Unit.objects.create(
        organization=org_a,
        property=property_a,
        unit_number="A-102",
        monthly_rent=Decimal("30000.00"),
        deposit_amount=Decimal("60000.00"),
    )
    tenant_self = Tenant.objects.create(
        organization=org_a,
        user=tenant_user,
        full_name="Tenant One",
        email="tenant_one@example.com",
        phone="9999999991",
    )
    tenant_other = Tenant.objects.create(
        organization=org_a,
        full_name="Tenant Two",
        email="tenant_two@example.com",
        phone="9999999992",
    )
    lease_self = Lease.objects.create(
        organization=org_a,
        unit=unit_a,
        tenant=tenant_self,
        start_date=today,
        end_date=today + timedelta(days=365),
        monthly_rent=Decimal("25000.00"),
        deposit_amount=Decimal("50000.00"),
        status=Lease.Status.ACTIVE,
    )
    lease_other = Lease.objects.create(
        organization=org_a,
        unit=unit_b,
        tenant=tenant_other,
        start_date=today,
        end_date=today + timedelta(days=365),
        monthly_rent=Decimal("30000.00"),
        deposit_amount=Decimal("60000.00"),
        status=Lease.Status.ACTIVE,
    )
    invoice_self = Invoice.objects.create(
        organization=org_a,
        lease=lease_self,
        tenant=tenant_self,
        invoice_number="INV-SELF-1",
        billing_period_start=today,
        billing_period_end=today + timedelta(days=30),
        due_date=today + timedelta(days=5),
        amount_due=Decimal("25000.00"),
        status=Invoice.Status.UNPAID,
    )
    invoice_other = Invoice.objects.create(
        organization=org_a,
        lease=lease_other,
        tenant=tenant_other,
        invoice_number="INV-OTHER-1",
        billing_period_start=today,
        billing_period_end=today + timedelta(days=30),
        due_date=today + timedelta(days=5),
        amount_due=Decimal("30000.00"),
        status=Invoice.Status.UNPAID,
    )
    payment_self = Payment.objects.create(
        organization=org_a,
        invoice=invoice_self,
        amount=Decimal("5000.00"),
        status=Payment.Status.CAPTURED,
    )
    payment_other = Payment.objects.create(
        organization=org_a,
        invoice=invoice_other,
        amount=Decimal("6000.00"),
        status=Payment.Status.CAPTURED,
    )
    ticket_self = MaintenanceRequest.objects.create(
        organization=org_a,
        unit=unit_a,
        tenant=tenant_self,
        title="My AC issue",
        description="AC not cooling",
    )
    ticket_other = MaintenanceRequest.objects.create(
        organization=org_a,
        unit=unit_b,
        tenant=tenant_other,
        title="Other tenant leak",
        description="Bathroom leak",
    )
    credit_self = RentCredit.objects.create(
        organization=org_a,
        invoice=invoice_self,
        tenant=tenant_self,
        amount=Decimal("500.00"),
        reason="Minor repair",
    )
    credit_other = RentCredit.objects.create(
        organization=org_a,
        invoice=invoice_other,
        tenant=tenant_other,
        amount=Decimal("800.00"),
        reason="Other repair",
    )
    vendor = Vendor.objects.create(
        organization=org_a,
        name="FixIt Plumber",
        phone="8888888888",
        specialty="plumbing",
    )
    return {
        "unit_a": unit_a,
        "unit_b": unit_b,
        "tenant_self": tenant_self,
        "tenant_other": tenant_other,
        "lease_self": lease_self,
        "lease_other": lease_other,
        "invoice_self": invoice_self,
        "invoice_other": invoice_other,
        "payment_self": payment_self,
        "payment_other": payment_other,
        "ticket_self": ticket_self,
        "ticket_other": ticket_other,
        "credit_self": credit_self,
        "credit_other": credit_other,
        "vendor": vendor,
    }


@pytest.mark.django_db
def test_tenant_blocked_from_staff_endpoints(tenant_client, tenant_records):
    assert tenant_client.get("/api/v1/dashboard/summary/").status_code == 403
    assert tenant_client.get("/api/v1/auth/members/").status_code == 403

    for path in (
        "/api/v1/properties/",
        "/api/v1/units/",
        "/api/v1/tenants/",
        "/api/v1/vendors/",
    ):
        assert tenant_client.get(path).status_code == 403
        assert tenant_client.post(path, {}, format="json").status_code == 403

    # Minimal safe organization payload for tenants
    org_response = tenant_client.get("/api/v1/auth/organization/")
    assert org_response.status_code == 200
    assert set(org_response.data.keys()) == {"id", "name", "currency"}

    # Write actions blocked on leases, invoices, payments, and assign-vendor
    lease_id = tenant_records["lease_self"].id
    invoice_id = tenant_records["invoice_self"].id
    payment_id = tenant_records["payment_self"].id
    ticket_id = tenant_records["ticket_self"].id
    vendor_id = tenant_records["vendor"].id

    assert tenant_client.post("/api/v1/leases/", {}, format="json").status_code == 403
    assert tenant_client.patch(f"/api/v1/leases/{lease_id}/", {}, format="json").status_code == 403
    assert tenant_client.delete(f"/api/v1/leases/{lease_id}/").status_code == 403

    assert tenant_client.post("/api/v1/invoices/", {}, format="json").status_code == 403
    assert tenant_client.patch(f"/api/v1/invoices/{invoice_id}/", {}, format="json").status_code == 403
    assert tenant_client.delete(f"/api/v1/invoices/{invoice_id}/").status_code == 403

    assert tenant_client.post("/api/v1/payments/", {}, format="json").status_code == 403
    assert tenant_client.patch(f"/api/v1/payments/{payment_id}/", {}, format="json").status_code == 403
    assert tenant_client.delete(f"/api/v1/payments/{payment_id}/").status_code == 403

    assert (
        tenant_client.post(
            f"/api/v1/maintenance-requests/{ticket_id}/assign-vendor/",
            {"vendor_id": str(vendor_id)},
            format="json",
        ).status_code
        == 403
    )


@pytest.mark.django_db
def test_tenant_only_sees_own_records(tenant_client, tenant_records):
    leases_res = tenant_client.get("/api/v1/leases/")
    assert leases_res.status_code == 200
    assert [item["id"] for item in leases_res.data] == [str(tenant_records["lease_self"].id)]

    invoices_res = tenant_client.get("/api/v1/invoices/")
    assert invoices_res.status_code == 200
    assert [item["id"] for item in invoices_res.data] == [str(tenant_records["invoice_self"].id)]

    payments_res = tenant_client.get("/api/v1/payments/")
    assert payments_res.status_code == 200
    assert [item["id"] for item in payments_res.data] == [str(tenant_records["payment_self"].id)]

    tickets_res = tenant_client.get("/api/v1/maintenance-requests/")
    assert tickets_res.status_code == 200
    assert [item["id"] for item in tickets_res.data] == [str(tenant_records["ticket_self"].id)]

    credits_res = tenant_client.get("/api/v1/rent-credits/")
    assert credits_res.status_code == 200
    assert [item["id"] for item in credits_res.data] == [str(tenant_records["credit_self"].id)]

    # Direct access to another tenant's records returns 404
    assert tenant_client.get(f"/api/v1/invoices/{tenant_records['invoice_other'].id}/").status_code == 404
    assert tenant_client.get(f"/api/v1/leases/{tenant_records['lease_other'].id}/").status_code == 404
    assert tenant_client.get(f"/api/v1/maintenance-requests/{tenant_records['ticket_other'].id}/").status_code == 404

    # Spoofing another tenant ID on ticket creation still binds to self
    created_ticket = tenant_client.post(
        "/api/v1/maintenance-requests/",
        {
            "unit": str(tenant_records["unit_b"].id),
            "tenant": str(tenant_records["tenant_other"].id),
            "title": "Spoof attempt",
            "description": "Should bind to self",
        },
        format="json",
    )
    assert created_ticket.status_code == 201
    assert created_ticket.data["tenant"] == tenant_records["tenant_self"].id
    assert created_ticket.data["unit"] == tenant_records["unit_a"].id
