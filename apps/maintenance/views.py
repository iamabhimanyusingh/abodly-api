import json
import logging
from datetime import timedelta

from django.conf import settings
from django.utils import timezone
from rest_framework import permissions, status
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.permissions import IsOrgMember, IsOrgStaffOrAbove
from apps.common.viewsets import OrgScopedViewSet
from apps.leases.models import Lease, Tenant

from .models import MaintenanceRequest, Vendor, VendorMagicLink
from .serializers import MaintenanceRequestSerializer, VendorSerializer

logger = logging.getLogger(__name__)


class VendorViewSet(OrgScopedViewSet):
    permission_classes = [IsOrgStaffOrAbove]
    queryset = Vendor.objects.all()
    serializer_class = VendorSerializer

    def get_queryset(self):
        queryset = super().get_queryset()
        specialty = self.request.query_params.get("specialty")
        if specialty:
            queryset = queryset.filter(specialty=specialty)
        return queryset


class MaintenanceRequestViewSet(OrgScopedViewSet):
    queryset = MaintenanceRequest.objects.select_related("unit", "tenant", "assigned_to", "vendor")
    serializer_class = MaintenanceRequestSerializer

    def get_permissions(self):
        if self.action in ("update", "partial_update", "destroy", "assign_vendor"):
            return [IsOrgStaffOrAbove()]
        return [IsOrgMember()]

    def get_queryset(self):
        queryset = super().get_queryset()
        if getattr(self.request, "organization_role", None) == "tenant":
            queryset = queryset.filter(tenant__user=self.request.user)

        req_status = self.request.query_params.get("status")
        if req_status:
            queryset = queryset.filter(status=req_status)

        priority = self.request.query_params.get("priority")
        if priority:
            queryset = queryset.filter(priority=priority)

        category = self.request.query_params.get("category")
        if category:
            queryset = queryset.filter(category=category)

        unit_id = self.request.query_params.get("unit_id")
        if unit_id:
            queryset = queryset.filter(unit_id=unit_id)

        tenant_id = self.request.query_params.get("tenant_id")
        if tenant_id:
            queryset = queryset.filter(tenant_id=tenant_id)

        return queryset

    def perform_create(self, serializer):
        if getattr(self.request, "organization_role", None) == "tenant":
            tenant_profile = Tenant.objects.filter(
                organization_id=self.request.organization_id,
                user=self.request.user,
            ).first()
            if not tenant_profile:
                raise ValidationError(
                    {"detail": "No tenant profile is linked to your account in this organization."}
                )
            active_lease = Lease.objects.filter(
                organization_id=self.request.organization_id,
                tenant=tenant_profile,
                status=Lease.Status.ACTIVE,
            ).first()
            if not active_lease:
                raise ValidationError(
                    {"detail": "You must have an active lease to submit a maintenance request."}
                )
            serializer.save(
                organization_id=self.request.organization_id,
                tenant=tenant_profile,
                unit=active_lease.unit,
            )
            return

        if not serializer.validated_data.get("unit"):
            raise ValidationError({"unit": "This field is required."})
        super().perform_create(serializer)

    @action(detail=False, methods=["post"], url_path="triage")
    def triage(self, request):
        title = (request.data.get("title") or "").strip()
        description = (request.data.get("description") or "").strip()
        if not title or not description:
            return Response(
                {"detail": "Both 'title' and 'description' are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not settings.GEMINI_API_KEY:
            return Response(
                {"detail": "Gemini API key is not configured."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        from google import genai
        from google.genai import types

        valid_categories = list(MaintenanceRequest.Category.values)
        valid_priorities = list(MaintenanceRequest.Priority.values)

        prompt = (
            "You are a property maintenance triage assistant. "
            "Classify the following maintenance request and respond ONLY with a JSON object "
            "containing keys: 'category', 'priority', and 'reasoning'.\n"
            f"- 'category' must be one of: {valid_categories}\n"
            f"- 'priority' must be one of: {valid_priorities}\n"
            "- 'reasoning' should be a concise 1-sentence explanation.\n\n"
            f"Title: {title}\n"
            f"Description: {description}"
        )

        client = genai.Client(api_key=settings.GEMINI_API_KEY)
        model_name = getattr(settings, "GEMINI_MODEL", "gemini-3.5-flash-lite")
        try:
            ai_response = client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=types.GenerateContentConfig(response_mime_type="application/json"),
            )
        except Exception:
            logger.exception("Gemini AI triage failed for model=%s", model_name)
            return Response(
                {"detail": "AI triage service is temporarily unavailable. Please try again."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        try:
            suggestion = json.loads(ai_response.text)
        except (TypeError, ValueError):
            return Response(
                {"detail": "Failed to parse triage response from Gemini."},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        if not isinstance(suggestion, dict):
            return Response(
                {"detail": "Invalid triage response format from Gemini."},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        suggested_category = suggestion.get("category")
        if suggested_category not in valid_categories:
            suggested_category = MaintenanceRequest.Category.OTHER

        suggested_priority = suggestion.get("priority")
        if suggested_priority not in valid_priorities:
            suggested_priority = MaintenanceRequest.Priority.MEDIUM

        reasoning = suggestion.get("reasoning", "")
        if not isinstance(reasoning, str):
            reasoning = ""

        return Response(
            {
                "category": suggested_category,
                "priority": suggested_priority,
                "reasoning": reasoning,
            },
            status=status.HTTP_200_OK,
        )

    @action(detail=True, methods=["post"], url_path="assign-vendor")
    def assign_vendor(self, request, pk=None):
        ticket = self.get_object()
        vendor_id = request.data.get("vendor_id")
        if not vendor_id:
            return Response({"detail": "vendor_id is required."}, status=status.HTTP_400_BAD_REQUEST)

        vendor = Vendor.objects.filter(id=vendor_id, organization_id=request.organization_id).first()
        if not vendor:
            return Response({"detail": "Vendor not found."}, status=status.HTTP_404_NOT_FOUND)

        ticket.vendor = vendor
        if ticket.status == MaintenanceRequest.Status.OPEN:
            ticket.status = MaintenanceRequest.Status.IN_PROGRESS
        ticket.save(update_fields=["vendor", "status", "updated_at"])

        expires_days = int(request.data.get("expires_days", 7))
        link = VendorMagicLink.objects.create(
            organization_id=request.organization_id,
            vendor=vendor,
            maintenance_request=ticket,
            expires_at=timezone.now() + timedelta(days=expires_days),
        )
        return Response(
            {
                "token": str(link.token),
                "expires_at": link.expires_at,
                "vendor_name": vendor.name,
                "ticket_id": str(ticket.id),
            },
            status=status.HTTP_200_OK,
        )


class VendorMagicLinkPortalView(APIView):
    permission_classes = [permissions.AllowAny]
    authentication_classes = []

    def _get_link(self, token):
        return (
            VendorMagicLink.objects.select_related(
                "vendor",
                "organization",
                "maintenance_request",
                "maintenance_request__unit",
                "maintenance_request__unit__property",
            )
            .filter(token=token)
            .first()
        )

    def get(self, request, token):
        link = self._get_link(token)
        if not link:
            return Response({"detail": "Magic link not found."}, status=status.HTTP_404_NOT_FOUND)
        if link.is_expired():
            return Response({"detail": "This magic link has expired or been revoked."}, status=status.HTTP_410_GONE)

        ticket = link.maintenance_request
        return Response(
            {
                "organization_name": link.organization.name,
                "vendor_name": link.vendor.name,
                "vendor_specialty": link.vendor.specialty,
                "expires_at": link.expires_at,
                "ticket": {
                    "id": str(ticket.id),
                    "title": ticket.title,
                    "description": ticket.description,
                    "category": ticket.category,
                    "priority": ticket.priority,
                    "status": ticket.status,
                    "property_name": ticket.unit.property.name,
                    "unit_number": ticket.unit.unit_number,
                    "image_url": ticket.image_url,
                    "estimated_cost": ticket.estimated_cost,
                    "actual_cost": ticket.actual_cost,
                },
            }
        )

    def patch(self, request, token):
        link = self._get_link(token)
        if not link:
            return Response({"detail": "Magic link not found."}, status=status.HTTP_404_NOT_FOUND)
        if link.is_expired():
            return Response({"detail": "This magic link has expired or been revoked."}, status=status.HTTP_410_GONE)

        ticket = link.maintenance_request
        allowed_statuses = (
            MaintenanceRequest.Status.IN_PROGRESS,
            MaintenanceRequest.Status.ON_HOLD,
            MaintenanceRequest.Status.RESOLVED,
        )
        new_status = request.data.get("status")
        update_fields = ["updated_at"]
        if new_status:
            if new_status not in allowed_statuses:
                return Response(
                    {"detail": f"Invalid status. Allowed: {', '.join(allowed_statuses)}"},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            ticket.status = new_status
            update_fields.append("status")
            if new_status == MaintenanceRequest.Status.RESOLVED and not ticket.resolved_at:
                ticket.resolved_at = timezone.now()
                update_fields.append("resolved_at")

        if "actual_cost" in request.data:
            ticket.actual_cost = request.data.get("actual_cost")
            update_fields.append("actual_cost")

        ticket.save(update_fields=update_fields)
        return Response({"status": ticket.status, "actual_cost": ticket.actual_cost})
