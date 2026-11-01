// En "Ver preliminar", el select de Plantilla Contable solo tiene sentido
// filtrado por el Sistema de Nómina elegido: las opciones ya traen su
// sistema de nómina en `data-sistema-nomina`, así que no hace falta ir al
// servidor -- se oculta/muestra en el cliente.
document.addEventListener("DOMContentLoaded", function () {
  var selectNomina = document.getElementById("id_sistema_nomina");
  var selectPlantilla = document.getElementById("id_plantilla");
  if (!selectNomina || !selectPlantilla) {
    return;
  }

  function filtrar() {
    var nominaElegida = selectNomina.value;
    var opcionSeleccionadaValida = false;
    Array.prototype.forEach.call(selectPlantilla.options, function (opcion) {
      if (!opcion.value) {
        return;
      }
      var coincide = !nominaElegida || opcion.dataset.sistemaNomina === nominaElegida;
      opcion.hidden = !coincide;
      if (coincide && opcion.selected) {
        opcionSeleccionadaValida = true;
      }
    });
    if (!opcionSeleccionadaValida) {
      selectPlantilla.value = "";
    }
  }

  selectNomina.addEventListener("change", filtrar);
  filtrar();
});
