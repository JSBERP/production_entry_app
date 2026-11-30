/** GSM Production Entry — SPR Tools helpers (read-only: never creates SPR). */

import { openSprBundlePackagingDialog } from "./spr_bundle_packaging_dialog.js";
import { openSprManualJobDialog } from "./spr_manual_job_dialog.js";
import { openSprTrialOrderDialog } from "./spr_trial_order_dialog.js";
import "./spr_label.js";
import "./spr_quality_check.js";

async function loadSprDocForGsm(sprName) {
	if (production_entry.spr_label && typeof production_entry.spr_label.load_spr_doc === "function") {
		return production_entry.spr_label.load_spr_doc(sprName);
	}
	const res = await frappe.call({
		method: "production_entry.production_planning.unified_production_entry_api.get_gsm_spr_doc",
		args: { spr_name: sprName },
	});
	return res.message || null;
}

export async function findSprForGsm(ppId, preferDraft = true, session = {}) {
	session = session && typeof session === "object" ? session : {};
	const res = await frappe.call({
		method: "production_entry.production_planning.unified_production_entry_api.get_spr_for_pp",
		args: {
			pp_id: ppId,
			prefer_draft: preferDraft ? 1 : 0,
			unit: session.unit || undefined,
			run_date: session.runDate || session.run_date || undefined,
			shift: session.shift || undefined,
		},
	});
	return (res.message || {}).spr_name || null;
}

export function openSprForm(sprName) {
	if (!sprName) {
		return;
	}
	frappe.set_route("Form", "Shaft Production Run", sprName);
}

function noSprMessage() {
	frappe.msgprint(
		__(
			"No SPR found for this Production Plan. Use Create SPRs in GSM Production Entry, or create from Production Table."
		)
	);
}

export async function gsmOpenManualJob(ppId, planningItemNames, unit, runDate, shift, onSuccess) {
	// Draft SPR for this shift if any; if the order SPR was already submitted,
	// mint a NEW draft SPR so Manual Job entry can continue (do not reopen submitted).
	let sprName = await findSprForGsm(ppId, true, { unit, runDate, shift });
	if (!sprName) {
		try {
			const r = await frappe.call({
				method:
					"production_entry.production_planning.unified_production_entry_api.ensure_spr_for_manual_job",
				args: {
					pp_id: ppId,
					planning_sheet_item_names: planningItemNames || [],
					unit: unit || undefined,
					run_date: runDate || undefined,
					shift: shift || undefined,
				},
				freeze: true,
				freeze_message: __("Creating SPR for Manual Job…"),
			});
			sprName = (r.message || {}).spr_name || "";
		} catch (e) {
			frappe.msgprint((e && e.message) || __("Could not create SPR for Manual Job."));
			return;
		}
	}
	if (!sprName) {
		noSprMessage();
		return;
	}
	openSprManualJobDialog({
		sprName,
		onSuccess: () => {
			if (typeof onSuccess === "function") {
				onSuccess(sprName);
			}
		},
	});
}

export async function gsmOpenTrailOrder(opts, onSuccess) {
	opts = opts && typeof opts === "object" ? opts : { ppId: opts };
	const unit = String(opts.unit || "").trim();
	if (!unit) {
		frappe.msgprint(__("Open the GSM shift (unit) first."));
		return;
	}
	openSprTrialOrderDialog({
		unit,
		runDate: opts.runDate,
		shift: opts.shift,
		operator: opts.operator,
		supervisor: opts.supervisor,
		onSuccess: (result) => {
			if (typeof onSuccess === "function") {
				onSuccess(result);
			}
			if (typeof opts.onSuccess === "function") {
				opts.onSuccess(result);
			}
		},
	});
}

/** Open Bundle packaging for GSM — creates fresh SPR rolls + one GSM summary row. */
export async function gsmOpenBundlePackaging(ppId, onSuccess, options = {}) {
	const sprName = await findSprForGsm(ppId, true);
	if (!sprName) {
		noSprMessage();
		return;
	}
	openSprBundlePackagingDialog({
		sprName,
		gsmMode: true,
		ppId,
		fallbackJob: options.fallbackJob || null,
		onSuccess: (result) => {
			if (typeof onSuccess === "function") {
				onSuccess(result, sprName);
			}
		},
	});
}

