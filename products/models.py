from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models


CATEGORY_CHOICES = [
    ('JEANS', 'بناطيل جينز'),
    ('JACKETS', 'جواكت جينز'),
    ('SHIRTS', 'قمصان جينز'),
    ('SHORTS', 'شورتات جينز'),
    ('SETS', 'أطقم جينز'),
    ('VESTS', 'فيست جينز'),
    ('SKIRTS', 'جيبات جينز'),
    ('DRESSES', 'فساتين جينز'),
]

GENDER_CHOICES = [
    ('BOYS', 'أولادي'),
    ('GIRLS', 'بناتي'),
]


class CustomerProfile(models.Model):
    ACCOUNT_TYPE_CHOICES = [
        ('CUSTOMER', 'عميل'),
        ('TRADER', 'تاجر'),
    ]

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='customer_profile',
        verbose_name='حساب المستخدم',
    )
    account_type = models.CharField(
        max_length=10,
        choices=ACCOUNT_TYPE_CHOICES,
        default='CUSTOMER',
        verbose_name='نوع الحساب',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.user} - {self.get_account_type_display()}"

    class Meta:
        verbose_name = 'تصنيف حساب'
        verbose_name_plural = 'تصنيفات الحسابات'


class PurchaseOrder(models.Model):
    SHIPMENT_STATUS_CHOICES = [
        ('UNFULFILLED', 'بانتظار الشحن'),
        ('SHIPPED', 'تم الشحن'),
        ('IN_TRANSIT', 'في الطريق'),
        ('DELIVERED', 'تم التسليم'),
        ('RETURNED', 'مرتجع'),
        ('FAILED', 'تعذر التوصيل'),
    ]

    STATUS_CHOICES = [
        ('PENDING', 'طلب جديد'),
        ('CONFIRMED', 'تم تأكيد الطلب'),
        ('PREPARING', 'قيد التجهيز'),
        ('SHIPPED', 'تم الشحن'),
        ('DELIVERED', 'تم التسليم'),
        ('CANCELLED', 'ملغي'),
    ]

    PAYMENT_METHOD_CHOICES = [
        ('COD', 'الدفع عند الاستلام'),
    ]

    PAYMENT_STATUS_CHOICES = [
        ('PENDING', 'بانتظار التحصيل'),
        ('PAID', 'تم التحصيل'),
        ('FAILED', 'تعذر التحصيل'),
        ('PARTIALLY_REFUNDED', 'تم رد جزء من المبلغ'),
        ('REFUNDED', 'تم رد المبلغ'),
    ]

    customer_name = models.CharField(max_length=200, verbose_name='اسم العميل')
    phone = models.CharField(max_length=20, verbose_name='رقم الهاتف')
    governorate = models.CharField(max_length=100, verbose_name='المحافظة')
    area = models.CharField(max_length=100, verbose_name='المنطقة')
    address = models.CharField(max_length=255, verbose_name='العنوان التفصيلي')
    shipping_cost = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal('0.00'))],
        verbose_name='تكلفة الشحن وقت الطلب',
    )
    shipping_company = models.CharField(max_length=120, blank=True, verbose_name='شركة الشحن')
    tracking_number = models.CharField(max_length=120, blank=True, verbose_name='رقم التتبع')
    shipment_status = models.CharField(
        max_length=20,
        choices=SHIPMENT_STATUS_CHOICES,
        default='UNFULFILLED',
        verbose_name='حالة الشحنة',
    )
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='PENDING',
        verbose_name='حالة الطلب',
    )
    payment_method = models.CharField(
        max_length=20,
        choices=PAYMENT_METHOD_CHOICES,
        default='COD',
        verbose_name='طريقة الدفع',
    )
    payment_status = models.CharField(
        max_length=20,
        choices=PAYMENT_STATUS_CHOICES,
        default='PENDING',
        verbose_name='حالة الدفع',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='purchase_orders',
        verbose_name='حساب العميل',
    )
    shipping_rate = models.ForeignKey(
        'ShippingRate',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='purchase_orders',
        verbose_name='تعريفة الشحن',
    )

    def __str__(self):
        return f"طلب #{self.pk} - {self.customer_name}"

    class Meta:
        verbose_name = 'طلب مجمع'
        verbose_name_plural = 'الطلبات المجمعة'


class ShippingRate(models.Model):
    governorate = models.CharField(max_length=100, verbose_name='المحافظة')
    area = models.CharField(max_length=100, verbose_name='المنطقة')
    cost = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.00'))],
        verbose_name='تكلفة الشحن',
    )
    active = models.BooleanField(default=True, verbose_name='مفعّل')

    def __str__(self):
        return f"{self.governorate} - {self.area}"

    class Meta:
        verbose_name = 'تعريفة شحن'
        verbose_name_plural = 'تعريفات الشحن'
        constraints = [
            models.UniqueConstraint(
                fields=('governorate', 'area'),
                name='products_unique_shipping_area',
            ),
            models.CheckConstraint(
                condition=models.Q(cost__gte=0),
                name='products_shipping_cost_non_negative',
            ),
        ]


