from django.db import models


class SistemaNomina(models.Model):
    codigo = models.CharField(max_length=20, unique=True)
    nombre = models.CharField(max_length=100)
    ruta_carpeta_sistema = models.CharField(max_length=255, blank=True)
    ruta_carpeta_trabajo = models.CharField(max_length=255)
    dsn_odbc = models.CharField(max_length=50, default="a2DATA")
    activo = models.BooleanField(default=True)

    def __str__(self):
        return self.nombre


class SistemaContable(models.Model):
    codigo = models.CharField(max_length=20, unique=True)
    nombre = models.CharField(max_length=100)
    ruta_carpeta_sistema = models.CharField(max_length=255, blank=True)
    ruta_carpeta_trabajo = models.CharField(max_length=255)
    ruta_carpeta_exportacion = models.CharField(max_length=255)
    dsn_odbc = models.CharField(max_length=50, default="a2DATA")
    activo = models.BooleanField(default=True)

    def __str__(self):
        return self.nombre
