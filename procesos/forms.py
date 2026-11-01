from django import forms

from configuracion.models import SistemaContable
from cuentas.models import TipoNomina


class PreliminarForm(forms.Form):
    periodo = forms.CharField(max_length=20)
    tipo_nomina = forms.ModelChoiceField(queryset=TipoNomina.objects.filter(activo=True))
    sistema_contable = forms.ModelChoiceField(queryset=SistemaContable.objects.filter(activo=True))


class GrabarForm(PreliminarForm):
    numero = forms.CharField(max_length=30, label="Número de comprobante")
    fecha = forms.DateField(label="Fecha del comprobante")
    # Totales tal como los vio el usuario en el preliminar. `a2Prenomina` se
    # sobrescribe en cada corrida de nómina, así que entre el preliminar y el
    # grabado los montos pueden haber cambiado; la vista recalcula y compara
    # contra estos valores antes de escribir (ver `grabar`). Son obligatorios a
    # propósito: un POST sin ellos no puede verificarse y no debe grabar.
    total_debito_previsualizado = forms.FloatField(widget=forms.HiddenInput)
    total_credito_previsualizado = forms.FloatField(widget=forms.HiddenInput)
