import atexit
import shutil
import tempfile
from pathlib import Path
from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse

from configuracion.models import SistemaContable, SistemaNomina
from cuentas.models import MapeoCuenta, PlantillaContable
from procesos.models import CorridaNomina, CorridaNominaDetalle

DATA_DIR = str(Path(__file__).resolve().parents[1] / "DATA")


def armar_prenominas():
    """PRENOMINAS\Activas (con a2Prenomina copiada de la fixture) y PRENOMINAS\Procesadas, en un temporal."""
    base = Path(tempfile.mkdtemp(prefix="prenominas_test_"))
    atexit.register(shutil.rmtree, base, True)
    activas = base / "Activas"
    (base / "Procesadas").mkdir()
    activas.mkdir()
    for archivo in Path(DATA_DIR).glob("a2Prenomina.*"):
        shutil.copy(archivo, activas)
    return str(base)


def sembrar_sistemas(carpeta=DATA_DIR):
    sistema_nomina = SistemaNomina.objects.create(
        codigo="EMPLEADOS", nombre="Empleados", ruta_carpeta_trabajo=carpeta,
        ruta_carpeta_prenominas=armar_prenominas(), dsn_odbc="a2DATA",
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
        distribucion = leer_distribucion(conn)
    finally:
        conn.close()
    conn = conectar(carpeta, "a2DATA")
    try:
        prenomina = leer_prenomina(conn, "a2Prenomina")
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
    def test_tasa_de_gerencia_en_sistema_b(self):
        nomina, contable, plantilla = sembrar_sistemas()
        nomina.codigo = "NOMINA001"
        nomina.save()
        contable.codigo = "VES"
        contable.save()
        sembrar_mapeos_reales(plantilla, DATA_DIR)
        url = reverse("procesos:preliminar")
        datos = {
            "periodo": "001", "sistema_nomina": nomina.pk,
            "sistema_contable": contable.pk, "plantilla": plantilla.pk,
        }
        for tasa in ("", "0", "-1", "1e2", "2,1234567"):
            with self.subTest(tasa=tasa):
                respuesta = self.client.get(url, {**datos, "tasa_aplicada_nomina": tasa})
                self.assertIn("tasa_aplicada_nomina", respuesta.context["form"].errors)
                self.assertIsNone(respuesta.context["resumen"])

        respuesta = self.client.get(url, {**datos, "tasa_aplicada_nomina": "2,123456"})
        resumen_ves = respuesta.context["resumen"]
        self.assertTrue(resumen_ves.cuadra)
        self.assertAlmostEqual(resumen_ves.total_debito, resumen_ves.total_credito, places=2)
        self.assertContains(respuesta, 'name="tasa_aplicada_nomina" value="2.123456"')

        contable.codigo = "USD"
        contable.save()
        respuesta = self.client.get(url, {**datos, "tasa_aplicada_nomina": "2,123456"})
        resumen_usd = respuesta.context["resumen"]
        self.assertNotIn("tasa_aplicada_nomina", respuesta.context["form"].cleaned_data)
        self.assertAlmostEqual(resumen_ves.total_debito, resumen_usd.total_debito * 2.123456, delta=0.5)

    def test_preliminar_sin_mapeos_reporta_pendientes(self):
        sistema_nomina, _, plantilla = sembrar_sistemas()
        respuesta = self.client.post(reverse("procesos:preliminar"), {
            "periodo": "001", "sistema_nomina": sistema_nomina.pk, "plantilla": plantilla.pk, "sistema_contable": plantilla.sistema_contable_id,
        })
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "concepto nuevo, no configurado en esta plantilla")
        self.assertNotContains(respuesta, "Grabar asiento")

    def test_preliminar_con_mapeos_calcula_totales(self):
        sistema_nomina, _, plantilla = sembrar_sistemas()
        sembrar_mapeos_reales(plantilla, DATA_DIR)

        respuesta = self.client.get(reverse("procesos:preliminar"), {
            "periodo": "001", "sistema_nomina": sistema_nomina.pk, "plantilla": plantilla.pk, "sistema_contable": plantilla.sistema_contable_id,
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
            "periodo": "001", "sistema_nomina": sistema_nomina.pk, "plantilla": plantilla.pk, "sistema_contable": plantilla.sistema_contable_id,
        })
        contenido = respuesta.content.decode("utf-8")
        self.assertIn(reverse("procesos:grabar"), contenido)
        self.assertIn("Grabar asiento", contenido)
        self.assertIn("Número de comprobante", contenido)
        self.assertIn("csrfmiddlewaretoken", contenido)
        self.assertIn("total_debito_previsualizado", contenido)
        self.assertIn("total_credito_previsualizado", contenido)

    def test_sistema_nomina_que_no_corresponde_a_la_plantilla_es_error_de_formulario(self):
        # El filtrado del <select> de plantillas por sistema_nomina es solo
        # JS en el cliente (plantilla-selector.js); un GET/POST armado a mano
        # (o un selector desincronizado) puede mandar un sistema_nomina que
        # no es el real de la plantilla elegida. Sin cross-validación en el
        # formulario, calcular_resumen_corrida() seguía funcionando bien
        # (usa plantilla.sistema_nomina, no el valor posteado), pero el
        # encabezado impreso y el contexto confiaban en el valor inconsistente.
        otro_sistema_nomina = SistemaNomina.objects.create(
            codigo="OTRO", nombre="Otro", ruta_carpeta_trabajo=DATA_DIR, dsn_odbc="a2DATA",
        )
        _, _, plantilla = sembrar_sistemas()
        respuesta = self.client.get(reverse("procesos:preliminar"), {
            "periodo": "001", "sistema_nomina": otro_sistema_nomina.pk, "plantilla": plantilla.pk, "sistema_contable": plantilla.sistema_contable_id,
        })
        self.assertEqual(respuesta.status_code, 200)
        self.assertIsNone(respuesta.context["resumen"])
        self.assertTrue(respuesta.context["form"].errors)

    def test_select_de_plantilla_trae_el_sistema_de_nomina_para_filtrar_en_el_cliente(self):
        sistema_nomina, _, plantilla = sembrar_sistemas()
        respuesta = self.client.get(reverse("procesos:preliminar"))
        self.assertContains(respuesta, f'data-sistema-nomina="{sistema_nomina.pk}"')
        self.assertContains(respuesta, f'data-sistema-contable="{plantilla.sistema_contable_id}"')

    def test_sistema_contable_que_no_corresponde_a_la_plantilla_es_error_de_formulario(self):
        sistema_nomina, _, plantilla = sembrar_sistemas()
        otro = SistemaContable.objects.create(
            codigo="OTRO", nombre="Otro", ruta_carpeta_trabajo=DATA_DIR,
            ruta_carpeta_exportacion=DATA_DIR, dsn_odbc="a2DATA",
        )
        respuesta = self.client.get(reverse("procesos:preliminar"), {
            "periodo": "001", "sistema_nomina": sistema_nomina.pk,
            "plantilla": plantilla.pk, "sistema_contable": otro.pk,
        })
        self.assertIn(
            "La plantilla elegida no pertenece al sistema contable seleccionado.",
            respuesta.context["form"].non_field_errors(),
        )
        self.assertIsNone(respuesta.context["resumen"])

    def test_cuenta_inexistente_en_el_catalogo_se_reporta_como_pendiente(self):
        from cuentas.catalogo import listar_cuentas

        sistema_nomina, _, plantilla = sembrar_sistemas()
        codigo_inexistente = "ZZZ-NO-EXISTE"
        self.assertNotIn(codigo_inexistente, {c["codigo"] for c in listar_cuentas(DATA_DIR)})
        sembrar_mapeos_reales(plantilla, DATA_DIR, codigo_cuenta=codigo_inexistente)

        respuesta = self.client.get(reverse("procesos:preliminar"), {
            "periodo": "001", "sistema_nomina": sistema_nomina.pk, "plantilla": plantilla.pk, "sistema_contable": plantilla.sistema_contable_id,
        })
        resumen = respuesta.context["resumen"]
        self.assertFalse(resumen.cuadra)
        # assertEqual (no assertIn): confirma que esta es la ÚNICA pendiente,
        # no solo una entre varias posibles.
        self.assertEqual(
            resumen.pendientes, [f"La cuenta {codigo_inexistente} ya no existe en el catálogo contable"],
        )
        self.assertNotContains(respuesta, "Grabar asiento")


