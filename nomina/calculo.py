from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP

BUCKET_OPE = "OPE"
BUCKET_ADM = "ADM"
BUCKET_VTA = "VTA"
BUCKET_CONSOLIDADO = "CONSOLIDADO"

CONSTANTE_POR_BUCKET = {"XPOPE": BUCKET_OPE, "XPADM": BUCKET_ADM, "XPVTA": BUCKET_VTA}
BUCKETS_DISTRIBUIBLES = (BUCKET_OPE, BUCKET_ADM, BUCKET_VTA)


@dataclass(frozen=True)
class LineaResumen:
    concepto_codigo: str
    concepto_descripcion: str
    tipo_centro_costo: str
    monto_debito: float
    monto_credito: float
    es_provision: bool = False


def _porcentajes_por_trabajador(distribucion: list[dict]) -> dict[str, dict[str, float]]:
    resultado: dict[str, dict[str, float]] = {}
    for fila in distribucion:
        bucket = CONSTANTE_POR_BUCKET.get(fila["FNM_CONSTANTE"])
        if bucket is None:
            continue
        resultado.setdefault(fila["FNM_INTEGRANTE"], {})[bucket] = float(fila["FNM_VALORDEFECTO"])
    return resultado


TIPO_PROVISION = 5
ORDEN_BUCKET = {BUCKET_ADM: 0, BUCKET_OPE: 1, BUCKET_VTA: 2, BUCKET_CONSOLIDADO: 3}


def calcular_resumen(
    conceptos: list[dict], prenomina: list[dict], distribucion: list[dict],
    conceptos_provision: set[str] | frozenset[str] = frozenset(),
    *, tasa_aplicada_nomina: Decimal | None = None,
) -> list[LineaResumen]:
    """
    `conceptos_provision`: códigos de concepto tipo 5 (apartados/provisiones)
    que el usuario incorporó a la plantilla. Un tipo 5 fuera de ese conjunto
    se ignora: no todos los de ese tipo son montos a provisionar (hay días,
    bases, acumulados).
    """
    conceptos_por_codigo = {c["FCO_CODIGO"]: c for c in conceptos}
    porcentajes = _porcentajes_por_trabajador(distribucion)
    acumulado: dict[tuple[str, str], list] = {}

    def acumular(codigo, descripcion, bucket, debito, credito):
        clave = (codigo, bucket)
        if clave not in acumulado:
            acumulado[clave] = [descripcion, 0.0, 0.0]
        acumulado[clave][1] += debito
        acumulado[clave][2] += credito

    for fila in prenomina:
        concepto = conceptos_por_codigo.get(fila["FPN_CONCEPTO"])
        if concepto is None:
            continue

        monto = float(fila["FPN_MONTO"])
        es_provision = concepto["FCO_TIPO"] == TIPO_PROVISION
        if es_provision and fila["FPN_CONCEPTO"] not in conceptos_provision:
            continue
        # La provisión se reparte por centro de costo como una asignación
        # (débito del gasto); su crédito consolidado se arma al final.
        es_asignacion = concepto["FCO_TIPO"] == 0 or es_provision
        es_bonificable = concepto["FCO_BONIFICABLE"] == 1

        if es_asignacion or es_bonificable:
            porcentajes_trabajador = porcentajes.get(fila["FPN_INTEGRANTE"], {})
            for bucket in BUCKETS_DISTRIBUIBLES:
                porcentaje = porcentajes_trabajador.get(bucket, 0.0)
                monto_bucket = monto * (porcentaje / 100)
                if monto_bucket == 0:
                    continue
                if es_asignacion:
                    acumular(fila["FPN_CONCEPTO"], concepto["FCO_DESCRIPCION"], bucket, monto_bucket, 0.0)
                else:
                    acumular(fila["FPN_CONCEPTO"], concepto["FCO_DESCRIPCION"], bucket, 0.0, monto_bucket)
        else:
            if monto == 0:
                continue
            acumular(fila["FPN_CONCEPTO"], concepto["FCO_DESCRIPCION"], BUCKET_CONSOLIDADO, 0.0, monto)

    def importe_contable(monto):
        if tasa_aplicada_nomina is None:
            return round(monto, 2)
        convertido = Decimal(str(monto)) * tasa_aplicada_nomina
        return float(convertido.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))

    lineas = [
        LineaResumen(
            concepto_codigo=clave[0],
            concepto_descripcion=valores[0],
            tipo_centro_costo=clave[1],
            monto_debito=importe_contable(valores[1]),
            monto_credito=importe_contable(valores[2]),
            es_provision=conceptos_por_codigo[clave[0]]["FCO_TIPO"] == TIPO_PROVISION,
        )
        for clave, valores in acumulado.items()
    ]

    # Crédito consolidado de cada provisión: la suma de sus débitos YA
    # redondeados, para que el concepto cierre exacto en cero.
    for codigo in sorted({l.concepto_codigo for l in lineas if conceptos_por_codigo[l.concepto_codigo]["FCO_TIPO"] == TIPO_PROVISION}):
        debitos = [l for l in lineas if l.concepto_codigo == codigo]
        total = round(sum(l.monto_debito for l in debitos), 2)
        if total:
            lineas.append(
                LineaResumen(codigo, debitos[0].concepto_descripcion, BUCKET_CONSOLIDADO, 0.0, total, es_provision=True)
            )

    # Las provisiones van al final: el asiento muestra primero la nómina (con su
    # diferencia/neto a pagar) y después los apartados.
    return sorted(lineas, key=lambda l: (l.es_provision, l.concepto_codigo, ORDEN_BUCKET[l.tipo_centro_costo]))


def validar_porcentajes_distribucion(
    prenomina: list[dict], distribucion: list[dict], tolerancia: float = 0.01
) -> list[str]:
    trabajadores_con_pago = {fila["FPN_INTEGRANTE"] for fila in prenomina}
    totales: dict[str, float] = {trabajador: 0.0 for trabajador in trabajadores_con_pago}
    # Un porcentaje individual fuera de [0, 100] es inválido aunque la suma dé
    # 100 (p. ej. XPOPE = -20 + XPADM = 120): el bucket negativo produciría una
    # línea con monto_debito negativo en el asiento.
    fuera_de_rango: set[str] = set()
    for fila in distribucion:
        bucket = CONSTANTE_POR_BUCKET.get(fila["FNM_CONSTANTE"])
        if bucket is None:
            continue
        integrante = fila["FNM_INTEGRANTE"]
        if integrante in totales:
            porcentaje = float(fila["FNM_VALORDEFECTO"])
            totales[integrante] += porcentaje
            if porcentaje < 0.0 or porcentaje > 100.0:
                fuera_de_rango.add(integrante)
    return sorted(
        t for t, total in totales.items()
        if abs(total - 100.0) > tolerancia or t in fuera_de_rango
    )
