# Plantillas Contables Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace `TipoNomina` + `MapeoCuenta`/`CuentaDiferencia` (keyed by sistema contable + tipo de nómina) with a single `PlantillaContable` entity per sistema contable × sistema de nómina × tabla de prenómina, and let a sistema de nómina have more than one source "prenómina" table.

**Architecture:** Three existing Django apps (`configuracion`, `cuentas`, `procesos`) get modified in place; no new app. The core calculation functions (`nomina/calculo.py`) are untouched — only the configuration layer that resolves *which* mapping/diferencia account to use, and *which* DBISAM table to read the payroll amounts from, changes.

**Tech Stack:** Django 4.2, Python 3.12, raw `pyodbc` for DBISAM (no ORM), SQLite via Django ORM for configuration/history.

**Spec:** [`docs/superpowers/specs/2026-11-01-plantillas-contables-design.md`](../specs/2026-11-01-plantillas-contables-design.md)

## Global Constraints

- Python 3.12 only (pinned project-wide; do not touch this).
- All DBISAM access goes through `dbisam.conexion.conectar()` — never build a connection string elsewhere.
- A DBISAM **table name** cannot be a bound SQL parameter (`?`). Any table name that reaches a SQL string must first be validated against `^[A-Za-z0-9_]+$` (exact pattern from the spec, §5) and raise `ValueError` otherwise. This is the only identifier in the whole codebase that gets interpolated into SQL text instead of bound.
- All "tipo prenómina" tables inside one sistema de nómina folder share the exact same columns as `a2Prenomina` (`FPN_TIPO`, `FPN_CONCEPTO`, `FPN_INTEGRANTE`, `FPN_MONTO`) — confirmed by the user in the spec. Do not add per-table schema detection.
- `PlantillaContable` allows **N rows per (sistema_contable, sistema_nomina)** combination; uniqueness is `(sistema_contable, codigo)` only (spec §4.2).
- `MapeoCuenta.plantilla` uses `on_delete=models.CASCADE` (mapeos are meaningless without their plantilla); `PlantillaContable.sistema_contable` / `.sistema_nomina` keep `on_delete=models.PROTECT` (spec §4.3).
- The 3 existing `CorridaNomina` rows (`DEMO0001`, `9900990099`, `990099`) are test residue with no real plantilla to attach to — the data migration deletes them (spec §9, user-approved).
- Follow existing patterns exactly: search widgets follow `static/js/buscador-cuentas.js`'s structure (filter an embedded JSON catalog client-side); the table-discovery view follows `configuracion/views.py::explorar_carpetas`'s style (plain `os.listdir`, catch `PermissionError`/`FileNotFoundError`, never raise to the user).

## Review Focus

- **Saving a plantilla with a `tabla_prenomina` value that was never actually confirmed against the real folder.** `PlantillaContableForm` must not re-run the discovery scan as a save-time validation (that would make editing a plantilla depend on the DBISAM folder being reachable *at that moment*, same as the pre-existing `cuenta_contable_codigo` search already does for the account catalog — not a new requirement to fix here, just a boundary not to widen). → Task 7's `clean_tabla_prenomina` only regex-validates; it must not call `_listar_tablas_prenomina` or open a DBISAM connection.
- **A `tabla_prenomina` value that was typed/tampered instead of chosen from the discovered list.** The regex guard is the only thing standing between a crafted form POST and a raw SQL identifier. → Task 2's test must cover a value with a SQL metacharacter (e.g. `"a2Prenomina; DROP TABLE x"` or `"a2Prenomina WHERE 1=1"`) raising `ValueError`, not just a happy-path table name.
- **Deleting a `SistemaNomina` or `SistemaContable` that still has plantillas.** `PROTECT` on both FKs should block it with `ProtectedError`, matching the existing behavior for the models being replaced. → Task 1's tests must cover this for both FKs, not just assert the FK exists.
- **A worker with zero rows in the chosen `tabla_prenomina` but real rows in a *different* prenómina table of the same folder.** Nothing should leak across tables — `leer_prenomina` must query only the table passed in, never fall back to `a2Prenomina`. → Task 2's test seeds two differently-named tables in the same temp folder and asserts only the requested one is read.
- **A `PlantillaContable` with an empty `cuenta_diferencia_codigo`.** Today's `CuentaDiferencia.DoesNotExist` becomes "field is blank" — must still surface as the same kind of pendiente, not an unguarded empty string flowing into `grabar_asiento`. → Task 3's test covers the empty-string case directly. A diferencia account whose code is *non-empty but no longer in the real catalog* is a pre-existing code path (`_validar_cuentas_contra_catalogo` already walks every line in `resumen.lineas`, including the diferencia line `construir_resumen` appends) — unchanged by this refactor, so it is not retested here; Task 4's `test_cuenta_inexistente_en_el_catalogo_se_reporta_como_pendiente` exercises the same function for a mapeo line, proving the mechanism still runs post-refactor.

---

## Task 1: Modelos — `PlantillaContable`, `MapeoCuenta`, `CorridaNomina` (quitar `TipoNomina` y `CuentaDiferencia`)

