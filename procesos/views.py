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
