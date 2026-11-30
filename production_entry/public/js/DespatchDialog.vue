<template>
  <Teleport to="body">
    <div v-if="modelValue" class="tl-overlay" @click.self="close">
      <div class="tl-dialog" role="dialog" aria-modal="true" aria-labelledby="tl-despatch-title">
      <div class="tl-header">
        <h3 id="tl-despatch-title">Despatch rows</h3>
        <button type="button" class="tl-close" @click="close">✕</button>
      </div>
      <div class="tl-filters">
        <input v-model="dlgClub" type="text" placeholder="Filter Clubbing Sheet ID" @keydown.enter.prevent="applyClubFilter" />
        <input
          v-model="dlgParty"
          type="text"
          placeholder="Filter order code (Enter / Refresh)"
          @keydown.enter.prevent="loadRows"
        />
        <input
          v-model="dlgCustomer"
          type="text"
          placeholder="Filter customer (Enter / Refresh)"
          @keydown.enter.prevent="loadRows"
        />
        <button type="button" class="cc-clear-btn" :disabled="loading" @click="applyClubFilter">Apply club</button>
        <button type="button" class="cc-clear-btn" :disabled="loading || !hasSelection" @click="clearSelection">Clear selection</button>
        <button type="button" class="cc-clear-btn" :disabled="loading" @click="loadRows">Refresh list</button>
        <label class="tl-other-dates" title="Also list Despatch lines for this order/club planned on other days/months">
          <input v-model="includeOtherDates" type="checkbox" @change="loadRows" />
          Include other dates
        </label>
      </div>
      <p v-if="dlgClub.trim()" class="tl-muted tl-club-hint">
        Apply club pre-selects ready rows and loads FG batches — uncheck any order to leave out, then Submit.
      </p>
      <p class="tl-muted tl-club-hint">
        List matches this Production Table view
        <template v-if="!includeOtherDates"> — tick <strong>Include other dates</strong> only if you need lines planned outside this month/day.</template>
        <template v-else> — including matching lines from other planned dates.</template>
      </p>
      <div class="tl-company-row">
        <label>From company</label>
        <select v-model="fromCompany" class="tl-select">
          <option value="">—</option>
          <option v-for="c in companies" :key="c.name" :value="c.name">{{ c.name }}</option>
        </select>
      </div>
      <p v-if="loading" class="tl-muted">Loading…</p>
      <p v-else-if="!rows.length" class="tl-muted">
        No rows with movement <strong>Despatch</strong> for this table view (SPR submitted). Check month/unit filters or Planning Sheet movement.
      </p>
      <div v-else class="tl-table-wrap">
        <table class="tl-table">
          <thead>
            <tr>
              <th></th>
              <th>Clubbing Sheet ID</th>
              <th>Order Code</th>
              <th>Customer</th>
              <th>Quality</th>
              <th>Colour</th>
              <th>GSM</th>
              <th>Width</th>
              <th>SPR</th>
              <th>Status</th>
              <th>Batches</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in filteredRows" :key="rowSelectionId(row)">
              <td>
                <input
                  type="checkbox"
                  :disabled="!isSelected(row) && !row.can_despatch"
                  :checked="isSelected(row)"
                  @change="toggleRow(row, $event)"
                />
              </td>
              <td>{{ row.clubbing_sheet || "—" }}</td>
              <td>{{ row.party_code }}</td>
              <td>{{ row.customer_name }}</td>
              <td>{{ rowAttrs(row).quality }}</td>
              <td>{{ rowAttrs(row).color }}</td>
              <td>{{ rowAttrs(row).gsm }}</td>
              <td>{{ rowAttrs(row).width }}</td>
              <td>{{ row.spr_name || "—" }}</td>
              <td><span :class="statusClass(row)">{{ statusLabel(row) }}</span></td>
              <td class="tl-batch-cell">
                <template v-if="row.can_despatch">
                  <button type="button" class="cc-clear-btn" @click="ensureSelectAndOpenBatches(row)">
                    {{
                      isSelected(row) && batchSummary(row)
                        ? "Edit batches"
                        : isSelected(row)
                          ? "Select batches"
                          : "Select batches"
                    }}
                  </button>
                  <div v-if="batchSummary(row)" class="tl-batch-summary">{{ batchSummary(row) }}</div>
                </template>
                <span v-else class="tl-muted">{{ row.despatch_block_reason || "—" }}</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <div v-if="batchPickerOpenFor" class="tl-batch-panel">
        <div class="tl-batch-panel-head">
          <div>
            <strong>Select batches</strong>
            <span class="tl-batch-meta">
              {{ batchPickerRow?.party_code }} · {{ batchPickerRow?.customer_name }}
              <template v-if="batchPickerRow?.spr_name"> · {{ batchPickerRow.spr_name }}</template>
            </span>
            <div v-if="batchPickerRow?._isSprGroup && batchPickerRow.item_codes?.length" class="tl-batch-items">
              Items: {{ batchPickerRow.item_codes.join(", ") }}
            </div>
          </div>
          <div class="tl-batch-head-actions">
            <button type="button" class="cc-clear-btn tl-batch-mini" @click="selectAllBatches">Select all</button>
            <button type="button" class="cc-clear-btn tl-batch-mini" @click="clearAllBatches">Clear</button>
            <label class="tl-batch-toggle">
              <input type="radio" value="spr" v-model="batchSource" @change="reloadBatches" />
              SPR produced
            </label>
            <label class="tl-batch-toggle">
              <input type="radio" value="other" v-model="batchSource" @change="reloadBatches" />
              Other batches
            </label>
            <button type="button" class="tl-close" @click="closeBatchPicker">✕</button>
          </div>
        </div>
        <p v-if="batchLoading" class="tl-muted">Loading batches…</p>
        <p v-else-if="!batchOptions.length" class="tl-block">
          No batches available for this line
          <template v-if="batchPickerRow">
            ({{ rowAttrs(batchPickerRow).quality }} / {{ rowAttrs(batchPickerRow).color }} /
            {{ rowAttrs(batchPickerRow).gsm }} GSM / {{ rowAttrs(batchPickerRow).width }}″).
          </template>
          <span v-if="batchEmptyHint" class="tl-muted"><br />{{ batchEmptyHint }}</span>
          If rolls were already submitted for approval they stay reserved. Try <strong>Other batches</strong>
          only for stock not on this SPR/line, or open the SPR and confirm Batch No on produced rolls.
        </p>
        <div v-else class="tl-batch-table-wrap">
          <table class="tl-batch-table">
            <thead>
              <tr>
                <th></th>
                <th>Batch No</th>
                <th>Quality</th>
                <th>Colour</th>
                <th>GSM</th>
                <th>Width</th>
                <th class="text-right">Net / Avail (Kg)</th>
                <th class="text-right">Despatch Qty (Kg)</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="b in batchOptions" :key="b.batch_no" :class="{ 'is-selected': b.selected }" @click="toggleBatchRow(b)">
                <td><input type="checkbox" v-model="b.selected" @click.stop /></td>
                <td class="tl-batch-no">{{ b.batch_no }}</td>
                <td>{{ b.quality || "—" }}</td>
                <td>{{ b.color || "—" }}</td>
                <td>{{ b.gsm || "—" }}</td>
                <td>{{ formatWidth(b.width_inch) }}</td>
                <td class="text-right">{{ formatQty(b.available_qty) }}</td>
                <td class="text-right" @click.stop>
                  <input type="number" class="tl-batch-qty-input" step="0.001" min="0.001" :disabled="!b.selected" v-model.number="b.qty" />
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <div class="tl-batch-summary-bar" v-if="batchOptions.length">
          <span>No of rolls: <strong>{{ batchPickerTotals.count }}</strong> / {{ batchOptions.length }}</span>
          <span>Total weight: <strong>{{ formatQty(batchPickerTotals.qty) }}</strong> / {{ formatQty(batchPickerTotals.totalQty) }} Kg</span>
        </div>
        <div class="tl-batch-panel-foot">
          <button type="button" class="cc-clear-btn" @click="closeBatchPicker">Cancel</button>
          <button type="button" class="cc-save-arrange-btn" :disabled="!batchApplyEnabled" @click="applyBatches">
            Apply {{ batchPickerTotals.count || "" }} roll(s)
          </button>
        </div>
      </div>

      <div class="tl-footer">
        <button type="button" class="cc-clear-btn" @click="close">Cancel</button>
        <button type="button" class="cc-save-arrange-btn" :disabled="submitting" @click="submit">
          {{ submitting ? "Submitting…" : "Submit for despatch approval" }}
        </button>
      </div>
      </div>
    </div>
  </Teleport>
