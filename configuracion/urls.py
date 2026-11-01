from django.urls import path

from configuracion import views

app_name = "configuracion"

urlpatterns = [
    path("nomina/", views.SistemaNominaListView.as_view(), name="sistema_nomina_lista"),
    path("nomina/nuevo/", views.SistemaNominaCreateView.as_view(), name="sistema_nomina_nuevo"),
    path("nomina/<int:pk>/editar/", views.SistemaNominaUpdateView.as_view(), name="sistema_nomina_editar"),
    path("contable/", views.SistemaContableListView.as_view(), name="sistema_contable_lista"),
    path("contable/nuevo/", views.SistemaContableCreateView.as_view(), name="sistema_contable_nuevo"),
    path("contable/<int:pk>/editar/", views.SistemaContableUpdateView.as_view(), name="sistema_contable_editar"),
    path("explorar-carpetas/", views.explorar_carpetas, name="explorar_carpetas"),
    path("listar-tablas-prenomina/", views.listar_tablas_prenomina, name="listar_tablas_prenomina"),
]
