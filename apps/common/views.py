from decimal import Decimal

from django.conf import settings
from django.db.models import Sum
from rest_framework import status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.billing.models import Invoice
from apps.common.permissions import IsOrgMember, IsOrgStaffOrAbove
from apps.leases.models import Lease, Tenant
from apps.maintenance.models import MaintenanceRequest
from apps.properties.models import Property, Unit


class DashboardSummaryView(APIView):
    permission_classes = [IsOrgStaffOrAbove]

    def get(self, request):
        org_id = request.organization_id

        properties_count = Property.objects.filter(organization_id=org_id).count()

        units_qs = Unit.objects.filter(organization_id=org_id)
        units_total = units_qs.count()
        units_occupied = units_qs.filter(status=Unit.Status.OCCUPIED).count()
        units_vacant = units_qs.filter(status=Unit.Status.VACANT).count()
        units_maintenance = units_qs.filter(status=Unit.Status.MAINTENANCE).count()
        occupancy_rate = (
            round((units_occupied / units_total) * 100, 2) if units_total > 0 else 0.0
        )

        tenants_count = Tenant.objects.filter(organization_id=org_id).count()

        active_leases_count = Lease.objects.filter(
            organization_id=org_id,
            status=Lease.Status.ACTIVE,
        ).count()

        maintenance_qs = MaintenanceRequest.objects.filter(organization_id=org_id)
        maintenance_open = maintenance_qs.filter(status=MaintenanceRequest.Status.OPEN).count()
        maintenance_in_progress = maintenance_qs.filter(
            status=MaintenanceRequest.Status.IN_PROGRESS
        ).count()
        maintenance_urgent = (
            maintenance_qs.filter(priority=MaintenanceRequest.Priority.URGENT)
            .exclude(
                status__in=[
                    MaintenanceRequest.Status.RESOLVED,
                    MaintenanceRequest.Status.CLOSED,
                ]
            )
            .count()
        )

        invoices_qs = Invoice.objects.filter(organization_id=org_id)
        billable_invoices = invoices_qs.exclude(
            status__in=[Invoice.Status.VOID, Invoice.Status.DRAFT]
        )
        total_invoiced = (
            billable_invoices.aggregate(total=Sum("amount_due"))["total"] or Decimal("0.00")
        )
        total_collected = (
            billable_invoices.aggregate(total=Sum("amount_paid"))["total"] or Decimal("0.00")
        )
        total_pending = total_invoiced - total_collected
        unpaid_invoices_count = invoices_qs.filter(
            status__in=[
                Invoice.Status.UNPAID,
                Invoice.Status.PARTIAL,
                Invoice.Status.OVERDUE,
            ]
        ).count()
        overdue_invoices_count = invoices_qs.filter(status=Invoice.Status.OVERDUE).count()

        return Response(
            {
                "properties": properties_count,
                "units": {
                    "total": units_total,
                    "occupied": units_occupied,
                    "vacant": units_vacant,
                    "maintenance": units_maintenance,
                    "occupancy_rate": occupancy_rate,
                },
                "tenants": tenants_count,
                "leases": {
                    "active": active_leases_count,
                },
                "maintenance": {
                    "open": maintenance_open,
                    "in_progress": maintenance_in_progress,
                    "urgent": maintenance_urgent,
                },
                "billing": {
                    "total_invoiced": total_invoiced,
                    "total_collected": total_collected,
                    "total_pending": total_pending,
                    "unpaid_invoices_count": unpaid_invoices_count,
                    "overdue_invoices_count": overdue_invoices_count,
                },
            },
            status=status.HTTP_200_OK,
        )


class FileUploadView(APIView):
    permission_classes = [IsOrgMember]
    parser_classes = [MultiPartParser, FormParser]

    ALLOWED_FOLDERS = ("maintenance", "leases", "tenants", "misc")
    ALLOWED_CONTENT_TYPES = (
        "image/jpeg",
        "image/png",
        "image/webp",
        "application/pdf",
    )
    ALLOWED_EXTENSIONS = (".jpg", ".jpeg", ".png", ".webp", ".pdf")
    MAX_UPLOAD_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB

    def post(self, request):
        uploaded_file = request.FILES.get("file")
        if not uploaded_file:
            return Response(
                {"detail": "No file provided. Include a 'file' field in multipart form data."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        file_name = (uploaded_file.name or "").lower()
        content_type = (uploaded_file.content_type or "").lower()
        if (
            not file_name.endswith(self.ALLOWED_EXTENSIONS)
            or (content_type and content_type not in self.ALLOWED_CONTENT_TYPES)
        ):
            return Response(
                {
                    "detail": (
                        "Unsupported file type. Allowed formats: JPEG, PNG, WebP, and PDF."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        folder = request.data.get("folder", "misc") or "misc"
        if folder not in self.ALLOWED_FOLDERS:
            return Response(
                {
                    "detail": f"Invalid folder '{folder}'. Allowed values: {', '.join(self.ALLOWED_FOLDERS)}."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        if uploaded_file.size > self.MAX_UPLOAD_SIZE_BYTES:
            return Response(
                {"detail": "File size exceeds the 10 MB limit."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not (
            settings.CLOUD_NAME and settings.CLOUD_API_KEY and settings.CLOUD_API_SECRET
        ):
            return Response(
                {"detail": "Cloudinary credentials are not configured."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        import cloudinary
        import cloudinary.uploader

        cloudinary.config(
            cloud_name=settings.CLOUD_NAME,
            api_key=settings.CLOUD_API_KEY,
            api_secret=settings.CLOUD_API_SECRET,
            secure=True,
        )

        result = cloudinary.uploader.upload(
            uploaded_file,
            folder=f"abodly/{request.organization_id}/{folder}",
            resource_type="auto",
        )

        return Response(
            {
                "url": result["secure_url"],
                "public_id": result["public_id"],
                "resource_type": result.get("resource_type"),
                "format": result.get("format"),
                "bytes": result.get("bytes"),
            },
            status=status.HTTP_201_CREATED,
        )