</template>

<script setup>
import { computed, ref, watch } from "vue";
import {
  rowSelectionId,
  buildLogisticsSubmitLines,
} from "./logistics_spr_group.js";

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  boardKind: { type: String, default: "production" },
  filterContext: { type: Object, default: () => ({}) },
  prefill: { type: Object, default: () => ({}) },
});

const emit = defineEmits(["update:modelValue", "submitted"]);

const API = "production_entry.production_planning.despatch_logistics";
const COMP_API = "production_entry.production_planning.transfer_logistics";

const loading = ref(false);
const submitting = ref(false);
const rows = ref([]);
const companies = ref([]);
const fromCompany = ref("");
const dlgParty = ref("");
const dlgCustomer = ref("");
const dlgClub = ref("");
/** Off = same dates as Production Table board; on = also pull other months for order/club search. */
const includeOtherDates = ref(false);
const selection = ref({});
const batchPickerOpenFor = ref("");
const batchPickerRow = ref(null);
const batchOptions = ref([]);
const batchLoading = ref(false);
const batchSource = ref("spr");
const batchEmptyHint = ref("");

// One dialog row per planning line (quality/colour/GSM/width) so Select batches
// stays line-specific. Do not merge different GSM/width lines that share an SPR.
const displayRows = computed(() => rows.value || []);

