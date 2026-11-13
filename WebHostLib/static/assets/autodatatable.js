window.addEventListener('load', () => {
  let tables = $(".autodatatable").DataTable({
        "paging": false,
        "ordering": true,
        "info": false,
        "dom": "t",
        "stateSave": true,
        "language": {
            "emptyTable": "Aucune donnée disponible dans le tableau",
            "zeroRecords": "Aucun résultat trouvé",
        },
    });
  console.log(tables);
});
