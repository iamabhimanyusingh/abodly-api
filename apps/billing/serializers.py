from rest_framework import serializers

from .models import Invoice, Payment, RentCredit


class InvoiceSerializer(serializers.ModelSerializer):
    tenant_name = serializers.CharField(source="tenant.full_name", read_only=True)
    unit_number = serializers.CharField(source="lease.unit.unit_number", read_only=True)

    class Meta:
        model = Invoice
        fields = [
            "id",
            "organization",
            "lease",
            "unit_number",
            "tenant",
            "tenant_name",
            "invoice_number",
            "billing_period_start",
            "billing_period_end",
            "due_date",
            "amount_due",
            "amount_paid",
            "status",
            "razorpay_order_id",
            "notes",
            "paid_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "organization",
            "tenant_name",
            "unit_number",
            "created_at",
            "updated_at",
        ]

    def validate_lease(self, value):
        request = self.context.get("request")
        if request and hasattr(request, "organization_id"):
            if value.organization_id != request.organization_id:
                raise serializers.ValidationError(
                    "The selected lease does not belong to your active organization."
                )
        return value

    def validate_tenant(self, value):
        request = self.context.get("request")
        if request and hasattr(request, "organization_id"):
            if value.organization_id != request.organization_id:
                raise serializers.ValidationError(
                    "The selected tenant does not belong to your active organization."
                )
        return value

    def validate(self, attrs):
        lease = attrs.get("lease", getattr(self.instance, "lease", None))
        tenant = attrs.get("tenant", getattr(self.instance, "tenant", None))
        if lease and tenant and lease.tenant_id != tenant.id:
            raise serializers.ValidationError(
                {"tenant": "The selected tenant does not match the lease's tenant."}
            )
        return attrs


class PaymentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Payment
        fields = [
            "id",
            "organization",
            "invoice",
            "amount",
            "method",
            "status",
            "razorpay_order_id",
            "razorpay_payment_id",
            "failure_reason",
            "paid_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "organization", "created_at", "updated_at"]

    def validate_invoice(self, value):
        request = self.context.get("request")
        if request and hasattr(request, "organization_id"):
            if value.organization_id != request.organization_id:
                raise serializers.ValidationError(
                    "The selected invoice does not belong to your active organization."
                )
        return value


class RentCreditSerializer(serializers.ModelSerializer):
    invoice_number = serializers.CharField(source="invoice.invoice_number", read_only=True)
    tenant_name = serializers.CharField(source="tenant.full_name", read_only=True)
    reviewed_by_name = serializers.CharField(source="reviewed_by.full_name", read_only=True, default=None)

    class Meta:
        model = RentCredit
        fields = [
            "id",
            "organization",
            "invoice",
            "invoice_number",
            "tenant",
            "tenant_name",
            "amount",
            "reason",
            "status",
            "reviewed_by",
            "reviewed_by_name",
            "review_notes",
            "reviewed_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "organization",
            "invoice_number",
            "tenant_name",
            "status",
            "reviewed_by",
            "reviewed_by_name",
            "reviewed_at",
            "created_at",
            "updated_at",
        ]

    def validate_invoice(self, value):
        request = self.context.get("request")
        if request and hasattr(request, "organization_id"):
            if value.organization_id != request.organization_id:
                raise serializers.ValidationError(
                    "The selected invoice does not belong to your active organization."
                )
        return value

    def validate(self, attrs):
        invoice = attrs.get("invoice", getattr(self.instance, "invoice", None))
        tenant = attrs.get("tenant", getattr(self.instance, "tenant", None))
        if invoice and tenant and invoice.tenant_id != tenant.id:
            raise serializers.ValidationError(
                {"tenant": "The selected tenant does not match the invoice's tenant."}
            )
        return attrs

    def validate_tenant(self, value):
        request = self.context.get("request")
        if request and hasattr(request, "organization_id"):
            if value.organization_id != request.organization_id:
                raise serializers.ValidationError(
                    "The selected tenant does not belong to your active organization."
                )
        return value
