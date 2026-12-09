import csv
import hashlib
from datetime import datetime, time, timedelta
from decimal import Decimal
from functools import wraps
from zoneinfo import ZoneInfo

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.db.models.deletion import ProtectedError
from django.http import (
    HttpResponse,
    HttpResponseBadRequest,
    HttpResponseForbidden,
    StreamingHttpResponse,
)
from django.shortcuts import redirect, render, get_object_or_404
from django.utils import timezone
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from .models import (
    CustomerProfile,
    PaymentTransaction,
    Product,
    PurchaseOrder,
    Order,
    StockVariant,
    StoredMedia,
    CATEGORY_CHOICES,
)
from .forms import (
    CartQuantityForm,
    CheckoutForm,
    CustomerLoginForm,
    CustomerRegistrationForm,
    DashboardFilterForm,
    OrderForm,
    ProductForm,
    ProductSelectionForm,
    PurchaseOrderOperationsForm,
    OrderStatusForm,
    parse_product_options,
)


REPORTING_TIME_ZONE = ZoneInfo('Africa/Cairo')
SHIPMENT_PROGRESS = (
    ('UNFULFILLED', 'بانتظار الشحن'),
    ('SHIPPED', 'تم الشحن'),
    ('IN_TRANSIT', 'في الطريق'),
    ('DELIVERED', 'تم التسليم'),
)


class _CsvEcho:
    def write(self, value):
        return value


