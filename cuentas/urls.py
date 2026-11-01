from django.urls import path

from cuentas import views

app_name = "cuentas"

urlpatterns = [
    path("mapeos/<int:sistema_contable_id>/", views.MapeoCuentaListView.as_view(), name="mapeo_lista"),
    path("mapeos/<int:sistema_contable_id>/nuevo/", views.MapeoCuentaCreateView.as_view(), name="mapeo_nuevo"),
    path(
        "mapeos/<int:sistema_contable_id>/<int:pk>/editar/",
        views.MapeoCuentaUpdateView.as_view(), name="mapeo_editar",
    ),
]
