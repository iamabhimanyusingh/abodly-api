from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import Organization, OrganizationMember, User
from apps.billing.models import Invoice
from apps.leases.models import Lease, Tenant
from apps.maintenance.models import MaintenanceRequest
from apps.properties.models import Property, Unit


@pytest.fixture(autouse=True)
def _clear_cache_between_tests():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def org_a():
    return Organization.objects.create(name="Org Alpha", slug="org-alpha")


@pytest.fixture
def org_b():
    return Organization.objects.create(name="Org Beta", slug="org-beta")


@pytest.fixture
def user_a(org_a):
    user = User.objects.create_user(
        email="owner_a@example.com",
        full_name="Owner Alpha",
        password="password123",
    )
    OrganizationMember.objects.create(
        organization=org_a,
        user=user,
        role=OrganizationMember.Role.OWNER,
        is_active=True,
    )
    return user


@pytest.fixture
def user_b(org_b):
    user = User.objects.create_user(
        email="owner_b@example.com",
        full_name="Owner Beta",
        password="password123",
    )
    OrganizationMember.objects.create(
        organization=org_b,
        user=user,
        role=OrganizationMember.Role.OWNER,
        is_active=True,
    )
    return user


@pytest.fixture
def auth_client_a(user_a, org_a):
    client = APIClient()
    token = str(RefreshToken.for_user(user_a).access_token)
    client.credentials(
        HTTP_AUTHORIZATION=f"Bearer {token}",
        HTTP_X_ORGANIZATION_ID=str(org_a.id),
    )
    return client


@pytest.fixture
def auth_client_b(user_b, org_b):
    client = APIClient()
    token = str(RefreshToken.for_user(user_b).access_token)
    client.credentials(
        HTTP_AUTHORIZATION=f"Bearer {token}",
        HTTP_X_ORGANIZATION_ID=str(org_b.id),
    )
    return client


@pytest.fixture
def property_a(org_a):
    return Property.objects.create(
        organization=org_a,
        name="Sunset Residency",
        address_line1="123 MG Road",
        city="Bengaluru",
        state="Karnataka",
        postal_code="560001",
    )


@pytest.fixture
def unit_a(org_a, property_a):
    return Unit.objects.create(
        organization=org_a,
        property=property_a,
        unit_number="A-101",
        monthly_rent=Decimal("25000.00"),
        deposit_amount=Decimal("50000.00"),
    )


@pytest.fixture
def tenant_a(org_a):
    return Tenant.objects.create(
        organization=org_a,
        full_name="Aarav Sharma",
        email="aarav@example.com",
        phone="9876543210",
    )


@pytest.fixture
def lease_a(org_a, unit_a, tenant_a):
    today = date.today()
    return Lease.objects.create(
        organization=org_a,
        unit=unit_a,
        tenant=tenant_a,
        start_date=today,
        end_date=today + timedelta(days=365),
        monthly_rent=Decimal("25000.00"),
        deposit_amount=Decimal("50000.00"),
        rent_due_day=1,
        status=Lease.Status.ACTIVE,
    )


@pytest.fixture
def maintenance_a(org_a, unit_a, tenant_a):
    return MaintenanceRequest.objects.create(
        organization=org_a,
        unit=unit_a,
        tenant=tenant_a,
        title="Kitchen tap leak",
        description="Water dripping continuously from kitchen faucet.",
        category=MaintenanceRequest.Category.PLUMBING,
        priority=MaintenanceRequest.Priority.HIGH,
    )


@pytest.fixture
def invoice_a(org_a, lease_a, tenant_a):
    today = date.today()
    return Invoice.objects.create(
        organization=org_a,
        lease=lease_a,
        tenant=tenant_a,
        invoice_number="INV-2027-0001",
        billing_period_start=today,
        billing_period_end=today + timedelta(days=30),
        due_date=today + timedelta(days=5),
        amount_due=Decimal("25000.00"),
        amount_paid=Decimal("0.00"),
        status=Invoice.Status.UNPAID,
        razorpay_order_id="order_test_123",
    )
