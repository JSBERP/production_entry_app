// Shared SPR label + doc helpers — desk SPR form and GSM Production Entry use the same paths.
frappe.provide("production_entry.spr_label");

const _WASTAGE_LABEL_FN_CANDIDATES = [
	"print_wastage_label_flow",
	"generate_wastage_sticker_flow",
	"print_patty_wastage_label",
];

const _WASTAGE_CHILD_DOCTYPES = {
	custom_running_patty_wastage: "Running Patty Wastage Row",
	custom_roll_waste: "Roll Waste Row",
};

function _sprLocals() {
	if (typeof locals !== "undefined" && locals) {
		return locals;
	}
	if (typeof window !== "undefined") {
		window.locals = window.locals || {};
		return window.locals;
	}
	return {};
}

function _promisifyModel(method, ...args) {
	return new Promise((resolve) => {
		if (!frappe.model || typeof frappe.model[method] !== "function") {
			resolve();
			return;
		}
		frappe.model[method](...args, () => resolve());
	});
}

function _docMissingChildTables(doc, requireTables) {
	if (!doc || !requireTables || !requireTables.length) {
		return false;
	}
	return requireTables.some((fieldname) => fieldname && !Array.isArray(doc[fieldname]));
}

production_entry.spr_label.load_spr_doc = async function (sprName, options = {}) {
	const spr = String(sprName || "").trim();
	if (!spr) {
		return null;
	}
	const forceRefresh = !!(options && options.forceRefresh);
	const requireTables = (options && options.requireTables) || [];
	let doc = null;
	if (!forceRefresh) {
		try {
			doc = frappe.get_doc("Shaft Production Run", spr);
		} catch (e) {
			doc = null;
		}
		if (doc && Array.isArray(doc.items) && !_docMissingChildTables(doc, requireTables)) {
			return doc;
		}
	}
	// frappe.model.with_doc / frappe.client.get both check Desk read permission on the SPR,
	// which operators are not granted. Load through the GSM endpoint instead.
	const res = await frappe.call({
		method: "production_entry.production_planning.unified_production_entry_api.get_gsm_spr_doc",
		args: { spr_name: spr },
	});
	doc = res.message || null;
	if (!doc) {
		return null;
	}
	const loc = _sprLocals();
	if (!loc["Shaft Production Run"]) {
		loc["Shaft Production Run"] = {};
	}
	loc["Shaft Production Run"][spr] = doc;
	return doc;
};

production_entry.spr_label.find_child_row = function (doc, rowName, preferredField) {
	const child = String(rowName || "").trim();
	if (!doc || !child) {
		return null;
	}
	const preferred = String(preferredField || "").trim();
	if (preferred && Array.isArray(doc[preferred])) {
		const hit = doc[preferred].find((r) => r && r.name === child);
		if (hit) {
			return { row: hit, tableField: preferred };
		}
	}
	for (const [fieldname, rows] of Object.entries(doc)) {
		if (!Array.isArray(rows)) {
			continue;
		}
		const hit = rows.find((r) => r && r.name === child);
		if (hit) {
			return { row: hit, tableField: fieldname };
		}
	}
	return null;
};

production_entry.spr_label.sync_child_row_locals = function (doc, rowName, tableField) {
	const loc = _sprLocals();
	const found = production_entry.spr_label.find_child_row(doc, rowName, tableField);
	if (!found) {
		return null;
	}
	const childDoctype =
		_WASTAGE_CHILD_DOCTYPES[found.tableField] ||
		(tableField === "custom_roll_waste" ? "Roll Waste Row" : "Running Patty Wastage Row");
	if (!loc[childDoctype]) {
		loc[childDoctype] = {};
	}
	loc[childDoctype][rowName] = found.row;
	if (doc && found.tableField && !Array.isArray(doc[found.tableField])) {
		doc[found.tableField] = [];
	}
	if (doc && found.tableField) {
		const rows = doc[found.tableField];
		if (!rows.find((r) => r && r.name === rowName)) {
			rows.push(found.row);
		}
	}
	return found.row;
};

production_entry.spr_label.sync_item_row_locals = function (doc, rowName) {
	const loc = _sprLocals();
	if (!loc["Shaft Production Run Item"]) {
		loc["Shaft Production Run Item"] = {};
	}
	const row = (doc.items || []).find((r) => r.name === rowName);
	if (row) {
		loc["Shaft Production Run Item"][rowName] = row;
	}
	return row || null;
};

