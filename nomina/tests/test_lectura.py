import unittest
from pathlib import Path

from dbisam.conexion import conectar
from nomina.lectura import leer_conceptos, leer_distribucion, leer_prenomina

DATA_DIR = str(Path(__file__).resolve().parents[2] / "DATA")


class LecturaTests(unittest.TestCase):
    def setUp(self):
        self.conn = conectar(DATA_DIR)

    def tearDown(self):
        self.conn.close()

    def test_leer_conceptos_devuelve_filas_con_campos_esperados(self):
        conceptos = leer_conceptos(self.conn)
        self.assertGreater(len(conceptos), 0)
        primero = conceptos[0]
        for campo in ("FCO_CODIGO", "FCO_TIPO", "FCO_DESCRIPCION", "FCO_BONIFICABLE"):
            self.assertIn(campo, primero)

    def test_leer_prenomina_devuelve_filas(self):
        filas = leer_prenomina(self.conn)
        self.assertGreater(len(filas), 0)
        for campo in ("FPN_TIPO", "FPN_CONCEPTO", "FPN_INTEGRANTE", "FPN_MONTO"):
            self.assertIn(campo, filas[0])

    def test_leer_distribucion_solo_trae_constantes_xp(self):
        filas = leer_distribucion(self.conn)
        self.assertGreater(len(filas), 0)
        for fila in filas:
            self.assertTrue(fila["FNM_CONSTANTE"].startswith("XP"))
