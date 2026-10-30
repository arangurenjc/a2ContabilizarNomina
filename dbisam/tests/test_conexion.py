import unittest
from pathlib import Path

from dbisam.conexion import conectar

DATA_DIR = str(Path(__file__).resolve().parents[2] / "DATA")


class ConectarTests(unittest.TestCase):
    def test_conecta_y_lee_tabla_real(self):
        conn = conectar(DATA_DIR)
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM a2Concepto")
        total = cur.fetchone()[0]
        conn.close()
        self.assertGreater(total, 0)

    def test_usa_dsn_distinto_si_se_indica(self):
        with self.assertRaises(Exception):
            conectar(DATA_DIR, dsn="DSN_QUE_NO_EXISTE")
