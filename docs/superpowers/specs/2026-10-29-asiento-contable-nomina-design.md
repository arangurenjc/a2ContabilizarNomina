# Diseño: Generador/Exportador Web de Asiento Contable de Nómina

- **Fecha:** 2026-10-29
- **Estado:** Aprobado en brainstorming, pendiente de plan de implementación.
- **Nota:** este repositorio aún no es un repositorio git; este documento no está versionado todavía.

## 1. Objetivo

Aplicación web local (LAN) que permite a cualquier usuario de la red generar, previsualizar, grabar y exportar el asiento contable consolidado de una corrida de nómina (sistema a2 / DBISAM), distribuido por centro de costo, hacia la carpeta de exportación del sistema contable de destino que elija el usuario.

## 2. Alcance

**Incluye:**
- Previsualización ("Preliminar") del resumen de nómina consolidado por concepto y centro de costo, sin persistir nada.
- Grabación del asiento (header + detalle) en las tablas DBISAM `A2CONTABDIARIO` / `A2CONTABDIARIOMOV` de la **carpeta de exportación (staging)** del sistema contable seleccionado.
- Administración de las rutas/carpetas de cada sistema de nómina (empleados/gerencia/operarios) y de cada sistema contable (USD/VES).
- Administración del mapeo configurable: concepto + tipo de centro de costo → cuenta contable, por sistema contable.
- Administración de la cuenta de diferencia (puente/ajuste) por tipo de nómina y sistema contable.
- Historial de corridas procesadas (periodo, tipo de nómina, sistema contable, snapshot de montos).
- Exportación a Excel del resumen (preliminar o ya grabado).

**No incluye (por ahora):**
- Autenticación/login (se dejó explícitamente fuera; se puede agregar después).
- Escritura en `A2CCUENTAS` (es catálogo de solo lectura).
- Sincronización automática de "tipo de nómina" desde algún campo de DBISAM — lo selecciona el usuario manualmente junto con el periodo.
- Conversión de moneda / tasas de cambio: cada corrida se dirige a un solo sistema contable (USD o VES); no se generan automáticamente los dos asientos a partir de una misma corrida.
- Importación del staging hacia el sistema contable de producción: la realiza ese sistema por su cuenta; esta app solo deja escrito el archivo DBISAM de exportación.

## 3. Arquitectura general

Dos fuentes de datos con roles distintos y sin mezclar el ORM de Django con DBISAM:

- **DBISAM (vía ODBC, `pyodbc`, SQL parametrizado — sin ORM):** cada "sistema" (de nómina o contable) es en realidad una carpeta DBISAM distinta; la app debe conectarse a la carpeta correcta según lo que el usuario seleccione (ver sección 4).
  - Lectura (carpeta del sistema de nómina elegido — empleados/gerencia/operarios): `A2PRENOMINA`, `A2CONCEPTO`, `A2NOMINADETALLE`.
  - Lectura (carpeta de trabajo del sistema contable elegido — USD/VES): `A2CCUENTAS` (catálogo de cuentas válidas, **solo lectura, nunca se escribe**).
  - Lectura + escritura (carpeta de **exportación/staging**, subcarpeta dentro de la carpeta de trabajo del sistema contable elegido): `A2CONTABDIARIO` / `A2CONTABDIARIOMOV` — esta es un área intermedia; el sistema contable importa desde ahí por su propio mecanismo, nuestra app no escribe en las tablas de producción contable.
- **SQLite (vía Django ORM):** estado propio de la aplicación — rutas de cada sistema, mapeo de cuentas, cuentas de diferencia, e historial/snapshot de corridas procesadas.

No existe backend de Django para DBISAM/ODBC genérico, por lo que toda interacción con tablas `a2*` pasa por una capa de servicios en `pyodbc` (p. ej. `nomina/dbisam.py`), que abre la conexión a la carpeta/DSN correspondiente según el sistema elegido y expone funciones puras (reciben conexión, devuelven filas tipadas) — las vistas nunca construyen SQL directamente.

### Apps Django

