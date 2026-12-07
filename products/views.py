import hashlib
from decimal import Decimal
from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.shortcuts import redirect, render, get_object_or_404
from django.views.decorators.http import require_POST

from .models import Product, Order, CATEGORY_CHOICES
from .forms import (
    CartQuantityForm,
    CheckoutForm,
    CustomerLoginForm,
    OrderForm,
    ProductForm,
    ProductSelectionForm,
    OrderStatusForm,
    parse_product_options,
)


def staff_required(view_func):
    @login_required(login_url='login')
    @wraps(view_func)
    def check_staff(request, *args, **kwargs):
        if not request.user.is_staff:
            raise PermissionDenied
        return view_func(request, *args, **kwargs)

    return check_staff


# الصفحة الرئيسية
def home(request):
    return render(request, 'products/home.html')


class CustomerLoginView(LoginView):
    template_name = 'products/login.html'
    authentication_form = CustomerLoginForm
    redirect_authenticated_user = True


# عرض المنتجات حسب القسم والتصنيف
def product_list(request, gender=None):
    products = Product.objects.filter(available=True)

    if gender:
        products = products.filter(gender=gender)

    category = request.GET.get('category', '').strip()
    search_query = request.GET.get('q', '').strip()
    sort = request.GET.get('sort', 'newest')

    if category:
        products = products.filter(category=category)
    if search_query:
        from django.db.models import Q
        products = products.filter(Q(name__icontains=search_query) | Q(description__icontains=search_query))

    if sort == 'price_low':
        products = products.order_by('price', '-created_at')
    elif sort == 'price_high':
        products = products.order_by('-price', '-created_at')
    else:
        products = products.order_by('-created_at')

    context = {
        'products': products,
        'gender': gender,
        'categories': CATEGORY_CHOICES,
        'selected_category': category,
        'search_query': search_query,
        'selected_sort': sort,
    }

    return render(request, 'products/product_list.html', context)


# تفاصيل المنتج
def product_detail(request, id):
    product = get_object_or_404(
        Product,
        id=id,
        available=True
    )

    return render(request, 'products/product_detail.html', {
        'product': product,
        'selection_form': ProductSelectionForm(product),
    })


# إنشاء طلب جديد
def create_order(request, id):
    product = get_object_or_404(
        Product,
        id=id,
        available=True
    )

    if request.method == 'POST':
        form = OrderForm(product, request.POST)

        if form.is_valid():
            order = form.save(commit=False)
            order.product = product
            order.save()

            return render(
                request,
                'products/order_success.html',
                {
                    'orders': [order],
                    'customer_name': order.customer_name,
                    'address': order.address,
                }
            )
    else:
        form = OrderForm(product)

    return render(
        request,
        'products/order_form.html',
        {
            'form': form,
            'product': product
        }
    )


def _get_cart_items(request):
    cart = request.session.get('cart', {})
    if not isinstance(cart, dict):
        cart = {}
        request.session['cart'] = cart

    product_ids = [
        item.get('product_id')
        for item in cart.values()
        if isinstance(item, dict)
    ]
    products = Product.objects.filter(id__in=product_ids, available=True)
    products_by_id = {product.id: product for product in products}
    items = []
    cleaned_cart = {}
    total = Decimal('0.00')

    for line_id, saved_item in cart.items():
        if not isinstance(saved_item, dict):
            continue
        product = products_by_id.get(saved_item.get('product_id'))
        if product is None:
            continue

        quantity = saved_item.get('quantity', 1)
        age = saved_item.get('age')
        size = saved_item.get('size', '')
        color = saved_item.get('color', '')
        item_total = product.price * quantity
        item = {
            'key': line_id,
            'product': product,
            'age': age,
            'size': size,
            'color': color,
            'quantity': quantity,
            'total': item_total,
        }
        items.append(item)
        cleaned_cart[line_id] = saved_item
        total += item_total

    if cleaned_cart != cart:
        request.session['cart'] = cleaned_cart

    return items, total


@require_POST
def add_to_cart(request, id):
    product = get_object_or_404(Product, id=id, available=True)
    form = ProductSelectionForm(product, request.POST)
    if not form.is_valid():
        return render(request, 'products/product_detail.html', {
            'product': product,
            'selection_form': form,
        }, status=400)

    selection = form.cleaned_data
    identity = f"{product.id}:{selection['age']}:{selection['size']}:{selection['color']}"
    line_id = hashlib.sha256(identity.encode('utf-8')).hexdigest()[:24]
    cart = request.session.get('cart', {})
    if not isinstance(cart, dict):
        cart = {}

    current_quantity = cart.get(line_id, {}).get('quantity', 0)
    quantity = current_quantity + selection['quantity']
    if quantity > 99:
        messages.error(request, 'لا يمكن إضافة أكثر من 99 قطعة من نفس الاختيار.')
        return redirect('product_detail', id=product.id)

    cart[line_id] = {
        'product_id': product.id,
        'age': selection['age'],
        'size': selection['size'],
        'color': selection['color'],
        'quantity': quantity,
    }
    request.session['cart'] = cart
    messages.success(request, f'تمت إضافة «{product.name}» إلى سلة التسوق.')
    return redirect('cart')


def cart(request):
    items, total = _get_cart_items(request)
    return render(request, 'products/cart.html', {
        'items': items,
        'total': total,
        'item_count': sum(item['quantity'] for item in items),
    })


