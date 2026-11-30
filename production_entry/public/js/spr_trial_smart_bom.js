/* Trail Order — manual RM picker (PP / Filler / Modifier / Antistatic / Dana / MB).
 * Items prefer stock in Raw Material warehouse; PP/Filler defaults from Quality Master.
 */
(function () {
	function _optsLabels(list) {
		return (list || []).map(function (r) {
			return r.label || r.item_code || "";
		});
	}

	function _codeFromLabel(label, list) {
		const s = String(label || "").trim();
		if (!s) return "";
		const hit = (list || []).find(function (r) {
			return r.label === s || r.item_code === s || (r.item_name && r.item_name === s);
		});
		if (hit) return hit.item_code;
		// "CODE — name ..."
		const m = s.split("—")[0] || s.split("-")[0];
		return String(m || "").trim();
	}

	function _defaultLabel(code, list) {
		if (!code) return "";
		const hit = (list || []).find(function (r) {
			return r.item_code === code;
		});
		return hit ? hit.label || code : code;
	}

	async function openTrialFabricRecipeDialog(ctx, line, onSaved) {
		if (!line || !line.item_code) {
			frappe.msgprint(__("Select a trial line first."));
			return;
		}

		const quality = line.quality || "";
		const color = line.color || "";
		const gsm = cint(line.gsm) || 0;
		const warehouse = (ctx && ctx.source_warehouse) || "";

		frappe.dom.freeze(__("Loading Raw Material items..."));
		let picker = {};
		try {
			const r = await frappe.call({
				method:
					"production_entry.production_planning.doctype.shaft_production_run.shaft_production_run.spr_get_trial_rm_picker",
				args: {
					warehouse: warehouse,
					quality: quality,
					gsm: gsm,
					color: color,
					company: (ctx && ctx.company) || "",
					unit: (ctx && ctx.custom_unit) || "",
				},
			});
			picker = r.message || {};
		} catch (e) {
			frappe.dom.unfreeze();
			frappe.msgprint(__("Could not load Raw Material picker."));
			return;
		}
		frappe.dom.unfreeze();

		const ratios = picker.ratios || {};
		const defaults = picker.defaults || {};
		const options = picker.options || {};
		const whLabel = picker.source_warehouse || warehouse || "—";

		const ppList = options.pp || [];
		const flList = options.filler || [];
		const modList = (options.modifier || []).concat(options.sa || []);
		const antiList = (options.antistatic || []).concat(options.sa || []);
		const danaList = options.dana || [];
		const mbList = options.mb || [];

		const d = new frappe.ui.Dialog({
			title: __("Select Raw Materials — {0}", [line.item_code]),
			fields: [
				{
					fieldtype: "HTML",
					fieldname: "info",
					options:
						'<div style="padding:10px;background:#ecfdf5;border:1px solid #a7f3d0;border-radius:8px;margin-bottom:6px;">' +
						"<b>" +
						frappe.utils.escape_html(line.item_code) +
						"</b><br>" +
						'<span style="color:#065f46">' +
						__("Quality: {0} | GSM: {1} | Color: {2}", [quality || "—", gsm || "—", color || "—"]) +
						"<br>" +
						__("Raw Material warehouse: {0}", [whLabel]) +
						"<br>" +
						__("Pick PP / Filler / Modifier / Antistatic / Dana (stock listed first).") +
						"</span></div>",
				},
				{ fieldtype: "Section Break", label: __("PP") },
				{
					label: __("PP Item"),
					fieldname: "item_pp",
					fieldtype: "Autocomplete",
					options: _optsLabels(ppList),
					default: _defaultLabel(defaults.pp_item, ppList),
				},
				{
					label: __("PP KGs"),
					fieldname: "qty_pp",
					fieldtype: "Float",
					default: flt(ratios.pp) || 100,
				},
				{ fieldtype: "Column Break" },
				{
					label: __("Dana Item"),
					fieldname: "item_dana",
					fieldtype: "Autocomplete",
					options: _optsLabels(danaList.length ? danaList : ppList),
					default: _defaultLabel(defaults.dana_item, danaList),
				},
				{
					label: __("Dana KGs"),
					fieldname: "qty_dana",
					fieldtype: "Float",
					default: flt(ratios.dana) || 0,
				},
				{ fieldtype: "Section Break", label: __("Filler") },
				{
					label: __("Filler Item"),
					fieldname: "item_fl",
					fieldtype: "Autocomplete",
					options: _optsLabels(flList),
					default: _defaultLabel(defaults.filler_item, flList),
				},
				{
					label: __("Filler KGs"),
					fieldname: "qty_fl",
					fieldtype: "Float",
					default: flt(ratios.filler) || 35,
				},
				{ fieldtype: "Section Break", label: __("Modifier / Antistatic") },
				{
					label: __("Modifier (PPA) Item"),
					fieldname: "item_mod",
					fieldtype: "Autocomplete",
					options: _optsLabels(modList),
					default: _defaultLabel(defaults.modifier_item, modList),
				},
				{
					label: __("Modifier KGs"),
					fieldname: "qty_mod",
					fieldtype: "Float",
					default: flt(ratios.modifier) || 0.2,
				},
				{ fieldtype: "Column Break" },
				{
					label: __("Antistatic Item"),
					fieldname: "item_anti",
					fieldtype: "Autocomplete",
					options: _optsLabels(antiList),
					default: _defaultLabel(defaults.antistatic_item, antiList),
				},
				{
					label: __("Antistatic KGs"),
					fieldname: "qty_anti",
					fieldtype: "Float",
					default: flt(ratios.antistatic) || 0.2,
				},
				{ fieldtype: "Section Break", label: __("Masterbatch") },
				{
					label: __("MB Item"),
					fieldname: "item_mb",
					fieldtype: "Autocomplete",
					options: _optsLabels(mbList),
					default: _defaultLabel(defaults.mb_item, mbList),
				},
				{
					label: __("MB LDR %"),
					fieldname: "qty_mb",
					fieldtype: "Float",
					default: flt(defaults.mb_ldr) || 1.1,
				},
			],
			primary_action_label: __("Save BOM"),
			primary_action: function (v) {
				const ppCode = _codeFromLabel(v.item_pp, ppList);
				const flCode = _codeFromLabel(v.item_fl, flList);
				const modCode = _codeFromLabel(v.item_mod, modList);
				const antiCode = _codeFromLabel(v.item_anti, antiList);
				const danaCode = _codeFromLabel(v.item_dana, danaList.length ? danaList : ppList);
				const mbCode = _codeFromLabel(v.item_mb, mbList);

				const pp_rows = [];
				if (ppCode && flt(v.qty_pp) > 0) {
					pp_rows.push({ item_code: ppCode, qty: flt(v.qty_pp) });
				}
				const fl_rows = [];
				if (flCode && flt(v.qty_fl) > 0) {
					fl_rows.push({ item_code: flCode, qty: flt(v.qty_fl) });
				}
				const ad_rows = [];
				if (modCode && flt(v.qty_mod) > 0) {
					ad_rows.push({ item_code: modCode, qty: flt(v.qty_mod) });
				}
				if (antiCode && flt(v.qty_anti) > 0) {
					ad_rows.push({ item_code: antiCode, qty: flt(v.qty_anti) });
				}
				const dana_rows = [];
				if (danaCode && flt(v.qty_dana) > 0) {
					dana_rows.push({ item_code: danaCode, qty: flt(v.qty_dana) });
				}
				const mb_rows = [];
				if (mbCode) {
					mb_rows.push({ item_code: mbCode, share: 1 });
				}

				d.hide();
				frappe.call({
					method:
						"production_entry.production_planning.doctype.shaft_production_run.shaft_production_run.spr_create_trial_fabric_bom",
					args: {
						item_code: line.item_code,
						company: (ctx && ctx.company) || "",
						quality: quality,
						color: color,
						gsm: gsm,
						force_new: 1,
						recipe_payload: JSON.stringify({
							pp_rows: pp_rows,
							fl_rows: fl_rows,
							ad_rows: ad_rows,
							dana_rows: dana_rows,
							mb_rows: mb_rows,
							mb_ldr: flt(v.qty_mb) || 0,
							source_warehouse: whLabel,
						}),
					},
					freeze: true,
					freeze_message: __("Saving BOM from selected Raw Materials..."),
					callback: function (r) {
						const payload = r.message || {};
						if (typeof onSaved === "function") {
							onSaved(payload);
						}
						frappe.show_alert({
							message: __("BOM saved: {0}", [payload.bom || ""]),
							indicator: "green",
						});
					},
				});
			},
		});

		d.show();
		try {
			d.$wrapper.find(".modal-dialog").css("max-width", "780px");
		} catch (e) {}
	}

	window.sprTrialFabricRecipe = {
		openDialog: openTrialFabricRecipeDialog,
	};
})();
