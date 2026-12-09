// En "Ver preliminar", el select de Plantilla Contable solo muestra las
// plantillas que coinciden con el Sistema Contable y el Sistema de Nómina
// elegidos: las opciones ya traen ambos en `data-sistema-contable` y
// `data-sistema-nomina`, así que se filtra en el cliente sin ir al servidor.
// (El servidor vuelve a validar la coincidencia en PreliminarForm.clean.)
document.addEventListener("DOMContentLoaded", function () {
  var selectContable = document.getElementById("id_sistema_contable");
  var selectNomina = document.getElementById("id_sistema_nomina");
  var selectPlantilla = document.getElementById("id_plantilla");
  if (!selectContable || !selectNomina || !selectPlantilla) {
    return;
  }

  function filtrar() {
    var contable = selectContable.value;
    var nomina = selectNomina.value;
    var seleccionValida = false;
    Array.prototype.forEach.call(selectPlantilla.options, function (opcion) {
      if (!opcion.value) {
        return;
      }
      var coincide =
        (!contable || opcion.dataset.sistemaContable === contable) &&
        (!nomina || opcion.dataset.sistemaNomina === nomina);
      opcion.hidden = !coincide;
      opcion.disabled = !coincide;
      if (coincide && opcion.selected) {
        seleccionValida = true;
      }
    });
    if (!seleccionValida) {
      selectPlantilla.value = "";
    }
  }

  var campoTasa = document.getElementById("campo-tasa-nomina");
  var tasa = document.getElementById("id_tasa_aplicada_nomina");
  var boton = document.getElementById("btn-ver-preliminar");

  function actualizarTasa() {
    var aplica =
      selectContable.selectedOptions[0]?.dataset.codigo === campoTasa.dataset.codigoContable &&
      selectNomina.selectedOptions[0]?.dataset.codigo === campoTasa.dataset.codigoNomina;
    campoTasa.hidden = !aplica;
    tasa.disabled = !aplica;
    tasa.required = aplica;
    var valor = tasa.value.trim();
    var valida = /^[0-9]{1,12}(?:[.,][0-9]{1,6})?$/.test(valor) && /[1-9]/.test(valor);
    tasa.setCustomValidity(aplica && !valida ? "Ingrese una tasa válida de hasta 6 decimales." : "");
    boton.disabled = aplica && !valida;
  }

  function actualizarFormulario() {
    filtrar();
    actualizarTasa();
  }

  selectContable.addEventListener("change", actualizarFormulario);
  selectNomina.addEventListener("change", actualizarFormulario);
  tasa.addEventListener("input", actualizarTasa);
  actualizarFormulario();
});
