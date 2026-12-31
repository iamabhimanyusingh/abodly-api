from django.contrib import admin

from .models import Lease, Tenant


@admin.register(Tenant)
class TenantAdmin(admin.ModelAdmin):
    list_display = ("full_name", "email", "phone", "organization", "created_at")
    list_filter = ("organization",)


@admin.register(Lease)
class LeaseAdmin(admin.ModelAdmin):
    list_display = ("tenant", "unit", "organization", "start_date", "end_date", "monthly_rent", "status")
    list_filter = ("status", "organization")
