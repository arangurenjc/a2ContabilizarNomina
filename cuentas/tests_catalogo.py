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
