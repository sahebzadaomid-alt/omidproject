from datetime import timedelta
from django import forms
from django.contrib.auth.forms import AuthenticationForm
from django.utils import timezone
from .models import Product, Sale, ShopSetting, LoginGuard

MAX_TRIES = 5


class ProductForm(forms.ModelForm):
    class Meta:
        model = Product
        fields = ['name', 'code', 'cost', 'price', 'stock']
        widgets = {
            'name': forms.TextInput(attrs={'autocomplete': 'off', 'autofocus': True}),
            'code': forms.TextInput(attrs={'autocomplete': 'off'}),
            'cost': forms.TextInput(attrs={'inputmode': 'numeric', 'autocomplete': 'off'}),
            'price': forms.TextInput(attrs={'inputmode': 'numeric', 'autocomplete': 'off'}),
            'stock': forms.TextInput(attrs={'inputmode': 'numeric', 'autocomplete': 'off'}),
        }


class ShopSettingForm(forms.ModelForm):
    class Meta:
        model = ShopSetting
        fields = ['shop_name', 'show_name', 'name_size', 'logo', 'logo_height',
                  'slogan', 'work_time', 'footer']
        widgets = {'footer': forms.Textarea(attrs={'rows': 4})}


def _lock_message(guard):
    secs = max(int((guard.locked_until - timezone.now()).total_seconds()) + 1, 1)
    return f'حساب قفل است. {secs // 60} دقیقه و {secs % 60} ثانیه دیگر دوباره تلاش کنید.'


class GuardedAuthForm(AuthenticationForm):
    def clean(self):
        key = (self.data.get('username') or '').strip().lower()
        guard = LoginGuard.objects.filter(username=key).first()

        if guard and guard.locked_until and guard.locked_until > timezone.now():
            raise forms.ValidationError(_lock_message(guard))

        try:
            data = super().clean()
        except forms.ValidationError:
            if key:
                guard, _ = LoginGuard.objects.get_or_create(username=key)
                guard.fails += 1
                if guard.fails >= MAX_TRIES:
                    guard.lock_count += 1
                    minutes = 1 + 2 * (guard.lock_count - 1)
                    guard.locked_until = timezone.now() + timedelta(minutes=minutes)
                    guard.save()
                    raise forms.ValidationError(_lock_message(guard))
                guard.save()
                left = MAX_TRIES - guard.fails
                raise forms.ValidationError(
                    f'نام کاربری یا رمز عبور اشتباه است. ({left} تلاش باقی مانده)')
            raise

        LoginGuard.objects.filter(username=key).delete()
        return data