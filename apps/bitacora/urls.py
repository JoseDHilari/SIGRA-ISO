from django.urls import path

from apps.bitacora import views

app_name = "bitacora"

urlpatterns = [
    path("", views.bitacora_lista, name="lista"),
]
