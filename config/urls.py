from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from apps.analitica.views import api_roa_matriz

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("apps.cuentas.urls")),
    path("activos/", include("apps.activos.urls")),
    path("riesgos/", include("apps.riesgos.urls")),
    path("auditoria/", include("apps.auditoria.urls")),
    path("analitica/", include("apps.analitica.urls")),
    path("api/analitica/roa-matriz/", api_roa_matriz, name="api_roa_matriz"),
    path("bitacora/", include("apps.bitacora.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
