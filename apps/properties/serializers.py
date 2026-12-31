from rest_framework import serializers

from .models import Property, Unit


class UnitSerializer(serializers.ModelSerializer):
    class Meta:
        model = Unit
        fields = [
            "id",
            "organization",
            "property",
            "unit_number",
            "floor",
            "bedrooms",
            "bathrooms",
            "area_sqft",
            "monthly_rent",
            "deposit_amount",
            "status",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "organization", "created_at", "updated_at"]

    def validate_property(self, value):
        request = self.context.get("request")
        if request and hasattr(request, "organization_id"):
            if value.organization_id != request.organization_id:
                raise serializers.ValidationError(
                    "The selected property does not belong to your active organization."
                )
        return value


class PropertySerializer(serializers.ModelSerializer):
    unit_count = serializers.IntegerField(source="units.count", read_only=True)

    class Meta:
        model = Property
        fields = [
            "id",
            "organization",
            "name",
            "address_line1",
            "address_line2",
            "city",
            "state",
            "postal_code",
            "country",
            "property_type",
            "total_units",
            "unit_count",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "organization", "unit_count", "created_at", "updated_at"]
