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
        on_delete=models.CASCADE,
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
