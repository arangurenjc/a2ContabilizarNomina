import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from nomina.prenominas import (
    CarpetaPrenominasError,
    TrasladoNoPosible,
    carpeta_activas,
    carpeta_procesadas,
    finalizar_traslado,
    listar_tablas_activas,
    nombre_procesada,
    planificar_traslado,
    revertir,
    trasladar,
)


class ArbolPrenominas(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp(prefix="prenominas_"))
        self.activas = self.base / "Activas"
        self.procesadas = self.base / "Procesadas"
        self.activas.mkdir()
        self.procesadas.mkdir()

    def tearDown(self):
        shutil.rmtree(self.base, ignore_errors=True)

    def crear(self, carpeta, *nombres):
        for nombre in nombres:
            (carpeta / nombre).write_bytes(b"x")


class ListarTablasActivasTests(ArbolPrenominas):
    def test_lista_cada_dat_una_vez_sin_extension_y_acepta_guiones(self):
        self.crear(
            self.activas, "a2Prenomina_001-USD.dat", "a2Prenomina_001-USD.idx", "A2PRENOMINA22.DAT", "dbisam.lck",
            "notas.txt",
        )
        self.assertEqual(listar_tablas_activas(str(self.base)), ["A2PRENOMINA22", "a2Prenomina_001-USD"])

    def test_todo_lo_que_hay_en_activas_cuenta_aunque_no_diga_prenomina(self):
        self.crear(self.activas, "NOMINA_QUINCENAL.dat")
        self.assertEqual(listar_tablas_activas(str(self.base)), ["NOMINA_QUINCENAL"])

    def test_nombres_que_no_se_pueden_usar_en_sql_se_omiten(self):
        self.crear(self.activas, "buena.dat", "mala'nombre.dat", "mala;nombre.dat")
        self.assertEqual(listar_tablas_activas(str(self.base)), ["buena"])

    def test_nombres_con_espacio_interno_son_validos(self):
        # Caso real: "a2Prenomina-005 USD" en NOMINA0003\PRENOMINAS\Activas.
        self.crear(self.activas, "a2Prenomina-005 USD.dat", "a2Prenomina-005 USD.idx", "a2Prenomina_004-USD.dat")
        self.assertEqual(
            listar_tablas_activas(str(self.base)), ["a2Prenomina-005 USD", "a2Prenomina_004-USD"],
        )

    def test_subcarpetas_se_buscan_sin_distinguir_mayusculas(self):
        otra = Path(tempfile.mkdtemp(prefix="prenominas_may_"))
        try:
            (otra / "ACTIVAS").mkdir()
            (otra / "PROCESADAS").mkdir()
            (otra / "ACTIVAS" / "t1.dat").write_bytes(b"x")
            self.assertEqual(listar_tablas_activas(str(otra)), ["t1"])
            self.assertTrue(carpeta_procesadas(str(otra)).upper().endswith("PROCESADAS"))
        finally:
            shutil.rmtree(otra, ignore_errors=True)

    def test_carpeta_inexistente_o_sin_activas_devuelve_lista_vacia(self):
        self.assertEqual(listar_tablas_activas(r"C:\no\existe\esta\carpeta"), [])
        sin_activas = Path(tempfile.mkdtemp(prefix="prenominas_sin_"))
        try:
            self.assertEqual(listar_tablas_activas(str(sin_activas)), [])
            with self.assertRaises(CarpetaPrenominasError):
                carpeta_activas(str(sin_activas))
        finally:
            shutil.rmtree(sin_activas, ignore_errors=True)

    def test_oserror_generico_no_lanza_excepcion(self):
        with mock.patch("nomina.prenominas.os.listdir", side_effect=OSError("[WinError 21] not ready")):
            self.assertEqual(listar_tablas_activas(str(self.base)), [])


class NombreProcesadaTests(unittest.TestCase):
    def test_codigo_guion_bajo_periodo(self):
        self.assertEqual(nombre_procesada("EMP-USD", "002"), "EMP-USD_002")

    def test_caracteres_no_validos_para_un_archivo_se_rechazan(self):
        for codigo in ("EMP/USD", "EMP:USD", "EMP*", "A|B", "EMP "):
            with self.assertRaises(TrasladoNoPosible):
                nombre_procesada(codigo, "001")


