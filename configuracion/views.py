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
    extra_context = {"titulo": "Nuevo sistema de nómina"}


class SistemaNominaUpdateView(UpdateView):
    model = SistemaNomina
    form_class = SistemaNominaForm
    template_name = "configuracion/sistema_form.html"
    success_url = reverse_lazy("configuracion:sistema_nomina_lista")
    extra_context = {"titulo": "Editar sistema de nómina"}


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
    extra_context = {"titulo": "Nuevo sistema contable"}


class SistemaContableUpdateView(UpdateView):
    model = SistemaContable
    form_class = SistemaContableForm
    template_name = "configuracion/sistema_form.html"
    success_url = reverse_lazy("configuracion:sistema_contable_lista")
    extra_context = {"titulo": "Editar sistema contable"}
