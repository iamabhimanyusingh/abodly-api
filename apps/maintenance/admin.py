from django.contrib import admin

from .models import MaintenanceRequest


@admin.register(MaintenanceRequest)
class MaintenanceRequestAdmin(admin.ModelAdmin):
    list_display = ("title", "unit", "organization", "category", "priority", "status", "created_at")
    list_filter = ("status", "priority", "category", "organization")
