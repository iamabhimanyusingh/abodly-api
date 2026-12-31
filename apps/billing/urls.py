from django.urls import path
from rest_framework.routers import DefaultRouter

from .views import InvoiceViewSet, PaymentViewSet, RazorpayWebhookView

router = DefaultRouter()
router.register(r"invoices", InvoiceViewSet, basename="invoice")
router.register(r"payments", PaymentViewSet, basename="payment")

urlpatterns = router.urls + [
    path("webhooks/razorpay/", RazorpayWebhookView.as_view(), name="razorpay-webhook"),
]
