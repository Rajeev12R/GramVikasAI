from django.urls import path
from . import views

app_name = 'workspace'
urlpatterns = [
    path('admin-dashboard/', views.admin_dashboard, name='admin_dashboard'),
    path('users/', views.admin_users, name='admin_users'),
    path('businesses/', views.admin_businesses, name='admin_businesses'),
    path('review/', views.review_queue, name='review_queue'),
    path('review/<int:application_id>/', views.review_application, name='review_application'),
    path('applications/', views.my_applications, name='my_applications'),
    path('submit/<int:plan_id>/', views.submit_application, name='submit_application'),
    path('performance/<int:business_id>/', views.performance_list, name='performance'),
    path('what-if/<int:plan_id>/', views.what_if, name='what_if'),
    path('schemes/', views.scheme_list, name='schemes'),
    path('schemes/new/', views.scheme_create, name='scheme_create'),
    path('schemes/<int:scheme_id>/edit/', views.scheme_edit, name='scheme_edit'),
    path('notifications/', views.notifications, name='notifications'),
]
