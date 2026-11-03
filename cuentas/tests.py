from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from configuracion.models import SistemaContable, SistemaNomina
from cuentas.models import MapeoCuenta, PlantillaContable


def crear_sistema_nomina(codigo="EMPLEADOS"):
    return SistemaNomina.objects.create(
        codigo=codigo, nombre=f"Nómina {codigo}",
        ruta_carpeta_trabajo=rf"C:\a2Nomina\{codigo}\DATA", dsn_odbc="a2DATA",
    )


def crear_sistema_contable(codigo="USD"):
    return SistemaContable.objects.create(
        codigo=codigo, nombre=f"Contabilidad {codigo}",
        ruta_carpeta_trabajo=rf"C:\a2Contab\{codigo}\DATA",
        ruta_carpeta_exportacion=rf"C:\a2Contab\{codigo}\DATA\Export",
        dsn_odbc="a2DATA",
    )


def crear_plantilla(sistema_contable, sistema_nomina, codigo="P1", tabla_prenomina="a2Prenomina"):
    return PlantillaContable.objects.create(
        sistema_contable=sistema_contable, sistema_nomina=sistema_nomina,
        tabla_prenomina=tabla_prenomina, codigo=codigo, cuenta_diferencia_codigo="2101",
    )


class PlantillaContableTests(TestCase):
    def test_unica_por_sistema_contable_y_codigo(self):
        sc = crear_sistema_contable()
        sn = crear_sistema_nomina()
        crear_plantilla(sc, sn, codigo="P1")
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                crear_plantilla(sc, sn, codigo="P1")

    def test_varias_plantillas_para_la_misma_combinacion_si_el_codigo_difiere(self):
        sc = crear_sistema_contable()
        sn = crear_sistema_nomina()
        crear_plantilla(sc, sn, codigo="P1", tabla_prenomina="a2Prenomina")
        crear_plantilla(sc, sn, codigo="P2", tabla_prenomina="a2PrenominaQuincenal")
        self.assertEqual(PlantillaContable.objects.filter(sistema_contable=sc, sistema_nomina=sn).count(), 2)

    def test_mismo_codigo_en_otro_sistema_contable_si_se_permite(self):
        sc_usd = crear_sistema_contable("USD")
        sc_ves = crear_sistema_contable("VES")
        sn = crear_sistema_nomina()
        crear_plantilla(sc_usd, sn, codigo="P1")
        crear_plantilla(sc_ves, sn, codigo="P1")
        self.assertEqual(PlantillaContable.objects.count(), 2)

    def test_no_se_puede_borrar_sistema_contable_con_plantillas(self):
        from django.db.models import ProtectedError
        sc = crear_sistema_contable()
        sn = crear_sistema_nomina()
        crear_plantilla(sc, sn)
        with self.assertRaises(ProtectedError):
            sc.delete()

    def test_no_se_puede_borrar_sistema_nomina_con_plantillas(self):
        from django.db.models import ProtectedError
        sc = crear_sistema_contable()
        sn = crear_sistema_nomina()
        crear_plantilla(sc, sn)
        with self.assertRaises(ProtectedError):
            sn.delete()

    def test_str_incluye_el_sistema_de_nomina(self):
        # Las pantallas de historial colapsaron a una sola columna
        # `{{ corrida.plantilla }}`; si __str__ no incluye el sistema de
        # nómina, no hay forma de distinguir desde esa pantalla de qué
        # sistema de nómina vino la corrida.
        sc = crear_sistema_contable()
        sn = crear_sistema_nomina("EMPLEADOS")
        plantilla = crear_plantilla(sc, sn, codigo="P1")
        self.assertIn(str(sn), str(plantilla))
        self.assertIn("Nómina EMPLEADOS", str(plantilla))


