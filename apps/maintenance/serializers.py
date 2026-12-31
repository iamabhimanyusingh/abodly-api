from django.utils import timezone
from rest_framework import serializers

from .models import MaintenanceRequest


class MaintenanceRequestSerializer(serializers.ModelSerializer):
    unit_number = serializers.CharField(source="unit.unit_number", read_only=True)
    tenant_name = serializers.CharField(source="tenant.full_name", read_only=True, default=None)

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
        read_only_fields = ["id", "organization", "unit_number", "tenant_name", "created_at", "updated_at"]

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
