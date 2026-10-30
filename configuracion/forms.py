from django import forms

from configuracion.models import SistemaContable, SistemaNomina


class SistemaNominaForm(forms.ModelForm):
    class Meta:
        model = SistemaNomina
        fields = ["codigo", "nombre", "ruta_carpeta_sistema", "ruta_carpeta_trabajo", "dsn_odbc", "activo"]


class SistemaContableForm(forms.ModelForm):
    class Meta:
        model = SistemaContable
        fields = [
            "codigo", "nombre", "ruta_carpeta_sistema", "ruta_carpeta_trabajo",
            "ruta_carpeta_exportacion", "dsn_odbc", "activo",
        ]
