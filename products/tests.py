from io import BytesIO, StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.files.base import ContentFile
from django.core.management import call_command
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from .forms import ProductForm
from .models import (
    CustomerProfile,
    Order,
    PaymentTransaction,
    Product,
    PurchaseOrder,
    StockVariant,
    StoredMedia,
)
from .storage import DatabaseMediaStorage


class DatabaseMediaStorageTests(TestCase):
    def test_save_and_open_image_bytes_from_database(self):
        storage = DatabaseMediaStorage()

        name = storage.save('products/coat.jpg', ContentFile(b'image data'))

        self.assertTrue(name.startswith('products/'))
        self.assertEqual(StoredMedia.objects.get(pk=name).content, b'image data')
        self.assertEqual(storage.open(name).read(), b'image data')

    def test_product_image_field_saves_bytes_to_database(self):
        product = Product.objects.create(
            name='Database image jeans',
            category='JEANS',
            gender='BOYS',
            price='100.00',
            sizes='4,6',
            colors='Blue',
        )

        product.image.save('coat.jpg', ContentFile(b'image data'), save=True)

        self.assertTrue(StoredMedia.objects.filter(pk=product.image.name).exists())
        self.assertEqual(
            product.image.url,
            reverse('stored_media', kwargs={'name': product.image.name}),
        )

    def test_stored_image_url_is_served_from_database(self):
        media = StoredMedia.objects.create(
            name='products/coat.jpg',
            content=b'image data',
            content_type='image/jpeg',
        )

        response = self.client.get(DatabaseMediaStorage().url(media.name))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'image/jpeg')
        self.assertEqual(response.content, b'image data')


class ExistingMediaImportCommandTests(TestCase):
    def test_import_existing_media_stores_files_in_database(self):
        with TemporaryDirectory() as media_root:
            image_path = Path(media_root) / 'products' / 'coat.jpg'
            image_path.parent.mkdir()
            image_path.write_bytes(b'image data')
            with override_settings(MEDIA_ROOT=media_root):
                output = StringIO()
                call_command('import_existing_media_to_database', stdout=output)

        self.assertEqual(StoredMedia.objects.get(pk='products/coat.jpg').content, b'image data')
        self.assertIn('Imported 1 file(s)', output.getvalue())

    def test_import_normalizes_non_ascii_names_and_updates_product_references(self):
        image_name = 'products/جينز_بناتي.jpg'
        product = Product.objects.create(
            name='Arabic filename jeans',
            category='JEANS',
            gender='GIRLS',
            price='100.00',
            sizes='4,6',
            colors='Blue',
            image=image_name,
        )
        StoredMedia.objects.create(
            name=image_name,
            content=b'image data',
            content_type='image/jpeg',
        )

        with TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                output = StringIO()
                call_command('import_existing_media_to_database', stdout=output)

        product.refresh_from_db()
        self.assertTrue(product.image.name.isascii())
        self.assertTrue(StoredMedia.objects.filter(pk=product.image.name).exists())
        self.assertFalse(StoredMedia.objects.filter(pk=image_name).exists())
        self.assertIn('renamed 1 non-ASCII media key(s)', output.getvalue())


class AccountAndProductManagementTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.customer = user_model.objects.create_user(
            username='customer',
            password='customer-password',
        )
        self.staff = user_model.objects.create_user(
            username='manager',
            password='manager-password',
            is_staff=True,
        )
        self.staff.user_permissions.set(
            Permission.objects.filter(content_type__app_label='products')
        )

    def test_customer_can_open_login_page_and_sign_in(self):
        response = self.client.get(reverse('login'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'تسجيل الدخول')
        self.assertContains(response, 'اسم المستخدم')
        self.assertContains(response, 'كلمة المرور')

        response = self.client.post(reverse('login'), {
            'username': 'customer',
            'password': 'customer-password',
        })
        self.assertRedirects(response, reverse('home'))

    def test_public_registration_creates_a_customer_account_and_shows_login_confirmation(self):
        response = self.client.get(reverse('register'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'إنشاء حساب جديد')
        self.assertContains(response, 'تأكيد كلمة المرور')

        response = self.client.post(reverse('register'), {
            'username': 'new-shopper',
            'password1': 'Registration-safe-2026!',
            'password2': 'Registration-safe-2026!',
        })

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response['Location'], reverse('login'))
        new_user = get_user_model().objects.get(username='new-shopper')
        self.assertFalse(new_user.is_staff)
        self.assertEqual(new_user.customer_profile.account_type, 'CUSTOMER')

        response = self.client.get(reverse('login'))
        self.assertContains(response, 'تم إنشاء الحساب بنجاح')
        response = self.client.post(reverse('login'), {
            'username': 'new-shopper',
            'password': 'Registration-safe-2026!',
        })
        self.assertRedirects(response, reverse('home'))

    def test_public_registration_reports_password_mismatch_without_creating_user(self):
        response = self.client.post(reverse('register'), {
            'username': 'mismatched-shopper',
            'password1': 'Registration-safe-2026!',
            'password2': 'Different-safe-2026!',
        })

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'كلمتا المرور غير متطابقتين')
        self.assertFalse(get_user_model().objects.filter(username='mismatched-shopper').exists())

    def test_product_management_is_staff_only(self):
        dashboard_url = reverse('manage_products')
        response = self.client.get(dashboard_url)
        self.assertRedirects(response, f'{reverse("login")}?next={dashboard_url}')

        self.client.force_login(self.customer)
        self.assertEqual(self.client.get(dashboard_url).status_code, 403)

    def test_staff_without_product_permission_is_denied(self):
        limited_staff = get_user_model().objects.create_user(
            username='limited-manager',
            password='manager-password',
            is_staff=True,
        )
        self.client.force_login(limited_staff)
        self.assertEqual(self.client.get(reverse('manage_products')).status_code, 403)
        self.assertEqual(self.client.get(reverse('manage_orders')).status_code, 403)

    def test_staff_order_dashboard_shows_purchase_order_shipping_and_payment(self):
        product = Product.objects.create(
            name='Dashboard order jeans',
            category='JEANS',
            gender='BOYS',
            price='150.00',
            sizes='4,6',
            colors='Blue',
        )
        purchase_order = PurchaseOrder.objects.create(
            customer_name='Dashboard customer',
            phone='01012345678',
            governorate='Cairo',
            area='Maadi',
            address='Market Street',
            payment_method='COD',
        )
        Order.objects.create(
            customer_name=purchase_order.customer_name,
            phone=purchase_order.phone,
            address=purchase_order.address,
            product=product,
            quantity=1,
            purchase_order=purchase_order,
        )
        self.client.force_login(self.staff)

        response = self.client.get(reverse('manage_orders'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Dashboard customer')
        self.assertContains(response, 'Maadi')
        self.assertContains(response, 'بانتظار التحصيل')

    def test_product_image_upload_size_is_limited(self):
        image_buffer = BytesIO()
        Image.new('RGB', (1, 1)).save(image_buffer, format='PNG')
        upload = SimpleUploadedFile(
            'small.png',
            image_buffer.getvalue(),
            content_type='image/png',
        )
        product_data = {
            'name': 'Upload test jeans',
            'category': 'JEANS',
            'gender': 'BOYS',
            'price': '125.00',
            'sizes': '4,6',
            'colors': 'Blue',
        }

        with self.settings(MAX_PRODUCT_IMAGE_SIZE=1):
            form = ProductForm(data=product_data, files={'image': upload})
            self.assertFalse(form.is_valid())

        self.assertIn('image', form.errors)

    def test_post_endpoints_reject_missing_csrf_token(self):
        product = Product.objects.create(
            name='CSRF test jeans',
            category='JEANS',
            gender='BOYS',
            price='100.00',
            sizes='4,6',
            colors='Blue',
        )
        csrf_client = Client(enforce_csrf_checks=True)
        response = csrf_client.post(
            reverse('add_to_cart', args=[product.id]),
            {'age': '8', 'color': 'Blue', 'size': '4', 'quantity': '1'},
        )
        self.assertEqual(response.status_code, 403)

    def test_product_price_cannot_be_negative(self):
        product_data = {
            'name': 'Price validation jeans',
            'category': 'JEANS',
            'gender': 'BOYS',
            'price': '-1.00',
            'sizes': '4,6',
            'colors': 'Blue',
        }
        self.assertFalse(ProductForm(data=product_data).is_valid())

        product_data['price'] = '0.00'
        self.assertTrue(ProductForm(data=product_data).is_valid())

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Product.objects.create(
                    name='Invalid negative price',
                    category='JEANS',
                    gender='BOYS',
                    price='-1.00',
                    sizes='4,6',
                    colors='Blue',
                )

    def test_product_with_order_cannot_be_deleted(self):
        product = Product.objects.create(
            name='Historical order jeans',
            category='JEANS',
            gender='BOYS',
            price='150.00',
            sizes='4,6',
            colors='Blue',
        )
        order = Order.objects.create(
            customer_name='Test trader',
            phone='01012345678',
            product=product,
            quantity=1,
        )
        self.client.force_login(self.staff)

        response = self.client.post(reverse('delete_product', args=[product.id]))

        self.assertRedirects(response, reverse('manage_products'))
        self.assertTrue(Product.objects.filter(pk=product.pk).exists())
        self.assertTrue(Order.objects.filter(pk=order.pk).exists())

    def test_staff_can_add_edit_and_delete_a_product(self):
        self.client.force_login(self.staff)
        response = self.client.get(reverse('manage_products'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'إدارة المنتجات')
        self.assertEqual(self.client.get(reverse('add_product')).status_code, 200)

        add_url = reverse('add_product')
        product_data = {
            'name': 'Classic jeans',
            'description': 'Everyday denim',
            'category': 'JEANS',
            'gender': 'BOYS',
            'price': '125.00',
            'sizes': '4-12',
            'colors': 'Blue',
            'available': 'on',
        }

        response = self.client.post(add_url, product_data)
        self.assertRedirects(response, reverse('manage_products'))

        product = Product.objects.get(name='Classic jeans')
        self.assertTrue(product.available)

        edit_url = reverse('edit_product', args=[product.id])
        response = self.client.post(edit_url, {
            **product_data,
            'name': 'Classic denim jeans',
            'available': '',
        })
        self.assertRedirects(response, reverse('manage_products'))
        product.refresh_from_db()
        self.assertEqual(product.name, 'Classic denim jeans')
        self.assertFalse(product.available)

        delete_url = reverse('delete_product', args=[product.id])
        self.assertEqual(self.client.get(delete_url).status_code, 405)
        response = self.client.post(delete_url)
        self.assertRedirects(response, reverse('manage_products'))
        self.assertFalse(Product.objects.filter(pk=product.id).exists())

    def test_customer_order_requires_and_saves_delivery_details(self):
        product = Product.objects.create(
            name='Delivery test jeans',
            category='JEANS',
            gender='BOYS',
            price='150.00',
            sizes='4,6,8',
            colors='Blue',
        )
        order_url = reverse('create_order', args=[product.id])
        form_response = self.client.get(order_url)
        self.assertEqual(form_response.status_code, 200)
        self.assertContains(form_response, 'المحافظة')
        self.assertContains(form_response, 'المنطقة')
        self.assertContains(form_response, 'name="address"')

        order_data = {
            'customer_name': 'Test customer',
            'phone': '01012345678',
            'quantity': '2',
            'age': '8',
            'color': 'Blue',
            'size': '6',
            'governorate': 'Cairo',
            'area': 'Nasr City',
        }

        response = self.client.post(order_url, order_data)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Order.objects.exists())

        order_data['address'] = '12 Market Street, Cairo'
        response = self.client.post(order_url, order_data)
        self.assertEqual(response.status_code, 200)
        order = Order.objects.get()
        self.assertIsNone(order.user)
        self.assertEqual(order.address, '12 Market Street, Cairo')
        self.assertEqual(order.age, 8)
        self.assertEqual(order.color, 'Blue')
        self.assertEqual(order.size, '6')
        self.assertContains(response, '12 Market Street, Cairo')
        purchase_order = order.purchase_order
        self.assertEqual(purchase_order.governorate, 'Cairo')
        self.assertEqual(purchase_order.area, 'Nasr City')
        self.assertEqual(purchase_order.payment_method, 'COD')
        self.assertEqual(purchase_order.payment_status, 'PENDING')
        self.assertIsNone(purchase_order.shipping_cost)

    def test_signed_in_orders_are_linked_and_only_visible_to_owner(self):
        own_product = Product.objects.create(
            name='Owner order jeans',
            category='JEANS',
            gender='BOYS',
            price='150.00',
            sizes='4,6',
            colors='Blue',
        )
        other_product = Product.objects.create(
            name='Other customer jeans',
            category='JEANS',
            gender='GIRLS',
            price='160.00',
            sizes='4,6',
            colors='Red',
        )
        order_data = {
            'customer_name': 'Signed-in customer',
            'phone': '01012345678',
            'governorate': 'Cairo',
            'area': 'Nasr City',
            'address': 'Customer address',
            'quantity': '1',
            'age': '8',
            'color': 'Blue',
            'size': '4',
        }

        self.assertRedirects(
            self.client.get(reverse('my_orders')),
            f'{reverse("login")}?next={reverse("my_orders")}',
        )
        self.client.force_login(self.customer)
        response = self.client.post(
            reverse('create_order', args=[own_product.id]),
            order_data,
        )
        self.assertEqual(response.status_code, 200)
        own_order = Order.objects.get(product=own_product)
        self.assertEqual(own_order.user, self.customer)
        own_order.purchase_order.status = 'SHIPPED'
        own_order.purchase_order.shipment_status = 'IN_TRANSIT'
        own_order.purchase_order.shipping_company = 'Local Courier'
        own_order.purchase_order.tracking_number = 'TRACK-123'
        own_order.purchase_order.save()

        other_customer = get_user_model().objects.create_user(
            username='other-customer',
            password='customer-password',
        )
        Order.objects.create(
            customer_name='Other customer',
            phone='01000000000',
            product=other_product,
            quantity=1,
            user=other_customer,
        )

        response = self.client.get(reverse('my_orders'))
        self.assertContains(response, own_product.name)
        self.assertContains(response, 'Local Courier')
        self.assertContains(response, 'TRACK-123')
        self.assertContains(response, 'في الطريق')
        self.assertNotContains(response, other_product.name)

    def test_customer_can_track_only_their_own_order(self):
        product = Product.objects.create(
            name='Trackable customer jeans',
            category='JEANS',
            gender='BOYS',
            price='150.00',
            sizes='4,6',
            colors='Blue',
        )
        own_order = PurchaseOrder.objects.create(
            customer_name='Tracking customer',
            user=self.customer,
            phone='01012345678',
            governorate='Cairo',
            area='Maadi',
            address='Customer delivery address',
            shipment_status='IN_TRANSIT',
            status='SHIPPED',
            shipping_company='Local Courier',
            tracking_number='TRACK-OWN-123',
        )
        Order.objects.create(
            customer_name=own_order.customer_name,
            phone=own_order.phone,
            address=own_order.address,
            product=product,
            purchase_order=own_order,
            user=self.customer,
            quantity=1,
            age=8,
            size='4',
            color='Blue',
        )
        other_customer = get_user_model().objects.create_user(
            username='tracking-other-customer',
            password='customer-password',
        )
        other_order = PurchaseOrder.objects.create(
            customer_name='Other tracking customer',
            user=other_customer,
            phone='01000000000',
            governorate='Cairo',
            area='Nasr City',
            address='Other delivery address',
            tracking_number='TRACK-OTHER-456',
        )

        tracking_url = reverse('order_tracking', args=[own_order.id])
        self.assertRedirects(
            self.client.get(tracking_url),
            f'{reverse("login")}?next={tracking_url}',
        )

        self.client.force_login(self.customer)
        history_response = self.client.get(reverse('my_orders'))
        self.assertContains(
            history_response,
            reverse('order_tracking', args=[own_order.id]),
        )
        tracking_response = self.client.get(tracking_url)
        self.assertEqual(tracking_response.status_code, 200)
        self.assertContains(tracking_response, 'TRACK-OWN-123')
        self.assertContains(tracking_response, 'Local Courier')
        self.assertContains(tracking_response, 'aria-current="step"')
        self.assertNotContains(tracking_response, 'TRACK-OTHER-456')
        self.assertEqual(
            self.client.get(reverse('order_tracking', args=[other_order.id])).status_code,
            404,
        )

    def test_signed_in_cart_checkout_links_orders_to_account(self):
        product = Product.objects.create(
            name='Account cart jeans',
            category='JEANS',
            gender='BOYS',
            price='150.00',
            sizes='4,6',
            colors='Blue',
        )
        self.client.force_login(self.customer)
        self.client.post(
            reverse('add_to_cart', args=[product.id]),
            {'age': '8', 'color': 'Blue', 'size': '4', 'quantity': '1'},
        )

        response = self.client.post(reverse('checkout_cart'), {
            'customer_name': 'Signed-in customer',
            'phone': '01012345678',
            'governorate': 'Cairo',
            'area': 'Nasr City',
            'address': 'Customer address',
        })

        self.assertEqual(response.status_code, 200)
        order = Order.objects.get(product=product)
        self.assertEqual(order.user, self.customer)
        self.assertEqual(order.purchase_order.user, self.customer)

    def test_customer_can_add_selected_product_to_cart_and_checkout(self):
        product = Product.objects.create(
            name='Cart test jeans',
            category='JEANS',
            gender='BOYS',
            price='150.00',
            sizes='4,6,8',
            colors='Blue, Black',
        )
        second_product = Product.objects.create(
            name='Cart test jacket',
            category='JACKETS',
            gender='BOYS',
            price='70.00',
            sizes='2,4',
            colors='Red',
        )
        detail_response = self.client.get(reverse('product_detail', args=[product.id]))
        self.assertContains(detail_response, 'عمر الطفل')
        self.assertContains(detail_response, 'Blue')

        add_url = reverse('add_to_cart', args=[product.id])
        selection = {
            'age': '8',
            'color': 'Blue',
            'size': '6',
            'quantity': '1',
        }

        invalid_response = self.client.post(add_url, {
            **selection,
            'color': 'Unavailable',
        })
        self.assertEqual(invalid_response.status_code, 400)
        self.assertNotIn('cart', self.client.session)

        response = self.client.post(add_url, selection)
        self.assertRedirects(response, reverse('cart'))
        response = self.client.post(
            reverse('add_to_cart', args=[second_product.id]),
            {'age': '4', 'color': 'Red', 'size': '2', 'quantity': '1'},
        )
        self.assertRedirects(response, reverse('cart'))
        self.assertContains(self.client.get(reverse('cart')), 'Cart test jeans')
        line_id = next(iter(self.client.session['cart']))

        response = self.client.post(
            reverse('update_cart_item', args=[line_id]),
            {'quantity': '2'},
        )
        self.assertRedirects(response, reverse('cart'))

        checkout_url = reverse('checkout_cart')
        self.assertEqual(self.client.get(checkout_url).status_code, 200)
        response = self.client.post(checkout_url, {
            'customer_name': 'Cart customer',
            'phone': '01012345678',
            'governorate': 'Cairo',
            'area': 'Maadi',
            'address': '12 Market Street, Cairo',
        })
        self.assertEqual(response.status_code, 200)
        order = Order.objects.get(product=product)
        self.assertEqual(order.quantity, 2)
        self.assertEqual(order.age, 8)
        self.assertEqual(order.color, 'Blue')
        self.assertEqual(order.size, '6')
        self.assertEqual(order.address, '12 Market Street, Cairo')
        second_order = Order.objects.get(product=second_product)
        self.assertEqual(second_order.quantity, 1)
        self.assertEqual(second_order.age, 4)
        self.assertEqual(second_order.color, 'Red')
        self.assertEqual(second_order.size, '2')
        purchase_order = order.purchase_order
        self.assertEqual(second_order.purchase_order, purchase_order)
        self.assertEqual(purchase_order.lines.count(), 2)
        self.assertEqual(purchase_order.governorate, 'Cairo')
        self.assertEqual(purchase_order.area, 'Maadi')
        self.assertEqual(purchase_order.payment_status, 'PENDING')
        self.assertIsNone(purchase_order.shipping_cost)
        self.assertContains(response, '370.00 جنيه')
        self.assertEqual(self.client.session.get('cart'), {})

    def test_shipment_and_payment_statuses_are_independent(self):
        product = Product.objects.create(
            name='Status independence jeans',
            category='JEANS',
            gender='BOYS',
            price='150.00',
            sizes='4,6',
            colors='Blue',
        )
        purchase_order = PurchaseOrder.objects.create(
            customer_name='Test customer',
            phone='01012345678',
            governorate='Cairo',
            area='Maadi',
            address='Market Street',
            payment_method='COD',
        )
        order = Order.objects.create(
            customer_name=purchase_order.customer_name,
            phone=purchase_order.phone,
            address=purchase_order.address,
            product=product,
            quantity=1,
            purchase_order=purchase_order,
        )
        self.client.force_login(self.staff)

        response = self.client.post(
            reverse('update_purchase_order', args=[purchase_order.id]),
            {
                'shipping_cost': '45.00',
                'shipping_company': 'Local Courier',
                'tracking_number': 'TRK-123',
                'shipment_status': 'IN_TRANSIT',
                'payment_status': 'PAID',
            },
        )

        self.assertRedirects(response, reverse('manage_orders'))
        purchase_order.refresh_from_db()
        order.refresh_from_db()
        self.assertEqual(purchase_order.shipment_status, 'IN_TRANSIT')
        self.assertEqual(purchase_order.payment_status, 'PAID')
        self.assertEqual(purchase_order.status, 'PENDING')
        self.assertEqual(order.status, 'PENDING')
        self.assertEqual(purchase_order.shipping_cost, 45)
        self.assertEqual(purchase_order.tracking_number, 'TRK-123')

    def test_payment_transactions_record_cod_collection_and_refund(self):
        purchase_order = PurchaseOrder.objects.create(
            customer_name='Refund test customer',
            phone='01012345678',
            governorate='Cairo',
            area='Maadi',
            address='Market Street',
            payment_method='COD',
        )

        collection = PaymentTransaction.objects.create(
            purchase_order=purchase_order,
            transaction_type='PAYMENT',
            payment_method='COD',
            amount='150.00',
            reference='COD-001',
        )
        refund = PaymentTransaction.objects.create(
            purchase_order=purchase_order,
            transaction_type='REFUND',
            payment_method='COD',
            amount='25.00',
            reference='REF-001',
        )

        self.assertEqual(purchase_order.payment_transactions.count(), 2)
        self.assertEqual(collection.get_transaction_type_display(), 'تحصيل دفعة')
        self.assertEqual(refund.get_transaction_type_display(), 'تسجيل مرتجع')
        self.assertEqual(purchase_order.payment_status, 'PENDING')


class ManagementDashboardTests(TestCase):
    def setUp(self):
        self.staff = get_user_model().objects.create_user(
            username='dashboard-manager',
            password='manager-password',
            is_staff=True,
        )
        self.staff.user_permissions.set(
            Permission.objects.filter(content_type__app_label='products')
        )
        self.client.force_login(self.staff)
        self.today = timezone.now().astimezone(ZoneInfo('Africa/Cairo')).date()
        self.date_filter = {
            'start_date': self.today.isoformat(),
            'end_date': self.today.isoformat(),
        }

    def create_purchase_order(self, name, status='PENDING', shipment_status='UNFULFILLED'):
        return PurchaseOrder.objects.create(
            customer_name=name,
            phone='01012345678',
            governorate='Cairo',
            area='Maadi',
            address='Private customer address',
            payment_method='COD',
            status=status,
            shipment_status=shipment_status,
        )

    def test_dashboard_requires_order_permission_and_hides_restricted_metrics(self):
        limited_staff = get_user_model().objects.create_user(
            username='limited-dashboard-manager',
            password='manager-password',
            is_staff=True,
        )
        self.client.force_login(limited_staff)
        self.assertEqual(self.client.get(reverse('manage_dashboard')).status_code, 403)

        view_orders = Permission.objects.get(
            content_type__app_label='products',
            codename='view_purchaseorder',
        )
        limited_staff.user_permissions.add(view_orders)

        response = self.client.get(reverse('manage_dashboard'), self.date_filter)

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context['can_view_sales'])
        self.assertFalse(response.context['can_view_customers'])
        self.assertFalse(response.context['can_view_inventory'])
        self.assertFalse(response.context['can_view_product_sales'])
        self.assertNotContains(response, 'صافي المبيعات بالفترة')

    def test_dashboard_applies_status_filter_and_nets_payments_and_refunds(self):
        pending = self.create_purchase_order('Pending private customer')
        delivered = self.create_purchase_order(
            'Delivered private customer',
            status='DELIVERED',
            shipment_status='DELIVERED',
        )
        PaymentTransaction.objects.create(
            purchase_order=pending,
            transaction_type='PAYMENT',
            payment_method='COD',
            amount='100.00',
        )
        PaymentTransaction.objects.create(
            purchase_order=pending,
            transaction_type='REFUND',
            payment_method='COD',
            amount='25.00',
        )
        PaymentTransaction.objects.create(
            purchase_order=delivered,
            transaction_type='PAYMENT',
            payment_method='COD',
            amount='50.00',
        )

        response = self.client.get(reverse('manage_dashboard'), {
            **self.date_filter,
            'status': 'PENDING',
        })

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['status_counts']['total'], 1)
        self.assertEqual(response.context['status_counts']['pending'], 1)
        self.assertEqual(response.context['net_sales'], 75)
        self.assertEqual(response.context['returned_orders'], 0)
        self.assertContains(
            response,
            f'/admin/products/purchaseorder/{pending.pk}/change/',
        )
        self.assertNotContains(
            response,
            f'/admin/products/purchaseorder/{delivered.pk}/change/',
        )

        sales_response = self.client.get(reverse('manage_dashboard'), {
            **self.date_filter,
            'status': 'PENDING',
            'export': 'sales',
        })
        sales_csv = b''.join(sales_response.streaming_content).decode('utf-8-sig')
        self.assertIn('100.00', sales_csv)
        self.assertNotIn('50.00', sales_csv)

    def test_dashboard_counts_account_types_and_known_low_stock_only(self):
        get_user_model().objects.create_user(
            username='dashboard-customer',
            password='customer-password',
        )
        trader = get_user_model().objects.create_user(
            username='dashboard-trader',
            password='trader-password',
        )
        CustomerProfile.objects.filter(user=trader).update(account_type='TRADER')
        known_product = Product.objects.create(
            name='Known stock product',
            category='JEANS',
            gender='BOYS',
            price='100.00',
        )
        unknown_product = Product.objects.create(
            name='Unknown stock product',
            category='JEANS',
            gender='BOYS',
            price='100.00',
        )
        StockVariant.objects.create(
            product=known_product,
            size='4',
            color='Blue',
            quantity=2,
        )
        StockVariant.objects.create(
            product=unknown_product,
            size='6',
            color='Red',
            quantity=None,
        )

        response = self.client.get(reverse('manage_dashboard'), self.date_filter)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['customer_count'], 1)
        self.assertEqual(response.context['trader_count'], 1)
        self.assertEqual(response.context['low_stock_product_count'], 1)
        self.assertEqual(
            [variant.product.name for variant in response.context['low_stock_variants']],
            ['Known stock product'],
        )

    def test_order_csv_export_excludes_customer_personal_information(self):
        self.create_purchase_order('CSV private customer')
        url = reverse('manage_dashboard')
        response = self.client.get(url, {
            **self.date_filter,
            'export': 'orders',
        })

        self.assertEqual(response.status_code, 200)
        csv_content = b''.join(response.streaming_content).decode('utf-8-sig')
        self.assertIn('رقم الطلب', csv_content)
        self.assertNotIn('CSV private customer', csv_content)
        self.assertNotIn('01012345678', csv_content)
        self.assertNotIn('Private customer address', csv_content)
