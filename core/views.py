import json
from datetime import timedelta
from functools import wraps
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.contrib.auth import update_session_auth_hash
from django.contrib import messages
from django.db import transaction
from django.db.models import ProtectedError
from django.views.decorators.http import require_POST
from django.utils import timezone
from django.urls import reverse
from .forms import ProductForm, ShopSettingForm
from django.views.decorators.cache import never_cache
from .models import (
    Product, Invoice, InvoiceItem, ShopSetting, LoginGuard,
    Purchase, PurchaseItem,
)


# ------------------------------------------------------------
#  خانه (صفحه شروع با آیکون‌ها)
# ------------------------------------------------------------
@login_required
def home(request):
    return render(request, 'start.html')


# ------------------------------------------------------------
#  خلاصه روزانه (داشبورد با نمودار)
# ------------------------------------------------------------
@login_required
def daily_summary(request):
    now = timezone.localtime()
    today = now.date()
    start = today - timedelta(days=29)

    invoices = [
        i for i in Invoice.objects.prefetch_related('items')
        if timezone.localtime(i.date).date() >= start
    ]
    per_day = {start + timedelta(days=i): 0 for i in range(30)}
    for inv in invoices:
        d = timezone.localtime(inv.date).date()
        if d in per_day:
            per_day[d] += inv.total

    chart = [{'d': d.strftime('%m/%d'), 'v': v} for d, v in per_day.items()]

    today_total = per_day.get(today, 0)
    month_total = sum(per_day.values())
    today_count = sum(1 for i in invoices if timezone.localtime(i.date).date() == today)
    low_stock = sum(1 for p in Product.objects.all() if p.stock <= 5)
    products_count = Product.objects.count()

    return render(request, 'summary.html', {
        'chart': chart,
        'today_total': today_total,
        'month_total': month_total,
        'today_count': today_count,
        'low_stock': low_stock,
        'products_count': products_count,
    })


# ------------------------------------------------------------
#  کالا
# ------------------------------------------------------------
@login_required
@never_cache
def product_add(request):
    form = ProductForm(request.POST or None)
    if form.is_valid():
        form.save()
        return redirect('product_add')
    products = Product.objects.order_by('-id')
    return render(request, 'products.html', {'form': form, 'products': products})


@login_required
@require_POST
def product_edit(request, pk):
    p = get_object_or_404(Product, pk=pk)
    form = ProductForm(request.POST, instance=p)
    if form.is_valid():
        form.save()
        messages.success(request, 'کالا ویرایش شد.')
    else:
        messages.error(request, 'ویرایش انجام نشد: ' + ' | '.join(
            e for errs in form.errors.values() for e in errs))
    return redirect('product_add')


@login_required
@require_POST
def product_delete(request, pk):
    p = get_object_or_404(Product, pk=pk)
    try:
        p.delete()
        messages.success(request, 'کالا حذف شد.')
    except ProtectedError:
        messages.error(request, 'این کالا در فاکتور استفاده شده و حذف نمی‌شود.')
    return redirect('product_add')


# ------------------------------------------------------------
#  فاکتور فروش
# ------------------------------------------------------------





@login_required
@never_cache
def sale_add(request):
    products = Product.objects.filter(stock__gt=0).order_by('name')

    if request.method == 'POST':
        customer = request.POST.get('customer', '').strip() or 'مشتری نقدی'
        note = request.POST.get('note', '').strip()
        try:
            discount = int(request.POST.get('discount') or 0)
        except ValueError:
            discount = 0
        try:
            rows = json.loads(request.POST.get('items', '[]'))
        except ValueError:
            rows = []

        merged = {}
        for r in rows:
            try:
                pid = int(r['product'])
                qty = int(r['quantity'])
            except (KeyError, ValueError, TypeError):
                continue
            if qty > 0:
                merged[pid] = merged.get(pid, 0) + qty

        if not merged:
            messages.error(request, 'حداقل یک کالا اضافه کنید.')
        else:
            try:
                with transaction.atomic():
                    invoice = Invoice.objects.create(
                        customer=customer, seller=request.user,
                        discount=max(discount, 0), note=note)
                    for pid, qty in merged.items():
                        product = Product.objects.select_for_update().get(pk=pid)
                        if qty > product.stock:
                            raise ValueError(
                                f'موجودی «{product.name}» کافی نیست (موجودی: {product.stock})')
                        InvoiceItem.objects.create(
                            invoice=invoice, product=product,
                            quantity=qty, unit_price=product.price,
                            unit_cost=product.cost)
                        product.stock -= qty
                        product.save()
                return redirect(reverse('invoice_detail', args=[invoice.pk]) + '?print=1')
            except ValueError as e:
                messages.error(request, str(e))
            except Product.DoesNotExist:
                messages.error(request, 'کالای انتخاب‌شده وجود ندارد.')

    data = [
        {'id': p.id, 'name': p.name, 'code': p.code, 'price': p.price, 'stock': p.stock}
        for p in products
    ]
    last = Invoice.objects.order_by('-id').first()
    next_no = (last.id + 1) if last else 1
    today = timezone.localtime().strftime('%Y/%m/%d')
    return render(request, 'sales.html',
                  {'products_json': data, 'next_no': next_no, 'today': today})
    InvoiceItem.objects.create(
                            invoice=invoice, product=product,
                            quantity=qty, unit_price=product.price,
                            unit_cost=product.cost)

