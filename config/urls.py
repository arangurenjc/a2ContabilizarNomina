"""
URL configuration for config project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/4.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.shortcuts import redirect
from django.urls import include, path

urlpatterns = [
    # La raíz del sitio redirige a la pantalla principal (Preliminar), para que
    # http://<servidor>:<puerto>/ no responda 404.
    path("", lambda request: redirect("procesos:preliminar"), name="inicio"),
    path("configuracion/", include("configuracion.urls")),
    path("cuentas/", include("cuentas.urls")),
    path("procesos/", include("procesos.urls")),
]
