// Buscador de cuentas contables: filtra en el cliente el catálogo ya
// embebido en la página (vía json_script), sin llamadas al servidor.
// Busca por código o por nombre; una búsqueda de varias palabras exige que
// TODAS aparezcan en el texto (código + descripción), sin importar el orden
// (ej: "gasto operario" encuentra "Gastos de Operarios" y "Operarios - Gasto").
document.addEventListener("DOMContentLoaded", function () {
  document.querySelectorAll("[data-buscador-cuentas]").forEach(function (contenedor) {
    var catalogoEl = document.getElementById(contenedor.dataset.buscadorCuentas);
    var campoOculto = document.getElementById(contenedor.dataset.campoOculto);
    var entrada = contenedor.querySelector("input[type=text]");
    var listaResultados = contenedor.querySelector(".buscador-resultados");

    if (!catalogoEl || !campoOculto || !entrada || !listaResultados) {
      return;
    }

    var catalogo = JSON.parse(catalogoEl.textContent);

    function textoVisible(cuenta) {
      return cuenta.codigo + " — " + cuenta.descripcion;
    }

    function ocultarResultados() {
      listaResultados.classList.add("d-none");
      listaResultados.innerHTML = "";
    }

    function seleccionar(cuenta) {
      campoOculto.value = cuenta.codigo;
      entrada.value = textoVisible(cuenta);
      ocultarResultados();
    }

    function buscar() {
      var palabras = entrada.value.toLowerCase().trim().split(/\s+/).filter(Boolean);
      if (palabras.length === 0) {
        ocultarResultados();
        return;
      }
      var resultados = catalogo.filter(function (cuenta) {
        var texto = (cuenta.codigo + " " + cuenta.descripcion).toLowerCase();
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
        resultados.slice(0, 30).forEach(function (cuenta) {
          // Las cuentas de nivel 1-5 (de mayor/agrupadoras, `seleccionable`
          // falso) se muestran para dar contexto de la jerarquía, pero no se
          // pueden elegir: solo las de nivel 6 (la columna MOVIMIENTO del
          // plan de cuentas) reciben asientos directamente.
          var item = document.createElement("button");
          item.type = "button";
          item.textContent = textoVisible(cuenta);
          if (cuenta.seleccionable) {
            item.className = "list-group-item list-group-item-action";
            item.addEventListener("click", function () {
              seleccionar(cuenta);
            });
          } else {
            item.disabled = true;
            item.className = "list-group-item cuenta-no-seleccionable";
            item.title = "Cuenta de nivel superior: no puede recibir asientos directamente";
          }
          listaResultados.appendChild(item);
        });
      }
      listaResultados.classList.remove("d-none");
    }

    // Mostrar la cuenta ya seleccionada (edición) o la lista completa al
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
