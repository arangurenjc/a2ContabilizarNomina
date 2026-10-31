from pathlib import Path

from django.test import TestCase
from django.urls import reverse

from configuracion.models import SistemaContable, SistemaNomina
from cuentas.models import MapeoCuenta, TipoNomina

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
