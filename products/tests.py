from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import Order, Product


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

    def test_product_management_is_staff_only(self):
        dashboard_url = reverse('manage_products')
        response = self.client.get(dashboard_url)
        self.assertRedirects(response, f'{reverse("login")}?next={dashboard_url}')

        self.client.force_login(self.customer)
        self.assertEqual(self.client.get(dashboard_url).status_code, 403)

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

    def test_customer_order_requires_and_saves_delivery_address(self):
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
        self.assertContains(form_response, 'عنوان التوصيل')
        self.assertContains(form_response, 'name="address"')

        order_data = {
            'customer_name': 'Test customer',
            'phone': '01012345678',
            'quantity': '2',
            'age': '8',
            'color': 'Blue',
            'size': '6',
        }

        response = self.client.post(order_url, order_data)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Order.objects.exists())

        order_data['address'] = '12 Market Street, Cairo'
        response = self.client.post(order_url, order_data)
        self.assertEqual(response.status_code, 200)
        order = Order.objects.get()
        self.assertEqual(order.address, '12 Market Street, Cairo')
        self.assertEqual(order.age, 8)
        self.assertEqual(order.color, 'Blue')
        self.assertEqual(order.size, '6')
        self.assertContains(response, '12 Market Street, Cairo')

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
        self.assertContains(response, '370.00 جنيه')
        self.assertEqual(self.client.session.get('cart'), {})
