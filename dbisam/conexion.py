import pyodbc


def conectar(carpeta: str, dsn: str = "a2DATA", autocommit: bool = True) -> pyodbc.Connection:
    # Map DSN name to driver name for DBISAM (DSN doesn't support aggregates with CatalogName)
    dsn_to_driver = {
        "a2DATA": "DBISAM 4 ODBC Driver",
    }

    # Try using DRIVER first (more reliable with CatalogName + aggregates)
    driver_name = dsn_to_driver.get(dsn, dsn)
    try:
        cadena = f"DRIVER={driver_name};CatalogName={carpeta};"
        return pyodbc.connect(cadena, autocommit=autocommit)
    except Exception:
        # Fall back to DSN if DRIVER not found
        cadena = f"DSN={dsn};CatalogName={carpeta};"
        return pyodbc.connect(cadena, autocommit=autocommit)
