from decimal import Decimal

from django.test import SimpleTestCase

from procesos.templatetags.formato import monto


class FormatoMontoTests(SimpleTestCase):
    def test_miles_con_punto_y_dos_decimales_con_coma(self):
        self.assertEqual(monto(1145198.98), "1.145.198,98")

    def test_decimal_y_redondeo_a_dos_decimales(self):
        self.assertEqual(monto(Decimal("1234.5")), "1.234,50")
        self.assertEqual(monto(0), "0,00")
        self.assertEqual(monto(999.999), "1.000,00")

    def test_negativo_y_vacio(self):
        self.assertEqual(monto(-1500.5), "-1.500,50")
        self.assertEqual(monto(None), "")
