from django.urls import path
from rest_framework.routers import DefaultRouter

from .views import MaintenanceRequestViewSet, VendorMagicLinkPortalView, VendorViewSet

router = DefaultRouter()
router.register(r"maintenance-requests", MaintenanceRequestViewSet, basename="maintenance-request")
router.register(r"vendors", VendorViewSet, basename="vendor")

urlpatterns = router.urls + [
    path(
        "vendor-portal/<uuid:token>/",
        VendorMagicLinkPortalView.as_view(),
        name="vendor-magic-link-portal",
    ),
]
