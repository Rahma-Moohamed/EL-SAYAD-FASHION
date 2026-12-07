from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('products', '0009_order_age_order_color_order_size'),
    ]

    operations = [
        migrations.AddField(
            model_name='order',
            name='status',
            field=models.CharField(
                choices=[
                    ('PENDING', 'طلب جديد'),
                    ('CONFIRMED', 'تم تأكيد الطلب'),
                    ('PREPARING', 'قيد التجهيز'),
                    ('SHIPPED', 'تم الشحن'),
                    ('DELIVERED', 'تم التسليم'),
                    ('CANCELLED', 'ملغي'),
                ],
                default='PENDING',
                max_length=20,
                verbose_name='حالة الطلب',
            ),
        ),
    ]