const filteredRows = computed(() => {
  const pc = (dlgParty.value || "").trim().toLowerCase();
  const cu = (dlgCustomer.value || "").trim().toLowerCase();
  const club = (dlgClub.value || "").trim().toLowerCase();
  return displayRows.value.filter((r) => {
    if (pc && !(r.party_code || "").toLowerCase().includes(pc)) return false;
    if (cu && !(r.customer_name || "").toLowerCase().includes(cu)) return false;
    if (club && !rowMatchesClubFilter(r, club)) return false;
    return true;
  });
});

const batchApplyEnabled = computed(() => {
  const picked = batchOptions.value.filter((b) => b.selected);
  return picked.length > 0 && picked.every((b) => b.batch_no && ltn(b.qty) > 0);
});

const batchPickerTotals = computed(() => {
  const all = batchOptions.value;
  const picked = all.filter((b) => b.selected && ltn(b.qty) > 0);
  return {
    count: picked.length,
    qty: picked.reduce((a, b) => a + ltn(b.qty), 0),
    totalQty: all.reduce((a, b) => a + (ltn(b.available_qty) || ltn(b.qty)), 0),
  };
});

const canSubmit = computed(() => {
  if (!(fromCompany.value || "").trim()) return false;
  const entries = Object.values(selection.value);
  if (!entries.length) return false;
  return entries.every((s) => Array.isArray(s.batches) && s.batches.length > 0);
});

const hasSelection = computed(() => Object.keys(selection.value || {}).length > 0);

/** Club filter matches clubbing sheet id OR order code (server treats them interchangeably). */
function rowMatchesClubFilter(row, clubLc) {
  if (!clubLc) return true;
  const club = String(row?.clubbing_sheet || "").toLowerCase();
  const party = String(row?.party_code || "").toLowerCase();
  return club.includes(clubLc) || party.includes(clubLc);
}

function fetchSprBatchesForRow(row) {
  return new Promise((resolve) => {
    frappe.call({
      method: `${API}.get_despatch_spr_batches`,
      args: {
        spr_name: row.spr_name,
        item_code: row.item_code || "",
        party_code: row.party_code,
        from_company: fromCompany.value,
        quality: row.quality || "",
        color: row.color || "",
        gsm: row.gsm || 0,
        width_inch: row.width_inch || 0,
      },
      callback: (r) => resolve(r.message || []),
      error: () => resolve([]),
    });
  });
}

