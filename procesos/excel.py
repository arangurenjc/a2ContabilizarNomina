import io

import openpyxl

ENCABEZADOS = ["Concepto", "Centro de costo", "Cuenta", "Débito", "Crédito"]


def generar_excel(filas: list[dict]) -> bytes:
    libro = openpyxl.Workbook()
    hoja = libro.active
    hoja.append(ENCABEZADOS)
    for fila in filas:
        hoja.append([fila["concepto"], fila["centro_costo"], fila["cuenta"], fila["debito"], fila["credito"]])
        # Excel muestra este formato según la configuración regional del PC
        # (miles/decimales con . y , en español).
        for celda in hoja[hoja.max_row][3:5]:
            celda.number_format = "#,##0.00"

    buffer = io.BytesIO()
    libro.save(buffer)
    return buffer.getvalue()
