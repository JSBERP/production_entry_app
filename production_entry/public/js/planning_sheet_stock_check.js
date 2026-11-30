/* Planning Sheet — bag process stock check (Manual / Auto with mandatory confirm). */

const PLANNING_BAG_FG_PREFIXES = new Set([
	'200', '201', '202', '203',
	'211', '212', '213', '214', '216', '217',
	'221', '222', '223', '224',
	'231', '232', '233', '241', '242', '225', '226',
]);

const PLANNING_STOCK_CHECK_PROCESSES = new Set([
	'100', '102', '103', '104', '105', '106', '107', '108', '109',
	'113',
	'200', '201', '202', '203', '204', '205',
	'211', '212', '213', '214', '216', '217',
	'221', '222', '223', '224',
	'231', '232', '233',
	'241', '242', '243',
	'251', '252', '253', '254', '255', '256',
	'325', '326',
]);

const PLANNING_ITEM_KNOWN_PREFIXES = new Set([
	...PLANNING_STOCK_CHECK_PROCESSES,
	'225', '226',
]);

const PLANNING_BAG_BOM_PREFIXES = new Set(['100', '102', '103', '104', '105', '106', '107', '108', '109']);

/** Match backend _item_process_prefix (incl. 6000-511-221N…). */
function planning_sheet_item_process_prefix(item_code) {
	const ic = (item_code || '').trim();
	if (!ic) return '';
	if (ic.indexOf('-') >= 0) {
		const segments = ic.split('-');
		for (let i = 0; i < segments.length; i += 1) {
			const segDigits = segments[i].replace(/\D/g, '');
			if (segDigits.length >= 3) {
				const sp = segDigits.substring(0, 3);
				if (PLANNING_ITEM_KNOWN_PREFIXES.has(sp)) return sp;
			}
		}
	}
	const m = ic.match(/^(\d{3})/);
	if (m && PLANNING_ITEM_KNOWN_PREFIXES.has(m[1])) return m[1];
	return '';
}

function planning_sheet_has_bag_fg(frm) {
	const rows = [...(frm.doc.items || []), ...(frm.doc.planned_items || [])];
	for (const r of rows) {
		if (PLANNING_BAG_FG_PREFIXES.has(planning_sheet_item_process_prefix(r.item_code))) return true;
	}
	return false;
}

function planning_sheet_has_bag_bom_rows(frm) {
	const rows = [...(frm.doc.items || []), ...(frm.doc.planned_items || [])];
	for (const r of rows) {
		if (PLANNING_BAG_BOM_PREFIXES.has(planning_sheet_item_process_prefix(r.item_code))) return true;
	}
	return false;
}

function planning_sheet_row_excluded_from_stock(row) {
	const ic = (row.item_code || '').trim().toUpperCase();
	const name = `${row.item_name || ''} ${row.item_code || ''} ${row.quality || ''}`.toUpperCase().replace(/[-\s]/g, '');
	if (name.includes('OEKOTEX')) return true;
	return false;
}

function planning_sheet_is_stock_check_eligible(frm) {
	const rows = [...(frm.doc.items || []), ...(frm.doc.planned_items || [])];
	for (const r of rows) {
		if (planning_sheet_row_excluded_from_stock(r)) continue;
		const ic = (r.item_code || '').trim().toUpperCase();
		if (ic.startsWith('PB') || ic.includes('-PB-')) return true;
		if (PLANNING_STOCK_CHECK_PROCESSES.has(planning_sheet_item_process_prefix(r.item_code))) return true;
	}
	return false;
}

function planning_sheet_toggle_stock_mode_field(frm) {
	const show = planning_sheet_is_stock_check_eligible(frm);
	if (frm.fields_dict.custom_stock_check_mode) {
		frm.toggle_display('custom_stock_check_mode', show);
	}
}

function planning_sheet_stock_esc(v) {
	return frappe.utils.escape_html(v == null ? '' : String(v));
}

function planning_sheet_stock_format_qty(qty, uom) {
	const q = flt(qty);
	const u = (uom || '').trim();
	return u ? `${q} ${planning_sheet_stock_esc(u)}` : String(q);
}

