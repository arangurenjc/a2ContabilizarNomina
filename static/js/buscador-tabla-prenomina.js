document.addEventListener("DOMContentLoaded", function () {
  var boton = document.getElementById("btn-buscar-tabla-prenomina");
  var modalEl = document.getElementById("modalTablaPrenomina");
  if (!boton || !modalEl || typeof bootstrap === "undefined") {
    return;
  }
  var modal = new bootstrap.Modal(modalEl);
  var contenido = document.getElementById("tablaPrenominaContenido");
  var inputTabla = document.getElementById("id_tabla_prenomina");
  var selectNomina = document.getElementById("id_sistema_nomina");

  boton.addEventListener("click", function () {
    if (!selectNomina.value) {
      contenido.innerHTML = "";
      contenido.textContent = "Elige primero un sistema de nómina.";
      modal.show();
      return;
    }
    contenido.innerHTML = "Buscando…";
    fetch("/configuracion/listar-tablas-prenomina/?sistema_nomina_id=" + encodeURIComponent(selectNomina.value))
      .then(function (respuesta) { return respuesta.json(); })
      .then(function (datos) {
        contenido.innerHTML = "";
        if (datos.tablas.length === 0) {
          contenido.textContent = "No se encontraron tablas con \"prenomina\" en el nombre.";
          return;
        }
        datos.tablas.forEach(function (nombre) {
          var item = document.createElement("button");
          item.type = "button";
          item.className = "list-group-item list-group-item-action";
          item.textContent = nombre;
          item.addEventListener("click", function () {
            inputTabla.value = nombre;
            modal.hide();
          });
          contenido.appendChild(item);
        });
      })
      .catch(function () {
        contenido.innerHTML = "";
        contenido.textContent = "No se pudo buscar tablas — intenta de nuevo.";
      });
    modal.show();
  });
});
