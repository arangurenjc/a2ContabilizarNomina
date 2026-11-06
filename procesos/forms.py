from django import forms

from configuracion.models import SistemaContable, SistemaNomina
from cuentas.models import PlantillaContable
from nomina.prenominas import listar_tablas_activas


class PreliminarForm(forms.Form):
    periodo = forms.RegexField(
        regex=r"^\d{1,3}$", max_length=3, error_messages={"invalid": "Use solo números, hasta 3 dígitos (001 a 999)."},
    )
    descripcion = forms.CharField(label="Descripción", max_length=60, required=False)
    sistema_contable = forms.ModelChoiceField(queryset=SistemaContable.objects.filter(activo=True))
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
        sistema_contable = cleaned_data.get("sistema_contable")
        if sistema_contable and plantilla and plantilla.sistema_contable_id != sistema_contable.id:
            raise forms.ValidationError(
                "La plantilla elegida no pertenece al sistema contable seleccionado."
            )
        periodo = cleaned_data.get("periodo")
        if periodo:
            if int(periodo) == 0:
                self.add_error("periodo", "El periodo va de 001 a 999.")
            cleaned_data["periodo"] = periodo.zfill(3)
        if plantilla and plantilla.tabla_prenomina and plantilla.tabla_prenomina not in listar_tablas_activas(
            plantilla.sistema_nomina.ruta_carpeta_prenominas
        ):
            self.add_error(
                "plantilla",
                f"La prenómina {plantilla.tabla_prenomina} de esta plantilla no está en la carpeta Activas "
                "(¿ya fue procesada? Asigne la prenómina del nuevo periodo en la plantilla).",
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
