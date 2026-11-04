from django.test import TestCase

from configuracion.models import SistemaContable, SistemaNomina
from cuentas.models import PlantillaContable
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
        self.plantilla = PlantillaContable.objects.create(
            sistema_contable=self.sistema_contable, sistema_nomina=self.sistema_nomina,
            tabla_prenomina="a2Prenomina", codigo="P1",
        )

    def test_sin_lineas_de_calculo_reporta_pendiente_y_no_genera_asiento(self):
        resumen = construir_resumen([], self.plantilla)
        self.assertEqual(len(resumen.pendientes), 1)
        self.assertIn("No hay movimientos", resumen.pendientes[0])
        self.assertEqual(resumen.lineas, [])
        self.assertFalse(resumen.cuadra)

    def test_resuelve_cuenta_cuando_hay_mapeo(self):
        self.plantilla.mapeos.create(
            concepto_codigo="001", concepto_descripcion="Sueldo",
            tipo_centro_costo=BUCKET_OPE, cuenta_contable_codigo="5101",
        )
        self.plantilla.cuenta_diferencia_codigo = "2101"
        self.plantilla.save()
        lineas = [LineaResumen("001", "Sueldo", BUCKET_OPE, 700.0, 0.0)]
        resumen = construir_resumen(lineas, self.plantilla)
        self.assertEqual(resumen.lineas[0].cuenta_contable_codigo, "5101")
        self.assertEqual(resumen.pendientes, [])

    def test_reporta_pendiente_cuando_falta_mapeo(self):
        lineas = [LineaResumen("001", "Sueldo", BUCKET_OPE, 700.0, 0.0)]
        resumen = construir_resumen(lineas, self.plantilla)
        self.assertEqual(len(resumen.pendientes), 1)
        self.assertEqual(resumen.pendientes[0], "001 - Sueldo: concepto nuevo, no configurado en esta plantilla")
        self.assertFalse(resumen.cuadra)

    def test_concepto_sin_mapeo_en_varios_centros_de_costo_se_reporta_una_sola_vez(self):
        """
        Un concepto puede faltar en ADM/OPE/VTA al mismo tiempo (la
        distribución por centro de costo es decisión del usuario al
        configurar la plantilla) — el listado de pendientes no debe repetir
        el mismo concepto una vez por cada centro de costo.
        """
        lineas = [
            LineaResumen("001", "Sueldo", BUCKET_ADM, 300.0, 0.0),
            LineaResumen("001", "Sueldo", BUCKET_OPE, 400.0, 0.0),
        ]
        resumen = construir_resumen(lineas, self.plantilla)
        self.assertEqual(resumen.pendientes, ["001 - Sueldo: concepto nuevo, no configurado en esta plantilla"])
        # Las dos líneas del cálculo siguen apareciendo en la tabla (eso no
        # cambia) — solo el aviso de "pendientes" se deduplica por concepto.
        self.assertEqual(len(resumen.lineas), 2)

    def test_grupos_suma_el_total_de_cada_concepto_entre_sus_centros_de_costo(self):
        for bucket, cuenta in ((BUCKET_ADM, "6101"), (BUCKET_OPE, "5301")):
            self.plantilla.mapeos.create(
                concepto_codigo="10000", concepto_descripcion="SUELDO SEMANAL",
                tipo_centro_costo=bucket, cuenta_contable_codigo=cuenta,
            )
        self.plantilla.cuenta_diferencia_codigo = "2101"
        self.plantilla.save()
        lineas = [
            LineaResumen("10000", "SUELDO SEMANAL", BUCKET_ADM, 761.33, 0.0),
            LineaResumen("10000", "SUELDO SEMANAL", BUCKET_OPE, 489.05, 0.0),
        ]
        grupos = construir_resumen(lineas, self.plantilla).grupos
        sueldo = [g for g in grupos if g["codigo"] == "10000"][0]
        self.assertEqual(len(sueldo["lineas"]), 2)
        self.assertAlmostEqual(sueldo["total_debito"], 1250.38)
        self.assertAlmostEqual(sueldo["total_credito"], 0.0)
        self.assertIn(None, [g["codigo"] for g in grupos])  # la línea de diferencia

    def test_agrega_linea_de_diferencia_cuando_no_cuadra(self):
        self.plantilla.mapeos.create(
            concepto_codigo="001", concepto_descripcion="Sueldo",
            tipo_centro_costo=BUCKET_OPE, cuenta_contable_codigo="5101",
        )
        self.plantilla.mapeos.create(
            concepto_codigo="900", concepto_descripcion="SSO",
            tipo_centro_costo="CONSOLIDADO", cuenta_contable_codigo="2201",
        )
        self.plantilla.cuenta_diferencia_codigo = "2101"
        self.plantilla.save()
        lineas = [
            LineaResumen("001", "Sueldo", BUCKET_OPE, 700.0, 0.0),
            LineaResumen("900", "SSO", "CONSOLIDADO", 0.0, 100.0),
        ]
        resumen = construir_resumen(lineas, self.plantilla)
        diferencia = [l for l in resumen.lineas if l.es_diferencia][0]
        self.assertEqual(diferencia.cuenta_contable_codigo, "2101")
        self.assertAlmostEqual(diferencia.monto_credito, 600.0)
        self.assertAlmostEqual(resumen.total_debito, resumen.total_credito)

    def test_falta_cuenta_diferencia_se_reporta_como_pendiente(self):
        """cuenta_diferencia_codigo vacío (el default del modelo) debe pendientear
        igual que antes lo hacía CuentaDiferencia.DoesNotExist."""
        self.plantilla.mapeos.create(
            concepto_codigo="001", concepto_descripcion="Sueldo",
            tipo_centro_costo=BUCKET_OPE, cuenta_contable_codigo="5101",
        )
        lineas = [LineaResumen("001", "Sueldo", BUCKET_OPE, 700.0, 0.0)]
        resumen = construir_resumen(lineas, self.plantilla)
        self.assertFalse(resumen.cuadra)

    def test_mapeo_de_otra_plantilla_no_se_usa(self):
        otra_plantilla = PlantillaContable.objects.create(
            sistema_contable=self.sistema_contable, sistema_nomina=self.sistema_nomina,
            tabla_prenomina="a2Prenomina", codigo="OTRA",
        )
        otra_plantilla.mapeos.create(
            concepto_codigo="001", concepto_descripcion="Sueldo",
            tipo_centro_costo=BUCKET_OPE, cuenta_contable_codigo="9999",
        )
        lineas = [LineaResumen("001", "Sueldo", BUCKET_OPE, 700.0, 0.0)]
        resumen = construir_resumen(lineas, self.plantilla)
        self.assertEqual(len(resumen.pendientes), 1)
        self.assertFalse(resumen.cuadra)


