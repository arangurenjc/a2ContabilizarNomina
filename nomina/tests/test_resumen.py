from django.test import TestCase

from configuracion.models import SistemaContable, SistemaNomina
from cuentas.models import CuentaDiferencia, MapeoCuenta, TipoNomina
from nomina.calculo import BUCKET_ADM, BUCKET_OPE, LineaResumen
from nomina.resumen import construir_resumen


class ConstruirResumenTests(TestCase):
    def setUp(self):
        self.sistema_contable = SistemaContable.objects.create(
            codigo="USD", nombre="USD", ruta_carpeta_trabajo=r"C:\x",
            ruta_carpeta_exportacion=r"C:\x\Export", dsn_odbc="a2DATA",
        )
        self.sistema_nomina = SistemaNomina.objects.create(
            codigo="EMPLEADOS", nombre="Empleados", ruta_carpeta_trabajo=r"C:\y", dsn_odbc="a2DATA",
        )
        self.tipo_nomina = TipoNomina.objects.create(
            codigo="EMPLEADOS", nombre="Empleados", sistema_nomina=self.sistema_nomina,
        )

    def test_sin_lineas_de_calculo_reporta_pendiente_y_no_genera_asiento(self):
        # Con cero líneas de entrada, `pendientes` quedaba vacío y `cuadra`
        # devolvía True (0 == 0), de modo que la vista grababa un header con
        # NO_MOVIMIENTOS = 0 y ninguna línea de detalle.
        resumen = construir_resumen([], self.sistema_contable, self.tipo_nomina)
        self.assertEqual(len(resumen.pendientes), 1)
        self.assertIn("No hay movimientos", resumen.pendientes[0])
        self.assertEqual(resumen.lineas, [])
        self.assertFalse(resumen.cuadra)

    def test_resuelve_cuenta_cuando_hay_mapeo(self):
        MapeoCuenta.objects.create(
            sistema_contable=self.sistema_contable, tipo_nomina=self.tipo_nomina, concepto_codigo="001",
            concepto_descripcion="Sueldo", tipo_centro_costo=BUCKET_OPE, cuenta_contable_codigo="5101",
        )
        # NOTA: se configura también la cuenta de diferencia. Sin ella, esta única línea
        # (700.0 débito / 0.0 crédito) queda desbalanceada y construir_resumen reporta un
        # pendiente por falta de cuenta de diferencia (ver test
        # test_falta_cuenta_diferencia_se_reporta_como_pendiente, que usa este mismo escenario
        # para probar justamente ese caso). Esta prueba busca validar la resolución del mapeo,
        # no el balanceo, así que se evita ese pendiente configurando la cuenta de diferencia.
        CuentaDiferencia.objects.create(
            sistema_contable=self.sistema_contable, tipo_nomina=self.tipo_nomina, cuenta_contable_codigo="2101",
        )
        lineas = [LineaResumen("001", "Sueldo", BUCKET_OPE, 700.0, 0.0)]
        resumen = construir_resumen(lineas, self.sistema_contable, self.tipo_nomina)
        self.assertEqual(resumen.lineas[0].cuenta_contable_codigo, "5101")
        self.assertEqual(resumen.pendientes, [])

    def test_reporta_pendiente_cuando_falta_mapeo(self):
        lineas = [LineaResumen("001", "Sueldo", BUCKET_OPE, 700.0, 0.0)]
        resumen = construir_resumen(lineas, self.sistema_contable, self.tipo_nomina)
        self.assertEqual(len(resumen.pendientes), 1)
        self.assertFalse(resumen.cuadra)

    def test_agrega_linea_de_diferencia_cuando_no_cuadra(self):
        MapeoCuenta.objects.create(
            sistema_contable=self.sistema_contable, tipo_nomina=self.tipo_nomina, concepto_codigo="001",
            concepto_descripcion="Sueldo", tipo_centro_costo=BUCKET_OPE, cuenta_contable_codigo="5101",
        )
        # NOTA: también se mapea el concepto "900" (SSO/CONSOLIDADO). Sin este mapeo,
        # construir_resumen reporta un pendiente por falta de cuenta configurada para esa
        # línea y retorna antes de calcular la diferencia, haciendo que no exista ninguna
        # línea con es_diferencia=True (lo que el "test_agrega_linea_de_diferencia_cuando_no_cuadra"
        # necesita para verificar el cálculo de la diferencia).
        MapeoCuenta.objects.create(
            sistema_contable=self.sistema_contable, tipo_nomina=self.tipo_nomina, concepto_codigo="900",
            concepto_descripcion="SSO", tipo_centro_costo="CONSOLIDADO", cuenta_contable_codigo="2201",
        )
        CuentaDiferencia.objects.create(
            sistema_contable=self.sistema_contable, tipo_nomina=self.tipo_nomina, cuenta_contable_codigo="2101",
        )
        lineas = [
            LineaResumen("001", "Sueldo", BUCKET_OPE, 700.0, 0.0),
            LineaResumen("900", "SSO", "CONSOLIDADO", 0.0, 100.0),
        ]
        resumen = construir_resumen(lineas, self.sistema_contable, self.tipo_nomina)
        diferencia = [l for l in resumen.lineas if l.es_diferencia][0]
        self.assertEqual(diferencia.cuenta_contable_codigo, "2101")
        self.assertAlmostEqual(diferencia.monto_credito, 600.0)
        self.assertAlmostEqual(resumen.total_debito, resumen.total_credito)

    def test_falta_cuenta_diferencia_se_reporta_como_pendiente(self):
        MapeoCuenta.objects.create(
            sistema_contable=self.sistema_contable, tipo_nomina=self.tipo_nomina, concepto_codigo="001",
            concepto_descripcion="Sueldo", tipo_centro_costo=BUCKET_OPE, cuenta_contable_codigo="5101",
        )
        lineas = [LineaResumen("001", "Sueldo", BUCKET_OPE, 700.0, 0.0)]
        resumen = construir_resumen(lineas, self.sistema_contable, self.tipo_nomina)
        self.assertFalse(resumen.cuadra)

    def test_mapeo_de_otro_tipo_nomina_no_se_usa(self):
        """
        El mismo concepto+centro de costo puede estar mapeado a cuentas
        distintas según de qué sistema de nómina viene: construir_resumen debe
        usar solo el mapeo del tipo_nomina de la corrida actual, no cualquiera
        que coincida en sistema_contable+concepto+bucket.
        """
        otro_sistema_nomina = SistemaNomina.objects.create(
            codigo="GERENCIA", nombre="Gerencia", ruta_carpeta_trabajo=r"C:\z", dsn_odbc="a2DATA",
        )
        otro_tipo_nomina = TipoNomina.objects.create(
            codigo="GERENCIA", nombre="Gerencia", sistema_nomina=otro_sistema_nomina,
        )
        MapeoCuenta.objects.create(
            sistema_contable=self.sistema_contable, tipo_nomina=otro_tipo_nomina, concepto_codigo="001",
            concepto_descripcion="Sueldo", tipo_centro_costo=BUCKET_OPE, cuenta_contable_codigo="9999",
        )
        lineas = [LineaResumen("001", "Sueldo", BUCKET_OPE, 700.0, 0.0)]
        resumen = construir_resumen(lineas, self.sistema_contable, self.tipo_nomina)
        self.assertEqual(len(resumen.pendientes), 1)
        self.assertFalse(resumen.cuadra)
