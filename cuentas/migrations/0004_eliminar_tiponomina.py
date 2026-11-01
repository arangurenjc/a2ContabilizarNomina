from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("cuentas", "0003_plantillacontable"),
        ("procesos", "0002_corridanomina_plantilla"),
    ]

    operations = [
        migrations.DeleteModel(name="TipoNomina"),
    ]
