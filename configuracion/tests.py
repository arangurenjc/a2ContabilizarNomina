from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from configuracion.models import SistemaContable, SistemaNomina


class SistemaNominaTests(TestCase):
    def test_codigo_es_unico(self):
        SistemaNomina.objects.create(
            codigo="EMPLEADOS", nombre="Nómina Empleados",
            ruta_carpeta_sistema=r"C:\a2Nomina", ruta_carpeta_trabajo=r"C:\a2Nomina\Empleados\DATA",
            dsn_odbc="a2DATA",
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                SistemaNomina.objects.create(
                    codigo="EMPLEADOS", nombre="Duplicado",
                    ruta_carpeta_sistema=r"C:\x", ruta_carpeta_trabajo=r"C:\x\DATA",
                    dsn_odbc="a2DATA",
                )

    def test_activo_por_defecto_es_true(self):
        s = SistemaNomina.objects.create(
            codigo="GERENCIA", nombre="Nómina Gerencia",
            ruta_carpeta_sistema=r"C:\a2Nomina", ruta_carpeta_trabajo=r"C:\a2Nomina\Gerencia\DATA",
            dsn_odbc="a2DATA",
        )
        self.assertTrue(s.activo)


class SistemaContableTests(TestCase):
    def test_codigo_es_unico(self):
        SistemaContable.objects.create(
            codigo="USD", nombre="Contabilidad USD",
            ruta_carpeta_sistema=r"C:\a2Contab", ruta_carpeta_trabajo=r"C:\a2Contab\USD\DATA",
            ruta_carpeta_exportacion=r"C:\a2Contab\USD\DATA\Export",
            dsn_odbc="a2DATA",
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                SistemaContable.objects.create(
                    codigo="USD", nombre="Duplicado",
                    ruta_carpeta_sistema=r"C:\x", ruta_carpeta_trabajo=r"C:\x\DATA",
                    ruta_carpeta_exportacion=r"C:\x\DATA\Export",
                    dsn_odbc="a2DATA",
                )


class SistemaNominaViewTests(TestCase):
    def test_crear_sistema_nomina_por_formulario(self):
        respuesta = self.client.post(reverse("configuracion:sistema_nomina_nuevo"), {
            "codigo": "OPERARIOS",
            "nombre": "Nómina Operarios",
            "ruta_carpeta_sistema": r"C:\a2Nomina",
            "ruta_carpeta_trabajo": r"C:\a2Nomina\Operarios\DATA",
            "dsn_odbc": "a2DATA",
            "activo": "on",
        })
        self.assertEqual(respuesta.status_code, 302)
        self.assertTrue(SistemaNomina.objects.filter(codigo="OPERARIOS").exists())

    def test_listado_muestra_sistemas_existentes(self):
        SistemaNomina.objects.create(
            codigo="EMPLEADOS", nombre="Nómina Empleados",
            ruta_carpeta_trabajo=r"C:\a2Nomina\Empleados\DATA", dsn_odbc="a2DATA",
        )
        respuesta = self.client.get(reverse("configuracion:sistema_nomina_lista"))
        self.assertContains(respuesta, "Nómina Empleados")
