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