function planning_sheet_stock_batches_html(batches, line, mode) {
	if (!batches || !batches.length) {
		return `<div class="text-muted small">${__('No batch stock found across warehouses.')}</div>`;
	}
	const isAuto = (mode || 'Manual') === 'Auto';
	const rowId = planning_sheet_stock_esc(line.planning_table_row);
	const locked = cint(line.stock_locked);
	const disabled = (isAuto || locked) ? 'disabled' : '';
	const prechecked = {};
	(line.proposed_batches || []).forEach((b) => {
		prechecked[`${b.batch_no}||${b.warehouse}`] = 1;
	});
	const rows = batches.map((b) => {
		const key = `${b.batch_no}||${b.warehouse}`;
		const checked = isAuto && prechecked[key] ? 'checked' : '';
		return `
		<tr>
			<td style="width:28px;">
				<input type="checkbox" class="stock-check-roll" data-row="${rowId}"
					data-batch="${planning_sheet_stock_esc(b.batch_no)}"
					data-warehouse="${planning_sheet_stock_esc(b.warehouse)}"
					data-company="${planning_sheet_stock_esc(b.company)}"
					data-qty="${flt(b.qty)}"
					${checked} ${disabled}/>
			</td>
			<td>${planning_sheet_stock_esc(b.batch_no)}</td>
			<td class="text-right">${flt(b.qty)}</td>
			<td>${planning_sheet_stock_esc(b.warehouse)}</td>
			<td>${planning_sheet_stock_esc(b.company_name || b.company)}</td>
		</tr>`;
	}).join('');
	const selectAll = (!isAuto && !locked) ? `
		<input type="checkbox" class="stock-check-roll-all" data-row="${rowId}" title="${__('Select all rolls')}"/>
	` : '';
	return `
		<table class="table table-bordered table-condensed table-sm stock-check-rolls" style="margin:4px 0 0;font-size:11px;">
			<thead><tr>
				<th style="width:28px;">${selectAll}</th>
				<th>${__('Batch')}</th><th>${__('Qty')}</th><th>${__('Warehouse')}</th><th>${__('Company')}</th>
			</tr></thead>
			<tbody>${rows}</tbody>
		</table>
		<div class="stock-check-roll-summary small" data-row="${rowId}" data-required="${flt(line.required_qty)}" style="margin-top:4px;"></div>`;
}

function planning_sheet_stock_build_inquiry_html(ctx, mode) {
	const isAuto = (mode || ctx.stock_check_mode || 'Manual') === 'Auto';
	let html = `
		<p class="text-muted small">
			${__('Mode')}: <strong>${isAuto ? __('Auto') : __('Manual')}</strong>
			&nbsp;|&nbsp; ${__('Eligible rows')}: ${ctx.eligible_count || 0}
			&nbsp;|&nbsp; ${__('Sufficient')}: ${ctx.sufficient_count || 0}
		</p>
		<p class="text-muted small">${__('Tick the rolls to use for each item. The selected weight can be above or below the required weight. Downstream BOM rows leave production. Nothing is saved until you confirm.')}</p>`;
	for (const grp of (ctx.groups || [])) {
		html += `<div class="stock-check-so-group" style="margin-bottom:12px;">
			<h6 style="margin:8px 0 4px;">${__('SO line')}: ${planning_sheet_stock_esc(grp.sales_order_item)}</h6>`;
		for (const line of (grp.lines || [])) {
			const rowId = planning_sheet_stock_esc(line.planning_table_row);
			const statusCls = line.sufficient ? 'text-success' : 'text-danger';
			const statusTxt = line.sufficient ? __('Sufficient') : __('Short');
			const locked = cint(line.stock_locked);
			html += `
			<div class="stock-check-row border rounded p-2 mb-2" data-row="${rowId}">
				<strong>${planning_sheet_stock_esc(line.item_code)}</strong>
				<span class="badge badge-secondary">${planning_sheet_stock_esc(line.process)}</span>
				${locked ? `<span class="badge badge-info">${__('Stock')}</span>` : ''}
				<br>
				<span class="small">${planning_sheet_stock_esc(line.item_name)}</span><br>
				${__('Required')}: <strong>${planning_sheet_stock_format_qty(line.required_qty, line.uom)}</strong>
				&nbsp;|&nbsp; ${__('Available (all sites)')}: <strong>${flt(line.available_qty)}</strong>
				&nbsp;|&nbsp; <span class="${statusCls}">${statusTxt}</span>
				${planning_sheet_stock_batches_html(line.batches, line, mode)}
			</div>`;
		}
		html += '</div>';
	}
	return html;
}

