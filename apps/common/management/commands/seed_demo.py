from datetime import date, timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import Organization, OrganizationMember, StaffInvite, User
from apps.billing.models import Invoice, Payment, RentCredit
from apps.leases.models import Lease, Tenant
from apps.maintenance.models import MaintenanceRequest, Vendor, VendorMagicLink
from apps.properties.models import Property, Unit

DEMO_ORG_SLUG = "abodly-demo"
DEMO_ORG_NAME = "Abodly Demo Estates"
DEMO_PASSWORD = "Demo@1234"
DEMO_EMAILS = (
    "owner@demo.abodly.app",
    "staff@demo.abodly.app",
    "tenant@demo.abodly.app",
    "tenant2@demo.abodly.app",
)


class Command(BaseCommand):
    help = "Seed an isolated demo workspace (Abodly Demo Estates). Pass --reset to rebuild."

    def add_arguments(self, parser):
        parser.add_argument(
            "--reset",
            action="store_true",
            help="Delete existing demo org data and recreate it cleanly.",
        )

    def handle(self, *args, **options):
        reset = options["reset"]
        existing_org = Organization.objects.filter(slug=DEMO_ORG_SLUG).first()

        if existing_org and not reset:
            self.stdout.write(
                self.style.WARNING(
                    f"Demo organization '{DEMO_ORG_NAME}' (slug='{DEMO_ORG_SLUG}') already exists "
                    f"(id={existing_org.id}). Pass --reset to delete and recreate it."
                )
            )
            return

        with transaction.atomic():
            if existing_org and reset:
                self._reset_demo_org(existing_org)
                self.stdout.write(
                    self.style.WARNING(f"Cleared existing '{DEMO_ORG_NAME}' demo data.")
                )

            summary = self._seed_demo_data()

        self._print_summary(summary)

    def _reset_demo_org(self, org):
        demo_user_ids = list(
            OrganizationMember.objects.filter(organization=org).values_list("user_id", flat=True)
        )

        # Delete in dependency-safe order (handles PROTECT foreign keys).
        RentCredit.objects.filter(organization=org).delete()
        Payment.objects.filter(organization=org).delete()
        Invoice.objects.filter(organization=org).delete()
        VendorMagicLink.objects.filter(organization=org).delete()
        MaintenanceRequest.objects.filter(organization=org).delete()
        Vendor.objects.filter(organization=org).delete()
        Lease.objects.filter(organization=org).delete()
        Tenant.objects.filter(organization=org).delete()
        Unit.objects.filter(organization=org).delete()
        Property.objects.filter(organization=org).delete()
        StaffInvite.objects.filter(organization=org).delete()
        OrganizationMember.objects.filter(organization=org).delete()
        org.delete()

        # Only remove demo users who belong to no other organizations.
        for user in User.objects.filter(id__in=demo_user_ids, email__in=DEMO_EMAILS):
            if not OrganizationMember.objects.filter(user=user).exists():
                user.delete()

    def _get_or_create_demo_user(self, email, full_name, phone):
        user, created = User.objects.get_or_create(
            email=email,
            defaults={"full_name": full_name, "phone": phone, "is_active": True},
        )
        if created:
            user.set_password(DEMO_PASSWORD)
            user.save(update_fields=["password"])
        return user

    def _seed_demo_data(self):
        today = date.today()
        now = timezone.now()

        org = Organization.objects.create(
            name=DEMO_ORG_NAME,
            slug=DEMO_ORG_SLUG,
            currency="INR",
            timezone="Asia/Kolkata",
        )

        owner = self._get_or_create_demo_user(
            "owner@demo.abodly.app", "Demo Owner", "9000000001"
        )
        staff = self._get_or_create_demo_user(
            "staff@demo.abodly.app", "Demo Staff", "9000000002"
        )
        tenant_user_1 = self._get_or_create_demo_user(
            "tenant@demo.abodly.app", "Demo Tenant One", "9000000003"
        )
        tenant_user_2 = self._get_or_create_demo_user(
            "tenant2@demo.abodly.app", "Demo Tenant Two", "9000000004"
        )

        OrganizationMember.objects.create(
            organization=org, user=owner, role=OrganizationMember.Role.OWNER, is_active=True
        )
        OrganizationMember.objects.create(
            organization=org, user=staff, role=OrganizationMember.Role.STAFF, is_active=True
        )
        OrganizationMember.objects.create(
            organization=org, user=tenant_user_1, role=OrganizationMember.Role.TENANT, is_active=True
        )
        OrganizationMember.objects.create(
            organization=org, user=tenant_user_2, role=OrganizationMember.Role.TENANT, is_active=True
        )

        # Staff Invites (1 accepted for demo staff, 1 pending to test copy/revoke)
        StaffInvite.objects.create(
            organization=org,
            email=staff.email,
            role=OrganizationMember.Role.STAFF,
            invited_by=owner,
            status=StaffInvite.Status.ACCEPTED,
            expires_at=now + timedelta(days=7),
        )
        StaffInvite.objects.create(
            organization=org,
            email="admin-invite@demo.abodly.app",
            role=OrganizationMember.Role.ADMIN,
            invited_by=owner,
            status=StaffInvite.Status.PENDING,
            expires_at=now + timedelta(days=7),
        )

        # Properties (2)
        sunrise = Property.objects.create(
            organization=org,
            name="Sunrise Residency",
            address_line1="42 Indiranagar 100 Feet Road",
            city="Bengaluru",
            state="Karnataka",
            postal_code="560038",
            property_type=Property.PropertyType.RESIDENTIAL,
            total_units=3,
        )
        greenwood = Property.objects.create(
            organization=org,
            name="Greenwood Heights",
            address_line1="18 Koramangala 4th Block",
            city="Bengaluru",
            state="Karnataka",
            postal_code="560034",
            property_type=Property.PropertyType.RESIDENTIAL,
            total_units=3,
        )

        # Units (6)
        unit_a101 = Unit.objects.create(
            organization=org,
            property=sunrise,
            unit_number="A-101",
            floor="1",
            bedrooms=2,
            bathrooms=2,
            area_sqft=Decimal("1150.00"),
            monthly_rent=Decimal("28000.00"),
            deposit_amount=Decimal("84000.00"),
            status=Unit.Status.OCCUPIED,
        )
        unit_a102 = Unit.objects.create(
            organization=org,
            property=sunrise,
            unit_number="A-102",
            floor="1",
            bedrooms=2,
            bathrooms=2,
            area_sqft=Decimal("1200.00"),
            monthly_rent=Decimal("30000.00"),
            deposit_amount=Decimal("90000.00"),
            status=Unit.Status.VACANT,
        )
        unit_a201 = Unit.objects.create(
            organization=org,
            property=sunrise,
            unit_number="A-201",
            floor="2",
            bedrooms=3,
            bathrooms=3,
            area_sqft=Decimal("1650.00"),
            monthly_rent=Decimal("42000.00"),
            deposit_amount=Decimal("126000.00"),
            status=Unit.Status.MAINTENANCE,
        )
        unit_b101 = Unit.objects.create(
            organization=org,
            property=greenwood,
            unit_number="B-101",
            floor="1",
            bedrooms=2,
            bathrooms=2,
            area_sqft=Decimal("1100.00"),
            monthly_rent=Decimal("26000.00"),
            deposit_amount=Decimal("78000.00"),
            status=Unit.Status.OCCUPIED,
        )
        Unit.objects.create(
            organization=org,
            property=greenwood,
            unit_number="B-102",
            floor="1",
            bedrooms=1,
            bathrooms=1,
            area_sqft=Decimal("680.00"),
            monthly_rent=Decimal("18000.00"),
            deposit_amount=Decimal("54000.00"),
            status=Unit.Status.VACANT,
        )
        unit_b201 = Unit.objects.create(
            organization=org,
            property=greenwood,
            unit_number="B-201",
            floor="2",
            bedrooms=3,
            bathrooms=2,
            area_sqft=Decimal("1480.00"),
            monthly_rent=Decimal("36000.00"),
            deposit_amount=Decimal("108000.00"),
            status=Unit.Status.VACANT,
        )

        # Tenants (2)
        tenant_1 = Tenant.objects.create(
            organization=org,
            user=tenant_user_1,
            full_name="Demo Tenant One",
            email="tenant@demo.abodly.app",
            phone="9000000003",
            emergency_contact="Family Contact - 9000000010",
        )
        tenant_2 = Tenant.objects.create(
            organization=org,
            user=tenant_user_2,
            full_name="Demo Tenant Two",
            email="tenant2@demo.abodly.app",
            phone="9000000004",
            emergency_contact="Family Contact - 9000000011",
        )

        # Leases (2 active + 1 expired)
        lease_1 = Lease.objects.create(
            organization=org,
            unit=unit_a101,
            tenant=tenant_1,
            start_date=today - timedelta(days=90),
            end_date=today + timedelta(days=275),
            monthly_rent=Decimal("28000.00"),
            deposit_amount=Decimal("84000.00"),
            rent_due_day=5,
            status=Lease.Status.ACTIVE,
        )
        lease_2 = Lease.objects.create(
            organization=org,
            unit=unit_b101,
            tenant=tenant_2,
            start_date=today - timedelta(days=60),
            end_date=today + timedelta(days=305),
            monthly_rent=Decimal("26000.00"),
            deposit_amount=Decimal("78000.00"),
            rent_due_day=1,
            status=Lease.Status.ACTIVE,
        )
        Lease.objects.create(
            organization=org,
            unit=unit_b201,
            tenant=tenant_1,
            start_date=today - timedelta(days=460),
            end_date=today - timedelta(days=95),
            monthly_rent=Decimal("34000.00"),
            deposit_amount=Decimal("102000.00"),
            rent_due_day=5,
            status=Lease.Status.EXPIRED,
        )

        # Vendors (3)
        plumber = Vendor.objects.create(
            organization=org,
            name="QuickFlow Plumbing",
            company="QuickFlow Services",
            specialty=MaintenanceRequest.Category.PLUMBING,
            email="plumbing@demo.abodly.app",
            phone="9100000001",
        )
        electrician = Vendor.objects.create(
            organization=org,
            name="BrightSpark Electrical",
            company="BrightSpark Co",
            specialty=MaintenanceRequest.Category.ELECTRICAL,
            email="electrical@demo.abodly.app",
            phone="9100000002",
        )
        Vendor.objects.create(
            organization=org,
            name="CoolAir Appliance Care",
            company="CoolAir Pvt Ltd",
            specialty=MaintenanceRequest.Category.APPLIANCE,
            email="appliance@demo.abodly.app",
            phone="9100000003",
        )

        # Maintenance Requests (5)
        MaintenanceRequest.objects.create(
            organization=org,
            unit=unit_a101,
            tenant=tenant_1,
            title="Kitchen sink tap dripping",
            description="Continuous slow drip from the mixer tap under the kitchen sink.",
            category=MaintenanceRequest.Category.PLUMBING,
            priority=MaintenanceRequest.Priority.MEDIUM,
            status=MaintenanceRequest.Status.OPEN,
        )
        MaintenanceRequest.objects.create(
            organization=org,
            unit=unit_a101,
            tenant=tenant_1,
            assigned_to=staff,
            vendor=electrician,
            title="Living room ceiling fan regulator issue",
            description="Fan runs only at maximum speed regardless of regulator setting.",
            category=MaintenanceRequest.Category.ELECTRICAL,
            priority=MaintenanceRequest.Priority.HIGH,
            status=MaintenanceRequest.Status.IN_PROGRESS,
            estimated_cost=Decimal("1200.00"),
        )
        MaintenanceRequest.objects.create(
            organization=org,
            unit=unit_b101,
            tenant=tenant_2,
            assigned_to=staff,
            vendor=plumber,
            title="Master bathroom drain slow",
            description="Water drains slowly after shower in master bathroom.",
            category=MaintenanceRequest.Category.PLUMBING,
            priority=MaintenanceRequest.Priority.LOW,
            status=MaintenanceRequest.Status.RESOLVED,
            estimated_cost=Decimal("800.00"),
            actual_cost=Decimal("750.00"),
            resolved_at=now - timedelta(days=3),
        )
        MaintenanceRequest.objects.create(
            organization=org,
            unit=unit_a201,
            assigned_to=staff,
            vendor=plumber,
            title="Balcony seepage repair",
            description="Wall dampness near balcony sliding door frame needs waterproofing.",
            category=MaintenanceRequest.Category.STRUCTURAL,
            priority=MaintenanceRequest.Priority.URGENT,
            status=MaintenanceRequest.Status.IN_PROGRESS,
            estimated_cost=Decimal("8500.00"),
        )
        MaintenanceRequest.objects.create(
            organization=org,
            unit=unit_a102,
            title="AC deep cleaning before handover",
            description="Routine service and filter cleaning for vacant unit.",
            category=MaintenanceRequest.Category.APPLIANCE,
            priority=MaintenanceRequest.Priority.LOW,
            status=MaintenanceRequest.Status.RESOLVED,
            actual_cost=Decimal("1500.00"),
            resolved_at=now - timedelta(days=10),
        )

        # Invoices (5)
        inv_paid_1 = Invoice.objects.create(
            organization=org,
            lease=lease_1,
            tenant=tenant_1,
            invoice_number="DEMO-INV-001",
            billing_period_start=today - timedelta(days=35),
            billing_period_end=today - timedelta(days=5),
            due_date=today - timedelta(days=30),
            amount_due=Decimal("28000.00"),
            amount_paid=Decimal("28000.00"),
            status=Invoice.Status.PAID,
            paid_at=now - timedelta(days=28),
        )
        inv_unpaid_1 = Invoice.objects.create(
            organization=org,
            lease=lease_1,
            tenant=tenant_1,
            invoice_number="DEMO-INV-002",
            billing_period_start=today,
            billing_period_end=today + timedelta(days=30),
            due_date=today + timedelta(days=5),
            amount_due=Decimal("28000.00"),
            amount_paid=Decimal("0.00"),
            status=Invoice.Status.UNPAID,
        )
        inv_partial_1 = Invoice.objects.create(
            organization=org,
            lease=lease_1,
            tenant=tenant_1,
            invoice_number="DEMO-INV-003",
            billing_period_start=today - timedelta(days=65),
            billing_period_end=today - timedelta(days=35),
            due_date=today - timedelta(days=60),
            amount_due=Decimal("28000.00"),
            amount_paid=Decimal("15000.00"),
            status=Invoice.Status.PARTIAL,
        )
        inv_paid_2 = Invoice.objects.create(
            organization=org,
            lease=lease_2,
            tenant=tenant_2,
            invoice_number="DEMO-INV-004",
            billing_period_start=today - timedelta(days=30),
            billing_period_end=today,
            due_date=today - timedelta(days=25),
            amount_due=Decimal("26000.00"),
            amount_paid=Decimal("26000.00"),
            status=Invoice.Status.PAID,
            paid_at=now - timedelta(days=24),
        )
        Invoice.objects.create(
            organization=org,
            lease=lease_2,
            tenant=tenant_2,
            invoice_number="DEMO-INV-005",
            billing_period_start=today - timedelta(days=45),
            billing_period_end=today - timedelta(days=15),
            due_date=today - timedelta(days=10),
            amount_due=Decimal("26000.00"),
            amount_paid=Decimal("0.00"),
            status=Invoice.Status.OVERDUE,
        )

        # Payments (3)
        Payment.objects.create(
            organization=org,
            invoice=inv_paid_1,
            amount=Decimal("28000.00"),
            method=Payment.Method.RAZORPAY,
            status=Payment.Status.CAPTURED,
            razorpay_order_id="order_demo_001",
            razorpay_payment_id="pay_demo_001",
            paid_at=now - timedelta(days=28),
        )
        Payment.objects.create(
            organization=org,
            invoice=inv_partial_1,
            amount=Decimal("15000.00"),
            method=Payment.Method.UPI,
            status=Payment.Status.CAPTURED,
            paid_at=now - timedelta(days=55),
        )
        Payment.objects.create(
            organization=org,
            invoice=inv_paid_2,
            amount=Decimal("26000.00"),
            method=Payment.Method.BANK_TRANSFER,
            status=Payment.Status.CAPTURED,
            paid_at=now - timedelta(days=24),
        )

        # Rent Credits (2: 1 pending, 1 approved)
        RentCredit.objects.create(
            organization=org,
            invoice=inv_unpaid_1,
            tenant=tenant_1,
            amount=Decimal("750.00"),
            reason="Purchased replacement bathroom tap washer.",
            status=RentCredit.Status.PENDING,
        )
        RentCredit.objects.create(
            organization=org,
            invoice=inv_paid_2,
            tenant=tenant_2,
            amount=Decimal("500.00"),
            reason="Reimbursement for minor lock lubrication service.",
            status=RentCredit.Status.APPROVED,
            reviewed_by=owner,
            review_notes="Approved with receipt verified.",
            reviewed_at=now - timedelta(days=20),
        )

        return {
            "org_id": str(org.id),
            "org_name": org.name,
            "org_slug": org.slug,
            "staff_invites": StaffInvite.objects.filter(organization=org).count(),
            "properties": Property.objects.filter(organization=org).count(),
            "units": Unit.objects.filter(organization=org).count(),
            "tenants": Tenant.objects.filter(organization=org).count(),
            "leases": Lease.objects.filter(organization=org).count(),
            "vendors": Vendor.objects.filter(organization=org).count(),
            "maintenance_requests": MaintenanceRequest.objects.filter(organization=org).count(),
            "invoices": Invoice.objects.filter(organization=org).count(),
            "payments": Payment.objects.filter(organization=org).count(),
            "rent_credits": RentCredit.objects.filter(organization=org).count(),
        }

    def _print_summary(self, summary):
        self.stdout.write(self.style.SUCCESS("\n=== Abodly Demo Workspace Seeded ==="))
        self.stdout.write(f"Organization : {summary['org_name']} ({summary['org_slug']})")
        self.stdout.write(f"Org ID       : {summary['org_id']}")
        self.stdout.write("\nDemo Accounts (Password for all: Demo@1234):")
        self.stdout.write("  - owner   : owner@demo.abodly.app")
        self.stdout.write("  - staff   : staff@demo.abodly.app")
        self.stdout.write("  - tenant  : tenant@demo.abodly.app")
        self.stdout.write("  - tenant2 : tenant2@demo.abodly.app")
        self.stdout.write("\nRecords Created:")
        for key in (
            "staff_invites",
            "properties",
            "units",
            "tenants",
            "leases",
            "vendors",
            "maintenance_requests",
            "invoices",
            "payments",
            "rent_credits",
        ):
            self.stdout.write(f"  - {key:<22}: {summary[key]}")
        self.stdout.write("")
