import logging

import pyodbc
from django.shortcuts import render

logger = logging.getLogger("django.request")


class ErrorDatosNoDisponiblesMiddleware:
    """
    Convierte un error del driver DBISAM (carpeta de datos inaccesible, tabla
    inexistente, etc.) en una página explicativa en vez de un 500 crudo.
    El caso típico: una ruta con letra de unidad de red (N:\\) que el proceso
    del servidor no ve aunque el Explorador del usuario sí.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_exception(self, request, exception):
        if not isinstance(exception, pyodbc.Error):
            return None
        logger.error("Error de acceso a datos DBISAM en %s", request.path, exc_info=exception)
        return render(
            request, "errores/datos_no_disponibles.html",
            {"detalle": str(exception)}, status=503,
        )
