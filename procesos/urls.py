from django.urls import path

from procesos import views

app_name = "procesos"

urlpatterns = [
    path("preliminar/", views.preliminar, name="preliminar"),
    path("grabar/", views.grabar, name="grabar"),
]