class PlanificarTrasladoTests(ArbolPrenominas):
    def test_incluye_todos_los_archivos_de_la_tabla_conservando_la_extension(self):
        self.crear(self.activas, "a2Prenomina_001-USD.dat", "a2Prenomina_001-USD.idx", "a2Prenomina_001-USD.blb", "otra.dat")
        plan = planificar_traslado(str(self.base), "a2Prenomina_001-USD", "EMP-USD", "002")
        self.assertEqual(plan.tabla_destino, "EMP-USD_002")
        destinos = sorted(Path(d).name for _, d in plan.movimientos)
        self.assertEqual(destinos, ["EMP-USD_002.blb", "EMP-USD_002.dat", "EMP-USD_002.idx"])
        self.assertTrue(all(Path(o).parent == self.activas for o, _ in plan.movimientos))
        self.assertTrue(all(Path(d).parent == self.procesadas for _, d in plan.movimientos))

    def test_la_tabla_ya_no_esta_en_activas(self):
        with self.assertRaises(TrasladoNoPosible) as ctx:
            planificar_traslado(str(self.base), "inexistente", "P1", "001")
        self.assertIn("inexistente", str(ctx.exception))

    def test_si_el_destino_ya_existe_en_procesadas_no_se_puede(self):
        self.crear(self.activas, "t1.dat")
        self.crear(self.procesadas, "P1_001.dat")
        with self.assertRaises(TrasladoNoPosible) as ctx:
            planificar_traslado(str(self.base), "t1", "P1", "001")
        self.assertIn("P1_001", str(ctx.exception))

    def test_planificar_no_mueve_nada(self):
        self.crear(self.activas, "t1.dat", "t1.idx")
        planificar_traslado(str(self.base), "t1", "P1", "001")
        self.assertEqual(sorted(os.listdir(self.activas)), ["t1.dat", "t1.idx"])
        self.assertEqual(os.listdir(self.procesadas), [])


class TrasladarTests(ArbolPrenominas):
    def test_mueve_y_renombra_todos_los_archivos(self):
        self.crear(self.activas, "t1.dat", "t1.idx", "queda.dat")
        plan = planificar_traslado(str(self.base), "t1", "EMP-USD", "002")
        trasladar(plan)
        finalizar_traslado(plan)
        self.assertEqual(sorted(os.listdir(self.activas)), ["queda.dat"])
        self.assertEqual(sorted(os.listdir(self.procesadas)), ["EMP-USD_002.dat", "EMP-USD_002.idx"])

    def test_si_falla_a_la_mitad_devuelve_lo_ya_movido(self):
        self.crear(self.activas, "t1.dat", "t1.idx")
        plan = planificar_traslado(str(self.base), "t1", "P1", "001")
        real = os.rename
        llamadas = []

        def falla_en_la_segunda(origen, destino):
            llamadas.append(origen)
            if len(llamadas) == 2:
                raise PermissionError("archivo en uso")
            return real(origen, destino)

        with mock.patch("nomina.prenominas.os.rename", side_effect=falla_en_la_segunda):
            with self.assertRaises(TrasladoNoPosible) as ctx:
                trasladar(plan)
        self.assertIn("a2", str(ctx.exception).lower())
        self.assertEqual(sorted(os.listdir(self.activas)), ["t1.dat", "t1.idx"])
        self.assertEqual(os.listdir(self.procesadas), [])

    def test_revertir_devuelve_los_archivos_a_activas(self):
        self.crear(self.activas, "t1.dat", "t1.idx")
        plan = planificar_traslado(str(self.base), "t1", "P1", "001")
        trasladar(plan)
        revertir(plan)
        self.assertEqual(sorted(os.listdir(self.activas)), ["t1.dat", "t1.idx"])
        self.assertEqual(os.listdir(self.procesadas), [])