@login_required
def invoice_list(request):
    q_no = request.GET.get('no', '').strip()
    q_name = request.GET.get('name', '').strip()
    q_min = request.GET.get('min', '').strip()
    q_max = request.GET.get('max', '').strip()
    q_all = request.GET.get('all', '')
    filtered = any([q_no, q_name, q_min, q_max, q_all])
    today = timezone.localtime().date()

    def _to_int(s):
        fa = '۰۱۲۳۴۵۶۷۸۹'
        s = ''.join(str(fa.index(c)) if c in fa else c for c in str(s))
        s = s.replace(',', '').replace('،', '')
        return int(s) if s.isdigit() else None

    qs = Invoice.objects.prefetch_related('items__product').order_by('-id')
    n = _to_int(q_no)
    if q_no and n is not None:
        qs = qs.filter(id=n)
    elif q_no:
        qs = qs.none()
    if q_name:
        qs = qs.filter(customer__icontains=q_name)

    invoices = list(qs[:1000])
    if not filtered:
        invoices = [i for i in invoices if timezone.localtime(i.date).date() == today]
    mn, mx = _to_int(q_min), _to_int(q_max)
    if mn is not None:
        invoices = [i for i in invoices if i.total >= mn]
    if mx is not None:
        invoices = [i for i in invoices if i.total <= mx]

    return render(request, 'invoices.html', {
        'invoices': invoices[:200],
        'count': len(invoices),
        'total_sum': sum(i.total for i in invoices),
        'today_mode': not filtered,
        'q': {'no': q_no, 'name': q_name, 'min': q_min, 'max': q_max},
    })



@login_required
def invoice_detail(request, pk):
    invoice = get_object_or_404(
        Invoice.objects.prefetch_related('items__product'), pk=pk)
    return render(request, 'invoice_detail.html',
                  {'invoice': invoice, 'shop': ShopSetting.get()})


# ------------------------------------------------------------
#  فاکتور خرید
# ------------------------------------------------------------
@login_required
def purchase_add(request):
    products = Product.objects.order_by('name')

    if request.method == 'POST':
        supplier = request.POST.get('supplier', '').strip() or 'تأمین‌کننده نامشخص'
        note = request.POST.get('note', '').strip()
        try:
            discount = int(request.POST.get('discount') or 0)
        except ValueError:
            discount = 0
        try:
            rows = json.loads(request.POST.get('items', '[]'))
        except ValueError:
            rows = []

        merged = {}
        for r in rows:
            try:
                pid = int(r['product'])
                qty = int(r['quantity'])
                price = int(r['price'])
            except (KeyError, ValueError, TypeError):
                continue
            if qty > 0 and price >= 0:
                if pid in merged:
                    merged[pid][0] += qty
                    merged[pid][1] = price
                else:
                    merged[pid] = [qty, price]

        if not merged:
            messages.error(request, 'حداقل یک کالا اضافه کنید.')
        else:
            try:
                with transaction.atomic():
                    purchase = Purchase.objects.create(
                        supplier=supplier, buyer=request.user,
                        discount=max(discount, 0), note=note)
                    for pid, (qty, price) in merged.items():
                        product = Product.objects.select_for_update().get(pk=pid)
                        PurchaseItem.objects.create(
                            purchase=purchase, product=product,
                            quantity=qty, unit_price=price)
                        product.stock += qty
                        product.cost = price
                        product.save()
                return redirect('purchase_detail', pk=purchase.pk)
            except Product.DoesNotExist:
                messages.error(request, 'کالای انتخاب‌شده وجود ندارد.')

    data = []
    for p in products:
        last = PurchaseItem.objects.filter(product=p).order_by('-id').first()
        data.append({'id': p.id, 'name': p.name, 'code': p.code,
                     'stock': p.stock, 'cost': last.unit_price if last else 0})
    last_p = Purchase.objects.order_by('-id').first()
    next_no = (last_p.id + 1) if last_p else 1
    today = timezone.localtime().strftime('%Y/%m/%d')
    return render(request, 'purchase.html',
                  {'products_json': data, 'next_no': next_no, 'today': today})


