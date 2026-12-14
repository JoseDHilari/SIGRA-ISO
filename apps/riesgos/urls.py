from django.urls import path

from apps.riesgos import views

app_name = "riesgos"

urlpatterns = [
    path("escenarios/", views.escenario_lista, name="escenario_lista"),
    path("escenarios/nuevo/", views.escenario_crear, name="escenario_crear"),
    path("escenarios/<int:pk>/", views.escenario_detalle, name="escenario_detalle"),
    path("escenarios/<int:pk>/editar/", views.escenario_editar, name="escenario_editar"),
    path("escenarios/<int:escenario_pk>/evaluar/", views.evaluacion_registrar, name="evaluacion_registrar"),
    path("controles/", views.control_lista, name="control_lista"),
    path("controles/nuevo/", views.control_crear, name="control_crear"),
    path("controles/<int:pk>/editar/", views.control_editar, name="control_editar"),
    path("tratamientos/", views.tratamiento_lista, name="tratamiento_lista"),
    path("tratamientos/nuevo/", views.tratamiento_crear, name="tratamiento_crear"),
    path("tratamientos/<int:pk>/decidir/", views.tratamiento_decidir, name="tratamiento_decidir"),
]