/** Toggle SPR custom_use_bundle_packaging_on_submit (Manufacture SE on submit). */
export async function gsmToggleBundleSeOnSubmit(ppId) {
	const sprName = await findSprForGsm(ppId, true);
	if (!sprName) {
		noSprMessage();
		return;
	}
	const doc = await loadSprDocForGsm(sprName);
	if (!doc) {
		noSprMessage();
		return;
	}
	const cur = cint(doc.custom_use_bundle_packaging_on_submit);
	const next = cur ? 0 : 1;
	await frappe.call({
		method:
			"production_entry.production_planning.doctype.shaft_production_run.shaft_production_run.spr_set_bundle_packaging_on_submit",
		args: { shaft_production_run: sprName, enabled: next },
	});
	frappe.show_alert({
		message: next ? __("Bundle SE on Submit: ON") : __("Bundle SE on Submit: OFF"),
		indicator: "green",
	});
}

export async function gsmOpenRmBatches(ppId) {
	const sprName = await findSprForGsm(ppId, true);
	if (!sprName) {
		noSprMessage();
		return;
	}
	await openGsmRollInputsDialog(sprName);
}

function escapeHtml(s) {
	return frappe.utils.escape_html(String(s == null ? "" : s));
}

/** In-page Roll Inputs dialog (same as SPR Select RM batches) — does not open SPR form. */
export async function openGsmRollInputsDialog(sprName) {
	if (!sprName) {
		noSprMessage();
		return;
	}
	frappe.dom.freeze(__("Loading roll inputs..."));
	let ctx = {};
	try {
		const r = await frappe.call({
			method:
				"production_entry.production_planning.doctype.shaft_production_run.shaft_production_run.spr_get_fabric_batch_pick_context",
			args: { spr_name: sprName },
		});
		ctx = r.message || {};
	} catch (e) {
		frappe.dom.unfreeze();
		frappe.msgprint(__("Could not load RM batches for this SPR."));
		return;
	}
	frappe.dom.unfreeze();

	if (!ctx.needs_picks) {
		frappe.msgprint(
			__(
				"No RM batch selection is required for this SPR yet. Save FG roll lines / ensure WO BOM has batch-tracked materials, then try again."
			)
		);
		return;
	}

	const picksByKey = {};
	(ctx.current_picks || []).forEach((p) => {
		const k = `${p.work_order || ""}|${p.item_code || ""}|${p.batch_no || ""}`;
		picksByKey[k] = flt(p.qty);
	});

	let bodyHtml = '<div class="spr-batch-dlg" style="max-height:460px;overflow:auto">';
	(ctx.lines || []).forEach((ln) => {
		bodyHtml +=
			`<h4 style="margin-top:0.75rem">${escapeHtml(ln.work_order || "")} — FG ${escapeHtml(ln.fg_item || "")}` +
			(ln.fg_process ? ` (${escapeHtml(String(ln.fg_process))})` : "") +
			` — ${__("SPR total")} ${escapeHtml(String(ln.total_fg_kg || ""))} Kg</h4>`;
		bodyHtml +=
			`<p class="text-muted small">${__("WIP warehouse")}: ${escapeHtml(ln.wip_warehouse || "")} — ${__(
				"Work In Progress batches only. Tick the roll you are loading now."
			)}</p>`;
		(ln.raw_materials || []).forEach((rm) => {
			const procTag = rm.process_code ? ` [${escapeHtml(String(rm.process_code))}]` : "";
			bodyHtml += `<h5 style="margin-top:0.5rem">${escapeHtml(rm.item_code || "")}${procTag} — ${escapeHtml(
				rm.item_name || ""
			)}</h5>`;
			bodyHtml +=
				`<p class="small">${__("Required")}: <b>${String(flt(rm.required_qty))}</b> Kg</p>` +
				`<table class="table table-bordered table-condensed"><thead><tr>` +
				`<th style="width:2rem">${__("Use")}</th><th>${__("Batch No")}</th><th>${__("Warehouse")}</th>` +
				`<th>${__("Avail (Kg)")}</th><th>${__("Use (Kg)")}</th></tr></thead><tbody>`;
			const batches = (rm.batches || []).filter((b) => {
				const bwh = String(b.warehouse || "");
				const wip = String(ln.wip_warehouse || "");
				if (wip && bwh === wip) return true;
				return /work\s*in\s*progress/i.test(bwh) || /^wip\b/i.test(bwh);
			});
			batches.forEach((b) => {
				const bn = String(b.batch_no || "");
				const key = `${ln.work_order || ""}|${rm.item_code || ""}|${bn}`;
				const defq = picksByKey[key] != null ? picksByKey[key] : "";
				const mx = Math.round(flt(b.qty) * 1000) / 1000;
				const hasPick = defq !== "" && flt(defq) > 0;
				bodyHtml +=
					`<tr data-wo="${escapeHtml(ln.work_order || "")}" data-item="${escapeHtml(rm.item_code || "")}" data-batch="${escapeHtml(bn)}">` +
					`<td><input type="checkbox" class="spr-bch-use"${hasPick ? " checked" : ""} /></td>` +
					`<td>${escapeHtml(bn)}</td><td>${escapeHtml(b.warehouse || "")}</td><td>${String(mx)}</td>` +
					`<td><input type="number" class="input-with-feedback form-control spr-bch-qty" step="0.001" min="0" data-max="${String(
						mx
					)}" value="${hasPick ? String(Math.round(flt(defq) * 1000) / 1000) : ""}" style="max-width:9rem" /></td></tr>`;
			});
			if (!batches.length) {
				bodyHtml += `<tr><td colspan="5">${__(
					"No batches transferred for this WO yet. Submit Material Transfer for Manufacture first."
				)}</td></tr>`;
			}
			bodyHtml += "</tbody></table>";
		});
	});
	bodyHtml += "</div>";

	const d = new frappe.ui.Dialog({
		title: __("Roll Inputs — Select RM batches"),
		fields: [{ fieldtype: "HTML", fieldname: "spr_batch_html" }],
		size: "extra-large",
		primary_action_label: __("Save picks"),
		primary_action() {
			const out = [];
			let qtyErr = "";
			d.$wrapper.find("tr[data-batch]").each(function () {
				const $tr = $(this);
				if (!$tr.find(".spr-bch-use").prop("checked")) return;
				const q = Math.round(flt($tr.find(".spr-bch-qty").val()) * 1000) / 1000;
				const mx = Math.round(flt($tr.find(".spr-bch-qty").attr("data-max")) * 1000) / 1000;
				if (q <= 0) return;
				let useQty = q;
				if (mx > 0 && useQty > mx) {
					if (useQty - mx <= 0.02) useQty = mx;
					else {
						qtyErr = __("Use quantity cannot exceed available stock for one of the selected batches.");
						return false;
					}
				}
				out.push({
					work_order: $tr.attr("data-wo"),
					item_code: $tr.attr("data-item"),
					batch_no: $tr.attr("data-batch"),
					qty: useQty,
				});
			});
			if (qtyErr) {
				frappe.msgprint(qtyErr);
				return;
			}
			frappe.call({
				method:
					"production_entry.production_planning.doctype.shaft_production_run.shaft_production_run.spr_save_fabric_batch_picks",
				args: { spr_name: sprName, picks_json: JSON.stringify(out) },
				freeze: true,
				freeze_message: __("Saving..."),
				callback(r) {
					if (r.exc) {
						frappe.msgprint({ title: __("Save failed"), indicator: "red", message: r.exc });
						return;
					}
					d.hide();
					frappe.show_alert({
						message: __("Roll Inputs saved ({0} line(s)).", [
							(r.message && r.message.count) || out.length,
						]),
						indicator: "green",
					});
				},
			});
		},
	});
	d.fields_dict.spr_batch_html.$wrapper.html(bodyHtml);
	d.show();
}

