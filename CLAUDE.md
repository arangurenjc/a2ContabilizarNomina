# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this project is

A local (LAN) web application that reads payroll ("nómina") data out of a DBISAM database and generates, previews, saves and exports the consolidated accounting journal entry ("asiento contable") for a payroll run, broken down by cost center. It writes the entry into the **export/staging folder** of the selected accounting system; the accounting system itself imports from there by its own mechanism. No authentication (explicitly out of scope).

Full design: [`docs/superpowers/specs/2026-10-29-asiento-contable-nomina-design.md`](docs/superpowers/specs/2026-10-29-asiento-contable-nomina-design.md).
Implementation plan: [`docs/superpowers/plans/2026-10-29-asiento-contable-nomina-plan.md`](docs/superpowers/plans/2026-10-29-asiento-contable-nomina-plan.md).
Every ruling made during implementation: `.superpowers/sdd/2026-10-29-asiento-contable-nomina-plan/progress.md` (gitignored, but read it before changing anything — it records *why* several non-obvious choices were made).

## Status

Implemented and tested. All 16 planned tasks are complete, plus a final review fix wave.

## Technology stack

- **Python 3.12**, pinned. Do **not** upgrade: `pyodbc` 5.3.0 on Python 3.14 has a Unicode decoding bug that makes every real query against the DBISAM ODBC driver fail (metadata calls still work, so the breakage is not obvious). Virtualenv lives at `.venv\Scripts\python.exe`.
- **Django 4.2** — SQLite via the ORM for the app's own configuration and history.
- **pyodbc** — all DBISAM access, raw parameterized SQL, no ORM. There is no Django database backend for DBISAM.
- **openpyxl** — Excel export.
- **Waitress** — WSGI server (pure Python, native on Windows; no IIS/nginx).

## Commands

```
.venv\Scripts\python.exe manage.py test          # full suite
.venv\Scripts\python.exe manage.py check --deploy # deployment warnings
.venv\Scripts\python.exe manage.py migrate       # apply migrations
.venv\Scripts\python.exe run_waitress.py         # serve on 0.0.0.0:8000
```

If you start a server to smoke-test something, **stop it before you finish** — a previous session left an orphaned process listening on port 8000.

## Code layout

Two kinds of package, deliberately kept apart:

- **Plain (non-Django) packages** — the DBISAM/business layer, no Django dependency except where noted:
  - `dbisam/conexion.py` — `conectar(carpeta, dsn="a2DATA", autocommit=True)`, the single place that builds a DBISAM connection.
  - `nomina/lectura.py` — reads `a2Concepto` / `a2Prenomina` / `a2NominaDetalle`, returns lists of dicts.
  - `nomina/calculo.py` — `calcular_resumen(conceptos, prenomina, distribucion)` and `validar_porcentajes_distribucion(prenomina, distribucion, tolerancia=0.01)`. Pure functions, no DB and no Django.
  - `nomina/resumen.py` — `construir_resumen(lineas_calculo, plantilla)`; resolves accounts via `plantilla.mapeos` and the balancing account via `plantilla.cuenta_diferencia_codigo`, adds the balancing "diferencia" line. It does **not** import the Django ORM (or `cuentas.models`) at all — it only touches the `plantilla` object passed in, which the caller already resolved. (Verified by reading the file; if this changes again, correct this note.)
  - `nomina/escritura.py` — `grabar_asiento(conn, numero, descripcion, lineas, fecha, tipo=2) -> str`; the only code that writes to DBISAM.
  - `cuentas/catalogo.py` — reads the read-only `a2CCuentas` account catalog.
- **Django apps** — `configuracion` (`SistemaNomina` / `SistemaContable` CRUD), `cuentas` (`PlantillaContable` / `MapeoCuenta` CRUD — one `PlantillaContable` per sistema contable × sistema de nómina × tabla de prenómina, nesting its `MapeoCuenta` rows), `procesos` (preliminar, grabar, historial, Excel export), `config` (settings/urls/wsgi).

Templates live in the project-level `templates/` directory (not per app).

## DBISAM access: hard-won specifics

Each "system" (3 payroll folders, 2 accounting folders) is a separate DBISAM **folder**, not a separate database server. A single Windows DSN (`a2DATA`) serves all of them; the folder is overridden per connection.

