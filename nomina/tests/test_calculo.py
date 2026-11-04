import unittest

from nomina.calculo import (
    BUCKET_ADM,
    BUCKET_CONSOLIDADO,
    BUCKET_OPE,
    calcular_resumen,
    validar_porcentajes_distribucion,
)

CONCEPTOS = [
    {"FCO_CODIGO": "001", "FCO_TIPO": 0, "FCO_DESCRIPCION": "Sueldo", "FCO_BONIFICABLE": 0},
    {"FCO_CODIGO": "900", "FCO_TIPO": 1, "FCO_DESCRIPCION": "SSO", "FCO_BONIFICABLE": 0},
    {"FCO_CODIGO": "901", "FCO_TIPO": 1, "FCO_DESCRIPCION": "Préstamo (bonificable)", "FCO_BONIFICABLE": 1},
]

DISTRIBUCION = [
    {"FNM_CONSTANTE": "XPOPE", "FNM_INTEGRANTE": "V001", "FNM_VALORDEFECTO": 70},
    {"FNM_CONSTANTE": "XPADM", "FNM_INTEGRANTE": "V001", "FNM_VALORDEFECTO": 30},
]


class CalcularResumenTests(unittest.TestCase):
    def test_asignacion_se_distribuye_por_centro_costo(self):
        prenomina = [{"FPN_TIPO": 0, "FPN_CONCEPTO": "001", "FPN_INTEGRANTE": "V001", "FPN_MONTO": 1000}]
        lineas = calcular_resumen(CONCEPTOS, prenomina, DISTRIBUCION)
        por_bucket = {l.tipo_centro_costo: l.monto_debito for l in lineas if l.concepto_codigo == "001"}
        self.assertAlmostEqual(por_bucket[BUCKET_OPE], 700.0)
        self.assertAlmostEqual(por_bucket[BUCKET_ADM], 300.0)

    def test_deduccion_bonificable_se_distribuye_al_credito(self):
        prenomina = [{"FPN_TIPO": 1, "FPN_CONCEPTO": "901", "FPN_INTEGRANTE": "V001", "FPN_MONTO": 100}]
        lineas = calcular_resumen(CONCEPTOS, prenomina, DISTRIBUCION)
        por_bucket = {l.tipo_centro_costo: l.monto_credito for l in lineas if l.concepto_codigo == "901"}
        self.assertAlmostEqual(por_bucket[BUCKET_OPE], 70.0)
        self.assertAlmostEqual(por_bucket[BUCKET_ADM], 30.0)

    def test_deduccion_no_bonificable_se_consolida_sin_dividir(self):
        prenomina = [{"FPN_TIPO": 1, "FPN_CONCEPTO": "900", "FPN_INTEGRANTE": "V001", "FPN_MONTO": 50}]
        lineas = calcular_resumen(CONCEPTOS, prenomina, DISTRIBUCION)
        self.assertEqual(len(lineas), 1)
        self.assertEqual(lineas[0].tipo_centro_costo, BUCKET_CONSOLIDADO)
        self.assertAlmostEqual(lineas[0].monto_credito, 50.0)

    def test_concepto_desconocido_se_ignora(self):
        prenomina = [{"FPN_TIPO": 0, "FPN_CONCEPTO": "999", "FPN_INTEGRANTE": "V001", "FPN_MONTO": 10}]
        self.assertEqual(calcular_resumen(CONCEPTOS, prenomina, DISTRIBUCION), [])

    def test_deduccion_no_bonificable_con_monto_cero_no_genera_linea(self):
        prenomina = [{"FPN_TIPO": 1, "FPN_CONCEPTO": "900", "FPN_INTEGRANTE": "V001", "FPN_MONTO": 0}]
        self.assertEqual(calcular_resumen(CONCEPTOS, prenomina, DISTRIBUCION), [])

    def test_constante_no_reconocida_se_ignora_en_distribucion(self):
        distribucion_con_constante_extra = DISTRIBUCION + [
            {"FNM_CONSTANTE": "XP01P", "FNM_INTEGRANTE": "V001", "FNM_VALORDEFECTO": 90},
        ]
        prenomina = [{"FPN_TIPO": 0, "FPN_CONCEPTO": "001", "FPN_INTEGRANTE": "V001", "FPN_MONTO": 1000}]
        lineas = calcular_resumen(CONCEPTOS, prenomina, distribucion_con_constante_extra)
        por_bucket = {l.tipo_centro_costo: l.monto_debito for l in lineas if l.concepto_codigo == "001"}
        self.assertAlmostEqual(por_bucket[BUCKET_OPE], 700.0)
        self.assertAlmostEqual(por_bucket[BUCKET_ADM], 300.0)
        self.assertNotIn("XP01P", por_bucket)
        self.assertEqual(len(lineas), 2)