function batchesFromApi(list) {
  return (list || [])
    .filter((b) => b && b.batch_no && ltn(b.available_qty ?? b.qty) > 0)
    .map((b) => ({
      batch_no: b.batch_no,
      qty: ltn(b.available_qty ?? b.qty),
      net_weight: ltn(b.available_qty ?? b.qty),
      item_code: b.item_code || "",
      quality: b.quality || "",
      color: b.color || "",
      gsm: b.gsm || "",
      width_inch: b.width_inch || 0,
      spr_name: b.spr_name || "",
    }));
}

function ltn(v) {
  const n = parseFloat(v);
  return Number.isFinite(n) ? n : 0;
}

function formatQty(q) {
  return String(Math.round(ltn(q) * 1000) / 1000);
}

function isSelected(row) {
  return Boolean(selection.value[rowSelectionId(row)]);
}

function batchSummary(row) {
  const sel = selection.value[rowSelectionId(row)];
  if (!sel?.batches?.length) return "";
  return sel.batches.map((b) => `${b.batch_no} · ${formatQty(b.qty)} kg`).join("; ");
}

function statusLabel(row) {
  const st = String(row.despatch_status || "").trim();
  const stLc = st.toLowerCase();
  const block = String(row.despatch_block_reason || "");
  const noBalance = Number(row.has_balance_batches) === 0;
  const reservedMsg =
    /already on Despatch Approval/i.test(block) || /No balance rolls left/i.test(block);
  // All rolls for this line already on Despatch Approval — never "Balance ready"
  if (
    noBalance &&
    (stLc === "approved" || stLc === "despatched" || reservedMsg)
  ) {
    return "Fully reserved";
  }
  // Prior lot approved/despatched but remaining free rolls can still be picked
  if (
    row.can_despatch &&
    !noBalance &&
    (stLc === "approved" || stLc === "despatched")
  ) {
    return "Balance ready";
  }
  if (st) return st;
  if (!row.can_despatch) return row.despatch_block_reason || "Blocked";
  return "Ready";
}

function statusClass(row) {
  const st = String(row.despatch_status || "").toLowerCase();
  const label = statusLabel(row);
  if (label === "Fully reserved") return "tl-transferred";
  if (st === "pending approval" || st === "draft") return "tl-warn";
  if (row.can_despatch && (st === "approved" || st === "despatched")) return "tl-ok";
  if (st === "approved" || st === "despatched" || st === "draft dn") return "tl-transferred";
  return row.can_despatch ? "tl-ok" : "tl-block";
}

/** Flip a dialog row to Fully reserved when the picker finds no free SPR batches. */
function markRowFullyReserved(row) {
  if (!row) return;
  row.has_balance_batches = 0;
  row.can_despatch = false;
  row.despatch_block_reason =
    "No balance rolls left — all batches for this line are already on Despatch Approval";
  if (!String(row.despatch_status || "").trim()) {
    row.despatch_status = "Approved";
  }
  // Drop any in-progress selection for this line
  const id = rowSelectionId(row);
  if (selection.value[id]) {
    const next = { ...selection.value };
    delete next[id];
    selection.value = next;
  }
}

function toggleRow(row, ev) {
  const id = rowSelectionId(row);
  // Always allow unselect (not locked by Apply club)
  if (!ev.target.checked) {
    const next = { ...selection.value };
    delete next[id];
    selection.value = next;
    if (batchPickerOpenFor.value === id) closeBatchPicker();
    return;
  }
  if (!row.can_despatch) {
    ev.target.checked = false;
    frappe.msgprint(row.despatch_block_reason || "Cannot despatch this row.");
    return;
  }
  selection.value = { ...selection.value, [id]: { row, batches: selection.value[id]?.batches || [] } };
}

function clearSelection() {
  selection.value = {};
  closeBatchPicker();
}

function openBatchPicker(row) {
  batchPickerRow.value = row;
  batchPickerOpenFor.value = rowSelectionId(row);
  batchSource.value = "spr";
  batchEmptyHint.value = "";
  reloadBatches();
}

function ensureSelectAndOpenBatches(row) {
  if (!row.can_despatch) {
    frappe.msgprint(row.despatch_block_reason || "Cannot despatch this row.");
    return;
  }
  const id = rowSelectionId(row);
  if (!selection.value[id]) {
    selection.value = { ...selection.value, [id]: { row, batches: [] } };
  }
  openBatchPicker(row);
}

