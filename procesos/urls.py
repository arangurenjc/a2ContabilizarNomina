from django.urls import path

from procesos import views

app_name = "procesos"

urlpatterns = [
    path("preliminar/", views.preliminar, name="preliminar"),
    path("preliminar/excel/", views.exportar_preliminar_excel, name="preliminar_excel"),
    path("grabar/", views.grabar, name="grabar"),
    path("historial/", views.HistorialListView.as_view(), name="historial"),
    path("historial/<int:pk>/", views.HistorialDetalleView.as_view(), name="historial_detalle"),
    path("historial/<int:pk>/excel/", views.exportar_historial_excel, name="historial_excel"),
    path("historial/<int:pk>/eliminar/", views.eliminar_del_historial, name="historial_eliminar"),
]
