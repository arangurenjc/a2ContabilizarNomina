from django.db import migrations, models
import django.db.models.deletion


def borrar_corridas_de_prueba(apps, schema_editor):
    CorridaNomina = apps.get_model("procesos", "CorridaNomina")
    CorridaNomina.objects.all().delete()  # cascades to CorridaNominaDetalle


class Migration(migrations.Migration):

    dependencies = [
        ("procesos", "0001_initial"),
        ("cuentas", "0003_plantillacontable"),
    ]

    operations = [
        migrations.RunPython(borrar_corridas_de_prueba, migrations.RunPython.noop),
        migrations.RemoveField(model_name="corridanomina", name="tipo_nomina"),
        migrations.RemoveField(model_name="corridanomina", name="sistema_contable"),
        migrations.AddField(
            model_name="corridanomina",
            name="plantilla",
            field=models.ForeignKey(default=None, on_delete=django.db.models.deletion.PROTECT, related_name="corridas", to="cuentas.plantillacontable"),
            preserve_default=False,
        ),
    ]