function reloadBatches() {
  const row = batchPickerRow.value;
  if (!row) return;
  batchLoading.value = true;
  batchOptions.value = [];
  batchEmptyHint.value = "";
  const existing = selection.value[rowSelectionId(row)]?.batches || [];
  const existingMap = {};
  existing.forEach((b) => {
    existingMap[b.batch_no] = b;
  });
  if (batchSource.value === "other" && row._isSprGroup && (row.item_codes || []).length > 1) {
    const itemCodes = row.item_codes || [];
    let loadFailed = false;
    let loadErrorMsg = "";
    Promise.all(
      itemCodes.map(
        (ic) =>
          new Promise((resolve) => {
            frappe.call({
              method: `${API}.get_despatch_other_batches`,
              args: {
                item_code: ic,
                from_company: fromCompany.value,
                party_code: row.party_code,
              },
              callback: (r) => resolve(r.message || []),
              error: (err) => {
                loadFailed = true;
                loadErrorMsg =
                  (err && (err.message || err._server_messages)) ||
                  "Server error while loading batches.";
                resolve([]);
              },
            });
          })
      )
    ).then((lists) => {
      batchLoading.value = false;
      if (loadFailed) {
        batchOptions.value = [];
        batchEmptyHint.value = loadErrorMsg || "Server error while loading batches.";
        frappe.msgprint({
          title: __("Batch load failed"),
          indicator: "red",
          message: batchEmptyHint.value,
        });
        return;
      }
      const seen = new Set();
      const merged = [];
      lists.flat().forEach((b) => {
        const key = `${b.batch_no}::${b.item_code || ""}`;
        if (!b.batch_no || seen.has(key)) return;
        seen.add(key);
        merged.push(b);
      });
      applyLoadedBatches(merged, row, existingMap);
      if (!merged.length) {
        batchEmptyHint.value = `No stock batches for items: ${itemCodes.join(", ")}`;
      }
    });
    return;
  }

  const method =
    batchSource.value === "other"
      ? `${API}.get_despatch_other_batches`
      : `${API}.get_despatch_spr_batches`;
  const lineItemCode = row._isSprGroup
    ? (row.item_codes || []).length === 1
      ? (row.item_codes || [])[0]
      : row.item_code || ""
    : row.item_code || "";
  const args =
    batchSource.value === "other"
      ? {
          item_code: lineItemCode,
          from_company: fromCompany.value,
          party_code: row.party_code,
        }
      : {
          spr_name: row.spr_name,
          item_code: lineItemCode,
          party_code: row.party_code,
          from_company: fromCompany.value,
          quality: row.quality || "",
          color: row.color || "",
          gsm: row.gsm || 0,
          width_inch: row.width_inch || 0,
        };
  frappe.call({
    method,
    args,
    callback: (r) => {
      const batches = r.message || [];
      applyLoadedBatches(batches, row, existingMap);
      batchLoading.value = false;
      if (!batches.length) {
        const st = String(row.despatch_status || "").toLowerCase();
        // Confirm rolls exist but are reserved → Fully reserved (not Balance ready)
        if (batchSource.value === "spr" && row.spr_name) {
          frappe.call({
            method: `${API}.get_despatch_spr_batches`,
            args: { ...args, include_reserved: 1 },
            callback: (r2) => {
              const reserved = r2.message || [];
              if (reserved.length) {
                markRowFullyReserved(row);
                batchEmptyHint.value =
                  "All rolls for this quality/colour/GSM/width are already on Despatch Approval (reserved). No balance left.";
              } else if (st === "approved" || st === "despatched") {
                markRowFullyReserved(row);
                batchEmptyHint.value =
                  "All rolls for this quality/colour/GSM/width are already on Despatch Approval (reserved). No balance left.";
              } else {
                batchEmptyHint.value = `Checked ${row.spr_name} for item ${lineItemCode || "—"} / order ${row.party_code || "—"} (${row.quality || "—"} / ${row.gsm || "—"} GSM / ${row.width_inch || "—"}″).`;
              }
            },
          });
        } else if (st === "approved" || st === "despatched") {
          markRowFullyReserved(row);
          batchEmptyHint.value =
            "All rolls for this quality/colour/GSM/width are already on Despatch Approval (reserved). No balance left.";
        } else if (row.spr_name) {
          batchEmptyHint.value = `Checked ${row.spr_name} for item ${lineItemCode || "—"} / order ${row.party_code || "—"} (${row.quality || "—"} / ${row.gsm || "—"} GSM / ${row.width_inch || "—"}″).`;
        } else {
          batchEmptyHint.value = "";
        }
      }
    },
    error: (err) => {
      batchLoading.value = false;
      batchEmptyHint.value = (err && err.message) || "Server error while loading batches.";
      frappe.msgprint({
        title: "Batch load failed",
        indicator: "red",
        message: batchEmptyHint.value,
      });
    },
  });
}

