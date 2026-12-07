from django import forms
from django.contrib.auth.forms import AuthenticationForm
from .models import Order, Product


AGE_CHOICES = [('', 'اختر العمر')] + [
    (str(age), f'{age} سنة') for age in range(0, 19)
]


def parse_product_options(value):
    return [option.strip() for option in value.replace('،', ',').split(',') if option.strip()]


def product_option_choices(value):
    return [('', 'اختر'), *((option, option) for option in parse_product_options(value))]


class CustomerLoginForm(AuthenticationForm):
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


class ProductForm(forms.ModelForm):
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
        label='اسم التاجر',
        max_length=200,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'اكتب اسم التاجر',
        }),
    )
    phone = forms.CharField(
        label='رقم التليفون',
        max_length=20,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'اكتب رقم التليفون',
        }),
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

    def clean_phone(self):
        phone = self.cleaned_data['phone'].strip()
        if len(phone) < 8:
            raise forms.ValidationError('من فضلك أدخل رقم تليفون صحيح.')
        return phone


class CartQuantityForm(forms.Form):
    quantity = forms.IntegerField(min_value=1, max_value=99)


class OrderForm(forms.ModelForm):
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
            'address',
            'age',
            'color',
            'size',
            'quantity',
        ]

        labels = {
            'customer_name': 'اسم التاجر',
            'phone': 'رقم التليفون',
            'address': 'عنوان التوصيل',
        }

        widgets = {
            'customer_name': forms.TextInput(attrs={
                'placeholder': 'اكتب اسم التاجر',
                'class': 'form-control'
            }),
            'phone': forms.TextInput(attrs={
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


class OrderStatusForm(forms.ModelForm):
    class Meta:
        model = Order
        fields = ['status']
        widgets = {
            'status': forms.Select(attrs={'class': 'status-select'}),
        }