class ValidarPorcentajesTests(unittest.TestCase):
    def test_detecta_trabajador_cuya_distribucion_no_suma_100(self):
        prenomina = [{"FPN_TIPO": 0, "FPN_CONCEPTO": "001", "FPN_INTEGRANTE": "V002", "FPN_MONTO": 1000}]
        distribucion = [
            {"FNM_CONSTANTE": "XPOPE", "FNM_INTEGRANTE": "V002", "FNM_VALORDEFECTO": 50},
        ]
        self.assertEqual(validar_porcentajes_distribucion(prenomina, distribucion), ["V002"])

    def test_no_reporta_trabajador_completo(self):
        prenomina = [{"FPN_TIPO": 0, "FPN_CONCEPTO": "001", "FPN_INTEGRANTE": "V001", "FPN_MONTO": 1000}]
        self.assertEqual(validar_porcentajes_distribucion(prenomina, DISTRIBUCION), [])

    def test_trabajador_sin_filas_de_distribucion_es_detectado(self):
        prenomina = [{"FPN_TIPO": 0, "FPN_CONCEPTO": "001", "FPN_INTEGRANTE": "V003", "FPN_MONTO": 500}]
        self.assertEqual(validar_porcentajes_distribucion(prenomina, DISTRIBUCION), ["V003"])

    def test_trabajador_en_distribucion_pero_fuera_de_prenomina_se_ignora(self):
        prenomina = [{"FPN_TIPO": 0, "FPN_CONCEPTO": "001", "FPN_INTEGRANTE": "V001", "FPN_MONTO": 1000}]
        distribucion = DISTRIBUCION + [
            {"FNM_CONSTANTE": "XPOPE", "FNM_INTEGRANTE": "V999", "FNM_VALORDEFECTO": 10},
        ]
        self.assertEqual(validar_porcentajes_distribucion(prenomina, distribucion), [])

    def test_detecta_porcentaje_individual_fuera_de_rango_aunque_sume_100(self):
        # -20 + 120 = 100: la validación por suma lo dejaba pasar, pero el bucket
        # negativo produciría una línea con monto_debito negativo en el asiento.
        prenomina = [{"FPN_TIPO": 0, "FPN_CONCEPTO": "001", "FPN_INTEGRANTE": "V004", "FPN_MONTO": 1000}]
        distribucion = [
            {"FNM_CONSTANTE": "XPOPE", "FNM_INTEGRANTE": "V004", "FNM_VALORDEFECTO": -20},
            {"FNM_CONSTANTE": "XPADM", "FNM_INTEGRANTE": "V004", "FNM_VALORDEFECTO": 120},
        ]
        self.assertAlmostEqual(sum(f["FNM_VALORDEFECTO"] for f in distribucion), 100.0)
        self.assertEqual(validar_porcentajes_distribucion(prenomina, distribucion), ["V004"])

    def test_porcentajes_en_los_limites_0_y_100_son_validos(self):
        prenomina = [{"FPN_TIPO": 0, "FPN_CONCEPTO": "001", "FPN_INTEGRANTE": "V005", "FPN_MONTO": 1000}]
        distribucion = [
            {"FNM_CONSTANTE": "XPOPE", "FNM_INTEGRANTE": "V005", "FNM_VALORDEFECTO": 100},
            {"FNM_CONSTANTE": "XPADM", "FNM_INTEGRANTE": "V005", "FNM_VALORDEFECTO": 0},
        ]
        self.assertEqual(validar_porcentajes_distribucion(prenomina, distribucion), [])

    def test_constante_no_reconocida_se_ignora_en_validacion(self):
        prenomina = [{"FPN_TIPO": 0, "FPN_CONCEPTO": "001", "FPN_INTEGRANTE": "V001", "FPN_MONTO": 1000}]
        distribucion_con_constante_extra = DISTRIBUCION + [
            {"FNM_CONSTANTE": "XP01P", "FNM_INTEGRANTE": "V001", "FNM_VALORDEFECTO": 90},
        ]
        self.assertEqual(validar_porcentajes_distribucion(prenomina, distribucion_con_constante_extra), [])


