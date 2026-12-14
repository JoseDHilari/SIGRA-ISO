from django.urls import path

from apps.activos import views

app_name = "activos"

urlpatterns = [
    path("", views.activo_lista, name="lista"),
    path("nuevo/", views.activo_crear, name="crear"),
    path("<int:pk>/editar/", views.activo_editar, name="editar"),
]