class Product(models.Model):
    name = models.CharField(
        max_length=200,
        verbose_name="اسم المنتج"
    )

    description = models.TextField(
        blank=True,
        verbose_name="وصف المنتج"
    )

    category = models.CharField(
        max_length=50,
        choices=CATEGORY_CHOICES,
        default='JEANS',
        verbose_name='نوع المنتج'
    )

    gender = models.CharField(
        max_length=10,
        choices=GENDER_CHOICES,
        default='BOYS',
        verbose_name='القسم الرئيسي'
    )

    price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.00'))],
        verbose_name="سعر الجملة"
    )

    sizes = models.CharField(
        max_length=100,
        verbose_name="المقاسات"
    )

    colors = models.CharField(
        max_length=100,
        verbose_name="الألوان"
    )

    image = models.ImageField(
        upload_to="products/",
        blank=True,
        null=True,
        verbose_name="صورة المنتج"
    )

    available = models.BooleanField(
        default=True,
        verbose_name="متاح للبيع"
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    def __str__(self):
        return self.name

    class Meta:
        verbose_name = "منتج"
        verbose_name_plural = "المنتجات"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(price__gte=0),
                name='products_product_price_non_negative',
            ),
        ]


class StoredMedia(models.Model):
    name = models.CharField(max_length=100, primary_key=True)
    content = models.BinaryField()
    content_type = models.CharField(max_length=100, default='application/octet-stream')

    class Meta:
        verbose_name = 'ملف صورة'
        verbose_name_plural = 'ملفات الصور'


class StockVariant(models.Model):
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name='stock_variants',
        verbose_name='المنتج',
    )
    size = models.CharField(max_length=50, verbose_name='المقاس')
    color = models.CharField(max_length=50, verbose_name='اللون')
    quantity = models.PositiveIntegerField(
        null=True,
        blank=True,
        verbose_name='الكمية المتاحة',
        help_text='اتركها فارغة إذا لم يتم جرد هذا المقاس واللون بعد.',
    )

    def __str__(self):
        return f"{self.product.name} - {self.size} - {self.color}"

    class Meta:
        verbose_name = 'مخزون مقاس/لون'
        verbose_name_plural = 'مخزون المقاسات والألوان'
        constraints = [
            models.UniqueConstraint(
                fields=('product', 'size', 'color'),
                name='products_unique_stock_variant',
            ),
        ]


class Order(models.Model):
    STATUS_CHOICES = [
        ('PENDING', 'طلب جديد'),
        ('CONFIRMED', 'تم تأكيد الطلب'),
        ('PREPARING', 'قيد التجهيز'),
        ('SHIPPED', 'تم الشحن'),
        ('DELIVERED', 'تم التسليم'),
        ('CANCELLED', 'ملغي'),
    ]

    customer_name = models.CharField(
        max_length=200,
        verbose_name="اسم التاجر"
    )

    purchase_order = models.ForeignKey(
        PurchaseOrder,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='lines',
        verbose_name='الطلب المجمع',
    )

    unit_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal('0.00'))],
        verbose_name='سعر الوحدة وقت الطلب',
    )

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='orders',
        verbose_name='حساب العميل',
    )

    address = models.CharField(
        max_length=255,
        blank=True,
        default='',
        verbose_name="عنوان التوصيل"
    )

    phone = models.CharField(
        max_length=20,
        verbose_name="رقم التليفون"
    )

    product = models.ForeignKey(
        Product,
        on_delete=models.PROTECT,
        verbose_name="المنتج"
    )

    quantity = models.PositiveIntegerField(
        verbose_name="الكمية المطلوبة"
    )

    age = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        verbose_name="عمر الطفل"
    )

    size = models.CharField(
        max_length=50,
        blank=True,
        default='',
        verbose_name="المقاس"
    )

    color = models.CharField(
        max_length=50,
        blank=True,
        default='',
        verbose_name="اللون"
    )

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='PENDING',
        verbose_name='حالة الطلب'
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    def __str__(self):
        return f"{self.customer_name} - {self.product.name}"

    class Meta:
        verbose_name = "طلب"
        verbose_name_plural = "الطلبات"


class PaymentTransaction(models.Model):
    TRANSACTION_TYPE_CHOICES = [
        ('PAYMENT', 'تحصيل دفعة'),
        ('REFUND', 'تسجيل مرتجع'),
    ]

    PAYMENT_METHOD_CHOICES = [
        ('COD', 'الدفع عند الاستلام'),
    ]

    purchase_order = models.ForeignKey(
        PurchaseOrder,
        on_delete=models.PROTECT,
        related_name='payment_transactions',
        verbose_name='الطلب',
    )
    transaction_type = models.CharField(
        max_length=10,
        choices=TRANSACTION_TYPE_CHOICES,
        verbose_name='نوع الحركة',
    )
    payment_method = models.CharField(
        max_length=20,
        choices=PAYMENT_METHOD_CHOICES,
        default='COD',
        verbose_name='طريقة الدفع/الاسترداد',
    )
    amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.01'))],
        verbose_name='المبلغ',
    )
    reference = models.CharField(max_length=120, blank=True, verbose_name='رقم مرجعي')
    notes = models.TextField(blank=True, verbose_name='ملاحظات')
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='recorded_payment_transactions',
        verbose_name='سجّلها',
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='تاريخ التسجيل')

    def __str__(self):
        return f"{self.get_transaction_type_display()} - طلب #{self.purchase_order_id}"

    class Meta:
        verbose_name = 'حركة دفع'
        verbose_name_plural = 'حركات الدفع والاسترداد'
        ordering = ['-created_at']
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount__gt=0),
                name='products_payment_amount_positive',
            ),
        ]