class HistorialViewTests(TestCase):
    def test_eliminar_del_historial_preserva_el_comprobante_y_sus_movimientos(self):
        _, _, plantilla = sembrar_sistemas()
        corrida = CorridaNomina.objects.create(
            periodo="001", plantilla=plantilla, asiento_dbisam_id="PRUEBA-001",
        )
        detalle = CorridaNominaDetalle.objects.create(
            corrida=corrida, concepto_descripcion="Prueba", cuenta_contable_codigo="123",
            tipo_centro_costo="ADM", monto_debito="15.25",
        )
        detalle_url = reverse("procesos:historial_detalle", args=[corrida.pk])
        eliminar_url = reverse("procesos:historial_eliminar", args=[corrida.pk])
        listado_url = reverse("procesos:historial")

        self.assertContains(self.client.get(detalle_url), eliminar_url)
        self.assertContains(self.client.get(eliminar_url), "PRUEBA-001")
        corrida.refresh_from_db()
        self.assertIsNone(corrida.fecha_eliminado_historial)

        self.assertRedirects(self.client.post(eliminar_url), listado_url)
        corrida.refresh_from_db()
        fecha_eliminacion = corrida.fecha_eliminado_historial
        self.assertIsNotNone(fecha_eliminacion)
        self.assertEqual(corrida.detalles.get().pk, detalle.pk)
        self.assertNotContains(self.client.get(listado_url), "PRUEBA-001")
        self.assertEqual(self.client.get(detalle_url).status_code, 404)
        self.assertEqual(self.client.get(reverse("procesos:historial_excel", args=[corrida.pk])).status_code, 404)
        self.assertRedirects(self.client.post(eliminar_url), listado_url)
        corrida.refresh_from_db()
        self.assertEqual(corrida.fecha_eliminado_historial, fecha_eliminacion)

    def test_historial_lista_corridas(self):
        _, _, plantilla = sembrar_sistemas()
        corrida = CorridaNomina.objects.create(periodo="001", plantilla=plantilla, asiento_dbisam_id="5")
        respuesta = self.client.get(reverse("procesos:historial"))
        self.assertContains(respuesta, "001")

        respuesta_detalle = self.client.get(reverse("procesos:historial_detalle", args=[corrida.pk]))
        self.assertEqual(respuesta_detalle.status_code, 200)

    def test_historial_agrupa_por_nomina_moneda_y_plantilla_en_secciones_cerradas(self):
        sistema_nomina_1, sistema_contable, plantilla_1 = sembrar_sistemas()
        sistema_nomina_2 = SistemaNomina.objects.create(
            codigo="GERENCIA", nombre="Gerencia", ruta_carpeta_trabajo=DATA_DIR, dsn_odbc="a2DATA",
        )
        plantilla_2 = PlantillaContable.objects.create(
            sistema_contable=sistema_contable, sistema_nomina=sistema_nomina_2,
            tabla_prenomina="a2Prenomina", codigo="P2",
        )
        sistema_ves = SistemaContable.objects.create(
            codigo="VES", nombre="Contabilidad Sistema B",
            ruta_carpeta_trabajo=DATA_DIR, ruta_carpeta_exportacion=DATA_DIR,
        )
        plantilla_ves = PlantillaContable.objects.create(
            sistema_nomina=sistema_nomina_1, sistema_contable=sistema_ves,
            tabla_prenomina="a2Prenomina", codigo="P-VES",
        )
        CorridaNomina.objects.create(periodo="001", plantilla=plantilla_1, asiento_dbisam_id="A1")
        CorridaNomina.objects.create(periodo="002", plantilla=plantilla_2, asiento_dbisam_id="A2")
        CorridaNomina.objects.create(periodo="003", plantilla=plantilla_ves, asiento_dbisam_id="A3")

        respuesta = self.client.get(reverse("procesos:historial"))
        contenido = respuesta.content.decode("utf-8")
        self.assertIn(str(sistema_nomina_1), contenido)
        self.assertIn(str(sistema_nomina_2), contenido)
        self.assertIn(plantilla_1.codigo, contenido)
        self.assertIn(plantilla_2.codigo, contenido)
        self.assertIn("A1", contenido)
        self.assertIn("A2", contenido)
        self.assertContains(respuesta, '<details class="panel p-0 mb-3">', count=2)
        self.assertContains(respuesta, '<details class="border rounded">', count=3)
        self.assertContains(respuesta, "<strong>USD</strong>", count=2)
        self.assertContains(respuesta, "<strong>VES</strong>", count=1)
        self.assertLess(contenido.index(">A1<"), contenido.index("<strong>VES</strong>"))
        self.assertLess(contenido.index("<strong>VES</strong>"), contenido.index(">A3<"))
        self.assertLess(contenido.index(">A3<"), contenido.index(">A2<"))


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
        resumen, errores = calcular_resumen_corrida(plantilla, "a2Prenomina")
        self.assertEqual(errores, [])
        self.assertTrue(resumen.cuadra)
        return plantilla, resumen

    def _datos_post(self, plantilla, resumen, numero, **sobrescribir):
        datos = {
            "periodo": "001", "sistema_nomina": plantilla.sistema_nomina_id, "plantilla": plantilla.pk, "sistema_contable": plantilla.sistema_contable_id,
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
        self.assertEqual(corrida.periodo, "001")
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

            # Las líneas de detalle deben llevar la misma fecha que el
            # encabezado, no solo el encabezado mismo.
            cur.execute("SELECT DISTINCT FECHA FROM a2ContabDiarioMov WHERE NUMERO = ?", "TEST300")
            fechas_detalle = [fila[0] for fila in cur.fetchall()]
            self.assertEqual(len(fechas_detalle), 1)
            self.assertEqual(fechas_detalle[0].isoformat(), "2026-01-15")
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
        self.assertContains(respuesta, "Ya existe un comprobante con ese número")
        self.assertEqual(CorridaNomina.objects.count(), 0)

    def test_totales_cambiados_desde_el_preliminar_bloquean_la_grabacion(self):
        from dbisam.conexion import conectar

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

        # No basta con que no se creara el CorridaNomina en SQLite: tampoco
        # debe haberse escrito nada en la carpeta de exportación DBISAM para
        # ese número.
        conn = conectar(self.carpeta_temporal, "a2DATA")
        try:
            cur = conn.cursor()
            cur.execute("SELECT COUNT(*) FROM a2ContabDiario WHERE NUMERO = ?", "TEST200")
            self.assertEqual(cur.fetchone()[0], 0)
        finally:
            conn.close()

    def _post(self, **sobrescribir):
        plantilla, resumen = self._sembrar_corrida_grabable()
        datos = self._datos_post(plantilla, resumen, "TEST900", **sobrescribir)
        datos.setdefault("descripcion", "")
        return plantilla, self.client.post(reverse("procesos:grabar"), datos)

    def test_al_grabar_la_prenomina_pasa_a_procesadas_con_codigo_y_periodo(self):
        plantilla, respuesta = self._post(periodo="002", descripcion="Quincena")
        self.assertEqual(respuesta.status_code, 302)
        base = Path(plantilla.sistema_nomina.ruta_carpeta_prenominas)
        self.assertEqual([p.name for p in (base / "Activas").iterdir() if p.suffix != ".lck"], [])
        procesadas = sorted(p.name for p in (base / "Procesadas").iterdir())
        self.assertIn("P1_002.dat", procesadas)
        corrida = CorridaNomina.objects.get()
        self.assertEqual(corrida.tabla_procesada, "P1_002")
        self.assertIn("Quincena", corrida.descripcion)

    def test_la_descripcion_se_agrega_al_encabezado_del_asiento(self):
        from dbisam.conexion import conectar

        self._post(descripcion="Quincena 1")
        conn = conectar(self.carpeta_temporal, "a2DATA")
        try:
            cur = conn.cursor()
            cur.execute("SELECT DESCRIPCION FROM a2ContabDiario WHERE NUMERO = ?", "TEST900")
            self.assertIn("Quincena 1", cur.fetchone()[0])
        finally:
            conn.close()

    def test_si_ya_existe_en_procesadas_no_se_graba_nada(self):
        from dbisam.conexion import conectar

        plantilla, resumen = self._sembrar_corrida_grabable()
        base = Path(plantilla.sistema_nomina.ruta_carpeta_prenominas)
        (base / "Procesadas" / "P1_001.dat").write_bytes(b"x")
        datos = self._datos_post(plantilla, resumen, "TEST901")
        datos["descripcion"] = ""
        preliminar = self.client.get(reverse("procesos:preliminar"), datos)
        self.assertContains(preliminar, "Advertencia: esta nómina ya fue procesada")
        self.assertContains(preliminar, "P1_001")
        self.assertContains(preliminar, "Revisar reproceso")
        self.assertContains(preliminar, "Descartar reproceso")
        respuesta = self.client.post(reverse("procesos:grabar"), datos)
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "P1_001")
        self.assertContains(respuesta, "Continuar y sobrescribir")
        self.assertContains(respuesta, "Descartar reproceso")
        descartado = self.client.post(reverse("procesos:grabar"), {**datos, "accion": "descartar"})
        self.assertRedirects(descartado, reverse("procesos:preliminar"))
        self.assertEqual(CorridaNomina.objects.count(), 0)
        self.assertTrue((base / "Activas" / "a2Prenomina.dat").exists())
        self.assertEqual((base / "Procesadas" / "P1_001.dat").read_bytes(), b"x")
        conn = conectar(self.carpeta_temporal, "a2DATA")
        try:
            cur = conn.cursor()
            cur.execute("SELECT COUNT(*) FROM a2ContabDiario WHERE NUMERO = ?", "TEST901")
            self.assertEqual(cur.fetchone()[0], 0)
        finally:
            conn.close()

    def test_confirmar_reproceso_reemplaza_la_tabla_y_graba_el_asiento(self):
        from dbisam.conexion import conectar

        plantilla, resumen = self._sembrar_corrida_grabable()
        base = Path(plantilla.sistema_nomina.ruta_carpeta_prenominas)
        anterior = base / "Procesadas" / "P1_001.dat"
        anterior.write_bytes(b"anterior")
        sobrante = anterior.with_suffix(".obsoleto")
        sobrante.write_bytes(b"anterior")
        nueva = (base / "Activas" / "a2Prenomina.dat").read_bytes()
        datos = self._datos_post(plantilla, resumen, "TEST902", accion="reemplazar")

        respuesta = self.client.post(reverse("procesos:grabar"), datos)

        self.assertRedirects(respuesta, reverse("procesos:preliminar"))
        self.assertEqual(anterior.read_bytes(), nueva)
        self.assertFalse(sobrante.exists())
        self.assertFalse((base / "Procesadas" / ".p1_001.en-proceso").exists())
        self.assertEqual(CorridaNomina.objects.get().tabla_procesada, "P1_001")
        conn = conectar(self.carpeta_temporal, "a2DATA")
        try:
            cur = conn.cursor()
            cur.execute("SELECT COUNT(*) FROM a2ContabDiario WHERE NUMERO = ?", "TEST902")
            self.assertEqual(cur.fetchone()[0], 1)
            cur.execute("SELECT COUNT(*) FROM a2ContabDiarioMov WHERE NUMERO = ?", "TEST902")
            self.assertEqual(cur.fetchone()[0], len(resumen.lineas))
        finally:
            conn.close()

    def test_reproceso_fallido_restaura_las_dos_prenominas(self):
        plantilla, resumen = self._sembrar_corrida_grabable()
        base = Path(plantilla.sistema_nomina.ruta_carpeta_prenominas)
        anterior = base / "Procesadas" / "P1_001.dat"
        anterior.write_bytes(b"anterior")
        activa = base / "Activas" / "a2Prenomina.dat"
        nueva = activa.read_bytes()
        datos = self._datos_post(plantilla, resumen, "TEST903", accion="reemplazar")

        with patch("procesos.views.grabar_asiento", side_effect=RuntimeError("falló la grabación")):
            with self.assertRaisesMessage(RuntimeError, "falló la grabación"):
                self.client.post(reverse("procesos:grabar"), datos)

        self.assertEqual(anterior.read_bytes(), b"anterior")
        self.assertEqual(activa.read_bytes(), nueva)
        self.assertEqual(CorridaNomina.objects.count(), 0)


