import datetime
import shutil
import tempfile
import unittest
from pathlib import Path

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
        numero = grabar_asiento(conn, "TEST001", "Nómina periodo 2026-10", lineas, datetime.date(2026, 10, 29))
        conn.close()

        self.assertEqual(numero, "TEST001")

        conn_verificacion = conectar(self.carpeta_temporal)
        cur = conn_verificacion.cursor()

        cur.execute("SELECT COUNT(*) FROM a2ContabDiario")
        self.assertEqual(cur.fetchone()[0], antes_header + 1)

        cur.execute("SELECT NUMERO, TIPO, ESTATUS FROM a2ContabDiario WHERE NUMERO = ?", numero)
        fila_header = cur.fetchone()
        self.assertEqual(fila_header.NUMERO, "TEST001")
        self.assertEqual(fila_header.TIPO, 2)
        self.assertEqual(fila_header.ESTATUS, 1)

        cur.execute(
            "SELECT MANEJA_EFECTIVO, CMONEDA, FACTOR, USERCODE FROM a2ContabDiario WHERE NUMERO = ?", numero,
        )
        fijos = cur.fetchone()
        self.assertIs(fijos.MANEJA_EFECTIVO, False)
        self.assertEqual((fijos.CMONEDA, fijos.FACTOR, fijos.USERCODE), ("1", 1.0, "1"))

        cur.execute(
            "SELECT ASIENTO, MONTO_BASE_DEBE, MONTO_BASE_HABER, DOC_REF, DOC_FECHA, CMONEDA, FACTOR, USERCODE, "
            "DOCUMENTO FROM a2ContabDiarioMov WHERE NUMERO = ?", numero,
        )
        filas_fijos = cur.fetchall()
        self.assertEqual(len(filas_fijos), 2)
        for f in filas_fijos:
            self.assertEqual((f.ASIENTO, f.MONTO_BASE_DEBE, f.MONTO_BASE_HABER), (0, 0.0, 0.0))
            self.assertEqual(f.DOC_REF, "TEST001")
            self.assertEqual(f.DOC_FECHA, datetime.date(2026, 10, 29))
            self.assertEqual((f.CMONEDA, f.FACTOR, f.USERCODE, f.DOCUMENTO), ("1", 1.0, "1", 0))

        cur.execute("SELECT COUNT(*) FROM a2ContabDiarioMov")
        self.assertEqual(cur.fetchone()[0], antes_detalle + 2)
        cur.execute("SELECT COUNT(*) FROM a2ContabDiarioMov WHERE NUMERO = ?", numero)
        self.assertEqual(cur.fetchone()[0], 2)

        cur.execute(
            "SELECT LINEA, TIPO, ESTATUS, CUENTA, CCOSTO, DESCRIPCION, MONTO_DEBE, MONTO_HABER "
            "FROM a2ContabDiarioMov WHERE NUMERO = ? ORDER BY LINEA",
            numero,
        )
        filas = cur.fetchall()
        self.assertEqual(len(filas), 2)

        self.assertEqual(filas[0].LINEA, 1)
        self.assertEqual(filas[0].TIPO, 2)
        self.assertEqual(filas[0].ESTATUS, 1)
        self.assertEqual(filas[0].CUENTA, "5101")
        self.assertEqual(filas[0].CCOSTO, "OPE")
        self.assertEqual(filas[0].DESCRIPCION, "Sueldo")
        self.assertAlmostEqual(filas[0].MONTO_DEBE, 700.0)
        self.assertAlmostEqual(filas[0].MONTO_HABER, 0.0)

        self.assertEqual(filas[1].LINEA, 2)
        self.assertEqual(filas[1].CUENTA, "2101")
        self.assertEqual(filas[1].CCOSTO, "CONSOLIDADO")
        self.assertAlmostEqual(filas[1].MONTO_DEBE, 0.0)
        self.assertAlmostEqual(filas[1].MONTO_HABER, 700.0)

        conn_verificacion.close()

    def test_trunca_descripcion_larga_de_linea_a_50_caracteres(self):
        conn = conectar(self.carpeta_temporal, autocommit=False)

        descripcion_larga = "X" * 59  # igual al caso real más largo encontrado en a2Concepto
        lineas = [
            LineaAsiento("001", descripcion_larga, "OPE", "5101", 100.0, 0.0),
        ]
        numero = grabar_asiento(conn, "TEST002", "Asiento con descripción larga", lineas, datetime.date(2026, 10, 29))
        conn.close()

        conn_verificacion = conectar(self.carpeta_temporal)
        cur = conn_verificacion.cursor()
        cur.execute("SELECT DESCRIPCION FROM a2ContabDiarioMov WHERE NUMERO = ?", numero)
        descripcion_guardada = cur.fetchone()[0]
        self.assertEqual(len(descripcion_guardada), 50)
        self.assertEqual(descripcion_guardada, descripcion_larga[:50])
        conn_verificacion.close()

    def test_hace_rollback_si_una_linea_falla_a_mitad_de_camino(self):
        conn = conectar(self.carpeta_temporal, autocommit=False)
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM a2ContabDiario")
        antes_header = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM a2ContabDiarioMov")
        antes_detalle = cur.fetchone()[0]

        lineas = [
            LineaAsiento("001", "Sueldo", "OPE", "5101", 700.0, 0.0),
            # CUENTA es NOT NULL en a2ContabDiarioMov: una línea sin cuenta
            # contable mapeada (ej. la cuenta fue eliminada de A2CCUENTAS
            # entre el preliminar y el guardado) hace que el INSERT falle
            # a mitad del bucle, después de que la primera línea ya se
            # insertó con éxito dentro de la misma transacción.
            LineaAsiento("900", "SSO", "CONSOLIDADO", None, 0.0, 700.0),
        ]

        with self.assertRaises(Exception):
            grabar_asiento(conn, "TEST003", "Asiento que debe fallar", lineas, datetime.date(2026, 10, 29))

        # Verificación clave: NO se cierra `conn` antes de volver a consultar.
        # Si grabar_asiento no hiciera rollback() explícito, la primera línea
        # (insertada con éxito antes de que la segunda fallara) seguiría
        # visible dentro de esta misma transacción/conexión aunque nunca se
        # haya hecho commit — por eso cerrar la conexión antes de verificar
        # no demostraría nada (la mayoría de los drivers ODBC hacen rollback
        # automático al cerrar una conexión sin commit, lo que ocultaría la
        # ausencia de un rollback explícito dentro de la función).
        cur.execute("SELECT COUNT(*) FROM a2ContabDiario")
        self.assertEqual(cur.fetchone()[0], antes_header)
        cur.execute("SELECT COUNT(*) FROM a2ContabDiarioMov")
        self.assertEqual(cur.fetchone()[0], antes_detalle)
        conn.close()

    def test_rechaza_conexion_con_autocommit_true(self):
        conn = conectar(self.carpeta_temporal, autocommit=True)
        lineas = [LineaAsiento("001", "Sueldo", "OPE", "5101", 700.0, 0.0)]
        with self.assertRaises(ValueError):
            grabar_asiento(conn, "TEST004", "Asiento", lineas, datetime.date(2026, 10, 29))
        conn.close()

    def test_rechaza_numero_mayor_a_30_caracteres(self):
        conn = conectar(self.carpeta_temporal, autocommit=False)
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM a2ContabDiario")
        antes_header = cur.fetchone()[0]

        # NUMERO es FixedChar(30): el driver aceptaría un valor más largo
        # truncándolo en silencio a 30 caracteres, lo que haría que el
        # `numero` devuelto ya no coincida con ninguna fila real. Debe
        # rechazarse en vez de truncarse.
        numero_muy_largo = "X" * 31
        lineas = [LineaAsiento("001", "Sueldo", "OPE", "5101", 700.0, 0.0)]
        with self.assertRaises(ValueError):
            grabar_asiento(conn, numero_muy_largo, "Asiento", lineas, datetime.date(2026, 10, 29))

        cur.execute("SELECT COUNT(*) FROM a2ContabDiario")
        self.assertEqual(cur.fetchone()[0], antes_header)
        conn.close()
