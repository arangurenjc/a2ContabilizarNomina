import os

from django.db import migrations, models


def derivar_rutas(apps, schema_editor):
    """Si junto a la carpeta DATA existe PRENOMINAS, la propone como valor inicial."""
    SistemaNomina = apps.get_model("configuracion", "SistemaNomina")
    for sistema in SistemaNomina.objects.all():
        padre = os.path.dirname(sistema.ruta_carpeta_trabajo.rstrip("\\/"))
        candidata = os.path.join(padre, "PRENOMINAS")
        if os.path.isdir(candidata):
            sistema.ruta_carpeta_prenominas = candidata
            sistema.save(update_fields=["ruta_carpeta_prenominas"])


class Migration(migrations.Migration):
    dependencies = [("configuracion", "0003_eliminar_ruta_carpeta_sistema")]

    operations = [
        migrations.AddField(
            model_name="sistemanomina",
            name="ruta_carpeta_prenominas",
            field=models.CharField(
                blank=True, max_length=255,
                help_text="Carpeta PRENOMINAS de este sistema de nómina. Debe contener las subcarpetas "
                           "ACTIVAS (prenóminas por contabilizar) y PROCESADAS (ya consolidadas en un asiento). "
                           "Todo lo que esté en ACTIVAS se considera una prenómina.",
            ),
        ),
        migrations.RunPython(derivar_rutas, migrations.RunPython.noop),
    ]