class TablaPrenominaPorPlantillaTests(TestCase):
    """
    Los 83 tests que existían antes de esta clase todos usan
    tabla_prenomina="a2Prenomina" — si alguien volviera a hardcodear ese
    nombre en procesos/views.py::calcular_resumen_corrida (en vez de leer
    plantilla.tabla_prenomina), la suite entera seguiría en verde. Esta clase
    copia a2Prenomina a una segunda tabla (siguiendo el mismo truco de
    nomina/tests/test_lectura.py::test_no_lee_de_otra_tabla_del_mismo_esquema),
    la vacía, y comprueba que apuntar una plantilla a esa copia vacía hace que
    el preliminar reporte "No hay movimientos" aunque la tabla real
    a2Prenomina de la misma carpeta sí tenga datos — probando que se lee la
    tabla de la propia plantilla, no un nombre fijo.
    """

    def setUp(self):
        self.carpeta_temporal = tempfile.mkdtemp(prefix="dbisam_test_tabla_otra_")
        for archivo in Path(DATA_DIR).iterdir():
            if archivo.name != "dbisam.lck":
                shutil.copy(archivo, self.carpeta_temporal)

    def tearDown(self):
        shutil.rmtree(self.carpeta_temporal, ignore_errors=True)

    def test_el_preliminar_lee_la_prenomina_que_la_plantilla_tiene_asignada(self):
        from dbisam.conexion import conectar

        sistema_nomina, _, plantilla = sembrar_sistemas(self.carpeta_temporal)
        activas = Path(sistema_nomina.ruta_carpeta_prenominas) / "Activas"
        for extension in (".dat", ".idx", ".blb"):
            origen = activas / f"a2Prenomina{extension}"
            if origen.exists():
                shutil.copy(origen, activas / f"a2Prenomina_Otra{extension}")

        conn = conectar(str(activas), "a2DATA")
        try:
            cur = conn.cursor()
            cur.execute('DELETE FROM "a2Prenomina_Otra"')
            conn.commit()
            cur.execute("SELECT COUNT(*) FROM a2Prenomina")
            self.assertGreater(cur.fetchone()[0], 0)
        finally:
            conn.close()

        plantilla.tabla_prenomina = "a2Prenomina_Otra"
        plantilla.save()
        respuesta = self.client.get(reverse("procesos:preliminar"), {
            "periodo": "001", "sistema_nomina": sistema_nomina.pk, "plantilla": plantilla.pk, "sistema_contable": plantilla.sistema_contable_id,
        })
        self.assertEqual(respuesta.status_code, 200)
        resumen = respuesta.context["resumen"]
        self.assertIsNotNone(resumen)
        self.assertIn("No hay movimientos", resumen.pendientes[0])


