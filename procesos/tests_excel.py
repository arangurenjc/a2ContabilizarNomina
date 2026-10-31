import io
import unittest

import openpyxl

from procesos.excel import generar_excel


class GenerarExcelTests(unittest.TestCase):
    def test_genera_un_libro_con_las_filas_dadas(self):
        filas = [{"concepto": "Sueldo", "centro_costo": "OPE", "cuenta": "5101", "debito": 700.0, "credito": 0.0}]
        contenido = generar_excel(filas)
        libro = openpyxl.load_workbook(io.BytesIO(contenido))
        hoja = libro.active
        self.assertEqual(hoja.cell(row=1, column=1).value, "Concepto")
        self.assertEqual(hoja.cell(row=2, column=1).value, "Sueldo")
        self.assertEqual(hoja.cell(row=2, column=5).value, 0.0)
