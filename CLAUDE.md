# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project status

The architecture/design was brainstormed and approved: see `docs/superpowers/specs/2026-10-29-asiento-contable-nomina-design.md` for the full spec (Django + `pyodbc` raw-SQL access to DBISAM, SQLite for app config/history, multi-folder DBISAM setup: 3 nómina sources × 2 accounting destinations). Implementation has not started yet.

This repository is **pre-implementation**. It currently contains only the raw DBISAM data files of the source payroll system (`DATA/`) — there is no application code, build tooling, dependency manifest, or server yet. There is nothing to build/lint/test today. Once a stack is chosen and code exists, update this file with real commands and code architecture.

## What this project is

A local web application that reads payroll ("nómina") data out of a DBISAM database and generates/exports the accounting journal entry ("asiento contable") for a payroll run, broken down by cost center. It must run on a local server reachable from any workstation on the LAN (a `localhost`/local-network server, not necessarily internet-facing), so any user on the network can open the journal-entry generator/exporter without a per-client install.

## Data source: DBISAM

The source data lives in `DATA/` as native DBISAM table files (`.DAT`/`.IDX`/`.BLB`, plus a `dbisam.lck` lock file). The intended access path is the DBISAM ODBC driver.

Reference docs:
- DBISAM ODBC driver manual (Elevate Software): https://www.elevatesoft.com/manual?action=contents&id=dbisam4odbc
- DBISAM SQL reference (Elevate Software): https://www.elevatesoft.com/manual?action=topics&id=dbisam4&product=rsdelphiwin64&version=10.4&section=sql_reference

### Key tables (and relevant columns)

- `A2CONCEPTO` — catalog of payment concepts.
  - `FCO_CODIGO` — concept code.
  - `FCO_TIPO` — 0 = asignación, 1 = deducción.
  - `FCO_DESCRIPCION` — concept description.
  - `FCO_BONIFICABLE` — for deducciones only, controls whether the amount gets split across cost centers (see rules below) or posted as a single consolidated line.
- `A2PRENOMINA` — calculated payroll per worker and per payment concept.
  - `FPN_TIPO` (0/1, mirrors concept type), `FPN_CONCEPTO` (→ `FCO_CODIGO`), `FPN_INTEGRANTE` (worker id/cédula), `FPN_MONTO`.
- `A2NOMINADETALLE` — per-worker constants; the ones named `XP%` (`XPOPE`, `XPADM`, `XPVTA`) hold each worker's cost-center distribution percentages.
  - `FNM_CONSTANTE`, `FNM_INTEGRANTE`, `FNM_VALORDEFECTO` (the percentage, 0–100).
- `A2CONTABDIARIO` — header of the generated accounting journal entry (asiento contable).
- `A2CONTABDIARIOMOV` — line-item detail of the generated accounting journal entry.

(There is also an `a2Constante` table present in `DATA/` whose exact role wasn't described — confirm with the user before relying on it.)

## Domain rules for the accounting-entry consolidator

Reference implementation (as plain DBISAM SQL, already validated by the user): [`sql/consolidador_asiento_contable.sql`](sql/consolidador_asiento_contable.sql). The web app's query layer should reproduce this logic (ideally parameterized by payroll run / period instead of hardcoded `WHERE` filters). Mechanics:

1. For every worker+concept in `A2PRENOMINA`, compute a signed amount: asignación (`FCO_TIPO=0`) is positive, deducción (`FCO_TIPO=1`) is stored negative.
2. **Cost-center distribution** (`TIPO` 1=OPE, 2=ADM, 3=VTA in the reference query): for each of the three `XP%` constants, join to the worker's percentage in `A2NOMINADETALLE` (`FNM_VALORDEFECTO/100`) and multiply:
   - Asignaciones are **always** distributed this way (no bonificable check).
   - Deducciones are distributed this way **only when `FCO_BONIFICABLE = 1`**.
   - Rows where the resulting amount is 0 are dropped.
3. **Consolidated bucket** (`TIPO = 10` in the reference query): deducciones where `FCO_BONIFICABLE = 0` (e.g. **SSO**, **BANAVIH**) are posted as a single amount, *not* split by cost center and not multiplied by any `XP%` percentage.
4. The final summary groups by `CODIGO` (concept) and `TIPO` (1/2/3/10 = cost center or consolidated bucket), summing asignación and deducción — this is the input to building `A2CONTABDIARIO`/`A2CONTABDIARIOMOV`.
5. Each concept must map to a **different accounting account per cost center** (`TIPO` 1/2/3) plus one account for its consolidated form (`TIPO` 10, if applicable). This concept+bucket → account mapping must be **configurable data**, not hardcoded, since the chart-of-accounts mapping changes over time.
6. For a given worker and concept, the `XPOPE`/`XPADM`/`XPVTA` percentages are expected to sum to 100%; the app should validate this rather than silently accept a worker whose distribution is incomplete.

Required outputs:
  1. A summary of concepts with their total asignación / deducción amounts and the resulting net pay total.
  2. The consolidated journal entry itself (`A2CONTABDIARIO` header + `A2CONTABDIARIOMOV` detail), broken out per the `CODIGO`/`TIPO` grouping above, mapped to accounts via the configurable mapping.

## Open items

- No technology stack has been chosen yet for the web server/UI.
- Confirm the role of `a2Constante` in `DATA/`.
- The reference query uses DBISAM `SELECT ... INTO <temp table>` to materialize intermediate results and hardcodes filters inline; the real implementation should likely parameterize by payroll period/run rather than operating on the whole history each time.
