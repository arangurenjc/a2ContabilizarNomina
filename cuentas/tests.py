from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from configuracion.models import SistemaContable, SistemaNomina
from cuentas.models import CuentaDiferencia, MapeoCuenta, TipoNomina


def crear_sistema_nomina(codigo="EMPLEADOS"):
    return SistemaNomina.objects.create(
        codigo=codigo, nombre=f"Nómina {codigo}",
        ruta_carpeta_trabajo=rf"C:\a2Nomina\{codigo}\DATA", dsn_odbc="a2DATA",
    )


def crear_sistema_contable(codigo="USD"):
    return SistemaContable.objects.create(
        codigo=codigo, nombre=f"Contabilidad {codigo}",
        ruta_carpeta_trabajo=rf"C:\a2Contab\{codigo}\DATA",
        ruta_carpeta_exportacion=rf"C:\a2Contab\{codigo}\DATA\Export",
        dsn_odbc="a2DATA",
    )


class TipoNominaTests(TestCase):
    def test_un_sistema_nomina_solo_tiene_un_tipo_nomina(self):
        sistema = crear_sistema_nomina()
        TipoNomina.objects.create(codigo="EMPLEADOS", nombre="Empleados", sistema_nomina=sistema)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                TipoNomina.objects.create(codigo="EMPLEADOS2", nombre="Otro", sistema_nomina=sistema)


class MapeoCuentaTests(TestCase):
    def test_mapeo_unico_por_sistema_concepto_y_bucket(self):
        sc = crear_sistema_contable()
        MapeoCuenta.objects.create(
            sistema_contable=sc, concepto_codigo="001", concepto_descripcion="Sueldo",
            tipo_centro_costo="OPE", cuenta_contable_codigo="5101",
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                MapeoCuenta.objects.create(
                    sistema_contable=sc, concepto_codigo="001", concepto_descripcion="Sueldo",
                    tipo_centro_costo="OPE", cuenta_contable_codigo="5999",
                )

    def test_mismo_concepto_bucket_en_otro_sistema_contable_si_se_permite(self):
        sc_usd = crear_sistema_contable("USD")
        sc_ves = crear_sistema_contable("VES")
        MapeoCuenta.objects.create(
            sistema_contable=sc_usd, concepto_codigo="001", concepto_descripcion="Sueldo",
            tipo_centro_costo="OPE", cuenta_contable_codigo="5101",
        )
        MapeoCuenta.objects.create(
            sistema_contable=sc_ves, concepto_codigo="001", concepto_descripcion="Sueldo",
            tipo_centro_costo="OPE", cuenta_contable_codigo="51010",
        )
        self.assertEqual(MapeoCuenta.objects.count(), 2)


class CuentaDiferenciaTests(TestCase):
    def test_unica_por_sistema_contable_y_tipo_nomina(self):
        sc = crear_sistema_contable()
        tn = TipoNomina.objects.create(codigo="EMPLEADOS", nombre="Empleados", sistema_nomina=crear_sistema_nomina())
        CuentaDiferencia.objects.create(sistema_contable=sc, tipo_nomina=tn, cuenta_contable_codigo="2101")
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                CuentaDiferencia.objects.create(sistema_contable=sc, tipo_nomina=tn, cuenta_contable_codigo="2999")


class MapeoCuentaViewTests(TestCase):
    def test_crear_mapeo_elige_cuenta_del_catalogo(self):
        import os
        from pathlib import Path

        data_dir = str(Path(__file__).resolve().parents[1] / "DATA")
        sc = SistemaContable.objects.create(
            codigo="USD", nombre="Contabilidad USD",
            ruta_carpeta_trabajo=data_dir, ruta_carpeta_exportacion=data_dir, dsn_odbc="a2DATA",
        )
        respuesta = self.client.post(
            reverse("cuentas:mapeo_nuevo", args=[sc.pk]),
            {
                "concepto_codigo": "001",
                "concepto_descripcion": "Sueldo básico",
                "tipo_centro_costo": "OPE",
                "cuenta_contable_codigo": MapeoCuenta.objects.none() and "" or self._primera_cuenta(data_dir),
                "activo": "on",
            },
        )
        self.assertEqual(respuesta.status_code, 302)
        self.assertTrue(MapeoCuenta.objects.filter(sistema_contable=sc, concepto_codigo="001").exists())

    def _primera_cuenta(self, data_dir):
        from cuentas.catalogo import listar_cuentas
        return listar_cuentas(data_dir)[0]["codigo"]
