import re

PATRON_TABLA_VALIDA = re.compile(r"^[A-Za-z0-9_\-]+(?: [A-Za-z0-9_\-]+)*$")


def _filas_a_dicts(cursor) -> list[dict]:
    columnas = [c[0] for c in cursor.description]
    return [dict(zip(columnas, fila)) for fila in cursor.fetchall()]


def leer_conceptos(conn) -> list[dict]:
    cur = conn.cursor()
    cur.execute(
        "SELECT FCO_CODIGO, FCO_TIPO, FCO_DESCRIPCION, FCO_BONIFICABLE "
        "FROM a2Concepto WHERE FCO_TIPO IN (0, 1, 5)"
    )
    return _filas_a_dicts(cur)


def leer_prenomina(conn, tabla: str) -> list[dict]:
    if not PATRON_TABLA_VALIDA.fullmatch(tabla):
        raise ValueError(f"Nombre de tabla de prenómina inválido: {tabla!r}")
    cur = conn.cursor()
    cur.execute(
        f"SELECT FPN_TIPO, FPN_CONCEPTO, FPN_INTEGRANTE, FPN_MONTO "
        f'FROM "{tabla}" WHERE FPN_TIPO IN (0, 1, 5)'
    )
    return _filas_a_dicts(cur)


def leer_distribucion(conn) -> list[dict]:
    cur = conn.cursor()
    cur.execute(
        "SELECT FNM_CONSTANTE, FNM_INTEGRANTE, FNM_VALORDEFECTO "
        "FROM a2NominaDetalle WHERE FNM_CONSTANTE LIKE 'XP%'"
    )
    return _filas_a_dicts(cur)