def _csv_download(filename, rows):
    writer = csv.writer(_CsvEcho())

    def stream():
        yield '\ufeff'
        for row in rows:
            yield writer.writerow(row)

    response = StreamingHttpResponse(stream(), content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response


@require_GET
def stored_media(request, name):
    media = get_object_or_404(StoredMedia, pk=name)
    response = HttpResponse(bytes(media.content), content_type=media.content_type)
    response['Cache-Control'] = 'public, max-age=86400'
    response['X-Content-Type-Options'] = 'nosniff'
    return response


def staff_permission_required(permission):
    def decorator(view_func):
        @login_required(login_url='login')
        @wraps(view_func)
        def check_permission(request, *args, **kwargs):
            if not request.user.is_staff or not request.user.has_perm(permission):
                raise PermissionDenied
            return view_func(request, *args, **kwargs)

        return check_permission

    return decorator


@login_required(login_url='login')
@require_GET
def my_orders(request):
    orders = PurchaseOrder.objects.filter(user=request.user).prefetch_related(
        'lines__product'
    ).order_by('-created_at')
    return render(request, 'products/customer_orders.html', {
        'orders': orders,
    })


@login_required(login_url='login')
@require_GET
def order_tracking(request, id):
    order = get_object_or_404(
        PurchaseOrder.objects.filter(user=request.user).prefetch_related(
            'lines__product',
        ),
        pk=id,
    )
    current_step = next(
        (index for index, (status, _) in enumerate(SHIPMENT_PROGRESS)
         if status == order.shipment_status),
        None,
    )
    shipment_steps = [
        {
            'label': label,
            'state': (
                'complete' if current_step is not None and index < current_step
                else 'current' if index == current_step
                else 'upcoming'
            ),
        }
        for index, (_, label) in enumerate(SHIPMENT_PROGRESS)
    ]
    return render(request, 'products/order_tracking.html', {
        'order': order,
        'shipment_steps': shipment_steps,
        'is_exceptional_shipment_status': current_step is None,
    })


@require_GET
def home(request):
    return render(request, 'products/home.html')


class CustomerLoginView(LoginView):
    template_name = 'products/login.html'
    authentication_form = CustomerLoginForm
    redirect_authenticated_user = True


@require_http_methods(['GET', 'POST'])
def register(request):
    if request.user.is_authenticated:
        return redirect('my_orders')

    form = CustomerRegistrationForm(
        data=request.POST if request.method == 'POST' else None,
    )
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(
            request,
            'تم إنشاء الحساب بنجاح. سجّل الدخول لمتابعة طلباتك.',
        )
        return redirect('login')

    return render(request, 'products/register.html', {'form': form})


# عرض المنتجات حسب القسم والتصنيف
@require_GET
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
@require_GET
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
@require_http_methods(['GET', 'POST'])
def create_order(request, id):
    product = get_object_or_404(
        Product,
        id=id,
        available=True
    )

    if request.method == 'POST':
        form = OrderForm(product, request.POST)

        if form.is_valid():
            customer_order = form.cleaned_data
            with transaction.atomic():
                purchase_order = PurchaseOrder.objects.create(
                    customer_name=customer_order['customer_name'],
                    user=request.user if request.user.is_authenticated else None,
                    phone=customer_order['phone'],
                    governorate=customer_order['governorate'],
                    area=customer_order['area'],
                    address=customer_order['address'],
                    payment_method='COD',
                )
                order = form.save(commit=False)
                order.product = product
                order.purchase_order = purchase_order
                order.unit_price = product.price
                order.user = purchase_order.user
                order.save()

            return render(
                request,
                'products/order_success.html',
                {
                    'orders': [order],
                    'customer_name': order.customer_name,
                    'address': order.address,
                    'purchase_order': purchase_order,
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


@require_GET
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


@require_http_methods(['GET', 'POST'])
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
                purchase_order = PurchaseOrder.objects.create(
                    customer_name=customer['customer_name'],
                    user=request.user if request.user.is_authenticated else None,
                    phone=customer['phone'],
                    governorate=customer['governorate'],
                    area=customer['area'],
                    address=customer['address'],
                    payment_method='COD',
                )
                orders = [
                    Order.objects.create(
                        customer_name=customer['customer_name'],
                        phone=customer['phone'],
                        address=customer['address'],
                        purchase_order=purchase_order,
                        unit_price=item['product'].price,
                        product=item['product'],
                        quantity=item['quantity'],
                        age=item['age'],
                        size=item['size'],
                        color=item['color'],
                        user=request.user if request.user.is_authenticated else None,
                    )
                    for item in items
                ]

            request.session['cart'] = {}
            return render(request, 'products/order_success.html', {
                'orders': orders,
                'customer_name': customer['customer_name'],
                'address': customer['address'],
                'total': total,
                'purchase_order': purchase_order,
            })
    else:
        form = CheckoutForm()

    return render(request, 'products/checkout.html', {
        'form': form,
        'items': items,
        'total': total,
    })


# صفحة التواصل
@require_GET
def contact(request):
    return render(request, 'products/contact.html')


@staff_permission_required('products.view_purchaseorder')
@require_GET
def manage_dashboard(request):
    today = timezone.now().astimezone(REPORTING_TIME_ZONE).date()
    filter_data = request.GET.copy()
    if not filter_data:
        filter_data = {
            'start_date': today.replace(day=1).isoformat(),
            'end_date': today.isoformat(),
        }

    filter_form = DashboardFilterForm(filter_data)
    if not filter_form.is_valid():
        return render(
            request,
            'products/manage_dashboard.html',
            {'filter_form': filter_form},
            status=400,
        )

    start_date = filter_form.cleaned_data['start_date']
    end_date = filter_form.cleaned_data['end_date']
    status_filter = filter_form.cleaned_data['status']
    start_at = datetime.combine(start_date, time.min, tzinfo=REPORTING_TIME_ZONE)
    end_at = datetime.combine(end_date + timedelta(days=1), time.min, tzinfo=REPORTING_TIME_ZONE)
    period_orders = PurchaseOrder.objects.filter(
        created_at__gte=start_at,
        created_at__lt=end_at,
    )
    filtered_orders = period_orders
    if status_filter:
        filtered_orders = filtered_orders.filter(status=status_filter)

    export = request.GET.get('export', '')
    if export == 'orders':
        order_status_labels = dict(PurchaseOrder.STATUS_CHOICES)
        shipment_status_labels = dict(PurchaseOrder.SHIPMENT_STATUS_CHOICES)

        def order_rows():
            yield ['رقم الطلب', 'تاريخ الطلب (القاهرة)', 'حالة الطلب', 'حالة الشحنة', 'طريقة الدفع', 'حالة الدفع', 'تكلفة الشحن']
            for purchase_order in filtered_orders.order_by('created_at').iterator():
                yield [
                    purchase_order.id,
                    purchase_order.created_at.astimezone(REPORTING_TIME_ZONE).isoformat(),
                    order_status_labels.get(purchase_order.status, purchase_order.status),
                    shipment_status_labels.get(
                        purchase_order.shipment_status,
                        purchase_order.shipment_status,
                    ),
                    purchase_order.get_payment_method_display(),
                    purchase_order.get_payment_status_display(),
                    '' if purchase_order.shipping_cost is None else purchase_order.shipping_cost,
                ]

        return _csv_download('orders-report.csv', order_rows())

    if export == 'sales':
        if not request.user.has_perm('products.view_paymenttransaction'):
            return HttpResponseForbidden('You do not have permission to export payment reports.')

        sales_transactions = PaymentTransaction.objects.filter(
            created_at__gte=start_at,
            created_at__lt=end_at,
        )
        if status_filter:
            sales_transactions = sales_transactions.filter(
                purchase_order__status=status_filter,
            )

        def sales_rows():
            yield ['تاريخ العملية (القاهرة)', 'رقم الطلب', 'نوع العملية', 'طريقة الدفع', 'المبلغ']
            for payment in sales_transactions.order_by('created_at').iterator():
                yield [
                    payment.created_at.astimezone(REPORTING_TIME_ZONE).isoformat(),
                    payment.purchase_order_id,
                    payment.get_transaction_type_display(),
                    payment.get_payment_method_display(),
                    payment.amount,
                ]

        return _csv_download('sales-report.csv', sales_rows())

    if export:
        return HttpResponseBadRequest('Unknown report export.')

    status_counts = filtered_orders.aggregate(
        total=Count('id'),
        pending=Count('id', filter=Q(status='PENDING')),
        delivered=Count('id', filter=Q(status='DELIVERED')),
        cancelled=Count('id', filter=Q(status='CANCELLED')),
    )
    today_start = datetime.combine(today, time.min, tzinfo=REPORTING_TIME_ZONE)
    tomorrow_start = datetime.combine(today + timedelta(days=1), time.min, tzinfo=REPORTING_TIME_ZONE)
    todays_orders = PurchaseOrder.objects.filter(
        created_at__gte=today_start,
        created_at__lt=tomorrow_start,
    ).count()

    can_view_sales = request.user.has_perm('products.view_paymenttransaction')
    if can_view_sales:
        sales_transactions = PaymentTransaction.objects.filter(
            created_at__gte=start_at,
            created_at__lt=end_at,
        )
        if status_filter:
            sales_transactions = sales_transactions.filter(
                purchase_order__status=status_filter,
            )
        sales_totals = sales_transactions.aggregate(
            collected=Sum('amount', filter=Q(transaction_type='PAYMENT')),
            refunded=Sum('amount', filter=Q(transaction_type='REFUND')),
        )
        collected = sales_totals['collected'] or Decimal('0.00')
        refunded = sales_totals['refunded'] or Decimal('0.00')
        net_sales = collected - refunded
    else:
        collected = None
        refunded = None
        net_sales = None

    can_view_customers = request.user.has_perm('products.view_customerprofile')
    if can_view_customers:
        profiles = CustomerProfile.objects.filter(
            user__is_active=True,
            user__is_staff=False,
            user__is_superuser=False,
        )
        customer_count = profiles.filter(account_type='CUSTOMER').count()
        trader_count = profiles.filter(account_type='TRADER').count()
    else:
        customer_count = None
        trader_count = None

    can_view_inventory = (
        request.user.has_perm('products.view_stockvariant')
        and request.user.has_perm('products.view_product')
    )
    if can_view_inventory:
        low_stock_variants = StockVariant.objects.filter(
            quantity__isnull=False,
            quantity__lte=settings.LOW_STOCK_THRESHOLD,
        ).select_related('product').order_by('quantity', 'product__name', 'size', 'color')
        low_stock_product_count = low_stock_variants.values('product_id').distinct().count()
        low_stock_variants = low_stock_variants[:20]
    else:
        low_stock_product_count = None
        low_stock_variants = ()

    can_view_product_sales = request.user.has_perm('products.view_order')
    if can_view_product_sales:
        eligible_orders = filtered_orders.exclude(
            status='CANCELLED',
        ).exclude(
            shipment_status='RETURNED',
        )
        best_sellers = Order.objects.filter(
            Q(purchase_order__in=eligible_orders)
            | Q(
                purchase_order__isnull=True,
                created_at__gte=start_at,
                created_at__lt=end_at,
            ),
        ).exclude(
            status='CANCELLED',
        ).values(
            'product__name',
        ).annotate(
            units=Sum('quantity'),
        ).order_by('-units', 'product__name')[:10]
    else:
        best_sellers = ()

    returned_orders = filtered_orders.filter(shipment_status='RETURNED').count()
    recent_orders = filtered_orders.order_by('-created_at')[:20]
    return render(request, 'products/manage_dashboard.html', {
        'filter_form': filter_form,
        'start_date': start_date,
        'end_date': end_date,
        'status_counts': status_counts,
        'todays_orders': todays_orders,
        'collected': collected,
        'refunded': refunded,
        'net_sales': net_sales,
        'can_view_sales': can_view_sales,
        'customer_count': customer_count,
        'trader_count': trader_count,
        'can_view_customers': can_view_customers,
        'low_stock_product_count': low_stock_product_count,
        'low_stock_variants': low_stock_variants,
        'can_view_inventory': can_view_inventory,
        'best_sellers': best_sellers,
        'can_view_product_sales': can_view_product_sales,
        'returned_orders': returned_orders,
        'recent_orders': recent_orders,
        'low_stock_threshold': settings.LOW_STOCK_THRESHOLD,
        'can_export_sales': can_view_sales,
    })


@staff_permission_required('products.view_product')
@require_GET
def manage_products(request):
    products = Product.objects.order_by('-created_at')
    return render(request, 'products/manage_products.html', {
        'products': products,
        'product_count': products.count(),
        'available_count': products.filter(available=True).count(),
    })


@staff_permission_required('products.view_order')
@require_GET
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
    purchase_orders = PurchaseOrder.objects.filter(
        lines__in=orders,
    ).distinct().prefetch_related('lines__product').order_by('-created_at')
    for purchase_order in purchase_orders:
        purchase_order.operations_form = PurchaseOrderOperationsForm(
            instance=purchase_order,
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
        'purchase_orders': purchase_orders,
        'can_change_purchase_orders': request.user.has_perm(
            'products.change_purchaseorder'
        ),
        'stats': stats,
        'status_choices': Order.STATUS_CHOICES,
        'selected_status': status,
        'search_query': search_query,
    })


@staff_permission_required('products.change_purchaseorder')
@require_POST
def update_purchase_order(request, id):
    purchase_order = get_object_or_404(PurchaseOrder, id=id)
    form = PurchaseOrderOperationsForm(request.POST, instance=purchase_order)
    if form.is_valid():
        form.save()
        messages.success(request, f'تم تحديث بيانات الشحنة والدفع للطلب رقم {purchase_order.id}.')
    else:
        messages.error(request, 'تعذر تحديث بيانات الشحنة أو الدفع. راجع القيم المدخلة.')
    return redirect('manage_orders')


@staff_permission_required('products.change_order')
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


@staff_permission_required('products.add_product')
@require_http_methods(['GET', 'POST'])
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


@staff_permission_required('products.change_product')
@require_http_methods(['GET', 'POST'])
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


@staff_permission_required('products.delete_product')
@require_POST
def delete_product(request, id):
    product = get_object_or_404(Product, id=id)
    name = product.name
    try:
        product.delete()
    except ProtectedError:
        messages.error(
            request,
            'لا يمكن حذف منتج مرتبط بطلبات سابقة. يمكنك إيقاف إتاحته للبيع بدلاً من ذلك.',
        )
    else:
        messages.success(request, f'تم حذف المنتج «{name}».')
    return redirect('manage_products')