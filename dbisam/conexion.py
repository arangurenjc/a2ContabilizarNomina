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
    return pyodbc.connect(cadena, autocommit=autocommit)
