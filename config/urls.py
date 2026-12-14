from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import path
from django.contrib.auth import views as auth_views
from core.forms import GuardedAuthForm
from core.views import profit_report
from core.views import invoice_delete, invoice_edit
from core.views import (
    
    home, daily_summary, product_add, sale_add,
    invoice_list, invoice_detail, settings_page,
    product_edit, product_delete, users_page,
    purchase_add, purchase_list, purchase_detail,
    warehouse
    

)

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', auth_views.LoginView.as_view(authentication_form=GuardedAuthForm), name='login'),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
    path('home/', home, name='home'),
    path('summary/', daily_summary, name='daily_summary'),
    path('products/add/', product_add, name='product_add'),
    path('products/<int:pk>/edit/', product_edit, name='product_edit'),
    path('products/<int:pk>/delete/', product_delete, name='product_delete'),
    path('sales/add/', sale_add, name='sale_add'),
    path('invoices/', invoice_list, name='invoice_list'),
    path('invoices/<int:pk>/', invoice_detail, name='invoice_detail'),
    path('settings/', settings_page, name='settings'),
    path('users/', users_page, name='users'),
    path('purchases/add/', purchase_add, name='purchase_add'),
    path('purchases/', purchase_list, name='purchase_list'),
    path('purchases/<int:pk>/', purchase_detail, name='purchase_detail'),
    path('warehouse/', warehouse, name='warehouse'),
    path('profit/', profit_report, name='profit'),
    path('invoices/<int:pk>/delete/', invoice_delete, name='invoice_delete'),
    path('invoices/<int:pk>/edit/', invoice_edit, name='invoice_edit'),
]
if settings.DEBUG:
    urlpatterns += static(settings.STATIC_URL, document_root=settings.BASE_DIR / 'static')
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
