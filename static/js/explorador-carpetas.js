// Agrega un botón "Elegir carpeta…" junto a cada campo de ruta de carpeta
// (detectado por el nombre del input, sin tocar cómo cada formulario se
// renderiza) y lo conecta con el modal del explorador de carpetas del
// SERVIDOR: un navegador no puede abrir el selector nativo del sistema
// operativo y devolver una ruta de archivo real (restricción de seguridad de
// todos los navegadores), así que el propio servidor -que sí tiene acceso al
// disco- lista los directorios para elegir uno. La escritura manual de la
// ruta sigue funcionando igual, el botón es un atajo adicional.
//
// Interacción dentro del modal, igual que el diálogo "Seleccionar carpeta" de
// Windows: clic simple en una fila de la lista la selecciona (resaltada);
// doble clic, o clic en una miga de la barra de direcciones / unidad del
// panel izquierdo / botón "Subir", navega de inmediato. "Usar esta carpeta"
// usa la fila seleccionada si hay una, o la carpeta que se está mostrando si
// no se seleccionó ninguna.
document.addEventListener("DOMContentLoaded", function () {
  var modalEl = document.getElementById("modalExplorador");
  if (!modalEl || typeof bootstrap === "undefined") {
    return;
  }

  var modal = new bootstrap.Modal(modalEl);
  var contenido = document.getElementById("explorador-contenido");
  var btnUsar = document.getElementById("btn-usar-carpeta");
  var inputObjetivo = null;
  var rutaSeleccionada = null;

  function rutaMostrada() {
    var marcador = contenido.querySelector("[data-ruta-actual]");
    return marcador ? marcador.dataset.rutaActual : "";
  }

  function cargar(ruta) {
    rutaSeleccionada = null;
    fetch("/configuracion/explorar-carpetas/?ruta=" + encodeURIComponent(ruta || ""))
      .then(function (respuesta) { return respuesta.text(); })
      .then(function (html) { contenido.innerHTML = html; });
  }

  function abrirPara(input) {
    inputObjetivo = input;
    cargar(input.value);
    modal.show();
  }

  // Un botón por cada input cuyo "name" incluya "ruta_carpeta" — cubre los
  // tres campos de ruta de SistemaNomina/SistemaContable sin necesitar tres
  // widgets distintos ni tocar los formularios de Python.
  document.querySelectorAll('input[name*="ruta_carpeta"]').forEach(function (input) {
    var boton = document.createElement("button");
    boton.type = "button";
    boton.className = "btn btn-outline-secondary btn-sm mt-1";
    boton.textContent = "Elegir carpeta…";
    boton.addEventListener("click", function () {
      abrirPara(input);
    });
    input.insertAdjacentElement("afterend", boton);
  });

  // Clic simple: navegar de inmediato (migas, unidades, botón "Subir") o
  // seleccionar sin entrar (filas de la lista principal).
  contenido.addEventListener("click", function (evento) {
    var navegable = evento.target.closest(".explorador-ir");
    if (navegable) {
      cargar(navegable.dataset.ruta);
      return;
    }
    var fila = evento.target.closest(".explorador-fila");
    if (fila) {
      contenido.querySelectorAll(".explorador-fila.is-seleccionada").forEach(function (f) {
        f.classList.remove("is-seleccionada");
      });
      fila.classList.add("is-seleccionada");
      rutaSeleccionada = fila.dataset.ruta;
      return;
    }
    if (evento.target.id === "btn-ir-ruta") {
      var manual = contenido.querySelector("#explorador-ruta-manual");
      if (manual) {
        cargar(manual.value);
      }
    }
  });

  // Doble clic en una fila de la lista: entrar a esa carpeta.
  contenido.addEventListener("dblclick", function (evento) {
    var fila = evento.target.closest(".explorador-fila");
    if (fila) {
      cargar(fila.dataset.ruta);
    }
  });

  // Ir también al presionar Enter en el campo de ruta manual del explorador.
  contenido.addEventListener("keydown", function (evento) {
    if (evento.key === "Enter" && evento.target.id === "explorador-ruta-manual") {
      evento.preventDefault();
      cargar(evento.target.value);
    }
  });

  btnUsar.addEventListener("click", function () {
    if (inputObjetivo) {
      inputObjetivo.value = rutaSeleccionada || rutaMostrada();
    }
    modal.hide();
  });
});
