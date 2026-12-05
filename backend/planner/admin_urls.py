from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("templates", views.AdminTemplateViewSet, basename="admin-templates")
urlpatterns = router.urls
