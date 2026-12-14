from django.db import models
from django.contrib.auth.models import User


class Product(models.Model):
    name = models.CharField("نام کالا", max_length=100)
    code = models.CharField("کد کالا", max_length=30, unique=True)
    price = models.PositiveIntegerField("قیمت")
    cost = models.PositiveIntegerField("قیمت خرید", default=0)
    stock = models.PositiveIntegerField("موجودی", default=0)
    created = models.DateTimeField(auto_now_add=True)

    def str(self):
        return self.name
    
    @property
    def unit_profit(self):
            return self.price - self.cost
       
    


class Sale(models.Model):
    product = models.ForeignKey(Product, on_delete=models.PROTECT)
    quantity = models.PositiveIntegerField()
    unit_price = models.PositiveIntegerField()
    date = models.DateTimeField(auto_now_add=True)
    seller = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)

    @property
    def total(self):
        return self.quantity * self.unit_price


class Invoice(models.Model):
    customer = models.CharField("نام مشتری", max_length=100)
    date = models.DateTimeField(auto_now_add=True)
    seller = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    discount = models.PositiveIntegerField("تخفیف", default=0)
    note = models.CharField("توضیحات", max_length=255, blank=True)

    @property
    def subtotal(self):
        return sum(i.total for i in self.items.all())

    @property
    def total(self):
        return max(self.subtotal - self.discount, 0)

    @property
    def profit(self):
        return sum(i.profit for i in self.items.all()) - self.discount


class InvoiceItem(models.Model):
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name='items')
    product = models.ForeignKey(Product, on_delete=models.PROTECT)
    quantity = models.PositiveIntegerField()
    unit_price = models.PositiveIntegerField()
    unit_cost = models.PositiveIntegerField(default=0)

    @property
    def profit(self):
        return (self.unit_price - self.unit_cost) * self.quantity

    @property
    def total(self):
        return self.quantity * self.unit_price


class ShopSetting(models.Model):
    shop_name = models.CharField("نام فروشگاه", max_length=100, default="فروشگاه بزرگ یک")
    slogan = models.CharField("متن رضایت", max_length=200, default="رضایت شما افتخار ماست")
    work_time = models.CharField("تایم کاری", max_length=200, default="۷:۰۰ صبح الی ۱۰:۳۰ شب")
    footer = models.TextField("متن پایین فاکتور", default="شما می‌توانید اجناس باقی‌مانده خود را تا ۱۰ روز از تاریخ صدور فاکتور تحویل بگیرید؛ پس از مدت تعیین‌شده فروشگاه هیچ مسئولیتی ندارد.")
    logo = models.ImageField("لوگو", upload_to='logo/', blank=True, null=True)
    logo_height = models.PositiveIntegerField("ارتفاع لوگو (پیکسل، ۰ = خودکار)", default=0)
    show_name = models.BooleanField("نمایش نام فروشگاه", default=True)
    name_size = models.PositiveIntegerField("اندازه فونت نام", default=20)

    @classmethod
    def get(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


class LoginGuard(models.Model):
    username = models.CharField(max_length=150, unique=True)
    fails = models.PositiveIntegerField(default=0)
    lock_count = models.PositiveIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)


class Purchase(models.Model):
    supplier = models.CharField("تأمین‌کننده", max_length=100)
    date = models.DateTimeField(auto_now_add=True)
    buyer = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    discount = models.PositiveIntegerField("تخفیف", default=0)
    note = models.CharField("توضیحات", max_length=255, blank=True)

    @property
    def subtotal(self):
        return sum(i.total for i in self.items.all())

    @property
    def total(self):
        return max(self.subtotal - self.discount, 0)


class PurchaseItem(models.Model):
    purchase = models.ForeignKey(Purchase, on_delete=models.CASCADE, related_name='items')
    product = models.ForeignKey(Product, on_delete=models.PROTECT)
    quantity = models.PositiveIntegerField()
    unit_price = models.PositiveIntegerField()
    @property
    def total(self):
        return self.quantity * self.unit_price
  
