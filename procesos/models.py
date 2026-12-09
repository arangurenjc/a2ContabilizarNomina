from django.db import models


class CorridaNomina(models.Model):
    periodo = models.CharField(max_length=20)
    plantilla = models.ForeignKey("cuentas.PlantillaContable", on_delete=models.PROTECT, related_name="corridas")
    fecha_grabado = models.DateTimeField(auto_now_add=True)
    fecha_eliminado_historial = models.DateTimeField(null=True, blank=True)
    asiento_dbisam_id = models.CharField(max_length=30)
    descripcion = models.CharField(max_length=100, blank=True)
    # Nombre con el que quedó la prenómina en PRENOMINAS\Procesadas (CODIGO_PERIODO).
    tabla_procesada = models.CharField(max_length=80, blank=True)

    def __str__(self):
        return f"{self.periodo} / {self.plantilla}"


class CorridaNominaDetalle(models.Model):
    corrida = models.ForeignKey(CorridaNomina, on_delete=models.CASCADE, related_name="detalles")
    concepto_codigo = models.CharField(max_length=20, null=True, blank=True)
    concepto_descripcion = models.CharField(max_length=200)
    tipo_centro_costo = models.CharField(max_length=20)
    cuenta_contable_codigo = models.CharField(max_length=30)
    monto_debito = models.DecimalField(max_digits=18, decimal_places=2, default=0)
    monto_credito = models.DecimalField(max_digits=18, decimal_places=2, default=0)
    es_diferencia = models.BooleanField(default=False)
