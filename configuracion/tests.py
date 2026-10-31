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


class NavegacionTests(TestCase):
    def test_la_raiz_redirige_al_preliminar(self):
        respuesta = self.client.get("/")
        self.assertRedirects(respuesta, reverse("procesos:preliminar"), fetch_redirect_response=False)

    def test_base_incluye_navegacion_global(self):
        respuesta = self.client.get(reverse("configuracion:sistema_nomina_lista"))
        for url in (
            reverse("procesos:preliminar"),
            reverse("procesos:historial"),
            reverse("configuracion:sistema_nomina_lista"),
            reverse("configuracion:sistema_contable_lista"),
            reverse("cuentas:tiponomina_lista"),
        ):
            self.assertContains(respuesta, f'href="{url}"')

    def test_listado_de_nomina_enlaza_nuevo_y_editar(self):
        sistema = SistemaNomina.objects.create(
            codigo="EMPLEADOS", nombre="Nómina Empleados",
            ruta_carpeta_trabajo=r"C:\a2Nomina\Empleados\DATA", dsn_odbc="a2DATA",
        )
        respuesta = self.client.get(reverse("configuracion:sistema_nomina_lista"))
        self.assertContains(respuesta, reverse("configuracion:sistema_nomina_nuevo"))
        self.assertContains(respuesta, reverse("configuracion:sistema_nomina_editar", args=[sistema.pk]))

    def test_listado_contable_enlaza_mapeo_y_diferencia_por_fila(self):
        sistema = SistemaContable.objects.create(
            codigo="USD", nombre="Contabilidad USD", ruta_carpeta_trabajo=r"C:\a2Contab\USD\DATA",
            ruta_carpeta_exportacion=r"C:\a2Contab\USD\DATA\Export", dsn_odbc="a2DATA",
        )
        respuesta = self.client.get(reverse("configuracion:sistema_contable_lista"))
        self.assertContains(respuesta, reverse("configuracion:sistema_contable_nuevo"))
        self.assertContains(respuesta, reverse("configuracion:sistema_contable_editar", args=[sistema.pk]))
        self.assertContains(respuesta, reverse("cuentas:mapeo_lista", args=[sistema.pk]))
        self.assertContains(respuesta, reverse("cuentas:diferencia_lista", args=[sistema.pk]))
