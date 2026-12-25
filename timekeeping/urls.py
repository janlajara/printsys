from django.urls import path
from . import views, import_views

app_name = 'timekeeping'
urlpatterns = [
    path('imports/', import_views.imports, name='imports'),
    path('imports/formats/', import_views.formats, name='formats'),
    path('imports/formats/table/', import_views.formats_table, name='formats-table'),
    path('imports/formats/add/', import_views.format_editor, name='format-add'),
    path('imports/formats/<int:pk>/', import_views.format_editor, name='format-edit'),
    path('imports/formats/<int:pk>/remove/', import_views.format_remove, name='format-remove'),
    path('reports/', import_views.reports, name='reports'),
    path('reports/table/', import_views.reports, name='reports-table'),
    path('reports/<int:pk>/', import_views.report, name='report'),
    path('settings/', views.settings_page, name='settings'),
    path('settings/tables/<str:kind>/', views.table_fragment, name='table'),
    path('settings/employees/add/', views.employee_editor, name='employee-add'),
    path('settings/employees/<int:pk>/', views.employee_editor, name='employee-edit'),
    path('settings/shifts/add/', views.shift_editor, name='shift-add'),
    path('settings/shifts/<int:pk>/', views.shift_editor, name='shift-edit'),
    path('settings/shifts/<int:pk>/remove/', views.shift_remove, name='shift-remove'),
]