- **Use `DRIVER=...;CatalogName=<folder>;`, never `DSN=...;CatalogName=<folder>;`.** The `DSN=` form fails on aggregate queries (COUNT/SUM) with DBISAM error #11013. `conectar()` resolves the driver name generically via `pyodbc.dataSources().get(dsn)`. All DBISAM access must go through `conectar()` — do not build connection strings elsewhere.
- **latin-1 / `SQL_CHAR` encoding is mandatory.** The driver rejects bound string parameters as "Invalid SQL data type (11047)" unless the connection declares `setencoding(encoding="latin-1", ctype=pyodbc.SQL_CHAR)`. `conectar()` does this once per connection, which is why no `cur.setinputsizes(...)` calls are needed anywhere.
  - Caveat: the matching `setdecoding` calls affect **result-set data only**, not the driver's diagnostic (error) messages. A driver error message with undecodable bytes can still surface as a `UnicodeDecodeError` that masks the real DBISAM error. Known, unsolved.
- **`DATA/` is the real fixture and must never be written to.** Tests that write copy the folder to a temp directory first (skipping `dbisam.lck`) — follow the pattern in `nomina/tests/test_escritura.py`.
- **Writes** use `autocommit=False` and a single transaction for header + lines, with explicit `conn.rollback()` on failure. `grabar_asiento` refuses an `autocommit=True` connection.
- `a2ContabDiario.NUMERO` is a `FixedChar(30)` **primary key with user-entered alphanumeric values** (e.g. `ANOMQ1026`). It is *not* auto-incremented; the user types it. Reusing one raises a duplicate-key error from the driver, so `procesos.views.grabar` checks for an existing `NUMERO` before writing.
- Header `TIPO = 2`, header `ESTATUS = 1` (changed from 0 at the user's explicit request), detail `ESTATUS = 1`. Fixed fields also written (user-specified): header `MANEJA_EFECTIVO=False, CMONEDA='1', FACTOR=1.0, USERCODE='1'`; detail `ASIENTO=0, MONTO_BASE_DEBE/HABER=0, DOC_REF=NUMERO[:20], DOC_FECHA=fecha del asiento, CMONEDA='1', FACTOR=1.0, USERCODE='1', DOCUMENTO=0`.
- `a2CCuentas` is filtered with `WHERE VISIBLE = 1 OR VISIBLE IS NULL` (every row in the real fixture has `VISIBLE = NULL`).

### Key tables

- `a2Concepto` — payment-concept catalog. `FCO_CODIGO` (5-digit codes, e.g. `10000`), `FCO_TIPO` (0 = asignación, 1 = deducción, 5 = apartado/provisión — ver regla 8; 2/3/4 no se usan), `FCO_DESCRIPCION`, `FCO_BONIFICABLE`.
- `a2Prenomina` — computed payroll per worker and concept. `FPN_CONCEPTO` (→ `FCO_CODIGO`), `FPN_INTEGRANTE` (worker id), `FPN_MONTO`. **Overwritten by every new payroll run** and has no period/date column — hence the SQLite snapshot in `CorridaNomina`/`CorridaNominaDetalle`. The table actually read at runtime is **not** hardcoded as `"a2Prenomina"` — it is `PlantillaContable.tabla_prenomina`, normally `"a2Prenomina"` but configurable per plantilla. A sistema de nómina folder can hold more than one "tipo prenómina" table (e.g. `a2PrenominaQuincenal`); any `*.dat` file in that folder whose name contains `"prenomina"` (case-insensitive) is discoverable via `configuracion:listar_tablas_prenomina` and selectable when creating/editing a `PlantillaContable`. All such tables are assumed to share `a2Prenomina`'s columns (`FPN_TIPO`, `FPN_CONCEPTO`, `FPN_INTEGRANTE`, `FPN_MONTO`) — confirmed by the user, not re-detected per table. The table name is interpolated into SQL text (never bound as a `?` parameter, since DBISAM can't bind an identifier), so it is validated against `nomina.lectura.PATRON_TABLA_VALIDA` (`^[A-Za-z0-9_]+$`) before use — the only identifier in the codebase handled this way.
- `a2NominaDetalle` — per-worker constants. The `XPOPE`/`XPADM`/`XPVTA` ones hold cost-center distribution percentages in `FNM_VALORDEFECTO` (0–100). Other `XP%` constants exist (`XP01P`, `XP02P`) and are **unrelated to the accounting entry — ignore them**.
- `a2CCuentas` — chart of accounts. **Read-only, never written.**
- `a2ContabDiario` / `a2ContabDiarioMov` — journal entry header / lines, written only in the accounting system's **export folder**.

## Domain rules for the accounting-entry consolidator

Reference SQL (validated by the user, superseded by the Python implementation): [`sql/consolidador_asiento_contable.sql`](sql/consolidador_asiento_contable.sql).

