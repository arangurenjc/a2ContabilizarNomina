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


class ValidarPorcentajesTests(unittest.TestCase):
    def test_detecta_trabajador_cuya_distribucion_no_suma_100(self):
        distribucion = [
            {"FNM_CONSTANTE": "XPOPE", "FNM_INTEGRANTE": "V002", "FNM_VALORDEFECTO": 50},
        ]
        self.assertEqual(validar_porcentajes_distribucion(distribucion), ["V002"])

    def test_no_reporta_trabajador_completo(self):
        self.assertEqual(validar_porcentajes_distribucion(DISTRIBUCION), [])
