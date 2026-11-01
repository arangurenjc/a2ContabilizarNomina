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
    def test_mapeo_unico_por_sistema_tiponomina_concepto_y_bucket(self):
        sc = crear_sistema_contable()
        tn = TipoNomina.objects.create(codigo="EMPLEADOS", nombre="Empleados", sistema_nomina=crear_sistema_nomina())
        MapeoCuenta.objects.create(
            sistema_contable=sc, tipo_nomina=tn, concepto_codigo="001", concepto_descripcion="Sueldo",
            tipo_centro_costo="OPE", cuenta_contable_codigo="5101",
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                MapeoCuenta.objects.create(
                    sistema_contable=sc, tipo_nomina=tn, concepto_codigo="001", concepto_descripcion="Sueldo",
                    tipo_centro_costo="OPE", cuenta_contable_codigo="5999",
                )

    def test_mismo_concepto_bucket_en_otro_sistema_contable_si_se_permite(self):
        sc_usd = crear_sistema_contable("USD")
        sc_ves = crear_sistema_contable("VES")
        tn = TipoNomina.objects.create(codigo="EMPLEADOS", nombre="Empleados", sistema_nomina=crear_sistema_nomina())
        MapeoCuenta.objects.create(
            sistema_contable=sc_usd, tipo_nomina=tn, concepto_codigo="001", concepto_descripcion="Sueldo",
            tipo_centro_costo="OPE", cuenta_contable_codigo="5101",
        )
        MapeoCuenta.objects.create(
            sistema_contable=sc_ves, tipo_nomina=tn, concepto_codigo="001", concepto_descripcion="Sueldo",
            tipo_centro_costo="OPE", cuenta_contable_codigo="51010",
        )
        self.assertEqual(MapeoCuenta.objects.count(), 2)

    def test_mismo_concepto_bucket_en_otro_tipo_nomina_del_mismo_sistema_contable_si_se_permite(self):
        """
        Un mismo sistema contable recibe asientos de varios sistemas de
        nómina: el mismo concepto+centro de costo debe poder mapearse a una
        cuenta distinta según de cuál venga, no solo según el sistema
        contable destino.
        """
        sc = crear_sistema_contable()
        tn_empleados = TipoNomina.objects.create(
            codigo="EMPLEADOS", nombre="Empleados", sistema_nomina=crear_sistema_nomina("EMPLEADOS"),
        )
        tn_gerencia = TipoNomina.objects.create(
            codigo="GERENCIA", nombre="Gerencia", sistema_nomina=crear_sistema_nomina("GERENCIA"),
        )
        MapeoCuenta.objects.create(
            sistema_contable=sc, tipo_nomina=tn_empleados, concepto_codigo="001", concepto_descripcion="Sueldo",
            tipo_centro_costo="OPE", cuenta_contable_codigo="5101",
        )
        MapeoCuenta.objects.create(
            sistema_contable=sc, tipo_nomina=tn_gerencia, concepto_codigo="001", concepto_descripcion="Sueldo",
            tipo_centro_costo="OPE", cuenta_contable_codigo="5102",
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
        from pathlib import Path

        data_dir = str(Path(__file__).resolve().parents[1] / "DATA")
        sc = SistemaContable.objects.create(
            codigo="USD", nombre="Contabilidad USD",
            ruta_carpeta_trabajo=data_dir, ruta_carpeta_exportacion=data_dir, dsn_odbc="a2DATA",
        )
        tn = TipoNomina.objects.create(codigo="EMPLEADOS", nombre="Empleados", sistema_nomina=crear_sistema_nomina())
        respuesta = self.client.post(
            reverse("cuentas:mapeo_nuevo", args=[sc.pk]),
            {
                "tipo_nomina": tn.pk,
                "concepto_codigo": "001",
                "concepto_descripcion": "Sueldo básico",
                "tipo_centro_costo": "OPE",
                "cuenta_contable_codigo": self._primera_cuenta(data_dir),
                "activo": "on",
            },
        )
        self.assertEqual(respuesta.status_code, 302)
        self.assertTrue(MapeoCuenta.objects.filter(sistema_contable=sc, concepto_codigo="001").exists())

    def _primera_cuenta(self, data_dir):
        from cuentas.catalogo import listar_cuentas
        # Solo las cuentas de nivel 6 (`seleccionable`, columna MOVIMIENTO) son
        # válidas como choice del campo — las de nivel 1-5 se muestran en el
        # buscador pero el ChoiceField ya no las acepta.
        return next(c["codigo"] for c in listar_cuentas(data_dir) if c["seleccionable"])


class EdicionViewTests(TestCase):
    """
    Las UniqueConstraint de estos tres modelos hacen que un mapeo equivocado no
    se pueda corregir sin una vista de edición (antes solo existían ListView +
    CreateView, así que la única salida era editar la base de datos a mano).
    """

    def setUp(self):
        from pathlib import Path
        self.data_dir = str(Path(__file__).resolve().parents[1] / "DATA")
        self.sc = SistemaContable.objects.create(
            codigo="USD", nombre="Contabilidad USD",
            ruta_carpeta_trabajo=self.data_dir, ruta_carpeta_exportacion=self.data_dir, dsn_odbc="a2DATA",
        )
        self.sistema_nomina = crear_sistema_nomina()
        self.tn = TipoNomina.objects.create(
            codigo="EMPLEADOS", nombre="Empleados", sistema_nomina=self.sistema_nomina,
        )

    def _cuentas(self):
        from cuentas.catalogo import listar_cuentas
        # Solo cuentas de nivel 6 (seleccionables): son las únicas que el
        # ChoiceField de MapeoCuentaForm/CuentaDiferenciaForm acepta.
        return [c["codigo"] for c in listar_cuentas(self.data_dir) if c["seleccionable"]]

    def test_editar_tipo_nomina(self):
        respuesta = self.client.post(
            reverse("cuentas:tiponomina_editar", args=[self.tn.pk]),
            {"codigo": "EMPLEADOS", "nombre": "Empleados (corregido)", "sistema_nomina": self.sistema_nomina.pk,
             "activo": "on"},
        )
        self.assertEqual(respuesta.status_code, 302)
        self.tn.refresh_from_db()
        self.assertEqual(self.tn.nombre, "Empleados (corregido)")

    def test_editar_mapeo_cambia_la_cuenta(self):
        cuentas = self._cuentas()
        mapeo = MapeoCuenta.objects.create(
            sistema_contable=self.sc, tipo_nomina=self.tn, concepto_codigo="10000", concepto_descripcion="Sueldo",
            tipo_centro_costo="OPE", cuenta_contable_codigo=cuentas[0],
        )
        respuesta = self.client.post(
            reverse("cuentas:mapeo_editar", args=[self.sc.pk, mapeo.pk]),
            {"tipo_nomina": self.tn.pk, "concepto_codigo": "10000", "concepto_descripcion": "Sueldo",
             "tipo_centro_costo": "OPE", "cuenta_contable_codigo": cuentas[1], "activo": "on"},
        )
        self.assertEqual(respuesta.status_code, 302)
        mapeo.refresh_from_db()
        self.assertEqual(mapeo.cuenta_contable_codigo, cuentas[1])
        # Se corrigió el mapeo existente, no se creó un segundo (lo que violaría
        # la UniqueConstraint).
        self.assertEqual(MapeoCuenta.objects.count(), 1)

    def test_editar_cuenta_diferencia(self):
        cuentas = self._cuentas()
        diferencia = CuentaDiferencia.objects.create(
            sistema_contable=self.sc, tipo_nomina=self.tn, cuenta_contable_codigo=cuentas[0],
        )
        respuesta = self.client.post(
            reverse("cuentas:diferencia_editar", args=[self.sc.pk, diferencia.pk]),
            {"tipo_nomina": self.tn.pk, "cuenta_contable_codigo": cuentas[1]},
        )
        self.assertEqual(respuesta.status_code, 302)
        diferencia.refresh_from_db()
        self.assertEqual(diferencia.cuenta_contable_codigo, cuentas[1])
        self.assertEqual(CuentaDiferencia.objects.count(), 1)

    def test_no_se_puede_editar_un_mapeo_de_otro_sistema_contable(self):
        otro = crear_sistema_contable("VES")
        mapeo = MapeoCuenta.objects.create(
            sistema_contable=otro, tipo_nomina=self.tn, concepto_codigo="10000", concepto_descripcion="Sueldo",
            tipo_centro_costo="OPE", cuenta_contable_codigo="5101",
        )
        respuesta = self.client.get(reverse("cuentas:mapeo_editar", args=[self.sc.pk, mapeo.pk]))
        self.assertEqual(respuesta.status_code, 404)

    def test_listados_enlazan_nuevo_y_editar(self):
        MapeoCuenta.objects.create(
            sistema_contable=self.sc, tipo_nomina=self.tn, concepto_codigo="10000", concepto_descripcion="Sueldo",
            tipo_centro_costo="OPE", cuenta_contable_codigo="5101",
        )
        diferencia = CuentaDiferencia.objects.create(
            sistema_contable=self.sc, tipo_nomina=self.tn, cuenta_contable_codigo="2101",
        )
        mapeo = MapeoCuenta.objects.get()

        respuesta = self.client.get(reverse("cuentas:tiponomina_lista"))
        self.assertContains(respuesta, reverse("cuentas:tiponomina_nuevo"))
        self.assertContains(respuesta, reverse("cuentas:tiponomina_editar", args=[self.tn.pk]))

        respuesta = self.client.get(reverse("cuentas:mapeo_lista", args=[self.sc.pk]))
        self.assertContains(respuesta, reverse("cuentas:mapeo_nuevo", args=[self.sc.pk]))
        self.assertContains(respuesta, reverse("cuentas:mapeo_editar", args=[self.sc.pk, mapeo.pk]))

        respuesta = self.client.get(reverse("cuentas:diferencia_lista", args=[self.sc.pk]))
        self.assertContains(respuesta, reverse("cuentas:diferencia_nuevo", args=[self.sc.pk]))
        self.assertContains(respuesta, reverse("cuentas:diferencia_editar", args=[self.sc.pk, diferencia.pk]))
