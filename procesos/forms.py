from django import forms

from configuracion.models import SistemaContable
from cuentas.models import TipoNomina


class PreliminarForm(forms.Form):
    periodo = forms.CharField(max_length=20)
    tipo_nomina = forms.ModelChoiceField(queryset=TipoNomina.objects.filter(activo=True))
    sistema_contable = forms.ModelChoiceField(queryset=SistemaContable.objects.filter(activo=True))


class GrabarForm(PreliminarForm):
    numero = forms.CharField(max_length=30, label="Número de comprobante")
