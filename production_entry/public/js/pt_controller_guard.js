/* Reclaim Production Table controller if production_scheduler.bundle overwrote it. */
(function () {
	function rebind() {
		try {
			if (
				window.production_scheduler &&
				window.production_scheduler.__peProductionTableController
			) {
				window.production_scheduler.ProductionTableController =
					window.production_scheduler.__peProductionTableController;
			}
		} catch (e) {
			/* ignore */
		}
	}
	if (typeof frappe !== "undefined" && frappe.ready) {
		frappe.ready(rebind);
	}
	setTimeout(rebind, 0);
	setTimeout(rebind, 300);
	setTimeout(rebind, 1000);
})();
