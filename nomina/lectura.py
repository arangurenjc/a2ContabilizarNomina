def _filas_a_dicts(cursor) -> list[dict]:
    columnas = [c[0] for c in cursor.description]
    return [dict(zip(columnas, fila)) for fila in cursor.fetchall()]


def leer_conceptos(conn) -> list[dict]:
    cur = conn.cursor()
    cur.execute(
        "SELECT FCO_CODIGO, FCO_TIPO, FCO_DESCRIPCION, FCO_BONIFICABLE "
        "FROM a2Concepto WHERE FCO_TIPO IN (0, 1)"
    )
    return _filas_a_dicts(cur)


def leer_prenomina(conn) -> list[dict]:
    cur = conn.cursor()
    cur.execute(
        "SELECT FPN_TIPO, FPN_CONCEPTO, FPN_INTEGRANTE, FPN_MONTO "
        "FROM a2Prenomina WHERE FPN_TIPO IN (0, 1)"
    )
    return _filas_a_dicts(cur)


def leer_distribucion(conn) -> list[dict]:
    cur = conn.cursor()
    cur.execute(
        "SELECT FNM_CONSTANTE, FNM_INTEGRANTE, FNM_VALORDEFECTO "
        "FROM a2NominaDetalle WHERE FNM_CONSTANTE LIKE 'XP%'"
    )
    return _filas_a_dicts(cur)
