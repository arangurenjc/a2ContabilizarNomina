from django.db import migrations


class Migration(migrations.Migration):
    # `ruta_carpeta_sistema` era puramente informativa (dónde está instalado
    # el programa a2) y la app nunca la usó para conectarse -- se elimina
    # por pedido del usuario, no solo se oculta del formulario.

    dependencies = [
        ("configuracion", "0002_alter_sistemacontable_ruta_carpeta_exportacion_and_more"),
    ]

    operations = [
        migrations.RemoveField(model_name="sistemanomina", name="ruta_carpeta_sistema"),
        migrations.RemoveField(model_name="sistemacontable", name="ruta_carpeta_sistema"),
    ]
