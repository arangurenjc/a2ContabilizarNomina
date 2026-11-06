import io
import unittest

import openpyxl
from django.test import TestCase
from django.urls import reverse

from procesos.excel import generar_excel
from procesos.models import CorridaNomina, CorridaNominaDetalle
from procesos.tests import sembrar_sistemas

CONTENT_TYPE_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


class GenerarExcelTests(unittest.TestCase):
    def test_genera_un_libro_con_las_filas_dadas(self):
        filas = [{"concepto": "Sueldo", "centro_costo": "OPE", "cuenta": "5101", "debito": 700.0, "credito": 0.0}]
        contenido = generar_excel(filas)
        libro = openpyxl.load_workbook(io.BytesIO(contenido))
        hoja = libro.active
        self.assertEqual(hoja.cell(row=1, column=1).value, "Concepto")
        self.assertEqual(hoja.cell(row=2, column=1).value, "Sueldo")
        self.assertEqual(hoja.cell(row=2, column=5).value, 0.0)


class ExportarPreliminarExcelViewTests(TestCase):
    def test_exportar_preliminar_excel_devuelve_xlsx(self):
        sistema_nomina, _, plantilla = sembrar_sistemas()

        respuesta = self.client.get(reverse("procesos:preliminar_excel"), {
            "periodo": "001",
            "sistema_nomina": sistema_nomina.pk,
            "plantilla": plantilla.pk, "sistema_contable": plantilla.sistema_contable_id,
        })

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta["Content-Type"], CONTENT_TYPE_XLSX)
        self.assertEqual(respuesta["Content-Disposition"], "attachment; filename=preliminar.xlsx")
        libro = openpyxl.load_workbook(io.BytesIO(respuesta.content))
        self.assertEqual(libro.active.cell(row=1, column=1).value, "Concepto")


class ExportarHistorialExcelViewTests(TestCase):
    def test_exportar_historial_excel_devuelve_xlsx(self):
        _, _, plantilla = sembrar_sistemas()
        corrida = CorridaNomina.objects.create(
            periodo="001", plantilla=plantilla, asiento_dbisam_id="5",
        )
        CorridaNominaDetalle.objects.create(
            corrida=corrida, concepto_codigo="001", concepto_descripcion="Sueldo",
            tipo_centro_costo="OPE", cuenta_contable_codigo="5101", monto_debito=700, monto_credito=0,
        )

        respuesta = self.client.get(reverse("procesos:historial_excel", args=[corrida.pk]))

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta["Content-Type"], CONTENT_TYPE_XLSX)
        self.assertEqual(respuesta["Content-Disposition"], f"attachment; filename=asiento_{corrida.periodo}.xlsx")
        libro = openpyxl.load_workbook(io.BytesIO(respuesta.content))
        self.assertEqual(libro.active.cell(row=1, column=1).value, "Concepto")
        self.assertEqual(libro.active.cell(row=2, column=1).value, "Sueldo")

    def test_exportar_historial_excel_con_pk_inexistente_devuelve_404(self):
        respuesta = self.client.get(reverse("procesos:historial_excel", args=[999999]))

        self.assertEqual(respuesta.status_code, 404)
