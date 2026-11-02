// Contrae/expande el riel lateral y recuerda el estado elegido entre
// visitas (conveniencia por navegador, no crítica: si localStorage no está
// disponible -navegación privada, almacenamiento bloqueado- simplemente se
// usa el estado por defecto, sin romper nada).
document.addEventListener("DOMContentLoaded", function () {
  var sidebar = document.getElementById("appSidebar");
  var boton = document.getElementById("btnColapsarSidebar");
  if (!sidebar || !boton) {
    return;
  }

  var CLAVE_ALMACENAMIENTO = "a2nomina.sidebarContraida";

  function aplicar(contraida) {
    sidebar.classList.toggle("is-collapsed", contraida);
    boton.setAttribute("aria-expanded", contraida ? "false" : "true");
  }

  var guardada = null;
  try {
    guardada = window.localStorage.getItem(CLAVE_ALMACENAMIENTO);
  } catch (error) {
    guardada = null;
  }
  aplicar(guardada === "1");

  boton.addEventListener("click", function () {
    var contraida = !sidebar.classList.contains("is-collapsed");
    aplicar(contraida);
    try {
      window.localStorage.setItem(CLAVE_ALMACENAMIENTO, contraida ? "1" : "0");
    } catch (error) {
      // Nada que hacer: la preferencia simplemente no persiste esta vez.
    }
  });

  // Secciones desplegables del menú (Proceso / Configuración): cada una
  // recuerda si el usuario la cerró, igual que el riel completo arriba.
  var secciones = sidebar.querySelectorAll(".app-sidebar-section");
  secciones.forEach(function (seccion) {
    var nombre = seccion.getAttribute("data-seccion");
    var boton = seccion.querySelector(".app-sidebar-section-toggle");
    if (!nombre || !boton) {
      return;
    }
    var clave = "a2nomina.sidebarSeccion." + nombre;

    function aplicarCerrada(cerrada) {
      seccion.classList.toggle("is-closed", cerrada);
      boton.setAttribute("aria-expanded", cerrada ? "false" : "true");
    }

    var guardada = null;
    try {
      guardada = window.localStorage.getItem(clave);
    } catch (error) {
      guardada = null;
    }
    aplicarCerrada(guardada === "1");

    boton.addEventListener("click", function () {
      var cerrada = !seccion.classList.contains("is-closed");
      aplicarCerrada(cerrada);
      try {
        window.localStorage.setItem(clave, cerrada ? "1" : "0");
      } catch (error) {
        // Nada que hacer: la preferencia simplemente no persiste esta vez.
      }
    });
  });
});
