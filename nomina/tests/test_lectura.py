import shutil
import tempfile
from pathlib import Path

from django.test import TestCase

from dbisam.conexion import conectar
from nomina.lectura import leer_prenomina

DATA_DIR = str(Path(__file__).resolve().parents[2] / "DATA")


class LeerPrenominaTests(TestCase):
    def setUp(self):
        self.carpeta = tempfile.mkdtemp(prefix="dbisam_test_lectura_")
        for archivo in Path(DATA_DIR).iterdir():
            if archivo.name != "dbisam.lck":
                shutil.copy(archivo, self.carpeta)

    def tearDown(self):
        shutil.rmtree(self.carpeta, ignore_errors=True)

    def test_lee_de_la_tabla_indicada(self):
        conn = conectar(self.carpeta, "a2DATA")
        try:
            filas = leer_prenomina(conn, "a2Prenomina")
        finally:
            conn.close()
        self.assertTrue(filas)
        self.assertIn("FPN_MONTO", filas[0])

    def test_nombre_de_tabla_invalido_lanza_value_error_sin_tocar_la_bd(self):
        conn = conectar(self.carpeta, "a2DATA")
        try:
            with self.assertRaises(ValueError):
                leer_prenomina(conn, "a2Prenomina; DROP TABLE a2Prenomina")
            with self.assertRaises(ValueError):
                leer_prenomina(conn, "a2Prenomina WHERE 1=1")
        finally:
            conn.close()

    def test_no_lee_de_otra_tabla_del_mismo_esquema(self):
        """Copia a2Prenomina.* a un segundo nombre de tabla y comprueba que
        pedir la original no se cuela con datos de la copia ni viceversa."""
        import pyodbc

        for extension in (".dat", ".idx", ".blb"):
            origen = Path(self.carpeta) / f"a2Prenomina{extension}"
            destino = Path(self.carpeta) / f"a2PrenominaOtra{extension}"
            if origen.exists():
                shutil.copy(origen, destino)

        conn = conectar(self.carpeta, "a2DATA")
        try:
            cur = conn.cursor()
            cur.execute("DELETE FROM a2PrenominaOtra")
            conn.commit()
            filas_otra = leer_prenomina(conn, "a2PrenominaOtra")
            filas_original = leer_prenomina(conn, "a2Prenomina")
        finally:
            conn.close()
        self.assertEqual(filas_otra, [])
        self.assertTrue(filas_original)