function applyLoadedBatches(batches, row, existingMap) {
  batchOptions.value = (batches || []).map((b) => {
    const prev = existingMap[b.batch_no];
    const avail = ltn(b.available_qty || b.qty) || 1;
    return {
      batch_no: b.batch_no,
      item_code: b.item_code || row.item_code,
      quality: b.quality || "",
      color: b.color || "",
      gsm: b.gsm || "",
      width_inch: b.width_inch || 0,
      available_qty: avail,
      net_weight: ltn(b.net_weight || b.qty),
      qty: prev ? ltn(prev.qty) : avail,
      selected: Boolean(prev),
    };
  });
}

function selectAllBatches() {
  batchOptions.value.forEach((b) => {
    b.selected = true;
    if (ltn(b.qty) <= 0) b.qty = b.available_qty || 1;
  });
}

function clearAllBatches() {
  batchOptions.value.forEach((b) => {
    b.selected = false;
  });
}

function formatWidth(w) {
  const n = ltn(w);
  return n > 0 ? String(n) : "—";
}

function rowAttrs(row) {
  const batches = selection.value[rowSelectionId(row)]?.batches || [];
  const first = batches[0] || row || {};
  return {
    quality: first.quality || row.quality || "—",
    color: first.color || row.color || "—",
    gsm: first.gsm || row.gsm || "—",
    width: formatWidth(first.width_inch || row.width_inch),
  };
}

function closeBatchPicker() {
  batchPickerOpenFor.value = "";
  batchPickerRow.value = null;
  batchOptions.value = [];
}

function toggleBatchRow(b) {
  b.selected = !b.selected;
  if (b.selected && ltn(b.qty) <= 0) b.qty = b.available_qty || 1;
}

function applyBatches() {
  const row = batchPickerRow.value;
  if (!row) return;
  const id = rowSelectionId(row);
  const picked = batchOptions.value
    .filter((b) => b.selected && b.batch_no && ltn(b.qty) > 0)
    .map((b) => ({
      batch_no: b.batch_no,
      qty: ltn(b.qty),
      net_weight: ltn(b.net_weight || b.qty),
      item_code: b.item_code || row.item_code,
      quality: b.quality || "",
      color: b.color || "",
      gsm: b.gsm || "",
      width_inch: b.width_inch || 0,
    }));
  if (!picked.length) {
    frappe.msgprint("Select at least one batch.");
    return;
  }
  selection.value = { ...selection.value, [id]: { row, batches: picked } };
  closeBatchPicker();
}

function close() {
  closeBatchPicker();
  emit("update:modelValue", false);
}

function loadRows(opts = {}) {
  loading.value = true;
  const ctx = props.filterContext || {};
  const autoClub = opts.autoSelectClub ? (dlgClub.value || "").trim() : "";
  frappe.call({
    method: `${API}.get_despatch_eligible_rows`,
    args: {
      board_kind: props.boardKind,
      board_slug: ctx.board_slug || "",
      view_scope: ctx.view_scope || "daily",
      date: ctx.date || "",
      week: ctx.week || "",
      month: ctx.month || "",
      unit: ctx.unit || "",
      party_code: dlgParty.value || ctx.party_code || "",
      customer: dlgCustomer.value || ctx.customer || "",
      clubbing_sheet: dlgClub.value || "",
      from_company: fromCompany.value,
      include_other_dates: includeOtherDates.value ? 1 : 0,
    },
    callback: async (r) => {
      rows.value = r.message || [];
      loading.value = false;
      if (autoClub) await autoSelectForClub(autoClub);
    },
    error: () => {
      loading.value = false;
    },
  });
}

