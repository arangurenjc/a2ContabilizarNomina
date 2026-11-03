// Fuente, tamaño de letra y espacio entre líneas al imprimir. Inyecta una
// regla @media print con !important en la propia página (no depende del CSS
// estático, que el navegador puede tener en caché, ni de la especificidad de
// otras reglas). La elección se recuerda por navegador; por defecto
// Arial 9 pt con espaciado compacto.
document.addEventListener("DOMContentLoaded", function () {
  var CLAVE_FUENTE = "a2nomina.fuenteImpresion";
  var CLAVE_TAMANO = "a2nomina.tamanoLetraImpresion9";
  var CLAVE_ESPACIO = "a2nomina.espaciadoImpresion";
  var selFuente = document.getElementById("fuente-impresion");
  var selTamano = document.getElementById("tamano-letra-impresion");
  var selEspacio = document.getElementById("espaciado-impresion");

  // Interlineado del texto y relleno vertical de las celdas de la tabla.
  var ESPACIADOS = {
    minimo: { linea: "1", relleno: "0" },
    compacto: { linea: "1.15", relleno: "0.05rem" },
    normal: { linea: "1.3", relleno: "0.15rem" },
    amplio: { linea: "1.5", relleno: "0.3rem" }
  };

  function leer(clave, porDefecto) {
    try { return window.localStorage.getItem(clave) || porDefecto; } catch (e) { return porDefecto; }
  }
  function guardar(clave, valor) {
    try { window.localStorage.setItem(clave, valor); } catch (e) {}
  }

  var estilo = document.createElement("style");
  estilo.id = "estilo-impresion";
  document.head.appendChild(estilo);

  function aplicar(fuente, tamano, espacio) {
    var esp = ESPACIADOS[espacio] || ESPACIADOS.compacto;
    estilo.textContent =
      "@media print {" +
      " body, .app-content, .app-content *:not(h1):not(img):not(svg):not(path) {" +
      "  font-family: " + fuente + ", sans-serif !important;" +
      "  font-size: " + tamano + "pt !important;" +
      "  line-height: " + esp.linea + " !important; }" +
      " .app-content h1 { font-family: " + fuente + ", sans-serif !important;" +
      "  font-size: " + (Number(tamano) + 3) + "pt !important;" +
      "  line-height: " + esp.linea + " !important; }" +
      " .table-ledger th, .table-ledger td {" +
      "  padding-top: " + esp.relleno + " !important;" +
      "  padding-bottom: " + esp.relleno + " !important; }" +
      "}";
  }

  var fuente = leer(CLAVE_FUENTE, "Arial");
  var tamano = leer(CLAVE_TAMANO, "9");
  var espacio = leer(CLAVE_ESPACIO, "compacto");
  if (selFuente) { selFuente.value = fuente; fuente = selFuente.value || "Arial"; }
  if (selTamano) { selTamano.value = tamano; tamano = selTamano.value || "9"; }
  if (selEspacio) { selEspacio.value = espacio; espacio = selEspacio.value || "compacto"; }
  aplicar(fuente, tamano, espacio);

  if (selFuente) {
    selFuente.addEventListener("change", function () {
      fuente = selFuente.value; guardar(CLAVE_FUENTE, fuente); aplicar(fuente, tamano, espacio);
    });
  }
  if (selTamano) {
    selTamano.addEventListener("change", function () {
      tamano = selTamano.value; guardar(CLAVE_TAMANO, tamano); aplicar(fuente, tamano, espacio);
    });
  }
  if (selEspacio) {
    selEspacio.addEventListener("change", function () {
      espacio = selEspacio.value; guardar(CLAVE_ESPACIO, espacio); aplicar(fuente, tamano, espacio);
    });
  }
});
