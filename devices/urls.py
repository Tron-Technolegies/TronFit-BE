from django.urls import path
from . import views, employee_views, attendance_views
app_name = 'deviceapp'
urlpatterns = [
    path('devices/', views.list_devices, name='list_devices'),
    path('devices/add/', views.add_device, name='add_device'),
    path('devices/kpis/', views.device_kpis, name='device_kpis'),
    path('devices/archived/', views.archived_devices, name='archived_devices'),
    path('devices/<int:device_id>/', views.get_device, name='get_device'),
    path('devices/<int:device_id>/update/', views.update_device, name='update_device'),
    path('devices/<int:device_id>/delete/', views.delete_device, name='delete_device'),
    path('devices/<int:device_id>/restore/', views.restore_device, name='restore_device'),
    path('devices/<int:device_id>/test/', views.test_device, name='test_device'),
    path('<int:device_id>/test/', views.test_device, name='legacy_test_device'),
    path('branches/', views.device_branches, name='device_branches'),
    path('connections/', views.list_connections, name='list_connections'),
    path('devices/<int:device_id>/employees/', employee_views.device_employees, name='device_employees'),
    path('devices/<int:device_id>/employees/sync/', employee_views.sync_employees, name='sync_employees'),
    path('mappings/', employee_views.list_biometric_mappings, name='list_biometric_mappings'),
    path('mappings/<int:mapping_id>/link/', employee_views.link_biometric_employee, name='link_biometric_employee'),
    path('mappings/<int:mapping_id>/unlink/', employee_views.unlink_biometric_employee, name='unlink_biometric_employee'),
    path('devices/<int:device_id>/attendance/', attendance_views.device_attendance, name='device_attendance'),
    path('attendance/sync/', attendance_views.sync_attendance, name='sync_attendance'),
    path('attendance/', attendance_views.list_attendance, name='list_attendance'),
    
]