**Files:**
- Modify: `cuentas/models.py`
- Modify: `procesos/models.py`
- Create: `cuentas/migrations/0003_plantillacontable.py`
- Create: `procesos/migrations/0002_corridanomina_plantilla.py`
- Create: `cuentas/migrations/0004_eliminar_tiponomina.py`
- Test: `cuentas/tests.py` (rewrite `TipoNominaTests`, `MapeoCuentaTests`, `CuentaDiferenciaTests` sections)
- Test: `procesos/tests.py` (rewrite `sembrar_sistemas`/`sembrar_mapeos_reales` helpers, all classes)
- Test: `nomina/tests/test_resumen.py` (rewrite `setUp` and every `MapeoCuenta.objects.create`/`CuentaDiferencia.objects.create` call — handled fully in Task 3, since that task also changes `construir_resumen`'s signature; this task only needs the model-level tests in `cuentas/tests.py` to pass)

**Interfaces:**
- Produces: `cuentas.models.PlantillaContable` with fields `sistema_contable` (FK `SistemaContable`, `PROTECT`), `sistema_nomina` (FK `SistemaNomina`, `PROTECT`), `tabla_prenomina` (`CharField(max_length=50)`), `codigo` (`CharField(max_length=20)`), `descripcion` (`CharField(max_length=200, blank=True)`), `cuenta_diferencia_codigo` (`CharField(max_length=30, blank=True)`), `cuenta_diferencia_descripcion` (`CharField(max_length=200, blank=True)`), `activo` (`BooleanField(default=True)`); `Meta.constraints = [UniqueConstraint(fields=["sistema_contable", "codigo"], name="uniq_plantilla_por_sistema_contable_y_codigo")]`; `related_name="plantillas_contables"` on both FKs.
- Produces: `cuentas.models.MapeoCuenta.plantilla` — FK to `PlantillaContable`, `on_delete=models.CASCADE`, `related_name="mapeos"`. `concepto_codigo`/`concepto_descripcion`/`tipo_centro_costo`/`cuenta_contable_codigo`/`cuenta_contable_descripcion`/`activo` unchanged. `Meta.constraints = [UniqueConstraint(fields=["plantilla", "concepto_codigo", "tipo_centro_costo"], name="uniq_mapeo_por_plantilla_concepto_bucket")]`.
- Produces: `procesos.models.CorridaNomina.plantilla` — FK to `cuentas.PlantillaContable`, `on_delete=models.PROTECT`, `related_name="corridas"`. Fields `tipo_nomina` and `sistema_contable` removed.
- Consumes: nothing from earlier tasks (this is the foundation task).
- Removes: `cuentas.models.TipoNomina`, `cuentas.models.CuentaDiferencia` (both deleted).

- [ ] **Step 1: Verify the real dev database state before writing the data migration**

Run:
```bash
.venv\Scripts\python.exe manage.py shell -c "
from cuentas.models import TipoNomina, MapeoCuenta, CuentaDiferencia
from procesos.models import CorridaNomina
print('TipoNomina:', TipoNomina.objects.count())
print('MapeoCuenta:', MapeoCuenta.objects.count())
print('CuentaDiferencia:', CuentaDiferencia.objects.count())
print('CorridaNomina:', CorridaNomina.objects.count())
print(list(CorridaNomina.objects.values_list('asiento_dbisam_id', flat=True)))
"
```
Expected (per the spec, §3): `MapeoCuenta: 0`, `CuentaDiferencia: 0`, `TipoNomina: 3`, `CorridaNomina: 3` with ids `['DEMO0001', '9900990099', '990099']`. **If the real numbers differ from this — especially if `MapeoCuenta` or `CuentaDiferencia` is non-zero, or `CorridaNomina` contains an id that doesn't look like test data — stop and ask the user before continuing**: the migration below assumes an empty `MapeoCuenta`/`CuentaDiferencia` table (adds a non-nullable FK with no default) and unconditionally deletes every `CorridaNomina` row.

- [ ] **Step 2: Write the failing model tests**

Replace `cuentas/tests.py` in full:

```python
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from configuracion.models import SistemaContable, SistemaNomina
from cuentas.models import MapeoCuenta, PlantillaContable


def crear_sistema_nomina(codigo="EMPLEADOS"):
    return SistemaNomina.objects.create(
        codigo=codigo, nombre=f"Nómina {codigo}",
        ruta_carpeta_trabajo=rf"C:\a2Nomina\{codigo}\DATA", dsn_odbc="a2DATA",
    )


def crear_sistema_contable(codigo="USD"):
    return SistemaContable.objects.create(
        codigo=codigo, nombre=f"Contabilidad {codigo}",
        ruta_carpeta_trabajo=rf"C:\a2Contab\{codigo}\DATA",
        ruta_carpeta_exportacion=rf"C:\a2Contab\{codigo}\DATA\Export",
        dsn_odbc="a2DATA",
    )


def crear_plantilla(sistema_contable, sistema_nomina, codigo="P1", tabla_prenomina="a2Prenomina"):
    return PlantillaContable.objects.create(
        sistema_contable=sistema_contable, sistema_nomina=sistema_nomina,
        tabla_prenomina=tabla_prenomina, codigo=codigo, cuenta_diferencia_codigo="2101",
    )


class PlantillaContableTests(TestCase):
    def test_unica_por_sistema_contable_y_codigo(self):
        sc = crear_sistema_contable()
        sn = crear_sistema_nomina()
        crear_plantilla(sc, sn, codigo="P1")
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                crear_plantilla(sc, sn, codigo="P1")

    def test_varias_plantillas_para_la_misma_combinacion_si_el_codigo_difiere(self):
        sc = crear_sistema_contable()
        sn = crear_sistema_nomina()
        crear_plantilla(sc, sn, codigo="P1", tabla_prenomina="a2Prenomina")
        crear_plantilla(sc, sn, codigo="P2", tabla_prenomina="a2PrenominaQuincenal")
        self.assertEqual(PlantillaContable.objects.filter(sistema_contable=sc, sistema_nomina=sn).count(), 2)

    def test_mismo_codigo_en_otro_sistema_contable_si_se_permite(self):
        sc_usd = crear_sistema_contable("USD")
        sc_ves = crear_sistema_contable("VES")
        sn = crear_sistema_nomina()
        crear_plantilla(sc_usd, sn, codigo="P1")
        crear_plantilla(sc_ves, sn, codigo="P1")
        self.assertEqual(PlantillaContable.objects.count(), 2)

    def test_no_se_puede_borrar_sistema_contable_con_plantillas(self):
        from django.db.models import ProtectedError
        sc = crear_sistema_contable()
        sn = crear_sistema_nomina()
        crear_plantilla(sc, sn)
        with self.assertRaises(ProtectedError):
            sc.delete()

    def test_no_se_puede_borrar_sistema_nomina_con_plantillas(self):
        from django.db.models import ProtectedError
        sc = crear_sistema_contable()
        sn = crear_sistema_nomina()
        crear_plantilla(sc, sn)
        with self.assertRaises(ProtectedError):
            sn.delete()


class MapeoCuentaTests(TestCase):
    def test_mapeo_unico_por_plantilla_concepto_y_bucket(self):
        plantilla = crear_plantilla(crear_sistema_contable(), crear_sistema_nomina())
        MapeoCuenta.objects.create(
            plantilla=plantilla, concepto_codigo="001", concepto_descripcion="Sueldo",
            tipo_centro_costo="OPE", cuenta_contable_codigo="5101",
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                MapeoCuenta.objects.create(
                    plantilla=plantilla, concepto_codigo="001", concepto_descripcion="Sueldo",
                    tipo_centro_costo="OPE", cuenta_contable_codigo="5999",
                )

    def test_mismo_concepto_bucket_en_otra_plantilla_si_se_permite(self):
        sc = crear_sistema_contable()
        sn = crear_sistema_nomina()
        p1 = crear_plantilla(sc, sn, codigo="P1")
        p2 = crear_plantilla(sc, sn, codigo="P2")
        MapeoCuenta.objects.create(
            plantilla=p1, concepto_codigo="001", concepto_descripcion="Sueldo",
            tipo_centro_costo="OPE", cuenta_contable_codigo="5101",
        )
        MapeoCuenta.objects.create(
            plantilla=p2, concepto_codigo="001", concepto_descripcion="Sueldo",
            tipo_centro_costo="OPE", cuenta_contable_codigo="5102",
        )
        self.assertEqual(MapeoCuenta.objects.count(), 2)

    def test_borrar_plantilla_borra_sus_mapeos(self):
        plantilla = crear_plantilla(crear_sistema_contable(), crear_sistema_nomina())
        MapeoCuenta.objects.create(
            plantilla=plantilla, concepto_codigo="001", concepto_descripcion="Sueldo",
            tipo_centro_costo="OPE", cuenta_contable_codigo="5101",
        )
        plantilla.delete()
        self.assertEqual(MapeoCuenta.objects.count(), 0)
```

- [ ] **Step 2b: Run the new tests to confirm they fail**

Run: `.venv\Scripts\python.exe manage.py test cuentas -v 2`
Expected: FAIL — `PlantillaContable` does not exist yet.

- [ ] **Step 3: Update `cuentas/models.py`**

Remove the `TipoNomina` and `CuentaDiferencia` classes entirely. Add `PlantillaContable` (exact fields in the Interfaces block above) placed before `MapeoCuenta` in the file (so `MapeoCuenta` can reference it without a forward-reference string). Change `MapeoCuenta`'s fields: delete `sistema_contable` and `tipo_nomina`, add `plantilla` (exact FK above), update `Meta.constraints` to the new fields/name.

- [ ] **Step 4: Update `procesos/models.py`**

```python
from django.db import models


class CorridaNomina(models.Model):
    periodo = models.CharField(max_length=20)
    plantilla = models.ForeignKey("cuentas.PlantillaContable", on_delete=models.PROTECT, related_name="corridas")
    fecha_grabado = models.DateTimeField(auto_now_add=True)
    asiento_dbisam_id = models.CharField(max_length=30)

    def __str__(self):
        return f"{self.periodo} / {self.plantilla}"
```
(`CorridaNominaDetalle` is unchanged — leave it exactly as is.) Use the string form `"cuentas.PlantillaContable"` for the FK (not an import) to avoid a circular import, matching how the original `tipo_nomina`/`sistema_contable` FKs in this file previously used direct imports from two different apps — a string reference here avoids re-adding that cross-app import entirely.

- [ ] **Step 5: Write the three migrations in this exact order and content**

`cuentas/migrations/0003_plantillacontable.py`:
```python
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("cuentas", "0002_mapeocuenta_tipo_nomina"),
        ("configuracion", "0002_alter_sistemacontable_ruta_carpeta_exportacion_and_more"),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name="mapeocuenta",
            name="uniq_mapeo_por_sistema_tiponomina_concepto_bucket",
        ),
        migrations.CreateModel(
            name="PlantillaContable",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("tabla_prenomina", models.CharField(max_length=50)),
                ("codigo", models.CharField(max_length=20)),
                ("descripcion", models.CharField(blank=True, max_length=200)),
                ("cuenta_diferencia_codigo", models.CharField(blank=True, max_length=30)),
                ("cuenta_diferencia_descripcion", models.CharField(blank=True, max_length=200)),
                ("activo", models.BooleanField(default=True)),
                ("sistema_contable", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="plantillas_contables", to="configuracion.sistemacontable")),
                ("sistema_nomina", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="plantillas_contables", to="configuracion.sistemanomina")),
            ],
        ),
        migrations.AddConstraint(
            model_name="plantillacontable",
            constraint=models.UniqueConstraint(fields=("sistema_contable", "codigo"), name="uniq_plantilla_por_sistema_contable_y_codigo"),
        ),
        migrations.AddField(
            model_name="mapeocuenta",
            name="plantilla",
            field=models.ForeignKey(default=None, on_delete=django.db.models.deletion.CASCADE, related_name="mapeos", to="cuentas.plantillacontable"),
            preserve_default=False,
        ),
        migrations.AddConstraint(
            model_name="mapeocuenta",
            constraint=models.UniqueConstraint(fields=("plantilla", "concepto_codigo", "tipo_centro_costo"), name="uniq_mapeo_por_plantilla_concepto_bucket"),
        ),
        migrations.RemoveField(model_name="mapeocuenta", name="sistema_contable"),
        migrations.RemoveField(model_name="mapeocuenta", name="tipo_nomina"),
        migrations.DeleteModel(name="CuentaDiferencia"),
    ]
```
(`default=None, preserve_default=False` on the `AddField` is safe here only because Step 1 confirmed `MapeoCuenta` has 0 rows — if that table is non-empty this operation fails loudly with an IntegrityError instead of corrupting data, which is the correct behavior per Step 1's warning.)

`procesos/migrations/0002_corridanomina_plantilla.py`:
```python
from django.db import migrations, models
import django.db.models.deletion


def borrar_corridas_de_prueba(apps, schema_editor):
    CorridaNomina = apps.get_model("procesos", "CorridaNomina")
    CorridaNomina.objects.all().delete()  # cascades to CorridaNominaDetalle


class Migration(migrations.Migration):

    dependencies = [
        ("procesos", "0001_initial"),
        ("cuentas", "0003_plantillacontable"),
    ]

    operations = [
        migrations.RunPython(borrar_corridas_de_prueba, migrations.RunPython.noop),
        migrations.RemoveField(model_name="corridanomina", name="tipo_nomina"),
        migrations.RemoveField(model_name="corridanomina", name="sistema_contable"),
        migrations.AddField(
            model_name="corridanomina",
            name="plantilla",
            field=models.ForeignKey(default=None, on_delete=django.db.models.deletion.PROTECT, related_name="corridas", to="cuentas.plantillacontable"),
            preserve_default=False,
        ),
    ]
```

`cuentas/migrations/0004_eliminar_tiponomina.py`:
```python
from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("cuentas", "0003_plantillacontable"),
        ("procesos", "0002_corridanomina_plantilla"),
    ]

    operations = [
        migrations.DeleteModel(name="TipoNomina"),
    ]
```
(`TipoNomina` can only be deleted once nothing references it — `procesos.CorridaNomina.tipo_nomina` was its last referrer outside `cuentas` itself, removed by `procesos/0002` above. That is why this migration depends on `procesos.0002` rather than living inside `0003`.)

- [ ] **Step 6: Run `makemigrations --check --dry-run` to confirm no drift**

Run: `.venv\Scripts\python.exe manage.py makemigrations --check --dry-run`
Expected: `No changes detected`

- [ ] **Step 7: Apply migrations and run the new tests**

Run: `.venv\Scripts\python.exe manage.py migrate`
Run: `.venv\Scripts\python.exe manage.py test cuentas -v 2`
Expected: PASS. (`procesos` and `nomina` tests will still fail at this point — they're rewritten in Tasks 3–4 — that's expected, don't fix them here.)

- [ ] **Step 8: Verify the real dev database after migrating**

Run the same shell snippet as Step 1, replacing `TipoNomina`/`MapeoCuenta`/`CuentaDiferencia`/`CorridaNomina` imports with `PlantillaContable`/`MapeoCuenta`/`CorridaNomina` (no `CuentaDiferencia`, no `TipoNomina`).
Expected: `PlantillaContable: 0`, `MapeoCuenta: 0`, `CorridaNomina: 0` — the 3 test corridas are gone, nothing real was lost.

- [ ] **Step 9: Commit**

```bash
git add cuentas/models.py cuentas/tests.py cuentas/migrations/0003_plantillacontable.py cuentas/migrations/0004_eliminar_tiponomina.py procesos/models.py procesos/migrations/0002_corridanomina_plantilla.py
git commit -m "feat: replace TipoNomina/CuentaDiferencia with PlantillaContable"
```

---

## Task 2: `nomina/lectura.py::leer_prenomina` — tabla parametrizable y validada

**Files:**
- Modify: `nomina/lectura.py`
- Test: `nomina/tests/test_lectura.py` (create if it doesn't exist — check first; if `nomina/tests/` has no `test_lectura.py`, create it following the sibling `nomina/tests/test_resumen.py`'s import style)

**Interfaces:**
- Produces: `nomina.lectura.PATRON_TABLA_VALIDA` — compiled regex `re.compile(r"^[A-Za-z0-9_]+$")`, importable by Task 7's form (single source of truth for the safe-identifier rule, per Global Constraints).
- Produces: `nomina.lectura.leer_prenomina(conn, tabla: str) -> list[dict]` — raises `ValueError(f"Nombre de tabla de prenómina inválido: {tabla!r}")` when `tabla` doesn't fullmatch `PATRON_TABLA_VALIDA`; otherwise runs the same query as today with `tabla` substituted into the `FROM` clause.
- Consumes: nothing from other tasks.

- [ ] **Step 1: Write the failing tests**

```python
# nomina/tests/test_lectura.py
import shutil
import tempfile
from pathlib import Path

from django.test import TestCase

from dbisam.conexion import conectar
from nomina.lectura import leer_prenomina

DATA_DIR = str(Path(__file__).resolve().parents[2] / "DATA")


class LeerPrenominaTests(TestCase):
    def setUp(self):
        self.carpeta = tempfile.mkdtemp(prefix="dbisam_test_lectura_")
        for archivo in Path(DATA_DIR).iterdir():
            if archivo.name != "dbisam.lck":
                shutil.copy(archivo, self.carpeta)

    def tearDown(self):
        shutil.rmtree(self.carpeta, ignore_errors=True)

    def test_lee_de_la_tabla_indicada(self):
        conn = conectar(self.carpeta, "a2DATA")
        try:
            filas = leer_prenomina(conn, "a2Prenomina")
        finally:
            conn.close()
        self.assertTrue(filas)
        self.assertIn("FPN_MONTO", filas[0])

    def test_nombre_de_tabla_invalido_lanza_value_error_sin_tocar_la_bd(self):
        conn = conectar(self.carpeta, "a2DATA")
        try:
            with self.assertRaises(ValueError):
                leer_prenomina(conn, "a2Prenomina; DROP TABLE a2Prenomina")
            with self.assertRaises(ValueError):
                leer_prenomina(conn, "a2Prenomina WHERE 1=1")
        finally:
            conn.close()

    def test_no_lee_de_otra_tabla_del_mismo_esquema(self):
        """Copia a2Prenomina.* a un segundo nombre de tabla y comprueba que
        pedir la original no se cuela con datos de la copia ni viceversa."""
        import pyodbc

        for extension in (".dat", ".idx", ".blb"):
            origen = Path(self.carpeta) / f"a2Prenomina{extension}"
            destino = Path(self.carpeta) / f"a2PrenominaOtra{extension}"
            if origen.exists():
                shutil.copy(origen, destino)

        conn = conectar(self.carpeta, "a2DATA")
        try:
            cur = conn.cursor()
            cur.execute("DELETE FROM a2PrenominaOtra")
            conn.commit()
            filas_otra = leer_prenomina(conn, "a2PrenominaOtra")
            filas_original = leer_prenomina(conn, "a2Prenomina")
        finally:
            conn.close()
        self.assertEqual(filas_otra, [])
        self.assertTrue(filas_original)
```

- [ ] **Step 2: Run to verify failure**

Run: `.venv\Scripts\python.exe manage.py test nomina.tests.test_lectura -v 2`
Expected: FAIL — `leer_prenomina()` doesn't accept a `tabla` argument yet.

- [ ] **Step 3: Implement**

```python
import re

PATRON_TABLA_VALIDA = re.compile(r"^[A-Za-z0-9_]+$")


def leer_prenomina(conn, tabla: str) -> list[dict]:
    if not PATRON_TABLA_VALIDA.fullmatch(tabla):
        raise ValueError(f"Nombre de tabla de prenómina inválido: {tabla!r}")
    cur = conn.cursor()
    cur.execute(
        f"SELECT FPN_TIPO, FPN_CONCEPTO, FPN_INTEGRANTE, FPN_MONTO "
        f"FROM {tabla} WHERE FPN_TIPO IN (0, 1)"
    )
    return _filas_a_dicts(cur)
```
Place the `import re` and `PATRON_TABLA_VALIDA` constant at the top of `nomina/lectura.py`, above `_filas_a_dicts`. Leave `leer_conceptos` and `leer_distribucion` untouched.

- [ ] **Step 4: Run to verify pass**

Run: `.venv\Scripts\python.exe manage.py test nomina.tests.test_lectura -v 2`
Expected: PASS (3 tests).

- [ ] **Step 5: Commit**

```bash
git add nomina/lectura.py nomina/tests/test_lectura.py
git commit -m "feat: parameterize leer_prenomina's source table with identifier validation"
```

---

## Task 3: `nomina/resumen.py::construir_resumen` — recibe `plantilla`

**Files:**
- Modify: `nomina/resumen.py`
- Test: `nomina/tests/test_resumen.py` (full rewrite)

**Interfaces:**
- Consumes: `cuentas.models.PlantillaContable` (Task 1), with `.mapeos` related manager and `.cuenta_diferencia_codigo`/`.cuenta_diferencia_descripcion` fields.
- Produces: `nomina.resumen.construir_resumen(lineas_calculo: list[LineaResumen], plantilla) -> ResumenAsiento` — same `ResumenAsiento`/`LineaAsiento` dataclasses, unchanged shape. Signature drops `sistema_contable`/`tipo_nomina` in favor of the single `plantilla` argument.

- [ ] **Step 1: Write the failing tests**

Replace `nomina/tests/test_resumen.py` in full:

```python
from django.test import TestCase

from configuracion.models import SistemaContable, SistemaNomina
from cuentas.models import PlantillaContable
from nomina.calculo import BUCKET_ADM, BUCKET_OPE, LineaResumen
from nomina.resumen import construir_resumen


class ConstruirResumenTests(TestCase):
    def setUp(self):
        self.sistema_contable = SistemaContable.objects.create(
            codigo="USD", nombre="USD", ruta_carpeta_trabajo=r"C:\x",
            ruta_carpeta_exportacion=r"C:\x\Export", dsn_odbc="a2DATA",
        )
        self.sistema_nomina = SistemaNomina.objects.create(
            codigo="EMPLEADOS", nombre="Empleados", ruta_carpeta_trabajo=r"C:\y", dsn_odbc="a2DATA",
        )
        self.plantilla = PlantillaContable.objects.create(
            sistema_contable=self.sistema_contable, sistema_nomina=self.sistema_nomina,
            tabla_prenomina="a2Prenomina", codigo="P1",
        )

    def test_sin_lineas_de_calculo_reporta_pendiente_y_no_genera_asiento(self):
        resumen = construir_resumen([], self.plantilla)
        self.assertEqual(len(resumen.pendientes), 1)
        self.assertIn("No hay movimientos", resumen.pendientes[0])
        self.assertEqual(resumen.lineas, [])
        self.assertFalse(resumen.cuadra)

    def test_resuelve_cuenta_cuando_hay_mapeo(self):
        self.plantilla.mapeos.create(
            concepto_codigo="001", concepto_descripcion="Sueldo",
            tipo_centro_costo=BUCKET_OPE, cuenta_contable_codigo="5101",
        )
        self.plantilla.cuenta_diferencia_codigo = "2101"
        self.plantilla.save()
        lineas = [LineaResumen("001", "Sueldo", BUCKET_OPE, 700.0, 0.0)]
        resumen = construir_resumen(lineas, self.plantilla)
        self.assertEqual(resumen.lineas[0].cuenta_contable_codigo, "5101")
        self.assertEqual(resumen.pendientes, [])

    def test_reporta_pendiente_cuando_falta_mapeo(self):
        lineas = [LineaResumen("001", "Sueldo", BUCKET_OPE, 700.0, 0.0)]
        resumen = construir_resumen(lineas, self.plantilla)
        self.assertEqual(len(resumen.pendientes), 1)
        self.assertFalse(resumen.cuadra)

    def test_agrega_linea_de_diferencia_cuando_no_cuadra(self):
        self.plantilla.mapeos.create(
            concepto_codigo="001", concepto_descripcion="Sueldo",
            tipo_centro_costo=BUCKET_OPE, cuenta_contable_codigo="5101",
        )
        self.plantilla.mapeos.create(
            concepto_codigo="900", concepto_descripcion="SSO",
            tipo_centro_costo="CONSOLIDADO", cuenta_contable_codigo="2201",
        )
        self.plantilla.cuenta_diferencia_codigo = "2101"
        self.plantilla.save()
        lineas = [
            LineaResumen("001", "Sueldo", BUCKET_OPE, 700.0, 0.0),
            LineaResumen("900", "SSO", "CONSOLIDADO", 0.0, 100.0),
        ]
        resumen = construir_resumen(lineas, self.plantilla)
        diferencia = [l for l in resumen.lineas if l.es_diferencia][0]
        self.assertEqual(diferencia.cuenta_contable_codigo, "2101")
        self.assertAlmostEqual(diferencia.monto_credito, 600.0)
        self.assertAlmostEqual(resumen.total_debito, resumen.total_credito)

    def test_falta_cuenta_diferencia_se_reporta_como_pendiente(self):
        """cuenta_diferencia_codigo vacío (el default del modelo) debe pendientear
        igual que antes lo hacía CuentaDiferencia.DoesNotExist."""
        self.plantilla.mapeos.create(
            concepto_codigo="001", concepto_descripcion="Sueldo",
            tipo_centro_costo=BUCKET_OPE, cuenta_contable_codigo="5101",
        )
        lineas = [LineaResumen("001", "Sueldo", BUCKET_OPE, 700.0, 0.0)]
        resumen = construir_resumen(lineas, self.plantilla)
        self.assertFalse(resumen.cuadra)

    def test_mapeo_de_otra_plantilla_no_se_usa(self):
        otra_plantilla = PlantillaContable.objects.create(
            sistema_contable=self.sistema_contable, sistema_nomina=self.sistema_nomina,
            tabla_prenomina="a2Prenomina", codigo="OTRA",
        )
        otra_plantilla.mapeos.create(
            concepto_codigo="001", concepto_descripcion="Sueldo",
            tipo_centro_costo=BUCKET_OPE, cuenta_contable_codigo="9999",
        )
        lineas = [LineaResumen("001", "Sueldo", BUCKET_OPE, 700.0, 0.0)]
        resumen = construir_resumen(lineas, self.plantilla)
        self.assertEqual(len(resumen.pendientes), 1)
        self.assertFalse(resumen.cuadra)
```

- [ ] **Step 2: Run to verify failure**

Run: `.venv\Scripts\python.exe manage.py test nomina.tests.test_resumen -v 2`
Expected: FAIL — `construir_resumen()` still takes `sistema_contable`/`tipo_nomina`.

- [ ] **Step 3: Implement**

In `nomina/resumen.py`, change the signature to `construir_resumen(lineas_calculo: list[LineaResumen], plantilla) -> ResumenAsiento`. Replace the `MapeoCuenta.objects.filter(sistema_contable=sistema_contable, tipo_nomina=tipo_nomina, activo=True)` query with `plantilla.mapeos.filter(activo=True)`. Replace the `CuentaDiferencia.objects.get(...)`/`DoesNotExist` block with a plain check: if `plantilla.cuenta_diferencia_codigo` is falsy (empty string), append the same pendiente message (`f"Falta configurar la cuenta de diferencia para {plantilla}"`) and `return resumen`; otherwise use `plantilla.cuenta_diferencia_codigo` directly where the old code used `cuenta_diferencia.cuenta_contable_codigo`. Drop the `from cuentas.models import CuentaDiferencia, MapeoCuenta` import (no longer needed — the function now only touches its `plantilla` argument, not the models directly).

- [ ] **Step 4: Run to verify pass**

Run: `.venv\Scripts\python.exe manage.py test nomina.tests.test_resumen -v 2`
Expected: PASS (6 tests).

- [ ] **Step 5: Commit**

```bash
git add nomina/resumen.py nomina/tests/test_resumen.py
git commit -m "feat: construir_resumen reads mapeos and diferencia from a single plantilla"
```

---

## Task 4: `procesos` — flujo de preliminar/grabar sobre `plantilla`

**Files:**
- Modify: `procesos/forms.py`
- Modify: `procesos/views.py`
- Test: `procesos/tests.py` (full rewrite)

**Interfaces:**
- Consumes: `nomina.lectura.leer_prenomina(conn, tabla)` (Task 2), `nomina.resumen.construir_resumen(lineas_calculo, plantilla)` (Task 3), `cuentas.models.PlantillaContable` (Task 1).
- Produces: `procesos.forms.PreliminarForm` with fields `periodo` (unchanged), `sistema_nomina` (`ModelChoiceField(SistemaNomina.objects.filter(activo=True))`), `plantilla` (`ModelChoiceField(PlantillaContable.objects.filter(activo=True))`) — both consumed by Task 9's template for the client-side cascade. `procesos.forms.GrabarForm` keeps its own `numero`/`fecha`/`total_debito_previsualizado`/`total_credito_previsualizado` on top.
- Produces: `procesos.views.calcular_resumen_corrida(plantilla) -> tuple[ResumenAsiento, list[str]]` (single-argument now).

- [ ] **Step 1: Write the failing tests**

Replace `procesos/tests.py` in full:

```python
import shutil
import tempfile
from pathlib import Path

from django.test import TestCase
from django.urls import reverse

from configuracion.models import SistemaContable, SistemaNomina
from cuentas.models import MapeoCuenta, PlantillaContable
from procesos.models import CorridaNomina

DATA_DIR = str(Path(__file__).resolve().parents[1] / "DATA")


def sembrar_sistemas(carpeta=DATA_DIR):
    sistema_nomina = SistemaNomina.objects.create(
        codigo="EMPLEADOS", nombre="Empleados", ruta_carpeta_trabajo=carpeta, dsn_odbc="a2DATA",
    )
    sistema_contable = SistemaContable.objects.create(
        codigo="USD", nombre="USD", ruta_carpeta_trabajo=carpeta,
        ruta_carpeta_exportacion=carpeta, dsn_odbc="a2DATA",
    )
    plantilla = PlantillaContable.objects.create(
        sistema_contable=sistema_contable, sistema_nomina=sistema_nomina,
        tabla_prenomina="a2Prenomina", codigo="P1",
    )
    return sistema_nomina, sistema_contable, plantilla


def pares_concepto_bucket(carpeta):
    from dbisam.conexion import conectar
    from nomina.calculo import calcular_resumen
    from nomina.lectura import leer_conceptos, leer_distribucion, leer_prenomina

    conn = conectar(carpeta, "a2DATA")
    try:
        conceptos = leer_conceptos(conn)
        prenomina = leer_prenomina(conn, "a2Prenomina")
        distribucion = leer_distribucion(conn)
    finally:
        conn.close()
    lineas_calculo = calcular_resumen(conceptos, prenomina, distribucion)
    return {(linea.concepto_codigo, linea.tipo_centro_costo) for linea in lineas_calculo}


def primera_cuenta(carpeta):
    from cuentas.catalogo import listar_cuentas
    return listar_cuentas(carpeta)[0]["codigo"]


def sembrar_mapeos_reales(plantilla, carpeta, codigo_cuenta=None):
    """Mapea cada par real de la corrida (y la cuenta de diferencia) a una cuenta."""
    if codigo_cuenta is None:
        codigo_cuenta = primera_cuenta(carpeta)
    for concepto_codigo, tipo_centro_costo in pares_concepto_bucket(carpeta):
        MapeoCuenta.objects.create(
            plantilla=plantilla, concepto_codigo=concepto_codigo,
            concepto_descripcion="x", tipo_centro_costo=tipo_centro_costo, cuenta_contable_codigo=codigo_cuenta,
        )
    plantilla.cuenta_diferencia_codigo = codigo_cuenta
    plantilla.save()
    return codigo_cuenta


class PreliminarViewTests(TestCase):
    def test_preliminar_sin_mapeos_reporta_pendientes(self):
        sistema_nomina, _, plantilla = sembrar_sistemas()
        respuesta = self.client.post(reverse("procesos:preliminar"), {
            "periodo": "2026-10", "sistema_nomina": sistema_nomina.pk, "plantilla": plantilla.pk,
        })
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "sin cuenta configurada")
        self.assertNotContains(respuesta, "Grabar asiento")

    def test_preliminar_con_mapeos_calcula_totales(self):
        sistema_nomina, _, plantilla = sembrar_sistemas()
        sembrar_mapeos_reales(plantilla, DATA_DIR)

        respuesta = self.client.get(reverse("procesos:preliminar"), {
            "periodo": "2026-10", "sistema_nomina": sistema_nomina.pk, "plantilla": plantilla.pk,
        })
        self.assertEqual(respuesta.status_code, 200)

        resumen = respuesta.context["resumen"]
        self.assertIsNotNone(resumen)
        self.assertEqual(resumen.pendientes, [])
        self.assertTrue(resumen.cuadra)
        self.assertTrue(resumen.lineas)
        self.assertAlmostEqual(resumen.total_debito, resumen.total_credito, places=2)
        self.assertGreater(resumen.total_debito, 0.0)

    def test_preliminar_grabable_muestra_el_formulario_de_grabar(self):
        sistema_nomina, _, plantilla = sembrar_sistemas()
        sembrar_mapeos_reales(plantilla, DATA_DIR)

        respuesta = self.client.get(reverse("procesos:preliminar"), {
            "periodo": "2026-10", "sistema_nomina": sistema_nomina.pk, "plantilla": plantilla.pk,
        })
        contenido = respuesta.content.decode("utf-8")
        self.assertIn(reverse("procesos:grabar"), contenido)
        self.assertIn("Grabar asiento", contenido)
        self.assertIn("Número de comprobante", contenido)
        self.assertIn("csrfmiddlewaretoken", contenido)
        self.assertIn("total_debito_previsualizado", contenido)
        self.assertIn("total_credito_previsualizado", contenido)

    def test_cuenta_inexistente_en_el_catalogo_se_reporta_como_pendiente(self):
        from cuentas.catalogo import listar_cuentas

        sistema_nomina, _, plantilla = sembrar_sistemas()
        codigo_inexistente = "ZZZ-NO-EXISTE"
        self.assertNotIn(codigo_inexistente, {c["codigo"] for c in listar_cuentas(DATA_DIR)})
        sembrar_mapeos_reales(plantilla, DATA_DIR, codigo_cuenta=codigo_inexistente)

        respuesta = self.client.get(reverse("procesos:preliminar"), {
            "periodo": "2026-10", "sistema_nomina": sistema_nomina.pk, "plantilla": plantilla.pk,
        })
        resumen = respuesta.context["resumen"]
        self.assertFalse(resumen.cuadra)
        self.assertIn(f"La cuenta {codigo_inexistente} ya no existe en el catálogo contable", resumen.pendientes)
        self.assertNotContains(respuesta, "Grabar asiento")


class HistorialViewTests(TestCase):
    def test_historial_lista_corridas(self):
        _, _, plantilla = sembrar_sistemas()
        corrida = CorridaNomina.objects.create(periodo="2026-10", plantilla=plantilla, asiento_dbisam_id="5")
        respuesta = self.client.get(reverse("procesos:historial"))
        self.assertContains(respuesta, "2026-10")

        respuesta_detalle = self.client.get(reverse("procesos:historial_detalle", args=[corrida.pk]))
        self.assertEqual(respuesta_detalle.status_code, 200)


class GrabarViewTests(TestCase):
    def setUp(self):
        self.carpeta_temporal = tempfile.mkdtemp(prefix="dbisam_test_")
        for archivo in Path(DATA_DIR).iterdir():
            if archivo.name != "dbisam.lck":
                shutil.copy(archivo, self.carpeta_temporal)

    def tearDown(self):
        shutil.rmtree(self.carpeta_temporal, ignore_errors=True)

    def _sembrar_corrida_grabable(self):
        from procesos.views import calcular_resumen_corrida

        _, _, plantilla = sembrar_sistemas(self.carpeta_temporal)
        sembrar_mapeos_reales(plantilla, self.carpeta_temporal)
        resumen, errores = calcular_resumen_corrida(plantilla)
        self.assertEqual(errores, [])
        self.assertTrue(resumen.cuadra)
        return plantilla, resumen

    def _datos_post(self, plantilla, resumen, numero, **sobrescribir):
        datos = {
            "periodo": "2026-10", "sistema_nomina": plantilla.sistema_nomina_id, "plantilla": plantilla.pk,
            "numero": numero, "fecha": "2026-10-31",
            "total_debito_previsualizado": resumen.total_debito,
            "total_credito_previsualizado": resumen.total_credito,
        }
        datos.update(sobrescribir)
        return datos

    def test_grabar_crea_corrida_y_asiento_dbisam(self):
        plantilla, resumen = self._sembrar_corrida_grabable()

        respuesta = self.client.post(reverse("procesos:grabar"), self._datos_post(plantilla, resumen, "TEST100"))
        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(CorridaNomina.objects.count(), 1)
        corrida = CorridaNomina.objects.first()
        self.assertEqual(corrida.periodo, "2026-10")
        self.assertEqual(corrida.asiento_dbisam_id, "TEST100")

    def test_fecha_elegida_por_el_usuario_se_graba_en_dbisam(self):
        from dbisam.conexion import conectar

        plantilla, resumen = self._sembrar_corrida_grabable()
        respuesta = self.client.post(
            reverse("procesos:grabar"), self._datos_post(plantilla, resumen, "TEST300", fecha="2026-01-15"),
        )
        self.assertEqual(respuesta.status_code, 302)

        conn = conectar(self.carpeta_temporal, "a2DATA")
        try:
            cur = conn.cursor()
            cur.execute("SELECT FECHA FROM a2ContabDiario WHERE NUMERO = ?", "TEST300")
            self.assertEqual(cur.fetchone()[0].isoformat(), "2026-01-15")
        finally:
            conn.close()

    def test_numero_duplicado_se_reporta_como_error_de_formulario(self):
        from dbisam.conexion import conectar

        plantilla, resumen = self._sembrar_corrida_grabable()
        conn = conectar(self.carpeta_temporal, "a2DATA")
        try:
            cur = conn.cursor()
            cur.execute("SELECT NUMERO FROM a2ContabDiario")
            numero_existente = cur.fetchone()[0]
        finally:
            conn.close()

        respuesta = self.client.post(
            reverse("procesos:grabar"), self._datos_post(plantilla, resumen, numero_existente),
        )
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.context["form"].errors["numero"], ["Ya existe un comprobante con ese número"])
        self.assertEqual(CorridaNomina.objects.count(), 0)

    def test_totales_cambiados_desde_el_preliminar_bloquean_la_grabacion(self):
        plantilla, resumen = self._sembrar_corrida_grabable()
        respuesta = self.client.post(
            reverse("procesos:grabar"),
            self._datos_post(plantilla, resumen, "TEST200", total_debito_previsualizado=resumen.total_debito + 100.0),
        )
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(
            respuesta.context["form"].non_field_errors(),
            ["Los montos cambiaron desde la vista previa — revise de nuevo antes de grabar"],
        )
        self.assertEqual(CorridaNomina.objects.count(), 0)
```

- [ ] **Step 2: Run to verify failure**

Run: `.venv\Scripts\python.exe manage.py test procesos -v 2`
Expected: FAIL.

- [ ] **Step 3: Implement `procesos/forms.py`**

```python
from django import forms

from configuracion.models import SistemaNomina
from cuentas.models import PlantillaContable


class PreliminarForm(forms.Form):
    periodo = forms.CharField(max_length=20)
    sistema_nomina = forms.ModelChoiceField(queryset=SistemaNomina.objects.filter(activo=True))
    plantilla = forms.ModelChoiceField(queryset=PlantillaContable.objects.filter(activo=True))


class GrabarForm(PreliminarForm):
    numero = forms.CharField(max_length=30, label="Número de comprobante")
    fecha = forms.DateField(label="Fecha del comprobante")
    total_debito_previsualizado = forms.FloatField(widget=forms.HiddenInput)
    total_credito_previsualizado = forms.FloatField(widget=forms.HiddenInput)
```
(Keep the existing comment above `total_debito_previsualizado`/`total_credito_previsualizado` from the current file — it still applies verbatim.) The form does **not** cross-validate that `plantilla.sistema_nomina == sistema_nomina` server-side in this task — Task 9's client-side filtering keeps the dropdown consistent, and `calcular_resumen_corrida` only ever reads `plantilla.sistema_nomina` (the posted `sistema_nomina` value is for the UI cascade only, never used to pick the DBISAM folder). Confirm this by re-reading Step 4 below before implementing.

- [ ] **Step 4: Implement `procesos/views.py`**

Change `calcular_resumen_corrida`:
```python
def calcular_resumen_corrida(plantilla):
    sistema_nomina = plantilla.sistema_nomina
    conn = conectar(sistema_nomina.ruta_carpeta_trabajo, sistema_nomina.dsn_odbc)
    try:
        conceptos = leer_conceptos(conn)
        prenomina = leer_prenomina(conn, plantilla.tabla_prenomina)
        distribucion = leer_distribucion(conn)
    finally:
        conn.close()

    errores_distribucion = validar_porcentajes_distribucion(prenomina, distribucion)
    lineas_calculo = calcular_resumen(conceptos, prenomina, distribucion)
    resumen = construir_resumen(lineas_calculo, plantilla)

    if not resumen.pendientes:
        _validar_cuentas_contra_catalogo(resumen, plantilla.sistema_contable)

    return resumen, errores_distribucion
```
`_validar_cuentas_contra_catalogo` keeps its existing signature (`resumen`, `sistema_contable`) — just pass `plantilla.sistema_contable` at the one call site above.

In `preliminar(request)`: replace `form.cleaned_data["tipo_nomina"], form.cleaned_data["sistema_contable"]` with a single `form.cleaned_data["plantilla"]`.

In `grabar(request)`: replace the `tipo_nomina = form.cleaned_data["tipo_nomina"]` / `sistema_contable = form.cleaned_data["sistema_contable"]` lines with `plantilla = form.cleaned_data["plantilla"]`. Everywhere below that used `sistema_contable.ruta_carpeta_exportacion`/`.dsn_odbc`, use `plantilla.sistema_contable.ruta_carpeta_exportacion`/`.dsn_odbc`. The `grabar_asiento` call's description argument changes from `f"Nómina {tipo_nomina.nombre} periodo {periodo}"` to `f"Nómina {plantilla.sistema_nomina.nombre} periodo {periodo}"`. The `CorridaNomina.objects.create(...)` call changes from `periodo=periodo, tipo_nomina=tipo_nomina, sistema_contable=sistema_contable, asiento_dbisam_id=numero_grabado` to `periodo=periodo, plantilla=plantilla, asiento_dbisam_id=numero_grabado`.

In `exportar_preliminar_excel(request)`: replace `calcular_resumen_corrida(form.cleaned_data["tipo_nomina"], form.cleaned_data["sistema_contable"])` with `calcular_resumen_corrida(form.cleaned_data["plantilla"])`.

- [ ] **Step 5: Run to verify pass**

Run: `.venv\Scripts\python.exe manage.py test procesos -v 2`
Expected: PASS.

- [ ] **Step 6: Run the full suite so far**

Run: `.venv\Scripts\python.exe manage.py test`
Expected: PASS for `cuentas`, `nomina`, `procesos`. (`configuracion` has no new tests yet — Task 5 adds them.)

- [ ] **Step 7: Commit**

```bash
git add procesos/forms.py procesos/views.py procesos/tests.py
git commit -m "feat: preliminar/grabar flow operates on a single plantilla"
```

---

## Task 5: Descubrimiento de tablas "tipo prenómina"

**Files:**
- Modify: `configuracion/views.py`
- Modify: `configuracion/urls.py`
- Test: `configuracion/tests.py` (create if it doesn't exist — check first with `Glob` before assuming)

**Interfaces:**
- Produces: `configuracion.views._listar_tablas_prenomina(ruta_carpeta: str) -> list[str]` — pure-ish helper, returns sorted table names (filename without extension) for every `*.dat` file (case-insensitive) in `ruta_carpeta` whose name contains `"prenomina"` (case-insensitive); returns `[]` on `FileNotFoundError`/`PermissionError`, mirroring `explorar_carpetas`'s existing error handling style (never raises to the caller).
- Produces: `configuracion.views.listar_tablas_prenomina(request)` — view, reads `sistema_nomina_id` from `request.GET`, 404s via `get_object_or_404` if missing/invalid, returns `JsonResponse({"tablas": [...]})`.
- Produces URL name: `configuracion:listar_tablas_prenomina`.
- Consumes: `configuracion.models.SistemaNomina` (existing model, unchanged).

- [ ] **Step 1: Write the failing tests**

```python
# configuracion/tests.py (add to the existing file, or create it if absent)
import tempfile
from pathlib import Path

from django.test import TestCase
from django.urls import reverse

from configuracion.models import SistemaNomina
from configuracion.views import _listar_tablas_prenomina


class ListarTablasPrenominaTests(TestCase):
    def setUp(self):
        self.carpeta = tempfile.mkdtemp(prefix="prenomina_scan_")

    def _crear_archivo(self, nombre):
        (Path(self.carpeta) / nombre).write_bytes(b"")

    def test_encuentra_archivos_dat_con_prenomina_en_el_nombre(self):
        self._crear_archivo("a2Prenomina.dat")
        self._crear_archivo("a2Prenomina.idx")
        self._crear_archivo("a2PRENOMINAQuincenal.DAT")
        self._crear_archivo("a2Concepto.dat")
        self.assertEqual(
            _listar_tablas_prenomina(self.carpeta),
            ["a2PRENOMINAQuincenal", "a2Prenomina"],
        )

    def test_carpeta_inexistente_no_lanza_error(self):
        self.assertEqual(_listar_tablas_prenomina(r"C:\no\existe\esta\carpeta"), [])

    def test_vista_requiere_sistema_nomina_valido(self):
        respuesta = self.client.get(reverse("configuracion:listar_tablas_prenomina"), {"sistema_nomina_id": "999"})
        self.assertEqual(respuesta.status_code, 404)

    def test_vista_devuelve_las_tablas_encontradas(self):
        self._crear_archivo("a2Prenomina.dat")
        sn = SistemaNomina.objects.create(
            codigo="EMP", nombre="Empleados", ruta_carpeta_trabajo=self.carpeta, dsn_odbc="a2DATA",
        )
        respuesta = self.client.get(reverse("configuracion:listar_tablas_prenomina"), {"sistema_nomina_id": sn.pk})
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.json(), {"tablas": ["a2Prenomina"]})
```

- [ ] **Step 2: Run to verify failure**

Run: `.venv\Scripts\python.exe manage.py test configuracion -v 2`
Expected: FAIL — `_listar_tablas_prenomina` doesn't exist.

- [ ] **Step 3: Implement**

```python
# configuracion/views.py — add near explorar_carpetas, after its helpers
from django.http import JsonResponse


def _listar_tablas_prenomina(ruta_carpeta: str) -> list[str]:
    try:
        archivos = os.listdir(ruta_carpeta)
    except (FileNotFoundError, PermissionError):
        return []
    return sorted(
        (
            os.path.splitext(nombre)[0]
            for nombre in archivos
            if nombre.lower().endswith(".dat") and "prenomina" in nombre.lower()
        ),
        reverse=True,
    )


def listar_tablas_prenomina(request):
    sistema_nomina = get_object_or_404(SistemaNomina, pk=request.GET.get("sistema_nomina_id"))
    return JsonResponse({"tablas": _listar_tablas_prenomina(sistema_nomina.ruta_carpeta_trabajo)})
```
(`sorted(..., reverse=True)` matches the expected order in the test above — `"a2PrenominaQuincenal"` sorts after `"a2Prenomina"` ascending, so descending puts it first; either order is acceptable, just keep the test and implementation consistent. Add `from configuracion.models import SistemaNomina` to this file's existing imports if not already present — check the current import line, which today only imports `SistemaContable, SistemaNomina` forms, not the models directly.) Add `from django.shortcuts import get_object_or_404` next to the existing `render` import if not already there.

- [ ] **Step 4: Wire the URL**

In `configuracion/urls.py`, add:
```python
path("listar-tablas-prenomina/", views.listar_tablas_prenomina, name="listar_tablas_prenomina"),
```

- [ ] **Step 5: Run to verify pass**

Run: `.venv\Scripts\python.exe manage.py test configuracion -v 2`
Expected: PASS (4 tests).

- [ ] **Step 6: Commit**

```bash
git add configuracion/views.py configuracion/urls.py configuracion/tests.py
git commit -m "feat: discover candidate prenomina tables in a sistema de nomina folder"
```

---

## Task 6: Buscador de conceptos de nómina

**Files:**
- Modify: `cuentas/catalogo.py`
- Create: `static/js/buscador-conceptos.js`
- Test: `cuentas/tests.py` (add a test class for `listar_conceptos`; keep every existing test in the file from Task 1 as-is)

**Interfaces:**
- Produces: `cuentas.catalogo.listar_conceptos(ruta_carpeta: str, dsn: str = "a2DATA") -> list[dict]` — each dict has `"codigo"` (from `FCO_CODIGO`) and `"descripcion"` (from `FCO_DESCRIPCION`); only concepts with `FCO_TIPO IN (0, 1)` (asignación/deducción) are returned — this is the same filter `nomina.lectura.leer_conceptos` already applies, so a concept that can never actually appear in a real asiento is never offered for mapping.
- Produces: `static/js/buscador-conceptos.js` — same client-side filter-an-embedded-catalog pattern as `static/js/buscador-cuentas.js`, attached via `[data-buscador-conceptos]` (parallel to the existing `[data-buscador-cuentas]`), with no "no seleccionable" branch (every concept returned by `listar_conceptos` is selectable).

- [ ] **Step 1: Write the failing test**

```python
# cuentas/tests.py — append this class
class ListarConceptosTests(TestCase):
    def test_solo_devuelve_asignaciones_y_deducciones(self):
        from pathlib import Path

        from cuentas.catalogo import listar_conceptos

        data_dir = str(Path(__file__).resolve().parents[1] / "DATA")
        conceptos = listar_conceptos(data_dir)
        self.assertTrue(conceptos)
        self.assertTrue(all({"codigo", "descripcion"} <= set(c.keys()) for c in conceptos))

        from dbisam.conexion import conectar
        conn = conectar(data_dir, "a2DATA")
        try:
            cur = conn.cursor()
            cur.execute("SELECT COUNT(*) FROM a2Concepto WHERE FCO_TIPO NOT IN (0, 1)")
            hay_otros_tipos = cur.fetchone()[0] > 0
        finally:
            conn.close()
        if hay_otros_tipos:
            cur_codigos = {c["codigo"] for c in conceptos}
            conn = conectar(data_dir, "a2DATA")
            try:
                cur = conn.cursor()
                cur.execute("SELECT FCO_CODIGO FROM a2Concepto WHERE FCO_TIPO NOT IN (0, 1)")
                excluidos = {fila[0] for fila in cur.fetchall()}
            finally:
                conn.close()
            self.assertEqual(cur_codigos & excluidos, set())
```

- [ ] **Step 2: Run to verify failure**

Run: `.venv\Scripts\python.exe manage.py test cuentas.tests.ListarConceptosTests -v 2`
Expected: FAIL — `listar_conceptos` doesn't exist.

- [ ] **Step 3: Implement `cuentas/catalogo.py`**

Add, below the existing `listar_cuentas`:
```python
def listar_conceptos(ruta_carpeta: str, dsn: str = "a2DATA") -> list[dict]:
    conn = conectar(ruta_carpeta, dsn)
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT FCO_CODIGO, FCO_DESCRIPCION FROM a2Concepto WHERE FCO_TIPO IN (0, 1) ORDER BY FCO_CODIGO"
        )
        return [{"codigo": fila.FCO_CODIGO, "descripcion": fila.FCO_DESCRIPCION} for fila in cur.fetchall()]
    finally:
        conn.close()
```

- [ ] **Step 4: Run to verify pass**

Run: `.venv\Scripts\python.exe manage.py test cuentas.tests.ListarConceptosTests -v 2`
Expected: PASS.

- [ ] **Step 5: Create `static/js/buscador-conceptos.js`**

Copy `static/js/buscador-cuentas.js` and adapt: rename the container attribute to `data-buscador-conceptos` and the catalog variable's text source accordingly; `textoVisible(concepto)` returns `concepto.codigo + " — " + concepto.descripcion`; remove the `if (cuenta.seleccionable) { ... } else { ... }` branch entirely — every result in `listaResultados` is a plain clickable `list-group-item list-group-item-action` (there is no non-selectable tier for concepts, unlike accounts). Keep every other behavior identical (word-by-word AND filtering, 30-result cap, click-outside-to-close, select-on-focus).

- [ ] **Step 6: Commit**

```bash
git add cuentas/catalogo.py cuentas/tests.py static/js/buscador-conceptos.js
git commit -m "feat: add listar_conceptos and a matching client-side search widget"
```

---

## Task 7: `PlantillaContable` — formulario y vistas CRUD

**Files:**
- Modify: `cuentas/forms.py`
- Modify: `cuentas/views.py`
- Modify: `cuentas/urls.py`
- Create: `templates/cuentas/plantilla_list.html`
- Create: `templates/cuentas/plantilla_form.html`
- Create: `static/js/buscador-tabla-prenomina.js`
- Modify: `templates/base.html` (add the new modal for the table picker, parallel to `modalExplorador`)
- Test: `cuentas/tests.py` (append; keep every test added in Tasks 1 and 6)

**Interfaces:**
- Consumes: `nomina.lectura.PATRON_TABLA_VALIDA` (Task 2), `configuracion:listar_tablas_prenomina` URL (Task 5), `cuentas.catalogo.listar_cuentas` (existing).
- Produces: `cuentas.forms.PlantillaContableForm` — `ModelForm` on `PlantillaContable`, fields `["sistema_nomina", "tabla_prenomina", "codigo", "descripcion", "cuenta_diferencia_codigo", "activo"]`, constructor takes `sistema_contable` kwarg (same pattern as the old `CuentaDiferenciaForm.__init__`) and sets `self.instance.sistema_contable = sistema_contable`; `cuenta_diferencia_codigo` becomes a hidden `ChoiceField` fed by the existing cuentas search widget, same pattern as today's `cuenta_contable_codigo` in `MapeoCuentaForm`; `clean_tabla_prenomina` raises `forms.ValidationError` when the value doesn't match `PATRON_TABLA_VALIDA`.
- Produces URL names: `cuentas:plantilla_lista`, `cuentas:plantilla_nuevo`, `cuentas:plantilla_editar` — all under `/cuentas/plantillas/<int:sistema_contable_id>/...` exactly like today's `mapeo_*`/`diferencia_*` URLs are nested.
- Produces: `cuentas.views.PlantillaContableListView`, `PlantillaContableCreateView`, `PlantillaContableUpdateView` — same `_SistemaContableEnUrlMixin` pattern already used by `MapeoCuentaCreateView` etc.

- [ ] **Step 1: Write the failing tests**

```python
# cuentas/tests.py — append
class PlantillaContableViewTests(TestCase):
    def setUp(self):
        from pathlib import Path
        self.data_dir = str(Path(__file__).resolve().parents[1] / "DATA")
        self.sc = SistemaContable.objects.create(
            codigo="USD", nombre="Contabilidad USD",
            ruta_carpeta_trabajo=self.data_dir, ruta_carpeta_exportacion=self.data_dir, dsn_odbc="a2DATA",
        )
        self.sn = crear_sistema_nomina()

    def _primera_cuenta(self):
        from cuentas.catalogo import listar_cuentas
        return next(c["codigo"] for c in listar_cuentas(self.data_dir) if c["seleccionable"])

    def test_crear_plantilla(self):
        respuesta = self.client.post(
            reverse("cuentas:plantilla_nuevo", args=[self.sc.pk]),
            {
                "sistema_nomina": self.sn.pk, "tabla_prenomina": "a2Prenomina", "codigo": "P1",
                "descripcion": "Plantilla principal", "cuenta_diferencia_codigo": self._primera_cuenta(),
                "activo": "on",
            },
        )
        self.assertEqual(respuesta.status_code, 302)
        self.assertTrue(PlantillaContable.objects.filter(sistema_contable=self.sc, codigo="P1").exists())

    def test_nombre_de_tabla_invalido_se_rechaza(self):
        respuesta = self.client.post(
            reverse("cuentas:plantilla_nuevo", args=[self.sc.pk]),
            {
                "sistema_nomina": self.sn.pk, "tabla_prenomina": "a2Prenomina; DROP TABLE x", "codigo": "P1",
                "cuenta_diferencia_codigo": self._primera_cuenta(), "activo": "on",
            },
        )
        self.assertEqual(respuesta.status_code, 200)
        self.assertTrue(respuesta.context["form"].errors.get("tabla_prenomina"))
        self.assertEqual(PlantillaContable.objects.count(), 0)

    def test_editar_plantilla(self):
        plantilla = crear_plantilla(self.sc, self.sn, codigo="P1")
        respuesta = self.client.post(
            reverse("cuentas:plantilla_editar", args=[self.sc.pk, plantilla.pk]),
            {
                "sistema_nomina": self.sn.pk, "tabla_prenomina": "a2Prenomina", "codigo": "P1",
                "descripcion": "Corregida", "cuenta_diferencia_codigo": self._primera_cuenta(), "activo": "on",
            },
        )
        self.assertEqual(respuesta.status_code, 302)
        plantilla.refresh_from_db()
        self.assertEqual(plantilla.descripcion, "Corregida")

    def test_no_se_puede_editar_una_plantilla_de_otro_sistema_contable(self):
        otro = crear_sistema_contable("VES")
        plantilla = crear_plantilla(otro, self.sn, codigo="P1")
        respuesta = self.client.get(reverse("cuentas:plantilla_editar", args=[self.sc.pk, plantilla.pk]))
        self.assertEqual(respuesta.status_code, 404)

    def test_listado_enlaza_nuevo_y_editar(self):
        plantilla = crear_plantilla(self.sc, self.sn, codigo="P1")
        respuesta = self.client.get(reverse("cuentas:plantilla_lista", args=[self.sc.pk]))
        self.assertContains(respuesta, reverse("cuentas:plantilla_nuevo", args=[self.sc.pk]))
        self.assertContains(respuesta, reverse("cuentas:plantilla_editar", args=[self.sc.pk, plantilla.pk]))
```

- [ ] **Step 2: Run to verify failure**

Run: `.venv\Scripts\python.exe manage.py test cuentas.tests.PlantillaContableViewTests -v 2`
Expected: FAIL.

- [ ] **Step 3: Implement `cuentas/forms.py`**

Remove `TipoNominaForm` and `CuentaDiferenciaForm` entirely. Add, following the existing `MapeoCuentaForm.__init__` pattern exactly for the account search:
```python
from configuracion.models import SistemaNomina
from cuentas.models import MapeoCuenta, PlantillaContable
from nomina.lectura import PATRON_TABLA_VALIDA


class PlantillaContableForm(forms.ModelForm):
    class Meta:
        model = PlantillaContable
        fields = ["sistema_nomina", "tabla_prenomina", "codigo", "descripcion", "cuenta_diferencia_codigo", "activo"]

    def __init__(self, *args, sistema_contable=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance.sistema_contable = sistema_contable
        self.fields["sistema_nomina"].queryset = SistemaNomina.objects.filter(activo=True)
        cuentas = listar_cuentas(sistema_contable.ruta_carpeta_trabajo, sistema_contable.dsn_odbc)
        self.cuentas_lista = cuentas
        self.fields["cuenta_diferencia_codigo"] = forms.ChoiceField(
            choices=[(c["codigo"], f"{c['codigo']} - {c['descripcion']}") for c in cuentas if c["seleccionable"]],
            widget=forms.HiddenInput(), required=False,
        )

    def clean_tabla_prenomina(self):
        valor = self.cleaned_data["tabla_prenomina"]
        if not PATRON_TABLA_VALIDA.fullmatch(valor):
            raise forms.ValidationError("Nombre de tabla inválido — use solo letras, números y guion bajo.")
        return valor
```
(`required=False` on `cuenta_diferencia_codigo` matches the model's `blank=True` — a plantilla can exist before its diferencia account is set, same as it could exist with no mapeos yet.) Update `MapeoCuentaForm`: remove the `tipo_nomina` field entirely from `Meta.fields` and the `self.fields["tipo_nomina"].queryset = ...` line (the plantilla is now fixed by the URL, injected the same way `sistema_contable` used to be — see Task 8, which touches this form again for the concept search; this task only needs the `tipo_nomina` removal so the form stops referencing the deleted field).

- [ ] **Step 4: Implement `cuentas/views.py`**

Remove `TipoNominaListView/CreateView/UpdateView` and `CuentaDiferenciaListView/CreateView/UpdateView` entirely. Add, reusing `_SistemaContableEnUrlMixin` unchanged:
```python
class PlantillaContableListView(ListView):
    template_name = "cuentas/plantilla_list.html"
    context_object_name = "plantillas"

    def get_queryset(self):
        return PlantillaContable.objects.filter(
            sistema_contable_id=self.kwargs["sistema_contable_id"]
        ).select_related("sistema_nomina").order_by("sistema_nomina_id", "codigo")

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto["sistema_contable_id"] = self.kwargs["sistema_contable_id"]
        contexto["sistema_contable"] = get_object_or_404(SistemaContable, pk=self.kwargs["sistema_contable_id"])
        return contexto


class PlantillaContableCreateView(_SistemaContableEnUrlMixin, CreateView):
    form_class = PlantillaContableForm
    template_name = "cuentas/plantilla_form.html"
    extra_context = {"titulo": "Nueva plantilla contable"}

    def get_success_url(self):
        return reverse("cuentas:plantilla_lista", args=[self.kwargs["sistema_contable_id"]])


class PlantillaContableUpdateView(_SistemaContableEnUrlMixin, UpdateView):
    form_class = PlantillaContableForm
    template_name = "cuentas/plantilla_form.html"
    extra_context = {"titulo": "Editar plantilla contable"}

    def get_queryset(self):
        return PlantillaContable.objects.filter(sistema_contable_id=self.kwargs["sistema_contable_id"])

    def get_success_url(self):
        return reverse("cuentas:plantilla_lista", args=[self.kwargs["sistema_contable_id"]])
```
Update the module's imports: `from cuentas.forms import MapeoCuentaForm, PlantillaContableForm` and `from cuentas.models import MapeoCuenta, PlantillaContable` (drop `CuentaDiferenciaForm`/`CuentaDiferencia`/`TipoNominaForm`/`TipoNomina`).

- [ ] **Step 5: Wire `cuentas/urls.py`**

Remove the `tipos/*` and `diferencias/*` paths entirely. Add, keeping `mapeos/*` for Task 8 to modify next:
```python
path("plantillas/<int:sistema_contable_id>/", views.PlantillaContableListView.as_view(), name="plantilla_lista"),
path("plantillas/<int:sistema_contable_id>/nuevo/", views.PlantillaContableCreateView.as_view(), name="plantilla_nuevo"),
path(
    "plantillas/<int:sistema_contable_id>/<int:pk>/editar/",
    views.PlantillaContableUpdateView.as_view(), name="plantilla_editar",
),
```

- [ ] **Step 6: Create `templates/cuentas/plantilla_list.html`**

Follow `templates/cuentas/diferencia_list.html`'s exact structure (back-link to `configuracion:sistema_contable_lista`, `<ul class="lista-registros">`, `{% empty %}` message), but regroup by `sistema_nomina` first (same nested pattern already built in `templates/cuentas/mapeo_list.html` from the earlier `tipo_nomina` grouping, now one level simpler since there's no inner concept grouping here — only one level: group by `sistema_nomina`, each row shows `{{ plantilla.codigo }}` + `{{ plantilla.descripcion }}` + an "Editar" link and a link to that plantilla's own mapeos (added in Task 8, so for now link it to `#` or omit it — Task 8 fills this in; do not leave a broken `{% url %}` tag referencing a URL name that doesn't exist yet).

- [ ] **Step 7: Create `templates/cuentas/plantilla_form.html`**

Follow `templates/cuentas/diferencia_form.html`'s exact structure (the account search widget via `data-buscador-cuentas`/`json_script`), with one addition: next to the `tabla_prenomina` text input, a "Buscar tablas…" button (same visual pattern as the "Elegir carpeta…" button `static/js/explorador-carpetas.js` injects, but this one is static markup in the template since it only applies to this one field, not every `ruta_carpeta*` input on the page) that opens a new modal (Step 8).

- [ ] **Step 8: Add the table-picker modal to `templates/base.html` and create `static/js/buscador-tabla-prenomina.js`**

Add a second modal (`id="modalTablaPrenomina"`) right after the existing `modalExplorador` block, same `modal-header`/`modal-body#tablaPrenominaContenido`/`modal-footer` shape, with just a "Cancelar" footer button (no "Usar esta" button needed — clicking a table name in the list both fills the input and closes the modal in one action, since there is nothing to navigate deeper into, unlike the folder explorer).

`static/js/buscador-tabla-prenomina.js`:
```js
document.addEventListener("DOMContentLoaded", function () {
  var boton = document.getElementById("btn-buscar-tabla-prenomina");
  var modalEl = document.getElementById("modalTablaPrenomina");
  if (!boton || !modalEl || typeof bootstrap === "undefined") {
    return;
  }
  var modal = new bootstrap.Modal(modalEl);
  var contenido = document.getElementById("tablaPrenominaContenido");
  var inputTabla = document.getElementById("id_tabla_prenomina");
  var selectNomina = document.getElementById("id_sistema_nomina");

  boton.addEventListener("click", function () {
    contenido.innerHTML = "Buscando…";
    fetch("/configuracion/listar-tablas-prenomina/?sistema_nomina_id=" + encodeURIComponent(selectNomina.value))
      .then(function (respuesta) { return respuesta.json(); })
      .then(function (datos) {
        contenido.innerHTML = "";
        if (datos.tablas.length === 0) {
          contenido.textContent = "No se encontraron tablas con \"prenomina\" en el nombre.";
          return;
        }
        datos.tablas.forEach(function (nombre) {
          var item = document.createElement("button");
          item.type = "button";
          item.className = "list-group-item list-group-item-action";
          item.textContent = nombre;
          item.addEventListener("click", function () {
            inputTabla.value = nombre;
            modal.hide();
          });
          contenido.appendChild(item);
        });
      });
    modal.show();
  });
});
```
Add `<script src="{% static 'js/buscador-tabla-prenomina.js' %}"></script>` to `templates/base.html`, next to the existing `explorador-carpetas.js` script tag.

- [ ] **Step 9: Run to verify pass**

Run: `.venv\Scripts\python.exe manage.py test cuentas -v 2`
Expected: PASS.

- [ ] **Step 10: Commit**

```bash
git add cuentas/forms.py cuentas/views.py cuentas/urls.py cuentas/tests.py templates/cuentas/plantilla_list.html templates/cuentas/plantilla_form.html templates/base.html static/js/buscador-tabla-prenomina.js
git commit -m "feat: PlantillaContable CRUD with prenomina table discovery"
```

---

## Task 8: `MapeoCuenta` anidado dentro de una `PlantillaContable`

**Files:**
- Modify: `cuentas/forms.py`
- Modify: `cuentas/views.py`
- Modify: `cuentas/urls.py`
- Create: `templates/cuentas/plantilla_mapeo_list.html`
- Create: `templates/cuentas/plantilla_mapeo_form.html`
- Modify: `templates/cuentas/plantilla_list.html` (fill in the mapeos link left open in Task 7)
- Delete: `templates/cuentas/tiponomina_list.html`, `templates/cuentas/tiponomina_form.html`, `templates/cuentas/mapeo_list.html`, `templates/cuentas/mapeo_form.html`, `templates/cuentas/diferencia_list.html`, `templates/cuentas/diferencia_form.html`
- Test: `cuentas/tests.py` (append)

**Interfaces:**
- Consumes: `cuentas.catalogo.listar_conceptos` (Task 6), `static/js/buscador-conceptos.js` (Task 6), `cuentas.models.PlantillaContable` (Task 1).
- Produces URL names: `cuentas:mapeo_lista`, `cuentas:mapeo_nuevo`, `cuentas:mapeo_editar` — now under `/cuentas/plantillas/<int:sistema_contable_id>/<int:plantilla_id>/mapeos/...` (replaces the old `/cuentas/mapeos/<sistema_contable_id>/...` scheme; the URL *names* stay the same as before so Task 4/Task 9's templates that already call `{% url 'cuentas:mapeo_...' %}` only need their argument lists updated, not their names).

- [ ] **Step 1: Write the failing tests**

```python
# cuentas/tests.py — append
class MapeoCuentaViewTests(TestCase):
    def setUp(self):
        from pathlib import Path
        self.data_dir = str(Path(__file__).resolve().parents[1] / "DATA")
        self.sc = SistemaContable.objects.create(
            codigo="USD", nombre="Contabilidad USD",
            ruta_carpeta_trabajo=self.data_dir, ruta_carpeta_exportacion=self.data_dir, dsn_odbc="a2DATA",
        )
        self.sn = SistemaNomina.objects.create(
            codigo="EMP", nombre="Empleados", ruta_carpeta_trabajo=self.data_dir, dsn_odbc="a2DATA",
        )
        self.plantilla = crear_plantilla(self.sc, self.sn, codigo="P1")

    def _primer_concepto(self):
        from cuentas.catalogo import listar_conceptos
        return listar_conceptos(self.data_dir)[0]["codigo"]

    def _primera_cuenta(self):
        from cuentas.catalogo import listar_cuentas
        return next(c["codigo"] for c in listar_cuentas(self.data_dir) if c["seleccionable"])

    def test_crear_mapeo_elige_concepto_y_cuenta_del_catalogo(self):
        respuesta = self.client.post(
            reverse("cuentas:mapeo_nuevo", args=[self.sc.pk, self.plantilla.pk]),
            {
                "concepto_codigo": self._primer_concepto(), "concepto_descripcion": "x",
                "tipo_centro_costo": "OPE", "cuenta_contable_codigo": self._primera_cuenta(), "activo": "on",
            },
        )
        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(MapeoCuenta.objects.filter(plantilla=self.plantilla).count(), 1)

    def test_editar_mapeo_cambia_la_cuenta(self):
        from cuentas.catalogo import listar_cuentas
        cuentas = [c["codigo"] for c in listar_cuentas(self.data_dir) if c["seleccionable"]]
        mapeo = MapeoCuenta.objects.create(
            plantilla=self.plantilla, concepto_codigo=self._primer_concepto(), concepto_descripcion="x",
            tipo_centro_costo="OPE", cuenta_contable_codigo=cuentas[0],
        )
        respuesta = self.client.post(
            reverse("cuentas:mapeo_editar", args=[self.sc.pk, self.plantilla.pk, mapeo.pk]),
            {
                "concepto_codigo": mapeo.concepto_codigo, "concepto_descripcion": "x", "tipo_centro_costo": "OPE",
                "cuenta_contable_codigo": cuentas[1], "activo": "on",
            },
        )
        self.assertEqual(respuesta.status_code, 302)
        mapeo.refresh_from_db()
        self.assertEqual(mapeo.cuenta_contable_codigo, cuentas[1])

    def test_no_se_puede_editar_un_mapeo_de_otra_plantilla(self):
        otra_plantilla = crear_plantilla(self.sc, self.sn, codigo="P2")
        mapeo = MapeoCuenta.objects.create(
            plantilla=otra_plantilla, concepto_codigo=self._primer_concepto(), concepto_descripcion="x",
            tipo_centro_costo="OPE", cuenta_contable_codigo="5101",
        )
        respuesta = self.client.get(reverse("cuentas:mapeo_editar", args=[self.sc.pk, self.plantilla.pk, mapeo.pk]))
        self.assertEqual(respuesta.status_code, 404)

    def test_listado_enlaza_nuevo_y_editar(self):
        mapeo = MapeoCuenta.objects.create(
            plantilla=self.plantilla, concepto_codigo=self._primer_concepto(), concepto_descripcion="x",
            tipo_centro_costo="OPE", cuenta_contable_codigo="5101",
        )
        respuesta = self.client.get(reverse("cuentas:mapeo_lista", args=[self.sc.pk, self.plantilla.pk]))
        self.assertContains(respuesta, reverse("cuentas:mapeo_nuevo", args=[self.sc.pk, self.plantilla.pk]))
        self.assertContains(respuesta, reverse("cuentas:mapeo_editar", args=[self.sc.pk, self.plantilla.pk, mapeo.pk]))
```

- [ ] **Step 2: Run to verify failure**

Run: `.venv\Scripts\python.exe manage.py test cuentas.tests.MapeoCuentaViewTests -v 2`
Expected: FAIL.

- [ ] **Step 3: Implement `cuentas/forms.py` — finish `MapeoCuentaForm`**

```python
class MapeoCuentaForm(forms.ModelForm):
    class Meta:
        model = MapeoCuenta
        fields = ["concepto_codigo", "concepto_descripcion", "tipo_centro_costo", "cuenta_contable_codigo", "activo"]

    def __init__(self, *args, plantilla=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance.plantilla = plantilla
        sistema_nomina = plantilla.sistema_nomina
        conceptos = listar_conceptos(sistema_nomina.ruta_carpeta_trabajo, sistema_nomina.dsn_odbc)
        self.conceptos_lista = conceptos
        self.fields["concepto_codigo"] = forms.ChoiceField(
            choices=[(c["codigo"], f"{c['codigo']} - {c['descripcion']}") for c in conceptos],
            widget=forms.HiddenInput(),
        )
        self.fields["concepto_descripcion"] = forms.CharField(widget=forms.HiddenInput(), required=False)

        sistema_contable = plantilla.sistema_contable
        cuentas = listar_cuentas(sistema_contable.ruta_carpeta_trabajo, sistema_contable.dsn_odbc)
        self.cuentas_lista = cuentas
        self.fields["cuenta_contable_codigo"] = forms.ChoiceField(
            choices=[(c["codigo"], f"{c['codigo']} - {c['descripcion']}") for c in cuentas if c["seleccionable"]],
            widget=forms.HiddenInput(),
        )
```
(This replaces the `sistema_contable=None` constructor kwarg the form used to take with `plantilla=None` — the form now derives both the concept catalog's folder *and* the account catalog's folder from the single `plantilla` it's given, instead of being handed `sistema_contable` directly.) Add `from cuentas.catalogo import listar_conceptos, listar_cuentas` to this file's imports.

- [ ] **Step 4: Implement `cuentas/views.py`**

Replace `_SistemaContableEnUrlMixin`'s use in the Mapeo views with a new mixin that also resolves `plantilla_id` from the URL:
```python
class _PlantillaEnUrlMixin:
    def get_plantilla(self):
        return get_object_or_404(
            PlantillaContable, pk=self.kwargs["plantilla_id"], sistema_contable_id=self.kwargs["sistema_contable_id"],
        )

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["plantilla"] = self.get_plantilla()
        return kwargs

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto["sistema_contable_id"] = self.kwargs["sistema_contable_id"]
        contexto["plantilla_id"] = self.kwargs["plantilla_id"]
        contexto["plantilla"] = self.get_plantilla()
        contexto["cancelar_url"] = self.get_success_url()
        return contexto
```
Rewrite `MapeoCuentaListView`/`MapeoCuentaCreateView`/`MapeoCuentaUpdateView` on top of this mixin and `plantilla_id`:
```python
class MapeoCuentaListView(ListView):
    template_name = "cuentas/plantilla_mapeo_list.html"
    context_object_name = "mapeos"

    def get_queryset(self):
        return MapeoCuenta.objects.filter(plantilla_id=self.kwargs["plantilla_id"]).order_by(
            "concepto_codigo", "tipo_centro_costo"
        )

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto["sistema_contable_id"] = self.kwargs["sistema_contable_id"]
        contexto["plantilla_id"] = self.kwargs["plantilla_id"]
        contexto["plantilla"] = get_object_or_404(
            PlantillaContable, pk=self.kwargs["plantilla_id"], sistema_contable_id=self.kwargs["sistema_contable_id"],
        )
        return contexto


class MapeoCuentaCreateView(_PlantillaEnUrlMixin, CreateView):
    form_class = MapeoCuentaForm
    template_name = "cuentas/plantilla_mapeo_form.html"
    extra_context = {"titulo": "Nuevo mapeo de cuenta"}

    def get_success_url(self):
        return reverse("cuentas:mapeo_lista", args=[self.kwargs["sistema_contable_id"], self.kwargs["plantilla_id"]])


class MapeoCuentaUpdateView(_PlantillaEnUrlMixin, UpdateView):
    form_class = MapeoCuentaForm
    template_name = "cuentas/plantilla_mapeo_form.html"
    extra_context = {"titulo": "Editar mapeo de cuenta"}

    def get_queryset(self):
        return MapeoCuenta.objects.filter(plantilla_id=self.kwargs["plantilla_id"])

    def get_success_url(self):
        return reverse("cuentas:mapeo_lista", args=[self.kwargs["sistema_contable_id"], self.kwargs["plantilla_id"]])
```
`_SistemaContableEnUrlMixin` keeps being used, unmodified, by `PlantillaContable*View` from Task 7 — it is not deleted, only no longer shared with the Mapeo views.

- [ ] **Step 5: Wire `cuentas/urls.py`**

Replace the old `mapeos/<int:sistema_contable_id>/...` paths with:
```python
path(
    "plantillas/<int:sistema_contable_id>/<int:plantilla_id>/mapeos/",
    views.MapeoCuentaListView.as_view(), name="mapeo_lista",
),
path(
    "plantillas/<int:sistema_contable_id>/<int:plantilla_id>/mapeos/nuevo/",
    views.MapeoCuentaCreateView.as_view(), name="mapeo_nuevo",
),
path(
    "plantillas/<int:sistema_contable_id>/<int:plantilla_id>/mapeos/<int:pk>/editar/",
    views.MapeoCuentaUpdateView.as_view(), name="mapeo_editar",
),
```

- [ ] **Step 6: Create `templates/cuentas/plantilla_mapeo_list.html`**

Follow the single-level `{% regroup mapeos by concepto_codigo as grupos_concepto %}` pattern that `templates/cuentas/mapeo_list.html` used *before* the tipo_nomina outer grouping was added (i.e., drop the outer `{% regroup ... by tipo_nomina %}` loop entirely — a plantilla is already one combination, there is nothing left to group by at that level). Back-link goes to `{% url 'cuentas:plantilla_lista' sistema_contable_id %}`. "+ Nuevo" link goes to `{% url 'cuentas:mapeo_nuevo' sistema_contable_id plantilla_id %}`. Each mapeo's "Editar" link goes to `{% url 'cuentas:mapeo_editar' sistema_contable_id plantilla_id mapeo.pk %}`.

- [ ] **Step 7: Create `templates/cuentas/plantilla_mapeo_form.html`**

Follow `templates/cuentas/mapeo_form.html`'s exact structure for the account search (`data-buscador-cuentas`/`json_script`), and add a second, parallel block for the concept search using `data-buscador-conceptos` (Task 6's new widget) bound to the hidden `concepto_codigo`/`concepto_descripcion` fields the same way the account block is bound to `cuenta_contable_codigo`. Load `{{ form.conceptos_lista|json_script:"catalogo-conceptos" }}` alongside the existing `{{ form.cuentas_lista|json_script:"catalogo-cuentas" }}`, and add `<script src="{% static 'js/buscador-conceptos.js' %}"></script>` next to the existing `buscador-cuentas.js` tag in `{% block extra_js %}`.

- [ ] **Step 8: Fill in `templates/cuentas/plantilla_list.html`'s mapeos link**

Each plantilla row gets a "Mapeos" link to `{% url 'cuentas:mapeo_lista' sistema_contable_id plantilla.pk %}`, replacing whatever placeholder Task 7 left there.

- [ ] **Step 9: Delete the orphaned templates**

```bash
git rm templates/cuentas/tiponomina_list.html templates/cuentas/tiponomina_form.html templates/cuentas/mapeo_list.html templates/cuentas/mapeo_form.html templates/cuentas/diferencia_list.html templates/cuentas/diferencia_form.html
```

- [ ] **Step 10: Run to verify pass**

Run: `.venv\Scripts\python.exe manage.py test cuentas -v 2`
Expected: PASS.

- [ ] **Step 11: Commit**

```bash
git add cuentas/forms.py cuentas/views.py cuentas/urls.py cuentas/tests.py templates/cuentas/plantilla_mapeo_list.html templates/cuentas/plantilla_mapeo_form.html templates/cuentas/plantilla_list.html
git commit -m "feat: nest MapeoCuenta CRUD under its plantilla with concept search"
```

---

## Task 9: Navegación y plantillas de `procesos`/`configuracion`

**Files:**
- Modify: `templates/base.html` (remove the "Tipos de nómina" sidebar item)
- Delete: `templates/icons/tipos_nomina.html`
- Modify: `templates/configuracion/sistema_list.html`
- Modify: `templates/procesos/preliminar.html`
- Modify: `templates/procesos/historial_list.html`
- Modify: `templates/procesos/historial_detalle.html`
- Create: `static/js/plantilla-selector.js`
- Test: `procesos/tests.py` (extend `PreliminarViewTests` with one rendering assertion — see Step 5)

**Interfaces:**
- Consumes: `PreliminarForm`'s `sistema_nomina`/`plantilla` fields (Task 4), `PlantillaContable.sistema_nomina_id` (Task 1), `cuentas:plantilla_lista` URL name (Task 7).

- [ ] **Step 1: Remove the sidebar item**

In `templates/base.html`, delete the whole `<a class="app-sidebar-item" href="{% url 'cuentas:tiponomina_lista' %}" ...>` block (lines 49–52 of the current file). Leave every other sidebar item untouched.

```bash
git rm templates/icons/tipos_nomina.html
```

- [ ] **Step 2: Update `templates/configuracion/sistema_list.html`**

Replace:
```html
{% if es_contable %}
  <a href="{% url 'cuentas:mapeo_lista' sistema.pk %}">Mapeo de cuentas</a>
  <a href="{% url 'cuentas:diferencia_lista' sistema.pk %}">Cuentas de diferencia</a>
{% endif %}
```
with:
```html
{% if es_contable %}
  <a href="{% url 'cuentas:plantilla_lista' sistema.pk %}">Plantillas contables</a>
{% endif %}
```

- [ ] **Step 3: Rewrite the "Ver preliminar" filter form in `templates/procesos/preliminar.html`**

Replace the three `<div class="col-sm-*">{{ form.X.label_tag }}{{ form.X }}</div>` blocks (`periodo`, `tipo_nomina`, `sistema_contable`) with `periodo`, `sistema_nomina`, `plantilla` (same markup shape, just the two renamed fields). Add `data-sistema-nomina="{{ plantilla.sistema_nomina_id }}"` to every `<option>` Django renders for the `plantilla` field — this requires a small custom render instead of `{{ form.plantilla }}`:
```html
<select name="plantilla" id="id_plantilla" required>
  <option value="">---------</option>
  {% for p in form.fields.plantilla.queryset %}
    <option value="{{ p.pk }}" data-sistema-nomina="{{ p.sistema_nomina_id }}"
            {% if form.plantilla.value|stringformat:"s" == p.pk|stringformat:"s" %}selected{% endif %}>
      {{ p.codigo }} — {{ p }}
    </option>
  {% endfor %}
</select>
```
Add `<script src="{% static 'js/plantilla-selector.js' %}"></script>` to `{% block extra_js %}` (below the existing print-button script, which stays as-is).

- [ ] **Step 4: Create `static/js/plantilla-selector.js`**

```js
// En "Ver preliminar", el select de Plantilla Contable solo tiene sentido
// filtrado por el Sistema de Nómina elegido: las opciones ya traen su
// sistema de nómina en `data-sistema-nomina`, así que no hace falta ir al
// servidor -- se oculta/muestra en el cliente.
document.addEventListener("DOMContentLoaded", function () {
  var selectNomina = document.getElementById("id_sistema_nomina");
  var selectPlantilla = document.getElementById("id_plantilla");
  if (!selectNomina || !selectPlantilla) {
    return;
  }

  function filtrar() {
    var nominaElegida = selectNomina.value;
    var opcionSeleccionadaValida = false;
    Array.prototype.forEach.call(selectPlantilla.options, function (opcion) {
      if (!opcion.value) {
        return;
      }
      var coincide = !nominaElegida || opcion.dataset.sistemaNomina === nominaElegida;
      opcion.hidden = !coincide;
      if (coincide && opcion.selected) {
        opcionSeleccionadaValida = true;
      }
    });
    if (!opcionSeleccionadaValida) {
      selectPlantilla.value = "";
    }
  }

  selectNomina.addEventListener("change", filtrar);
  filtrar();
});
```

- [ ] **Step 5: Add the rendering test**

In `procesos/tests.py`'s `PreliminarViewTests`, add:
```python
    def test_select_de_plantilla_trae_el_sistema_de_nomina_para_filtrar_en_el_cliente(self):
        sistema_nomina, _, plantilla = sembrar_sistemas()
        respuesta = self.client.get(reverse("procesos:preliminar"))
        self.assertContains(respuesta, f'data-sistema-nomina="{sistema_nomina.pk}"')
```

- [ ] **Step 6: Update `templates/procesos/historial_list.html` and `historial_detalle.html`**

In `historial_list.html`, change the `<th>Tipo de nómina</th><th>Sistema contable</th>` header pair to `<th>Plantilla</th>`, and the row to `<td>{{ corrida.plantilla }}</td>` (the `PlantillaContable.__str__` — confirm it reads naturally; if the spec's model `__str__` isn't defined, add `def __str__(self): return f"{self.codigo} — {self.sistema_nomina}"` to `PlantillaContable` as part of this step, since Task 1 did not specify one). In `historial_detalle.html`, change the `<h1>` line from `{{ corrida.periodo }} — {{ corrida.tipo_nomina }} / {{ corrida.sistema_contable }}` to `{{ corrida.periodo }} — {{ corrida.plantilla }}`.

- [ ] **Step 7: Run the full suite**

Run: `.venv\Scripts\python.exe manage.py test`
Expected: PASS, every app.

- [ ] **Step 8: Commit**

```bash
git add templates/base.html templates/configuracion/sistema_list.html templates/procesos/preliminar.html templates/procesos/historial_list.html templates/procesos/historial_detalle.html static/js/plantilla-selector.js procesos/tests.py cuentas/models.py
git commit -m "feat: update navigation and templates for PlantillaContable"
```

---

## Task 10: Suite completa + prueba en vivo

**Files:** none (verification only).

- [ ] **Step 1: Run the full automated suite**

Run: `.venv\Scripts\python.exe manage.py test`
Expected: PASS, 0 failures, 0 errors.

- [ ] **Step 2: `makemigrations --check` once more**

Run: `.venv\Scripts\python.exe manage.py makemigrations --check --dry-run`
Expected: `No changes detected`.

- [ ] **Step 3: Start the server and smoke-test the real flow**

Run: `.venv\Scripts\python.exe run_waitress.py` (background).
- Visit `/configuracion/contable/` → confirm the "Plantillas contables" link appears per row, "Mapeo de cuentas"/"Cuentas de diferencia" are gone.
- Create a real `PlantillaContable` for one of the real `SistemaContable`/`SistemaNomina` pairs already configured (per this conversation's investigation: sistema contable "Contabilidad Sistema B", sistema de nómina "Nómina Empleados"), using the "Buscar tablas…" button to confirm it finds `a2Prenomina` in that folder.
- Add one real `MapeoCuenta` to it using the new concept search, confirming the dropdown search returns real `a2Concepto` codes/descriptions from that folder.
- Visit `/procesos/preliminar/`, confirm the Sistema de Nómina → Plantilla cascade hides/shows options correctly in the rendered HTML (view source or `curl`, since this is a headless environment).
- Stop the server (`Stop-Process`) — per the project's own convention, never leave an orphaned listener on port 8000.

- [ ] **Step 4: Report to the user**

Summarize what changed end-to-end and ask them to configure their real plantillas now that the screens exist (the real `MapeoCuenta`/`CuentaDiferencia` configuration was already empty going into this plan, per Task 1 Step 1 — nothing real was migrated, there is nothing to spot-check for correctness beyond the UI itself working).
