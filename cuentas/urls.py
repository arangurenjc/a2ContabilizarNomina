from django.urls import path

from cuentas import views

app_name = "cuentas"

urlpatterns = [
    path("tipos/", views.TipoNominaListView.as_view(), name="tiponomina_lista"),
    path("tipos/nuevo/", views.TipoNominaCreateView.as_view(), name="tiponomina_nuevo"),
    path("tipos/<int:pk>/editar/", views.TipoNominaUpdateView.as_view(), name="tiponomina_editar"),
    path("mapeos/<int:sistema_contable_id>/", views.MapeoCuentaListView.as_view(), name="mapeo_lista"),
    path("mapeos/<int:sistema_contable_id>/nuevo/", views.MapeoCuentaCreateView.as_view(), name="mapeo_nuevo"),
    path(
        "mapeos/<int:sistema_contable_id>/<int:pk>/editar/",
        views.MapeoCuentaUpdateView.as_view(), name="mapeo_editar",
    ),
    path("diferencias/<int:sistema_contable_id>/", views.CuentaDiferenciaListView.as_view(), name="diferencia_lista"),
    path(
        "diferencias/<int:sistema_contable_id>/nuevo/",
        views.CuentaDiferenciaCreateView.as_view(), name="diferencia_nuevo",
    ),
    path(
        "diferencias/<int:sistema_contable_id>/<int:pk>/editar/",
        views.CuentaDiferenciaUpdateView.as_view(), name="diferencia_editar",
    ),
]
