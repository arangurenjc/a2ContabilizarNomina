import unittest
from pathlib import Path

from cuentas.catalogo import listar_cuentas

DATA_DIR = str(Path(__file__).resolve().parents[1] / "DATA")


class ListarCuentasTests(unittest.TestCase):
    def test_lista_cuentas_del_catalogo_real(self):
        cuentas = listar_cuentas(DATA_DIR)
        self.assertGreater(len(cuentas), 0)
        self.assertIn("codigo", cuentas[0])
        self.assertIn("descripcion", cuentas[0])
        self.assertIn("seleccionable", cuentas[0])

    def test_solo_las_cuentas_de_nivel_6_son_seleccionables(self):
        # `MOVIMIENTO` marca las cuentas de nivel 6 (las que pueden recibir
        # asientos directamente); las de niveles 1-5 son agrupadoras/"de
        # mayor" y deben venir marcadas como no seleccionables.
        cuentas = listar_cuentas(DATA_DIR)
        nivel_1 = next(c for c in cuentas if c["codigo"] == "1")
        nivel_6 = next(c for c in cuentas if c["codigo"] == "1110101001")
        self.assertFalse(nivel_1["seleccionable"])
        self.assertTrue(nivel_6["seleccionable"])
