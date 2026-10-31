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
  - `nomina/resumen.py` — `construir_resumen(lineas_calculo, sistema_contable, tipo_nomina)`; resolves accounts via the SQLite mapping, adds the balancing "diferencia" line. (This one *does* import the Django ORM — noted as a minor layering wart, deferred.)
  - `nomina/escritura.py` — `grabar_asiento(conn, numero, descripcion, lineas, fecha, tipo=2) -> str`; the only code that writes to DBISAM.
  - `cuentas/catalogo.py` — reads the read-only `a2CCuentas` account catalog.
- **Django apps** — `configuracion` (`SistemaNomina` / `SistemaContable` CRUD), `cuentas` (`TipoNomina` / `MapeoCuenta` / `CuentaDiferencia` CRUD), `procesos` (preliminar, grabar, historial, Excel export), `config` (settings/urls/wsgi).

Templates live in the project-level `templates/` directory (not per app).

## DBISAM access: hard-won specifics

Each "system" (3 payroll folders, 2 accounting folders) is a separate DBISAM **folder**, not a separate database server. A single Windows DSN (`a2DATA`) serves all of them; the folder is overridden per connection.

- **Use `DRIVER=...;CatalogName=<folder>;`, never `DSN=...;CatalogName=<folder>;`.** The `DSN=` form fails on aggregate queries (COUNT/SUM) with DBISAM error #11013. `conectar()` resolves the driver name generically via `pyodbc.dataSources().get(dsn)`. All DBISAM access must go through `conectar()` — do not build connection strings elsewhere.
- **latin-1 / `SQL_CHAR` encoding is mandatory.** The driver rejects bound string parameters as "Invalid SQL data type (11047)" unless the connection declares `setencoding(encoding="latin-1", ctype=pyodbc.SQL_CHAR)`. `conectar()` does this once per connection, which is why no `cur.setinputsizes(...)` calls are needed anywhere.
  - Caveat: the matching `setdecoding` calls affect **result-set data only**, not the driver's diagnostic (error) messages. A driver error message with undecodable bytes can still surface as a `UnicodeDecodeError` that masks the real DBISAM error. Known, unsolved.
- **`DATA/` is the real fixture and must never be written to.** Tests that write copy the folder to a temp directory first (skipping `dbisam.lck`) — follow the pattern in `nomina/tests/test_escritura.py`.
- **Writes** use `autocommit=False` and a single transaction for header + lines, with explicit `conn.rollback()` on failure. `grabar_asiento` refuses an `autocommit=True` connection.
- `a2ContabDiario.NUMERO` is a `FixedChar(30)` **primary key with user-entered alphanumeric values** (e.g. `ANOMQ1026`). It is *not* auto-incremented; the user types it. Reusing one raises a duplicate-key error from the driver, so `procesos.views.grabar` checks for an existing `NUMERO` before writing.
- Header `TIPO = 2`, header `ESTATUS = 0` (not reviewed by accounting), detail `ESTATUS = 1` — all confirmed against 100% of real rows.
- `a2CCuentas` is filtered with `WHERE VISIBLE = 1 OR VISIBLE IS NULL` (every row in the real fixture has `VISIBLE = NULL`).

### Key tables

- `a2Concepto` — payment-concept catalog. `FCO_CODIGO` (5-digit codes, e.g. `10000`), `FCO_TIPO` (0 = asignación, 1 = deducción), `FCO_DESCRIPCION`, `FCO_BONIFICABLE`.
- `a2Prenomina` — computed payroll per worker and concept. `FPN_CONCEPTO` (→ `FCO_CODIGO`), `FPN_INTEGRANTE` (worker id), `FPN_MONTO`. **Overwritten by every new payroll run** and has no period/date column — hence the SQLite snapshot in `CorridaNomina`/`CorridaNominaDetalle`.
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
4. Results are grouped by concept + bucket (OPE/ADM/VTA/CONSOLIDADO) and each combination is resolved to an account via `MapeoCuenta`, per accounting system. A missing mapping is reported as a *pendiente* and blocks saving.
5. **Balancing:** debits − credits is posted as one extra line on the configured `CuentaDiferencia` for (`tipo_nomina`, `sistema_contable`), so the entry always closes at zero.
6. For each worker in the current run, `XPOPE + XPADM + XPVTA` must sum to 100% **and** each individual percentage must be within [0, 100]. A worker with no distribution rows at all counts as 0% and is flagged. Validation is scoped to workers actually present in `a2Prenomina` for this run, not every worker in the folder.
7. An empty run (zero calculation lines) is reported as a *pendiente* and cannot be saved — never write a header with no detail rows.

## Known deferred items

Recorded in the ledger, deliberately not fixed: `float` instead of `Decimal` for money; duplicate-row aggregation differing between `calcular_resumen` and the validator (0 real occurrences); `FPN_MONTO = None` unhandled (0 NULLs in real data); concurrent writers to the same export folder; no full confirmation screen before saving (a hidden previewed-totals check substitutes for it); `ResumenAsiento.cuadra` is a misleading name (it means "no pendientes").
