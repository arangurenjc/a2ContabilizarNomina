from django.shortcuts import get_object_or_404
from django.urls import reverse, reverse_lazy
from django.views.generic import CreateView, DeleteView, FormView, ListView, UpdateView

from configuracion.models import SistemaContable
from cuentas.forms import MapeoCuentaForm, MapeoCuentaMultiBucketForm, PlantillaContableForm
from cuentas.models import MapeoCuenta, PlantillaContable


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


class _PlantillaEnUrlMixin:
    """
    Comparte la resolución de la `PlantillaContable` que viene en la URL (acotada
    también por `sistema_contable_id`, para que una plantilla de otro sistema
    contable dé 404 en vez de un pk ajeno cualquiera), tanto para inyectarla al
    formulario (que necesita las carpetas de trabajo de nómina y contabilidad
    para poblar los catálogos de conceptos y cuentas) como para volver a su
    listado de mapeos.
    """

    def get_plantilla(self):
        return get_object_or_404(
            PlantillaContable, pk=self.kwargs["plantilla_id"], sistema_contable_id=self.kwargs["sistema_contable_id"],
        )

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["plantilla"] = self.get_plantilla()
        return kwargs

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto["sistema_contable_id"] = self.kwargs["sistema_contable_id"]
        contexto["plantilla_id"] = self.kwargs["plantilla_id"]
        contexto["plantilla"] = self.get_plantilla()
        contexto["cancelar_url"] = self.get_success_url()
        return contexto


class MapeoCuentaListView(ListView):
    template_name = "cuentas/plantilla_mapeo_list.html"
    context_object_name = "mapeos"

    def get_queryset(self):
        return MapeoCuenta.objects.filter(plantilla_id=self.kwargs["plantilla_id"]).order_by(
            "concepto_codigo", "tipo_centro_costo"
        )

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto["sistema_contable_id"] = self.kwargs["sistema_contable_id"]
        contexto["sistema_contable"] = get_object_or_404(SistemaContable, pk=self.kwargs["sistema_contable_id"])
        contexto["plantilla_id"] = self.kwargs["plantilla_id"]
        contexto["plantilla"] = get_object_or_404(
            PlantillaContable, pk=self.kwargs["plantilla_id"], sistema_contable_id=self.kwargs["sistema_contable_id"],
        )
        return contexto


class MapeoCuentaCreateView(_PlantillaEnUrlMixin, FormView):
    """
    A diferencia de `MapeoCuentaUpdateView` (un `MapeoCuenta` = un bucket a
    la vez), esta pantalla permite fijar, para UN concepto, la cuenta de
    varios centros de costo de una sola vez -- el usuario decide cuáles
    llenar (ver `MapeoCuentaMultiBucketForm`). Por eso usa `FormView`, no
    `CreateView`: no hay una única instancia de `MapeoCuenta` que crear,
    sino entre 1 y 4 (una por bucket con cuenta elegida).
    """
    form_class = MapeoCuentaMultiBucketForm
    template_name = "cuentas/plantilla_mapeo_form_nuevo.html"
    extra_context = {"titulo": "Nuevo mapeo de cuenta"}

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        existentes = {}
        for mapeo in self.get_plantilla().mapeos.all():
            existentes.setdefault(mapeo.concepto_codigo, {})[mapeo.tipo_centro_costo] = {
                "codigo": mapeo.cuenta_contable_codigo, "descripcion": mapeo.cuenta_contable_descripcion,
            }
        # Mapeos ya configurados en esta plantilla, por concepto y centro de
        # costo -- el JS los usa para precargar las cuentas ya elegidas en
        # cuanto el usuario busca un concepto que ya tiene algo guardado
        # (ver plantilla_mapeo_form_nuevo.html).
        contexto["mapeos_existentes_json"] = existentes
        return contexto

    def form_valid(self, form):
        plantilla = self.get_plantilla()
        descripciones = {c["codigo"]: c["descripcion"] for c in form.cuentas_lista}
        for bucket_codigo, cuenta_codigo in form.buckets_con_cuenta():
            MapeoCuenta.objects.update_or_create(
                plantilla=plantilla, concepto_codigo=form.cleaned_data["concepto_codigo"],
                tipo_centro_costo=bucket_codigo,
                defaults={
                    "concepto_descripcion": form.cleaned_data.get("concepto_descripcion", ""),
                    "cuenta_contable_codigo": cuenta_codigo,
                    "cuenta_contable_descripcion": descripciones.get(cuenta_codigo, ""),
                    "activo": True,
                },
            )
        return super().form_valid(form)

    def get_success_url(self):
        return reverse("cuentas:mapeo_lista", args=[self.kwargs["sistema_contable_id"], self.kwargs["plantilla_id"]])