class OrdenProvisionesTests(TestCase):
    def setUp(self):
        sc = SistemaContable.objects.create(
            codigo="USD", nombre="USD", ruta_carpeta_trabajo=r"C:\x", ruta_carpeta_exportacion=r"C:\x\E", dsn_odbc="a2DATA",
        )
        sn = SistemaNomina.objects.create(codigo="E", nombre="E", ruta_carpeta_trabajo=r"C:\y", dsn_odbc="a2DATA")
        self.plantilla = PlantillaContable.objects.create(
            sistema_contable=sc, sistema_nomina=sn, tabla_prenomina="a2Prenomina", codigo="P1",
            cuenta_diferencia_codigo="2130101002",
        )
        for codigo, bucket in (("001", BUCKET_OPE), ("90005", BUCKET_OPE), ("90005", "CONSOLIDADO")):
            self.plantilla.mapeos.create(
                concepto_codigo=codigo, concepto_descripcion=codigo, tipo_centro_costo=bucket,
                cuenta_contable_codigo="5101",
            )

    def test_diferencia_va_antes_de_las_provisiones_y_el_grupo_marca_el_inicio(self):
        lineas = [
            LineaResumen("001", "Sueldo", BUCKET_OPE, 700.0, 0.0),
            LineaResumen("90005", "A.P SSO", BUCKET_OPE, 10.0, 0.0, es_provision=True),
            LineaResumen("90005", "A.P SSO", "CONSOLIDADO", 0.0, 10.0, es_provision=True),
        ]
        resumen = construir_resumen(lineas, self.plantilla)
        self.assertEqual([l.concepto_codigo for l in resumen.lineas], ["001", None, "90005", "90005"])
        self.assertTrue(resumen.lineas[1].es_diferencia)
        grupos = resumen.grupos
        self.assertEqual([g["inicia_provisiones"] for g in grupos], [False, False, True])
        self.assertAlmostEqual(resumen.total_debito, resumen.total_credito)

    def test_sin_provisiones_la_diferencia_queda_al_final(self):
        resumen = construir_resumen([LineaResumen("001", "Sueldo", BUCKET_OPE, 700.0, 0.0)], self.plantilla)
        self.assertTrue(resumen.lineas[-1].es_diferencia)
        self.assertFalse(any(g["inicia_provisiones"] for g in resumen.grupos))
