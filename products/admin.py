
from django.contrib import admin
from .models import Product, Order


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


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):

    list_display = (
        'customer_name',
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
