from django.contrib import admin

from .models import Property, Unit


@admin.register(Property)
class PropertyAdmin(admin.ModelAdmin):
    list_display = ("name", "organization", "city", "state", "property_type", "total_units")
    list_filter = ("property_type", "state", "city", "organization")


@admin.register(Unit)
class UnitAdmin(admin.ModelAdmin):
    list_display = ("unit_number", "property", "organization", "floor", "monthly_rent", "status")
    list_filter = ("status", "organization", "property")
