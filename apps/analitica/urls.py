from django.urls import path

from apps.analitica import views

app_name = "analitica"

urlpatterns = [
    path("dashboard/", views.dashboard_mis, name="dashboard"),
    path("exportar-csv/", views.exportar_csv_trazable, name="exportar_csv"),
]
