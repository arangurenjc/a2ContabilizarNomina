from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("cuentas", "0002_mapeocuenta_tipo_nomina"),
        ("configuracion", "0002_alter_sistemacontable_ruta_carpeta_exportacion_and_more"),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name="mapeocuenta",
            name="uniq_mapeo_por_sistema_tiponomina_concepto_bucket",
        ),
        migrations.CreateModel(
            name="PlantillaContable",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("tabla_prenomina", models.CharField(max_length=50)),
                ("codigo", models.CharField(max_length=20)),
                ("descripcion", models.CharField(blank=True, max_length=200)),
                ("cuenta_diferencia_codigo", models.CharField(blank=True, max_length=30)),
                ("cuenta_diferencia_descripcion", models.CharField(blank=True, max_length=200)),
                ("activo", models.BooleanField(default=True)),
                ("sistema_contable", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="plantillas_contables", to="configuracion.sistemacontable")),
                ("sistema_nomina", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="plantillas_contables", to="configuracion.sistemanomina")),
            ],
        ),
        migrations.AddConstraint(
            model_name="plantillacontable",
            constraint=models.UniqueConstraint(fields=("sistema_contable", "codigo"), name="uniq_plantilla_por_sistema_contable_y_codigo"),
        ),
        migrations.AddField(
            model_name="mapeocuenta",
            name="plantilla",
            field=models.ForeignKey(default=None, on_delete=django.db.models.deletion.CASCADE, related_name="mapeos", to="cuentas.plantillacontable"),
            preserve_default=False,
        ),
        migrations.AddConstraint(
            model_name="mapeocuenta",
            constraint=models.UniqueConstraint(fields=("plantilla", "concepto_codigo", "tipo_centro_costo"), name="uniq_mapeo_por_plantilla_concepto_bucket"),
        ),
        migrations.RemoveField(model_name="mapeocuenta", name="sistema_contable"),
        migrations.RemoveField(model_name="mapeocuenta", name="tipo_nomina"),
        migrations.DeleteModel(name="CuentaDiferencia"),
    ]
