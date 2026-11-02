from django.urls import path

from cuentas import views

app_name = "cuentas"

urlpatterns = [
    path("plantillas/", views.PlantillaContableResumenListView.as_view(), name="plantilla_resumen"),
    path(
        "plantillas/<int:sistema_contable_id>/<int:plantilla_id>/mapeos/",
        views.MapeoCuentaListView.as_view(), name="mapeo_lista",
    ),
    path(
        "plantillas/<int:sistema_contable_id>/<int:plantilla_id>/mapeos/nuevo/",
        views.MapeoCuentaCreateView.as_view(), name="mapeo_nuevo",
    ),
    path(
        "plantillas/<int:sistema_contable_id>/<int:plantilla_id>/mapeos/<int:pk>/editar/",
        views.MapeoCuentaUpdateView.as_view(), name="mapeo_editar",
    ),
    path(
        "plantillas/<int:sistema_contable_id>/<int:plantilla_id>/mapeos/<int:pk>/eliminar/",
        views.MapeoCuentaDeleteView.as_view(), name="mapeo_eliminar",
    ),
    path("plantillas/<int:sistema_contable_id>/", views.PlantillaContableListView.as_view(), name="plantilla_lista"),
    path(
        "plantillas/<int:sistema_contable_id>/nuevo/",
        views.PlantillaContableCreateView.as_view(), name="plantilla_nuevo",
    ),
    path(
        "plantillas/<int:sistema_contable_id>/<int:pk>/editar/",
        views.PlantillaContableUpdateView.as_view(), name="plantilla_editar",
    ),
]
