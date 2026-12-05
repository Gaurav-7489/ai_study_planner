from django.contrib import admin
from django.urls import include, path

from config.views import health

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/health/", health, name="health"),
    path("api/auth/", include("accounts.urls")),
    path("api/admin/", include("accounts.admin_urls")),
    path("api/admin/", include("planner.admin_urls")),
    path("api/admin/", include("quizzes.admin_urls")),
    path("api/", include("planner.urls")),
    path("api/", include("quizzes.urls")),
    path("api/", include("analytics.urls")),
]
