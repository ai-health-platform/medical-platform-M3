from webapp import api
from django.contrib import admin
from django.urls import path, include

urlpatterns = [
    path("api/v1/messages", api.messages),
    path("api/v1/conversations", api.conversations),
    path("api/v1/availability", api.availability),
    path("api/v1/conversations/<str:cid>", api.conversation),
    path("api/v1/health", api.health),
    path("health", api.health),
    path("admin/", admin.site.urls),
    path("", include("webapp.urls")),
]