class ConceptosProvisionTipo5Tests(unittest.TestCase):
    CONCEPTOS_5 = CONCEPTOS + [
        {"FCO_CODIGO": "90005", "FCO_TIPO": 5, "FCO_DESCRIPCION": "A.P SEGURO SOCIAL", "FCO_BONIFICABLE": 1},
        {"FCO_CODIGO": "F1000", "FCO_TIPO": 5, "FCO_DESCRIPCION": "TOTAL DIAS", "FCO_BONIFICABLE": 0},
    ]
    PRENOMINA = [
        {"FPN_TIPO": 5, "FPN_CONCEPTO": "90005", "FPN_INTEGRANTE": "V001", "FPN_MONTO": 10},
        {"FPN_TIPO": 5, "FPN_CONCEPTO": "F1000", "FPN_INTEGRANTE": "V001", "FPN_MONTO": 22},
    ]

    def test_tipo_5_debita_por_centro_de_costo_y_acredita_consolidado_por_el_total(self):
        lineas = calcular_resumen(self.CONCEPTOS_5, self.PRENOMINA, DISTRIBUCION, conceptos_provision={"90005"})
        del_concepto = [l for l in lineas if l.concepto_codigo == "90005"]
        debitos = {l.tipo_centro_costo: l.monto_debito for l in del_concepto if l.monto_debito}
        self.assertAlmostEqual(debitos[BUCKET_OPE], 7.0)
        self.assertAlmostEqual(debitos[BUCKET_ADM], 3.0)
        credito = [l for l in del_concepto if l.tipo_centro_costo == BUCKET_CONSOLIDADO]
        self.assertEqual(len(credito), 1)
        self.assertAlmostEqual(credito[0].monto_credito, 10.0)
        self.assertAlmostEqual(sum(l.monto_debito for l in del_concepto), sum(l.monto_credito for l in del_concepto))

    def test_tipo_5_no_incorporado_se_ignora(self):
        lineas = calcular_resumen(self.CONCEPTOS_5, self.PRENOMINA, DISTRIBUCION, conceptos_provision={"90005"})
        self.assertNotIn("F1000", {l.concepto_codigo for l in lineas})
        sin_ninguno = calcular_resumen(self.CONCEPTOS_5, self.PRENOMINA, DISTRIBUCION)
        self.assertEqual(sin_ninguno, [])

    def test_credito_de_provision_cuadra_con_los_debitos_redondeados(self):
        # 3 trabajadores de 0,01 repartidos 70/30: cada debito se redondea a
        # 0,01/0,00 y el credito debe igualar esa suma, no el monto crudo.
        distribucion = [
            fila for t in ("A", "B", "C") for fila in (
                {"FNM_CONSTANTE": "XPOPE", "FNM_INTEGRANTE": t, "FNM_VALORDEFECTO": 70},
                {"FNM_CONSTANTE": "XPADM", "FNM_INTEGRANTE": t, "FNM_VALORDEFECTO": 30},
            )
        ]
        prenomina = [
            {"FPN_TIPO": 5, "FPN_CONCEPTO": "90005", "FPN_INTEGRANTE": t, "FPN_MONTO": 0.01} for t in ("A", "B", "C")
        ]
        lineas = calcular_resumen(self.CONCEPTOS_5, prenomina, distribucion, conceptos_provision={"90005"})
        self.assertAlmostEqual(sum(l.monto_debito for l in lineas), sum(l.monto_credito for l in lineas))


class OrdenYMarcaProvisionTests(unittest.TestCase):
    def test_provisiones_van_al_final_y_marcadas(self):
        conceptos = ConceptosProvisionTipo5Tests.CONCEPTOS_5
        prenomina = [
            {"FPN_TIPO": 5, "FPN_CONCEPTO": "90005", "FPN_INTEGRANTE": "V001", "FPN_MONTO": 10},
            {"FPN_TIPO": 0, "FPN_CONCEPTO": "001", "FPN_INTEGRANTE": "V001", "FPN_MONTO": 100},
        ]
        lineas = calcular_resumen(conceptos, prenomina, DISTRIBUCION, conceptos_provision={"90005"})
        self.assertEqual([l.es_provision for l in lineas], [False, False, True, True, True])
        self.assertEqual(lineas[-1].tipo_centro_costo, BUCKET_CONSOLIDADO)
