from decimal import Decimal

from django import template

register = template.Library()


@register.filter
def monto(valor):
    """1145198.98 -> '1.145.198,98' (miles con punto, 2 decimales con coma), sin depender del idioma del sitio."""
    if valor is None or valor == "":
        return ""
    texto = f"{Decimal(str(valor)):,.2f}"
    return texto.replace(",", "\x00").replace(".", ",").replace("\x00", ".")
