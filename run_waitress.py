import os

from waitress import serve

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django

django.setup()

from django.contrib.staticfiles.handlers import StaticFilesHandler
from django.core.wsgi import get_wsgi_application

# Waitress no sirve /static/ por su cuenta y DEBUG=False en producción
# desactiva el servicio de estáticos integrado de Django. `StaticFilesHandler`
# lo reactiva explícitamente (pasa insecure=True) sin necesitar un servidor web
# aparte (IIS/nginx) ni `collectstatic`: resuelve directamente contra
# STATICFILES_DIRS. Es razonable para una herramienta interna de LAN con
# tráfico bajo; un volumen alto de verdad pediría un servidor dedicado.
application = StaticFilesHandler(get_wsgi_application())

if __name__ == "__main__":
    serve(application, host="0.0.0.0", port=8000)
