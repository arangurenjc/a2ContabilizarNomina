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
        fields = ["concepto_codigo", "concepto_descripcion", "tipo_centro_costo", "cuenta_contable_codigo", "activo"]

    def __init__(self, *args, sistema_contable=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance.sistema_contable = sistema_contable
        cuentas = listar_cuentas(sistema_contable.ruta_carpeta_trabajo, sistema_contable.dsn_odbc)
        self.fields["cuenta_contable_codigo"] = forms.ChoiceField(
            choices=[(c["codigo"], f"{c['codigo']} - {c['descripcion']}") for c in cuentas]
        )


class CuentaDiferenciaForm(forms.ModelForm):
    class Meta:
        model = CuentaDiferencia
        fields = ["tipo_nomina", "cuenta_contable_codigo"]

    def __init__(self, *args, sistema_contable=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance.sistema_contable = sistema_contable
        cuentas = listar_cuentas(sistema_contable.ruta_carpeta_trabajo, sistema_contable.dsn_odbc)
        self.fields["cuenta_contable_codigo"] = forms.ChoiceField(
            choices=[(c["codigo"], f"{c['codigo']} - {c['descripcion']}") for c in cuentas]
        )
