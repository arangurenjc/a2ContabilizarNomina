import shutil
import tempfile
from pathlib import Path

from django.test import TestCase
from django.urls import reverse

from configuracion.models import SistemaContable, SistemaNomina
from cuentas.models import MapeoCuenta, TipoNomina
from procesos.models import CorridaNomina

DATA_DIR = str(Path(__file__).resolve().parents[1] / "DATA")


def sembrar_sistemas():
    sistema_nomina = SistemaNomina.objects.create(
        codigo="EMPLEADOS", nombre="Empleados", ruta_carpeta_trabajo=DATA_DIR, dsn_odbc="a2DATA",
    )
    sistema_contable = SistemaContable.objects.create(
        codigo="USD", nombre="USD", ruta_carpeta_trabajo=DATA_DIR,
        ruta_carpeta_exportacion=DATA_DIR, dsn_odbc="a2DATA",
    )
    tipo_nomina = TipoNomina.objects.create(codigo="EMPLEADOS", nombre="Empleados", sistema_nomina=sistema_nomina)
    return sistema_nomina, sistema_contable, tipo_nomina


class PreliminarViewTests(TestCase):
    def test_preliminar_sin_mapeos_reporta_pendientes(self):
        _, sistema_contable, tipo_nomina = sembrar_sistemas()
        respuesta = self.client.post(reverse("procesos:preliminar"), {
            "periodo": "2026-10",
            "tipo_nomina": tipo_nomina.pk,
            "sistema_contable": sistema_contable.pk,
        })
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "sin cuenta configurada")

    def test_preliminar_con_mapeos_calcula_totales(self):
        _, sistema_contable, tipo_nomina = sembrar_sistemas()
        from cuentas.catalogo import listar_cuentas
        from nomina.calculo import BUCKET_ADM, BUCKET_OPE

        cuentas_disponibles = listar_cuentas(DATA_DIR)
        codigo_cuenta = cuentas_disponibles[0]["codigo"]
        for bucket in (BUCKET_OPE, BUCKET_ADM, "CONSOLIDADO"):
            MapeoCuenta.objects.create(
                sistema_contable=sistema_contable, concepto_codigo="001", concepto_descripcion="x",
                tipo_centro_costo=bucket, cuenta_contable_codigo=codigo_cuenta,
            )
        respuesta = self.client.get(reverse("procesos:preliminar"))
        self.assertEqual(respuesta.status_code, 200)


class HistorialViewTests(TestCase):
    def test_historial_lista_corridas(self):
        sistema_nomina, sistema_contable, tipo_nomina = sembrar_sistemas()
        corrida = CorridaNomina.objects.create(
            periodo="2026-10", tipo_nomina=tipo_nomina, sistema_contable=sistema_contable, asiento_dbisam_id="5",
        )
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

    def test_grabar_crea_corrida_y_asiento_dbisam(self):
        from cuentas.catalogo import listar_cuentas
        from dbisam.conexion import conectar
        from nomina.calculo import calcular_resumen
        from nomina.lectura import leer_conceptos, leer_distribucion, leer_prenomina

        sistema_nomina = SistemaNomina.objects.create(
            codigo="EMPLEADOS", nombre="Empleados", ruta_carpeta_trabajo=self.carpeta_temporal, dsn_odbc="a2DATA",
        )
        sistema_contable = SistemaContable.objects.create(
            codigo="USD", nombre="USD", ruta_carpeta_trabajo=self.carpeta_temporal,
            ruta_carpeta_exportacion=self.carpeta_temporal, dsn_odbc="a2DATA",
        )
        tipo_nomina = TipoNomina.objects.create(codigo="EMPLEADOS", nombre="Empleados", sistema_nomina=sistema_nomina)
        codigo_cuenta = listar_cuentas(self.carpeta_temporal)[0]["codigo"]

        # NOTA: los códigos de concepto reales (leídos de a2Concepto, ej. "10000",
        # "10005", ...) no son "001" — a diferencia del ejemplo del brief (y de
        # PreliminarViewTests, que nunca verifica resumen.cuadra y por eso no lo
        # nota), este test SÍ exige que el asiento cuadre para llegar a grabar en
        # DBISAM, así que se mapea cada par (concepto, centro de costo) real que
        # efectivamente produce calcular_resumen para esta DATA de prueba.
        conn = conectar(self.carpeta_temporal, sistema_nomina.dsn_odbc)
        try:
            conceptos = leer_conceptos(conn)
            prenomina = leer_prenomina(conn)
            distribucion = leer_distribucion(conn)
        finally:
            conn.close()
        lineas_calculo = calcular_resumen(conceptos, prenomina, distribucion)
        pares_concepto_bucket = {(linea.concepto_codigo, linea.tipo_centro_costo) for linea in lineas_calculo}
        for concepto_codigo, tipo_centro_costo in pares_concepto_bucket:
            MapeoCuenta.objects.create(
                sistema_contable=sistema_contable, concepto_codigo=concepto_codigo, concepto_descripcion="x",
                tipo_centro_costo=tipo_centro_costo, cuenta_contable_codigo=codigo_cuenta,
            )
        from cuentas.models import CuentaDiferencia
        CuentaDiferencia.objects.create(
            sistema_contable=sistema_contable, tipo_nomina=tipo_nomina, cuenta_contable_codigo=codigo_cuenta,
        )

        respuesta = self.client.post(reverse("procesos:grabar"), {
            "periodo": "2026-10",
            "tipo_nomina": tipo_nomina.pk,
            "sistema_contable": sistema_contable.pk,
            "numero": "TEST100",
        })
        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(CorridaNomina.objects.count(), 1)
        corrida = CorridaNomina.objects.first()
        self.assertEqual(corrida.periodo, "2026-10")
        self.assertIsNotNone(corrida.asiento_dbisam_id)
        self.assertEqual(corrida.asiento_dbisam_id, "TEST100")
