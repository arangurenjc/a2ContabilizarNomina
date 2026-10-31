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
});
