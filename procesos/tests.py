import shutil
import tempfile
from pathlib import Path

from django.test import TestCase
from django.urls import reverse

from configuracion.models import SistemaContable, SistemaNomina
from cuentas.models import MapeoCuenta, PlantillaContable
from procesos.models import CorridaNomina

DATA_DIR = str(Path(__file__).resolve().parents[1] / "DATA")


def sembrar_sistemas(carpeta=DATA_DIR):
    sistema_nomina = SistemaNomina.objects.create(
        codigo="EMPLEADOS", nombre="Empleados", ruta_carpeta_trabajo=carpeta, dsn_odbc="a2DATA",
    )
    sistema_contable = SistemaContable.objects.create(
        codigo="USD", nombre="USD", ruta_carpeta_trabajo=carpeta,
        ruta_carpeta_exportacion=carpeta, dsn_odbc="a2DATA",
    )
    plantilla = PlantillaContable.objects.create(
        sistema_contable=sistema_contable, sistema_nomina=sistema_nomina,
        tabla_prenomina="a2Prenomina", codigo="P1",
    )
    return sistema_nomina, sistema_contable, plantilla


def pares_concepto_bucket(carpeta):
    from dbisam.conexion import conectar
    from nomina.calculo import calcular_resumen
    from nomina.lectura import leer_conceptos, leer_distribucion, leer_prenomina

    conn = conectar(carpeta, "a2DATA")
    try:
        conceptos = leer_conceptos(conn)
        prenomina = leer_prenomina(conn, "a2Prenomina")
        distribucion = leer_distribucion(conn)
    finally:
        conn.close()
    lineas_calculo = calcular_resumen(conceptos, prenomina, distribucion)
    return {(linea.concepto_codigo, linea.tipo_centro_costo) for linea in lineas_calculo}


def primera_cuenta(carpeta):
    from cuentas.catalogo import listar_cuentas
    return listar_cuentas(carpeta)[0]["codigo"]


def sembrar_mapeos_reales(plantilla, carpeta, codigo_cuenta=None):
    """Mapea cada par real de la corrida (y la cuenta de diferencia) a una cuenta."""
    if codigo_cuenta is None:
        codigo_cuenta = primera_cuenta(carpeta)
    for concepto_codigo, tipo_centro_costo in pares_concepto_bucket(carpeta):
        MapeoCuenta.objects.create(
            plantilla=plantilla, concepto_codigo=concepto_codigo,
            concepto_descripcion="x", tipo_centro_costo=tipo_centro_costo, cuenta_contable_codigo=codigo_cuenta,
        )
    plantilla.cuenta_diferencia_codigo = codigo_cuenta
    plantilla.save()
    return codigo_cuenta


class PreliminarViewTests(TestCase):
    def test_preliminar_sin_mapeos_reporta_pendientes(self):
        sistema_nomina, _, plantilla = sembrar_sistemas()
        respuesta = self.client.post(reverse("procesos:preliminar"), {
            "periodo": "2026-10", "sistema_nomina": sistema_nomina.pk, "plantilla": plantilla.pk,
        })
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "sin cuenta configurada")
        self.assertNotContains(respuesta, "Grabar asiento")

    def test_preliminar_con_mapeos_calcula_totales(self):
        sistema_nomina, _, plantilla = sembrar_sistemas()
        sembrar_mapeos_reales(plantilla, DATA_DIR)

        respuesta = self.client.get(reverse("procesos:preliminar"), {
            "periodo": "2026-10", "sistema_nomina": sistema_nomina.pk, "plantilla": plantilla.pk,
        })
        self.assertEqual(respuesta.status_code, 200)

        resumen = respuesta.context["resumen"]
        self.assertIsNotNone(resumen)
        self.assertEqual(resumen.pendientes, [])
        self.assertTrue(resumen.cuadra)
        self.assertTrue(resumen.lineas)
        self.assertAlmostEqual(resumen.total_debito, resumen.total_credito, places=2)
        self.assertGreater(resumen.total_debito, 0.0)

    def test_preliminar_grabable_muestra_el_formulario_de_grabar(self):
        sistema_nomina, _, plantilla = sembrar_sistemas()
        sembrar_mapeos_reales(plantilla, DATA_DIR)

        respuesta = self.client.get(reverse("procesos:preliminar"), {
            "periodo": "2026-10", "sistema_nomina": sistema_nomina.pk, "plantilla": plantilla.pk,
        })
        contenido = respuesta.content.decode("utf-8")
        self.assertIn(reverse("procesos:grabar"), contenido)
        self.assertIn("Grabar asiento", contenido)
        self.assertIn("Número de comprobante", contenido)
        self.assertIn("csrfmiddlewaretoken", contenido)
        self.assertIn("total_debito_previsualizado", contenido)
        self.assertIn("total_credito_previsualizado", contenido)

    def test_select_de_plantilla_trae_el_sistema_de_nomina_para_filtrar_en_el_cliente(self):
        sistema_nomina, _, plantilla = sembrar_sistemas()
        respuesta = self.client.get(reverse("procesos:preliminar"))
        self.assertContains(respuesta, f'data-sistema-nomina="{sistema_nomina.pk}"')

    def test_cuenta_inexistente_en_el_catalogo_se_reporta_como_pendiente(self):
        from cuentas.catalogo import listar_cuentas

        sistema_nomina, _, plantilla = sembrar_sistemas()
        codigo_inexistente = "ZZZ-NO-EXISTE"
        self.assertNotIn(codigo_inexistente, {c["codigo"] for c in listar_cuentas(DATA_DIR)})
        sembrar_mapeos_reales(plantilla, DATA_DIR, codigo_cuenta=codigo_inexistente)

        respuesta = self.client.get(reverse("procesos:preliminar"), {
            "periodo": "2026-10", "sistema_nomina": sistema_nomina.pk, "plantilla": plantilla.pk,
        })
        resumen = respuesta.context["resumen"]
        self.assertFalse(resumen.cuadra)
        self.assertIn(f"La cuenta {codigo_inexistente} ya no existe en el catálogo contable", resumen.pendientes)
        self.assertNotContains(respuesta, "Grabar asiento")


