from rest_framework import viewsets

from .permissions import IsOrgMember


class OrgScopedViewSet(viewsets.ModelViewSet):
    """Base ViewSet guaranteeing strict multi-tenant isolation per organization."""

    permission_classes = [IsOrgMember]

    def get_queryset(self):
        return super().get_queryset().filter(organization_id=self.request.organization_id)

    def perform_create(self, serializer):
        serializer.save(organization_id=self.request.organization_id)