@login_required
def purchase_list(request):
    q_no = request.GET.get('no', '').strip()
    q_name = request.GET.get('name', '').strip()
    q_all = request.GET.get('all', '')
    filtered = any([q_no, q_name, q_all])
    today = timezone.localtime().date()

    qs = Purchase.objects.prefetch_related('items').order_by('-id')
    if q_no.isdigit():
        qs = qs.filter(id=int(q_no))
    elif q_no:
        qs = qs.none()
    if q_name:
        qs = qs.filter(supplier__icontains=q_name)

    purchases = list(qs[:1000])
    if not filtered:
        purchases = [p for p in purchases if timezone.localtime(p.date).date() == today]

    return render(request, 'purchases.html', {
        'purchases': purchases[:200],
        'count': len(purchases),
        'total_sum': sum(p.total for p in purchases),
        'today_mode': not filtered,
        'q': {'no': q_no, 'name': q_name},
    })


@login_required
def purchase_detail(request, pk):
    purchase = get_object_or_404(
        Purchase.objects.prefetch_related('items__product'), pk=pk)
    return render(request, 'purchase_detail.html',
                  {'purchase': purchase, 'shop': ShopSetting.get()})


# ------------------------------------------------------------
#  تنظیمات
# ------------------------------------------------------------
@login_required
def settings_page(request):
    setting = ShopSetting.get()
    form = ShopSettingForm(request.POST or None, request.FILES or None, instance=setting)
    saved = False
    if form.is_valid():
        form.save()
        saved = True
    return render(request, 'settings.html', {'form': form, 'saved': saved})


# ------------------------------------------------------------
#  کاربران
# ------------------------------------------------------------
def admin_required(view):
    @login_required
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_superuser:
            messages.error(request, 'فقط مدیر به این بخش دسترسی دارد.')
            return redirect('home')
        return view(request, *args, **kwargs)
    return wrapper


@admin_required
def users_page(request):
    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'add':
            username = request.POST.get('username', '').strip()
            password = request.POST.get('password', '')
            role = request.POST.get('role')
            if not username or not password:
                messages.error(request, 'نام کاربری و رمز را وارد کنید.')
            elif User.objects.filter(username__iexact=username).exists():
                messages.error(request, 'این نام کاربری قبلاً ساخته شده است.')
            else:
                u = User.objects.create_user(username=username, password=password)
                if role == 'admin':
                    u.is_superuser = True
                    u.is_staff = True
                    u.save()
                messages.success(request, f'کاربر «{username}» ساخته شد.')

        else:
            u = get_object_or_404(User, pk=request.POST.get('id'))
            admins = User.objects.filter(is_superuser=True, is_active=True)

            if action == 'password':
                pw = request.POST.get('password', '')
                if not pw:
                    messages.error(request, 'رمز جدید را وارد کنید.')
                else:
                    u.set_password(pw)
                    u.save()
                    if u == request.user:
                        update_session_auth_hash(request, u)
                    LoginGuard.objects.filter(username=u.username.lower()).delete()
                    messages.success(request, 'رمز تغییر کرد.')

            elif action == 'unlock':
                LoginGuard.objects.filter(username=u.username.lower()).delete()
                messages.success(request, 'قفل حساب باز شد.')

            elif u == request.user:
                messages.error(request, 'روی حساب خودتان نمی‌توانید این کار را انجام دهید.')

            elif action == 'toggle':
                if u.is_active and u.is_superuser and admins.count() <= 1:
                    messages.error(request, 'آخرین مدیر را نمی‌توان غیرفعال کرد.')
                else:
                    u.is_active = not u.is_active
                    u.save()
                    messages.success(request, 'وضعیت کاربر تغییر کرد.')

            elif action == 'delete':
                if u.is_superuser and admins.count() <= 1:
                    messages.error(request, 'آخرین مدیر را نمی‌توان حذف کرد.')
                else:
                    u.delete()
                    messages.success(request, 'کاربر حذف شد.')

        return redirect('users')

    users = User.objects.order_by('id')
    return render(request, 'users.html', {'users': users})
    
