from django.db import models

from configuracion.models import SistemaContable, SistemaNomina

BUCKETS = [
    ("OPE", "Operaciones"),
    ("ADM", "Administración"),
    ("VTA", "Ventas"),
    ("CONSOLIDADO", "Consolidado"),
]


class TipoNomina(models.Model):
    codigo = models.CharField(max_length=20, unique=True)
    nombre = models.CharField(max_length=100)
    sistema_nomina = models.OneToOneField(SistemaNomina, on_delete=models.PROTECT, related_name="tipo_nomina")
    activo = models.BooleanField(default=True)

    def __str__(self):
        return self.nombre


class MapeoCuenta(models.Model):
    sistema_contable = models.ForeignKey(SistemaContable, on_delete=models.PROTECT, related_name="mapeos_cuenta")
    # Un mismo sistema contable recibe asientos de varios sistemas de nómina
    # (Empleados, Operarios, Gerencia...), y cada uno puede necesitar una
    # cuenta distinta para el mismo concepto/centro de costo -- por eso el
    # mapeo se configura por (sistema_contable, tipo_nomina), no solo por
    # sistema_contable. Mismo patrón que ya usa CuentaDiferencia.
    tipo_nomina = models.ForeignKey(TipoNomina, on_delete=models.PROTECT, related_name="mapeos_cuenta")
    concepto_codigo = models.CharField(max_length=20)
    concepto_descripcion = models.CharField(max_length=200, blank=True)
    tipo_centro_costo = models.CharField(max_length=20, choices=BUCKETS)
    cuenta_contable_codigo = models.CharField(max_length=30)
    cuenta_contable_descripcion = models.CharField(max_length=200, blank=True)
    activo = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["sistema_contable", "tipo_nomina", "concepto_codigo", "tipo_centro_costo"],
                name="uniq_mapeo_por_sistema_tiponomina_concepto_bucket",
            )
        ]

    def __str__(self):
        return f"{self.concepto_codigo} ({self.tipo_centro_costo}) -> {self.cuenta_contable_codigo}"


class CuentaDiferencia(models.Model):
    sistema_contable = models.ForeignKey(SistemaContable, on_delete=models.PROTECT, related_name="cuentas_diferencia")
    tipo_nomina = models.ForeignKey(TipoNomina, on_delete=models.PROTECT, related_name="cuentas_diferencia")
    cuenta_contable_codigo = models.CharField(max_length=30)
    cuenta_contable_descripcion = models.CharField(max_length=200, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["sistema_contable", "tipo_nomina"],
                name="uniq_cuenta_diferencia_por_sistema_tipo",
            )
        ]

    def __str__(self):
        return f"Diferencia {self.tipo_nomina} / {self.sistema_contable} -> {self.cuenta_contable_codigo}"
