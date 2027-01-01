from apps.common.permissions import IsOrgAdminOrOwnerOrReadOnly
from apps.common.viewsets import OrgScopedViewSet

from .models import Property, Unit
from .serializers import PropertySerializer, UnitSerializer


class PropertyViewSet(OrgScopedViewSet):
    permission_classes = [IsOrgAdminOrOwnerOrReadOnly]
    queryset = Property.objects.all()
    serializer_class = PropertySerializer


class UnitViewSet(OrgScopedViewSet):
    permission_classes = [IsOrgAdminOrOwnerOrReadOnly]
    queryset = Unit.objects.select_related("property")
    serializer_class = UnitSerializer

    def get_queryset(self):
        queryset = super().get_queryset()
        property_id = self.request.query_params.get("property_id") or self.request.query_params.get(
            "property"
        )
        if property_id:
            queryset = queryset.filter(property_id=property_id)

        unit_status = self.request.query_params.get("status")
        if unit_status:
            queryset = queryset.filter(status=unit_status)

        return queryset
