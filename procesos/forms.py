from django import forms

from configuracion.models import SistemaNomina
from cuentas.models import PlantillaContable


class PreliminarForm(forms.Form):
    periodo = forms.CharField(max_length=20)
    sistema_nomina = forms.ModelChoiceField(queryset=SistemaNomina.objects.filter(activo=True))
    plantilla = forms.ModelChoiceField(queryset=PlantillaContable.objects.filter(activo=True))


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
