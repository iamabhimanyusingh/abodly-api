from apps.common.viewsets import OrgScopedViewSet

from .models import Lease, Tenant
from .serializers import LeaseSerializer, TenantSerializer


class TenantViewSet(OrgScopedViewSet):
    queryset = Tenant.objects.all()
    serializer_class = TenantSerializer


class LeaseViewSet(OrgScopedViewSet):
    queryset = Lease.objects.select_related("unit", "tenant")
    serializer_class = LeaseSerializer

    def get_queryset(self):
        queryset = super().get_queryset()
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