- `configuracion` — CRUD de `SistemaNomina` y `SistemaContable` (rutas de carpetas de cada sistema).
- `cuentas` — CRUD de `MapeoCuenta`, `TipoNomina` y `CuentaDiferencia` (modelos SQLite); la selección de cuenta contable se puebla en vivo desde `A2CCUENTAS` de la carpeta del `SistemaContable` elegido.
- `nomina` — capa de servicios/repositorios `pyodbc` contra DBISAM: cálculo del resumen consolidado (equivalente parametrizado de `sql/consolidador_asiento_contable.sql`) sobre la carpeta del `SistemaNomina` elegido, e inserción transaccional del asiento en la carpeta de exportación del `SistemaContable` elegido.
- `procesos` — modelos `CorridaNomina` / `CorridaNominaDetalle`, vistas de "Preliminar", "Grabar asiento", historial y exportación a Excel.
- Proyecto Django estándar (`config`/`core`) para settings, urls raíz, etc.

## 4. Multi-sistema: nómina (x3) y contable (x2)

- **`SistemaNomina`** (3 registros esperados: empleados, gerencia, operarios): `codigo`, `nombre`, `ruta_carpeta_sistema` (carpeta del programa a2 Nómina, informativa), `ruta_carpeta_trabajo` (carpeta DATA con `A2PRENOMINA`/`A2CONCEPTO`/`A2NOMINADETALLE` de ese tipo de nómina), `dsn_odbc` (nombre del DSN o parámetro de conexión a usar contra esa carpeta), `activo`.
- **`SistemaContable`** (2 registros esperados: USD, VES): `codigo`, `nombre`, `ruta_carpeta_sistema` (carpeta del programa contable, informativa), `ruta_carpeta_trabajo` (carpeta DATA de la empresa, de donde se lee `A2CCUENTAS`), `ruta_carpeta_exportacion` (subcarpeta dentro de la carpeta de trabajo, donde se escriben `A2CONTABDIARIO`/`A2CONTABDIARIOMOV` en staging), `dsn_odbc`, `activo`.

Ambos catálogos se administran desde una pantalla de configuración (SQLite + Django ORM, sin necesidad de editar archivos en el servidor), consistente con el resto de la configuración de la app.

**Confirmado (verificado contra el DSN real `a2DATA`, driver "DBISAM 4 ODBC Driver"):** un solo DSN de Windows sirve para las 5 carpetas. Se sobreescribe la carpeta por conexión agregando `CatalogName=<ruta>` al connection string, p. ej. `DSN=a2DATA;CatalogName=<ruta_carpeta_trabajo>;`. No se necesitan 5 DSN separados. El valor de `dsn_odbc` en `SistemaNomina`/`SistemaContable` guarda el nombre del DSN base (`a2DATA`); la carpeta se toma de `ruta_carpeta_trabajo` (o `ruta_carpeta_exportacion` al escribir) y se concatena como `CatalogName` al conectar.

**Confirmado — requisito de entorno:** `pyodbc` 5.3.0 sobre **Python 3.14** tiene un bug de decodificación Unicode que impide ejecutar cualquier consulta real (aunque las llamadas de metadata funcionan) contra este driver. Con **Python 3.12** el problema no aparece. El proyecto debe fijarse a **Python 3.12** (entorno virtual dedicado), no al Python más nuevo que pueda estar instalado por defecto en el servidor.

## 5. Modelo de datos SQLite

- **`TipoNomina`**: catálogo configurable (`codigo`, `nombre`) — ej. EMPLEADOS, GERENCIA, OPERARIOS. (Puede coincidir 1 a 1 con `SistemaNomina`, o ser un catálogo propio si en el futuro un `SistemaNomina` agrupara más de un tipo — por ahora se asume 1 a 1.)
- **`MapeoCuenta`**: FK a `SistemaContable`, `concepto_codigo`, `concepto_descripcion` (caché), `tipo_centro_costo` (choices: OPE / ADM / VTA / CONSOLIDADO — equivalentes a TIPO 1/2/3/10 de la consulta de referencia), `cuenta_contable_codigo` + `cuenta_contable_descripcion` (elegidos desde `A2CCUENTAS` del sistema contable correspondiente), `activo`. Restricción única: un mapeo por (`sistema_contable`, `concepto_codigo`, `tipo_centro_costo`) — el catálogo de cuentas de USD y de VES son independientes.
- **`CuentaDiferencia`**: FK a `SistemaContable` + FK a `TipoNomina`, `cuenta_contable_codigo` + `cuenta_contable_descripcion` (desde `A2CCUENTAS` del sistema contable correspondiente). Es la cuenta puente que recibe el neto entre total débito y total crédito para que el asiento cierre en cero. Restricción única: (`sistema_contable`, `tipo_nomina`).
- **`CorridaNomina`**: `periodo` (texto/código ingresado manualmente), FK a `TipoNomina` (determina la carpeta de nómina leída), FK a `SistemaContable` (determina de dónde se leyó `A2CCUENTAS` y dónde se escribió el asiento), `fecha_grabado` (toda fila existente está, por definición, grabada — el preliminar nunca se persiste), `asiento_dbisam_id` (referencia al header creado en `A2CONTABDIARIO` de la carpeta de exportación).
- **`CorridaNominaDetalle`**: FK a `CorridaNomina`; una fila por `concepto_codigo` + `tipo_centro_costo` con `cuenta_contable_codigo`, `monto_debito`, `monto_credito` (una línea de asignación llena `monto_debito`, una de deducción llena `monto_credito`; la línea de diferencia usa un flag `es_diferencia` en vez de `concepto_codigo`).

