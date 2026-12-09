
from django.contrib import admin
from .models import (
    CustomerProfile,
    Order,
    PaymentTransaction,
    Product,
    PurchaseOrder,
    ShippingRate,
    StockVariant,
)


class StockVariantInline(admin.TabularInline):
    model = StockVariant
    extra = 0


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):

    list_display = (
        'name',
        'gender',
        'category',
        'price',
        'available',
        'created_at',
    )

    list_filter = (
        'gender',
        'category',
        'available',
    )

    search_fields = (
        'name',
        'description',
    )

    list_editable = (
        'gender',
        'category',
        'price',
        'available',
    )

    ordering = ('-created_at',)
    inlines = (StockVariantInline,)


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):

    list_display = (
        'customer_name',
        'purchase_order',
        'phone',
        'address',
        'product',
        'quantity',
        'age',
        'color',
        'size',
        'status',
        'created_at',
    )

    list_filter = ('status', 'created_at')

    search_fields = (
        'customer_name',
        'phone',
        'address',
        'product__name',
    )

    ordering = ('-created_at',)


class PaymentTransactionInline(admin.TabularInline):
    model = PaymentTransaction
    extra = 1
    fields = (
        'transaction_type',
        'payment_method',
        'amount',
        'reference',
        'notes',
        'recorded_by',
        'created_at',
    )
    readonly_fields = ('recorded_by', 'created_at')


@admin.register(PurchaseOrder)
class PurchaseOrderAdmin(admin.ModelAdmin):
    list_display = (
        'id',
        'customer_name',
        'phone',
        'governorate',
        'area',
        'shipping_cost',
        'shipping_company',
        'tracking_number',
        'shipment_status',
        'status',
        'payment_method',
        'payment_status',
        'created_at',
    )
    list_filter = (
        'shipment_status',
        'status',
        'payment_method',
        'payment_status',
        'created_at',
    )
    search_fields = (
        'customer_name',
        'phone',
        'governorate',
        'area',
        'tracking_number',
        'lines__product__name',
    )
    readonly_fields = ('created_at',)
    inlines = (PaymentTransactionInline,)
    ordering = ('-created_at',)
    list_editable = ('shipment_status', 'payment_status')

    def save_formset(self, request, form, formset, change):
        instances = formset.save(commit=False)
        for instance in formset.deleted_objects:
            instance.delete()
        for instance in instances:
            if isinstance(instance, PaymentTransaction) and not instance.recorded_by_id:
                instance.recorded_by = request.user
            instance.save()
        formset.save_m2m()


@admin.register(ShippingRate)
class ShippingRateAdmin(admin.ModelAdmin):
    list_display = ('governorate', 'area', 'cost', 'active')
    list_filter = ('active', 'governorate')
    search_fields = ('governorate', 'area')


@admin.register(StockVariant)
class StockVariantAdmin(admin.ModelAdmin):
    list_display = ('product', 'size', 'color', 'quantity')
    list_filter = ('product__category',)
    search_fields = ('product__name', 'size', 'color')


@admin.register(CustomerProfile)
class CustomerProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'account_type', 'created_at')
    list_filter = ('account_type',)
    search_fields = ('user__username', 'user__email')
