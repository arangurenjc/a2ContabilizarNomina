from django import forms

from configuracion.models import SistemaNomina
from cuentas.catalogo import listar_conceptos, listar_cuentas
from cuentas.models import BUCKETS, MapeoCuenta, PlantillaContable
from nomina.lectura import PATRON_TABLA_VALIDA


class MapeoCuentaForm(forms.ModelForm):
    class Meta:
        model = MapeoCuenta
        fields = [
            "concepto_codigo", "concepto_descripcion", "tipo_centro_costo",
            "cuenta_contable_codigo", "activo",
        ]

    def __init__(self, *args, plantilla=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance.plantilla = plantilla
        sistema_nomina = plantilla.sistema_nomina
        conceptos = listar_conceptos(sistema_nomina.ruta_carpeta_trabajo, sistema_nomina.dsn_odbc)
        self.conceptos_lista = conceptos
        self.fields["concepto_codigo"] = forms.ChoiceField(
            choices=[(c["codigo"], f"{c['codigo']} - {c['descripcion']}") for c in conceptos],
            widget=forms.HiddenInput(),
        )
        self.fields["concepto_descripcion"] = forms.CharField(widget=forms.HiddenInput(), required=False)

        sistema_contable = plantilla.sistema_contable
        cuentas = listar_cuentas(sistema_contable.ruta_carpeta_trabajo, sistema_contable.dsn_odbc)
        # El campo sigue validando contra el catálogo real (ChoiceField), pero
        # se oculta: la selección real la hace el buscador en JS
        # (static/js/buscador-cuentas.js), que escribe el código elegido en este
        # input oculto. `cuentas_lista` lleva el catálogo COMPLETO (para que el
        # buscador también pueda mostrar, sin poder seleccionarlas, las cuentas
        # de nivel 1-5); las choices del campo solo incluyen las de nivel 6
        # (`seleccionable=True`, columna MOVIMIENTO), así que aunque alguien
        # evada el JS y envíe un código de nivel superior, la validación del
        # propio ChoiceField lo rechaza del lado del servidor.
        self.cuentas_lista = cuentas
        self.fields["cuenta_contable_codigo"] = forms.ChoiceField(
            choices=[
                (c["codigo"], f"{c['codigo']} - {c['descripcion']}") for c in cuentas if c["seleccionable"]
            ],
            widget=forms.HiddenInput(),
        )


class MapeoCuentaMultiBucketForm(forms.Form):
    """
    Formulario de la pantalla "Nuevo mapeo": un concepto + una cuenta
    OPCIONAL por cada centro de costo (OPE/ADM/VTA/CONSOLIDADO). El usuario
    llena solo los centros que le apliquen a ese concepto — los que deja en
    blanco no generan ningún `MapeoCuenta` (ver `buckets_con_cuenta()`,
    usado por la vista para decidir cuáles guardar).
    """

    concepto_codigo = forms.CharField(widget=forms.HiddenInput())
    concepto_descripcion = forms.CharField(widget=forms.HiddenInput(), required=False)

    def __init__(self, *args, plantilla=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.plantilla = plantilla
        sistema_nomina = plantilla.sistema_nomina
        conceptos = listar_conceptos(sistema_nomina.ruta_carpeta_trabajo, sistema_nomina.dsn_odbc)
        self.conceptos_lista = conceptos
        self.fields["concepto_codigo"] = forms.ChoiceField(
            choices=[(c["codigo"], f"{c['codigo']} - {c['descripcion']}") for c in conceptos],
            widget=forms.HiddenInput(),
        )

        sistema_contable = plantilla.sistema_contable
        cuentas = listar_cuentas(sistema_contable.ruta_carpeta_trabajo, sistema_contable.dsn_odbc)
        self.cuentas_lista = cuentas
        choices_cuentas = [
            (c["codigo"], f"{c['codigo']} - {c['descripcion']}") for c in cuentas if c["seleccionable"]
        ]
        for bucket_codigo, _ in BUCKETS:
            self.fields[f"cuenta_{bucket_codigo}"] = forms.ChoiceField(
                choices=choices_cuentas, widget=forms.HiddenInput(), required=False,
            )

    def clean(self):
        cleaned_data = super().clean()
        if not any(cleaned_data.get(f"cuenta_{bucket_codigo}") for bucket_codigo, _ in BUCKETS):
            raise forms.ValidationError(
                "Seleccione una cuenta para al menos un centro de costo."
            )
        return cleaned_data

    def buckets_con_cuenta(self):
        """[(bucket_codigo, cuenta_codigo), ...] solo para los centros que el usuario llenó."""
        return [
            (bucket_codigo, self.cleaned_data[f"cuenta_{bucket_codigo}"])
            for bucket_codigo, _ in BUCKETS
            if self.cleaned_data.get(f"cuenta_{bucket_codigo}")
        ]


class PlantillaContableForm(forms.ModelForm):
    class Meta:
        model = PlantillaContable
        fields = ["sistema_nomina", "tabla_prenomina", "codigo", "descripcion", "cuenta_diferencia_codigo", "activo"]

    def __init__(self, *args, sistema_contable=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance.sistema_contable = sistema_contable
        self.fields["sistema_nomina"].queryset = SistemaNomina.objects.filter(activo=True)
        cuentas = listar_cuentas(sistema_contable.ruta_carpeta_trabajo, sistema_contable.dsn_odbc)
        self.cuentas_lista = cuentas
        self.fields["cuenta_diferencia_codigo"] = forms.ChoiceField(
            choices=[(c["codigo"], f"{c['codigo']} - {c['descripcion']}") for c in cuentas if c["seleccionable"]],
            widget=forms.HiddenInput(), required=False,
        )

    def clean_tabla_prenomina(self):
        valor = self.cleaned_data["tabla_prenomina"]
        if not PATRON_TABLA_VALIDA.fullmatch(valor):
            raise forms.ValidationError("Nombre de tabla inválido — use solo letras, números, guion y guion bajo.")
        return valor

    def clean(self):
        # `sistema_contable` no es un campo del formulario (se inyecta en
        # self.instance en __init__, arriba), así que Django.
        # UniqueConstraint.validate() lo salta en silencio al validar el
        # ModelForm — sin este clean(), un código duplicado dentro del mismo
        # sistema contable llega intacto al INSERT y DBISAM/SQLite lo rechaza
        # con un IntegrityError crudo (500), no con un error de formulario.
        cleaned_data = super().clean()
        codigo = cleaned_data.get("codigo")
        if codigo and PlantillaContable.objects.filter(
            sistema_contable=self.instance.sistema_contable, codigo=codigo,
        ).exclude(pk=self.instance.pk).exists():
            self.add_error("codigo", "Ya existe una plantilla con ese código para este sistema contable.")
        return cleaned_data
