from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("cuentas", "0004_eliminar_tiponomina")]

    operations = [
        migrations.AlterField(
            model_name="plantillacontable", name="tabla_prenomina",
            field=models.CharField(blank=True, max_length=50),
        ),
    ]
