from django.urls import path
from . import views
urlpatterns = [
 path("admin/", views.admin_dashboard, name="operations_admin"),
 path("admin/users/", views.admin_users, name="admin_users"),
 path("admin/users/<int:user_id>/toggle/", views.toggle_user_active, name="toggle_user_active"),
 path("admin/businesses/", views.admin_businesses, name="admin_businesses"),
 path("admin/applications/", views.admin_applications, name="admin_applications"),
 path("admin/applications/<int:application_id>/", views.review_application, name="review_application"),
 path("admin/schemes/", views.admin_schemes, name="admin_schemes"),
 path("admin/schemes/new/", views.scheme_create, name="scheme_create"),
 path("admin/schemes/<int:scheme_id>/edit/", views.scheme_edit, name="scheme_edit"),
 path("applications/submit/<int:report_id>/", views.submit_application, name="submit_application"),
 path("applications/", views.my_applications, name="my_applications"),
 path("business/<int:business_id>/performance/", views.performance_tracker, name="performance_tracker"),
 path("finance/what-if/<int:plan_id>/", views.what_if_simulator, name="what_if_simulator"),
 path("schemes/", views.scheme_directory, name="scheme_directory"),
 path("notifications/", views.notifications, name="notifications"),
]