@require_POST
def update_cart_item(request, line_id):
    cart_items = request.session.get('cart', {})
    if not isinstance(cart_items, dict) or line_id not in cart_items:
        messages.error(request, 'لم يتم العثور على هذا المنتج في السلة.')
        return redirect('cart')

    if request.POST.get('action') == 'remove':
        del cart_items[line_id]
        request.session['cart'] = cart_items
        messages.success(request, 'تم حذف المنتج من السلة.')
        return redirect('cart')

    form = CartQuantityForm(request.POST)
    if form.is_valid():
        cart_items[line_id]['quantity'] = form.cleaned_data['quantity']
        request.session['cart'] = cart_items
        messages.success(request, 'تم تحديث الكمية.')
    else:
        messages.error(request, 'الكمية يجب أن تكون من 1 إلى 99.')
    return redirect('cart')


def checkout_cart(request):
    items, total = _get_cart_items(request)
    if not items:
        messages.info(request, 'سلة التسوق فارغة.')
        return redirect('cart')

    if request.method == 'POST':
        form = CheckoutForm(request.POST)
        if form.is_valid():
            invalid_selection = any(
                item['age'] not in range(19)
                or item['size'] not in parse_product_options(item['product'].sizes)
                or item['color'] not in parse_product_options(item['product'].colors)
                for item in items
            )
            if invalid_selection:
                messages.error(request, 'تغيرت خيارات أحد المنتجات. راجع اختياراتك في السلة.')
                return redirect('cart')

            customer = form.cleaned_data
            with transaction.atomic():
                orders = [
                    Order.objects.create(
                        customer_name=customer['customer_name'],
                        phone=customer['phone'],
                        address=customer['address'],
                        product=item['product'],
                        quantity=item['quantity'],
                        age=item['age'],
                        size=item['size'],
                        color=item['color'],
                    )
                    for item in items
                ]

            request.session['cart'] = {}
            return render(request, 'products/order_success.html', {
                'orders': orders,
                'customer_name': customer['customer_name'],
                'address': customer['address'],
                'total': total,
            })
    else:
        form = CheckoutForm()

    return render(request, 'products/checkout.html', {
        'form': form,
        'items': items,
        'total': total,
    })


# صفحة التواصل
def contact(request):
    return render(request, 'products/contact.html')


@staff_required
def manage_products(request):
    products = Product.objects.order_by('-created_at')
    return render(request, 'products/manage_products.html', {
        'products': products,
        'product_count': products.count(),
        'available_count': products.filter(available=True).count(),
    })


@staff_required
def manage_orders(request):
    orders = Order.objects.select_related('product').order_by('-created_at')
    status = request.GET.get('status', '').strip()
    search_query = request.GET.get('q', '').strip()
    if status in dict(Order.STATUS_CHOICES):
        orders = orders.filter(status=status)
    if search_query:
        from django.db.models import Q
        orders = orders.filter(
            Q(customer_name__icontains=search_query)
            | Q(phone__icontains=search_query)
            | Q(product__name__icontains=search_query)
        )
    stats = {
        'total': Order.objects.count(),
        'pending': Order.objects.filter(status='PENDING').count(),
        'preparing': Order.objects.filter(status='PREPARING').count(),
        'delivered': Order.objects.filter(status='DELIVERED').count(),
    }
    orders = list(orders)
    for order in orders:
        order.status_form = OrderStatusForm(instance=order)
    return render(request, 'products/manage_orders.html', {
        'orders': orders,
        'stats': stats,
        'status_choices': Order.STATUS_CHOICES,
        'selected_status': status,
        'search_query': search_query,
    })


@staff_required
@require_POST
def update_order_status(request, id):
    order = get_object_or_404(Order, id=id)
    form = OrderStatusForm(request.POST, instance=order)
    if form.is_valid():
        form.save()
        messages.success(request, f'تم تحديث حالة الطلب رقم {order.id}.')
    else:
        messages.error(request, 'تعذر تحديث حالة الطلب. حاول مرة أخرى.')
    return redirect('manage_orders')


@staff_required
def add_product(request):
    if request.method == 'POST':
        form = ProductForm(request.POST, request.FILES)
        if form.is_valid():
            product = form.save()
            messages.success(request, f'تمت إضافة المنتج «{product.name}» بنجاح.')
            return redirect('manage_products')
    else:
        form = ProductForm()

    return render(request, 'products/product_form.html', {
        'form': form,
        'page_title': 'إضافة منتج جديد',
        'submit_label': 'حفظ المنتج',
    })


@staff_required
def edit_product(request, id):
    product = get_object_or_404(Product, id=id)
    if request.method == 'POST':
        form = ProductForm(request.POST, request.FILES, instance=product)
        if form.is_valid():
            form.save()
            messages.success(request, f'تم تحديث المنتج «{product.name}» بنجاح.')
            return redirect('manage_products')
    else:
        form = ProductForm(instance=product)

    return render(request, 'products/product_form.html', {
        'form': form,
        'product': product,
        'page_title': 'تعديل المنتج',
        'submit_label': 'حفظ التعديلات',
    })


@staff_required
@require_POST
def delete_product(request, id):
    product = get_object_or_404(Product, id=id)
    name = product.name
    product.delete()
    messages.success(request, f'تم حذف المنتج «{name}».')
    return redirect('manage_products')