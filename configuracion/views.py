import ctypes
import os

from django.http import JsonResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse, reverse_lazy
from django.views.generic import CreateView, ListView, UpdateView

from configuracion.forms import SistemaContableForm, SistemaNominaForm
from configuracion.models import SistemaContable, SistemaNomina


class SistemaNominaListView(ListView):
    model = SistemaNomina
    template_name = "configuracion/sistema_list.html"
    context_object_name = "sistemas"

    def get_context_data(self, **kwargs):
        # `sistema_list.html` es compartido por los dos listados; cada vista le
        # dice qué título usar y a qué URLs de "nuevo"/"editar" apuntar.
        contexto = super().get_context_data(**kwargs)
        contexto["titulo"] = "Sistemas de Nómina"
        contexto["url_nuevo"] = reverse("configuracion:sistema_nomina_nuevo")
        contexto["url_editar"] = "configuracion:sistema_nomina_editar"
        contexto["es_contable"] = False
        return contexto


class SistemaNominaCreateView(CreateView):
    model = SistemaNomina
    form_class = SistemaNominaForm
    template_name = "configuracion/sistema_form.html"
    success_url = reverse_lazy("configuracion:sistema_nomina_lista")
    extra_context = {"titulo": "Nuevo sistema de nómina", "cancelar_url": success_url}


class SistemaNominaUpdateView(UpdateView):
    model = SistemaNomina
    form_class = SistemaNominaForm
    template_name = "configuracion/sistema_form.html"
    success_url = reverse_lazy("configuracion:sistema_nomina_lista")
    extra_context = {"titulo": "Editar sistema de nómina", "cancelar_url": success_url}


class SistemaContableListView(ListView):
    model = SistemaContable
    template_name = "configuracion/sistema_list.html"
    context_object_name = "sistemas"

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto["titulo"] = "Sistemas Contables"
        contexto["url_nuevo"] = reverse("configuracion:sistema_contable_nuevo")
        contexto["url_editar"] = "configuracion:sistema_contable_editar"
        # Solo los sistemas contables tienen mapeo de cuentas y cuenta de
        # diferencia asociados (ambos listados requieren el id en la URL, por eso
        # se enlazan por fila acá y no en el menú global).
        contexto["es_contable"] = True
        return contexto


class SistemaContableCreateView(CreateView):
    model = SistemaContable
    form_class = SistemaContableForm
    template_name = "configuracion/sistema_form.html"
    success_url = reverse_lazy("configuracion:sistema_contable_lista")
    extra_context = {"titulo": "Nuevo sistema contable", "cancelar_url": success_url}


class SistemaContableUpdateView(UpdateView):
    model = SistemaContable
    form_class = SistemaContableForm
    template_name = "configuracion/sistema_form.html"
    success_url = reverse_lazy("configuracion:sistema_contable_lista")
    extra_context = {"titulo": "Editar sistema contable", "cancelar_url": success_url}


def _listar_unidades():
    # Ojo: NO usar os.path.exists("X:\\") letra por letra — en una unidad
    # removible sin medio (CD/DVD vacío) o una unidad de red desconectada,
    # Windows puede tardar mucho (o colgarse) intentando acceder al
    # dispositivo. GetLogicalDrives() solo lee un bitmask del sistema, sin
    # tocar ningún dispositivo.
    mascara = ctypes.windll.kernel32.GetLogicalDrives()
    return [
        {"nombre": f"{letra}:\\", "ruta": f"{letra}:\\"}
        for i, letra in enumerate("ABCDEFGHIJKLMNOPQRSTUVWXYZ")
        if mascara & (1 << i)
    ]


def _migas_de_ruta(ruta):
    """
    Divide una ruta absoluta en los tramos de la barra de direcciones estilo
    explorador de Windows (cada tramo es clicable y acumula la ruta hasta ahí:
    "R:\\Project\\WEB" -> [("R:", "R:\\"), ("Project", "R:\\Project\\"), ...]).
    """
    migas = []
    acumulado = ""
    for parte in ruta.replace("/", "\\").split("\\"):
        if not parte:
            continue
        acumulado = f"{acumulado}{parte}\\"
        migas.append({"nombre": parte, "ruta": acumulado})
    return migas


def explorar_carpetas(request):
    """
    Explorador de carpetas del SERVIDOR (no del navegador del usuario): un
    navegador no puede abrir el selector nativo del sistema operativo y
    devolver una ruta de archivo real por razones de seguridad, así que esto
    deja que el propio servidor -que sí tiene acceso al disco donde viven las
    carpetas DATA de a2- liste directorios para elegir uno, sin tener que
    escribir la ruta a mano (aunque siempre se puede).

    El panel de unidades ("Acceso rápido") se calcula siempre, no solo cuando
    la ruta está vacía, para que quede visible como panel de navegación fijo
    mientras se explora cualquier carpeta -- igual que el panel izquierdo del
    explorador de Windows.
    """
    ruta = request.GET.get("ruta", "").strip()
    error = None
    entradas = []
    carpeta_padre = None
    unidades = _listar_unidades()

    if not ruta:
        entradas = unidades
    else:
        ruta_normalizada = os.path.normpath(ruta)
        if not os.path.isdir(ruta_normalizada):
            error = "Esa carpeta no existe o no se puede leer."
            ruta = ruta_normalizada
        else:
            ruta = ruta_normalizada
            try:
                subcarpetas = sorted(
                    nombre for nombre in os.listdir(ruta)
                    if os.path.isdir(os.path.join(ruta, nombre))
                )
                entradas = [{"nombre": nombre, "ruta": os.path.join(ruta, nombre)} for nombre in subcarpetas]
            except PermissionError:
                error = "No se tiene permiso para leer el contenido de esta carpeta."

            # Subir un nivel: desde la raíz de una unidad ("C:\") se vuelve al
            # listado de unidades; si no, al directorio padre normal.
            sin_barra = ruta.rstrip("\\/")
            carpeta_padre = "" if len(sin_barra) <= 2 else os.path.dirname(ruta)

    return render(request, "configuracion/_explorador_carpetas.html", {
        "ruta_actual": ruta,
        "entradas": entradas,
        "carpeta_padre": carpeta_padre,
        "error": error,
        "unidades": unidades,
        "migas": _migas_de_ruta(ruta) if ruta else [],
    })


def _listar_tablas_prenomina(ruta_carpeta: str) -> list[str]:
    try:
        archivos = os.listdir(ruta_carpeta)
    except OSError:
        # FileNotFoundError y PermissionError son subclases de OSError;
        # os.listdir() también puede lanzar un OSError genérico (p. ej.
        # [WinError 21] "The device is not ready" en una unidad sin medio),
        # y antes se colaba como un 500 crudo en este endpoint JSON, dejando
        # el modal de "Buscando…" del cliente colgado para siempre.
        return []
    return sorted(
        (
            os.path.splitext(nombre)[0]
            for nombre in archivos
            if nombre.lower().endswith(".dat") and "prenomina" in nombre.lower()
        ),
    )


def listar_tablas_prenomina(request):
    sistema_nomina = get_object_or_404(SistemaNomina, pk=request.GET.get("sistema_nomina_id"))
    return JsonResponse({"tablas": _listar_tablas_prenomina(sistema_nomina.ruta_carpeta_trabajo)})
