from django import forms

from cuentas.catalogo import listar_cuentas
from cuentas.models import CuentaDiferencia, MapeoCuenta, TipoNomina


class TipoNominaForm(forms.ModelForm):
    class Meta:
        model = TipoNomina
        fields = ["codigo", "nombre", "sistema_nomina", "activo"]


class MapeoCuentaForm(forms.ModelForm):
    class Meta:
        model = MapeoCuenta
        fields = [
            "tipo_nomina", "concepto_codigo", "concepto_descripcion", "tipo_centro_costo",
            "cuenta_contable_codigo", "activo",
        ]

    def __init__(self, *args, sistema_contable=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance.sistema_contable = sistema_contable
        self.fields["tipo_nomina"].queryset = TipoNomina.objects.filter(activo=True)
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


class CuentaDiferenciaForm(forms.ModelForm):
    class Meta:
        model = CuentaDiferencia
        fields = ["tipo_nomina", "cuenta_contable_codigo"]

    def __init__(self, *args, sistema_contable=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance.sistema_contable = sistema_contable
        self.fields["tipo_nomina"].queryset = TipoNomina.objects.filter(activo=True)
        cuentas = listar_cuentas(sistema_contable.ruta_carpeta_trabajo, sistema_contable.dsn_odbc)
        self.cuentas_lista = cuentas
        self.fields["cuenta_contable_codigo"] = forms.ChoiceField(
            choices=[
                (c["codigo"], f"{c['codigo']} - {c['descripcion']}") for c in cuentas if c["seleccionable"]
            ],
            widget=forms.HiddenInput(),
        )
