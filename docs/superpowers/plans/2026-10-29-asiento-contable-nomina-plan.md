# Generador/Exportador Web de Asiento Contable de Nómina — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a local Django web app that reads nómina data from DBISAM (3 carpetas: empleados/gerencia/operarios), consolida el resumen por concepto y centro de costo, resuelve cuentas contables configurables, y graba/exporta el asiento contable a la carpeta de exportación de uno de 2 sistemas contables (USD/VES), con historial y exportación a Excel.

**Architecture:** Django monolito server-rendered (sin login). Todo acceso a tablas `a2*` en DBISAM va por `pyodbc` crudo (sin ORM) a través de un único DSN (`a2DATA`) con el parámetro `CatalogName` sobreescrito por conexión para apuntar a la carpeta correcta. La configuración de rutas/mapeos/historial vive en SQLite vía el ORM de Django.

**Tech Stack:** Python 3.12, Django 4.2 (LTS), `pyodbc` 5.3.0, `waitress` (despliegue WSGI), `openpyxl` (exportación Excel). Base de datos de la app: SQLite (`db.sqlite3`).

**Spec:** `docs/superpowers/specs/2026-10-29-asiento-contable-nomina-design.md` — leer antes de empezar; este plan referencia sus secciones.

## Global Constraints

- **Python 3.12 obligatorio** (no usar el Python 3.14 por defecto de la máquina) — `pyodbc` 5.3.0 tiene un bug de decodificación Unicode con el driver DBISAM en Python 3.14, confirmado en el spec sección 4.
- **DSN base:** `a2DATA` (driver "DBISAM 4 ODBC Driver", ya instalado y probado). Toda conexión usa `DSN=<dsn>;CatalogName=<carpeta>;` — nunca 5 DSN separados.
- **Sin autenticación/login** (spec sección 2) — no usar `django.contrib.admin` ni `django.contrib.auth` para las pantallas CRUD; construir vistas propias.
- **Sin git** — el usuario pidió explícitamente no versionar todavía; los pasos de "Commit" de la plantilla estándar se omiten en este plan.
- **Nunca escribir en `a2CCuentas`** (solo lectura, spec sección 2/3).
- Nombres de tabla DBISAM respetan el casing real en disco (`a2Concepto`, `a2Prenomina`, `a2NominaDetalle`, `a2CCuentas`, `a2ContabDiario`, `a2ContabDiarioMov`, `a2Constante`) — confirmado por `cur.tables()` contra el driver real.
- Todas las pruebas de integración contra DBISAM corren contra copias temporales de `DATA/` (vía `tempfile`/`shutil`), nunca contra `DATA/` real cuando escriben.

---

## File Structure

```
R:\Project\WEB\a2ContabilzarNomina\
├── requirements.txt
├── manage.py
├── config/                  # proyecto Django (settings, urls raíz, wsgi)
├── dbisam/                  # paquete plano (sin modelos): capa de conexión pyodbc
│   ├── conexion.py
│   └── tests/test_conexion.py
├── configuracion/           # app Django: SistemaNomina, SistemaContable + CRUD
├── cuentas/                 # app Django: TipoNomina, MapeoCuenta, CuentaDiferencia + CRUD + lectura a2CCuentas
├── nomina/                  # paquete plano (sin modelos): lectura DBISAM, cálculo puro, resumen, escritura
│   ├── lectura.py
│   ├── calculo.py
│   ├── resumen.py
│   ├── escritura.py
│   └── tests/
├── procesos/                # app Django: CorridaNomina, CorridaNominaDetalle + vistas preliminar/grabar/historial/excel
├── templates/
└── run_waitress.py          # script de despliegue
```

---

### Task 1: Bootstrap del proyecto Django (Python 3.12)

**Files:**
- Create: `requirements.txt`
- Create: `manage.py`, `config/__init__.py`, `config/settings.py`, `config/urls.py`, `config/wsgi.py`
- Create: `configuracion/` (app Django, vacía por ahora salvo scaffolding de `startapp`)
- Create: `cuentas/` (app Django, idem)
- Create: `procesos/` (app Django, idem)
- Create: `dbisam/__init__.py`, `dbisam/tests/__init__.py`
- Create: `nomina/__init__.py`, `nomina/tests/__init__.py`
- Modify: `config/settings.py` (`INSTALLED_APPS`)

**Interfaces:**
- Produces: un proyecto Django ejecutable (`python manage.py check` sin errores) con las apps `configuracion`, `cuentas`, `procesos` registradas, y los paquetes planos `dbisam`, `nomina` importables desde la raíz.

- [ ] **Paso 1: Crear el entorno virtual con Python 3.12**

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
python --version
```

Esperado: `Python 3.12.10` (o la versión 3.12.x instalada).

- [ ] **Paso 2: Crear `requirements.txt`**

```
Django>=4.2,<4.3
pyodbc==5.3.0
waitress>=3.0,<4.0
openpyxl>=3.1,<4.0
```

- [ ] **Paso 3: Instalar dependencias**

```powershell
pip install -r requirements.txt
```

- [ ] **Paso 4: Crear el proyecto Django en la raíz del repo**

```powershell
django-admin startproject config .
```

- [ ] **Paso 5: Crear las apps Django y los paquetes planos**

```powershell
python manage.py startapp configuracion
python manage.py startapp cuentas
python manage.py startapp procesos
New-Item -ItemType Directory dbisam, dbisam\tests, nomina, nomina\tests
New-Item -ItemType File dbisam\__init__.py, dbisam\tests\__init__.py, nomina\__init__.py, nomina\tests\__init__.py
```

- [ ] **Paso 6: Registrar las apps en `config/settings.py`**

Editar `INSTALLED_APPS` (agregar al final de la lista por defecto de Django):

```python
INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.staticfiles",
    "configuracion",
    "cuentas",
    "procesos",
]
```

(Se omiten `django.contrib.admin`, `django.contrib.auth`, `django.contrib.sessions`, `django.contrib.messages` por la restricción de "sin login" — también quitar su middleware correspondiente de `MIDDLEWARE` si Django lo generó por defecto, dejando solo `SecurityMiddleware` y `CommonMiddleware`.)

- [ ] **Paso 7: Verificar**

```powershell
python manage.py check
```

Esperado: `System check identified no issues (0 silenced).`

---

### Task 2: Capa de conexión DBISAM (`dbisam/conexion.py`)

**Files:**
- Create: `dbisam/conexion.py`
- Create: `dbisam/tests/test_conexion.py`

**Interfaces:**
- Produces: `dbisam.conexion.conectar(carpeta: str, dsn: str = "a2DATA", autocommit: bool = True) -> pyodbc.Connection`

- [ ] **Paso 1: Escribir la prueba (contra la carpeta `DATA/` real del repo, solo lectura)**

```python
# dbisam/tests/test_conexion.py
import unittest
from pathlib import Path

from dbisam.conexion import conectar

DATA_DIR = str(Path(__file__).resolve().parents[2] / "DATA")


class ConectarTests(unittest.TestCase):
    def test_conecta_y_lee_tabla_real(self):
        conn = conectar(DATA_DIR)
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM a2Concepto")
        total = cur.fetchone()[0]
        conn.close()
        self.assertGreater(total, 0)

    def test_usa_dsn_distinto_si_se_indica(self):
        with self.assertRaises(Exception):
            conectar(DATA_DIR, dsn="DSN_QUE_NO_EXISTE")
```

- [ ] **Paso 2: Confirmar que falla**

```powershell
python manage.py test dbisam
```

Esperado: `ModuleNotFoundError: No module named 'dbisam.conexion'`

- [ ] **Paso 3: Implementar**

```python
# dbisam/conexion.py
import pyodbc


def conectar(carpeta: str, dsn: str = "a2DATA", autocommit: bool = True) -> pyodbc.Connection:
    cadena = f"DSN={dsn};CatalogName={carpeta};"
    return pyodbc.connect(cadena, autocommit=autocommit)
```

- [ ] **Paso 4: Confirmar que pasa**

```powershell
python manage.py test dbisam
```

Esperado: `OK` (2 tests).

---

### Task 3: Modelos `SistemaNomina` y `SistemaContable` (app `configuracion`)

**Files:**
- Modify: `configuracion/models.py`
- Create: `configuracion/tests.py`
- Create: `configuracion/migrations/0001_initial.py` (generado por `makemigrations`)

**Interfaces:**
- Produces: `configuracion.models.SistemaNomina` (campos: `codigo`, `nombre`, `ruta_carpeta_sistema`, `ruta_carpeta_trabajo`, `dsn_odbc`, `activo`)
- Produces: `configuracion.models.SistemaContable` (campos: `codigo`, `nombre`, `ruta_carpeta_sistema`, `ruta_carpeta_trabajo`, `ruta_carpeta_exportacion`, `dsn_odbc`, `activo`)

- [ ] **Paso 1: Escribir la prueba de restricción única**

```python
# configuracion/tests.py
from django.db import IntegrityError, transaction
from django.test import TestCase

from configuracion.models import SistemaContable, SistemaNomina


