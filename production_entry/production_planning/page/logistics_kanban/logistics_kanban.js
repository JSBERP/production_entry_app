frappe.pages["logistics-kanban"].on_page_load = function (wrapper) {
	frappe.ui.make_app_page({
		parent: wrapper,
		title: "Logistics Kanban",
		single_column: true,
	});
	$(wrapper).find(".layout-main-section").html('<div id="logistics-kanban-app"></div>');

	function mountBoard() {
		try {
			if (window.lkScanAudio && typeof window.lkScanAudio.unlock === "function") {
				window.lkScanAudio.unlock();
			}
		} catch (e) {
			/* ignore */
		}
		if (production_scheduler.LogisticsKanbanController) {
			new production_scheduler.LogisticsKanbanController(
				document.getElementById("logistics-kanban-app")
			);
		}
	}

	// Force-load scan audio on THIS page (app_include can be cached / skipped).
	const src =
		"/assets/production_entry/js/logistics_kanban_scan_audio.js?v=20261113scanbeep5&_=" +
		Date.now();
	if (window.lkScanAudio) {
		mountBoard();
		return;
	}
	const s = document.createElement("script");
	s.src = src;
	s.async = false;
	s.onload = function () {
		mountBoard();
		try {
			if (window.lkScanAudio) {
				window.lkScanAudio.unlock();
				if (typeof window.lkScanAudio.test === "function") {
					/* show test button immediately */
				}
			}
		} catch (e) {
			/* ignore */
		}
	};
	s.onerror = function () {
		console.error("Failed to load logistics_kanban_scan_audio.js", src);
		frappe.show_alert({
			message: __("Scan audio script failed to load"),
			indicator: "red",
		});
		mountBoard();
	};
	document.head.appendChild(s);
};
