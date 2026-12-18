from django.contrib import admin
from django.urls import path, re_path

from portal import control, views

urlpatterns = [
    # Keep the former Django profile URL useful while serving the SCOPE directory.
    path('admin/portal/profile/', views.profile_directory_redirect),
    path('api/control/activities/<int:activity_id>/duplicate/', control.duplicate_activity),
    path('api/control/attempts/<int:attempt_id>/', control.attempt_detail),
    path('api/world/', control.world),
    path('api/admin/login/', control.admin_login),
    path('api/control/overview/', control.overview),
    path('api/control/activities/', control.activities),
    path('api/control/activities/<int:activity_id>/', control.activities),
    path('api/control/reports/', control.reports),
    path('api/control/students/', control.students),
    path('api/control/students/<int:student_id>/', control.students),
    path('api/control/settings/', control.config),
    path('api/control/admins/', control.admins),
    path('django-admin/', admin.site.urls),
    path('api/health/', views.health),
    path('api/session/', views.session_info),
    path('api/register/', views.register),
    path('api/login/', views.sign_in),
    path('api/logout/', views.sign_out),
    path('api/recovery/request/', views.request_recovery),
    path('api/recovery/complete/', views.complete_recovery),
    path('api/profile/', views.update_profile),
    path('api/activities/', views.catalog),
    path('api/activities/<int:activity_id>/start/', views.start),
    path('api/attempts/<int:attempt_id>/save/', views.save_draft),
    path('api/attempts/<int:attempt_id>/submit/', views.submit),
    path('api/attempts/<int:attempt_id>/result/', views.result_detail),
    path('api/history/', views.history),
    path('api/points/history/', views.points_history),
    path('api/admin/report/', views.admin_report),
    path('api/admin/profiles/', views.admin_profiles),
    re_path(r'^(?!(?:api|django-admin|static)(?:/|$)).*$', views.frontend_app),
]
