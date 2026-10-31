from django.db import models


class SistemaNomina(models.Model):
    codigo = models.CharField(max_length=20, unique=True)
    nombre = models.CharField(max_length=100)
    ruta_carpeta_sistema = models.CharField(
        max_length=255, blank=True,
        help_text="Carpeta donde está instalado el programa a2 Nómina. Solo informativa, "
                   "la app no la usa para conectarse.",
    )
    ruta_carpeta_trabajo = models.CharField(
        max_length=255,
        help_text="Carpeta DATA real de este sistema de nómina (donde están A2PRENOMINA, "
                   "A2CONCEPTO, A2NOMINADETALLE). Es la que la app usa para leer los datos.",
    )
    dsn_odbc = models.CharField(max_length=50, default="a2DATA")
    activo = models.BooleanField(default=True)

    def __str__(self):
        return self.nombre


class SistemaContable(models.Model):
    codigo = models.CharField(max_length=20, unique=True)
    nombre = models.CharField(max_length=100)
    ruta_carpeta_sistema = models.CharField(
        max_length=255, blank=True,
        help_text="Carpeta donde está instalado el programa contable. Solo informativa, "
                   "la app no la usa para conectarse.",
    )
    ruta_carpeta_trabajo = models.CharField(
        max_length=255,
        help_text="Carpeta DATA de la empresa en este sistema contable, de donde se lee "
                   "el catálogo de cuentas (A2CCUENTAS) — solo lectura, nunca se escribe ahí.",
    )
    ruta_carpeta_exportacion = models.CharField(
        max_length=255,
        help_text="Subcarpeta (normalmente dentro de la carpeta de trabajo) donde se ESCRIBE "
                   "el asiento generado (A2CONTABDIARIO/A2CONTABDIARIOMOV) para que el sistema "
                   "contable lo importe después.",
    )
    dsn_odbc = models.CharField(max_length=50, default="a2DATA")
    activo = models.BooleanField(default=True)

    def __str__(self):
        return self.nombre