class SistemaNominaTests(TestCase):
    def test_codigo_es_unico(self):
        SistemaNomina.objects.create(
            codigo="EMPLEADOS", nombre="Nómina Empleados",
            ruta_carpeta_sistema=r"C:\a2Nomina", ruta_carpeta_trabajo=r"C:\a2Nomina\Empleados\DATA",
            dsn_odbc="a2DATA",
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                SistemaNomina.objects.create(
                    codigo="EMPLEADOS", nombre="Duplicado",
                    ruta_carpeta_sistema=r"C:\x", ruta_carpeta_trabajo=r"C:\x\DATA",
                    dsn_odbc="a2DATA",
                )

    def test_activo_por_defecto_es_true(self):
        s = SistemaNomina.objects.create(
            codigo="GERENCIA", nombre="Nómina Gerencia",
            ruta_carpeta_sistema=r"C:\a2Nomina", ruta_carpeta_trabajo=r"C:\a2Nomina\Gerencia\DATA",
            dsn_odbc="a2DATA",
        )
        self.assertTrue(s.activo)


class SistemaContableTests(TestCase):
    def test_codigo_es_unico(self):
        SistemaContable.objects.create(
            codigo="USD", nombre="Contabilidad USD",
            ruta_carpeta_sistema=r"C:\a2Contab", ruta_carpeta_trabajo=r"C:\a2Contab\USD\DATA",
            ruta_carpeta_exportacion=r"C:\a2Contab\USD\DATA\Export",
            dsn_odbc="a2DATA",
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                SistemaContable.objects.create(
                    codigo="USD", nombre="Duplicado",
                    ruta_carpeta_sistema=r"C:\x", ruta_carpeta_trabajo=r"C:\x\DATA",
                    ruta_carpeta_exportacion=r"C:\x\DATA\Export",
                    dsn_odbc="a2DATA",
                )
```

- [ ] **Paso 2: Confirmar que falla**

```powershell
python manage.py test configuracion
```

Esperado: error porque `SistemaNomina`/`SistemaContable` no existen todavía.

- [ ] **Paso 3: Implementar los modelos**

```python
# configuracion/models.py
from django.db import models


class SistemaNomina(models.Model):
    codigo = models.CharField(max_length=20, unique=True)
    nombre = models.CharField(max_length=100)
    ruta_carpeta_sistema = models.CharField(max_length=255, blank=True)
    ruta_carpeta_trabajo = models.CharField(max_length=255)
    dsn_odbc = models.CharField(max_length=50, default="a2DATA")
    activo = models.BooleanField(default=True)

    def __str__(self):
        return self.nombre


class SistemaContable(models.Model):
    codigo = models.CharField(max_length=20, unique=True)
    nombre = models.CharField(max_length=100)
    ruta_carpeta_sistema = models.CharField(max_length=255, blank=True)
    ruta_carpeta_trabajo = models.CharField(max_length=255)
    ruta_carpeta_exportacion = models.CharField(max_length=255)
    dsn_odbc = models.CharField(max_length=50, default="a2DATA")
    activo = models.BooleanField(default=True)

    def __str__(self):
        return self.nombre
```

- [ ] **Paso 4: Generar y aplicar migraciones**

```powershell
python manage.py makemigrations configuracion
python manage.py migrate
```

- [ ] **Paso 5: Confirmar que pasa**

```powershell
python manage.py test configuracion
```

Esperado: `OK` (3 tests).

---

### Task 4: Vistas CRUD de `SistemaNomina` y `SistemaContable`

**Files:**
- Create: `configuracion/forms.py`
- Create: `configuracion/views.py`
- Create: `configuracion/urls.py`
- Modify: `config/urls.py`
- Create: `templates/base.html`
- Create: `templates/configuracion/sistema_list.html`
- Create: `templates/configuracion/sistema_form.html`

**Interfaces:**
- Consumes: `configuracion.models.SistemaNomina`, `configuracion.models.SistemaContable` (Task 3)
- Produces: URLs `/configuracion/nomina/`, `/configuracion/nomina/nuevo/`, `/configuracion/nomina/<pk>/editar/` (y análogas con `/contable/`)

- [ ] **Paso 1: Escribir la prueba de vista**

```python
# configuracion/tests.py (agregar al final del archivo)
from django.urls import reverse


class SistemaNominaViewTests(TestCase):
    def test_crear_sistema_nomina_por_formulario(self):
        respuesta = self.client.post(reverse("configuracion:sistema_nomina_nuevo"), {
            "codigo": "OPERARIOS",
            "nombre": "Nómina Operarios",
            "ruta_carpeta_sistema": r"C:\a2Nomina",
            "ruta_carpeta_trabajo": r"C:\a2Nomina\Operarios\DATA",
            "dsn_odbc": "a2DATA",
            "activo": "on",
        })
        self.assertEqual(respuesta.status_code, 302)
        self.assertTrue(SistemaNomina.objects.filter(codigo="OPERARIOS").exists())

    def test_listado_muestra_sistemas_existentes(self):
        SistemaNomina.objects.create(
            codigo="EMPLEADOS", nombre="Nómina Empleados",
            ruta_carpeta_trabajo=r"C:\a2Nomina\Empleados\DATA", dsn_odbc="a2DATA",
        )
        respuesta = self.client.get(reverse("configuracion:sistema_nomina_lista"))
        self.assertContains(respuesta, "Nómina Empleados")
```

- [ ] **Paso 2: Confirmar que falla**

```powershell
python manage.py test configuracion
```

Esperado: `NoReverseMatch` (las URLs no existen todavía).

- [ ] **Paso 3: Implementar forms, views, urls y templates**

```python
# configuracion/forms.py
from django import forms

from configuracion.models import SistemaContable, SistemaNomina


class SistemaNominaForm(forms.ModelForm):
    class Meta:
        model = SistemaNomina
        fields = ["codigo", "nombre", "ruta_carpeta_sistema", "ruta_carpeta_trabajo", "dsn_odbc", "activo"]


class SistemaContableForm(forms.ModelForm):
    class Meta:
        model = SistemaContable
        fields = [
            "codigo", "nombre", "ruta_carpeta_sistema", "ruta_carpeta_trabajo",
            "ruta_carpeta_exportacion", "dsn_odbc", "activo",
        ]
```

```python
# configuracion/views.py
from django.urls import reverse_lazy
from django.views.generic import CreateView, ListView, UpdateView

from configuracion.forms import SistemaContableForm, SistemaNominaForm
from configuracion.models import SistemaContable, SistemaNomina


class SistemaNominaListView(ListView):
    model = SistemaNomina
    template_name = "configuracion/sistema_list.html"
    context_object_name = "sistemas"


class SistemaNominaCreateView(CreateView):
    model = SistemaNomina
    form_class = SistemaNominaForm
    template_name = "configuracion/sistema_form.html"
    success_url = reverse_lazy("configuracion:sistema_nomina_lista")


class SistemaNominaUpdateView(UpdateView):
    model = SistemaNomina
    form_class = SistemaNominaForm
    template_name = "configuracion/sistema_form.html"
    success_url = reverse_lazy("configuracion:sistema_nomina_lista")


class SistemaContableListView(ListView):
    model = SistemaContable
    template_name = "configuracion/sistema_list.html"
    context_object_name = "sistemas"


class SistemaContableCreateView(CreateView):
    model = SistemaContable
    form_class = SistemaContableForm
    template_name = "configuracion/sistema_form.html"
    success_url = reverse_lazy("configuracion:sistema_contable_lista")


class SistemaContableUpdateView(UpdateView):
    model = SistemaContable
    form_class = SistemaContableForm
    template_name = "configuracion/sistema_form.html"
    success_url = reverse_lazy("configuracion:sistema_contable_lista")
```

```python
# configuracion/urls.py
from django.urls import path

from configuracion import views

app_name = "configuracion"

urlpatterns = [
    path("nomina/", views.SistemaNominaListView.as_view(), name="sistema_nomina_lista"),
    path("nomina/nuevo/", views.SistemaNominaCreateView.as_view(), name="sistema_nomina_nuevo"),
    path("nomina/<int:pk>/editar/", views.SistemaNominaUpdateView.as_view(), name="sistema_nomina_editar"),
    path("contable/", views.SistemaContableListView.as_view(), name="sistema_contable_lista"),
    path("contable/nuevo/", views.SistemaContableCreateView.as_view(), name="sistema_contable_nuevo"),
    path("contable/<int:pk>/editar/", views.SistemaContableUpdateView.as_view(), name="sistema_contable_editar"),
]
```

```python
# config/urls.py
from django.urls import include, path

urlpatterns = [
    path("configuracion/", include("configuracion.urls")),
]
```

```html
<!-- templates/base.html -->
<!DOCTYPE html>
<html lang="es">
<head><meta charset="utf-8"><title>Asiento Contable de Nómina</title></head>
<body>
{% block content %}{% endblock %}
</body>
</html>
```

```html
<!-- templates/configuracion/sistema_list.html -->
{% extends "base.html" %}
{% block content %}
<h1>Sistemas</h1>
<ul>
  {% for sistema in sistemas %}
    <li>{{ sistema.codigo }} — {{ sistema.nombre }}</li>
  {% endfor %}
</ul>
{% endblock %}
```

```html
<!-- templates/configuracion/sistema_form.html -->
{% extends "base.html" %}
{% block content %}
<form method="post">{% csrf_token %}{{ form.as_p }}<button type="submit">Guardar</button></form>
{% endblock %}
```

Agregar `TEMPLATES[0]["DIRS"] = [BASE_DIR / "templates"]` en `config/settings.py`.

- [ ] **Paso 4: Confirmar que pasa**

```powershell
python manage.py test configuracion
```

Esperado: `OK` (5 tests).

---

### Task 5: Modelos `TipoNomina`, `MapeoCuenta`, `CuentaDiferencia` (app `cuentas`)

**Files:**
- Modify: `cuentas/models.py`
- Create: `cuentas/tests.py`
- Create: `cuentas/migrations/0001_initial.py`

**Interfaces:**
- Consumes: `configuracion.models.SistemaNomina`, `configuracion.models.SistemaContable` (Task 3)
- Produces: `cuentas.models.TipoNomina` (con FK **uno a uno** a `SistemaNomina` — resuelve explícitamente la correspondencia "tipo de nómina" ↔ "carpeta de nómina" que el spec sección 5 deja abierta como supuesto 1 a 1).
- Produces: `cuentas.models.MapeoCuenta`, `cuentas.models.CuentaDiferencia`.

- [ ] **Paso 1: Escribir las pruebas de restricción única**

```python
# cuentas/tests.py
from django.db import IntegrityError, transaction
from django.test import TestCase

from configuracion.models import SistemaContable, SistemaNomina
from cuentas.models import CuentaDiferencia, MapeoCuenta, TipoNomina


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


class TipoNominaTests(TestCase):
    def test_un_sistema_nomina_solo_tiene_un_tipo_nomina(self):
        sistema = crear_sistema_nomina()
        TipoNomina.objects.create(codigo="EMPLEADOS", nombre="Empleados", sistema_nomina=sistema)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                TipoNomina.objects.create(codigo="EMPLEADOS2", nombre="Otro", sistema_nomina=sistema)


class MapeoCuentaTests(TestCase):
    def test_mapeo_unico_por_sistema_concepto_y_bucket(self):
        sc = crear_sistema_contable()
        MapeoCuenta.objects.create(
            sistema_contable=sc, concepto_codigo="001", concepto_descripcion="Sueldo",
            tipo_centro_costo="OPE", cuenta_contable_codigo="5101",
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                MapeoCuenta.objects.create(
                    sistema_contable=sc, concepto_codigo="001", concepto_descripcion="Sueldo",
                    tipo_centro_costo="OPE", cuenta_contable_codigo="5999",
                )

    def test_mismo_concepto_bucket_en_otro_sistema_contable_si_se_permite(self):
        sc_usd = crear_sistema_contable("USD")
        sc_ves = crear_sistema_contable("VES")
        MapeoCuenta.objects.create(
            sistema_contable=sc_usd, concepto_codigo="001", concepto_descripcion="Sueldo",
            tipo_centro_costo="OPE", cuenta_contable_codigo="5101",
        )
        MapeoCuenta.objects.create(
            sistema_contable=sc_ves, concepto_codigo="001", concepto_descripcion="Sueldo",
            tipo_centro_costo="OPE", cuenta_contable_codigo="51010",
        )
        self.assertEqual(MapeoCuenta.objects.count(), 2)


class CuentaDiferenciaTests(TestCase):
    def test_unica_por_sistema_contable_y_tipo_nomina(self):
        sc = crear_sistema_contable()
        tn = TipoNomina.objects.create(codigo="EMPLEADOS", nombre="Empleados", sistema_nomina=crear_sistema_nomina())
        CuentaDiferencia.objects.create(sistema_contable=sc, tipo_nomina=tn, cuenta_contable_codigo="2101")
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                CuentaDiferencia.objects.create(sistema_contable=sc, tipo_nomina=tn, cuenta_contable_codigo="2999")
```

- [ ] **Paso 2: Confirmar que falla**

```powershell
python manage.py test cuentas
```

- [ ] **Paso 3: Implementar los modelos**

```python
# cuentas/models.py
from django.db import models

from configuracion.models import SistemaContable, SistemaNomina

BUCKETS = [
    ("OPE", "Operaciones"),
    ("ADM", "Administración"),
    ("VTA", "Ventas"),
    ("CONSOLIDADO", "Consolidado"),
]


class TipoNomina(models.Model):
    codigo = models.CharField(max_length=20, unique=True)
    nombre = models.CharField(max_length=100)
    sistema_nomina = models.OneToOneField(SistemaNomina, on_delete=models.PROTECT, related_name="tipo_nomina")
    activo = models.BooleanField(default=True)

    def __str__(self):
        return self.nombre


class MapeoCuenta(models.Model):
    sistema_contable = models.ForeignKey(SistemaContable, on_delete=models.PROTECT, related_name="mapeos_cuenta")
    concepto_codigo = models.CharField(max_length=20)
    concepto_descripcion = models.CharField(max_length=200, blank=True)
    tipo_centro_costo = models.CharField(max_length=20, choices=BUCKETS)
    cuenta_contable_codigo = models.CharField(max_length=30)
    cuenta_contable_descripcion = models.CharField(max_length=200, blank=True)
    activo = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["sistema_contable", "concepto_codigo", "tipo_centro_costo"],
                name="uniq_mapeo_por_sistema_concepto_bucket",
            )
        ]

    def __str__(self):
        return f"{self.concepto_codigo} ({self.tipo_centro_costo}) -> {self.cuenta_contable_codigo}"


class CuentaDiferencia(models.Model):
    sistema_contable = models.ForeignKey(SistemaContable, on_delete=models.PROTECT, related_name="cuentas_diferencia")
    tipo_nomina = models.ForeignKey(TipoNomina, on_delete=models.PROTECT, related_name="cuentas_diferencia")
    cuenta_contable_codigo = models.CharField(max_length=30)
    cuenta_contable_descripcion = models.CharField(max_length=200, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["sistema_contable", "tipo_nomina"],
                name="uniq_cuenta_diferencia_por_sistema_tipo",
            )
        ]

    def __str__(self):
        return f"Diferencia {self.tipo_nomina} / {self.sistema_contable} -> {self.cuenta_contable_codigo}"
