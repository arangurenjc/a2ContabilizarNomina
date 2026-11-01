# Plantillas Contables — Rediseño de configuración de mapeo

## 1. Objetivo

Eliminar la redundancia entre `TipoNomina` y `SistemaNomina`, y reemplazar la
configuración actual de mapeo de cuentas (`MapeoCuenta` + `CuentaDiferencia`,
repartida en dos pantallas por sistema contable) por un único concepto:
**Plantilla Contable**. Una plantilla agrupa, para una combinación concreta
(sistema contable × sistema de nómina × tabla de prenómina), su cuenta de
diferencia y todos sus mapeos concepto→cuenta por centro de costo, en una
sola pantalla tipo lista.

Además, se agrega soporte para que un mismo sistema de nómina tenga **más de
una tabla "tipo prenómina"** en su carpeta DATA (variantes de la tabla real
que hoy está fija como `a2Prenomina`), eligiendo cuál usa cada plantilla.

## 2. Alcance

Afecta a las tres apps Django existentes (`configuracion`, `cuentas`,
`procesos`) y a la capa DBISAM (`nomina/lectura.py`). No cambia las reglas de
negocio del cálculo del asiento (signo, distribución por centro de costo,
consolidado, balanceo) — esas siguen documentadas en `CLAUDE.md` y no se
tocan. Tampoco cambia nada de exportación a Excel, impresión, ni el
explorador de carpetas ya construido.

## 3. Estado actual (antes del cambio)

- `cuentas.TipoNomina`: `codigo`, `nombre`, `sistema_nomina` (OneToOne a
  `SistemaNomina`), `activo`. No aporta ningún dato que `SistemaNomina` no
  tenga ya — es un envoltorio 1 a 1 sin información propia.
- `cuentas.MapeoCuenta`: clave única `(sistema_contable, tipo_nomina,
  concepto_codigo, tipo_centro_costo)`.
- `cuentas.CuentaDiferencia`: clave única `(sistema_contable, tipo_nomina)`,
  una sola cuenta de diferencia por esa combinación.
- `procesos.CorridaNomina`: FK a `tipo_nomina` y FK aparte a
  `sistema_contable`.
- `nomina/lectura.py::leer_prenomina(conn)` tiene fija la tabla
  `"a2Prenomina"` en el SQL.
- Pantalla "Ver preliminar": pide Periodo + Tipo de nómina + Sistema
  contable por separado.
- Datos reales en la base de configuración hoy: 3 `SistemaNomina` reales (con
  sus carpetas DBISAM reales), 2 `SistemaContable` reales, 3 `TipoNomina`
  (envoltorio 1 a 1 de cada `SistemaNomina`), 0 `MapeoCuenta`, 0
  `CuentaDiferencia` (se habían configurado 21+1 de prueba contra la carpeta
  `DATA/` de ejemplo; se confirmó que no correspondían al catálogo contable
  real y se borraron). Hay 3 `CorridaNomina` de prueba (`DEMO0001`,
  `9900990099`, `990099`), también residuo de pruebas, no corridas reales.

## 4. Modelo de datos nuevo

### 4.1. `cuentas.TipoNomina` — se elimina

Se borra el modelo, su migración, sus vistas (`TipoNominaListView/Create/
Update`), sus URLs (`/cuentas/tipos/...`), sus templates y el ítem "Tipos de
nómina" de la barra lateral. Todo lo que hoy depende de `TipoNomina` pasa a
depender de `SistemaNomina` directamente.

### 4.2. `cuentas.PlantillaContable` — nuevo

```python
class PlantillaContable(models.Model):
    sistema_contable = models.ForeignKey(SistemaContable, on_delete=models.PROTECT, related_name="plantillas_contables")
    sistema_nomina = models.ForeignKey(SistemaNomina, on_delete=models.PROTECT, related_name="plantillas_contables")
    tabla_prenomina = models.CharField(max_length=50)
    codigo = models.CharField(max_length=20)
    descripcion = models.CharField(max_length=200, blank=True)
    cuenta_diferencia_codigo = models.CharField(max_length=30)
    cuenta_diferencia_descripcion = models.CharField(max_length=200, blank=True)
    activo = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["sistema_contable", "codigo"], name="uniq_plantilla_por_sistema_contable_y_codigo"),
        ]
```

- Se permiten **varias plantillas para la misma combinación** sistema
  contable/sistema de nómina — lo que las distingue es su `codigo` (único
  dentro de ese sistema contable, no globalmente).