@login_required
def warehouse(request):
    products = list(Product.objects.order_by('name'))
    data = [
        {'id': p.id, 'name': p.name, 'code': p.code,
         'price': p.price, 'stock': p.stock, 'value': p.price * p.stock}
        for p in products
    ]
    total_value = sum(d['value'] for d in data)
    total_items = sum(d['stock'] for d in data)
    low = sum(1 for d in data if 0 < d['stock'] <= 5)
    empty = sum(1 for d in data if d['stock'] == 0)
    return render(request, 'warehouse.html', {
        'products_json': data,
        'total_value': total_value,
        'total_items': total_items,
        'low': low,
        'empty': empty,
        'count': len(data),
    })

@login_required
def profit_report(request):
    import re
    from datetime import date
    def _to_date(s):
      import re
      from datetime import date
      fa = '۰۱۲۳۴۵۶۷۸۹'
      s = ''.join(str(fa.index(c)) if c in fa else c for c in s)
      nums = re.findall(r'\d+', s)
      if len(nums) != 3:
        return None
      a, b, c = [int(x) for x in nums]
      y, m, d = (a, b, c) if a > 31 else (c, b, a)
      try:
        return date(y, m, d)
      except ValueError:
        return None

    

    q_from = request.GET.get('from', '').strip()
    q_to = request.GET.get('to', '').strip()
    q_all = request.GET.get('all', '')
    today = timezone.localtime().date()

    d_from, d_to = _to_date(q_from), _to_date(q_to)
    today_mode = not (q_from or q_to or q_all)
    if today_mode:
        d_from = d_to = today

    rows = []
    for inv in Invoice.objects.prefetch_related('items__product').order_by('-id'):
        d = timezone.localtime(inv.date).date()
        if d_from and d < d_from:
            continue
        if d_to and d > d_to:
            continue
        rows.append({'inv': inv, 'sales': inv.total, 'profit': inv.profit})

    gain = sum(r['profit'] for r in rows if r['profit'] > 0)
    loss = -sum(r['profit'] for r in rows if r['profit'] < 0)
    return render(request, 'profit.html', {
        'rows': rows[:300], 'count': len(rows),
        'total_sales': sum(r['sales'] for r in rows),
        'gain': gain, 'loss': loss, 'net': gain - loss,
        'today_mode': today_mode,
        'q': {'from': q_from, 'to': q_to},
    })
    
    
@login_required
@require_POST
def invoice_delete(request, pk):
    inv = get_object_or_404(Invoice.objects.prefetch_related('items__product'), pk=pk)
    with transaction.atomic():
        for it in inv.items.all():
            p = Product.objects.select_for_update().get(pk=it.product_id)
            p.stock += it.quantity
            p.save()
        inv.delete()
    messages.success(request, f'فاکتور {pk} حذف شد و موجودی کالاها برگشت.')
    return redirect('invoice_list')

@login_required
@require_POST
def invoice_edit(request, pk):
    inv = get_object_or_404(Invoice.objects.prefetch_related('items__product'), pk=pk)
    try:
        rows = json.loads(request.POST.get('items', '[]'))
    except ValueError:
        rows = []

    new = {}
    for r in rows:
        try:
            new[int(r['id'])] = (int(r['qty']), int(r['price']))
        except (KeyError, ValueError, TypeError):
            continue

    try:
        with transaction.atomic():
            for it in inv.items.all():
                p = Product.objects.select_for_update().get(pk=it.product_id)
                if it.id not in new or new[it.id][0] <= 0:
                    p.stock += it.quantity
                    p.save()
                    it.delete()
                    continue
                qty, price = new[it.id]
                diff = qty - it.quantity
                if diff > p.stock:
                    raise ValueError(f'موجودی «{p.name}» کافی نیست (موجودی: {p.stock})')
                p.stock -= diff
                p.save()
                it.quantity = qty
                it.unit_price = max(price, 0)
                it.save()

            inv.customer = request.POST.get('customer', '').strip() or inv.customer
            inv.note = request.POST.get('note', '').strip()
            try:
                inv.discount = max(int(request.POST.get('discount') or 0), 0)
            except ValueError:
                pass
            inv.save()

            if not inv.items.exists():
                inv.delete()
                messages.success(request, 'همه‌ی اقلام حذف شد؛ فاکتور پاک شد.')
                return redirect('invoice_list')
        messages.success(request, 'فاکتور ویرایش شد.')
    except ValueError as e:
        messages.error(request, str(e))
    return redirect('invoice_list')