class HistorialViewTests(TestCase):
    def test_historial_lista_corridas(self):
        _, _, plantilla = sembrar_sistemas()
        corrida = CorridaNomina.objects.create(periodo="2026-10", plantilla=plantilla, asiento_dbisam_id="5")
        respuesta = self.client.get(reverse("procesos:historial"))
        self.assertContains(respuesta, "2026-10")

        respuesta_detalle = self.client.get(reverse("procesos:historial_detalle", args=[corrida.pk]))
        self.assertEqual(respuesta_detalle.status_code, 200)


class GrabarViewTests(TestCase):
    def setUp(self):
        self.carpeta_temporal = tempfile.mkdtemp(prefix="dbisam_test_")
        for archivo in Path(DATA_DIR).iterdir():
            if archivo.name != "dbisam.lck":
                shutil.copy(archivo, self.carpeta_temporal)

    def tearDown(self):
        shutil.rmtree(self.carpeta_temporal, ignore_errors=True)

    def _sembrar_corrida_grabable(self):
        from procesos.views import calcular_resumen_corrida

        _, _, plantilla = sembrar_sistemas(self.carpeta_temporal)
        sembrar_mapeos_reales(plantilla, self.carpeta_temporal)
        resumen, errores = calcular_resumen_corrida(plantilla)
        self.assertEqual(errores, [])
        self.assertTrue(resumen.cuadra)
        return plantilla, resumen

    def _datos_post(self, plantilla, resumen, numero, **sobrescribir):
        datos = {
            "periodo": "2026-10", "sistema_nomina": plantilla.sistema_nomina_id, "plantilla": plantilla.pk,
            "numero": numero, "fecha": "2026-10-31",
            "total_debito_previsualizado": resumen.total_debito,
            "total_credito_previsualizado": resumen.total_credito,
        }
        datos.update(sobrescribir)
        return datos

    def test_grabar_crea_corrida_y_asiento_dbisam(self):
        plantilla, resumen = self._sembrar_corrida_grabable()

        respuesta = self.client.post(reverse("procesos:grabar"), self._datos_post(plantilla, resumen, "TEST100"))
        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(CorridaNomina.objects.count(), 1)
        corrida = CorridaNomina.objects.first()
        self.assertEqual(corrida.periodo, "2026-10")
        self.assertEqual(corrida.asiento_dbisam_id, "TEST100")

    def test_fecha_elegida_por_el_usuario_se_graba_en_dbisam(self):
        from dbisam.conexion import conectar

        plantilla, resumen = self._sembrar_corrida_grabable()
        respuesta = self.client.post(
            reverse("procesos:grabar"), self._datos_post(plantilla, resumen, "TEST300", fecha="2026-01-15"),
        )
        self.assertEqual(respuesta.status_code, 302)

        conn = conectar(self.carpeta_temporal, "a2DATA")
        try:
            cur = conn.cursor()
            cur.execute("SELECT FECHA FROM a2ContabDiario WHERE NUMERO = ?", "TEST300")
            self.assertEqual(cur.fetchone()[0].isoformat(), "2026-01-15")
        finally:
            conn.close()

    def test_numero_duplicado_se_reporta_como_error_de_formulario(self):
        from dbisam.conexion import conectar

        plantilla, resumen = self._sembrar_corrida_grabable()
        conn = conectar(self.carpeta_temporal, "a2DATA")
        try:
            cur = conn.cursor()
            cur.execute("SELECT NUMERO FROM a2ContabDiario")
            numero_existente = cur.fetchone()[0]
        finally:
            conn.close()

        respuesta = self.client.post(
            reverse("procesos:grabar"), self._datos_post(plantilla, resumen, numero_existente),
        )
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.context["form"].errors["numero"], ["Ya existe un comprobante con ese número"])
        self.assertEqual(CorridaNomina.objects.count(), 0)

    def test_totales_cambiados_desde_el_preliminar_bloquean_la_grabacion(self):
        plantilla, resumen = self._sembrar_corrida_grabable()
        respuesta = self.client.post(
            reverse("procesos:grabar"),
            self._datos_post(plantilla, resumen, "TEST200", total_debito_previsualizado=resumen.total_debito + 100.0),
        )
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(
            respuesta.context["form"].non_field_errors(),
            ["Los montos cambiaron desde la vista previa — revise de nuevo antes de grabar"],
        )
        self.assertEqual(CorridaNomina.objects.count(), 0)
