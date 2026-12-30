from django.contrib import admin

from sales.services import format_money

from .models import StoreOrder


@admin.register(StoreOrder)
class StoreOrderAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'number', 'email', 'what', 'total', 'country', 'status', 'supplier', 'printful_id', 'error')
    list_filter = ('status', 'supplier', 'country')
    search_fields = ('email', 'name', 'token', 'stripe_payment_intent', 'printful_id')
    readonly_fields = ('token', 'stripe_session', 'stripe_payment_intent', 'printful_id', 'printful_cost', 'paid_at')

    def what(self, obj):
        return ', '.join(f'{line["quantity"]} x {line["product"]} {line["size"]}' for line in obj.lines)

    def total(self, obj):
        return format_money(obj.total_cents, obj.currency)
