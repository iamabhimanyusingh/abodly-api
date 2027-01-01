from rest_framework.permissions import SAFE_METHODS

from apps.common.permissions import (
    IsOrgAdminOrOwner,
    IsOrgMember,
    IsOrgStaffOrAbove,
)
from apps.common.viewsets import OrgScopedViewSet

from .models import Lease, Tenant
from .serializers import LeaseSerializer, TenantSerializer


class TenantViewSet(OrgScopedViewSet):
    permission_classes = [IsOrgStaffOrAbove]
    queryset = Tenant.objects.all()
    serializer_class = TenantSerializer

    def get_permissions(self):
        if self.action in ("update", "partial_update", "destroy"):
            return [IsOrgAdminOrOwner()]
        return [IsOrgStaffOrAbove()]


class LeaseViewSet(OrgScopedViewSet):
    queryset = Lease.objects.select_related("unit", "tenant")
    serializer_class = LeaseSerializer

    def get_permissions(self):
        if self.request.method in SAFE_METHODS:
            return [IsOrgMember()]
        return [IsOrgAdminOrOwner()]

    def get_queryset(self):
        queryset = super().get_queryset()
        if getattr(self.request, "organization_role", None) == "tenant":
            queryset = queryset.filter(tenant__user=self.request.user)

        lease_status = self.request.query_params.get("status")
        if lease_status:
            queryset = queryset.filter(status=lease_status)

        unit_id = self.request.query_params.get("unit_id")
        if unit_id:
            queryset = queryset.filter(unit_id=unit_id)

        tenant_id = self.request.query_params.get("tenant_id")
        if tenant_id:
            queryset = queryset.filter(tenant_id=tenant_id)

        return queryset
