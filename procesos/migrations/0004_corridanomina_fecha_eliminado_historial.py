from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("procesos", "0003_corrida_descripcion_tabla"),
    ]

    operations = [
        migrations.AddField(
            model_name="corridanomina",
            name="fecha_eliminado_historial",
            field=models.DateTimeField(blank=True, null=True),
        ),
    ]