function planning_sheet_stock_refresh_roll_totals($wrapper) {
	$wrapper.find('.stock-check-roll-summary').each(function () {
		const rowId = $(this).attr('data-row');
		const required = flt($(this).attr('data-required'));
		let selected = 0;
		let count = 0;
		const rolls = $wrapper.find(`.stock-check-roll[data-row="${rowId}"]`);
		rolls.each(function () {
			if ($(this).is(':checked')) {
				selected += flt($(this).attr('data-qty'));
				count += 1;
			}
		});
		const enough = required > 0 && selected + 1e-9 >= required;
		const cls = enough ? 'text-success' : 'text-muted';
		$(this)
			.removeClass('text-success text-muted text-danger')
			.addClass(count && !enough ? 'text-danger' : cls)
			.html(`${__('Selected')}: <strong>${flt(selected, 3)}</strong> / ${__('Required')}: <strong>${flt(required, 3)}</strong> (${count} ${__('rolls')})`);
		const allOn = rolls.length > 0 && count === rolls.length;
		$wrapper.find(`.stock-check-roll-all[data-row="${rowId}"]`).prop('checked', allOn);
	});
}

function planning_sheet_stock_bind_roll_checks($wrapper) {
	$wrapper.off('.stockcheck');
	$wrapper.on('change.stockcheck', '.stock-check-roll', function () {
		planning_sheet_stock_refresh_roll_totals($wrapper);
	});
	$wrapper.on('change.stockcheck', '.stock-check-roll-all', function () {
		const rowId = $(this).attr('data-row');
		const on = $(this).is(':checked');
		$wrapper.find(`.stock-check-roll[data-row="${rowId}"]`).prop('checked', on);
		planning_sheet_stock_refresh_roll_totals($wrapper);
	});
	planning_sheet_stock_refresh_roll_totals($wrapper);
}

function planning_sheet_stock_collect_selections($wrapper) {
	const byRow = {};
	$wrapper.find('.stock-check-roll:checked').each(function () {
		const el = $(this);
		const rowId = el.attr('data-row');
		if (!rowId) return;
		if (!byRow[rowId]) {
			byRow[rowId] = {
				planning_table_row: rowId,
				required_qty: flt($wrapper.find(`.stock-check-roll-summary[data-row="${rowId}"]`).attr('data-required')),
				batches: [],
			};
		}
		byRow[rowId].batches.push({
			batch_no: el.attr('data-batch') || '',
			warehouse: el.attr('data-warehouse') || '',
			company: el.attr('data-company') || '',
			qty: flt(el.attr('data-qty')),
		});
	});
	return Object.keys(byRow).map((rowId) => {
		const sel = byRow[rowId];
		sel.selected_qty = sel.batches.reduce((sum, b) => sum + flt(b.qty), 0);
		return sel;
	});
}

