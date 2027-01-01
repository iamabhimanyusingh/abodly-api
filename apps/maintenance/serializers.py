from django.utils import timezone
from rest_framework import serializers

from .models import MaintenanceRequest, Vendor


class VendorSerializer(serializers.ModelSerializer):
    open_tickets_count = serializers.SerializerMethodField()

    class Meta:
        model = Vendor
        fields = [
            "id",
            "organization",
            "name",
            "company",
            "specialty",
            "email",
            "phone",
            "notes",
            "is_active",
            "open_tickets_count",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "organization", "open_tickets_count", "created_at", "updated_at"]

    def get_open_tickets_count(self, obj):
        return obj.maintenance_requests.exclude(
            status__in=[MaintenanceRequest.Status.RESOLVED, MaintenanceRequest.Status.CLOSED]
        ).count()


class MaintenanceRequestSerializer(serializers.ModelSerializer):
    unit_number = serializers.CharField(source="unit.unit_number", read_only=True)
    tenant_name = serializers.CharField(source="tenant.full_name", read_only=True, default=None)
    vendor_name = serializers.CharField(source="vendor.name", read_only=True, default=None)

    class Meta:
        model = MaintenanceRequest
        fields = [
            "id",
            "organization",
            "unit",
            "unit_number",
            "tenant",
            "tenant_name",
            "assigned_to",
            "vendor",
            "vendor_name",
            "title",
            "description",
            "category",
            "priority",
            "status",
            "image_url",
            "estimated_cost",
            "actual_cost",
            "resolved_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "organization",
            "unit_number",
            "tenant_name",
            "vendor_name",
            "created_at",
            "updated_at",
        ]
        extra_kwargs = {
            "unit": {"required": False},
        }

    def validate_unit(self, value):
        request = self.context.get("request")
        if request and hasattr(request, "organization_id"):
            if value.organization_id != request.organization_id:
                raise serializers.ValidationError(
                    "The selected unit does not belong to your active organization."
                )
        return value

    def validate_tenant(self, value):
        if value is None:
            return value
        request = self.context.get("request")
        if request and hasattr(request, "organization_id"):
            if value.organization_id != request.organization_id:
                raise serializers.ValidationError(
                    "The selected tenant does not belong to your active organization."
                )
        return value

    def validate_assigned_to(self, value):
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
                    "The assigned user is not an active member of your organization."
                )
        return value

    def validate_vendor(self, value):
        if value is None:
            return value
        request = self.context.get("request")
        if request and hasattr(request, "organization_id"):
            if value.organization_id != request.organization_id:
                raise serializers.ValidationError(
                    "The selected vendor does not belong to your active organization."
                )
        return value

    def create(self, validated_data):
        if (
            validated_data.get("status")
            in (MaintenanceRequest.Status.RESOLVED, MaintenanceRequest.Status.CLOSED)
            and not validated_data.get("resolved_at")
        ):
            validated_data["resolved_at"] = timezone.now()
        return super().create(validated_data)

    def update(self, instance, validated_data):
        new_status = validated_data.get("status", instance.status)
        resolved_at = validated_data.get("resolved_at", instance.resolved_at)
        if (
            new_status in (MaintenanceRequest.Status.RESOLVED, MaintenanceRequest.Status.CLOSED)
            and new_status != instance.status
            and not resolved_at
        ):
            validated_data["resolved_at"] = timezone.now()
        return super().update(instance, validated_data)