class MapeoCuentaUpdateView(_PlantillaEnUrlMixin, UpdateView):
    form_class = MapeoCuentaForm
    template_name = "cuentas/plantilla_mapeo_form.html"
    extra_context = {"titulo": "Editar mapeo de cuenta"}

    def get_queryset(self):
        # Acotado a la plantilla de la URL: así no se puede editar un mapeo de
        # otra plantilla pasando un pk ajeno.
        return MapeoCuenta.objects.filter(plantilla_id=self.kwargs["plantilla_id"])

    def get_success_url(self):
        return reverse("cuentas:mapeo_lista", args=[self.kwargs["sistema_contable_id"], self.kwargs["plantilla_id"]])


class MapeoCuentaDeleteView(DeleteView):
    """
    Borra un mapeo individual (un concepto + un centro de costo). No hace
    falta una regla especial para "el último centro de costo del
    concepto": al borrar todos los que tenía, el concepto simplemente deja
    de aparecer en la lista (el `{% regroup %}` agrupa lo que encuentra).

    No reutiliza `_PlantillaEnUrlMixin`: en Django 4.2, `DeleteView.post()`
    pasa por `get_form()`/`get_form_kwargs()` con un `ModelForm` vacío
    autogenerado (no `MapeoCuentaForm`), que no acepta el kwarg `plantilla`
    que ese mixin inyecta -- inyectarlo acá rompe con un TypeError.
    """
    template_name = "cuentas/plantilla_mapeo_confirm_delete.html"

    def get_queryset(self):
        # Acotado también por el sistema_contable de la URL (no solo la
        # plantilla), mismo refuerzo que `_PlantillaEnUrlMixin.get_plantilla()`
        # usa en las demás vistas.
        return MapeoCuenta.objects.filter(
            plantilla_id=self.kwargs["plantilla_id"], plantilla__sistema_contable_id=self.kwargs["sistema_contable_id"],
        )

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto["sistema_contable_id"] = self.kwargs["sistema_contable_id"]
        contexto["plantilla_id"] = self.kwargs["plantilla_id"]
        contexto["plantilla"] = get_object_or_404(
            PlantillaContable, pk=self.kwargs["plantilla_id"], sistema_contable_id=self.kwargs["sistema_contable_id"],
        )
        return contexto

    def get_success_url(self):
        return reverse("cuentas:mapeo_lista", args=[self.kwargs["sistema_contable_id"], self.kwargs["plantilla_id"]])


class PlantillaContableResumenListView(ListView):
    """
    Punto de entrada único a las plantillas contables desde el menú lateral
    (ya no se llega acá navegando primero a un sistema contable: los sistemas
    contables son datos de referencia, la plantilla se organiza por sistema de
    nómina). Lista TODAS las plantillas de TODOS los sistemas contables,
    agrupadas por sistema de nómina.
    """
    template_name = "cuentas/plantilla_resumen.html"
    context_object_name = "plantillas"

    def get_queryset(self):
        return PlantillaContable.objects.select_related(
            "sistema_nomina", "sistema_contable"
        ).order_by("sistema_nomina_id", "codigo")

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto["sistemas_contables"] = SistemaContable.objects.filter(activo=True).order_by("nombre")
        return contexto


class PlantillaContableListView(ListView):
    template_name = "cuentas/plantilla_list.html"
    context_object_name = "plantillas"

    def get_queryset(self):
        return PlantillaContable.objects.filter(
            sistema_contable_id=self.kwargs["sistema_contable_id"]
        ).select_related("sistema_nomina").order_by("sistema_nomina_id", "codigo")

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto["sistema_contable_id"] = self.kwargs["sistema_contable_id"]
        contexto["sistema_contable"] = get_object_or_404(SistemaContable, pk=self.kwargs["sistema_contable_id"])
        return contexto


class PlantillaContableCreateView(_SistemaContableEnUrlMixin, CreateView):
    form_class = PlantillaContableForm
    template_name = "cuentas/plantilla_form.html"
    extra_context = {"titulo": "Nueva plantilla contable"}

    def get_success_url(self):
        return reverse("cuentas:plantilla_lista", args=[self.kwargs["sistema_contable_id"]])


class PlantillaContableUpdateView(_SistemaContableEnUrlMixin, UpdateView):
    form_class = PlantillaContableForm
    template_name = "cuentas/plantilla_form.html"
    extra_context = {"titulo": "Editar plantilla contable"}

    def get_queryset(self):
        return PlantillaContable.objects.filter(sistema_contable_id=self.kwargs["sistema_contable_id"])

    def get_success_url(self):
        return reverse("cuentas:plantilla_lista", args=[self.kwargs["sistema_contable_id"]])
