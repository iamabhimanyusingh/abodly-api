from django.contrib import admin

from .models import Invoice, Payment


@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):
    list_display = (
        "invoice_number",
        "tenant",
        "organization",
        "due_date",
        "amount_due",
        "amount_paid",
        "status",
    )
    list_filter = ("status", "organization")


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ("invoice", "organization", "amount", "method", "status", "paid_at")
    list_filter = ("status", "method", "organization")
