# Valores fijos que a2 espera en el asiento (indicados por el usuario).
ESTATUS_ENCABEZADO = 1
MONEDA = "1"
FACTOR = 1.00
USUARIO = "1"


def grabar_asiento(conn, numero: str, descripcion: str, lineas: list, fecha, tipo: int = 2) -> str:
    """
    Graba el header del asiento en a2ContabDiario y sus líneas en a2ContabDiarioMov,
    dentro de la transacción de la conexión dada (autocommit=False), y hace commit.

    `numero` es el número de comprobante que el usuario escribe manualmente (no se
    calcula ningún autoincremento acá): se usa tal cual, tanto en el header como en
    cada línea de detalle, y se retorna de vuelta para que el llamador lo use (por
    ejemplo para guardarlo en `CorridaNomina.asiento_dbisam_id`).

    Requiere que `conn` tenga autocommit=False (ver `dbisam.conexion.conectar`),
    para que header + líneas queden en una sola transacción. Si cualquier parte
    falla (ej. una cuenta inválida), se hace rollback antes de relanzar la
    excepción, para no dejar un asiento a medio grabar.

    Nota: el bind de parámetros de cadena contra este driver DBISAM requiere que
    la conexión declare encoding="latin-1"/ctype=SQL_CHAR explícitamente (ver
    `dbisam.conexion.conectar`); esta función asume que `conn` viene de ahí.
    """
    if conn.autocommit:
        raise ValueError("grabar_asiento requiere una conexión con autocommit=False")

    # NUMERO es FixedChar(30) en a2ContabDiario/a2ContabDiarioMov. El driver
    # inserta un valor más largo sin error, truncándolo a 30 caracteres en
    # silencio — pero grabar_asiento seguiría devolviendo el `numero` original
    # (sin truncar), que ya no coincidiría con ninguna fila real. Se rechaza
    # explícitamente en vez de truncar: `numero` lo escribe el usuario a mano
    # y debe ser exactamente lo que se guarda, no una versión acortada que no
    # pidió.
    if len(numero) > 30:
        raise ValueError(f"numero no puede exceder 30 caracteres (recibido: {len(numero)})")

    cur = conn.cursor()
    # DOC_REF es VARCHAR(20) (NUMERO admite 30): se trunca explícitamente.
    doc_ref = numero[:20]

    try:
        total_debito = round(sum(l.monto_debito for l in lineas), 2)
        total_credito = round(sum(l.monto_credito for l in lineas), 2)

        # DESCRIPCION es VARCHAR(100) en a2ContabDiario y VARCHAR(50) en
        # a2ContabDiarioMov; se trunca explícitamente en Python en vez de dejar
        # que el driver lo haga en silencio (17 de 279 conceptos reales superan
        # los 50 caracteres).
        descripcion_header = descripcion[:100]

        cur.execute(
            "INSERT INTO a2ContabDiario "
            "(NUMERO, FECHA, TIPO, ESTATUS, DESCRIPCION, MONTO_DEBE, MONTO_HABER, NO_MOVIMIENTOS, "
            "MANEJA_EFECTIVO, CMONEDA, FACTOR, USERCODE) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            numero, fecha, tipo, ESTATUS_ENCABEZADO, descripcion_header, total_debito, total_credito, len(lineas),
            False, MONEDA, FACTOR, USUARIO,
        )

        for indice, linea in enumerate(lineas, start=1):
            cur.execute(
                "INSERT INTO a2ContabDiarioMov "
                "(NUMERO, LINEA, FECHA, TIPO, ESTATUS, CUENTA, CCOSTO, DESCRIPCION, MONTO_DEBE, MONTO_HABER, "
                "ASIENTO, MONTO_BASE_DEBE, MONTO_BASE_HABER, DOC_REF, DOC_FECHA, CMONEDA, FACTOR, USERCODE, DOCUMENTO) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                numero, indice, fecha, tipo, 1, linea.cuenta_contable_codigo, linea.tipo_centro_costo,
                linea.concepto_descripcion[:50], linea.monto_debito, linea.monto_credito,
                0, 0.0, 0.0, doc_ref, fecha, MONEDA, FACTOR, USUARIO, 0,
            )

        conn.commit()
    except Exception:
        conn.rollback()
        raise

    return numero
