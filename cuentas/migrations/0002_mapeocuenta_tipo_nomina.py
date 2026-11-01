from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    # Los mapeos existentes (de antes de que tipo_nomina fuera parte de la
    # clave) quedan asignados al tipo de nómina con id=1 por defecto; si no
    # corresponden a ese tipo de nómina, se corrigen desde la UI de edición
    # (/cuentas/mapeos/<sistema_contable>/<pk>/editar/) igual que cualquier
    # otro mapeo.

    dependencies = [
        ("cuentas", "0001_initial"),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name="mapeocuenta",
            name="uniq_mapeo_por_sistema_concepto_bucket",
        ),
        migrations.AddField(
            model_name="mapeocuenta",
            name="tipo_nomina",
            field=models.ForeignKey(
                default=1,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="mapeos_cuenta",
                to="cuentas.tiponomina",
            ),
            preserve_default=False,
        ),
        migrations.AddConstraint(
            model_name="mapeocuenta",
            constraint=models.UniqueConstraint(
                fields=("sistema_contable", "tipo_nomina", "concepto_codigo", "tipo_centro_costo"),
                name="uniq_mapeo_por_sistema_tiponomina_concepto_bucket",
            ),
        ),
    ]
