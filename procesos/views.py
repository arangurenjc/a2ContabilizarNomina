from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_http_methods
from django.views.generic import DetailView, ListView

from cuentas.catalogo import listar_cuentas
from dbisam.conexion import conectar
from nomina.calculo import calcular_resumen, validar_porcentajes_distribucion
from nomina.escritura import grabar_asiento
from nomina.prenominas import (
    PrenominasError, ReemplazoRequerido, carpeta_activas, finalizar_traslado,
    planificar_traslado, revertir, trasladar,
)
from nomina.lectura import leer_conceptos, leer_distribucion, leer_prenomina
from nomina.resumen import construir_resumen
from procesos.excel import generar_excel
from procesos.forms import GrabarForm, PreliminarForm
from procesos.models import CorridaNomina, CorridaNominaDetalle

# Margen al comparar los totales recalculados contra los que el usuario vio en
# el preliminar (los montos se manejan como float y ya vienen redondeados a 2
# decimales, así que cualquier diferencia real es mayor que esto).
TOLERANCIA_TOTALES = 0.01


def calcular_resumen_corrida(plantilla, tabla_prenomina, tasa_aplicada_nomina=None):
    sistema_nomina = plantilla.sistema_nomina
    conn = conectar(sistema_nomina.ruta_carpeta_trabajo, sistema_nomina.dsn_odbc)
    try:
        conceptos = leer_conceptos(conn)
        distribucion = leer_distribucion(conn)
    finally:
        conn.close()

    # Las prenóminas por contabilizar viven en PRENOMINAS\Activas, no en DATA.
    conn = conectar(carpeta_activas(sistema_nomina.ruta_carpeta_prenominas), sistema_nomina.dsn_odbc)
    try:
        prenomina = leer_prenomina(conn, tabla_prenomina)
    finally:
        conn.close()

    errores_distribucion = validar_porcentajes_distribucion(prenomina, distribucion)
    conceptos_provision = set(
        plantilla.mapeos.filter(activo=True).values_list("concepto_codigo", flat=True)
    )
    lineas_calculo = calcular_resumen(
        conceptos, prenomina, distribucion, conceptos_provision,
        tasa_aplicada_nomina=tasa_aplicada_nomina,
    )
    resumen = construir_resumen(lineas_calculo, plantilla)

    if not resumen.pendientes:
        _validar_cuentas_contra_catalogo(resumen, plantilla.sistema_contable)

    return resumen, errores_distribucion


def _validar_cuentas_contra_catalogo(resumen, sistema_contable):
    """
    Revalida los códigos de cuenta del asiento contra el catálogo vivo
    (a2CCuentas) de la carpeta de trabajo del sistema contable.

    Un `MapeoCuenta` (o la `CuentaDiferencia`) puede apuntar a una cuenta que ya
    no existe: fue eliminada o renombrada en el sistema contable después de
    configurar el mapeo. DBISAM no tiene restricción de clave externa acá, así
    que sin esta revisión el asiento se graba con un código de cuenta colgante
    y sin ningún error.
    """
    codigos_validos = {
        cuenta["codigo"] for cuenta in listar_cuentas(sistema_contable.ruta_carpeta_trabajo, sistema_contable.dsn_odbc)
    }
    ya_reportados = set()
    for linea in resumen.lineas:
        codigo = linea.cuenta_contable_codigo
        if codigo in codigos_validos or codigo in ya_reportados:
            continue
        ya_reportados.add(codigo)
        resumen.pendientes.append(f"La cuenta {codigo} ya no existe en el catálogo contable")


def _calcular_desde_formulario(form):
    plantilla = form.cleaned_data["plantilla"]
    return calcular_resumen_corrida(
        plantilla, plantilla.tabla_prenomina, form.cleaned_data.get("tasa_aplicada_nomina"),
    )


def _planificar_desde_formulario(form, *, reemplazar=False):
    plantilla = form.cleaned_data["plantilla"]
    return planificar_traslado(
        plantilla.sistema_nomina.ruta_carpeta_prenominas, plantilla.tabla_prenomina,
        plantilla.codigo, form.cleaned_data["periodo"], reemplazar=reemplazar,
    )


def preliminar(request):
    resumen = None
    errores_distribucion = []
    tabla_a_reemplazar = None
    error_archivo = False

    if request.method == "POST":
        form = PreliminarForm(request.POST)
    else:
        form = PreliminarForm(request.GET or None)

    if form.is_bound and form.is_valid():
        resumen, errores_distribucion = _calcular_desde_formulario(form)
        try:
            _planificar_desde_formulario(form)
        except ReemplazoRequerido as error:
            tabla_a_reemplazar = error.tabla_destino
        except (PrenominasError, OSError) as error:
            form.add_error(None, str(error))
            error_archivo = True

    return render(request, "procesos/preliminar.html", {
        "form": form,
        "resumen": resumen,
        "errores_distribucion": errores_distribucion,
        "tabla_a_reemplazar": tabla_a_reemplazar,
        "error_archivo": error_archivo,
    })


