from django import forms

from configuracion.models import SistemaContable, SistemaNomina
from nomina.prenominas import PrenominasError, carpeta_activas, carpeta_procesadas


class SistemaNominaForm(forms.ModelForm):
    class Meta:
        model = SistemaNomina
        fields = ["codigo", "nombre", "ruta_carpeta_trabajo", "ruta_carpeta_prenominas", "dsn_odbc", "activo"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["ruta_carpeta_prenominas"].required = True

    def clean_ruta_carpeta_prenominas(self):
        ruta = self.cleaned_data["ruta_carpeta_prenominas"].strip()
        try:
            carpeta_activas(ruta)
            carpeta_procesadas(ruta)
        except PrenominasError as error:
            raise forms.ValidationError(str(error))
        return ruta


class SistemaContableForm(forms.ModelForm):
    class Meta:
        model = SistemaContable
        fields = [
            "codigo", "nombre", "ruta_carpeta_trabajo",
            "ruta_carpeta_exportacion", "dsn_odbc", "activo",
        ]
