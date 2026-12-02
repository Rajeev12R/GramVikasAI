from django.urls import path
from . import views

app_name = "advisor"

urlpatterns = [
    path("", views.home, name="home"),
    path("workbench/", views.workbench, name="workbench"),
    path("new/", views.new_session, name="new_session"),
    path("s/<uuid:session_id>/", views.workbench, name="session_detail"),
    path("s/<uuid:session_id>/dossier/", views.session_dossier, name="session_dossier"),
    path("api/s/<uuid:session_id>/chat/", views.chat_api, name="chat_api"),
    path("api/s/<uuid:session_id>/update/", views.update_workbench_api, name="update_workbench_api"),
    path("portal/", views.admin_portal, name="admin_portal"),
    path("portal/sessions/<uuid:session_id>/", views.admin_session_detail, name="admin_session_detail"),
    path("portal/users/<int:user_id>/toggle/", views.admin_toggle_user, name="admin_toggle_user"),
]
