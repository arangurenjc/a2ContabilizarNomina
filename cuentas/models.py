from django.db import models

from configuracion.models import SistemaContable, SistemaNomina

BUCKETS = [
    ("OPE", "Operaciones"),
    ("ADM", "Administración"),
    ("VTA", "Ventas"),
    ("CONSOLIDADO", "Consolidado"),
]


class PlantillaContable(models.Model):
    sistema_contable = models.ForeignKey(
        SistemaContable, on_delete=models.PROTECT, related_name="plantillas_contables",
    )
    sistema_nomina = models.ForeignKey(
        SistemaNomina, on_delete=models.PROTECT, related_name="plantillas_contables",
    )
    tabla_prenomina = models.CharField(max_length=50)
    codigo = models.CharField(max_length=20)
    descripcion = models.CharField(max_length=200, blank=True)
    cuenta_diferencia_codigo = models.CharField(max_length=30, blank=True)
    cuenta_diferencia_descripcion = models.CharField(max_length=200, blank=True)
    activo = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["sistema_contable", "codigo"],
                name="uniq_plantilla_por_sistema_contable_y_codigo",
            )
        ]

    def __str__(self):
        return f"{self.codigo} — {self.sistema_nomina} → {self.sistema_contable}"


class MapeoCuenta(models.Model):
    plantilla = models.ForeignKey(PlantillaContable, on_delete=models.CASCADE, related_name="mapeos")
    concepto_codigo = models.CharField(max_length=20)
    concepto_descripcion = models.CharField(max_length=200, blank=True)
    tipo_centro_costo = models.CharField(max_length=20, choices=BUCKETS)
    cuenta_contable_codigo = models.CharField(max_length=30)
    cuenta_contable_descripcion = models.CharField(max_length=200, blank=True)
    activo = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["plantilla", "concepto_codigo", "tipo_centro_costo"],
                name="uniq_mapeo_por_plantilla_concepto_bucket",
            )
        ]

    def __str__(self):
        return f"{self.concepto_codigo} ({self.tipo_centro_costo}) -> {self.cuenta_contable_codigo}"