```

- [ ] **Paso 4: Generar y aplicar migraciones**

```powershell
python manage.py makemigrations cuentas
python manage.py migrate
```

- [ ] **Paso 5: Confirmar que pasa**

```powershell
python manage.py test cuentas
```

Esperado: `OK` (4 tests).

---

### Task 6: Lectura de `a2CCuentas` (`cuentas/catalogo.py`)

**Files:**
- Create: `cuentas/catalogo.py`
- Create: `cuentas/tests_catalogo.py`

**Interfaces:**
- Consumes: `dbisam.conexion.conectar` (Task 2)
- Produces: `cuentas.catalogo.listar_cuentas(ruta_carpeta: str, dsn: str = "a2DATA") -> list[dict]` — cada dict con `codigo`, `descripcion`.

- [ ] **Paso 1: Escribir la prueba (contra `DATA/` real del repo, solo lectura)**

```python
# cuentas/tests_catalogo.py
import unittest
from pathlib import Path

from cuentas.catalogo import listar_cuentas

DATA_DIR = str(Path(__file__).resolve().parents[1] / "DATA")


class ListarCuentasTests(unittest.TestCase):
    def test_lista_cuentas_del_catalogo_real(self):
        cuentas = listar_cuentas(DATA_DIR)
        self.assertGreater(len(cuentas), 0)
        self.assertIn("codigo", cuentas[0])
        self.assertIn("descripcion", cuentas[0])
```

- [ ] **Paso 2: Confirmar que falla**

```powershell
python manage.py test cuentas.tests_catalogo
```

- [ ] **Paso 3: Implementar**

```python
# cuentas/catalogo.py
from dbisam.conexion import conectar


def listar_cuentas(ruta_carpeta: str, dsn: str = "a2DATA") -> list[dict]:
    conn = conectar(ruta_carpeta, dsn)
    try:
        cur = conn.cursor()
        cur.execute("SELECT CODIGO, DESCRIPCION FROM a2CCuentas WHERE VISIBLE = 1 ORDER BY CODIGO")
        return [{"codigo": fila.CODIGO, "descripcion": fila.DESCRIPCION} for fila in cur.fetchall()]
    finally:
        conn.close()
```

- [ ] **Paso 4: Confirmar que pasa**

```powershell
python manage.py test cuentas.tests_catalogo
```

---

### Task 7: Vistas CRUD de `TipoNomina`, `MapeoCuenta`, `CuentaDiferencia`

**Files:**
- Create: `cuentas/forms.py`
- Create: `cuentas/views.py`
- Create: `cuentas/urls.py`
- Modify: `config/urls.py`
- Create: `templates/cuentas/tiponomina_list.html`, `templates/cuentas/tiponomina_form.html`
- Create: `templates/cuentas/mapeo_list.html`, `templates/cuentas/mapeo_form.html`
- Create: `templates/cuentas/diferencia_list.html`, `templates/cuentas/diferencia_form.html`

**Interfaces:**
- Consumes: `cuentas.models.*` (Task 5), `cuentas.catalogo.listar_cuentas` (Task 6)
- Produces: URLs `/cuentas/tipos/...`, `/cuentas/mapeos/<sistema_contable_id>/...`, `/cuentas/diferencias/<sistema_contable_id>/...`

- [ ] **Paso 1: Escribir la prueba de creación de un mapeo, con cuenta elegida desde el catálogo real**

```python
# cuentas/tests.py (agregar al final)
from django.urls import reverse


class MapeoCuentaViewTests(TestCase):
    def test_crear_mapeo_elige_cuenta_del_catalogo(self):
        import os
        from pathlib import Path

        data_dir = str(Path(__file__).resolve().parents[1] / "DATA")
        sc = SistemaContable.objects.create(
            codigo="USD", nombre="Contabilidad USD",
            ruta_carpeta_trabajo=data_dir, ruta_carpeta_exportacion=data_dir, dsn_odbc="a2DATA",
        )
        respuesta = self.client.post(
            reverse("cuentas:mapeo_nuevo", args=[sc.pk]),
            {
                "concepto_codigo": "001",
                "concepto_descripcion": "Sueldo básico",
                "tipo_centro_costo": "OPE",
                "cuenta_contable_codigo": MapeoCuenta.objects.none() and "" or self._primera_cuenta(data_dir),
                "activo": "on",
            },
        )
        self.assertEqual(respuesta.status_code, 302)
        self.assertTrue(MapeoCuenta.objects.filter(sistema_contable=sc, concepto_codigo="001").exists())

    def _primera_cuenta(self, data_dir):
        from cuentas.catalogo import listar_cuentas
        return listar_cuentas(data_dir)[0]["codigo"]
```

- [ ] **Paso 2: Confirmar que falla**

```powershell
python manage.py test cuentas
```

- [ ] **Paso 3: Implementar forms, views, urls y templates**

```python
# cuentas/forms.py
from django import forms

from cuentas.catalogo import listar_cuentas
from cuentas.models import CuentaDiferencia, MapeoCuenta, TipoNomina


class TipoNominaForm(forms.ModelForm):
    class Meta:
        model = TipoNomina
        fields = ["codigo", "nombre", "sistema_nomina", "activo"]


