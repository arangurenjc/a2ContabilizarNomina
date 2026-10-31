import pyodbc


def grabar_asiento(conn, descripcion: str, lineas: list, fecha, tipo: str = "99") -> int:
    """
    Graba el header del asiento en a2ContabDiario y sus líneas en a2ContabDiarioMov,
    dentro de la transacción de la conexión dada (autocommit=False), y hace commit.

    Nota sobre el driver DBISAM: el campo NUMERO es FixedChar(30) (no numérico) y
    contiene valores alfanuméricos preexistentes (ej. "ANOMQ1026"), así que el
    siguiente número se calcula en Python ignorando los valores no numéricos, en vez
    de "SELECT MAX(NUMERO)" en SQL (el driver rechaza COALESCE(MAX(char), 0) por
    choque de tipos). Además, el driver ODBC de DBISAM exige `cur.setinputsizes(...)`
    declarando explícitamente SQL_VARCHAR para cualquier parámetro de cadena — sin
    eso, el bind de un parámetro string falla con "Invalid SQL data type (11047)".
    """
    cur = conn.cursor()

    cur.execute("SELECT NUMERO FROM a2ContabDiario")
    max_numero = 0
    for (numero_existente,) in cur.fetchall():
        try:
            max_numero = max(max_numero, int(str(numero_existente).strip()))
        except (TypeError, ValueError):
            continue
    numero = max_numero + 1

    total_debito = round(sum(l.monto_debito for l in lineas), 2)
    total_credito = round(sum(l.monto_credito for l in lineas), 2)
    tipo_int = int(tipo)

    cur.setinputsizes([
        (pyodbc.SQL_VARCHAR, 30, 0),   # NUMERO
        None,                          # FECHA
        None,                          # TIPO
        (pyodbc.SQL_VARCHAR, 100, 0),  # DESCRIPCION
        None,                          # MONTO_DEBE
        None,                          # MONTO_HABER
        None,                          # NO_MOVIMIENTOS
    ])
    cur.execute(
        "INSERT INTO a2ContabDiario "
        "(NUMERO, FECHA, TIPO, DESCRIPCION, MONTO_DEBE, MONTO_HABER, NO_MOVIMIENTOS) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        str(numero), fecha, tipo_int, descripcion, total_debito, total_credito, len(lineas),
    )

    for indice, linea in enumerate(lineas, start=1):
        cur.setinputsizes([
            (pyodbc.SQL_VARCHAR, 30, 0),   # NUMERO
            None,                          # LINEA
            None,                          # FECHA
            None,                          # TIPO
            None,                          # ESTATUS
            (pyodbc.SQL_VARCHAR, 30, 0),   # CUENTA
            (pyodbc.SQL_VARCHAR, 30, 0),   # CCOSTO
            (pyodbc.SQL_VARCHAR, 50, 0),   # DESCRIPCION
            None,                          # MONTO_DEBE
            None,                          # MONTO_HABER
        ])
        cur.execute(
            # ESTATUS es NOT NULL en a2ContabDiarioMov (el brief original no lo
            # incluía y el INSERT fallaba con el error DBISAM #9732). Se usa 1,
            # igual al valor presente en el 100% de las filas existentes de esta
            # tabla en el fixture DATA/; el significado real de ESTATUS no está
            # documentado en el spec — ver nota en el reporte de esta tarea.
            "INSERT INTO a2ContabDiarioMov "
            "(NUMERO, LINEA, FECHA, TIPO, ESTATUS, CUENTA, CCOSTO, DESCRIPCION, MONTO_DEBE, MONTO_HABER) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            str(numero), indice, fecha, tipo_int, 1, linea.cuenta_contable_codigo, linea.tipo_centro_costo,
            linea.concepto_descripcion, linea.monto_debito, linea.monto_credito,
        )

    conn.commit()
    return numero