async function autoSelectForClub(club) {
  const clubLc = (club || "").trim().toLowerCase();
  if (!clubLc) return;
  // Fresh starting set for this club — match clubbing sheet OR order code
  const candidates = (rows.value || []).filter(
    (row) => row.can_despatch && rowMatchesClubFilter(row, clubLc)
  );
  const next = {};
  candidates.forEach((row) => {
    const id = rowSelectionId(row);
    next[id] = { row, batches: selection.value[id]?.batches || [] };
  });
  selection.value = next;
  const n = Object.keys(next).length;
  if (!n) {
    frappe.show_alert({
      message: __("No ready rows matched {0}. Check Include other dates / company.", [club]),
      indicator: "orange",
    });
    return;
  }

  frappe.show_alert({
    message: __("Loading FG batches for {0} row(s)…", [String(n)]),
    indicator: "blue",
  });
  submitting.value = true;
  try {
    const filled = { ...next };
    await Promise.all(
      candidates.map(async (row) => {
        const id = rowSelectionId(row);
        if ((filled[id]?.batches || []).length) return;
        const batches = batchesFromApi(await fetchSprBatchesForRow(row));
        filled[id] = { row, batches };
      })
    );
    selection.value = filled;
    const withBatches = Object.values(filled).filter((s) => (s.batches || []).length > 0).length;
    const rollCount = Object.values(filled).reduce((a, s) => a + (s.batches || []).length, 0);
    frappe.show_alert({
      message: __(
        "Selected {0} row(s) / {1} with batches ({2} rolls) for {3}. Review, then Submit.",
        [String(n), String(withBatches), String(rollCount), club]
      ),
      indicator: withBatches ? "green" : "orange",
    });
    if (!withBatches) {
      frappe.msgprint(
        __(
          "Rows are selected but no FG batches were found. Use Select batches on each line, or repair FG stock on the SPR."
        )
      );
    }
  } finally {
    submitting.value = false;
  }
}

function applyClubFilter() {
  loadRows({ autoSelectClub: true });
}

function doCreateDespatch(lines, includeRemainingFg = 0) {
  submitting.value = true;
  frappe.call({
    method: `${API}.create_despatch_approval_request`,
    args: {
      from_company: fromCompany.value,
      lines: JSON.stringify(lines),
      include_remaining_fg: includeRemainingFg ? 1 : 0,
    },
    callback: (r) => {
      submitting.value = false;
      const msg = r.message || {};
      const autoN = Number(msg.auto_added_fg || 0);
      const label = msg.name
        ? autoN
          ? `Despatch approval ${msg.name} (+${autoN} remaining FG)`
          : `Despatch approval ${msg.name}`
        : msg.message || "Submitted";
      frappe.show_alert({ message: label, indicator: "green" });
      emit("submitted", msg);
      close();
    },
    error: () => {
      submitting.value = false;
    },
  });
}