1. **Sign convention.** `a2Prenomina.FPN_MONTO` is stored **positive for both asignación and deducción rows** — verified against the real data (`FCO_TIPO=1` amounts range 0.01–2.15, zero negative values). The sign is applied by *where the amount goes*, not by its stored value: asignaciones go to `monto_debito`, deducciones to `monto_credito`. (Note: the design doc's §6.1 says deducciones are "stored negative" — that is wrong, and so was an earlier version of this file. Trust the code and this note.)
2. **Cost-center distribution** (OPE/ADM/VTA), using each worker's `XPOPE`/`XPADM`/`XPVTA` percentage from `a2NominaDetalle`:
   - Asignaciones are **always** distributed this way.
   - Deducciones are distributed this way **only when `FCO_BONIFICABLE = 1`**.
   - Resulting zero amounts are dropped.
3. **Consolidated bucket:** deducciones with `FCO_BONIFICABLE = 0` (e.g. SSO, BANAVIH) are posted as one amount, not split by cost center.
4. Results are grouped by concept + bucket (OPE/ADM/VTA/CONSOLIDADO) and each combination is resolved to an account via the chosen `PlantillaContable`'s `MapeoCuenta` rows (`plantilla.mapeos`). A missing mapping is reported as a *pendiente* and blocks saving.
5. **Balancing:** debits − credits is posted as one extra line on `PlantillaContable.cuenta_diferencia_codigo` (a plain `CharField`, not a separate model — there is no longer a `CuentaDiferencia` model), so the entry always closes at zero. An empty `cuenta_diferencia_codigo` is reported as a *pendiente*, same as the rest of this list.
6. For each worker in the current run, `XPOPE + XPADM + XPVTA` must sum to 100% **and** each individual percentage must be within [0, 100]. A worker with no distribution rows at all counts as 0% and is flagged. Validation is scoped to workers actually present in `a2Prenomina` for this run, not every worker in the folder.
7. An empty run (zero calculation lines) is reported as a *pendiente* and cannot be saved — never write a header with no detail rows.

8. **Conceptos tipo 5 (apartados/provisiones, `FCO_TIPO = 5`).** No son pagos al trabajador sino cálculos para provisionar un monto. Solo entran al asiento los tipo 5 que el usuario incorporó a la plantilla (tienen algún `MapeoCuenta` activo); los demás se ignoran sin avisar y nunca generan *pendientes* (hay ~72, muchos son días, bases o acumulados). Un tipo 5 incorporado genera: débito por centro de costo OPE/ADM/VTA (repartido con el % del trabajador, igual que una asignación) y **un crédito CONSOLIDADO** por la suma de esos débitos ya redondeados, así el concepto cierra en cero y no altera la línea de diferencia. Se configura con una cuenta por cada bucket (el CONSOLIDADO es la cuenta de crédito de la provisión). `calcular_resumen(..., conceptos_provision)` recibe los códigos incorporados; `procesos.views.calcular_resumen_corrida` los toma de `plantilla.mapeos`. `leer_conceptos`/`leer_prenomina`/`listar_conceptos` incluyen tipo 5.

9. **Carpeta de prenóminas (`SistemaNomina.ruta_carpeta_prenominas`).** Cada sistema de nómina tiene `PRENOMINAS\Activas` (prenóminas por contabilizar; todo `.dat` ahí es una prenómina, nombres con letras/números/`_`/`-`) y `PRENOMINAS\Procesadas`. La prenómina a usar la define cada `PlantillaContable.tabla_prenomina` (se elige entre las de Activas; puede haber tantas plantillas/prenóminas como el usuario quiera). El preliminar pide Periodo (solo dígitos, 001–999) y Descripción opcional (se agrega a la descripción del asiento); rechaza la plantilla si su tabla ya no está en Activas. `nomina/prenominas.py` hace listado y traslado. Al **grabar**, la tabla (todos sus archivos) se mueve a Procesadas renombrada `CODIGO_PERIODO` (código de la plantilla) *antes* de escribir el asiento; si el asiento falla se devuelve a Activas; si ya existe ese nombre en Procesadas no se graba. Nombres de tabla con guion se citan entre comillas dobles en el SQL.

## Known deferred items

Recorded in the ledger, deliberately not fixed: `float` instead of `Decimal` for money; duplicate-row aggregation differing between `calcular_resumen` and the validator (0 real occurrences); `FPN_MONTO = None` unhandled (0 NULLs in real data); concurrent writers to the same export folder; no full confirmation screen before saving (a hidden previewed-totals check substitutes for it); `ResumenAsiento.cuadra` is a misleading name (it means "no pendientes").