Este snapshot es necesario porque `A2PRENOMINA` se sobrescribe en cada corrida nueva y no tiene campo de periodo/fecha — sin el snapshot en SQLite se perdería la trazabilidad histórica.

## 6. Reglas de negocio del cálculo (ver `sql/consolidador_asiento_contable.sql`)

1. Para cada trabajador+concepto en `A2PRENOMINA` (de la carpeta del `SistemaNomina` elegido): asignación (`FCO_TIPO=0`) es positiva, deducción (`FCO_TIPO=1`) es negativa.
2. **Distribución por centro de costo** (OPE/ADM/VTA), usando el porcentaje (`FNM_VALORDEFECTO/100`) de las constantes `XPOPE`/`XPADM`/`XPVTA` en `A2NOMINADETALLE` por trabajador:
   - Las asignaciones **siempre** se distribuyen así.
   - Las deducciones se distribuyen así **solo si `FCO_BONIFICABLE = 1`**.
   - Para un trabajador dado, `XPOPE + XPADM + XPVTA` debe sumar 100% — se valida antes de permitir grabar.
3. **Bucket consolidado:** deducciones con `FCO_BONIFICABLE = 0` (ej. SSO, BANAVIH) se postean como un monto único, sin dividir por centro de costo.
4. El resultado se agrupa por concepto + bucket (OPE/ADM/VTA/consolidado) y cada combinación se resuelve a una cuenta contable vía `MapeoCuenta` del `SistemaContable` elegido. Si falta el mapeo para alguna combinación presente en los datos, el preliminar debe mostrarlo como **pendiente/error** y bloquear la grabación hasta completarse en la administración de cuentas.
5. **Balanceo:** asignaciones distribuidas van al débito; deducciones (distribuidas y consolidadas) van al crédito. La diferencia (`total_débito - total_crédito`) se postea como línea adicional en la `CuentaDiferencia` configurada para (`tipo_nomina`, `sistema_contable`) de la corrida (al crédito si los débitos son mayores, al débito si los créditos son mayores), de forma que el asiento cierre siempre en cero.

## 7. Flujo funcional

1. Usuario entra a "Generar asiento" y selecciona `periodo` (manual) + `tipo_nomina` (determina qué carpeta de nómina de las 3 se lee) + `sistema_contable` (determina de qué carpeta se lee `A2CCUENTAS` y en qué carpeta de exportación se escribe).
2. **Botón "Ver preliminar":** ejecuta el cálculo completo (consulta a la carpeta de nómina elegida + resolución de cuentas contra el mapeo del sistema contable elegido + línea de diferencia) y lo muestra en pantalla. **No persiste nada** (ni SQLite ni DBISAM). Se puede repetir cuantas veces se quiera, por ejemplo tras corregir un mapeo de cuentas faltante.
3. Si hay combinaciones concepto+bucket sin cuenta configurada para ese sistema contable, se señalan claramente y el botón de grabar queda deshabilitado.
4. **Botón "Grabar asiento"** (solo habilitado si el preliminar no tiene pendientes y el asiento cuadra):
   - Transacción DBISAM (`pyodbc`, `autocommit=False`) contra la **carpeta de exportación** del sistema contable elegido: inserta header en `A2CONTABDIARIO` y todas las líneas (incluida la de diferencia) en `A2CONTABDIARIOMOV`; rollback si falla cualquier parte (ej. una cuenta fue eliminada de `A2CCUENTAS` entre el preliminar y el guardado).
   - Transacción Django/SQLite: crea `CorridaNomina` + `CorridaNominaDetalle` con el snapshot, guardando el `asiento_dbisam_id`. Solo se confirma si la escritura en DBISAM fue exitosa (si falla, no se crea nada en SQLite tampoco).