- `tabla_prenomina` es el nombre real de la tabla DBISAM elegida (ver
  sección 5) — normalmente `"a2Prenomina"`, pero puede ser cualquier otra
  tabla cuyo nombre contenga "PRENOMINA" dentro de la carpeta del sistema de
  nómina elegido.
- La cuenta de diferencia deja de ser un modelo aparte: es
  `cuenta_diferencia_codigo`/`_descripcion` dentro de la propia plantilla.

### 4.3. `cuentas.MapeoCuenta` — pasa a depender de la plantilla

```python
class MapeoCuenta(models.Model):
    plantilla = models.ForeignKey(PlantillaContable, on_delete=models.CASCADE, related_name="mapeos")
    concepto_codigo = models.CharField(max_length=20)
    concepto_descripcion = models.CharField(max_length=200, blank=True)
    tipo_centro_costo = models.CharField(max_length=20, choices=BUCKETS)
    cuenta_contable_codigo = models.CharField(max_length=30)
    cuenta_contable_descripcion = models.CharField(max_length=200, blank=True)
    activo = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["plantilla", "concepto_codigo", "tipo_centro_costo"], name="uniq_mapeo_por_plantilla_concepto_bucket"),
        ]
```

`on_delete=CASCADE` hacia `plantilla` (a diferencia del `PROTECT` que tenía
hacia `sistema_contable`): un mapeo no tiene sentido sin su plantilla, así
que borrar la plantilla borra sus mapeos. `PlantillaContable.sistema_contable`
y `.sistema_nomina` sí quedan en `PROTECT` — no se puede borrar un sistema
contable/de nómina que todavía tenga plantillas.

### 4.4. `cuentas.CuentaDiferencia` — se elimina

Queda completamente reemplazado por los campos `cuenta_diferencia_*` de
`PlantillaContable` (sección 4.2).

### 4.5. `procesos.CorridaNomina` — referencia la plantilla, no nómina+sistema contable por separado

```python
class CorridaNomina(models.Model):
    periodo = models.CharField(max_length=20)
    plantilla = models.ForeignKey("cuentas.PlantillaContable", on_delete=models.PROTECT, related_name="corridas")
    fecha_grabado = models.DateTimeField(auto_now_add=True)
    asiento_dbisam_id = models.CharField(max_length=30)
```

Se quitan los campos `tipo_nomina` y `sistema_contable`: ambos se obtienen
ahora vía `plantilla.sistema_nomina` / `plantilla.sistema_contable`, evitando
que puedan quedar desincronizados.

## 5. Descubrimiento de tablas "tipo prenómina"

Nueva vista (en `configuracion`, junto al explorador de carpetas ya
existente): dado un `sistema_nomina_id`, escanea su `ruta_carpeta_trabajo`
buscando archivos `*.dat` (sin distinguir mayúsculas/minúsculas, igual que
DBISAM) cuyo nombre contenga `"PRENOMINA"`, y devuelve el nombre de tabla
(el nombre de archivo sin la extensión) para que el usuario elija uno al
crear o editar una `PlantillaContable`. Se usa el mismo patrón ya probado
del explorador de carpetas (sin bloquear en unidades sin medio, manejo de
`PermissionError`), pero listando archivos de tabla en vez de subcarpetas.

**Supuesto confirmado por el usuario:** todas las tablas que coincidan con
ese patrón, dentro de la misma carpeta, tienen exactamente las mismas
columnas que `a2Prenomina` (`FPN_TIPO`, `FPN_CONCEPTO`, `FPN_INTEGRANTE`,
`FPN_MONTO`) — son variantes de un mismo proceso de nómina, no esquemas
distintos. Esto permite reusar el mismo SQL de `leer_prenomina`, cambiando
solo el nombre de la tabla en el `FROM`.

**Seguridad:** el nombre de tabla no se puede pasar como parámetro ligado
(`?`) en DBISAM — es un identificador, no un valor. Antes de interpolarlo en
el SQL, `leer_prenomina` valida que el nombre cumpla un patrón estricto de
identificador seguro (letras/números/guion bajo únicamente, sin comillas ni
espacios) y, además, el formulario de `PlantillaContable` solo acepta
nombres que vinieron del escaneo real de la carpeta (no un campo de texto
libre), como segunda capa de defensa.

