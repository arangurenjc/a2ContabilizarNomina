"""
Carpeta de prenóminas de un sistema de nómina: PRENOMINAS\\Activas (aún no
contabilizadas) y PRENOMINAS\\Procesadas (ya consolidadas en un asiento).

Una tabla DBISAM son varios archivos con el mismo nombre base (.dat, .idx,
.blb, .dbk, .ibk...), así que mover o renombrar una tabla es mover todos.
Sin Django ni base de datos: solo sistema de archivos.
"""
import os
import logging
from dataclasses import dataclass

from nomina.lectura import PATRON_TABLA_VALIDA

CARACTERES_INVALIDOS_ARCHIVO = set('<>:"/\\|?*')
logger = logging.getLogger(__name__)


class PrenominasError(Exception):
    pass


class CarpetaPrenominasError(PrenominasError):
    pass


class TrasladoNoPosible(PrenominasError):
    pass


class ReemplazoRequerido(TrasladoNoPosible):
    def __init__(self, tabla_destino):
        self.tabla_destino = tabla_destino
        super().__init__(f"Ya existe la prenómina {tabla_destino} en Procesadas.")


def _subcarpeta(ruta_prenominas: str, nombre: str) -> str:
    try:
        entradas = os.listdir(ruta_prenominas)
    except OSError as error:
        raise CarpetaPrenominasError(f"No se puede leer la carpeta de prenóminas {ruta_prenominas}: {error}") from error
    for entrada in entradas:
        ruta = os.path.join(ruta_prenominas, entrada)
        if entrada.lower() == nombre.lower() and os.path.isdir(ruta):
            return ruta
    raise CarpetaPrenominasError(f"Falta la carpeta {nombre.upper()} dentro de {ruta_prenominas}")


def carpeta_activas(ruta_prenominas: str) -> str:
    return _subcarpeta(ruta_prenominas, "Activas")


def carpeta_procesadas(ruta_prenominas: str) -> str:
    return _subcarpeta(ruta_prenominas, "Procesadas")


def listar_tablas_activas(ruta_prenominas: str) -> list[str]:
    """
    Todo `.dat` de la carpeta Activas es una prenómina. Se omiten los nombres
    que no se pueden usar como identificador de tabla en SQL (ver
    `PATRON_TABLA_VALIDA`), en vez de ofrecer algo que luego no se podría leer.
    """
    try:
        archivos = os.listdir(carpeta_activas(ruta_prenominas))
    except (PrenominasError, OSError):
        return []
    nombres = {os.path.splitext(a)[0] for a in archivos if a.lower().endswith(".dat")}
    return sorted((n for n in nombres if PATRON_TABLA_VALIDA.fullmatch(n)), key=str.lower)


def nombre_procesada(codigo_plantilla: str, periodo: str) -> str:
    nombre = f"{codigo_plantilla}_{periodo}"
    if any(c in CARACTERES_INVALIDOS_ARCHIVO for c in nombre) or codigo_plantilla != codigo_plantilla.strip() or codigo_plantilla.endswith("."):
        raise TrasladoNoPosible(
            f"El código de la plantilla ({codigo_plantilla!r}) tiene caracteres que no se pueden usar "
            "en el nombre de la prenómina procesada."
        )
    return nombre


@dataclass(frozen=True)
class PlanTraslado:
    tabla_origen: str
    tabla_destino: str
    movimientos: tuple
    carpeta_respaldo: str
    respaldos: tuple


def _archivos_de_tabla(carpeta: str, tabla: str) -> list[str]:
    return [
        a for a in os.listdir(carpeta)
        if os.path.splitext(a)[0].lower() == tabla.lower() and os.path.isfile(os.path.join(carpeta, a))
    ]


def planificar_traslado(
    ruta_prenominas: str, tabla: str, codigo_plantilla: str, periodo: str, *, reemplazar=False,
) -> PlanTraslado:
    """Verifica que el traslado es posible, sin mover nada."""
    activas = carpeta_activas(ruta_prenominas)
    procesadas = carpeta_procesadas(ruta_prenominas)
    destino = nombre_procesada(codigo_plantilla, periodo)

    origen = _archivos_de_tabla(activas, tabla)
    if not any(a.lower().endswith(".dat") for a in origen):
        raise TrasladoNoPosible(f"La prenómina {tabla} ya no está en la carpeta Activas.")
    anteriores = _archivos_de_tabla(procesadas, destino)
    if anteriores and not reemplazar:
        raise ReemplazoRequerido(destino)
    carpeta_respaldo = os.path.join(procesadas, f".{destino.lower()}.en-proceso")
    return PlanTraslado(
        tabla, destino,
        tuple(
            (os.path.join(activas, a), os.path.join(procesadas, destino + os.path.splitext(a)[1]))
            for a in sorted(origen)
        ),
        carpeta_respaldo,
        tuple((os.path.join(procesadas, a), os.path.join(carpeta_respaldo, a)) for a in anteriores),
    )


def _devolver(movimientos) -> list[str]:
    """Regresa lo ya movido a su lugar. Devuelve los archivos que no pudo regresar."""
    sin_regresar = []
    for origen, destino in reversed(list(movimientos)):
        try:
            if os.path.lexists(origen):
                sin_regresar.append(destino)
            else:
                os.rename(destino, origen)
        except OSError:
            sin_regresar.append(destino)
    return sin_regresar


def trasladar(plan: PlanTraslado) -> None:
    try:
        os.mkdir(plan.carpeta_respaldo)
    except OSError as error:
        raise TrasladoNoPosible(f"No se pudo reservar {plan.tabla_destino} en Procesadas: {error}") from error
    hechos = []
    try:
        actuales = set(_archivos_de_tabla(os.path.dirname(plan.carpeta_respaldo), plan.tabla_destino))
        esperados = {os.path.basename(origen) for origen, _ in plan.respaldos}
        if actuales != esperados:
            raise ReemplazoRequerido(plan.tabla_destino)
        for origen, destino in (*plan.respaldos, *plan.movimientos):
            if os.path.lexists(destino):
                raise FileExistsError(destino)
            os.rename(origen, destino)
            hechos.append((origen, destino))
    except ReemplazoRequerido:
        os.rmdir(plan.carpeta_respaldo)
        raise
    except OSError as error:
        sin_regresar = _devolver(hechos)
        if not sin_regresar:
            os.rmdir(plan.carpeta_respaldo)
        mensaje = (
            f"No se pudo mover la prenómina {plan.tabla_origen} a Procesadas ({error}). "
            "Verifique que no esté abierta en a2."
        )
        if sin_regresar:
            mensaje += " Quedaron archivos a medias en Procesadas que hay que devolver a mano: " + ", ".join(sin_regresar)
        raise TrasladoNoPosible(mensaje) from error


def revertir(plan: PlanTraslado) -> None:
    sin_regresar = _devolver((*plan.respaldos, *plan.movimientos))
    if sin_regresar:
        raise TrasladoNoPosible(
            "No se pudo restaurar la prenómina por completo: " + ", ".join(sin_regresar)
        )
    os.rmdir(plan.carpeta_respaldo)


def finalizar_traslado(plan: PlanTraslado) -> None:
    """Descarta el respaldo una vez confirmado el asiento en contabilidad."""
    try:
        for _, respaldo in plan.respaldos:
            os.unlink(respaldo)
        os.rmdir(plan.carpeta_respaldo)
    except OSError:
        logger.exception("No se pudo limpiar el respaldo en %s", plan.carpeta_respaldo)
