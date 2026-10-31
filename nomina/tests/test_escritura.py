import datetime
import shutil
import tempfile
import unittest
from pathlib import Path

import pyodbc

from dbisam.conexion import conectar
from nomina.escritura import grabar_asiento
from nomina.resumen import LineaAsiento

DATA_DIR_ORIGINAL = Path(__file__).resolve().parents[2] / "DATA"


class GrabarAsientoTests(unittest.TestCase):
    def setUp(self):
        self.carpeta_temporal = tempfile.mkdtemp(prefix="dbisam_test_")
        for archivo in DATA_DIR_ORIGINAL.iterdir():
            if archivo.name != "dbisam.lck":
                shutil.copy(archivo, self.carpeta_temporal)

    def tearDown(self):
        shutil.rmtree(self.carpeta_temporal, ignore_errors=True)

    def test_graba_header_y_lineas_y_hace_commit(self):
        conn = conectar(self.carpeta_temporal, autocommit=False)
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM a2ContabDiario")
        antes_header = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM a2ContabDiarioMov")
        antes_detalle = cur.fetchone()[0]

        lineas = [
            LineaAsiento("001", "Sueldo", "OPE", "5101", 700.0, 0.0),
            LineaAsiento("900", "SSO", "CONSOLIDADO", "2101", 0.0, 700.0),
        ]
        numero = grabar_asiento(conn, "Nómina periodo 2026-10", lineas, datetime.date(2026, 10, 29))
        conn.close()

        conn_verificacion = conectar(self.carpeta_temporal)
        cur = conn_verificacion.cursor()
        cur.execute("SELECT COUNT(*) FROM a2ContabDiario")
        self.assertEqual(cur.fetchone()[0], antes_header + 1)
        # NOTA: el driver ODBC de DBISAM exige setinputsizes() explícito para
        # parámetros de cadena (ver docstring de grabar_asiento); sin esto, el
        # bind de `numero` (convertido a str porque NUMERO es FixedChar(30))
        # falla con "Invalid SQL data type (11047)".
        cur.setinputsizes([(pyodbc.SQL_VARCHAR, 30, 0)])
        cur.execute("SELECT COUNT(*) FROM a2ContabDiarioMov WHERE NUMERO = ?", str(numero))
        self.assertEqual(cur.fetchone()[0], 2)
        conn_verificacion.close()