```python
# nomina/lectura.py
def leer_prenomina(conn, tabla: str) -> list[dict]:
    if not re.fullmatch(r"[A-Za-z0-9_]+", tabla):
        raise ValueError(f"Nombre de tabla de prenómina inválido: {tabla!r}")
    cur = conn.cursor()
    cur.execute(
        f"SELECT FPN_TIPO, FPN_CONCEPTO, FPN_INTEGRANTE, FPN_MONTO "
        f"FROM {tabla} WHERE FPN_TIPO IN (0, 1)"
    )
    return _filas_a_dicts(cur)
```

## 6. Buscador de conceptos de nómina (nuevo)

Al agregar un mapeo dentro de una plantilla, hoy solo existe un buscador de
cuentas contables (`buscador-cuentas.js`, contra `a2CCuentas`). Se agrega un
buscador análogo de **conceptos de nómina** (`buscador-conceptos.js`),
contra `a2Concepto` de la carpeta del `sistema_nomina` de esa plantilla —
mismo patrón: input de búsqueda + lista de resultados + campos ocultos que
el formulario de `MapeoCuenta` ya valida (código/descripción del concepto).
No se restringe por nivel (a diferencia del catálogo de cuentas, que solo
permite nivel 6); cualquier `FCO_CODIGO` de tipo asignación o deducción
(`FCO_TIPO` 0 o 1) es válido.

## 7. Flujo funcional actualizado — "Ver preliminar"

Formulario nuevo: **Periodo + Sistema de Nómina + Plantilla Contable**. El
selector de Plantilla se filtra en el cliente (JavaScript, sin ida y vuelta
al servidor — la cantidad de plantillas es pequeña) para mostrar solo las
que pertenecen al Sistema de Nómina elegido. Ya no se pide "Sistema
contable" por separado: queda implícito en la plantilla elegida.

`calcular_resumen_corrida` pasa a recibir la `plantilla` (no
`tipo_nomina`/`sistema_contable` por separado):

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
    ...
    resumen = construir_resumen(lineas_calculo, plantilla)
    ...
```

`nomina/resumen.py::construir_resumen` pasa a recibir `plantilla` en vez de
`sistema_contable`/`tipo_nomina` por separado, y resuelve mapeos y cuenta de
diferencia directamente desde esa plantilla (`plantilla.mapeos.filter(...)`,
`plantilla.cuenta_diferencia_codigo`) en lugar de consultar
`MapeoCuenta`/`CuentaDiferencia` con dos claves foráneas.

Las reglas de negocio del cálculo (signo, distribución OPE/ADM/VTA,
consolidado, balanceo) **no cambian** — solo cambia de dónde se leen los
mapeos y la cuenta de diferencia.

## 8. Navegación y pantallas

- Se quita el ítem "Tipos de nómina" de la barra lateral.
- En el listado de "Sistemas contables", los enlaces por fila "Mapeo de
  cuentas" y "Cuenta de diferencia" se reemplazan por un único enlace
  "Plantillas contables" → `/cuentas/plantillas/<sistema_contable_id>/`.
- Esa lista muestra las plantillas de ese sistema contable, agrupadas
  visualmente por sistema de nómina (igual que hoy se agrupaba por tipo de
  nómina), cada una con su código/descripción.
- Dentro de una plantilla (`/cuentas/plantillas/<sistema_contable_id>/<pk>/`):
  su cuenta de diferencia (editable) + su lista de mapeos (formato lista
  apilada por concepto, igual que hoy) + botón para agregar un mapeo nuevo
  (con el buscador de conceptos y el buscador de cuentas).

## 9. Migración de datos existentes

- Los 3 `TipoNomina` reales se eliminan sin pérdida de información real (su
  `codigo`/`nombre` no se usa en ningún otro lugar fuera de la propia
  pantalla que desaparece).
- No hay `MapeoCuenta` ni `CuentaDiferencia` reales que migrar (están en 0,
  ver sección 3).
- Las 3 `CorridaNomina` existentes son residuo de pruebas (`DEMO0001`,
  `9900990099`, `990099`), no corridas reales — **se eliminan** como parte de
  esta migración, ya que no hay ninguna `PlantillaContable` real a la que
  puedan apuntar y no representan datos de producción. Si el usuario revisa
  este punto y prefiere conservarlas de otra forma, se ajusta antes de
  implementar.

## 10. Pendientes / fuera de alcance

- No se migra ningún dato real de mapeo (no existe ninguno todavía); el
  usuario configura las plantillas reales desde cero con la nueva pantalla.
- La elección de `tabla_prenomina` es por plantilla, no por sistema de
  nómina — si dos plantillas del mismo sistema de nómina usan tablas
  distintas, cada una lee la suya de forma independiente.
- Sigue sin existir autenticación (fuera de alcance del proyecto completo).
