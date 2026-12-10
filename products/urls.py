from django.urls import path
from django.contrib.auth.views import LogoutView
from . import views

urlpatterns = [
    path('stored-media/<path:name>', views.stored_media, name='stored_media'),
    path('set-language/', views.set_language, name='set_language'),

    # الصفحة الرئيسية
    path('', views.home, name='home'),

    # أقسام الأولادي والبناتي
    path('boys/', views.product_list, {'gender': 'BOYS'}, name='boys'),
    path('girls/', views.product_list, {'gender': 'GIRLS'}, name='girls'),

    # جميع المنتجات
    path('products/', views.product_list, name='product_list'),

    # تفاصيل المنتج
    path('products/<int:id>/', views.product_detail, name='product_detail'),

    # الطلبات
    path('order/<int:id>/', views.create_order, name='create_order'),
    path('cart/', views.cart, name='cart'),
    path('cart/add/<int:id>/', views.add_to_cart, name='add_to_cart'),
    path('cart/items/<str:line_id>/', views.update_cart_item, name='update_cart_item'),
    path('cart/checkout/', views.checkout_cart, name='checkout_cart'),
    path('orders/', views.my_orders, name='my_orders'),
    path('orders/<int:id>/tracking/', views.order_tracking, name='order_tracking'),

    # التواصل
    path('contact/', views.contact, name='contact'),

    # تسجيل الدخول وإدارة المنتجات
    path('login/', views.CustomerLoginView.as_view(), name='login'),
    path('register/', views.register, name='register'),
    path('logout/', LogoutView.as_view(next_page='home'), name='logout'),
    path('manage/products/', views.manage_products, name='manage_products'),
    path('manage/orders/', views.manage_orders, name='manage_orders'),
    path('manage/dashboard/', views.manage_dashboard, name='manage_dashboard'),
    path('manage/orders/<int:id>/status/', views.update_order_status, name='update_order_status'),
    path('manage/purchase-orders/<int:id>/', views.update_purchase_order, name='update_purchase_order'),
    path('manage/products/add/', views.add_product, name='add_product'),
    path('manage/products/<int:id>/edit/', views.edit_product, name='edit_product'),
    path('manage/products/<int:id>/delete/', views.delete_product, name='delete_product'),
]