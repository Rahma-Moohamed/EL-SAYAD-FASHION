from .cart import get_cart_item_count


def language_context(request):
    language = request.session.get('language', 'ar')
    if language not in {'ar', 'en'}:
        language = 'ar'
    return {
        'current_language': language,
    }


def cart_context(request):
    return {
        'cart_item_count': get_cart_item_count(request),
    }