function planning_sheet_stock_show_confirm_dialog(frm, preview, mode, selections, inquiryDialog) {
	const lines = preview.preview_lines || [];
	if (!lines.length) {
		frappe.msgprint(__('No rows selected for stock assignment.'));
		return;
	}
	let tableRows = '';
	for (const pl of lines) {
		const picks = pl.proposed_batches || [];
		const rollTxt = picks.length
			? picks.map((b) => `${planning_sheet_stock_esc(b.batch_no)} (${flt(b.qty)}) @ ${planning_sheet_stock_esc(b.warehouse)}`).join('<br>')
			: '—';
		const cascade = (pl.cascade || []).map((c) => c.item_code).join(', ');
		tableRows += `
			<tr class="${pl.can_apply ? '' : 'text-muted'}">
				<td>${pl.can_apply ? __('Yes') : __('No')}</td>
				<td>${planning_sheet_stock_esc(pl.item_code)} (${planning_sheet_stock_esc(pl.process)})</td>
				<td>${planning_sheet_stock_format_qty(pl.required_qty, pl.uom)}</td>
				<td>${flt(pl.selected_qty || 0)}</td>
				<td class="small">${rollTxt}</td>
				<td class="small">${planning_sheet_stock_esc(cascade || '—')}</td>
			</tr>`;
	}
	const confirm = new frappe.ui.Dialog({
		title: __('Confirm Stock Assignment'),
		size: 'large',
		fields: [{
			fieldtype: 'HTML',
			fieldname: 'summary',
			options: `
				<p>${__('Review the selected rolls before saving. The selected weight can be above or below the required weight. Downstream BOM rows will also be set to Stock.')}</p>
				<table class="table table-bordered table-condensed">
					<thead><tr>
						<th>${__('Apply')}</th><th>${__('Item')}</th><th>${__('Required')}</th>
						<th>${__('Selected')}</th><th>${__('Rolls')}</th><th>${__('Cascade')}</th>
					</tr></thead>
					<tbody>${tableRows}</tbody>
				</table>`,
		}],
		primary_action_label: __('Confirm & Apply Stock'),
		primary_action() {
			if (!preview.can_apply_any) {
				frappe.msgprint({
					title: __('Cannot apply'),
					message: __('Select at least one roll before applying stock.'),
					indicator: 'orange',
				});
				return;
			}
			const method = mode === 'auto'
				? 'production_entry.production_planning.planning_stock_check.apply_planning_sheet_stock_auto'
				: 'production_entry.production_planning.planning_stock_check.apply_planning_sheet_stock_selections';
			const args = {
				planning_sheet_name: frm.doc.name,
				confirmed: 1,
			};
			if (mode !== 'auto') {
				args.selections_json = JSON.stringify(selections);
			}
			frappe.call({
				method,
				args,
				freeze: true,
				freeze_message: __('Applying Stock movement...'),
				callback(r) {
					if (r.exc) return;
					const m = r.message || {};
					confirm.hide();
					if (inquiryDialog) inquiryDialog.hide();
					frappe.show_alert({
						message: __('Stock applied on {0} row(s). Batch, warehouse and company are saved on each row.', [m.count || 0]),
						indicator: 'green',
					});
					if (typeof ps_reload_planning_sheet_doc === 'function') {
						ps_reload_planning_sheet_doc(frm);
					} else {
						frm.reload_doc();
					}
				},
			});
		},
		secondary_action_label: __('Go Back'),
		secondary_action() {
			confirm.hide();
		},
	});
	confirm.show();
}

function open_planning_sheet_clear_stock(frm) {
	if (!frm || !frm.doc || !frm.doc.name) return;
	frappe.confirm(
		__('Reset all Stock rows on this sheet back to Transfer/Despatch?'),
		() => {
			frappe.call({
				method: 'production_entry.production_planning.planning_stock_check.clear_planning_sheet_stock',
				args: {
					planning_sheet_name: frm.doc.name,
					planning_table_rows_json: '[]',
					confirmed: 1,
				},
				freeze: true,
				freeze_message: __('Clearing Stock movement...'),
				callback(res) {
					if (res.exc) return;
					const m = res.message || {};
					frappe.show_alert({
						message: __('Cleared Stock on {0} row(s).', [m.count || 0]),
						indicator: 'green',
					});
					if (typeof ps_reload_planning_sheet_doc === 'function') {
						ps_reload_planning_sheet_doc(frm);
					} else {
						frm.reload_doc();
					}
				},
			});
		}
	);
}

function open_planning_sheet_stock_check_dialog(frm) {
	if (!frm || !frm.doc || !frm.doc.name) return;
	frappe.call({
		method: 'production_entry.production_planning.planning_stock_check.get_planning_sheet_stock_check_context',
		args: { planning_sheet_name: frm.doc.name },
		freeze: true,
		freeze_message: __('Loading stock availability...'),
		callback(r) {
			if (r.exc) return;
			const ctx = r.message || {};
			const mode = frm.doc.custom_stock_check_mode || ctx.stock_check_mode || 'Manual';
			const d = new frappe.ui.Dialog({
				title: __('Check Stock'),
				size: 'extra-large',
				fields: [{ fieldtype: 'HTML', fieldname: 'body' }],
			});
			const render = () => {
				const $body = d.fields_dict.body.$wrapper;
				$body.html(planning_sheet_stock_build_inquiry_html(ctx, mode));
				planning_sheet_stock_bind_roll_checks($body);
			};
			render();
			d.set_primary_action(mode === 'Auto' ? __('Review eligible rows') : __('Review & Set Stock'), () => {
				const isAuto = mode === 'Auto';
				const selections = isAuto ? [] : planning_sheet_stock_collect_selections(d.fields_dict.body.$wrapper);
				if (!isAuto && !selections.length) {
					frappe.msgprint(__('Select at least one roll.'));
					return;
				}
				frappe.call({
					method: 'production_entry.production_planning.planning_stock_check.preview_planning_sheet_stock_apply',
					args: {
						planning_sheet_name: frm.doc.name,
						selections_json: JSON.stringify(selections),
						mode: isAuto ? 'auto' : 'manual',
					},
					freeze: true,
					callback(res) {
						if (res.exc) return;
						planning_sheet_stock_show_confirm_dialog(frm, res.message || {}, isAuto ? 'auto' : 'manual', selections, d);
					},
				});
			});
			d.show();
		},
	});
}

