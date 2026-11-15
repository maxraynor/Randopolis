(() => {
    "use strict";

    const wrapper = document.getElementById("tracker-wrapper");
    const tableElement = document.getElementById("checks-table");
    const searchBox = document.getElementById("search");
    const status = document.getElementById("sphere-tracker-status");
    if (!wrapper || !tableElement || !searchBox || !status) {
        return;
    }
    if (!window.jQuery?.fn?.DataTable) {
        status.textContent = "Le tableau interactif n’a pas pu être chargé. Vérifiez votre connexion puis actualisez la page.";
        return;
    }

    const dataUrl = wrapper.dataset.dataUrl;
    const refreshInterval = Number.parseInt(wrapper.dataset.refreshInterval, 10) || 60000;
    const retryInterval = 10000;
    let etag = null;
    let refreshTimer = null;
    let refreshing = false;
    let loaded = false;
    let searchTimer = null;
    let lastSuccessStatus = "";

    const table = $(tableElement).DataTable({
        paging: true,
        pageLength: 50,
        lengthMenu: [50, 100, 200, 500],
        info: true,
        searching: true,
        deferRender: true,
        dom: '<"sphere-pagination"lip>t',
        autoWidth: false,
        order: [[0, "asc"], [4, "asc"]],
        columnDefs: [
            { targets: 0, type: "num" },
            { targets: "_all", render: $.fn.dataTable.render.text() },
        ],
        language: {
            lengthMenu: "_MENU_ éléments par page",
            emptyTable: "Aucun emplacement découvert à afficher.",
            zeroRecords: "Aucun résultat trouvé.",
            info: "Affichage de _START_ à _END_ sur _TOTAL_ emplacements",
            infoEmpty: "Aucun emplacement à afficher",
            infoFiltered: "(filtré parmi _MAX_ emplacements)",
            paginate: {
                first: "Première",
                last: "Dernière",
                next: "Suivante",
                previous: "Précédente",
            },
        },
    });

    const updateStatus = (payload) => {
        if (!payload.sphere_data_available) {
            lastSuccessStatus = "Ce multimonde ne contient pas de données de sphères. Il est peut-être trop ancien pour les afficher.";
        } else if (payload.data.length === 0) {
            lastSuccessStatus = "Aucun emplacement de sphère n’a encore été découvert.";
        } else {
            const count = new Intl.NumberFormat("fr-FR").format(payload.data.length);
            lastSuccessStatus = `${count} emplacements découverts.`;
        }
        status.textContent = lastSuccessStatus;
    };

    const replaceRows = (rows) => {
        const oldPage = table.page();
        const oldOrder = table.order();
        const oldSearch = table.search();

        table.clear();
        table.rows.add(rows);
        table.order(oldOrder).search(oldSearch).draw(false);

        const pageCount = table.page.info().pages;
        if (pageCount > 0 && oldPage >= pageCount) {
            table.page(pageCount - 1).draw("page");
        }
    };

    const scheduleRefresh = (delay) => {
        window.clearTimeout(refreshTimer);
        refreshTimer = window.setTimeout(refresh, delay);
    };

    const refresh = async () => {
        if (refreshing) {
            return;
        }
        if (document.hidden) {
            scheduleRefresh(refreshInterval);
            return;
        }

        refreshing = true;
        let nextDelay = refreshInterval;
        try {
            const headers = new Headers();
            if (etag) {
                headers.set("If-None-Match", etag);
            }
            const response = await fetch(dataUrl, {
                method: "GET",
                headers,
                cache: "no-store",
                credentials: "same-origin",
            });

            if (response.status === 304) {
                if (loaded) {
                    status.textContent = lastSuccessStatus;
                }
                return;
            }
            if (!response.ok) {
                throw new Error(`HTTP ${response.status}`);
            }

            const payload = await response.json();
            if (!payload || !Array.isArray(payload.data)
                || typeof payload.sphere_data_available !== "boolean"
                || payload.data.some((row) => !Array.isArray(row) || row.length !== 6)) {
                throw new Error("Réponse de suivi invalide");
            }

            replaceRows(payload.data);
            updateStatus(payload);
            etag = response.headers.get("ETag") || etag;
            loaded = true;
        } catch (error) {
            console.error("Échec de l’actualisation du suivi des sphères.", error);
            status.textContent = loaded
                ? "Mise à jour impossible pour le moment ; les données précédentes restent affichées. Nouvelle tentative dans quelques secondes."
                : "Chargement impossible pour le moment. Nouvelle tentative dans quelques secondes.";
            nextDelay = retryInterval;
        } finally {
            refreshing = false;
            scheduleRefresh(nextDelay);
        }
    };

    searchBox.addEventListener("input", () => {
        window.clearTimeout(searchTimer);
        searchTimer = window.setTimeout(() => {
            table.search(searchBox.value).draw();
        }, 150);
    });

    document.addEventListener("visibilitychange", () => {
        if (!document.hidden) {
            scheduleRefresh(0);
        }
    });

    window.addEventListener("beforeunload", () => {
        window.clearTimeout(refreshTimer);
        window.clearTimeout(searchTimer);
    });

    refresh();
})();
