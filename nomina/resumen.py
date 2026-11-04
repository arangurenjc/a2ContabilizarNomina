from dataclasses import dataclass, field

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
    es_provision: bool = False


@dataclass
class ResumenAsiento:
    lineas: list[LineaAsiento] = field(default_factory=list)
    pendientes: list[str] = field(default_factory=list)
    total_debito: float = 0.0
    total_credito: float = 0.0

    @property
    def cuadra(self) -> bool:
        return not self.pendientes

    @property
    def grupos(self) -> list[dict]:
        """
        Líneas agrupadas por concepto (en orden de aparición) con el total de
        débito y crédito de cada uno, para mostrar el monto total del concepto
        sumando todos sus centros de costo. La línea de diferencia
        (concepto_codigo None) queda como su propio grupo.
        """
        grupos: dict = {}
        for linea in self.lineas:
            grupo = grupos.setdefault(
                linea.concepto_codigo,
                {"codigo": linea.concepto_codigo, "descripcion": linea.concepto_descripcion,
                 "lineas": [], "total_debito": 0.0, "total_credito": 0.0},
            )
            grupo["lineas"].append(linea)
            grupo["total_debito"] += linea.monto_debito
            grupo["total_credito"] += linea.monto_credito
            grupo["es_provision"] = linea.es_provision
        resultado = list(grupos.values())
        # Marca el primer grupo de apartados (si hay algo antes) para que la
        # vista deje una línea en blanco como separador.
        for i, grupo in enumerate(resultado):
            grupo["inicia_provisiones"] = bool(
                grupo.get("es_provision") and i > 0 and not resultado[i - 1].get("es_provision")
            )
        return resultado


def _insertar_antes_de_provisiones(resumen, linea_diferencia):
    """La diferencia (neto a pagar) cierra la nómina y va antes de los apartados; todo sigue en el mismo comprobante."""
    posicion = next((i for i, l in enumerate(resumen.lineas) if l.es_provision), len(resumen.lineas))
    resumen.lineas.insert(posicion, linea_diferencia)


def construir_resumen(lineas_calculo: list[LineaResumen], plantilla) -> ResumenAsiento:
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
        for m in plantilla.mapeos.filter(activo=True)
    }

    # Un concepto sin mapear puede faltar en varios centros de costo a la vez
    # (ej. ADM/OPE/VTA del mismo concepto) — eso es un detalle de cómo se
    # distribuye, decisión del usuario al configurar la plantilla. El listado
    # de pendientes no debe repetir el mismo concepto una vez por cada centro
    # de costo: se avisa una sola vez por concepto ("hay un concepto nuevo
    # sin validar en esta plantilla"), no por cada combinación.
    conceptos_sin_mapeo_vistos = set()
    for linea in lineas_calculo:
        mapeo = mapeos.get((linea.concepto_codigo, linea.tipo_centro_costo))
        if mapeo is None:
            if linea.concepto_codigo not in conceptos_sin_mapeo_vistos:
                conceptos_sin_mapeo_vistos.add(linea.concepto_codigo)
                resumen.pendientes.append(
                    f"{linea.concepto_codigo} - {linea.concepto_descripcion}: "
                    "concepto nuevo, no configurado en esta plantilla"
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
                es_provision=linea.es_provision,
            )
        )
        resumen.total_debito += linea.monto_debito
        resumen.total_credito += linea.monto_credito

    if resumen.pendientes:
        return resumen

    diferencia = round(resumen.total_debito - resumen.total_credito, 2)
    if diferencia == 0:
        return resumen

    if not plantilla.cuenta_diferencia_codigo:
        resumen.pendientes.append(
            f"Falta configurar la cuenta de diferencia para {plantilla}"
        )
        return resumen

    if diferencia > 0:
        _insertar_antes_de_provisiones(resumen, LineaAsiento(
            concepto_codigo=None, concepto_descripcion="Diferencia (ajuste neto a pagar)",
            tipo_centro_costo=BUCKET_CONSOLIDADO, cuenta_contable_codigo=plantilla.cuenta_diferencia_codigo,
            monto_debito=0.0, monto_credito=diferencia, es_diferencia=True,
        ))
        resumen.total_credito += diferencia
    else:
        _insertar_antes_de_provisiones(resumen, LineaAsiento(
            concepto_codigo=None, concepto_descripcion="Diferencia (ajuste neto a pagar)",
            tipo_centro_costo=BUCKET_CONSOLIDADO, cuenta_contable_codigo=plantilla.cuenta_diferencia_codigo,
            monto_debito=-diferencia, monto_credito=0.0, es_diferencia=True,
        ))
        resumen.total_debito += -diferencia

    resumen.total_debito = round(resumen.total_debito, 2)
    resumen.total_credito = round(resumen.total_credito, 2)
    return resumen