class MapeoCuentaTests(TestCase):
    def test_mapeo_unico_por_plantilla_concepto_y_bucket(self):
        plantilla = crear_plantilla(crear_sistema_contable(), crear_sistema_nomina())
        MapeoCuenta.objects.create(
            plantilla=plantilla, concepto_codigo="001", concepto_descripcion="Sueldo",
            tipo_centro_costo="OPE", cuenta_contable_codigo="5101",
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                MapeoCuenta.objects.create(
                    plantilla=plantilla, concepto_codigo="001", concepto_descripcion="Sueldo",
                    tipo_centro_costo="OPE", cuenta_contable_codigo="5999",
                )

    def test_mismo_concepto_bucket_en_otra_plantilla_si_se_permite(self):
        sc = crear_sistema_contable()
        sn = crear_sistema_nomina()
        p1 = crear_plantilla(sc, sn, codigo="P1")
        p2 = crear_plantilla(sc, sn, codigo="P2")
        MapeoCuenta.objects.create(
            plantilla=p1, concepto_codigo="001", concepto_descripcion="Sueldo",
            tipo_centro_costo="OPE", cuenta_contable_codigo="5101",
        )
        MapeoCuenta.objects.create(
            plantilla=p2, concepto_codigo="001", concepto_descripcion="Sueldo",
            tipo_centro_costo="OPE", cuenta_contable_codigo="5102",
        )
        self.assertEqual(MapeoCuenta.objects.count(), 2)

    def test_borrar_plantilla_borra_sus_mapeos(self):
        plantilla = crear_plantilla(crear_sistema_contable(), crear_sistema_nomina())
        MapeoCuenta.objects.create(
            plantilla=plantilla, concepto_codigo="001", concepto_descripcion="Sueldo",
            tipo_centro_costo="OPE", cuenta_contable_codigo="5101",
        )
        plantilla.delete()
        self.assertEqual(MapeoCuenta.objects.count(), 0)


class ListarConceptosTests(TestCase):
    def test_solo_devuelve_asignaciones_y_deducciones(self):
        from pathlib import Path

        from cuentas.catalogo import listar_conceptos

        data_dir = str(Path(__file__).resolve().parents[1] / "DATA")
        conceptos = listar_conceptos(data_dir)
        self.assertTrue(conceptos)
        self.assertTrue(all({"codigo", "descripcion"} <= set(c.keys()) for c in conceptos))

        from dbisam.conexion import conectar
        conn = conectar(data_dir, "a2DATA")
        try:
            cur = conn.cursor()
            cur.execute("SELECT COUNT(*) FROM a2Concepto WHERE FCO_TIPO NOT IN (0, 1, 5)")
            hay_otros_tipos = cur.fetchone()[0] > 0
        finally:
            conn.close()
        if hay_otros_tipos:
            cur_codigos = {c["codigo"] for c in conceptos}
            conn = conectar(data_dir, "a2DATA")
            try:
                cur = conn.cursor()
                cur.execute("SELECT FCO_CODIGO FROM a2Concepto WHERE FCO_TIPO NOT IN (0, 1, 5)")
                excluidos = {fila[0] for fila in cur.fetchall()}
            finally:
                conn.close()
            self.assertEqual(cur_codigos & excluidos, set())


class PlantillaContableViewTests(TestCase):
    def setUp(self):
        from pathlib import Path
        self.data_dir = str(Path(__file__).resolve().parents[1] / "DATA")
        self.sc = SistemaContable.objects.create(
            codigo="USD", nombre="Contabilidad USD",
            ruta_carpeta_trabajo=self.data_dir, ruta_carpeta_exportacion=self.data_dir, dsn_odbc="a2DATA",
        )
        self.sn = crear_sistema_nomina()

    def _primera_cuenta(self):
        from cuentas.catalogo import listar_cuentas
        return next(c["codigo"] for c in listar_cuentas(self.data_dir) if c["seleccionable"])

    def test_crear_plantilla(self):
        respuesta = self.client.post(
            reverse("cuentas:plantilla_nuevo", args=[self.sc.pk]),
            {
                "sistema_nomina": self.sn.pk, "tabla_prenomina": "a2Prenomina", "codigo": "P1",
                "descripcion": "Plantilla principal", "cuenta_diferencia_codigo": self._primera_cuenta(),
                "activo": "on",
            },
        )
        self.assertEqual(respuesta.status_code, 302)
        self.assertTrue(PlantillaContable.objects.filter(sistema_contable=self.sc, codigo="P1").exists())

    def test_nombre_de_tabla_invalido_se_rechaza(self):
        respuesta = self.client.post(
            reverse("cuentas:plantilla_nuevo", args=[self.sc.pk]),
            {
                "sistema_nomina": self.sn.pk, "tabla_prenomina": "a2Prenomina; DROP TABLE x", "codigo": "P1",
                "cuenta_diferencia_codigo": self._primera_cuenta(), "activo": "on",
            },
        )
        self.assertEqual(respuesta.status_code, 200)
        self.assertTrue(respuesta.context["form"].errors.get("tabla_prenomina"))
        self.assertEqual(PlantillaContable.objects.count(), 0)

    def test_editar_plantilla(self):
        plantilla = crear_plantilla(self.sc, self.sn, codigo="P1")
        respuesta = self.client.post(
            reverse("cuentas:plantilla_editar", args=[self.sc.pk, plantilla.pk]),
            {
                "sistema_nomina": self.sn.pk, "tabla_prenomina": "a2Prenomina", "codigo": "P1",
                "descripcion": "Corregida", "cuenta_diferencia_codigo": self._primera_cuenta(), "activo": "on",
            },
        )
        self.assertEqual(respuesta.status_code, 302)
        plantilla.refresh_from_db()
        self.assertEqual(plantilla.descripcion, "Corregida")

    def test_codigo_duplicado_en_el_mismo_sistema_contable_es_error_de_formulario_no_500(self):
        crear_plantilla(self.sc, self.sn, codigo="P1")
        respuesta = self.client.post(
            reverse("cuentas:plantilla_nuevo", args=[self.sc.pk]),
            {
                "sistema_nomina": self.sn.pk, "tabla_prenomina": "a2Prenomina", "codigo": "P1",
                "descripcion": "Otra", "cuenta_diferencia_codigo": self._primera_cuenta(),
                "activo": "on",
            },
        )
        self.assertEqual(respuesta.status_code, 200)
        self.assertTrue(respuesta.context["form"].errors.get("codigo"))
        self.assertEqual(PlantillaContable.objects.filter(sistema_contable=self.sc, codigo="P1").count(), 1)

    def test_no_se_puede_editar_una_plantilla_de_otro_sistema_contable(self):
        otro = crear_sistema_contable("VES")
        plantilla = crear_plantilla(otro, self.sn, codigo="P1")
        respuesta = self.client.get(reverse("cuentas:plantilla_editar", args=[self.sc.pk, plantilla.pk]))
        self.assertEqual(respuesta.status_code, 404)

    def test_listado_enlaza_nuevo_y_editar(self):
        plantilla = crear_plantilla(self.sc, self.sn, codigo="P1")
        respuesta = self.client.get(reverse("cuentas:plantilla_lista", args=[self.sc.pk]))
        self.assertContains(respuesta, reverse("cuentas:plantilla_nuevo", args=[self.sc.pk]))
        self.assertContains(respuesta, reverse("cuentas:plantilla_editar", args=[self.sc.pk, plantilla.pk]))


class MapeoCuentaViewTests(TestCase):
    def setUp(self):
        from pathlib import Path
        self.data_dir = str(Path(__file__).resolve().parents[1] / "DATA")
        self.sc = SistemaContable.objects.create(
            codigo="USD", nombre="Contabilidad USD",
            ruta_carpeta_trabajo=self.data_dir, ruta_carpeta_exportacion=self.data_dir, dsn_odbc="a2DATA",
        )
        self.sn = SistemaNomina.objects.create(
            codigo="EMP", nombre="Empleados", ruta_carpeta_trabajo=self.data_dir, dsn_odbc="a2DATA",
        )
        self.plantilla = crear_plantilla(self.sc, self.sn, codigo="P1")

    def _primer_concepto(self):
        from cuentas.catalogo import listar_conceptos
        return listar_conceptos(self.data_dir)[0]["codigo"]

    def _primera_cuenta(self):
        from cuentas.catalogo import listar_cuentas
        return next(c["codigo"] for c in listar_cuentas(self.data_dir) if c["seleccionable"])

    def test_crear_mapeo_elige_concepto_y_cuenta_del_catalogo(self):
        respuesta = self.client.post(
            reverse("cuentas:mapeo_nuevo", args=[self.sc.pk, self.plantilla.pk]),
            {
                "concepto_codigo": self._primer_concepto(), "concepto_descripcion": "x",
                "cuenta_OPE": self._primera_cuenta(),
            },
        )
        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(MapeoCuenta.objects.filter(plantilla=self.plantilla).count(), 1)

    def test_crear_mapeo_con_varios_centros_de_costo_a_la_vez(self):
        # El pedido del usuario: desde la pantalla de creación, fijar más de
        # un centro de costo para el mismo concepto en un solo envío -- cada
        # centro queda a su criterio, no obligado a completarlos todos.
        from cuentas.catalogo import listar_cuentas
        cuentas = [c["codigo"] for c in listar_cuentas(self.data_dir) if c["seleccionable"]]
        respuesta = self.client.post(
            reverse("cuentas:mapeo_nuevo", args=[self.sc.pk, self.plantilla.pk]),
            {
                "concepto_codigo": self._primer_concepto(), "concepto_descripcion": "x",
                "cuenta_OPE": cuentas[0], "cuenta_ADM": cuentas[1],
            },
        )
        self.assertEqual(respuesta.status_code, 302)
        mapeos = MapeoCuenta.objects.filter(plantilla=self.plantilla).order_by("tipo_centro_costo")
        self.assertEqual(list(mapeos.values_list("tipo_centro_costo", "cuenta_contable_codigo")), [
            ("ADM", cuentas[1]), ("OPE", cuentas[0]),
        ])

    def test_crear_mapeo_sin_ningun_centro_de_costo_es_error_de_formulario(self):
        respuesta = self.client.post(
            reverse("cuentas:mapeo_nuevo", args=[self.sc.pk, self.plantilla.pk]),
            {"concepto_codigo": self._primer_concepto(), "concepto_descripcion": "x"},
        )
        self.assertEqual(respuesta.status_code, 200)
        self.assertTrue(respuesta.context["form"].errors)
        self.assertEqual(MapeoCuenta.objects.filter(plantilla=self.plantilla).count(), 0)

    def test_crear_mapeo_actualiza_un_centro_ya_configurado_en_vez_de_duplicarlo(self):
        from cuentas.catalogo import listar_cuentas
        cuentas = [c["codigo"] for c in listar_cuentas(self.data_dir) if c["seleccionable"]]
        concepto = self._primer_concepto()
        MapeoCuenta.objects.create(
            plantilla=self.plantilla, concepto_codigo=concepto, concepto_descripcion="x",
            tipo_centro_costo="OPE", cuenta_contable_codigo=cuentas[0],
        )
        respuesta = self.client.post(
            reverse("cuentas:mapeo_nuevo", args=[self.sc.pk, self.plantilla.pk]),
            {
                "concepto_codigo": concepto, "concepto_descripcion": "x",
                "cuenta_OPE": cuentas[1], "cuenta_ADM": cuentas[0],
            },
        )
        self.assertEqual(respuesta.status_code, 302)
        mapeos = MapeoCuenta.objects.filter(plantilla=self.plantilla, concepto_codigo=concepto)
        self.assertEqual(mapeos.count(), 2)
        self.assertEqual(mapeos.get(tipo_centro_costo="OPE").cuenta_contable_codigo, cuentas[1])

    def test_carpeta_de_datos_inaccesible_muestra_pagina_explicativa_no_500(self):
        self.sn.ruta_carpeta_trabajo = r"\\servidor-inexistente\recurso\DATA"
        self.sn.save()
        respuesta = self.client.get(reverse("cuentas:mapeo_nuevo", args=[self.sc.pk, self.plantilla.pk]))
        self.assertEqual(respuesta.status_code, 503)
        self.assertContains(respuesta, "No se pudieron leer los datos", status_code=503)

    def test_pantalla_nueva_precarga_los_mapeos_ya_configurados_de_la_plantilla(self):
        concepto = self._primer_concepto()
        MapeoCuenta.objects.create(
            plantilla=self.plantilla, concepto_codigo=concepto, concepto_descripcion="x",
            tipo_centro_costo="OPE", cuenta_contable_codigo="5101", cuenta_contable_descripcion="Gastos Operarios",
        )
        respuesta = self.client.get(reverse("cuentas:mapeo_nuevo", args=[self.sc.pk, self.plantilla.pk]))
        self.assertContains(respuesta, '"5101"')
        self.assertContains(respuesta, '"OPE"')

    def test_editar_mapeo_cambia_la_cuenta(self):
        from cuentas.catalogo import listar_cuentas
        cuentas = [c["codigo"] for c in listar_cuentas(self.data_dir) if c["seleccionable"]]
        mapeo = MapeoCuenta.objects.create(
            plantilla=self.plantilla, concepto_codigo=self._primer_concepto(), concepto_descripcion="x",
            tipo_centro_costo="OPE", cuenta_contable_codigo=cuentas[0],
        )
        respuesta = self.client.post(
            reverse("cuentas:mapeo_editar", args=[self.sc.pk, self.plantilla.pk, mapeo.pk]),
            {
                "concepto_codigo": mapeo.concepto_codigo, "concepto_descripcion": "x", "tipo_centro_costo": "OPE",
                "cuenta_contable_codigo": cuentas[1], "activo": "on",
            },
        )
        self.assertEqual(respuesta.status_code, 302)
        mapeo.refresh_from_db()
        self.assertEqual(mapeo.cuenta_contable_codigo, cuentas[1])

    def test_eliminar_mapeo(self):
        mapeo = MapeoCuenta.objects.create(
            plantilla=self.plantilla, concepto_codigo=self._primer_concepto(), concepto_descripcion="x",
            tipo_centro_costo="OPE", cuenta_contable_codigo="5101",
        )
        respuesta = self.client.post(reverse("cuentas:mapeo_eliminar", args=[self.sc.pk, self.plantilla.pk, mapeo.pk]))
        self.assertRedirects(respuesta, reverse("cuentas:mapeo_lista", args=[self.sc.pk, self.plantilla.pk]))
        self.assertFalse(MapeoCuenta.objects.filter(pk=mapeo.pk).exists())

    def test_eliminar_el_ultimo_centro_de_costo_hace_que_el_concepto_desaparezca_de_la_lista(self):
        mapeo = MapeoCuenta.objects.create(
            plantilla=self.plantilla, concepto_codigo=self._primer_concepto(), concepto_descripcion="SUELDO",
            tipo_centro_costo="OPE", cuenta_contable_codigo="5101",
        )
        self.client.post(reverse("cuentas:mapeo_eliminar", args=[self.sc.pk, self.plantilla.pk, mapeo.pk]))
        respuesta = self.client.get(reverse("cuentas:mapeo_lista", args=[self.sc.pk, self.plantilla.pk]))
        self.assertContains(respuesta, "No hay mapeos configurados para esta plantilla.")

    def test_no_se_puede_eliminar_un_mapeo_de_otra_plantilla(self):
        otra_plantilla = crear_plantilla(self.sc, self.sn, codigo="P3")
        mapeo = MapeoCuenta.objects.create(
            plantilla=otra_plantilla, concepto_codigo=self._primer_concepto(), concepto_descripcion="x",
            tipo_centro_costo="OPE", cuenta_contable_codigo="5101",
        )
        respuesta = self.client.post(reverse("cuentas:mapeo_eliminar", args=[self.sc.pk, self.plantilla.pk, mapeo.pk]))
        self.assertEqual(respuesta.status_code, 404)
        self.assertTrue(MapeoCuenta.objects.filter(pk=mapeo.pk).exists())

    def test_no_se_puede_editar_un_mapeo_de_otra_plantilla(self):
        otra_plantilla = crear_plantilla(self.sc, self.sn, codigo="P2")
        mapeo = MapeoCuenta.objects.create(
            plantilla=otra_plantilla, concepto_codigo=self._primer_concepto(), concepto_descripcion="x",
            tipo_centro_costo="OPE", cuenta_contable_codigo="5101",
        )
        respuesta = self.client.get(reverse("cuentas:mapeo_editar", args=[self.sc.pk, self.plantilla.pk, mapeo.pk]))
        self.assertEqual(respuesta.status_code, 404)

    def test_listado_enlaza_nuevo_y_editar(self):
        mapeo = MapeoCuenta.objects.create(
            plantilla=self.plantilla, concepto_codigo=self._primer_concepto(), concepto_descripcion="x",
            tipo_centro_costo="OPE", cuenta_contable_codigo="5101",
        )
        respuesta = self.client.get(reverse("cuentas:mapeo_lista", args=[self.sc.pk, self.plantilla.pk]))
        self.assertContains(respuesta, reverse("cuentas:mapeo_nuevo", args=[self.sc.pk, self.plantilla.pk]))
        self.assertContains(respuesta, reverse("cuentas:mapeo_editar", args=[self.sc.pk, self.plantilla.pk, mapeo.pk]))

    def test_listado_expone_sistema_contable_en_el_contexto_para_el_breadcrumb(self):
        # No se puede usar assertContains(respuesta, str(self.sc)) a secas: el
        # propio PlantillaContable.__str__ ya incluye str(sistema_contable)
        # ("P1 (Contabilidad USD)"), y como la página también muestra
        # `{{ plantilla }}`, ese substring aparecería en la respuesta aun si
        # MapeoCuentaListView nunca metiera `sistema_contable` en el contexto
        # (es decir, un falso positivo que no habría detectado la regresión
        # real: `<a>&larr; {{ sistema_contable }}</a>` renderizando vacío).
        # Se verifica el contexto directamente, que es lo que de verdad falla.
        respuesta = self.client.get(reverse("cuentas:mapeo_lista", args=[self.sc.pk, self.plantilla.pk]))
        self.assertEqual(respuesta.context["sistema_contable"], self.sc)

    def test_formulario_conecta_el_buscador_de_conceptos_al_campo_oculto_de_descripcion(self):
        # El backend por sí solo no puede probar que el JS del navegador real
        # (buscador-conceptos.js) escriba concepto_descripcion al elegir un
        # concepto — eso requeriría un navegador. Lo que sí podemos verificar
        # aquí es que el HTML servido deja el cableado listo para que lo haga:
        # el contenedor del buscador debe apuntar, vía data-campo-oculto-
        # descripcion, al id real del input oculto que el ModelForm renderiza
        # para concepto_descripcion.
        respuesta = self.client.get(reverse("cuentas:mapeo_nuevo", args=[self.sc.pk, self.plantilla.pk]))
        self.assertContains(respuesta, 'data-campo-oculto-descripcion="id_concepto_descripcion"')
        self.assertContains(respuesta, 'id="id_concepto_descripcion"')

    def test_crear_mapeo_guarda_la_descripcion_real_del_concepto_elegido(self):
        # Reproduce exactamente lo que el buscador-conceptos.js real escribe en
        # los dos campos ocultos al elegir un concepto (código Y descripción
        # del catálogo) — a diferencia de los otros tests de esta clase, que
        # hardcodean "x" y por eso no habrían detectado que el campo quedara
        # vacío si el widget no lo escribiera.
        from cuentas.catalogo import listar_conceptos
        concepto = listar_conceptos(self.data_dir)[0]
        respuesta = self.client.post(
            reverse("cuentas:mapeo_nuevo", args=[self.sc.pk, self.plantilla.pk]),
            {
                "concepto_codigo": concepto["codigo"], "concepto_descripcion": concepto["descripcion"],
                "cuenta_OPE": self._primera_cuenta(),
            },
        )
        self.assertEqual(respuesta.status_code, 302)
        mapeo = MapeoCuenta.objects.get(plantilla=self.plantilla, concepto_codigo=concepto["codigo"])
        self.assertEqual(mapeo.concepto_descripcion, concepto["descripcion"])
        self.assertNotEqual(mapeo.concepto_descripcion, "")
