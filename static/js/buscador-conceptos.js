// Buscador de conceptos de nómina: filtra en el cliente el catálogo ya
// embebido en la página (vía json_script), sin llamadas al servidor.
// Busca por código o por nombre; una búsqueda de varias palabras exige que
// TODAS aparezcan en el texto (código + descripción), sin importar el orden
// (ej: "gasto operario" encuentra "Gastos de Operarios" y "Operarios - Gasto").
document.addEventListener("DOMContentLoaded", function () {
  document.querySelectorAll("[data-buscador-conceptos]").forEach(function (contenedor) {
    var catalogoEl = document.getElementById(contenedor.dataset.buscadorConceptos);
    var campoOculto = document.getElementById(contenedor.dataset.campoOculto);
    // Opcional: un segundo campo oculto donde guardar la descripción del
    // concepto elegido (cuando, a diferencia de la cuenta contable, la
    // descripción SÍ se persiste — ver MapeoCuenta.concepto_descripcion).
    var campoOcultoDescripcion = contenedor.dataset.campoOcultoDescripcion
      ? document.getElementById(contenedor.dataset.campoOcultoDescripcion)
      : null;
    var entrada = contenedor.querySelector("input[type=text]");
    var listaResultados = contenedor.querySelector(".buscador-resultados");

    if (!catalogoEl || !campoOculto || !entrada || !listaResultados) {
      return;
    }

    var catalogo = JSON.parse(catalogoEl.textContent);

    function textoVisible(concepto) {
      return concepto.codigo + " — " + concepto.descripcion;
    }

    function ocultarResultados() {
      listaResultados.classList.add("d-none");
      listaResultados.innerHTML = "";
    }

    function seleccionar(concepto) {
      campoOculto.value = concepto.codigo;
      if (campoOcultoDescripcion) {
        campoOcultoDescripcion.value = concepto.descripcion;
      }
      entrada.value = textoVisible(concepto);
      ocultarResultados();
      // Permite que otro script en la página reaccione a la elección (ej:
      // precargar las cuentas ya configuradas para ese concepto — ver
      // plantilla_mapeo_form_nuevo.html). No rompe páginas que no escuchan
      // este evento.
      contenedor.dispatchEvent(new CustomEvent("concepto-seleccionado", { detail: concepto }));
    }

    function buscar() {
      var palabras = entrada.value.toLowerCase().trim().split(/\s+/).filter(Boolean);
      if (palabras.length === 0) {
        ocultarResultados();
        return;
      }
      var resultados = catalogo.filter(function (concepto) {
        var texto = (concepto.codigo + " " + concepto.descripcion).toLowerCase();
        return palabras.every(function (palabra) {
          return texto.indexOf(palabra) !== -1;
        });
      });
      listaResultados.innerHTML = "";
      if (resultados.length === 0) {
        var vacio = document.createElement("div");
        vacio.className = "list-group-item text-body-secondary";
        vacio.textContent = "Sin resultados";
        listaResultados.appendChild(vacio);
      } else {
        resultados.slice(0, 30).forEach(function (concepto) {
          var item = document.createElement("button");
          item.type = "button";
          item.className = "list-group-item list-group-item-action";
          item.textContent = textoVisible(concepto);
          item.addEventListener("click", function () {
            seleccionar(concepto);
          });
          listaResultados.appendChild(item);
        });
      }
      listaResultados.classList.remove("d-none");
    }

    // Mostrar el concepto ya seleccionado (edición) o la lista completa al
    // enfocar un campo vacío (creación).
    if (campoOculto.value) {
      var actual = catalogo.filter(function (c) { return c.codigo === campoOculto.value; })[0];
      if (actual) {
        entrada.value = textoVisible(actual);
      }
    }

    entrada.addEventListener("input", function () {
      // Mientras el texto no coincida con una selección confirmada, el valor
      // real queda vacío: así no se puede grabar "a medio escribir".
      campoOculto.value = "";
      buscar();
    });

    entrada.addEventListener("focus", function () {
      // Selecciona el texto actual (si lo hay) para que escribir lo reemplace
      // de una vez, en lugar de buscar con el texto completo "codigo — nombre"
      // que acaba de mostrarse tras una edición previa.
      entrada.select();
    });

    document.addEventListener("click", function (evento) {
      if (!contenedor.contains(evento.target)) {
        ocultarResultados();
      }
    });
  });
});