production_entry.spr_label.build_frm = function (doc) {
	return { doc, doctype: "Shaft Production Run" };
};

/** Same flow as desk Shaft Production Run Item → print_sticker. */
production_entry.spr_label.print_roll = async function (sprName, rowName, options) {
	const spr = String(sprName || "").trim();
	const row = String(rowName || "").trim();
	if (!spr || !row) {
		frappe.msgprint(__("SPR and roll row are required to print the label."));
		return;
	}
	// Do not call with_doctype — child table has no Role Permissions Manager
	// row and operators get "Shaft Production Run Item insufficient permission".
	// Always reload: a cached SPR still has only the first saved roll.
	const doc = await production_entry.spr_label.load_spr_doc(spr, { forceRefresh: true });
	if (!doc) {
		frappe.msgprint(__("Could not load SPR for label print."));
		return;
	}
	const itemRow = production_entry.spr_label.sync_item_row_locals(doc, row);
	if (!itemRow) {
		frappe.msgprint(__("Roll row not found on SPR."));
		return;
	}
	// Ensure design fields are visible to label COLOR override (BOPP lamination).
	const optCode = String((options && (options.design_code || options.custom_design_code)) || "").trim();
	const optName = String((options && (options.design_name || options.custom_design_name)) || "").trim();
	if (optCode) {
		itemRow.custom_design_code = optCode;
		itemRow.design_code = optCode;
	} else if (!String(itemRow.custom_design_code || itemRow.design_code || "").trim()) {
		itemRow.custom_design_code = String(doc.custom_design_code || "").trim();
		itemRow.design_code = itemRow.custom_design_code;
	}
	if (optName) {
		itemRow.custom_design_name = optName;
		itemRow.design_name = optName;
	} else if (!String(itemRow.custom_design_name || itemRow.design_name || "").trim()) {
		itemRow.custom_design_name = String(doc.custom_design_name || "").trim();
		itemRow.design_name = itemRow.custom_design_name;
	}
	// Lamination label GSM breakdown from PE grid / options when SPI fields are empty.
	const optFabric = cint(
		(options && (options.fabric_gsm || options.custom_fabric_gsm)) || 0
	);
	const optLam = cint(
		(options && (options.lam_gsm || options.custom_lam_gsm || options.lamination_gsm)) || 0
	);
	const optBopp = cint(
		(options && (options.bopp_gsm || options.custom_bopp_gsm)) || 0
	);
	if (optFabric > 0) {
		itemRow.custom_fabric_gsm = optFabric;
		itemRow.fabric_gsm = optFabric;
	}
	if (optLam > 0) {
		itemRow.custom_lam_gsm = optLam;
		itemRow.lam_gsm = optLam;
	}
	if (optBopp > 0) {
		itemRow.custom_bopp_gsm = optBopp;
		itemRow.bopp_gsm = optBopp;
	}
	// Sheet Cutting packing qty from PE grid when SPI fields are empty/stale.
	const optPcs = cint(
		(options && (options.custom_pcs_per_bundle || options.pcs_per_bundle)) || 0
	);
	const optBun = cint(
		(options && (options.custom_bundle_per_bora || options.bundle_per_bora)) || 0
	);
	const optSheet = String(
		(options && (options.custom_sheet_size || options.sheet_size)) || ""
	).trim();
	if (optPcs > 0) {
		itemRow.custom_pcs_per_bundle = optPcs;
	}
	if (optBun > 0) {
		itemRow.custom_bundle_per_bora = optBun;
	}
	if (optSheet) {
		itemRow.custom_sheet_size = optSheet;
	}
	const frm = production_entry.spr_label.build_frm(doc);
	const operatorId = String((options && options.operator) || "").trim();
	if (operatorId) {
		frm.doc._print_operator_id = operatorId;
	}
	// Export / PP Fabric / Raha: call dedicated layout directly (bundle override can miss).
	const spec = doc._label_template || null;
	const fields = (spec && spec.fields) || {};
	const wantPp =
		!!(spec && (spec.export_layout || fields.export_layout)) ||
		(typeof frappe.is_pp_fabric_label_spec === "function" &&
			frappe.is_pp_fabric_label_spec(spec, doc)) ||
		/raha|pp fabric|polypropylene|fabric\s*\/\s*netting/i.test(
			String((spec && (spec.base_template || spec.name)) || doc.custom_label || "")
		);
	if (wantPp && typeof frappe.print_pp_fabric_netting_label === "function") {
		frappe.print_pp_fabric_netting_label(
			itemRow,
			frm,
			spec || {
				name: doc.custom_label,
				base_template: "PP Fabric",
				export_layout: 1,
				from_template: 1,
				fields: fields,
			},
			{
				gsm:
					typeof spr_format_lamination_gsm_label === "function"
						? spr_format_lamination_gsm_label(itemRow, frm, itemRow.gsm || "")
						: itemRow.gsm || "",
				color: itemRow.color || "",
				quality: itemRow.quality || "",
				width_inch: itemRow.width_inch || "",
			},
			fields
		);
		return;
	}
	if (typeof frappe.generate_sticker_flow === "function") {
		frappe.generate_sticker_flow(row, frm);
		return;
	}
	if (
		production_entry.spr_roll_label_print &&
		typeof production_entry.spr_roll_label_print.open === "function"
	) {
		production_entry.spr_roll_label_print.open(spr, row);
		return;
	}
	frappe.msgprint(__("Label print helper not loaded."));
};

