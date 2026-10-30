import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock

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

    def test_busca_driver_genericamente_por_dsn(self):
        """Unit test: DSN lookup via pyodbc.dataSources() works for any DSN."""
        fake_data_sources = {
            "a2DATA": "DBISAM 4 ODBC Driver",
            "OTRA_DSN": "Some Other Driver",
        }
        fake_conn = MagicMock()

        with patch("pyodbc.dataSources", return_value=fake_data_sources):
            with patch("pyodbc.connect", return_value=fake_conn) as mock_connect:
                # Test 1: First DSN (a2DATA)
                result = conectar(DATA_DIR, dsn="a2DATA")
                mock_connect.assert_called_with(
                    "DRIVER=DBISAM 4 ODBC Driver;CatalogName=" + DATA_DIR + ";",
                    autocommit=True,
                )
                self.assertEqual(result, fake_conn)

                # Test 2: Second DSN (OTRA_DSN)
                result = conectar(DATA_DIR, dsn="OTRA_DSN")
                mock_connect.assert_called_with(
                    "DRIVER=Some Other Driver;CatalogName=" + DATA_DIR + ";",
                    autocommit=True,
                )
                self.assertEqual(result, fake_conn)
