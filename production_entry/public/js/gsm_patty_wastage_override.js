/**
 * GSM View Patty Wastage — editable per-shaft auto/manual/recycle UI.
 * Loaded after scheduler.bundle.js; window.gsmOpenRunningPattyWastage overrides the bundle opener.
 */
(function () {
	"use strict";

	function esc(s) {
		return frappe.utils.escape_html(String(s ?? ""));
	}
	function flt(v) {
		return typeof window.flt === "function" ? window.flt(v) : parseFloat(v) || 0;
	}
	function cint(v) {
		return typeof window.cint === "function" ? window.cint(v) : parseInt(v, 10) || 0;
	}
	function fmt(v, d) {
		const n = flt(v);
		if (!n && n !== 0) return "";
		return n.toFixed(d == null ? 3 : d);
	}

	async function fetchCtx(sprName) {
		// get_gsm_spr_wastage_context already runs ensure_gsm_patty_shaft_rows server-side.
		const res = await frappe.call({
			method: "production_entry.production_planning.unified_production_entry_api.get_gsm_spr_wastage_context",
			args: { spr_name: sprName, ensure_shaft_rows: 1 },
		});
		return res.message || {};
	}

	function pattyRows(ctx) {
		const tables = ctx.tables || {};
		const direct = tables.custom_running_patty_wastage;
		const rows = (direct && direct.rows) || [];
		const order = String(ctx.order_code || "").trim();
		return rows.map((r) => {
			const auto =
				flt(r.auto_wastage_kg) ||
				flt(r.one_shaft_gross) ||
				flt(r.one_shaft_wastage) ||
				flt(r.one_shaft) ||
				0;
			const manual = flt(r.manual_wastage_kg);
			return {
				name: String(r.name || "").trim(),
				order_code: String(r.order_code || r.party_code || order || "").trim(),
				quality: String(r.quality || "").trim(),
				color: String(r.color || "").trim(),
				job_id: String(r.job_id || r.job || "").trim(),
				// Prefer entry_pass_no (per-shaft). shaft_no/gsm_shaft_no are legacy/misused.
				shaft_no: (function () {
					const ep = cint(r.entry_pass_no);
					if (ep > 0) return ep;
					const gs = cint(r.gsm_shaft_no);
					if (gs > 0 && gs <= 40) return gs;
					const sn = cint(r.shaft_no);
					const nos = cint(r.no_of_shafts);
					if (sn > 0 && sn <= 40 && sn !== nos) return sn;
					return 1;
				})(),
				auto_wastage_kg: auto,
				manual_wastage_kg: manual,
				recycle_to_next: cint(r.recycle_to_next || r.custom_recycle_to_next),
			};
		});
	}

	function tableHtml(rows) {
		const head =
			"<tr>" +
			[
				__("Order Code"),
				__("Quality"),
				__("Colour"),
				__("Job ID"),
				__("Shaft No"),
				__("Auto (Kg)"),
				__("Manual (Kg)"),
				__("Recycle to Next"),
			]
				.map((h) => `<th>${esc(h)}</th>`)
				.join("") +
			"</tr>";
		let body = "";
		if (!rows.length) {
			body = `<tr><td colspan="8" class="text-muted">${esc(__("No patty wastage yet. Save Row on GSM first."))}</td></tr>`;
		} else {
			body = rows
				.map((row) => {
					const rn = esc(row.name);
					const checked = row.recycle_to_next ? " checked" : "";
					const manual = row.manual_wastage_kg ? fmt(row.manual_wastage_kg) : "";
					return `<tr data-row-name="${rn}">
						<td>${esc(row.order_code || "—")}</td>
						<td>${esc(row.quality || "—")}</td>
						<td>${esc(row.color || "—")}</td>
						<td>${esc(row.job_id || "—")}</td>
						<td class="text-right">${esc(row.shaft_no)}</td>
						<td class="text-right text-muted">${esc(fmt(row.auto_wastage_kg))}</td>
						<td><input type="number" step="0.001" min="0" class="form-control input-xs gwm-patty-manual" style="width:96px;text-align:right" value="${esc(manual)}" /></td>
						<td class="text-center"><input type="checkbox" class="gwm-patty-recycle"${checked} /></td>
					</tr>`;
				})
				.join("");
		}
		return `<div class="gwm-shell">
			<p class="text-muted" style="margin:0 0 10px;font-size:13px">${esc(
				__(
					"Auto weight is calculated per shaft. Enter Manual weight and Recycle to Next here, then Save. Recycled qty uses Manual if filled, otherwise Auto."
				)
			)}</p>
			<div class="table-responsive"><table class="table table-bordered table-condensed">
				<thead>${head}</thead><tbody>${body}</tbody>
			</table></div>
		</div>`;
	}

	function collect($wrap) {
		const updates = [];
		$wrap.find("tbody tr[data-row-name]").each(function () {
			const $tr = $(this);
			const rowName = String($tr.attr("data-row-name") || "").trim();
			if (!rowName || rowName.indexOf("preview::") === 0) return;
			const manualRaw = $tr.find(".gwm-patty-manual").val();
			updates.push({
				row_name: rowName,
				manual_wastage_kg: manualRaw === "" || manualRaw == null ? 0 : flt(manualRaw),
				recycle_to_next: $tr.find(".gwm-patty-recycle").is(":checked") ? 1 : 0,
			});
		});
		return updates;
	}

	async function openRunningPatty(sprName, sprRow, opts) {
		opts = opts || {};
		const paint = async (d) => {
			const ctx = await fetchCtx(sprName);
			const rows = pattyRows(ctx);
			d.fields_dict.grid_html.$wrapper.html(tableHtml(rows));
		};

		const d = new frappe.ui.Dialog({
			title: __("Running Patty Wastage") + " · " + (sprRow.order_code || ""),
			size: "extra-large",
			fields: [{ fieldname: "grid_html", fieldtype: "HTML", options: '<div class="text-muted">Loading…</div>' }],
			primary_action_label: __("Save"),
			async primary_action() {
				const updates = collect(d.$wrapper);
				if (!updates.length) {
					frappe.msgprint(__("No editable Running Patty rows to save."));
					return;
				}
				d.get_primary_btn().prop("disabled", true);
				try {
					await frappe.call({
						method:
							"production_entry.production_planning.unified_production_entry_api.save_gsm_patty_manual_wastage",
						args: { spr_name: sprName, rows: updates },
					});
					frappe.show_alert({ message: __("Running Patty saved"), indicator: "green" });
					await paint(d);
				} catch (e) {
					frappe.msgprint((e && e.message) || __("Failed to save Running Patty"));
				} finally {
					d.get_primary_btn().prop("disabled", false);
				}
			},
			secondary_action_label: __("Refresh"),
			secondary_action() {
				paint(d);
			},
		});
		d.show();
		await paint(d);
	}

	window.gsmOpenRunningPattyWastage = openRunningPatty;
})();