class PeriodoYPrenominaTests(TestCase):
    def setUp(self):
        self.sistema_nomina, _, self.plantilla = sembrar_sistemas()

    def _get(self, **extra):
        sistema_nomina, plantilla = self.sistema_nomina, self.plantilla
        datos = {
            "periodo": "001", "descripcion": "",
            "sistema_nomina": sistema_nomina.pk, "plantilla": plantilla.pk, "sistema_contable": plantilla.sistema_contable_id,
        }
        datos.update(extra)
        return self.client.get(reverse("procesos:preliminar"), datos)

    def test_periodo_de_un_digito_se_completa_con_ceros(self):
        respuesta = self._get(periodo="7")
        self.assertEqual(respuesta.context["form"].cleaned_data["periodo"], "007")

    def test_periodo_no_numerico_o_largo_o_cero_se_rechaza(self):
        for periodo in ("ab", "1234", "2026-10", "000", "1.5"):
            respuesta = self._get(periodo=periodo)
            self.assertTrue(respuesta.context["form"].errors.get("periodo"), periodo)
            self.assertIsNone(respuesta.context["resumen"], periodo)

    def test_plantilla_cuya_prenomina_ya_no_esta_en_activas_se_rechaza(self):
        self.plantilla.tabla_prenomina = "otra_tabla"
        self.plantilla.save()
        respuesta = self._get()
        self.assertIn("Activas", str(respuesta.context["form"].errors.get("plantilla")))
        self.assertIsNone(respuesta.context["resumen"])
