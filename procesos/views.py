import datetime

from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.generic import DetailView, ListView

from dbisam.conexion import conectar
from nomina.calculo import calcular_resumen, validar_porcentajes_distribucion
from nomina.escritura import grabar_asiento
from nomina.lectura import leer_conceptos, leer_distribucion, leer_prenomina
from nomina.resumen import construir_resumen
from procesos.excel import generar_excel
from procesos.forms import GrabarForm, PreliminarForm
from procesos.models import CorridaNomina, CorridaNominaDetalle


def calcular_resumen_corrida(tipo_nomina, sistema_contable):
    sistema_nomina = tipo_nomina.sistema_nomina
    conn = conectar(sistema_nomina.ruta_carpeta_trabajo, sistema_nomina.dsn_odbc)
    try:
        conceptos = leer_conceptos(conn)
        prenomina = leer_prenomina(conn)
        distribucion = leer_distribucion(conn)
    finally:
        conn.close()

    errores_distribucion = validar_porcentajes_distribucion(prenomina, distribucion)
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


def grabar(request):
    form = GrabarForm(request.POST or None)
    if request.method != "POST" or not form.is_valid():
        return render(request, "procesos/preliminar.html", {"form": form, "resumen": None, "errores_distribucion": []})

    tipo_nomina = form.cleaned_data["tipo_nomina"]
    sistema_contable = form.cleaned_data["sistema_contable"]
    periodo = form.cleaned_data["periodo"]
    numero = form.cleaned_data["numero"]

    resumen, errores_distribucion = calcular_resumen_corrida(tipo_nomina, sistema_contable)
    if errores_distribucion or not resumen.cuadra:
        return render(request, "procesos/preliminar.html", {
            "form": form, "resumen": resumen, "errores_distribucion": errores_distribucion,
        })

    conn = conectar(sistema_contable.ruta_carpeta_exportacion, sistema_contable.dsn_odbc, autocommit=False)
    try:
        numero_grabado = grabar_asiento(
            conn, numero, f"Nómina {tipo_nomina.nombre} periodo {periodo}", resumen.lineas, datetime.date.today(),
        )
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    with transaction.atomic():
        corrida = CorridaNomina.objects.create(
            periodo=periodo, tipo_nomina=tipo_nomina, sistema_contable=sistema_contable,
            asiento_dbisam_id=numero_grabado,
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
    corrida = get_object_or_404(CorridaNomina, pk=pk)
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


class HistorialListView(ListView):
    model = CorridaNomina
    template_name = "procesos/historial_list.html"
    context_object_name = "corridas"
    ordering = ["-fecha_grabado"]


class HistorialDetalleView(DetailView):
    model = CorridaNomina
    template_name = "procesos/historial_detalle.html"
    context_object_name = "corrida"