function planning_sheet_apply_stock_grid_ui(frm, options) {
	if (!frm || !frm.doc) return;
	const opts = options || {};
	['items', 'planned_items'].forEach((table) => {
		const fd = frm.fields_dict[table];
		const grid = fd && fd.grid;
		if (!grid) return;
		const cdt = grid.doctype;
		const rows = frm.doc[table] || [];
		const hasStock = rows.some((r) => cint(r.custom_stock_locked) || (r.custom_movement_type || '') === 'Stock');
		['custom_stock_batch_no', 'custom_stock_warehouse', 'custom_stock_company', 'custom_stock_batches'].forEach((fn) => {
			if (!frappe.meta.get_docfield(cdt, fn)) return;
			try {
				grid.update_docfield_property(fn, 'hidden', 0);
				grid.update_docfield_property(fn, 'in_list_view', hasStock ? 1 : 0);
				grid.update_docfield_property(fn, 'read_only', 1);
			} catch (e) { /* ignore */ }
		});
	});
	if (!opts.skip_reapply) {
		const pg = typeof production_entry !== 'undefined' && production_entry.planning_sheet_process_grid;
		if (pg && typeof pg.enforce === 'function') {
			pg.enforce(frm);
		} else if (pg && typeof pg.apply_both === 'function') {
			pg.apply_both(frm);
		}
	}
}

function register_planning_sheet_stock_check_button(frm, options) {
	if (!frm || !frm.doc || !frm.doc.name || frm.is_new()) return;
	const opts = options || {};
	planning_sheet_toggle_stock_mode_field(frm);
	if (!opts.grids_only) {
		planning_sheet_apply_stock_grid_ui(frm);
	}
	if (!planning_sheet_is_stock_check_eligible(frm)) return;
	try {
		frm.remove_custom_button(__('Check Stock'), __('Actions'));
		frm.remove_custom_button(__('Clear Stock'), __('Actions'));
	} catch (e) { /* ignore */ }
	frm.add_custom_button(__('Check Stock'), () => open_planning_sheet_stock_check_dialog(frm), __('Actions'));
	frm.add_custom_button(__('Clear Stock'), () => open_planning_sheet_clear_stock(frm), __('Actions'));
}

function planning_sheet_block_manual_stock(frm, cdt, cdn) {
	const row = frappe.get_doc(cdt, cdn);
	if (!row) return;
	if ((row.custom_movement_type || '') === 'Stock' && !cint(row.custom_stock_locked)) {
		frappe.show_alert({
			message: __('Use Actions → Check Stock, confirm availability, then apply Stock.'),
			indicator: 'orange',
		});
		frappe.model.set_value(cdt, cdn, 'custom_movement_type', 'Transfer');
	}
}

frappe.ui.form.on('Planning sheet', {
	refresh(frm) {
		if (frm._ps_enforcing_grids || frm._cg_repopulating_grid) {
			return;
		}
		setTimeout(() => register_planning_sheet_stock_check_button(frm), 500);
		setTimeout(() => register_planning_sheet_stock_check_button(frm), 1200);
	},
	custom_stock_check_mode() {
		/* saved on form; dialog reads frm.doc on open */
	},
});

frappe.ui.form.on('Planning Table', {
	custom_movement_type(frm, cdt, cdn) {
		planning_sheet_block_manual_stock(frm, cdt, cdn);
	},
});

frappe.ui.form.on('Planning sheet Item', {
	custom_movement_type(frm, cdt, cdn) {
		planning_sheet_block_manual_stock(frm, cdt, cdn);
	},
});
