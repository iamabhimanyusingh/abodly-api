import pytest
from django.core.management import call_command

from apps.accounts.models import Organization, OrganizationMember, User
from apps.billing.models import Invoice, Payment, RentCredit
from apps.leases.models import Lease, Tenant
from apps.maintenance.models import MaintenanceRequest, Vendor
from apps.properties.models import Property, Unit


@pytest.mark.django_db
def test_seed_demo_creates_expected_dataset():
    call_command("seed_demo")

    org = Organization.objects.get(slug="abodly-demo")
    assert org.name == "Abodly Demo Estates"
    assert OrganizationMember.objects.filter(organization=org).count() == 4
    assert User.objects.filter(email="owner@demo.abodly.app").exists()
    assert User.objects.filter(email="tenant@demo.abodly.app").exists()
    assert User.objects.filter(email="tenant2@demo.abodly.app").exists()

    assert Property.objects.filter(organization=org).count() == 2
    assert Unit.objects.filter(organization=org).count() == 6
    assert Tenant.objects.filter(organization=org).count() == 2
    assert Lease.objects.filter(organization=org).count() == 3
    assert Vendor.objects.filter(organization=org).count() == 3
    assert MaintenanceRequest.objects.filter(organization=org).count() == 5
    assert Invoice.objects.filter(organization=org).count() == 5
    assert Payment.objects.filter(organization=org).count() == 3
    assert RentCredit.objects.filter(organization=org).count() == 2

    # Calling without --reset is idempotent and does not duplicate records.
    call_command("seed_demo")
    assert Property.objects.filter(organization=org).count() == 2
    assert Invoice.objects.filter(organization=org).count() == 5


@pytest.mark.django_db
def test_seed_demo_reset_preserves_other_organizations(org_a, user_a, property_a):
    call_command("seed_demo")
    first_org_id = Organization.objects.get(slug="abodly-demo").id

    call_command("seed_demo", reset=True)
    second_org = Organization.objects.get(slug="abodly-demo")
    assert second_org.id != first_org_id

    # Non-demo organization and data remain completely untouched.
    assert Organization.objects.filter(id=org_a.id).exists()
    assert User.objects.filter(id=user_a.id).exists()
    assert Property.objects.filter(id=property_a.id).exists()
