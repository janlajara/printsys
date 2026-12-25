"""
URL configuration for printsys project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path, include
from django.conf.urls.static import static
from django.conf import settings
from django.shortcuts import redirect

from core.views import dashboard, dashboard_pdf
from core.access_management import access_management
from inventory import settings_views

urlpatterns = [
    path('admin/timekeeping/', include('timekeeping.urls')),
    path('admin/access-management/', access_management, name='access-management'),
    path('admin/access-management/<str:kind>/', access_management, name='access-management-tab'),
    path('admin/inventory/settings/', settings_views.inventory_settings, name='inventory-settings'),
    path('admin/inventory/settings/<str:kind>/table/', settings_views.inventory_settings_table, name='inventory-settings-table'),
    path('admin/inventory/settings/<str:kind>/add/', settings_views.inventory_settings_edit, name='inventory-settings-add'),
    path('admin/inventory/settings/<str:kind>/<int:pk>/edit/', settings_views.inventory_settings_edit, name='inventory-settings-edit'),
    path('admin/inventory/settings/<str:kind>/<int:pk>/delete/', settings_views.inventory_settings_delete, name='inventory-settings-delete'),
    path('admin/dashboard/export.pdf', dashboard_pdf, name='dashboard-pdf'),
    path('admin/', dashboard, name='dashboard'),
    path('admin/inventory/', lambda request: redirect('/admin', permanent=True)),
    path('admin/', admin.site.urls),
    path('', lambda request: redirect('/admin', permanent=True)),

    # Microsoft SSO
    path(
        "microsoft_sso/", include("django_microsoft_sso.urls", namespace="django_microsoft_sso")
    ),
]

if settings.DEBUG:
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
