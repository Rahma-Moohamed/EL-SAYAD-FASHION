from decimal import Decimal

from .models import Product


def _iter_cart_entries(cart):
    if not isinstance(cart, dict):
        return []
    return [
        (line_id, saved_item)
        for line_id, saved_item in cart.items()
        if isinstance(saved_item, dict)
    ]


def _normalize_product_id(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value > 0 else None
    if isinstance(value, str) and value.isdigit():
        parsed = int(value)
        return parsed if parsed > 0 else None
    return None


def _normalize_quantity(value):
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        return None
    return value


def _load_available_products(entries, *, ids_only=False):
    product_ids = {
        product_id
        for _, saved_item in entries
        if (product_id := _normalize_product_id(saved_item.get('product_id'))) is not None
    }
    if not product_ids:
        return set() if ids_only else {}
    queryset = Product.objects.filter(id__in=product_ids, available=True)
    if ids_only:
        return set(queryset.values_list('id', flat=True))
    return {product.id: product for product in queryset}


def get_cart_items(request):
    """Return resolved cart items and subtotal for available products in the session."""
    cart = request.session.get('cart', {})
    if not isinstance(cart, dict):
        cart = {}
        request.session['cart'] = cart

    entries = _iter_cart_entries(cart)
    products_by_id = _load_available_products(entries)
    items = []
    cleaned_cart = {}
    total = Decimal('0.00')

    for line_id, saved_item in entries:
        product_id = _normalize_product_id(saved_item.get('product_id'))
        product = products_by_id.get(product_id) if product_id is not None else None
        if product is None:
            continue
        quantity = _normalize_quantity(saved_item.get('quantity', 1))
        if quantity is None:
            continue

        item_total = product.price * quantity
        items.append({
            'key': line_id,
            'product': product,
            'age': saved_item.get('age'),
            'size': saved_item.get('size', ''),
            'color': saved_item.get('color', ''),
            'quantity': quantity,
            'total': item_total,
        })
        cleaned_cart[line_id] = saved_item
        total += item_total

    if cleaned_cart != cart:
        request.session['cart'] = cleaned_cart

    return items, total


def get_cart_item_count(request):
    """Return total quantity of available items currently in the session cart."""
    session = getattr(request, 'session', None)
    if session is None:
        return 0

    entries = _iter_cart_entries(session.get('cart'))
    if not entries:
        return 0

    available_ids = _load_available_products(entries, ids_only=True)
    total_count = 0
    for _, saved_item in entries:
        product_id = _normalize_product_id(saved_item.get('product_id'))
        if product_id not in available_ids:
            continue
        quantity = _normalize_quantity(saved_item.get('quantity', 1))
        if quantity is not None:
            total_count += quantity
    return total_count