/** QC / approval label — same 4x4 approval sticker as desk SPR. */
production_entry.spr_label.print_qc = async function (sprName, rowName, options = {}) {
	const spr = String(sprName || "").trim();
	const row = String(rowName || "").trim();
	if (!spr) {
		frappe.msgprint(__("SPR is required to print the QC label."));
		return;
	}
	if (typeof frappe.generate_approval_label !== "function") {
		try {
			await import("./custom_print_sticker.js");
		} catch (e) {
			/* already bundled on GSM / SPR */
		}
	}
	const doc = await production_entry.spr_label.load_spr_doc(spr);
	if (!doc) {
		frappe.msgprint(__("Could not load SPR for QC label print."));
		return;
	}
	if (row) {
		production_entry.spr_label.sync_item_row_locals(doc, row);
	}
	const frm = production_entry.spr_label.build_frm(doc);
	if (typeof frappe.generate_approval_label === "function") {
		frappe.generate_approval_label(row, frm, options);
		return;
	}
	frappe.msgprint(__("QC label print helper not loaded."));
};

/** Running patty / roll waste labels — desk SPR flow with GSM-safe doc load. */
production_entry.spr_label.print_wastage = async function (sprName, childRowName, tableField, rowData) {
	const spr = String(sprName || "").trim();
	const child = String(childRowName || "").trim();
	tableField = tableField || "custom_running_patty_wastage";
	const hasRowData = rowData && typeof rowData === "object";
	if (!spr || (!child && !hasRowData)) {
		frappe.msgprint(__("SPR and wastage row are required."));
		return;
	}
	if (typeof frappe.print_wastage_row_direct !== "function") {
		try {
			await import("./custom_print_sticker.js");
		} catch (e) {
			/* already bundled on GSM / SPR */
		}
	}
	const doc = await production_entry.spr_label.load_spr_doc(spr, {
		forceRefresh: true,
		requireTables: [tableField],
	});
	if (!doc) {
		frappe.msgprint(__("Could not load SPR for wastage label print."));
		return;
	}
	let wastageRow = child
		? production_entry.spr_label.sync_child_row_locals(doc, child, tableField)
		: null;
	if (!wastageRow && hasRowData) {
		wastageRow = rowData;
	}
	const frm = production_entry.spr_label.build_frm(doc);
	if (wastageRow && typeof frappe.print_wastage_row_direct === "function") {
		frappe.print_wastage_row_direct(wastageRow, frm, tableField);
		return;
	}
	if (child) {
		for (const fnName of _WASTAGE_LABEL_FN_CANDIDATES) {
			if (typeof frappe[fnName] === "function") {
				frappe[fnName](child, frm, tableField);
				return;
			}
		}
	}
	frappe.msgprint(
		__(
			"Wastage label print is not available here. Open the SPR form and use Print Label on the wastage row."
		)
	);
};
