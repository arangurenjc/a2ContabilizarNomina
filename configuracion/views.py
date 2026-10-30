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
