from dbisam.conexion import conectar


def listar_cuentas(ruta_carpeta: str, dsn: str = "a2DATA") -> list[dict]:
    conn = conectar(ruta_carpeta, dsn)
    try:
        cur = conn.cursor()
        cur.execute("SELECT CODIGO, DESCRIPCION FROM a2CCuentas WHERE VISIBLE = 1 OR VISIBLE IS NULL ORDER BY CODIGO")
        return [{"codigo": fila.CODIGO, "descripcion": fila.DESCRIPCION} for fila in cur.fetchall()]
    finally:
        conn.close()
