import tempfile
from pathlib import Path

from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from configuracion.models import SistemaContable, SistemaNomina
from configuracion.views import _listar_tablas_prenomina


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
        self.carpeta = tempfile.mkdtemp(prefix="prenomina_scan_")

    def _crear_archivo(self, nombre):
        (Path(self.carpeta) / nombre).write_bytes(b"")

    def test_encuentra_archivos_dat_con_prenomina_en_el_nombre(self):
        self._crear_archivo("a2Prenomina.dat")
        self._crear_archivo("a2Prenomina.idx")
        self._crear_archivo("a2PRENOMINAQuincenal.DAT")
        self._crear_archivo("a2Concepto.dat")
        self.assertEqual(
            _listar_tablas_prenomina(self.carpeta),
            ["a2PRENOMINAQuincenal", "a2Prenomina"],
        )

    def test_carpeta_inexistente_no_lanza_error(self):
        self.assertEqual(_listar_tablas_prenomina(r"C:\no\existe\esta\carpeta"), [])

    def test_oserror_generico_no_lanza_excepcion(self):
        # os.listdir() puede lanzar un OSError genérico que no es
        # FileNotFoundError ni PermissionError (p. ej. [WinError 21] "The
        # device is not ready" en una unidad sin medio). Antes del fix, el
        # except solo capturaba esas dos subclases y esto se colaba como un
        # 500 crudo hacia el endpoint JSON (dejando el modal de "Buscando…"
        # del cliente colgado para siempre). Se simula con mock porque
        # provocar un OSError real de forma barata y portable en un test
        # no es viable.
        from unittest import mock

        with mock.patch(
            "configuracion.views.os.listdir",
            side_effect=OSError("[WinError 21] The device is not ready"),
        ):
            self.assertEqual(_listar_tablas_prenomina(self.carpeta), [])

    def test_vista_requiere_sistema_nomina_valido(self):
        respuesta = self.client.get(reverse("configuracion:listar_tablas_prenomina"), {"sistema_nomina_id": "999"})
        self.assertEqual(respuesta.status_code, 404)

    def test_vista_devuelve_las_tablas_encontradas(self):
        self._crear_archivo("a2Prenomina.dat")
        sn = SistemaNomina.objects.create(
            codigo="EMP", nombre="Empleados", ruta_carpeta_trabajo=self.carpeta, dsn_odbc="a2DATA",
        )
        respuesta = self.client.get(reverse("configuracion:listar_tablas_prenomina"), {"sistema_nomina_id": sn.pk})
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.json(), {"tablas": ["a2Prenomina"]})
