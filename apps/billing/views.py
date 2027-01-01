import hashlib
import hmac
import json
from decimal import Decimal

from django.conf import settings
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from rest_framework import permissions, status
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import SAFE_METHODS
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.permissions import (
    IsOrgAdminOrOwner,
    IsOrgMember,
    IsOrgStaffOrAbove,
)
from apps.common.viewsets import OrgScopedViewSet
from apps.leases.models import Tenant

from .models import Invoice, Payment, RentCredit
from .serializers import InvoiceSerializer, PaymentSerializer, RentCreditSerializer


class InvoiceViewSet(OrgScopedViewSet):
    queryset = Invoice.objects.select_related("lease", "lease__unit", "tenant")
    serializer_class = InvoiceSerializer

    def get_permissions(self):
        if self.action == "create_order" or self.request.method in SAFE_METHODS:
            return [IsOrgMember()]
        return [IsOrgAdminOrOwner()]

    def get_queryset(self):
        queryset = super().get_queryset()
        if getattr(self.request, "organization_role", None) == "tenant":
            queryset = queryset.filter(tenant__user=self.request.user)

        inv_status = self.request.query_params.get("status")
        if inv_status:
            queryset = queryset.filter(status=inv_status)

        lease_id = self.request.query_params.get("lease_id")
        if lease_id:
            queryset = queryset.filter(lease_id=lease_id)

        tenant_id = self.request.query_params.get("tenant_id")
        if tenant_id:
            queryset = queryset.filter(tenant_id=tenant_id)

        return queryset

    @action(detail=True, methods=["post"], url_path="create-order")
    def create_order(self, request, pk=None):
        invoice = self.get_object()

        if invoice.status in (Invoice.Status.PAID, Invoice.Status.VOID):
            return Response(
                {"detail": f"Cannot create order for a {invoice.status} invoice."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        remaining_amount = invoice.amount_due - invoice.amount_paid
        if remaining_amount <= 0:
            return Response(
                {"detail": "Invoice has no remaining balance."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not settings.RAZORPAY_KEY_ID or not settings.RAZORPAY_KEY_SECRET:
            return Response(
                {"detail": "Razorpay credentials are not configured."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        import razorpay

        amount_paise = int(remaining_amount * 100)
        client = razorpay.Client(auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET))
        order = client.order.create(
            {
                "amount": amount_paise,
                "currency": invoice.organization.currency or "INR",
                "receipt": invoice.invoice_number,
                "notes": {
                    "invoice_id": str(invoice.id),
                    "organization_id": str(invoice.organization_id),
                },
            }
        )

        invoice.razorpay_order_id = order["id"]
        invoice.save(update_fields=["razorpay_order_id", "updated_at"])

        return Response(
            {
                "order_id": order["id"],
                "amount": amount_paise,
                "currency": order["currency"],
                "key_id": settings.RAZORPAY_KEY_ID,
                "invoice_id": str(invoice.id),
                "invoice_number": invoice.invoice_number,
            },
            status=status.HTTP_200_OK,
        )


class PaymentViewSet(OrgScopedViewSet):
    queryset = Payment.objects.select_related("invoice")
    serializer_class = PaymentSerializer

    def get_permissions(self):
        if self.request.method in SAFE_METHODS:
            return [IsOrgMember()]
        return [IsOrgAdminOrOwner()]

    def get_queryset(self):
        queryset = super().get_queryset()
        if getattr(self.request, "organization_role", None) == "tenant":
            queryset = queryset.filter(invoice__tenant__user=self.request.user)

        pay_status = self.request.query_params.get("status")
        if pay_status:
            queryset = queryset.filter(status=pay_status)

        invoice_id = self.request.query_params.get("invoice_id")
        if invoice_id:
            queryset = queryset.filter(invoice_id=invoice_id)

        return queryset


class RentCreditViewSet(OrgScopedViewSet):
    queryset = RentCredit.objects.select_related("invoice", "tenant", "reviewed_by")
    serializer_class = RentCreditSerializer

    def get_permissions(self):
        if self.action in ("update", "partial_update", "destroy"):
            return [IsOrgStaffOrAbove()]
        return super().get_permissions()

    def get_queryset(self):
        queryset = super().get_queryset()
        if getattr(self.request, "organization_role", None) == "tenant":
            queryset = queryset.filter(tenant__user=self.request.user)

        credit_status = self.request.query_params.get("status")
        if credit_status:
            queryset = queryset.filter(status=credit_status)

        invoice_id = self.request.query_params.get("invoice_id")
        if invoice_id:
            queryset = queryset.filter(invoice_id=invoice_id)

        return queryset

    def perform_create(self, serializer):
        if getattr(self.request, "organization_role", None) == "tenant":
            tenant_profile = Tenant.objects.filter(
                organization_id=self.request.organization_id,
                user=self.request.user,
            ).first()
            if not tenant_profile:
                raise PermissionDenied("No tenant profile linked to your account in this organization.")
            invoice = serializer.validated_data.get("invoice")
            if invoice and invoice.tenant_id != tenant_profile.id:
                raise PermissionDenied("You can only request rent credits for your own invoices.")
            serializer.save(
                organization_id=self.request.organization_id,
                tenant=tenant_profile,
            )
            return
        super().perform_create(serializer)

    @action(
        detail=True,
        methods=["post"],
        url_path="review",
        permission_classes=[IsOrgAdminOrOwner],
    )
    def review(self, request, pk=None):
        credit = self.get_object()
        if credit.status != RentCredit.Status.PENDING:
            return Response(
                {"detail": "Only pending rent credits can be reviewed."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        decision = request.data.get("decision")
        if decision not in (RentCredit.Status.APPROVED, RentCredit.Status.REJECTED):
            return Response(
                {"detail": "decision must be 'approved' or 'rejected'."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        with transaction.atomic():
            credit.status = decision
            credit.review_notes = request.data.get("review_notes", "")
            credit.reviewed_by = request.user
            credit.reviewed_at = timezone.now()
            credit.save(update_fields=["status", "review_notes", "reviewed_by", "reviewed_at", "updated_at"])

            if decision == RentCredit.Status.APPROVED:
                invoice = credit.invoice
                invoice.amount_due = max(Decimal("0.00"), invoice.amount_due - credit.amount)
                if invoice.amount_paid >= invoice.amount_due:
                    invoice.status = Invoice.Status.PAID
                    invoice.paid_at = invoice.paid_at or timezone.now()
                elif invoice.amount_paid > 0:
                    invoice.status = Invoice.Status.PARTIAL
                invoice.save(update_fields=["amount_due", "status", "paid_at", "updated_at"])

        return Response(RentCreditSerializer(credit).data)


class RazorpayWebhookView(APIView):
    permission_classes = [permissions.AllowAny]
    authentication_classes = []

    def _verify_signature(self, raw_body, signature):
        secret = getattr(settings, "RAZORPAY_WEBHOOK_SECRET", "")
        if not secret or not signature:
            return False
        expected = hmac.new(
            secret.encode("utf-8"),
            raw_body,
            hashlib.sha256,
        ).hexdigest()
        return hmac.compare_digest(expected, signature)

    def post(self, request):
        signature = request.headers.get("X-Razorpay-Signature", "")
        raw_body = request.body

        if not self._verify_signature(raw_body, signature):
            return Response(
                {"detail": "Invalid or missing Razorpay signature."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return Response(
                {"detail": "Invalid JSON payload."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        event = payload.get("event")
        if event not in ("payment.captured", "order.paid", "payment.failed"):
            return Response({"status": "ignored", "event": event}, status=status.HTTP_200_OK)

        data = payload.get("payload", {})
        payment_entity = data.get("payment", {}).get("entity", {})
        order_entity = data.get("order", {}).get("entity", {})

        order_id = payment_entity.get("order_id") or order_entity.get("id") or ""
        payment_id = payment_entity.get("id") or None

        if not order_id:
            return Response({"status": "ignored", "reason": "missing order_id"}, status=status.HTTP_200_OK)

        with transaction.atomic():
            invoice = (
                Invoice.objects.select_for_update()
                .filter(razorpay_order_id=order_id)
                .first()
            )
            if not invoice:
                return Response(
                    {"status": "ignored", "reason": "invoice not found"},
                    status=status.HTTP_200_OK,
                )

            if event in ("payment.captured", "order.paid"):
                if payment_id and Payment.objects.filter(
                    razorpay_payment_id=payment_id,
                    status=Payment.Status.CAPTURED,
                ).exists():
                    return Response({"status": "duplicate"}, status=status.HTTP_200_OK)
                if not payment_id and Payment.objects.filter(
                    razorpay_order_id=order_id,
                    status=Payment.Status.CAPTURED,
                ).exists():
                    return Response({"status": "duplicate"}, status=status.HTTP_200_OK)

                raw_amount = payment_entity.get("amount")
                if raw_amount is None:
                    raw_amount = order_entity.get("amount_paid") or order_entity.get("amount") or 0
                amount_inr = (Decimal(str(raw_amount)) / Decimal("100")).quantize(Decimal("0.01"))
                now = timezone.now()

                if payment_id:
                    Payment.objects.update_or_create(
                        razorpay_payment_id=payment_id,
                        defaults={
                            "organization": invoice.organization,
                            "invoice": invoice,
                            "amount": amount_inr,
                            "method": Payment.Method.RAZORPAY,
                            "status": Payment.Status.CAPTURED,
                            "razorpay_order_id": order_id,
                            "failure_reason": "",
                            "paid_at": now,
                        },
                    )
                else:
                    Payment.objects.create(
                        organization=invoice.organization,
                        invoice=invoice,
                        amount=amount_inr,
                        method=Payment.Method.RAZORPAY,
                        status=Payment.Status.CAPTURED,
                        razorpay_order_id=order_id,
                        paid_at=now,
                    )

                total_paid = (
                    invoice.payments.filter(status=Payment.Status.CAPTURED).aggregate(
                        total=Sum("amount")
                    )["total"]
                    or Decimal("0.00")
                )
                invoice.amount_paid = total_paid
                if total_paid >= invoice.amount_due:
                    invoice.status = Invoice.Status.PAID
                    invoice.paid_at = invoice.paid_at or now
                elif total_paid > 0:
                    invoice.status = Invoice.Status.PARTIAL
                invoice.save(update_fields=["amount_paid", "status", "paid_at", "updated_at"])

            elif event == "payment.failed":
                if payment_id and Payment.objects.filter(
                    razorpay_payment_id=payment_id,
                    status=Payment.Status.FAILED,
                ).exists():
                    return Response({"status": "duplicate"}, status=status.HTTP_200_OK)

                raw_amount = payment_entity.get("amount") or 0
                amount_inr = (Decimal(str(raw_amount)) / Decimal("100")).quantize(Decimal("0.01"))
                reason = (
                    payment_entity.get("error_description")
                    or payment_entity.get("error_reason")
                    or ""
                )

                if payment_id:
                    Payment.objects.update_or_create(
                        razorpay_payment_id=payment_id,
                        defaults={
                            "organization": invoice.organization,
                            "invoice": invoice,
                            "amount": amount_inr,
                            "method": Payment.Method.RAZORPAY,
                            "status": Payment.Status.FAILED,
                            "razorpay_order_id": order_id,
                            "failure_reason": reason,
                        },
                    )
                else:
                    Payment.objects.create(
                        organization=invoice.organization,
                        invoice=invoice,
                        amount=amount_inr,
                        method=Payment.Method.RAZORPAY,
                        status=Payment.Status.FAILED,
                        razorpay_order_id=order_id,
                        failure_reason=reason,
                    )

        return Response({"status": "processed", "event": event}, status=status.HTTP_200_OK)