5. **Exportar a Excel:** disponible tanto desde el preliminar como desde el historial de una corrida ya grabada; mismo resumen (concepto, bucket, cuenta, montos).
6. **Historial:** listado de `CorridaNomina` (periodo, tipo de nómina, sistema contable, fecha de grabado, id del asiento en la carpeta de exportación), con acceso al detalle snapshot y re-exportación.

## 8. Despliegue

Django servido con **Waitress** (WSGI puro Python, nativo de Windows — sin IIS/nginx) escuchando en `0.0.0.0:<puerto>`, en el mismo servidor Windows donde ya están configuradas las carpetas/DSN ODBC de los 3 sistemas de nómina y los 2 sistemas contables. Cualquier estación de la red accede vía `http://<ip-del-servidor>:<puerto>`.

## 9. Esquema real de columnas (verificado contra `DATA/`)

- **`a2ContabDiario`** (header): `NUMERO`, `FECHA`, `TIPO`, `ESTATUS`, `DESCRIPCION`, `DETALLADA`, `PROCEDENCIA`, `NUMERO_INTEG`, `MONTO_DEBE`, `MONTO_HABER`, `MANEJA_EFECTIVO`, `CMONEDA`, `FACTOR`, `USER_PREPARADO/REVISADO/APROBADO/CONTROLADO`, `USER_FECHA_CONTROL`, `USER_FECHA_CUENTA`, `USERCODE`, `FLAG`, `BASE_AUTOINCREMENT`, `NO_MOVIMIENTOS`, `CLASIFICACIONDOC`.
- **`a2ContabDiarioMov`** (detalle/líneas): `NUMERO`, `BASE_AUTOINCREMENT`, `FECHA`, `LINEA`, `TIPO`, `ESTATUS`, `ASIENTO`, `CUENTA`, `CAUXILIAR`, `CCOSTO`, `CTA_GASTO`, `CACTIVO`, `DESCRIPCION`, `DETALLADA`, `MONTO_DEBE`, `MONTO_HABER`, `MONTO_BASE*`, `MONTO_EFECTIVO*`, `DOC_TIPO/REF/FECHA`, `CMONEDA`, `FACTOR`, `REVISADO`, `TRANSFERIDO`, `FLAG`, `USERCODE`, `CTA_ORIGEN`, `DOCUMENTO`, `CODIGO_PLANTILLA`, `LINEA_PLANTILLA`. `CUENTA` es el código de cuenta contable y `CCOSTO` el centro de costo — exactamente lo que necesita el mapeo del diseño.
- **`a2CCuentas`** (catálogo de cuentas, solo lectura): incluye `CODIGO`, `DESCRIPCION`, `CCOSTO_FIJO`, `CCOSTO`, `CMONEDA`, `TIPO_NOMINA`, `MANEJA_CCOSTO`, `STATUS`, `VISIBLE`, entre otras ~65 columnas. Nota: ya existen columnas `CMONEDA` y `TIPO_NOMINA` en esta tabla con un propósito propio del sistema a2 — no se usan para nuestra lógica (nuestro mapeo vive en SQLite), pero conviene no confundirlas con los conceptos homónimos de este spec al leer la tabla.
- **`a2Prenomina`**: `FPN_TIPOREG`, `FPN_TIPO`, `FPN_CONCEPTO`, `FPN_FORMATORECIBO`, `FPN_INTEGRANTE`, `FPN_AUTOINCREMENTO`, `FPN_MONTO`, `FPN_STATUS`, `FPN_REFERENCIA`.
- **`a2NominaDetalle`**: `FNM_TIPO`, `FNM_CONSTANTE`, `FNM_INTEGRANTE`, `FNM_VALORDEFECTO`, `FNM_VALORPERIODO`, `FNM_DESCRIPCIONPERIODO`.

## 10. Fuera de alcance / pendientes para el plan de implementación

- Definir el formato exacto de transacciones `pyodbc` contra DBISAM en escritura concurrente (aislamiento, manejo de locks — recordar que existe `DATA/dbisam.lck`); la conexión/lectura básica y `CatalogName` ya quedaron verificados (sección 4).
- Diseño visual de las pantallas (fuera del alcance de este spec de arquitectura).
- No se ha decidido si se inicializa git para este proyecto (el usuario prefirió no hacerlo todavía).