def grabar(request):
    if request.method == "POST" and request.POST.get("accion") == "descartar":
        return redirect("procesos:preliminar")

    form = GrabarForm(request.POST or None)
    if request.method != "POST" or not form.is_valid():
        return render(request, "procesos/preliminar.html", {"form": form, "resumen": None, "errores_distribucion": []})

    plantilla = form.cleaned_data["plantilla"]
    periodo = form.cleaned_data["periodo"]
    numero = form.cleaned_data["numero"]
    fecha = form.cleaned_data["fecha"]
    descripcion = form.cleaned_data["descripcion"]

    resumen, errores_distribucion = _calcular_desde_formulario(form)

    def reenviar_al_preliminar():
        return render(request, "procesos/preliminar.html", {
            "form": form, "resumen": resumen, "errores_distribucion": errores_distribucion,
        })

    if errores_distribucion or not resumen.cuadra or not resumen.lineas:
        return reenviar_al_preliminar()

    # Time-of-check/time-of-use: el resumen se acaba de recalcular desde
    # `a2Prenomina` en vivo, que se sobrescribe en cada corrida de nómina. Si los
    # totales ya no son los que el usuario aprobó en el preliminar, no se graba.
    if (
        abs(resumen.total_debito - form.cleaned_data["total_debito_previsualizado"]) > TOLERANCIA_TOTALES
        or abs(resumen.total_credito - form.cleaned_data["total_credito_previsualizado"]) > TOLERANCIA_TOTALES
    ):
        form.add_error(None, "Los montos cambiaron desde la vista previa — revise de nuevo antes de grabar")
        return reenviar_al_preliminar()

    conn = conectar(
        plantilla.sistema_contable.ruta_carpeta_exportacion, plantilla.sistema_contable.dsn_odbc, autocommit=False,
    )
    try:
        # NUMERO es la clave primaria de a2ContabDiario: reusar un número ya
        # existente hace fallar el INSERT con un error crudo del driver (500 sin
        # explicación para el usuario). Se verifica antes para poder devolverlo
        # como error del formulario.
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM a2ContabDiario WHERE NUMERO = ?", numero)
        if cur.fetchone()[0] > 0:
            conn.close()
            form.add_error("numero", "Ya existe un comprobante con ese número")
            return reenviar_al_preliminar()
    except Exception:
        conn.close()
        raise

    # La prenómina pasa de Activas a Procesadas (renombrada CODIGO_PERIODO) antes
    # de escribir el asiento: si mover falla no se graba nada, y si grabar falla
    # se devuelve a Activas. El archivo no se puede mover con el asiento ya
    # escrito sin arriesgar un asiento grabado cuya prenómina sigue "activa".
    try:
        plan = _planificar_desde_formulario(
            form,
            reemplazar=request.POST.get("accion") == "reemplazar",
        )
        trasladar(plan)
    except ReemplazoRequerido as error:
        conn.close()
        return render(request, "procesos/confirmar_reproceso.html", {
            "form": form, "tabla_destino": error.tabla_destino,
        })
    except (PrenominasError, OSError) as error:
        conn.close()
        form.add_error(None, str(error))
        return reenviar_al_preliminar()

    texto = f"Nómina {plantilla.sistema_nomina.nombre} periodo {periodo}"
    if descripcion:
        texto = f"{texto} - {descripcion}"
    try:
        numero_grabado = grabar_asiento(conn, numero, texto, resumen.lineas, fecha)
    except Exception:
        revertir(plan)
        raise
    finally:
        conn.close()

    finalizar_traslado(plan)

    with transaction.atomic():
        corrida = CorridaNomina.objects.create(
            periodo=periodo, plantilla=plantilla, asiento_dbisam_id=numero_grabado,
            descripcion=texto[:100], tabla_procesada=plan.tabla_destino,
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

    return redirect(reverse("procesos:preliminar"))


def exportar_preliminar_excel(request):
    form = PreliminarForm(request.GET)
    if not form.is_valid():
        return redirect(reverse("procesos:preliminar"))

    resumen, _ = _calcular_desde_formulario(form)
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
    corrida = get_object_or_404(CorridaNomina, pk=pk, fecha_eliminado_historial__isnull=True)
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


@require_http_methods(["GET", "POST"])
def eliminar_del_historial(request, pk):
    corridas = CorridaNomina.objects.filter(fecha_eliminado_historial__isnull=True)
    if request.method == "POST":
        corridas.filter(pk=pk).update(fecha_eliminado_historial=timezone.now())
        return redirect("procesos:historial")

    corrida = get_object_or_404(
        corridas.select_related("plantilla__sistema_nomina", "plantilla__sistema_contable"), pk=pk,
    )
    return render(request, "procesos/historial_confirmar_eliminacion.html", {"corrida": corrida})


class HistorialListView(ListView):
    model = CorridaNomina
    template_name = "procesos/historial_list.html"
    context_object_name = "corridas"

    def get_queryset(self):
        # regroup requiere que las corridas de cada nómina, sistema contable
        # y plantilla sean consecutivas.
        return CorridaNomina.objects.filter(fecha_eliminado_historial__isnull=True).select_related(
            "plantilla", "plantilla__sistema_nomina", "plantilla__sistema_contable"
        ).order_by(
            "plantilla__sistema_nomina_id", "plantilla__sistema_contable__codigo",
            "plantilla_id", "-fecha_grabado",
        )


class HistorialDetalleView(DetailView):
    queryset = CorridaNomina.objects.filter(fecha_eliminado_historial__isnull=True)
    template_name = "procesos/historial_detalle.html"
    context_object_name = "corrida"