function _escHtml(s) {
	return String(s == null ? "" : s)
		.replace(/&/g, "&amp;")
		.replace(/</g, "&lt;")
		.replace(/>/g, "&gt;")
		.replace(/"/g, "&quot;");
}

function _isExportLabelSpec(spec, doc) {
	const fields = (spec && spec.fields) || {};
	if (spec && (cint(spec.export_layout) || cint(fields.export_layout))) return true;
	const bt = String(
		(spec && (spec.base_template || spec.label_name || spec.name)) ||
			(doc && doc.custom_label) ||
			""
	)
		.trim()
		.toLowerCase();
	if (/raha|pp fabric|polypropylene|fabric\s*\/\s*netting/.test(bt)) return true;
	// Fallback: SPR Label Template name alone (even if print-spec fetch failed).
	return /raha|pp fabric|polypropylene|fabric\s*\/\s*netting/.test(
		String((doc && doc.custom_label) || "")
			.trim()
			.toLowerCase()
	);
}

/** Open Raha / PP export label window directly (does not use generate_sticker_flow). */
async function openGsmExportLabel(doc, itemRow, spec) {
	const fields = (spec && spec.fields) || {};
	const show = (key, fallback = 1) => {
		if (fields[key] === undefined || fields[key] === null || fields[key] === "") return fallback;
		return cint(fields[key]) ? 1 : 0;
	};
	const party = String(
		itemRow.party_code || itemRow.order_code || doc.custom_order_code || doc.order_code || ""
	).trim();
	const itemCode = String(itemRow.item_code || "").trim();
	const soName = String(
		itemRow.sales_order || itemRow.custom_sales_order || doc.sales_order || doc.custom_sales_order || ""
	).trim();
	let po = party;
	const hsDefault = String(fields.default_hs_code || "56039200").trim() || "56039200";
	let hs = hsDefault;
	try {
		const r = await frappe.call({
			method:
				"production_entry.production_planning.unified_production_entry_api.get_pp_fabric_label_extras",
			args: { item_code: itemCode, party_code: party, sales_order: soName },
		});
		const msg = (r && r.message) || {};
		if (msg.po_number) po = String(msg.po_number).trim();
		// Prefer Label Template default HS when set (export docs often use a fixed HS).
		if (fields.default_hs_code) {
			hs = hsDefault;
		} else if (msg.hs_code) {
			hs = String(msg.hs_code).trim() || hs;
		}
	} catch (e) {
		/* keep defaults */
	}

	const inch = flt(itemRow.width_inch || itemRow.custom_width_inch || 0);
	let widthMm = 0;
	const code = itemCode;
	if (code.length >= 4 && /^\d+$/.test(code.slice(-4))) widthMm = flt(code.slice(-4));
	const widthUnit = String(fields.width_unit || "CM").trim().toUpperCase() || "CM";
	const widthDisp =
		widthUnit === "INCHES"
			? `${inch || ""} INCHES`
			: `${inch ? Math.round(inch * 2.54) : widthMm ? Math.round(widthMm / 10) : ""}CM`;

	const d = {
		title: String(fields.header_title || "POLYPROPYLENE FABRIC/ NETTING")
			.trim()
			.replace(/\s*\/\s*/g, "/ "),
		po,
		hs,
		gsm: String(itemRow.gsm || "").trim(),
		color: String(itemRow.color || "").trim().toUpperCase() || "WHITE",
		mtr: String(itemRow.custom_produced_length_mtrs || itemRow.produced_length_mtrs || "0").trim(),
		width_disp: widthDisp,
		gw: (flt(itemRow.gross_weight) || flt(itemRow.net_weight) || 0).toFixed(2),
		nw: (flt(itemRow.net_weight) || 0).toFixed(2),
		batch: String(itemRow.batch_no || "").trim(),
		roll: String(itemRow.roll_no || "").trim(),
		barcode: String(itemRow.batch_no || itemCode || party).trim(),
		made_in: String(fields.made_in_text || "MADE IN INDIA").trim() || "MADE IN INDIA",
	};
	const w = flt(fields.width_in || spec.width_in) || 4;
	const h = flt(fields.height_in || spec.height_in) || 4;
	const lines = [];
	if (d.title) lines.push(`<div class="pp-title">${_escHtml(d.title)}</div>`);
	if (show("show_po_number", 1) || show("show_order_code", 1)) {
		lines.push(
			`<div class="pp-line"><span class="pp-k">P.O NUMBER</span><span class="pp-c">:</span><span class="pp-v">${_escHtml(d.po)}</span></div>`
		);
	}
	if (show("show_hs_code", 1)) {
		lines.push(
			`<div class="pp-line"><span class="pp-k">HS CODE</span><span class="pp-c">:</span><span class="pp-v">${_escHtml(d.hs)}</span></div>`
		);
	}
	if (show("show_gsm", 1)) {
		lines.push(
			`<div class="pp-line"><span class="pp-k">GSM</span><span class="pp-c">:</span><span class="pp-v">${_escHtml(d.gsm)}</span></div>`
		);
	}
	if (show("show_color", 1)) {
		lines.push(
			`<div class="pp-line"><span class="pp-k">COLOR</span><span class="pp-c">:</span><span class="pp-v">${_escHtml(d.color)}</span></div>`
		);
	}
	if (show("show_length", 1)) {
		lines.push(
			`<div class="pp-line"><span class="pp-k">MTR</span><span class="pp-c">:</span><span class="pp-v">${_escHtml(d.mtr)}</span></div>`
		);
	}
	if (show("show_width", 1)) {
		lines.push(
			`<div class="pp-line"><span class="pp-k">WIDTH</span><span class="pp-c">:</span><span class="pp-v">${_escHtml(d.width_disp)}</span></div>`
		);
	}
	if (show("show_gw", 1)) {
		lines.push(
			`<div class="pp-line"><span class="pp-k">G. WT</span><span class="pp-c">:</span><span class="pp-v">${_escHtml(d.gw)} KG</span></div>`
		);
	}
	if (show("show_nw", 1)) {
		lines.push(
			`<div class="pp-line"><span class="pp-k">N. WT</span><span class="pp-c">:</span><span class="pp-v">${_escHtml(d.nw)} KG</span></div>`
		);
	}
	if (show("show_batch", 1)) {
		lines.push(
			`<div class="pp-line"><span class="pp-k">BATCH NO</span><span class="pp-c">:</span><span class="pp-v">${_escHtml(d.batch)}</span></div>`
		);
	}
	if (show("show_roll_no", 0)) {
		lines.push(
			`<div class="pp-line"><span class="pp-k">ROLL NO</span><span class="pp-c">:</span><span class="pp-v">${_escHtml(d.roll)}</span></div>`
		);
	}
	const barcodeHtml = show("show_barcode", 1)
		? `<div class="pp-barcode"><svg id="pp_barcode"></svg></div>`
		: "";
	const madeHtml = show("show_made_in", 1)
		? `<div class="pp-made">${_escHtml(d.made_in)}</div>`
		: "";
	const bc = String(d.barcode).replace(/\\/g, "").replace(/'/g, "");
	const html = `<html><head><title>Export Label</title><style>
@media print { .btn-panel { display:none !important; } @page { size: ${w}in ${h}in; margin: 0; } body { margin: 0; } }
body { margin:0; background:#eee; font-family: 'Times New Roman', Times, serif; }
.btn-panel { padding:10px; text-align:center; background:#eee; }
.btn-panel button { padding:10px 20px; margin:0 5px; font-weight:bold; cursor:pointer; }
.pp-label { width:${w}in; height:${h}in; margin:12px auto; background:#fff; box-sizing:border-box; border:2px solid #000; padding:10px 10px 8px; display:flex; flex-direction:column; overflow:hidden; }
.pp-title { font-family:'Times New Roman',Times,serif; font-size:16px; font-weight:900; text-align:center; text-transform:uppercase; white-space:nowrap; letter-spacing:-0.2px; line-height:1.15; margin:0 0 8px 0; width:100%; }
.pp-body { flex:1 1 auto; display:flex; flex-direction:column; gap:3px; min-width:0; }
.pp-line { font-size:15px; font-weight:700; display:flex; align-items:baseline; gap:4px; line-height:1.25; }
.pp-k { min-width:7.2em; text-transform:uppercase; }
.pp-c { width:0.6em; }
.pp-v { flex:1 1 auto; }
.pp-barcode { text-align:center; margin-top:6px; }
.pp-made { text-align:center; font-size:16px; font-weight:900; margin-top:6px; letter-spacing:0.5px; }
</style></head><body>
<div class="btn-panel"><button onclick="window.print()">PRINT</button><button onclick="window.close()" style="margin-left:8px;">CLOSE</button></div>
<div class="pp-label"><div class="pp-body">${lines.join("")}${barcodeHtml}${madeHtml}</div></div>
<script src="https://cdn.jsdelivr.net/npm/jsbarcode@3.11.0/dist/JsBarcode.all.min.js"><\/script>
<script>if('${bc}'){JsBarcode('#pp_barcode','${bc}',{format:'CODE128',displayValue:true,fontSize:13,textMargin:4,height:42,width:1.6,margin:2});}<\/script>
</body></html>`;
	const pw = window.open("", "_blank", "width=900,height=650");
	if (pw) {
		pw.document.write(html);
		pw.document.close();
	} else {
		frappe.msgprint(__("Pop-up blocked — allow pop-ups to print the label."));
	}
}

/** Print production label — export/Raha layout is handled here (GSM bundle path). */
export async function gsmPrintRollLabel(sprName, sprItemRowName, gridRow = null, extra = {}) {
	if (!sprName) {
		frappe.msgprint(__("Create SPRs first."));
		return;
	}
	if (!sprItemRowName) {
		frappe.msgprint(__("Save Row first to enable the label."));
		return;
	}
	if (gridRow && gridRow.produced_length_mtrs) {
		try {
			await frappe.call({
				method:
					"production_entry.production_planning.doctype.shaft_production_run.shaft_production_run.spr_set_item_row_lock",
				args: {
					spr_name: sprName,
					row_name: sprItemRowName,
					locked: 1,
					produced_length_mtrs: gridRow.produced_length_mtrs,
					produced_gsm: gridRow.produced_gsm,
					gross_weight: gridRow.gross_weight,
					net_weight: gridRow.net_weight,
				},
			});
		} catch (e) {
			// print uses saved SPR row
		}
	}
	try {
		const doc =
			production_entry.spr_label && typeof production_entry.spr_label.load_spr_doc === "function"
				? await production_entry.spr_label.load_spr_doc(sprName, { forceRefresh: true })
				: await loadSprDocForGsm(sprName);
		if (!doc) {
			frappe.msgprint(__("Could not load SPR for label print."));
			return;
		}
		const itemRow = (doc.items || []).find((r) => r && r.name === sprItemRowName);
		if (!itemRow) {
			frappe.msgprint(__("Roll row not found on SPR."));
			return;
		}
		let spec = doc._label_template || null;
		if (!spec || !spec.from_template) {
			try {
				const isMix = Number(doc.is_mix_roll) === 1 || doc.is_mix_roll === true;
				const labelName = isMix ? "Default" : doc.custom_label || "Default";
				const r = await frappe.call({
					method:
						"production_entry.production_planning.unified_production_entry_api.get_label_template_print_spec",
					args: { name: labelName },
				});
				spec = (r && r.message) || null;
			} catch (e) {
				spec = null;
			}
		}
		if (_isExportLabelSpec(spec, doc)) {
			await openGsmExportLabel(doc, itemRow, spec || { export_layout: 1, fields: {} });
			return;
		}
		if (production_entry.spr_label && typeof production_entry.spr_label.print_roll === "function") {
			const fabricGsm = cint(
				(gridRow && (gridRow.fabric_gsm || gridRow.custom_fabric_gsm)) ||
					(extra && (extra.fabric_gsm || extra.custom_fabric_gsm)) ||
					0
			);
			const lamGsm = cint(
				(gridRow && (gridRow.lam_gsm || gridRow.custom_lam_gsm || gridRow.lamination_gsm)) ||
					(extra && (extra.lam_gsm || extra.custom_lam_gsm || extra.lamination_gsm)) ||
					0
			);
			const boppGsm = cint(
				(gridRow && (gridRow.bopp_gsm || gridRow.custom_bopp_gsm)) ||
					(extra && (extra.bopp_gsm || extra.custom_bopp_gsm)) ||
					0
			);
			await production_entry.spr_label.print_roll(sprName, sprItemRowName, {
				operator: (extra && extra.operator) || "",
				design_code:
					(gridRow && (gridRow.design_code || gridRow.custom_design_code)) ||
					(extra && extra.design_code) ||
					"",
				design_name:
					(gridRow && (gridRow.design_name || gridRow.custom_design_name)) ||
					(extra && extra.design_name) ||
					"",
				fabric_gsm: fabricGsm,
				lam_gsm: lamGsm,
				bopp_gsm: boppGsm,
				custom_pcs_per_bundle: cint(
					(gridRow && gridRow.custom_pcs_per_bundle) ||
						(extra && extra.custom_pcs_per_bundle) ||
						0
				),
				custom_bundle_per_bora: cint(
					(gridRow && gridRow.custom_bundle_per_bora) ||
						(extra && extra.custom_bundle_per_bora) ||
						0
				),
				custom_sheet_size: String(
					(gridRow && (gridRow.custom_sheet_size || gridRow.sheet_size)) ||
						(extra && (extra.custom_sheet_size || extra.sheet_size)) ||
						""
				).trim(),
			});
			return;
		}
		frappe.msgprint(__("Label print helper not loaded."));
	} catch (e) {
		console.error("gsmPrintRollLabel", e);
		frappe.msgprint(__("Could not open label print."));
	}
}

/** Force desk sticker override (webpack bundle keeps an older inlined copy). */
function loadPeBundleStickerOverride() {
	return new Promise(function (resolve) {
		var ver = "20261128bundle2";
		var s = document.createElement("script");
		s.src = "/assets/production_entry/js/custom_print_sticker.js?v=" + ver + "&t=" + Date.now();
		s.onload = function () {
			if (typeof window.__pe_app_generate_bundle_sticker_flow === "function") {
				frappe.generate_bundle_sticker_flow = window.__pe_app_generate_bundle_sticker_flow;
			}
			resolve();
		};
		s.onerror = function () {
			resolve();
		};
		document.head.appendChild(s);
	});
}

/** Print bundle sticker label (Bundle Stickers row — not single-roll label). */
export async function gsmPrintBundleLabel(sprName, gridRow = null, extra = {}) {
	if (!sprName) {
		frappe.msgprint(__("Create SPRs first."));
		return;
	}
	if (!gridRow || !gridRow.batch_no) {
		frappe.msgprint(__("Bundle batch is missing."));
		return;
	}
	await loadPeBundleStickerOverride();
	if (typeof frappe.generate_bundle_sticker_flow !== "function") {
		await import("./custom_print_sticker.js");
	}
	const doc = await loadSprDocForGsm(sprName);
	if (!doc) {
		frappe.msgprint(__("Could not load SPR for bundle label print."));
		return;
	}
	const hintLabel = String(
		(extra && extra.label_type) ||
			(gridRow && gridRow.label_type) ||
			""
	).trim();
	if (hintLabel && (!doc.custom_label || String(doc.custom_label).toLowerCase() === "default")) {
		doc.custom_label = hintLabel;
	}
	const bundleBatch = String(gridRow.batch_no || "").trim();
	// Never frappe.db.get_list / frappe.client.get_list("Bundle Stickers") — istable
	// child denies direct select for Operator/Supervisor/Co-ordinator.
	let sticker = (doc.bundle_stickers || []).find((bs) => String(bs.batch_no || "").trim() === bundleBatch);
	if (!sticker && bundleBatch) {
		try {
			const res = await frappe.call({
				method:
					"production_entry.production_planning.doctype.shaft_production_run.shaft_production_run.gsm_get_bundle_sticker_for_label",
				args: { shaft_production_run: sprName, bundle_batch_no: bundleBatch },
			});
			sticker = (res && res.message) || null;
		} catch (e) {
			sticker = null;
		}
	}
	// Last resort: synthesize sticker fields from the GSM grid row (no child DT access).
	if (!sticker) {
		sticker = {
			batch_no: bundleBatch,
			combination: gridRow.combination || gridRow.width_label || "",
			rolls_per_bundle: gridRow.pack_count || 0,
			roll_numbers: gridRow.roll_numbers || "",
			produced_length_mtrs: gridRow.produced_length_mtrs || gridRow.meter_roll || 0,
			sticker_bundle_weight: gridRow.net_weight || 0,
			sticker_bundle_gross_weight_kg: gridRow.gross_weight || 0,
			job_id: gridRow.job_id || "",
			gsm: gridRow.gsm || "",
		};
	}
	const frm = { doc, _bundle_label_type: hintLabel || doc.custom_label || "" };
	if (typeof frappe.generate_bundle_sticker_flow === "function") {
		frappe.generate_bundle_sticker_flow(sticker, frm, gridRow);
		return;
	}
	frappe.msgprint(__("Bundle label print module could not be loaded."));
}

/** Print QC / approval label — same format as desk SPR approval label. */
export async function gsmPrintQcLabel(sprName, sprItemRowName, gridRow = null, extra = {}) {
	if (!sprName) {
		frappe.msgprint(__("Create SPRs first."));
		return;
	}
	const options = {
		operator: extra.operator || "",
		supervisor: extra.supervisor || "",
		batch_no: (gridRow && gridRow.batch_no) || extra.batch_no || "",
	};
	if (!sprItemRowName && !options.batch_no) {
		frappe.msgprint(__("Save Row first to enable the QC label."));
		return;
	}
	try {
		if (production_entry.spr_label && typeof production_entry.spr_label.print_qc === "function") {
			await production_entry.spr_label.print_qc(sprName, sprItemRowName, options);
			return;
		}
		frappe.msgprint(__("QC label print helper not loaded."));
	} catch (e) {
		console.error("gsmPrintQcLabel", e);
		frappe.msgprint(__("Could not open QC label print."));
	}
}

/** Print wastage label — shared desk SPR wastage print functions only. */
export async function gsmPrintWastageLabel(sprName, childRowName, tableField, rowData) {
	if (!production_entry.spr_label || typeof production_entry.spr_label.print_wastage !== "function") {
		frappe.msgprint(__("Wastage label print helper not loaded."));
		return;
	}
	await production_entry.spr_label.print_wastage(sprName, childRowName, tableField, rowData);
}

/** Start a Quality Checking form from GSM — uses the session SPR name when known. */
export async function gsmOpenQualityCheck({ sprName, ppId, kind, jobId, session, gridRolls } = {}) {
	let name = String(sprName || "").trim();
	if (!name && ppId) {
		name = await findSprForGsm(ppId, true, session || {});
	}
	if (!name) {
		noSprMessage();
		return;
	}
	const qc = production_entry.spr_quality_check;
	if (!qc) {
		frappe.msgprint(__("Quality Check helper not loaded."));
		return;
	}
	const k = String(kind || "round_gsm");
	if (qc.setGridRolls) {
		qc.setGridRolls(gridRolls || []);
	}
	try {
		if (k === "patty_gsm" && typeof qc.openSprPattyCuttingGsmTesting === "function") {
			await qc.openSprPattyCuttingGsmTesting(name, jobId);
			return;
		}
		if (k === "tensile" && typeof qc.openSprTensileTesting === "function") {
			await qc.openSprTensileTesting(name, jobId);
			return;
		}
		if (
			(k === "colour_spectrum" || k === "color_spectrum") &&
			typeof qc.openSprColourSpectrum === "function"
		) {
			await qc.openSprColourSpectrum(name, jobId);
			return;
		}
		if (typeof qc.openSprRoundCuttingGsmTesting === "function") {
			await qc.openSprRoundCuttingGsmTesting(name, jobId);
			return;
		}
		if (typeof qc.openSprGsmTesting === "function") {
			await qc.openSprGsmTesting(name, jobId);
			return;
		}
		frappe.msgprint(__("Quality Check helper not loaded."));
	} catch (e) {
		console.error("gsmOpenQualityCheck", e);
		frappe.msgprint(__("Could not open Quality Checking."));
	}
}

/** Start Round Cutting GSM Test — same redirect as desk SPR Quality Check. */
export async function gsmOpenGsmTesting(ppId, jobId, session) {
	return gsmOpenQualityCheck({ ppId, kind: "round_gsm", jobId, session });
}

/** Start Round Cutting GSM Test — same as SPR. */
export async function gsmOpenRoundCuttingGsmTesting(ppId, jobId, session) {
	return gsmOpenQualityCheck({ ppId, kind: "round_gsm", jobId, session });
}

/** Start Patty Cutting GSM Test — same as SPR. */
export async function gsmOpenPattyCuttingGsmTesting(ppId, jobId, session) {
	return gsmOpenQualityCheck({ ppId, kind: "patty_gsm", jobId, session });
}

/** Start Tensile Testing — same redirect as desk SPR Quality Check. */
export async function gsmOpenTensileTesting(ppId, jobId, session) {
	return gsmOpenQualityCheck({ ppId, kind: "tensile", jobId, session });
}

/** Start Colour Spectrum — opens Quality Checking with testing_type Colour Spectrum. */
export async function gsmOpenColourSpectrum(ppId, jobId, session) {
	return gsmOpenQualityCheck({ ppId, kind: "colour_spectrum", jobId, session });
}

/** Fix No. of Shaft = 0 on draft SPR roll lines. */
export async function gsmBackfillShaftNumbers(ppId) {
	const sprName = await findSprForGsm(ppId, true);
	if (!sprName) {
		noSprMessage();
		return null;
	}
	const res = await frappe.call({
		method:
			"production_entry.production_planning.doctype.shaft_production_run.shaft_production_run.backfill_spr_roll_shaft_numbers",
		args: { spr_name: sprName },
	});
	const fixed = cint(res?.message?.rows_fixed);
	frappe.show_alert({
		message: fixed
			? __("Fixed {0} roll row(s) on {1}", [fixed, sprName])
			: __("No shaft numbers needed fixing on {0}", [sprName]),
		indicator: fixed ? "green" : "blue",
	});
	return res.message || {};
}

function cint(v) {
	const n = parseInt(v, 10);
	return Number.isFinite(n) ? n : 0;
}