async function submit() {
  if (!fromCompany.value) {
    frappe.msgprint("Select from company.");
    return;
  }
  let entries = Object.values(selection.value || {});
  if (!entries.length) {
    frappe.msgprint(
      __(
        "Select rows first (use Apply club or tick checkboxes), then ensure each selected row has batches."
      )
    );
    return;
  }

  // Auto-load batches for any selected row that still has none
  const missingBatchRows = entries.filter((s) => !(s.batches || []).length);
  if (missingBatchRows.length) {
    submitting.value = true;
    try {
      const filled = { ...selection.value };
      await Promise.all(
        missingBatchRows.map(async (s) => {
          const row = s.row;
          const id = rowSelectionId(row);
          const batches = batchesFromApi(await fetchSprBatchesForRow(row));
          filled[id] = { row, batches };
        })
      );
      selection.value = filled;
      entries = Object.values(filled);
    } finally {
      submitting.value = false;
    }
  }

  const stillMissing = entries.filter((s) => !(s.batches || []).length);
  if (stillMissing.length) {
    frappe.msgprint(
      __(
        "{0} selected row(s) have no FG batches. Open Select batches on those lines (or check SPR FG stock).",
        [String(stillMissing.length)]
      )
    );
    return;
  }

  const lines = buildLogisticsSubmitLines(selection.value, "despatch");
  if (!lines.length) {
    frappe.msgprint("Select rows and batches.");
    return;
  }
  submitting.value = true;
  frappe.call({
    method: `${API}.preview_despatch_fg_coverage`,
    args: { lines: JSON.stringify(lines) },
    callback: (r) => {
      submitting.value = false;
      const prev = r.message || {};
      const missing = Number(prev.total_missing || 0);
      if (!missing) {
        doCreateDespatch(lines, 0);
        return;
      }
      const orderLines = (prev.orders || [])
        .filter((o) => Number(o.missing || 0) > 0)
        .map(
          (o) =>
            `<li><b>${frappe.utils.escape_html(o.party_code)}</b>: selected ${o.selected} / line FG ${o.fg_total} — will add ${o.missing}</li>`
        )
        .join("");
      frappe.confirm(
        `<p>${frappe.utils.escape_html(prev.message || "")}</p>` +
          `<p>Only for the item line(s) you selected (other items on the same order stay out):</p>` +
          `<ul style="margin:8px 0 0;padding-left:18px">${orderLines}</ul>` +
          `<p style="margin-top:10px"><b>Yes</b> = include remaining rolls for those selected lines.<br>` +
          `<b>No</b> = submit only the batches you picked.</p>`,
        () => doCreateDespatch(lines, 1),
        () => doCreateDespatch(lines, 0)
      );
    },
    error: () => {
      submitting.value = false;
      // Preview failed — submit selected only (do not force other items).
      doCreateDespatch(lines, 0);
    },
  });
}

async function loadCompanies() {
  const r = await frappe.call({ method: `${COMP_API}.get_logistics_companies` });
  companies.value = r.message || [];
  if (!fromCompany.value && companies.value.length) {
    const pref = props.prefill?.from_company;
    fromCompany.value =
      pref && companies.value.some((c) => c.name === pref)
        ? pref
        : companies.value.find((c) => c.name.includes("Jayashree"))?.name || companies.value[0].name;
  }
}

watch(
  () => props.modelValue,
  (open) => {
    if (!open) return;
    selection.value = {};
    const ctx = props.filterContext || {};
    dlgParty.value = props.prefill?.party_code || ctx.party_code || "";
    dlgCustomer.value = props.prefill?.customer || ctx.customer || "";
    dlgClub.value = props.prefill?.clubbing_sheet || "";
    // Order/club search uses a fast PT query — include other dates by default
    // so November board still finds lines planned on other days (avoids 504 chart).
    includeOtherDates.value = !!(dlgParty.value || dlgClub.value || dlgCustomer.value);
    fromCompany.value = props.prefill?.from_company || "";
    loadCompanies();
    loadRows();
  }
);

watch(fromCompany, () => {
  if (props.modelValue) loadRows();
});
</script>

<style scoped>
.tl-other-dates {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: #475569;
  white-space: nowrap;
  user-select: none;
  cursor: pointer;
}
.tl-other-dates input {
  margin: 0;
}
.tl-batch-summary-bar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 16px;
  margin-top: 10px;
  padding: 10px 12px;
  border-radius: 8px;
  background: #f0f9ff;
  border: 1px solid #bae6fd;
  font-size: 13px;
  color: #0c4a6e;
}
.tl-batch-summary-bar strong {
  font-weight: 700;
  color: #0369a1;
}
</style>

<!-- Unscoped: Teleport-to-body modal must not depend on desk CSS load order. -->
<style>
.tl-overlay {
  position: fixed !important;
  inset: 0 !important;
  background: rgba(15, 23, 42, 0.45) !important;
  z-index: 2000 !important;
  display: flex !important;
  align-items: center !important;
  justify-content: center !important;
  padding: 24px !important;
  box-sizing: border-box !important;
}
.tl-overlay > .tl-dialog {
  background: #fff !important;
  border-radius: 12px !important;
  max-width: 1100px !important;
  width: min(1100px, 100%) !important;
  max-height: 90vh !important;
  display: flex !important;
  flex-direction: column !important;
  box-shadow: 0 20px 50px rgba(0, 0, 0, 0.2) !important;
  position: relative !important;
  overflow: hidden !important;
  margin: 0 auto !important;
  inset: auto !important;
  right: auto !important;
  left: auto !important;
  top: auto !important;
  bottom: auto !important;
  height: auto !important;
}
</style>

