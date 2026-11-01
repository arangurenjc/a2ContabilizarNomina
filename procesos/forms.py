from django import forms

from configuracion.models import SistemaNomina
from cuentas.models import PlantillaContable


class PreliminarForm(forms.Form):
    periodo = forms.CharField(max_length=20)
    sistema_nomina = forms.ModelChoiceField(queryset=SistemaNomina.objects.filter(activo=True))
    plantilla = forms.ModelChoiceField(queryset=PlantillaContable.objects.filter(activo=True))

    def clean(self):
        # El filtrado del <select> de plantilla por sistema_nomina es solo
        # JS del lado del cliente (static/js/plantilla-selector.js); un POST
        # armado a mano (o un selector desincronizado) puede mandar un
        # sistema_nomina que no es el de la plantilla elegida. Sin esta
        # comprobación, calcular_resumen_corrida() solo lee
        # plantilla.sistema_nomina (correcto para la carpeta DBISAM), pero
        # el encabezado impreso y los datos de contexto confían en el valor
        # posteado sistema_nomina, que puede ser otro.
        cleaned_data = super().clean()
        sistema_nomina = cleaned_data.get("sistema_nomina")
        plantilla = cleaned_data.get("plantilla")
        if sistema_nomina and plantilla and plantilla.sistema_nomina_id != sistema_nomina.id:
            raise forms.ValidationError(
                "La plantilla elegida no pertenece al sistema de nómina seleccionado."
            )
        return cleaned_data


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