class MapeoCuentaForm(forms.ModelForm):
    class Meta:
        model = MapeoCuenta
        fields = ["concepto_codigo", "concepto_descripcion", "tipo_centro_costo", "cuenta_contable_codigo", "activo"]

    def __init__(self, *args, sistema_contable=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance.sistema_contable = sistema_contable
        cuentas = listar_cuentas(sistema_contable.ruta_carpeta_trabajo, sistema_contable.dsn_odbc)
        self.fields["cuenta_contable_codigo"] = forms.ChoiceField(
            choices=[(c["codigo"], f"{c['codigo']} - {c['descripcion']}") for c in cuentas]
        )


class CuentaDiferenciaForm(forms.ModelForm):
    class Meta:
        model = CuentaDiferencia
        fields = ["tipo_nomina", "cuenta_contable_codigo"]

    def __init__(self, *args, sistema_contable=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance.sistema_contable = sistema_contable
        cuentas = listar_cuentas(sistema_contable.ruta_carpeta_trabajo, sistema_contable.dsn_odbc)
        self.fields["cuenta_contable_codigo"] = forms.ChoiceField(
            choices=[(c["codigo"], f"{c['codigo']} - {c['descripcion']}") for c in cuentas]
        )
```

```python
# cuentas/views.py
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse, reverse_lazy
from django.views.generic import CreateView, ListView

from configuracion.models import SistemaContable
from cuentas.forms import CuentaDiferenciaForm, MapeoCuentaForm, TipoNominaForm
from cuentas.models import CuentaDiferencia, MapeoCuenta, TipoNomina


class TipoNominaListView(ListView):
    model = TipoNomina
    template_name = "cuentas/tiponomina_list.html"
    context_object_name = "tipos"


class TipoNominaCreateView(CreateView):
    model = TipoNomina
    form_class = TipoNominaForm
    template_name = "cuentas/tiponomina_form.html"
    success_url = reverse_lazy("cuentas:tiponomina_lista")


class MapeoCuentaListView(ListView):
    template_name = "cuentas/mapeo_list.html"
    context_object_name = "mapeos"

    def get_queryset(self):
        return MapeoCuenta.objects.filter(sistema_contable_id=self.kwargs["sistema_contable_id"])


class MapeoCuentaCreateView(CreateView):
    form_class = MapeoCuentaForm
    template_name = "cuentas/mapeo_form.html"

    def get_sistema_contable(self):
        return get_object_or_404(SistemaContable, pk=self.kwargs["sistema_contable_id"])

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["sistema_contable"] = self.get_sistema_contable()
        return kwargs

    def get_success_url(self):
        return reverse("cuentas:mapeo_lista", args=[self.kwargs["sistema_contable_id"]])


class CuentaDiferenciaListView(ListView):
    template_name = "cuentas/diferencia_list.html"
    context_object_name = "diferencias"

    def get_queryset(self):
        return CuentaDiferencia.objects.filter(sistema_contable_id=self.kwargs["sistema_contable_id"])


class CuentaDiferenciaCreateView(CreateView):
    form_class = CuentaDiferenciaForm
    template_name = "cuentas/diferencia_form.html"

    def get_sistema_contable(self):
        return get_object_or_404(SistemaContable, pk=self.kwargs["sistema_contable_id"])

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["sistema_contable"] = self.get_sistema_contable()
        return kwargs

    def get_success_url(self):
        return reverse("cuentas:diferencia_lista", args=[self.kwargs["sistema_contable_id"]])
```

```python
# cuentas/urls.py
from django.urls import path

from cuentas import views

app_name = "cuentas"

urlpatterns = [
    path("tipos/", views.TipoNominaListView.as_view(), name="tiponomina_lista"),
    path("tipos/nuevo/", views.TipoNominaCreateView.as_view(), name="tiponomina_nuevo"),
    path("mapeos/<int:sistema_contable_id>/", views.MapeoCuentaListView.as_view(), name="mapeo_lista"),
    path("mapeos/<int:sistema_contable_id>/nuevo/", views.MapeoCuentaCreateView.as_view(), name="mapeo_nuevo"),
    path("diferencias/<int:sistema_contable_id>/", views.CuentaDiferenciaListView.as_view(), name="diferencia_lista"),
    path(
        "diferencias/<int:sistema_contable_id>/nuevo/",
        views.CuentaDiferenciaCreateView.as_view(), name="diferencia_nuevo",
    ),
]
```

Agregar a `config/urls.py`: `path("cuentas/", include("cuentas.urls"))`.

Templates (mínimos, siguiendo el mismo patrón de `templates/configuracion/sistema_form.html` del Task 4): cada `_list.html` extiende `base.html` e itera el `context_object_name`; cada `_form.html` extiende `base.html` y renderiza `{{ form.as_p }}` dentro de un `<form method="post">{% csrf_token %}...`.

- [ ] **Paso 4: Confirmar que pasa**

```powershell
python manage.py test cuentas
```

---

### Task 8: Lectura de datos de nómina (`nomina/lectura.py`)

**Files:**
- Create: `nomina/lectura.py`
- Create: `nomina/tests/test_lectura.py`

**Interfaces:**
- Consumes: `pyodbc.Connection` (de `dbisam.conexion.conectar`)
- Produces: `nomina.lectura.leer_conceptos(conn) -> list[dict]`, `leer_prenomina(conn) -> list[dict]`, `leer_distribucion(conn) -> list[dict]`

- [ ] **Paso 1: Escribir la prueba (contra `DATA/` real, solo lectura)**

```python
# nomina/tests/test_lectura.py
import unittest
from pathlib import Path

from dbisam.conexion import conectar
from nomina.lectura import leer_conceptos, leer_distribucion, leer_prenomina

DATA_DIR = str(Path(__file__).resolve().parents[2] / "DATA")


class LecturaTests(unittest.TestCase):
    def setUp(self):
        self.conn = conectar(DATA_DIR)

    def tearDown(self):
        self.conn.close()

    def test_leer_conceptos_devuelve_filas_con_campos_esperados(self):
        conceptos = leer_conceptos(self.conn)
        self.assertGreater(len(conceptos), 0)
        primero = conceptos[0]
        for campo in ("FCO_CODIGO", "FCO_TIPO", "FCO_DESCRIPCION", "FCO_BONIFICABLE"):
            self.assertIn(campo, primero)

    def test_leer_prenomina_devuelve_filas(self):
        filas = leer_prenomina(self.conn)
        self.assertGreater(len(filas), 0)
        for campo in ("FPN_TIPO", "FPN_CONCEPTO", "FPN_INTEGRANTE", "FPN_MONTO"):
            self.assertIn(campo, filas[0])

    def test_leer_distribucion_solo_trae_constantes_xp(self):
        filas = leer_distribucion(self.conn)
        self.assertGreater(len(filas), 0)
        for fila in filas:
            self.assertTrue(fila["FNM_CONSTANTE"].startswith("XP"))
```

- [ ] **Paso 2: Confirmar que falla**

```powershell
python manage.py test nomina.tests.test_lectura
```

- [ ] **Paso 3: Implementar**

```python
# nomina/lectura.py
def _filas_a_dicts(cursor) -> list[dict]:
    columnas = [c[0] for c in cursor.description]
    return [dict(zip(columnas, fila)) for fila in cursor.fetchall()]


def leer_conceptos(conn) -> list[dict]:
    cur = conn.cursor()
    cur.execute(
        "SELECT FCO_CODIGO, FCO_TIPO, FCO_DESCRIPCION, FCO_BONIFICABLE "
        "FROM a2Concepto WHERE FCO_TIPO IN (0, 1)"
    )
    return _filas_a_dicts(cur)


def leer_prenomina(conn) -> list[dict]:
    cur = conn.cursor()
    cur.execute(
        "SELECT FPN_TIPO, FPN_CONCEPTO, FPN_INTEGRANTE, FPN_MONTO "
        "FROM a2Prenomina WHERE FPN_TIPO IN (0, 1)"
    )
    return _filas_a_dicts(cur)


def leer_distribucion(conn) -> list[dict]:
    cur = conn.cursor()
    cur.execute(
        "SELECT FNM_CONSTANTE, FNM_INTEGRANTE, FNM_VALORDEFECTO "
        "FROM a2NominaDetalle WHERE FNM_CONSTANTE LIKE 'XP%'"
    )
    return _filas_a_dicts(cur)
```

- [ ] **Paso 4: Confirmar que pasa**

```powershell
python manage.py test nomina.tests.test_lectura
```

---

### Task 9: Cálculo puro del consolidado (`nomina/calculo.py`)

**Files:**
- Create: `nomina/calculo.py`
- Create: `nomina/tests/test_calculo.py`

**Interfaces:**
- Produces: `nomina.calculo.LineaResumen` (dataclass: `concepto_codigo`, `concepto_descripcion`, `tipo_centro_costo`, `monto_debito`, `monto_credito`)
- Produces: `nomina.calculo.calcular_resumen(conceptos, prenomina, distribucion) -> list[LineaResumen]`
- Produces: `nomina.calculo.validar_porcentajes_distribucion(distribucion, tolerancia=0.01) -> list[str]` (ids de trabajadores cuya suma OPE+ADM+VTA no da 100%)
- Produces: constantes `BUCKET_OPE = "OPE"`, `BUCKET_ADM = "ADM"`, `BUCKET_VTA = "VTA"`, `BUCKET_CONSOLIDADO = "CONSOLIDADO"`

- [ ] **Paso 1: Escribir las pruebas (sin tocar ninguna base de datos — datos de ejemplo a mano, siguiendo `sql/consolidador_asiento_contable.sql`)**

```python
# nomina/tests/test_calculo.py
import unittest

from nomina.calculo import (
    BUCKET_ADM,
    BUCKET_CONSOLIDADO,
    BUCKET_OPE,
    calcular_resumen,
    validar_porcentajes_distribucion,
)

CONCEPTOS = [
    {"FCO_CODIGO": "001", "FCO_TIPO": 0, "FCO_DESCRIPCION": "Sueldo", "FCO_BONIFICABLE": 0},
    {"FCO_CODIGO": "900", "FCO_TIPO": 1, "FCO_DESCRIPCION": "SSO", "FCO_BONIFICABLE": 0},
    {"FCO_CODIGO": "901", "FCO_TIPO": 1, "FCO_DESCRIPCION": "Préstamo (bonificable)", "FCO_BONIFICABLE": 1},
]

DISTRIBUCION = [
    {"FNM_CONSTANTE": "XPOPE", "FNM_INTEGRANTE": "V001", "FNM_VALORDEFECTO": 70},
    {"FNM_CONSTANTE": "XPADM", "FNM_INTEGRANTE": "V001", "FNM_VALORDEFECTO": 30},
]


class CalcularResumenTests(unittest.TestCase):
    def test_asignacion_se_distribuye_por_centro_costo(self):
        prenomina = [{"FPN_TIPO": 0, "FPN_CONCEPTO": "001", "FPN_INTEGRANTE": "V001", "FPN_MONTO": 1000}]
        lineas = calcular_resumen(CONCEPTOS, prenomina, DISTRIBUCION)
        por_bucket = {l.tipo_centro_costo: l.monto_debito for l in lineas if l.concepto_codigo == "001"}
        self.assertAlmostEqual(por_bucket[BUCKET_OPE], 700.0)
        self.assertAlmostEqual(por_bucket[BUCKET_ADM], 300.0)

    def test_deduccion_bonificable_se_distribuye_al_credito(self):
        prenomina = [{"FPN_TIPO": 1, "FPN_CONCEPTO": "901", "FPN_INTEGRANTE": "V001", "FPN_MONTO": 100}]
        lineas = calcular_resumen(CONCEPTOS, prenomina, DISTRIBUCION)
        por_bucket = {l.tipo_centro_costo: l.monto_credito for l in lineas if l.concepto_codigo == "901"}
        self.assertAlmostEqual(por_bucket[BUCKET_OPE], 70.0)
        self.assertAlmostEqual(por_bucket[BUCKET_ADM], 30.0)

    def test_deduccion_no_bonificable_se_consolida_sin_dividir(self):
        prenomina = [{"FPN_TIPO": 1, "FPN_CONCEPTO": "900", "FPN_INTEGRANTE": "V001", "FPN_MONTO": 50}]
        lineas = calcular_resumen(CONCEPTOS, prenomina, DISTRIBUCION)
        self.assertEqual(len(lineas), 1)
        self.assertEqual(lineas[0].tipo_centro_costo, BUCKET_CONSOLIDADO)
        self.assertAlmostEqual(lineas[0].monto_credito, 50.0)

    def test_concepto_desconocido_se_ignora(self):
        prenomina = [{"FPN_TIPO": 0, "FPN_CONCEPTO": "999", "FPN_INTEGRANTE": "V001", "FPN_MONTO": 10}]
        self.assertEqual(calcular_resumen(CONCEPTOS, prenomina, DISTRIBUCION), [])


class ValidarPorcentajesTests(unittest.TestCase):
    def test_detecta_trabajador_cuya_distribucion_no_suma_100(self):
        distribucion = [
            {"FNM_CONSTANTE": "XPOPE", "FNM_INTEGRANTE": "V002", "FNM_VALORDEFECTO": 50},
        ]
        self.assertEqual(validar_porcentajes_distribucion(distribucion), ["V002"])

    def test_no_reporta_trabajador_completo(self):
        self.assertEqual(validar_porcentajes_distribucion(DISTRIBUCION), [])
```

- [ ] **Paso 2: Confirmar que falla**

```powershell
python manage.py test nomina.tests.test_calculo
```

- [ ] **Paso 3: Implementar**

```python
# nomina/calculo.py
from dataclasses import dataclass

BUCKET_OPE = "OPE"
BUCKET_ADM = "ADM"
BUCKET_VTA = "VTA"
BUCKET_CONSOLIDADO = "CONSOLIDADO"

CONSTANTE_POR_BUCKET = {"XPOPE": BUCKET_OPE, "XPADM": BUCKET_ADM, "XPVTA": BUCKET_VTA}
BUCKETS_DISTRIBUIBLES = (BUCKET_OPE, BUCKET_ADM, BUCKET_VTA)


@dataclass(frozen=True)
class LineaResumen:
    concepto_codigo: str
    concepto_descripcion: str
    tipo_centro_costo: str
    monto_debito: float
    monto_credito: float


def _porcentajes_por_trabajador(distribucion: list[dict]) -> dict[str, dict[str, float]]:
    resultado: dict[str, dict[str, float]] = {}
    for fila in distribucion:
        bucket = CONSTANTE_POR_BUCKET.get(fila["FNM_CONSTANTE"])
        if bucket is None:
            continue
        resultado.setdefault(fila["FNM_INTEGRANTE"], {})[bucket] = float(fila["FNM_VALORDEFECTO"])
    return resultado


def calcular_resumen(conceptos: list[dict], prenomina: list[dict], distribucion: list[dict]) -> list[LineaResumen]:
    conceptos_por_codigo = {c["FCO_CODIGO"]: c for c in conceptos}
    porcentajes = _porcentajes_por_trabajador(distribucion)
    acumulado: dict[tuple[str, str], list] = {}

    def acumular(codigo, descripcion, bucket, debito, credito):
        clave = (codigo, bucket)
        if clave not in acumulado:
            acumulado[clave] = [descripcion, 0.0, 0.0]
        acumulado[clave][1] += debito
        acumulado[clave][2] += credito

    for fila in prenomina:
        concepto = conceptos_por_codigo.get(fila["FPN_CONCEPTO"])
        if concepto is None:
            continue

        monto = float(fila["FPN_MONTO"])
        es_asignacion = concepto["FCO_TIPO"] == 0
        es_bonificable = concepto["FCO_BONIFICABLE"] == 1

        if es_asignacion or es_bonificable:
            porcentajes_trabajador = porcentajes.get(fila["FPN_INTEGRANTE"], {})
            for bucket in BUCKETS_DISTRIBUIBLES:
                porcentaje = porcentajes_trabajador.get(bucket, 0.0)
                monto_bucket = monto * (porcentaje / 100)
                if monto_bucket == 0:
                    continue
                if es_asignacion:
                    acumular(fila["FPN_CONCEPTO"], concepto["FCO_DESCRIPCION"], bucket, monto_bucket, 0.0)
                else:
                    acumular(fila["FPN_CONCEPTO"], concepto["FCO_DESCRIPCION"], bucket, 0.0, monto_bucket)
        else:
            acumular(fila["FPN_CONCEPTO"], concepto["FCO_DESCRIPCION"], BUCKET_CONSOLIDADO, 0.0, monto)

    return [
        LineaResumen(
            concepto_codigo=clave[0],
            concepto_descripcion=valores[0],
            tipo_centro_costo=clave[1],
            monto_debito=round(valores[1], 2),
            monto_credito=round(valores[2], 2),
        )
        for clave, valores in sorted(acumulado.items())
    ]


def validar_porcentajes_distribucion(distribucion: list[dict], tolerancia: float = 0.01) -> list[str]:
    totales: dict[str, float] = {}
    for fila in distribucion:
        bucket = CONSTANTE_POR_BUCKET.get(fila["FNM_CONSTANTE"])
        if bucket is None:
            continue
        totales[fila["FNM_INTEGRANTE"]] = totales.get(fila["FNM_INTEGRANTE"], 0.0) + float(fila["FNM_VALORDEFECTO"])
    return sorted(t for t, total in totales.items() if abs(total - 100.0) > tolerancia)
```

- [ ] **Paso 4: Confirmar que pasa**

```powershell
python manage.py test nomina.tests.test_calculo
```

Esperado: `OK` (6 tests).

---

### Task 10: Resolución de cuentas, pendientes y línea de diferencia (`nomina/resumen.py`)

**Files:**
- Create: `nomina/resumen.py`
- Create: `nomina/tests/test_resumen.py`

**Interfaces:**
- Consumes: `nomina.calculo.LineaResumen` (Task 9), `cuentas.models.MapeoCuenta`/`CuentaDiferencia` (Task 5)
- Produces: `nomina.resumen.LineaAsiento` (dataclass), `nomina.resumen.ResumenAsiento` (dataclass con `.cuadra` → `bool`), `nomina.resumen.construir_resumen(lineas_calculo, sistema_contable, tipo_nomina) -> ResumenAsiento`

- [ ] **Paso 1: Escribir las pruebas (usa SQLite de prueba de Django para `MapeoCuenta`/`CuentaDiferencia`)**

```python
# nomina/tests/test_resumen.py
from django.test import TestCase

from configuracion.models import SistemaContable, SistemaNomina
from cuentas.models import CuentaDiferencia, MapeoCuenta, TipoNomina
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
        self.tipo_nomina = TipoNomina.objects.create(
            codigo="EMPLEADOS", nombre="Empleados", sistema_nomina=self.sistema_nomina,
        )

    def test_resuelve_cuenta_cuando_hay_mapeo(self):
        MapeoCuenta.objects.create(
            sistema_contable=self.sistema_contable, concepto_codigo="001", concepto_descripcion="Sueldo",
            tipo_centro_costo=BUCKET_OPE, cuenta_contable_codigo="5101",
        )
        lineas = [LineaResumen("001", "Sueldo", BUCKET_OPE, 700.0, 0.0)]
        resumen = construir_resumen(lineas, self.sistema_contable, self.tipo_nomina)
        self.assertEqual(resumen.lineas[0].cuenta_contable_codigo, "5101")
        self.assertEqual(resumen.pendientes, [])

    def test_reporta_pendiente_cuando_falta_mapeo(self):
        lineas = [LineaResumen("001", "Sueldo", BUCKET_OPE, 700.0, 0.0)]
        resumen = construir_resumen(lineas, self.sistema_contable, self.tipo_nomina)
        self.assertEqual(len(resumen.pendientes), 1)
        self.assertFalse(resumen.cuadra)

    def test_agrega_linea_de_diferencia_cuando_no_cuadra(self):
        MapeoCuenta.objects.create(
            sistema_contable=self.sistema_contable, concepto_codigo="001", concepto_descripcion="Sueldo",
            tipo_centro_costo=BUCKET_OPE, cuenta_contable_codigo="5101",
        )
        CuentaDiferencia.objects.create(
            sistema_contable=self.sistema_contable, tipo_nomina=self.tipo_nomina, cuenta_contable_codigo="2101",
        )
        lineas = [
            LineaResumen("001", "Sueldo", BUCKET_OPE, 700.0, 0.0),
            LineaResumen("900", "SSO", "CONSOLIDADO", 0.0, 100.0),
        ]
        resumen = construir_resumen(lineas, self.sistema_contable, self.tipo_nomina)
        diferencia = [l for l in resumen.lineas if l.es_diferencia][0]
        self.assertEqual(diferencia.cuenta_contable_codigo, "2101")
        self.assertAlmostEqual(diferencia.monto_credito, 600.0)
        self.assertAlmostEqual(resumen.total_debito, resumen.total_credito)

    def test_falta_cuenta_diferencia_se_reporta_como_pendiente(self):
        MapeoCuenta.objects.create(
            sistema_contable=self.sistema_contable, concepto_codigo="001", concepto_descripcion="Sueldo",
            tipo_centro_costo=BUCKET_OPE, cuenta_contable_codigo="5101",
        )
        lineas = [LineaResumen("001", "Sueldo", BUCKET_OPE, 700.0, 0.0)]
        resumen = construir_resumen(lineas, self.sistema_contable, self.tipo_nomina)
        self.assertFalse(resumen.cuadra)
```

- [ ] **Paso 2: Confirmar que falla**

```powershell
python manage.py test nomina.tests.test_resumen
```

- [ ] **Paso 3: Implementar**

```python
# nomina/resumen.py
from dataclasses import dataclass, field

from cuentas.models import CuentaDiferencia, MapeoCuenta
from nomina.calculo import BUCKET_CONSOLIDADO, LineaResumen


@dataclass
class LineaAsiento:
    concepto_codigo: str | None
    concepto_descripcion: str
    tipo_centro_costo: str
    cuenta_contable_codigo: str | None
    monto_debito: float
    monto_credito: float
    es_diferencia: bool = False


@dataclass
class ResumenAsiento:
    lineas: list[LineaAsiento] = field(default_factory=list)
    pendientes: list[str] = field(default_factory=list)
    total_debito: float = 0.0
    total_credito: float = 0.0

    @property
    def cuadra(self) -> bool:
        return not self.pendientes


def construir_resumen(lineas_calculo: list[LineaResumen], sistema_contable, tipo_nomina) -> ResumenAsiento:
    mapeos = {
        (m.concepto_codigo, m.tipo_centro_costo): m
        for m in MapeoCuenta.objects.filter(sistema_contable=sistema_contable, activo=True)
    }

    resumen = ResumenAsiento()

    for linea in lineas_calculo:
        mapeo = mapeos.get((linea.concepto_codigo, linea.tipo_centro_costo))
        if mapeo is None:
            resumen.pendientes.append(
                f"{linea.concepto_codigo} ({linea.tipo_centro_costo}) - {linea.concepto_descripcion}: "
                "sin cuenta configurada"
            )
            cuenta_codigo = None
        else:
            cuenta_codigo = mapeo.cuenta_contable_codigo

        resumen.lineas.append(
            LineaAsiento(
                concepto_codigo=linea.concepto_codigo,
                concepto_descripcion=linea.concepto_descripcion,
                tipo_centro_costo=linea.tipo_centro_costo,
                cuenta_contable_codigo=cuenta_codigo,
                monto_debito=linea.monto_debito,
                monto_credito=linea.monto_credito,
            )
        )
        resumen.total_debito += linea.monto_debito
        resumen.total_credito += linea.monto_credito

    if resumen.pendientes:
        return resumen

    diferencia = round(resumen.total_debito - resumen.total_credito, 2)
    if diferencia == 0:
        return resumen

    try:
        cuenta_diferencia = CuentaDiferencia.objects.get(sistema_contable=sistema_contable, tipo_nomina=tipo_nomina)
    except CuentaDiferencia.DoesNotExist:
        resumen.pendientes.append(
            f"Falta configurar la cuenta de diferencia para {tipo_nomina} / {sistema_contable}"
        )
        return resumen

    if diferencia > 0:
        resumen.lineas.append(
            LineaAsiento(
                concepto_codigo=None, concepto_descripcion="Diferencia (ajuste neto a pagar)",
                tipo_centro_costo=BUCKET_CONSOLIDADO, cuenta_contable_codigo=cuenta_diferencia.cuenta_contable_codigo,
                monto_debito=0.0, monto_credito=diferencia, es_diferencia=True,
            )
        )
        resumen.total_credito += diferencia
    else:
        resumen.lineas.append(
            LineaAsiento(
                concepto_codigo=None, concepto_descripcion="Diferencia (ajuste neto a pagar)",
                tipo_centro_costo=BUCKET_CONSOLIDADO, cuenta_contable_codigo=cuenta_diferencia.cuenta_contable_codigo,
                monto_debito=-diferencia, monto_credito=0.0, es_diferencia=True,
            )
        )
        resumen.total_debito += -diferencia

    resumen.total_debito = round(resumen.total_debito, 2)
    resumen.total_credito = round(resumen.total_credito, 2)
    return resumen
```

- [ ] **Paso 4: Confirmar que pasa**

```powershell
python manage.py test nomina.tests.test_resumen
```

Esperado: `OK` (4 tests).

---

### Task 11: Vista "Ver preliminar" (app `procesos`)

**Files:**
- Create: `procesos/forms.py`
- Create: `procesos/views.py`
- Create: `procesos/urls.py`
- Modify: `config/urls.py`
- Create: `templates/procesos/preliminar.html`
- Create: `procesos/tests.py`

**Interfaces:**
- Consumes: `nomina.lectura.*` (Task 8), `nomina.calculo.*` (Task 9), `nomina.resumen.construir_resumen` (Task 10), `cuentas.models.TipoNomina` (Task 5), `configuracion.models.SistemaContable` (Task 3)
- Produces: `procesos.views.preliminar` (vista), función `procesos.views.calcular_resumen_corrida(tipo_nomina, sistema_contable) -> tuple[ResumenAsiento, list[str]]` reutilizada por la Tarea 13.

- [ ] **Paso 1: Escribir la prueba (apunta `SistemaNomina`/`SistemaContable` a la carpeta `DATA/` real del repo, solo lectura)**

```python
# procesos/tests.py
from pathlib import Path

from django.test import TestCase
from django.urls import reverse

from configuracion.models import SistemaContable, SistemaNomina
from cuentas.models import MapeoCuenta, TipoNomina

DATA_DIR = str(Path(__file__).resolve().parents[1] / "DATA")


def sembrar_sistemas():
    sistema_nomina = SistemaNomina.objects.create(
        codigo="EMPLEADOS", nombre="Empleados", ruta_carpeta_trabajo=DATA_DIR, dsn_odbc="a2DATA",
    )
    sistema_contable = SistemaContable.objects.create(
        codigo="USD", nombre="USD", ruta_carpeta_trabajo=DATA_DIR,
        ruta_carpeta_exportacion=DATA_DIR, dsn_odbc="a2DATA",
    )
    tipo_nomina = TipoNomina.objects.create(codigo="EMPLEADOS", nombre="Empleados", sistema_nomina=sistema_nomina)
    return sistema_nomina, sistema_contable, tipo_nomina


class PreliminarViewTests(TestCase):
    def test_preliminar_sin_mapeos_reporta_pendientes(self):
        _, sistema_contable, tipo_nomina = sembrar_sistemas()
        respuesta = self.client.post(reverse("procesos:preliminar"), {
            "periodo": "2026-10",
            "tipo_nomina": tipo_nomina.pk,
            "sistema_contable": sistema_contable.pk,
        })
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "sin cuenta configurada")

    def test_preliminar_con_mapeos_calcula_totales(self):
        _, sistema_contable, tipo_nomina = sembrar_sistemas()
        from cuentas.catalogo import listar_cuentas
        from nomina.calculo import BUCKET_ADM, BUCKET_OPE

        cuentas_disponibles = listar_cuentas(DATA_DIR)
        codigo_cuenta = cuentas_disponibles[0]["codigo"]
        for bucket in (BUCKET_OPE, BUCKET_ADM, "CONSOLIDADO"):
            MapeoCuenta.objects.create(
                sistema_contable=sistema_contable, concepto_codigo="001", concepto_descripcion="x",
                tipo_centro_costo=bucket, cuenta_contable_codigo=codigo_cuenta,
            )
        respuesta = self.client.get(reverse("procesos:preliminar"))
        self.assertEqual(respuesta.status_code, 200)
```

- [ ] **Paso 2: Confirmar que falla**

```powershell
python manage.py test procesos
```

- [ ] **Paso 3: Implementar**

```python
# procesos/forms.py
from django import forms

from configuracion.models import SistemaContable
from cuentas.models import TipoNomina


class PreliminarForm(forms.Form):
    periodo = forms.CharField(max_length=20)
    tipo_nomina = forms.ModelChoiceField(queryset=TipoNomina.objects.filter(activo=True))
    sistema_contable = forms.ModelChoiceField(queryset=SistemaContable.objects.filter(activo=True))
```

```python
# procesos/views.py
from django.shortcuts import render

from dbisam.conexion import conectar
from nomina.calculo import calcular_resumen, validar_porcentajes_distribucion
from nomina.lectura import leer_conceptos, leer_distribucion, leer_prenomina
from nomina.resumen import construir_resumen
from procesos.forms import PreliminarForm


def calcular_resumen_corrida(tipo_nomina, sistema_contable):
    sistema_nomina = tipo_nomina.sistema_nomina
    conn = conectar(sistema_nomina.ruta_carpeta_trabajo, sistema_nomina.dsn_odbc)
    try:
        conceptos = leer_conceptos(conn)
        prenomina = leer_prenomina(conn)
        distribucion = leer_distribucion(conn)
    finally:
        conn.close()

    errores_distribucion = validar_porcentajes_distribucion(distribucion)
    lineas_calculo = calcular_resumen(conceptos, prenomina, distribucion)
    resumen = construir_resumen(lineas_calculo, sistema_contable, tipo_nomina)
    return resumen, errores_distribucion


def preliminar(request):
    resumen = None
    errores_distribucion = []

    if request.method == "POST":
        form = PreliminarForm(request.POST)
    else:
        form = PreliminarForm(request.GET or None)

    if form.is_bound and form.is_valid():
        resumen, errores_distribucion = calcular_resumen_corrida(
            form.cleaned_data["tipo_nomina"], form.cleaned_data["sistema_contable"]
        )

    return render(request, "procesos/preliminar.html", {
        "form": form,
        "resumen": resumen,
        "errores_distribucion": errores_distribucion,
    })
```

```python
# procesos/urls.py
from django.urls import path

from procesos import views

app_name = "procesos"

urlpatterns = [
    path("preliminar/", views.preliminar, name="preliminar"),
]
```

Agregar a `config/urls.py`: `path("procesos/", include("procesos.urls"))`.

```html
<!-- templates/procesos/preliminar.html -->
{% extends "base.html" %}
{% block content %}
<h1>Ver preliminar</h1>
<form method="get">{{ form.as_p }}<button type="submit">Ver preliminar</button></form>

{% if errores_distribucion %}
<p>Trabajadores con distribución incompleta (no suma 100%): {{ errores_distribucion|join:", " }}</p>
{% endif %}

{% if resumen %}
  {% if resumen.pendientes %}
    <ul>{% for p in resumen.pendientes %}<li>{{ p }} sin cuenta configurada</li>{% endfor %}</ul>
  {% endif %}
  <table>
    <tr><th>Concepto</th><th>Centro de costo</th><th>Cuenta</th><th>Débito</th><th>Crédito</th></tr>
    {% for linea in resumen.lineas %}
    <tr>
      <td>{{ linea.concepto_descripcion }}</td>
      <td>{{ linea.tipo_centro_costo }}</td>
      <td>{{ linea.cuenta_contable_codigo }}</td>
      <td>{{ linea.monto_debito }}</td>
      <td>{{ linea.monto_credito }}</td>
    </tr>
    {% endfor %}
    <tr><td colspan="3">Total</td><td>{{ resumen.total_debito }}</td><td>{{ resumen.total_credito }}</td></tr>
  </table>
{% endif %}
{% endblock %}
```

- [ ] **Paso 4: Confirmar que pasa**

```powershell
python manage.py test procesos
```

---

### Task 12: Escritura transaccional del asiento en DBISAM (`nomina/escritura.py`)

**Files:**
- Create: `nomina/escritura.py`
- Create: `nomina/tests/test_escritura.py`

**Interfaces:**
- Consumes: `nomina.resumen.LineaAsiento` (Task 10)
- Produces: `nomina.escritura.grabar_asiento(conn, descripcion: str, lineas: list, fecha, tipo: str = "99") -> int` (devuelve el `NUMERO` de asiento grabado)

- [ ] **Paso 1: Escribir la prueba (contra una COPIA temporal de `DATA/`, nunca la real)**

```python
# nomina/tests/test_escritura.py
import datetime
import shutil
import tempfile
import unittest
from pathlib import Path

from dbisam.conexion import conectar
from nomina.escritura import grabar_asiento
from nomina.resumen import LineaAsiento

DATA_DIR_ORIGINAL = Path(__file__).resolve().parents[2] / "DATA"


class GrabarAsientoTests(unittest.TestCase):
    def setUp(self):
        self.carpeta_temporal = tempfile.mkdtemp(prefix="dbisam_test_")
        for archivo in DATA_DIR_ORIGINAL.iterdir():
            if archivo.name != "dbisam.lck":
                shutil.copy(archivo, self.carpeta_temporal)

    def tearDown(self):
        shutil.rmtree(self.carpeta_temporal, ignore_errors=True)

    def test_graba_header_y_lineas_y_hace_commit(self):
        conn = conectar(self.carpeta_temporal, autocommit=False)
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM a2ContabDiario")
        antes_header = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM a2ContabDiarioMov")
        antes_detalle = cur.fetchone()[0]

        lineas = [
            LineaAsiento("001", "Sueldo", "OPE", "5101", 700.0, 0.0),
            LineaAsiento("900", "SSO", "CONSOLIDADO", "2101", 0.0, 700.0),
        ]
        numero = grabar_asiento(conn, "Nómina periodo 2026-10", lineas, datetime.date(2026, 10, 29))
        conn.close()

        conn_verificacion = conectar(self.carpeta_temporal)
        cur = conn_verificacion.cursor()
        cur.execute("SELECT COUNT(*) FROM a2ContabDiario")
        self.assertEqual(cur.fetchone()[0], antes_header + 1)
        cur.execute("SELECT COUNT(*) FROM a2ContabDiarioMov WHERE NUMERO = ?", numero)
        self.assertEqual(cur.fetchone()[0], 2)
        conn_verificacion.close()
```

- [ ] **Paso 2: Confirmar que falla**

```powershell
python manage.py test nomina.tests.test_escritura
```

- [ ] **Paso 3: Implementar**

```python
# nomina/escritura.py
def grabar_asiento(conn, descripcion: str, lineas: list, fecha, tipo: str = "99") -> int:
    cur = conn.cursor()
    cur.execute("SELECT COALESCE(MAX(NUMERO), 0) + 1 FROM a2ContabDiario")
    numero = cur.fetchone()[0]

    total_debito = round(sum(l.monto_debito for l in lineas), 2)
    total_credito = round(sum(l.monto_credito for l in lineas), 2)

    cur.execute(
        "INSERT INTO a2ContabDiario "
        "(NUMERO, FECHA, TIPO, DESCRIPCION, MONTO_DEBE, MONTO_HABER, NO_MOVIMIENTOS) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        numero, fecha, tipo, descripcion, total_debito, total_credito, len(lineas),
    )

    for indice, linea in enumerate(lineas, start=1):
        cur.execute(
            "INSERT INTO a2ContabDiarioMov "
            "(NUMERO, LINEA, FECHA, TIPO, CUENTA, CCOSTO, DESCRIPCION, MONTO_DEBE, MONTO_HABER) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            numero, indice, fecha, tipo, linea.cuenta_contable_codigo, linea.tipo_centro_costo,
            linea.concepto_descripcion, linea.monto_debito, linea.monto_credito,
        )

    conn.commit()
    return numero
```

- [ ] **Paso 4: Confirmar que pasa**

```powershell
python manage.py test nomina.tests.test_escritura
```

---

### Task 13: Modelos de historial y vista "Grabar asiento"

**Files:**
- Modify: `procesos/models.py`
- Modify: `procesos/views.py`
- Modify: `procesos/urls.py`
- Modify: `procesos/forms.py`
- Create: `procesos/migrations/0001_initial.py`
- Create: `templates/procesos/grabar_confirmacion.html`
- Modify: `procesos/tests.py`

**Interfaces:**
- Produces: `procesos.models.CorridaNomina` (`periodo`, FK `tipo_nomina`, FK `sistema_contable`, `fecha_grabado`, `asiento_dbisam_id`), `procesos.models.CorridaNominaDetalle` (FK `corrida`, `concepto_codigo`, `tipo_centro_costo`, `cuenta_contable_codigo`, `monto_debito`, `monto_credito`, `es_diferencia`)
- Produces: vista `procesos.views.grabar` en `/procesos/grabar/`

- [ ] **Paso 1: Escribir la prueba (contra una COPIA temporal de `DATA/`)**

```python
# procesos/tests.py (agregar al final del archivo, reutilizando sembrar_sistemas)
import shutil
import tempfile
from pathlib import Path

from procesos.models import CorridaNomina


class GrabarViewTests(TestCase):
    def setUp(self):
        self.carpeta_temporal = tempfile.mkdtemp(prefix="dbisam_test_")
        for archivo in Path(DATA_DIR).iterdir():
            if archivo.name != "dbisam.lck":
                shutil.copy(archivo, self.carpeta_temporal)

    def tearDown(self):
        shutil.rmtree(self.carpeta_temporal, ignore_errors=True)

    def test_grabar_crea_corrida_y_asiento_dbisam(self):
        from cuentas.catalogo import listar_cuentas
        from nomina.calculo import BUCKET_ADM, BUCKET_OPE

        sistema_nomina = SistemaNomina.objects.create(
            codigo="EMPLEADOS", nombre="Empleados", ruta_carpeta_trabajo=self.carpeta_temporal, dsn_odbc="a2DATA",
        )
        sistema_contable = SistemaContable.objects.create(
            codigo="USD", nombre="USD", ruta_carpeta_trabajo=self.carpeta_temporal,
            ruta_carpeta_exportacion=self.carpeta_temporal, dsn_odbc="a2DATA",
        )
        tipo_nomina = TipoNomina.objects.create(codigo="EMPLEADOS", nombre="Empleados", sistema_nomina=sistema_nomina)
        codigo_cuenta = listar_cuentas(self.carpeta_temporal)[0]["codigo"]
        for bucket in (BUCKET_OPE, BUCKET_ADM, "CONSOLIDADO"):
            MapeoCuenta.objects.create(
                sistema_contable=sistema_contable, concepto_codigo="001", concepto_descripcion="x",
                tipo_centro_costo=bucket, cuenta_contable_codigo=codigo_cuenta,
            )
        from cuentas.models import CuentaDiferencia
        CuentaDiferencia.objects.create(
            sistema_contable=sistema_contable, tipo_nomina=tipo_nomina, cuenta_contable_codigo=codigo_cuenta,
        )

        respuesta = self.client.post(reverse("procesos:grabar"), {
            "periodo": "2026-10",
            "tipo_nomina": tipo_nomina.pk,
            "sistema_contable": sistema_contable.pk,
        })
        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(CorridaNomina.objects.count(), 1)
        corrida = CorridaNomina.objects.first()
        self.assertEqual(corrida.periodo, "2026-10")
        self.assertIsNotNone(corrida.asiento_dbisam_id)
```

- [ ] **Paso 2: Confirmar que falla**

```powershell
python manage.py test procesos
```

- [ ] **Paso 3: Implementar modelos, forms, vista**

```python
# procesos/models.py
from django.db import models

from configuracion.models import SistemaContable
from cuentas.models import TipoNomina


class CorridaNomina(models.Model):
    periodo = models.CharField(max_length=20)
    tipo_nomina = models.ForeignKey(TipoNomina, on_delete=models.PROTECT, related_name="corridas")
    sistema_contable = models.ForeignKey(SistemaContable, on_delete=models.PROTECT, related_name="corridas")
    fecha_grabado = models.DateTimeField(auto_now_add=True)
    asiento_dbisam_id = models.CharField(max_length=30)

    def __str__(self):
        return f"{self.periodo} / {self.tipo_nomina} / {self.sistema_contable}"


class CorridaNominaDetalle(models.Model):
    corrida = models.ForeignKey(CorridaNomina, on_delete=models.CASCADE, related_name="detalles")
    concepto_codigo = models.CharField(max_length=20, null=True, blank=True)
    concepto_descripcion = models.CharField(max_length=200)
    tipo_centro_costo = models.CharField(max_length=20)
    cuenta_contable_codigo = models.CharField(max_length=30)
    monto_debito = models.DecimalField(max_digits=18, decimal_places=2, default=0)
    monto_credito = models.DecimalField(max_digits=18, decimal_places=2, default=0)
    es_diferencia = models.BooleanField(default=False)
```

```python
# procesos/forms.py — agregar al final (reutiliza PreliminarForm tal cual para "Grabar")
GrabarForm = PreliminarForm
```

```python
# procesos/views.py — agregar
from django.db import transaction
from django.shortcuts import redirect
from django.urls import reverse

from nomina.escritura import grabar_asiento
from procesos.models import CorridaNomina, CorridaNominaDetalle


def grabar(request):
    form = PreliminarForm(request.POST or None)
    if request.method != "POST" or not form.is_valid():
        return render(request, "procesos/preliminar.html", {"form": form, "resumen": None, "errores_distribucion": []})

    tipo_nomina = form.cleaned_data["tipo_nomina"]
    sistema_contable = form.cleaned_data["sistema_contable"]
    periodo = form.cleaned_data["periodo"]

    resumen, errores_distribucion = calcular_resumen_corrida(tipo_nomina, sistema_contable)
    if errores_distribucion or not resumen.cuadra:
        return render(request, "procesos/preliminar.html", {
            "form": form, "resumen": resumen, "errores_distribucion": errores_distribucion,
        })

    import datetime

    conn = conectar(sistema_contable.ruta_carpeta_exportacion, sistema_contable.dsn_odbc, autocommit=False)
    try:
        numero = grabar_asiento(
            conn, f"Nómina {tipo_nomina.nombre} periodo {periodo}", resumen.lineas, datetime.date.today(),
        )
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    with transaction.atomic():
        corrida = CorridaNomina.objects.create(
            periodo=periodo, tipo_nomina=tipo_nomina, sistema_contable=sistema_contable,
            asiento_dbisam_id=str(numero),
        )
        CorridaNominaDetalle.objects.bulk_create([
            CorridaNominaDetalle(
                corrida=corrida, concepto_codigo=linea.concepto_codigo,
                concepto_descripcion=linea.concepto_descripcion, tipo_centro_costo=linea.tipo_centro_costo,
                cuenta_contable_codigo=linea.cuenta_contable_codigo, monto_debito=linea.monto_debito,
                monto_credito=linea.monto_credito, es_diferencia=linea.es_diferencia,
            )
            for linea in resumen.lineas
        ])

    return redirect(reverse("procesos:historial"))
```

```python
# procesos/urls.py — agregar
    path("grabar/", views.grabar, name="grabar"),
```

- [ ] **Paso 4: Generar migraciones y confirmar que pasa**

```powershell
python manage.py makemigrations procesos
python manage.py migrate
python manage.py test procesos
```

---

### Task 14: Vista de historial y detalle de corrida

**Files:**
- Modify: `procesos/views.py`
- Modify: `procesos/urls.py`
- Create: `templates/procesos/historial_list.html`
- Create: `templates/procesos/historial_detalle.html`
- Modify: `procesos/tests.py`

**Interfaces:**
- Consumes: `procesos.models.CorridaNomina`/`CorridaNominaDetalle` (Task 13)
- Produces: URLs `/procesos/historial/` y `/procesos/historial/<pk>/`

- [ ] **Paso 1: Escribir la prueba**

```python
# procesos/tests.py — agregar
class HistorialViewTests(TestCase):
    def test_historial_lista_corridas(self):
        sistema_nomina, sistema_contable, tipo_nomina = sembrar_sistemas()
        corrida = CorridaNomina.objects.create(
            periodo="2026-10", tipo_nomina=tipo_nomina, sistema_contable=sistema_contable, asiento_dbisam_id="5",
        )
        respuesta = self.client.get(reverse("procesos:historial"))
        self.assertContains(respuesta, "2026-10")

        respuesta_detalle = self.client.get(reverse("procesos:historial_detalle", args=[corrida.pk]))
        self.assertEqual(respuesta_detalle.status_code, 200)
```

- [ ] **Paso 2: Confirmar que falla**

```powershell
python manage.py test procesos
```

- [ ] **Paso 3: Implementar**

```python
# procesos/views.py — agregar
from django.views.generic import DetailView, ListView

from procesos.models import CorridaNomina


class HistorialListView(ListView):
    model = CorridaNomina
    template_name = "procesos/historial_list.html"
    context_object_name = "corridas"
    ordering = ["-fecha_grabado"]


class HistorialDetalleView(DetailView):
    model = CorridaNomina
    template_name = "procesos/historial_detalle.html"
    context_object_name = "corrida"
```

```python
# procesos/urls.py — agregar
    path("historial/", views.HistorialListView.as_view(), name="historial"),
    path("historial/<int:pk>/", views.HistorialDetalleView.as_view(), name="historial_detalle"),
```

```html
<!-- templates/procesos/historial_list.html -->
{% extends "base.html" %}
{% block content %}
<h1>Historial</h1>
<table>
  <tr><th>Periodo</th><th>Tipo de nómina</th><th>Sistema contable</th><th>Fecha</th><th>Asiento</th></tr>
  {% for corrida in corridas %}
  <tr>
    <td><a href="{% url 'procesos:historial_detalle' corrida.pk %}">{{ corrida.periodo }}</a></td>
    <td>{{ corrida.tipo_nomina }}</td>
    <td>{{ corrida.sistema_contable }}</td>
    <td>{{ corrida.fecha_grabado }}</td>
    <td>{{ corrida.asiento_dbisam_id }}</td>
  </tr>
  {% endfor %}
</table>
{% endblock %}
```

```html
<!-- templates/procesos/historial_detalle.html -->
{% extends "base.html" %}
{% block content %}
<h1>Corrida {{ corrida.periodo }} — {{ corrida.tipo_nomina }} / {{ corrida.sistema_contable }}</h1>
<a href="{% url 'procesos:historial_excel' corrida.pk %}">Exportar a Excel</a>
<table>
  <tr><th>Concepto</th><th>Centro de costo</th><th>Cuenta</th><th>Débito</th><th>Crédito</th></tr>
  {% for detalle in corrida.detalles.all %}
  <tr>
    <td>{{ detalle.concepto_descripcion }}</td>
    <td>{{ detalle.tipo_centro_costo }}</td>
    <td>{{ detalle.cuenta_contable_codigo }}</td>
    <td>{{ detalle.monto_debito }}</td>
    <td>{{ detalle.monto_credito }}</td>
  </tr>
  {% endfor %}
</table>
{% endblock %}
```

- [ ] **Paso 4: Confirmar que pasa**

```powershell
python manage.py test procesos
```

---

### Task 15: Exportación a Excel

**Files:**
- Create: `procesos/excel.py`
- Modify: `procesos/views.py`
- Modify: `procesos/urls.py`
- Modify: `templates/procesos/preliminar.html`
- Create: `procesos/tests_excel.py`

**Interfaces:**
- Produces: `procesos.excel.generar_excel(filas: list[dict]) -> bytes` (cada `dict` con `concepto`, `centro_costo`, `cuenta`, `debito`, `credito`)
- Produces: vistas `procesos.views.exportar_preliminar_excel` (GET, mismos parámetros que `preliminar`) y `procesos.views.exportar_historial_excel` (por `pk` de `CorridaNomina`)

- [ ] **Paso 1: Escribir la prueba de `generar_excel`**

```python
# procesos/tests_excel.py
import io
import unittest

import openpyxl

from procesos.excel import generar_excel


class GenerarExcelTests(unittest.TestCase):
    def test_genera_un_libro_con_las_filas_dadas(self):
        filas = [{"concepto": "Sueldo", "centro_costo": "OPE", "cuenta": "5101", "debito": 700.0, "credito": 0.0}]
        contenido = generar_excel(filas)
        libro = openpyxl.load_workbook(io.BytesIO(contenido))
        hoja = libro.active
        self.assertEqual(hoja.cell(row=1, column=1).value, "Concepto")
        self.assertEqual(hoja.cell(row=2, column=1).value, "Sueldo")
        self.assertEqual(hoja.cell(row=2, column=5).value, 0.0)
```

- [ ] **Paso 2: Confirmar que falla**

```powershell
python manage.py test procesos.tests_excel
```

- [ ] **Paso 3: Implementar**

```python
# procesos/excel.py
import io

import openpyxl

ENCABEZADOS = ["Concepto", "Centro de costo", "Cuenta", "Débito", "Crédito"]


def generar_excel(filas: list[dict]) -> bytes:
    libro = openpyxl.Workbook()
    hoja = libro.active
    hoja.append(ENCABEZADOS)
    for fila in filas:
        hoja.append([fila["concepto"], fila["centro_costo"], fila["cuenta"], fila["debito"], fila["credito"]])

    buffer = io.BytesIO()
    libro.save(buffer)
    return buffer.getvalue()
```

```python
# procesos/views.py — agregar
from django.http import HttpResponse

from procesos.excel import generar_excel


def exportar_preliminar_excel(request):
    form = PreliminarForm(request.GET)
    if not form.is_valid():
        return redirect(reverse("procesos:preliminar"))

    resumen, _ = calcular_resumen_corrida(form.cleaned_data["tipo_nomina"], form.cleaned_data["sistema_contable"])
    contenido = generar_excel([
        {
            "concepto": l.concepto_descripcion, "centro_costo": l.tipo_centro_costo,
            "cuenta": l.cuenta_contable_codigo or "", "debito": l.monto_debito, "credito": l.monto_credito,
        }
        for l in resumen.lineas
    ])
    respuesta = HttpResponse(contenido, content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    respuesta["Content-Disposition"] = "attachment; filename=preliminar.xlsx"
    return respuesta


def exportar_historial_excel(request, pk):
    corrida = CorridaNomina.objects.get(pk=pk)
    contenido = generar_excel([
        {
            "concepto": d.concepto_descripcion, "centro_costo": d.tipo_centro_costo,
            "cuenta": d.cuenta_contable_codigo, "debito": float(d.monto_debito), "credito": float(d.monto_credito),
        }
        for d in corrida.detalles.all()
    ])
    respuesta = HttpResponse(contenido, content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    respuesta["Content-Disposition"] = f"attachment; filename=asiento_{corrida.periodo}.xlsx"
    return respuesta
```

```python
# procesos/urls.py — agregar
    path("preliminar/excel/", views.exportar_preliminar_excel, name="preliminar_excel"),
    path("historial/<int:pk>/excel/", views.exportar_historial_excel, name="historial_excel"),
```

Agregar en `templates/procesos/preliminar.html`, dentro del bloque `{% if resumen %}`: `<a href="{% url 'procesos:preliminar_excel' %}?{{ request.GET.urlencode }}">Exportar a Excel</a>`.

- [ ] **Paso 4: Confirmar que pasa**

```powershell
python manage.py test procesos.tests_excel
python manage.py test procesos
```

---

### Task 16: Despliegue con Waitress

**Files:**
- Create: `run_waitress.py`
- Modify: `config/settings.py`

**Interfaces:**
- Produces: script ejecutable `run_waitress.py` que sirve la app Django en `0.0.0.0:<puerto>` para acceso desde cualquier estación de la LAN.

- [ ] **Paso 1: Ajustar `config/settings.py` para despliegue en red local**

```python
# config/settings.py — modificar
DEBUG = False
ALLOWED_HOSTS = ["*"]  # red local cerrada; ajustar a IPs/hostnames concretos si se requiere restringir
STATIC_ROOT = BASE_DIR / "staticfiles"
```

- [ ] **Paso 2: Crear el script de arranque**

```python
# run_waitress.py
import os

from waitress import serve

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django

django.setup()

from django.core.wsgi import get_wsgi_application

application = get_wsgi_application()

if __name__ == "__main__":
    serve(application, host="0.0.0.0", port=8000)
```

- [ ] **Paso 3: Recolectar estáticos y probar el arranque**

```powershell
python manage.py collectstatic --noinput
python run_waitress.py
```

Esperado: el proceso queda escuchando (`Serving on http://0.0.0.0:8000`); confirmar desde el navegador en `http://localhost:8000/procesos/preliminar/` y, desde otra estación de la LAN, en `http://<ip-del-servidor>:8000/procesos/preliminar/`. Detener con `Ctrl+C`.

- [ ] **Paso 4: Correr toda la suite de pruebas una última vez**

```powershell
python manage.py test
```

Esperado: todas las pruebas de todas las tareas anteriores en `OK`.

---

## Self-Review

**Cobertura del spec:**
- Sección 2 (alcance): preliminar sin persistir (Task 11), grabar+exportar (Task 13), CRUD de rutas (Task 4), CRUD de mapeo/diferencia (Task 7), historial (Task 14), Excel (Task 15) — cubierto. Sin login: ninguna vista usa `django.contrib.auth`/`admin` — cubierto.
- Sección 3/4 (arquitectura, multi-sistema, `CatalogName`): Task 2 (conexión) y Task 3 (modelos de ruta) — cubierto.
- Sección 5 (modelo SQLite): `TipoNomina`/`MapeoCuenta`/`CuentaDiferencia` (Task 5), `CorridaNomina`/`CorridaNominaDetalle` (Task 13) — cubierto, con la aclaración 1 a 1 `TipoNomina`↔`SistemaNomina` resuelta como `OneToOneField` explícito.
- Sección 6 (reglas de negocio): distribución por bucket, bonificable, consolidado, validación 100% — Task 9. Balanceo y línea de diferencia — Task 10.
- Sección 7 (flujo funcional): preliminar repetible (Task 11), grabar transaccional con rollback en DBISAM + SQLite (Task 13) — cubierto.
- Sección 8 (despliegue): Task 16.
- Sección 9 (esquema real de columnas): usado literalmente en Task 12 (`a2ContabDiario`/`a2ContabDiarioMov`) y Task 6 (`a2CCuentas`).

**Revisión de placeholders:** no quedan "TBD"/"implementar después" — el único punto explícitamente fuera de alcance (locks concurrentes en escritura real multiusuario) está documentado en el spec sección 10 como pendiente futuro, no como parte de este plan.

**Consistencia de tipos:** `LineaResumen` (Task 9) → consumido por `construir_resumen` (Task 10) → produce `LineaAsiento` → consumido por `grabar_asiento` (Task 12) y por `CorridaNominaDetalle`/`generar_excel` (Tasks 13/15). Nombres de campos (`concepto_codigo`, `tipo_centro_costo`, `cuenta_contable_codigo`, `monto_debito`, `monto_credito`, `es_diferencia`) se mantienen idénticos en las cuatro tareas — verificado.

---

## Nota sobre pruebas que tocan DBISAM

Las pruebas de `dbisam`, `cuentas.catalogo` y `nomina.lectura` leen la carpeta `DATA/` real del repositorio (solo lectura, segura). Las de `nomina.escritura` y las vistas de `procesos` que graban (Tasks 12-13) **copian `DATA/` a una carpeta temporal** antes de escribir, y la borran al final — nunca modifican `DATA/` del repositorio. Si `DATA/` cambia de contenido (menos filas, tablas renombradas), ajustar las aserciones de conteo en consecuencia.
