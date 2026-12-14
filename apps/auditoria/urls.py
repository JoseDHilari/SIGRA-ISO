from django.urls import path

from apps.auditoria import views

app_name = "auditoria"

urlpatterns = [
    path("auditorias/", views.auditoria_lista, name="auditoria_lista"),
    path("auditorias/nueva/", views.auditoria_crear, name="auditoria_crear"),
    path("hallazgos/", views.hallazgo_lista, name="hallazgo_lista"),
    path("hallazgos/nuevo/", views.hallazgo_crear, name="hallazgo_crear"),
    path("acciones/", views.accion_lista, name="accion_lista"),
    path("acciones/nueva/", views.accion_crear, name="accion_crear"),
    path("acciones/<int:pk>/evidencia/", views.accion_evidencia, name="accion_evidencia"),
    path("acciones/<int:pk>/verificar/", views.accion_verificar, name="accion_verificar"),
]
