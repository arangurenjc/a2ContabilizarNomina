import pyodbc


def conectar(carpeta: str, dsn: str = "a2DATA", autocommit: bool = True) -> pyodbc.Connection:
    """
    Connect to a DBISAM database folder via ODBC DSN.

    Uses DRIVER= (not DSN=) with CatalogName because the DBISAM 4 ODBC driver
    fails on aggregate queries (COUNT, SUM, etc.) when using DSN=;CatalogName=.
    See DBISAM error #11013 "Access denied to table or backup file".
    """
    # Look up registered DSN to get its driver name
    data_sources = pyodbc.dataSources()
    driver = data_sources.get(dsn)

    if driver is None:
        raise ValueError(f"DSN '{dsn}' no está registrado en este equipo")

    cadena = f"DRIVER={driver};CatalogName={carpeta};"
    conn = pyodbc.connect(cadena, autocommit=autocommit)

    # El driver ODBC de DBISAM 4 rechaza el bind de cualquier parámetro de
    # cadena ("Invalid SQL data type (11047) (SQLBindParameter)") a menos que
    # se le declare explícitamente como SQL_CHAR (ANSI) en vez del SQL_WCHAR
    # (ancho) que pyodbc usa por defecto para str en Python 3. Fijar esto acá,
    # una sola vez por conexión, evita tener que llamar cur.setinputsizes(...)
    # en cada INSERT/UPDATE/SELECT con parámetros de texto en todo el proyecto.
    # setdecoding es la contraparte para lecturas: además de mantener
    # consistencia con el encoding de escritura, evita que un mensaje de error
    # del propio driver (que puede incluir texto con acentos) rompa con
    # UnicodeDecodeError y oculte el error real de DBISAM.
    conn.setencoding(encoding="latin-1", ctype=pyodbc.SQL_CHAR)
    conn.setdecoding(pyodbc.SQL_CHAR, encoding="latin-1")
    conn.setdecoding(pyodbc.SQL_WCHAR, encoding="latin-1")

    return conn
