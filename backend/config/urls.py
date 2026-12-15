from django.contrib import admin
from django.urls import include, path
from api.views import dashboard, frontend_asset, frontend_page, signup, user_login, user_logout

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include("api.urls")),
    path("signup/", signup, name="signup"),
    path("login/", user_login, name="login"),
    path("dashboard/", dashboard, name="dashboard"),
    path("logout/", user_logout, name="logout"),
    path("", frontend_page, name="frontend-home"),
    path("<path:asset>", frontend_asset, name="frontend-asset"),
]
