from dataclasses import dataclass, field

from cuentas.models import CuentaDiferencia, MapeoCuenta
from nomina.calculo import BUCKET_CONSOLIDADO, LineaResumen


@dataclass
class LineaAsiento:
    concepto_codigo: str | None
    concepto_descripcion: str
    tipo_centro_costo: str
    cuenta_contable_codigo: str | None
    monto_debito: float
    monto_credito: float
    es_diferencia: bool = False


@dataclass
class ResumenAsiento:
    lineas: list[LineaAsiento] = field(default_factory=list)
    pendientes: list[str] = field(default_factory=list)
    total_debito: float = 0.0
    total_credito: float = 0.0

    @property
    def cuadra(self) -> bool:
        return not self.pendientes


def construir_resumen(lineas_calculo: list[LineaResumen], sistema_contable, tipo_nomina) -> ResumenAsiento:
    resumen = ResumenAsiento()

    # Sin líneas de cálculo no hay nada que contabilizar: sin este corte,
    # `pendientes` queda vacío, `cuadra` devuelve True (0 == 0) y la vista
    # terminaría grabando un header con NO_MOVIMIENTOS = 0 y cero líneas de
    # detalle en a2ContabDiario/a2ContabDiarioMov.
    if not lineas_calculo:
        resumen.pendientes.append(
            "No hay movimientos para esta corrida — revise el periodo, "
            "tipo de nómina y sistema contable seleccionados."
        )
        return resumen

    mapeos = {
        (m.concepto_codigo, m.tipo_centro_costo): m
        for m in MapeoCuenta.objects.filter(
            sistema_contable=sistema_contable, tipo_nomina=tipo_nomina, activo=True,
        )
    }

    for linea in lineas_calculo:
        mapeo = mapeos.get((linea.concepto_codigo, linea.tipo_centro_costo))
        if mapeo is None:
            resumen.pendientes.append(
                f"{linea.concepto_codigo} ({linea.tipo_centro_costo}) - {linea.concepto_descripcion}: "
                "sin cuenta configurada"
            )
            cuenta_codigo = None
        else:
            cuenta_codigo = mapeo.cuenta_contable_codigo

        resumen.lineas.append(
            LineaAsiento(
                concepto_codigo=linea.concepto_codigo,
                concepto_descripcion=linea.concepto_descripcion,
                tipo_centro_costo=linea.tipo_centro_costo,
                cuenta_contable_codigo=cuenta_codigo,
                monto_debito=linea.monto_debito,
                monto_credito=linea.monto_credito,
            )
        )
        resumen.total_debito += linea.monto_debito
        resumen.total_credito += linea.monto_credito

    if resumen.pendientes:
        return resumen

    diferencia = round(resumen.total_debito - resumen.total_credito, 2)
    if diferencia == 0:
        return resumen

    try:
        cuenta_diferencia = CuentaDiferencia.objects.get(sistema_contable=sistema_contable, tipo_nomina=tipo_nomina)
    except CuentaDiferencia.DoesNotExist:
        resumen.pendientes.append(
            f"Falta configurar la cuenta de diferencia para {tipo_nomina} / {sistema_contable}"
        )
        return resumen

    if diferencia > 0:
        resumen.lineas.append(
            LineaAsiento(
                concepto_codigo=None, concepto_descripcion="Diferencia (ajuste neto a pagar)",
                tipo_centro_costo=BUCKET_CONSOLIDADO, cuenta_contable_codigo=cuenta_diferencia.cuenta_contable_codigo,
                monto_debito=0.0, monto_credito=diferencia, es_diferencia=True,
            )
        )
        resumen.total_credito += diferencia
    else:
        resumen.lineas.append(
            LineaAsiento(
                concepto_codigo=None, concepto_descripcion="Diferencia (ajuste neto a pagar)",
                tipo_centro_costo=BUCKET_CONSOLIDADO, cuenta_contable_codigo=cuenta_diferencia.cuenta_contable_codigo,
                monto_debito=-diferencia, monto_credito=0.0, es_diferencia=True,
            )
        )
        resumen.total_debito += -diferencia

    resumen.total_debito = round(resumen.total_debito, 2)
    resumen.total_credito = round(resumen.total_credito, 2)
    return resumen
