from django import forms
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm

from .models import Order, Product, PurchaseOrder


AGE_CHOICES = [('', 'اختر العمر')] + [
    (str(age), f'{age} سنة') for age in range(0, 19)
]


def parse_product_options(value):
    return [option.strip() for option in value.replace('،', ',').split(',') if option.strip()]


def product_option_choices(value):
    return [('', 'اختر'), *((option, option) for option in parse_product_options(value))]


class CustomerLoginForm(AuthenticationForm):
    error_messages = {
        **AuthenticationForm.error_messages,
        'invalid_login': 'اسم المستخدم أو كلمة المرور غير صحيحة.',
        'inactive': 'هذا الحساب غير نشط.',
    }

    username = forms.CharField(
        label='اسم المستخدم',
        widget=forms.TextInput(attrs={
            'autocomplete': 'username',
            'placeholder': 'اسم المستخدم',
        }),
    )
    password = forms.CharField(
        label='كلمة المرور',
        strip=False,
        widget=forms.PasswordInput(attrs={
            'autocomplete': 'current-password',
            'placeholder': 'كلمة المرور',
        }),
    )


class CustomerRegistrationForm(UserCreationForm):
    error_messages = {
        **UserCreationForm.error_messages,
        'password_mismatch': 'كلمتا المرور غير متطابقتين.',
    }
    username = forms.CharField(
        label='اسم المستخدم',
        error_messages={'unique': 'اسم المستخدم مستخدم بالفعل.'},
        widget=forms.TextInput(attrs={
            'autocomplete': 'username',
            'class': 'form-control',
        }),
    )
    email = forms.EmailField(
        label='البريد الإلكتروني (اختياري)',
        required=False,
        error_messages={'invalid': 'أدخل بريدًا إلكترونيًا صحيحًا.'},
        widget=forms.EmailInput(attrs={
            'autocomplete': 'email',
            'class': 'form-control',
        }),
    )
    password1 = forms.CharField(
        label='كلمة المرور',
        strip=False,
        widget=forms.PasswordInput(attrs={
            'autocomplete': 'new-password',
            'class': 'form-control',
        }),
    )
    password2 = forms.CharField(
        label='تأكيد كلمة المرور',
        strip=False,
        widget=forms.PasswordInput(attrs={
            'autocomplete': 'new-password',
            'class': 'form-control',
        }),
    )

    class Meta:
        model = get_user_model()
        fields = ('username', 'email')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['password1'].help_text = 'اختر كلمة مرور قوية وغير شائعة.'


class ProductForm(forms.ModelForm):
    def clean_image(self):
        image = self.cleaned_data.get('image')
        uploaded_image = self.files.get(self.add_prefix('image'))
        if uploaded_image and uploaded_image.size > settings.MAX_PRODUCT_IMAGE_SIZE:
            raise forms.ValidationError('حجم الصورة أكبر من الحد المسموح.')
        return image

    class Meta:
        model = Product
        fields = [
            'name',
            'description',
            'category',
            'gender',
            'price',
            'sizes',
            'colors',
            'image',
            'available',
        ]
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 4}),
            'category': forms.Select(attrs={'class': 'form-control'}),
            'gender': forms.Select(attrs={'class': 'form-control'}),
            'price': forms.NumberInput(attrs={'class': 'form-control', 'min': '0', 'step': '0.01'}),
            'sizes': forms.TextInput(attrs={'class': 'form-control'}),
            'colors': forms.TextInput(attrs={'class': 'form-control'}),
            'image': forms.ClearableFileInput(attrs={'class': 'form-control'}),
            'available': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }


class ProductSelectionForm(forms.Form):
    age = forms.TypedChoiceField(
        label='عمر الطفل',
        choices=AGE_CHOICES,
        coerce=int,
        widget=forms.Select(attrs={'class': 'form-control'}),
    )
    color = forms.ChoiceField(
        label='اللون',
        widget=forms.Select(attrs={'class': 'form-control'}),
    )
    size = forms.ChoiceField(
        label='المقاس',
        widget=forms.Select(attrs={'class': 'form-control'}),
    )
    quantity = forms.IntegerField(
        label='الكمية',
        min_value=1,
        max_value=99,
        initial=1,
        widget=forms.NumberInput(attrs={
            'class': 'form-control',
            'min': 1,
            'max': 99,
        }),
    )

    def __init__(self, product, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['color'].choices = product_option_choices(product.colors)
        self.fields['size'].choices = product_option_choices(product.sizes)


class CheckoutForm(forms.Form):
    customer_name = forms.CharField(
        label='الاسم الكامل',
        max_length=200,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'autocomplete': 'name',
            'placeholder': 'اكتب الاسم بالكامل',
        }),
    )
    phone = forms.CharField(
        label='رقم التليفون',
        max_length=20,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'autocomplete': 'tel',
            'inputmode': 'tel',
            'placeholder': 'اكتب رقم التليفون',
        }),
    )
    governorate = forms.CharField(
        label='المحافظة',
        max_length=100,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'autocomplete': 'address-level1',
        }),
    )
    area = forms.CharField(
        label='المنطقة',
        max_length=100,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'autocomplete': 'address-level2',
        }),
    )
    address = forms.CharField(
        label='العنوان التفصيلي',
        max_length=255,
        widget=forms.Textarea(attrs={
            'rows': 3,
            'placeholder': 'اكتب المحافظة والمدينة والشارع ورقم المبنى',
            'class': 'form-control',
        }),
    )

    def clean_phone(self):
        phone = self.cleaned_data['phone'].strip()
        if len(phone) < 8:
            raise forms.ValidationError('من فضلك أدخل رقم تليفون صحيح.')
        return phone

    def clean_governorate(self):
        return self.cleaned_data['governorate'].strip()

    def clean_area(self):
        return self.cleaned_data['area'].strip()


