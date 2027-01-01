from django.db import transaction
from rest_framework import serializers

from apps.properties.models import Unit

from .models import Lease, Tenant


class TenantSerializer(serializers.ModelSerializer):
    class Meta:
        model = Tenant
        fields = [
            "id",
            "organization",
            "user",
            "full_name",
            "email",
            "phone",
            "emergency_contact",
            "id_document_url",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "organization", "created_at", "updated_at"]

    def validate_user(self, value):
        if value is None:
            return value
        request = self.context.get("request")
        if request and hasattr(request, "organization_id"):
            from apps.accounts.models import OrganizationMember

            is_member = OrganizationMember.objects.filter(
                organization_id=request.organization_id,
                user=value,
                is_active=True,
            ).exists()
            if not is_member:
                raise serializers.ValidationError(
                    "The selected user is not an active member of your organization."
                )
        return value


class LeaseSerializer(serializers.ModelSerializer):
    tenant_name = serializers.CharField(source="tenant.full_name", read_only=True)
    unit_number = serializers.CharField(source="unit.unit_number", read_only=True)

    class Meta:
        model = Lease
        fields = [
            "id",
            "organization",
            "unit",
            "unit_number",
            "tenant",
            "tenant_name",
            "start_date",
            "end_date",
            "monthly_rent",
            "deposit_amount",
            "rent_due_day",
            "status",
            "agreement_url",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "organization", "tenant_name", "unit_number", "created_at", "updated_at"]

    def validate_unit(self, value):
        request = self.context.get("request")
        if request and hasattr(request, "organization_id"):
            if value.organization_id != request.organization_id:
                raise serializers.ValidationError(
                    "The selected unit does not belong to your active organization."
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

    def validate_rent_due_day(self, value):
        if not 1 <= value <= 28:
            raise serializers.ValidationError("rent_due_day must be between 1 and 28.")
        return value

    def validate(self, attrs):
        start_date = attrs.get("start_date", getattr(self.instance, "start_date", None))
        end_date = attrs.get("end_date", getattr(self.instance, "end_date", None))
        if start_date and end_date and end_date <= start_date:
            raise serializers.ValidationError(
                {"end_date": "end_date must be after start_date."}
            )
        return attrs

    def _sync_unit_status(self, lease, previous_status=None):
        unit = lease.unit
        if lease.status == Lease.Status.ACTIVE:
            if unit.status != Unit.Status.OCCUPIED:
                unit.status = Unit.Status.OCCUPIED
                unit.save(update_fields=["status", "updated_at"])
        elif (
            lease.status in (Lease.Status.EXPIRED, Lease.Status.TERMINATED)
            and previous_status != lease.status
        ):
            has_other_active = (
                Lease.objects.filter(unit=unit, status=Lease.Status.ACTIVE)
                .exclude(pk=lease.pk)
                .exists()
            )
            if not has_other_active and unit.status != Unit.Status.VACANT:
                unit.status = Unit.Status.VACANT
                unit.save(update_fields=["status", "updated_at"])

    @transaction.atomic
    def create(self, validated_data):
        lease = super().create(validated_data)
        self._sync_unit_status(lease)
        return lease

    @transaction.atomic
    def update(self, instance, validated_data):
        previous_status = instance.status
        lease = super().update(instance, validated_data)
        self._sync_unit_status(lease, previous_status=previous_status)
        return lease
