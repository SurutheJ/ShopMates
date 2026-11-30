from django.contrib import admin
from django.urls import include, path

from accounts.views import home
from shopmates_project.health import healthz
from shopmates_project.pages import demo, terms

urlpatterns = [
    path('', home, name='home'),
    path('healthz/', healthz, name='healthz'),
    path('terms/', terms, name='terms'),
    path('demo/', demo, name='demo'),
    path('admin/', admin.site.urls),
    path('accounts/', include('allauth.urls')),   # login, signup, logout, Google
    path('', include('accounts.urls')),            # shop setup, discover
    path('', include('deals.urls')),               # deals, vouchers, redeem, APIs
]
