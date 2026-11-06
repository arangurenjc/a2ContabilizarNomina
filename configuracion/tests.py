import shutil
import tempfile
from pathlib import Path

from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from configuracion.models import SistemaContable, SistemaNomina


class SistemaNominaTests(TestCase):
    def test_codigo_es_unico(self):
        SistemaNomina.objects.create(
            codigo="EMPLEADOS", nombre="Nómina Empleados",
            ruta_carpeta_trabajo=r"C:\a2Nomina\Empleados\DATA",
            dsn_odbc="a2DATA",
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                SistemaNomina.objects.create(
                    codigo="EMPLEADOS", nombre="Duplicado",
                    ruta_carpeta_trabajo=r"C:\x\DATA",
                    dsn_odbc="a2DATA",
                )

    def test_activo_por_defecto_es_true(self):
        s = SistemaNomina.objects.create(
            codigo="GERENCIA", nombre="Nómina Gerencia",
            ruta_carpeta_trabajo=r"C:\a2Nomina\Gerencia\DATA",
            dsn_odbc="a2DATA",
        )
        self.assertTrue(s.activo)


class SistemaContableTests(TestCase):
    def test_codigo_es_unico(self):
        SistemaContable.objects.create(
            codigo="USD", nombre="Contabilidad USD",
            ruta_carpeta_trabajo=r"C:\a2Contab\USD\DATA",
            ruta_carpeta_exportacion=r"C:\a2Contab\USD\DATA\Export",
            dsn_odbc="a2DATA",
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                SistemaContable.objects.create(
                    codigo="USD", nombre="Duplicado",
                    ruta_carpeta_trabajo=r"C:\x\DATA",
                    ruta_carpeta_exportacion=r"C:\x\DATA\Export",
                    dsn_odbc="a2DATA",
                )


class SistemaNominaViewTests(TestCase):
    def test_crear_sistema_nomina_por_formulario(self):
        base = Path(tempfile.mkdtemp(prefix="pren_alta_"))
        self.addCleanup(shutil.rmtree, base, True)
        (base / "Activas").mkdir()
        (base / "Procesadas").mkdir()
        respuesta = self.client.post(reverse("configuracion:sistema_nomina_nuevo"), {
            "codigo": "OPERARIOS",
            "nombre": "Nómina Operarios",
            "ruta_carpeta_trabajo": r"C:\a2Nomina\Operarios\DATA",
            "ruta_carpeta_prenominas": str(base),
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
            reverse("cuentas:plantilla_resumen"),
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

    def test_listado_de_contable_enlaza_nuevo_y_editar(self):
        """
        Las plantillas contables ya no se enlazan por fila acá -- se llega a
        ellas desde el ítem "Plantilla Contable" del menú lateral, porque el
        sistema contable es un dato de referencia, no el eje organizador de
        la plantilla (ver cuentas:plantilla_resumen).
        """
        sistema = SistemaContable.objects.create(
            codigo="USD", nombre="Contabilidad USD", ruta_carpeta_trabajo=r"C:\a2Contab\USD\DATA",
            ruta_carpeta_exportacion=r"C:\a2Contab\USD\DATA\Export", dsn_odbc="a2DATA",
        )
        respuesta = self.client.get(reverse("configuracion:sistema_contable_lista"))
        self.assertContains(respuesta, reverse("configuracion:sistema_contable_nuevo"))
        self.assertContains(respuesta, reverse("configuracion:sistema_contable_editar", args=[sistema.pk]))


class ExplorarCarpetasTests(TestCase):
    """
    El explorador corre en el SERVIDOR (no puede ser un selector nativo del
    navegador: ningún sitio puede abrir ese diálogo y obtener una ruta real
    por seguridad), así que esto prueba que lista directorios reales del
    disco donde corre la app.
    """

    def test_sin_ruta_lista_unidades_disponibles(self):
        respuesta = self.client.get(reverse("configuracion:explorar_carpetas"))
        self.assertEqual(respuesta.status_code, 200)
        # La unidad donde vive el repo siempre debe aparecer en el listado.
        self.assertContains(respuesta, "R:\\")

    def test_con_ruta_real_lista_sus_subcarpetas(self):
        from pathlib import Path
        data_dir = str(Path(__file__).resolve().parents[1])
        respuesta = self.client.get(reverse("configuracion:explorar_carpetas"), {"ruta": data_dir})
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "DATA")
        self.assertContains(respuesta, "Subir un nivel")

    def test_ruta_inexistente_muestra_error_sin_reventar(self):
        respuesta = self.client.get(
            reverse("configuracion:explorar_carpetas"), {"ruta": r"R:\esta_carpeta_no_existe_123"}
        )
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "no existe")


class ListarTablasPrenominaTests(TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp(prefix="prenomina_scan_"))
        (self.base / "Activas").mkdir()
        (self.base / "Procesadas").mkdir()

    def tearDown(self):
        shutil.rmtree(self.base, ignore_errors=True)

    def _sistema(self):
        return SistemaNomina.objects.create(
            codigo="EMP", nombre="Empleados", ruta_carpeta_trabajo=str(self.base),
            ruta_carpeta_prenominas=str(self.base), dsn_odbc="a2DATA",
        )

    def test_vista_requiere_sistema_nomina_valido(self):
        respuesta = self.client.get(reverse("configuracion:listar_tablas_prenomina"), {"sistema_nomina_id": "999"})
        self.assertEqual(respuesta.status_code, 404)

    def test_vista_devuelve_solo_lo_que_hay_en_activas(self):
        (self.base / "Activas" / "a2Prenomina_001-USD.dat").write_bytes(b"")
        (self.base / "Activas" / "a2Prenomina_001-USD.idx").write_bytes(b"")
        (self.base / "Procesadas" / "EMP_001.dat").write_bytes(b"")
        respuesta = self.client.get(
            reverse("configuracion:listar_tablas_prenomina"), {"sistema_nomina_id": self._sistema().pk},
        )
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.json(), {"tablas": ["a2Prenomina_001-USD"]})

    def test_ruta_de_prenominas_inexistente_devuelve_lista_vacia(self):
        sistema = self._sistema()
        sistema.ruta_carpeta_prenominas = r"C:\no\existe"
        sistema.save()
        respuesta = self.client.get(reverse("configuracion:listar_tablas_prenomina"), {"sistema_nomina_id": sistema.pk})
        self.assertEqual(respuesta.json(), {"tablas": []})


class SistemaNominaFormPrenominasTests(TestCase):
    def _datos(self, ruta):
        return {
            "codigo": "E1", "nombre": "E", "ruta_carpeta_trabajo": r"C:\x", "ruta_carpeta_prenominas": ruta,
            "dsn_odbc": "a2DATA", "activo": "on",
        }

    def test_la_ruta_de_prenominas_es_obligatoria(self):
        from configuracion.forms import SistemaNominaForm
        self.assertIn("ruta_carpeta_prenominas", SistemaNominaForm(self._datos("")).errors)

    def test_exige_las_subcarpetas_activas_y_procesadas(self):
        from configuracion.forms import SistemaNominaForm
        base = Path(tempfile.mkdtemp(prefix="pren_form_"))
        try:
            (base / "Activas").mkdir()
            self.assertIn("PROCESADAS", str(SistemaNominaForm(self._datos(str(base))).errors["ruta_carpeta_prenominas"]))
            (base / "Procesadas").mkdir()
            self.assertNotIn("ruta_carpeta_prenominas", SistemaNominaForm(self._datos(str(base))).errors)
        finally:
            shutil.rmtree(base, ignore_errors=True)
