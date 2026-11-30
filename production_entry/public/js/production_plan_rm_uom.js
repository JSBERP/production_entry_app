frappe.ui.form.on("Production Plan", {
	refresh(frm) {
		if (frm.doc.name && frm.doc.docstatus === 0) {
			frm.add_custom_button(__("Recalc RM (Meter÷factor)"), () => {
				frappe.call({
					method: "production_entry.production_planning.scheduler_api.fix_production_plan_rm_stock_qty",
					args: { production_plan: frm.doc.name },
					freeze: true,
					callback(r) {
						if (!r.exc) {
							frappe.show_alert({ message: __("Raw materials recalculated"), indicator: "green" });
							frm.reload_doc();
						}
					},
				});
			});
		}
		setup_production_plan_core_type(frm);
	},
	custom_core(frm) {
		setup_production_plan_core_type(frm, { clear_if_changed: true });
	},
});

function pp_core_type_label(row) {
	const dia = String(row.dia || "").trim();
	const kind = String(row.core_type || "").trim();
	if (!dia || !kind) {
		return "";
	}
	return `${dia} - ${kind}`;
}

function setup_production_plan_core_type(frm, opts = {}) {
	if (!frm.fields_dict.custom_core_type) {
		return;
	}
	const core = String(frm.doc.custom_core || "").trim();
	const clearIfChanged = !!opts.clear_if_changed;

	if (!core) {
		frm.set_df_property("custom_core_type", "options", "");
		if (frm.doc.custom_core_type) {
			frm.set_value("custom_core_type", "");
		}
		return;
	}

	frappe.db
		.get_doc("Core Size", core)
		.then((doc) => {
			const labels = [];
			const seen = new Set();
			(doc.custom_core_types || []).forEach((row) => {
				const label = pp_core_type_label(row);
				if (!label || seen.has(label)) {
					return;
				}
				seen.add(label);
				labels.push(label);
			});
			frm.set_df_property("custom_core_type", "options", ["", ...labels].join("\n"));

			const current = String(frm.doc.custom_core_type || "").trim();
			if (clearIfChanged && current && !seen.has(current)) {
				frm.set_value("custom_core_type", "");
			} else if (clearIfChanged && !current && labels.length === 1) {
				// Convenience: single variant auto-select when Core changes
				frm.set_value("custom_core_type", labels[0]);
			} else if (current && !seen.has(current)) {
				frm.set_value("custom_core_type", "");
			}
		})
		.catch(() => {
			frm.set_df_property("custom_core_type", "options", "");
			if (clearIfChanged) {
				frm.set_value("custom_core_type", "");
			}
		});
}
