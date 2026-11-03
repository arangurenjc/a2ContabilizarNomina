from dbisam.conexion import conectar


def listar_cuentas(ruta_carpeta: str, dsn: str = "a2DATA") -> list[dict]:
    conn = conectar(ruta_carpeta, dsn)
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT CODIGO, DESCRIPCION, MOVIMIENTO FROM a2CCuentas "
            "WHERE VISIBLE = 1 OR VISIBLE IS NULL ORDER BY CODIGO"
        )
        # `MOVIMIENTO` marca las cuentas de nivel 6 (el nivel más detallado del
        # plan de cuentas): solo esas pueden recibir asientos directamente. Las
        # de niveles 1-5 son cuentas "de mayor"/agrupadoras y se muestran para
        # dar contexto en el buscador, pero no son seleccionables.
        return [
            {
                "codigo": fila.CODIGO,
                "descripcion": fila.DESCRIPCION,
                "seleccionable": bool(fila.MOVIMIENTO),
            }
            for fila in cur.fetchall()
        ]
    finally:
        conn.close()


def listar_conceptos(ruta_carpeta: str, dsn: str = "a2DATA") -> list[dict]:
    conn = conectar(ruta_carpeta, dsn)
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT FCO_CODIGO, FCO_DESCRIPCION FROM a2Concepto WHERE FCO_TIPO IN (0, 1, 5) ORDER BY FCO_CODIGO"
        )
        return [{"codigo": fila.FCO_CODIGO, "descripcion": fila.FCO_DESCRIPCION} for fila in cur.fetchall()]
    finally:
        conn.close()
