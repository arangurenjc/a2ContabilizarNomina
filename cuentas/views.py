from django.shortcuts import get_object_or_404
from django.urls import reverse, reverse_lazy
from django.views.generic import CreateView, ListView, UpdateView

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
    extra_context = {"titulo": "Nuevo tipo de nómina", "cancelar_url": success_url}


class TipoNominaUpdateView(UpdateView):
    model = TipoNomina
    form_class = TipoNominaForm
    template_name = "cuentas/tiponomina_form.html"
    success_url = reverse_lazy("cuentas:tiponomina_lista")
    extra_context = {"titulo": "Editar tipo de nómina", "cancelar_url": success_url}


class _SistemaContableEnUrlMixin:
    """
    Comparte la resolución del `SistemaContable` que viene en la URL, tanto para
    inyectarlo al formulario (que necesita la carpeta de trabajo para poblar el
    catálogo de cuentas desde a2CCuentas) como para volver a su listado.
    """

    def get_sistema_contable(self):
        return get_object_or_404(SistemaContable, pk=self.kwargs["sistema_contable_id"])

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["sistema_contable"] = self.get_sistema_contable()
        return kwargs

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto["sistema_contable_id"] = self.kwargs["sistema_contable_id"]
        contexto["sistema_contable"] = self.get_sistema_contable()
        contexto["cancelar_url"] = self.get_success_url()
        return contexto


class MapeoCuentaListView(ListView):
    template_name = "cuentas/mapeo_list.html"
    context_object_name = "mapeos"

    def get_queryset(self):
        # Ordenado por tipo_nomina y luego por concepto_codigo para que los dos
        # `{% regroup %}` anidados del template puedan agrupar (regroup asume
        # que las filas del mismo grupo ya están consecutivas, no ordena por
        # su cuenta).
        return MapeoCuenta.objects.filter(
            sistema_contable_id=self.kwargs["sistema_contable_id"]
        ).select_related("tipo_nomina").order_by("tipo_nomina_id", "concepto_codigo", "tipo_centro_costo")

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto["sistema_contable_id"] = self.kwargs["sistema_contable_id"]
        contexto["sistema_contable"] = get_object_or_404(SistemaContable, pk=self.kwargs["sistema_contable_id"])
        return contexto


class MapeoCuentaCreateView(_SistemaContableEnUrlMixin, CreateView):
    form_class = MapeoCuentaForm
    template_name = "cuentas/mapeo_form.html"
    extra_context = {"titulo": "Nuevo mapeo de cuenta"}

    def get_success_url(self):
        return reverse("cuentas:mapeo_lista", args=[self.kwargs["sistema_contable_id"]])


class MapeoCuentaUpdateView(_SistemaContableEnUrlMixin, UpdateView):
    form_class = MapeoCuentaForm
    template_name = "cuentas/mapeo_form.html"
    extra_context = {"titulo": "Editar mapeo de cuenta"}

    def get_queryset(self):
        # Acotado al sistema contable de la URL: así no se puede editar un mapeo
        # de otro sistema contable pasando un pk ajeno.
        return MapeoCuenta.objects.filter(sistema_contable_id=self.kwargs["sistema_contable_id"])

    def get_success_url(self):
        return reverse("cuentas:mapeo_lista", args=[self.kwargs["sistema_contable_id"]])


class CuentaDiferenciaListView(ListView):
    template_name = "cuentas/diferencia_list.html"
    context_object_name = "diferencias"

    def get_queryset(self):
        return CuentaDiferencia.objects.filter(sistema_contable_id=self.kwargs["sistema_contable_id"])

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto["sistema_contable_id"] = self.kwargs["sistema_contable_id"]
        contexto["sistema_contable"] = get_object_or_404(SistemaContable, pk=self.kwargs["sistema_contable_id"])
        return contexto


class CuentaDiferenciaCreateView(_SistemaContableEnUrlMixin, CreateView):
    form_class = CuentaDiferenciaForm
    template_name = "cuentas/diferencia_form.html"
    extra_context = {"titulo": "Nueva cuenta de diferencia"}

    def get_success_url(self):
        return reverse("cuentas:diferencia_lista", args=[self.kwargs["sistema_contable_id"]])


class CuentaDiferenciaUpdateView(_SistemaContableEnUrlMixin, UpdateView):
    form_class = CuentaDiferenciaForm
    template_name = "cuentas/diferencia_form.html"
    extra_context = {"titulo": "Editar cuenta de diferencia"}

    def get_queryset(self):
        return CuentaDiferencia.objects.filter(sistema_contable_id=self.kwargs["sistema_contable_id"])

    def get_success_url(self):
        return reverse("cuentas:diferencia_lista", args=[self.kwargs["sistema_contable_id"]])