class CartQuantityForm(forms.Form):
    quantity = forms.IntegerField(min_value=1, max_value=99)


class OrderForm(forms.ModelForm):
    governorate = forms.CharField(
        label='المحافظة',
        max_length=100,
        widget=forms.TextInput(attrs={'class': 'form-control'}),
    )
    area = forms.CharField(
        label='المنطقة',
        max_length=100,
        widget=forms.TextInput(attrs={'class': 'form-control'}),
    )
    age = forms.TypedChoiceField(
        label='عمر الطفل',
        choices=AGE_CHOICES,
        coerce=int,
        widget=forms.Select(attrs={'class': 'form-control'}),
    )
    color = forms.ChoiceField(
        label='اللون',
        widget=forms.Select(attrs={'class': 'form-control'}),
    )
    size = forms.ChoiceField(
        label='المقاس',
        widget=forms.Select(attrs={'class': 'form-control'}),
    )
    address = forms.CharField(
        label='عنوان التوصيل',
        max_length=255,
        widget=forms.Textarea(attrs={
            'rows': 3,
            'placeholder': 'اكتب المحافظة والمدينة والشارع ورقم المبنى',
            'class': 'form-control',
        }),
    )

    quantity = forms.IntegerField(
        min_value=1,
        max_value=99,
        label="الكمية المطلوبة",
        widget=forms.NumberInput(attrs={
            'min': 1,
            'placeholder': 'اكتب الكمية المطلوبة',
            'class': 'form-control'
        })
    )

    class Meta:
        model = Order
        fields = [
            'customer_name',
            'phone',
            'governorate',
            'area',
            'address',
            'age',
            'color',
            'size',
            'quantity',
        ]

        labels = {
            'customer_name': 'الاسم الكامل',
            'phone': 'رقم التليفون',
            'address': 'العنوان التفصيلي',
        }

        widgets = {
            'customer_name': forms.TextInput(attrs={
                'autocomplete': 'name',
                'placeholder': 'اكتب الاسم بالكامل',
                'class': 'form-control'
            }),
            'phone': forms.TextInput(attrs={
                'autocomplete': 'tel',
                'inputmode': 'tel',
                'placeholder': 'اكتب رقم التليفون',
                'class': 'form-control'
            }),
        }

    def __init__(self, product, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['color'].choices = product_option_choices(product.colors)
        self.fields['size'].choices = product_option_choices(product.sizes)

    def clean_phone(self):
        phone = self.cleaned_data['phone'].strip()

        if len(phone) < 8:
            raise forms.ValidationError(
                'من فضلك أدخل رقم تليفون صحيح.'
            )

        return phone


class PurchaseOrderOperationsForm(forms.ModelForm):
    shipping_cost = forms.DecimalField(
        label='تكلفة الشحن',
        required=False,
        min_value=0,
        max_digits=10,
        decimal_places=2,
        widget=forms.NumberInput(attrs={
            'class': 'form-control',
            'min': '0',
            'step': '0.01',
        }),
    )

    class Meta:
        model = PurchaseOrder
        fields = [
            'shipping_cost',
            'shipping_company',
            'tracking_number',
            'shipment_status',
            'payment_status',
        ]
        widgets = {
            'shipping_company': forms.TextInput(attrs={'class': 'form-control'}),
            'tracking_number': forms.TextInput(attrs={'class': 'form-control'}),
            'shipment_status': forms.Select(attrs={'class': 'form-control'}),
            'payment_status': forms.Select(attrs={'class': 'form-control'}),
        }


class DashboardFilterForm(forms.Form):
    start_date = forms.DateField(
        label='من تاريخ',
        input_formats=['%Y-%m-%d'],
        widget=forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
    )
    end_date = forms.DateField(
        label='إلى تاريخ',
        input_formats=['%Y-%m-%d'],
        widget=forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
    )
    status = forms.ChoiceField(
        label='حالة الطلب',
        required=False,
        choices=[('', 'كل الحالات'), *PurchaseOrder.STATUS_CHOICES],
        widget=forms.Select(attrs={'class': 'form-control'}),
    )

    def clean(self):
        cleaned_data = super().clean()
        start_date = cleaned_data.get('start_date')
        end_date = cleaned_data.get('end_date')
        if start_date and end_date and start_date > end_date:
            self.add_error('end_date', 'يجب أن يكون تاريخ النهاية بعد تاريخ البداية.')
        return cleaned_data


class OrderStatusForm(forms.ModelForm):
    class Meta:
        model = Order
        fields = ['status']
        widgets = {
            'status': forms.Select(attrs={'class': 'status-select'}),
        }
