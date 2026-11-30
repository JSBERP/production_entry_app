/** Mesh / die tonnage cycle for Production Table units 1–4 (Workstation intervals). */

export const DEFAULT_MAINTENANCE_INTERVAL_CYCLE = [
  { maintenance_type: "Die Change", interval_tons: 30 },
  { maintenance_type: "Mesh 1 Change", interval_tons: 30 },
  { maintenance_type: "Mesh 2 Change", interval_tons: 30 },
];

/** @deprecated dual mesh/die map — kept for older callers; prefer Workstation cycle. */
export const UNIT_MAINTENANCE_THRESHOLDS = {
  "Unit 1": { mesh: 30, die: 90 },
  "Unit 2": { mesh: 70, die: 210 },
  "Unit 3": { mesh: 75, die: 150 },
  "Unit 4": { mesh: 40, die: 120 },
};

export const PRODUCTION_TABLE_REMINDER_UNITS = ["Unit 1", "Unit 2", "Unit 3", "Unit 4"];

export const MAINTENANCE_TYPE_OPTIONS =
  "Die Change\nMesh 1 Change\nMesh 2 Change\nMesh Change\nBreakdown - Partial\nBreakdown - Full\nEB Shutdown\nMachine Off";

export function formatTons(value) {
  const n = parseFloat(value);
  if (!Number.isFinite(n)) return "0.00";
  return n.toFixed(2);
}

export function formatKg(value) {
  const n = parseFloat(value);
  if (!Number.isFinite(n)) return "0.00";
  return n.toFixed(2);
}

export function normalizeMaintenanceTypeLabel(raw) {
  const s = String(raw || "").trim();
  if (!s) return "";
  if (s.toUpperCase() === "MESH CHANGE") return "Mesh 1 Change";
  return s;
}

/** Same row eligibility rules as ProductionTable filteredData (for MTD target sum). */
export function filterProductionTableReminderRows(data, opts = {}) {
  const {
    partyCode = "",
    customer = "",
    allowedUnits = null,
    unitAllowedFn = null,
  } = opts;

  let rows = (data || []).filter((d) => !!(d.plannedDate || d.planned_date));

  rows = rows.filter((d) => {
    const ic = String(d.itemCode || d.item_code || "").trim();
    const isFabricChild = ic.startsWith("100");
    if (!d.unit || d.unit === "Mixed" || d.unit === "Unassigned") return false;
    if (!isFabricChild && (!d.quality || !d.color)) return false;
    const colorUpper = String(d.color || "")
      .toUpperCase()
      .trim();
    if (colorUpper === "NO COLOR") return false;
    return true;
  });

  if (partyCode) {
    const search = String(partyCode).toLowerCase();
    rows = rows.filter((d) => (d.partyCode || d.party_code || "").toLowerCase().includes(search));
  }
  if (customer) {
    const search = String(customer).toLowerCase();
    rows = rows.filter((d) =>
      String(d.customer_name || d.party_name || d.customer || d.partyCode || d.party_code || "")
        .toLowerCase()
        .includes(search)
    );
  }
  if (allowedUnits && allowedUnits.length && typeof unitAllowedFn === "function") {
    rows = rows.filter((d) => unitAllowedFn(d.unit, allowedUnits));
  }

  return rows;
}

/** Sum qty from Production Table rendered rows (merges use totalTargetWeight). */
export function computeMtdTargetFromProductionTable(tableData, month, normalizeUnitFn) {
  const totals = {};
  PRODUCTION_TABLE_REMINDER_UNITS.forEach((u) => {
    totals[u] = { kg: 0, tons: 0 };
  });
  const monthKey = String(month || "").slice(0, 7);
  if (!monthKey || monthKey.length < 7) return totals;

  (tableData || []).forEach((unitGroup) => {
    const unit = normalizeUnitFn(unitGroup.unit);
    if (!PRODUCTION_TABLE_REMINDER_UNITS.includes(unit)) return;

    (unitGroup.dates || []).forEach((dateGroup) => {
      const d = String(dateGroup.date || "");
      if (!d || d === "No Date" || !d.startsWith(monthKey)) return;

      (dateGroup.rows || []).forEach((row) => {
        if (row.type === "merge") {
          totals[unit].kg += parseFloat(row.totalTargetWeight) || 0;
        } else if (row.item) {
          totals[unit].kg += parseFloat(row.item.qty) || 0;
        }
      });
    });
  });

  PRODUCTION_TABLE_REMINDER_UNITS.forEach((u) => {
    totals[u].tons = totals[u].kg / 1000;
  });
  return totals;
}

/** Fallback: sum qty on filtered rows when full table grid is not loaded (daily/weekly scope). */
export function computeMtdTargetKgByUnit(rows, month, normalizeUnitFn) {
  const totals = {};
  PRODUCTION_TABLE_REMINDER_UNITS.forEach((u) => {
    totals[u] = { kg: 0, tons: 0 };
  });
  const monthKey = String(month || "").slice(0, 7);
  if (!monthKey || monthKey.length < 7) return totals;

  (rows || []).forEach((row) => {
    const planned = String(row.plannedDate || row.planned_date || "").slice(0, 10);
    if (!planned.startsWith(monthKey)) return;
    const unit = normalizeUnitFn(row.unit || "");
    if (!PRODUCTION_TABLE_REMINDER_UNITS.includes(unit)) return;
    const kg = parseFloat(row.qty) || 0;
    if (kg <= 0) return;
    totals[unit].kg += kg;
  });

  PRODUCTION_TABLE_REMINDER_UNITS.forEach((u) => {
    totals[u].tons = totals[u].kg / 1000;
  });
  return totals;
}

export function countMaintenanceLoggedInMonth(records, month, unit, reminderType, normalizeUnitFn) {
  const monthKey = String(month || "").slice(0, 7);
  const want = normalizeMaintenanceTypeLabel(reminderType);
  return (records || []).filter((rec) => {
    if (normalizeUnitFn(rec.unit) !== unit) return false;
    if (normalizeMaintenanceTypeLabel(rec.maintenance_type) !== want) return false;
    const sd = String(rec.start_date || "").slice(0, 7);
    return sd === monthKey;
  }).length;
}

export function resolveUnitCycle(unit, cyclesByUnit) {
  const fromApi = cyclesByUnit && cyclesByUnit[unit];
  if (Array.isArray(fromApi) && fromApi.length) return fromApi;
  return DEFAULT_MAINTENANCE_INTERVAL_CYCLE.map((r) => ({ ...r }));
}

export function buildDueMaintenanceSteps(cycle, currentTons) {
  const steps = (cycle || []).filter(
    (c) => parseFloat(c.interval_tons) > 0 && String(c.maintenance_type || "").trim()
  );
  if (!steps.length) return { due: [], nextStep: null };
  const tons = parseFloat(currentTons) || 0;
  const due = [];
  let nextStep = null;
  let cum = 0;
  let level = 0;
  const minInterval = Math.min(...steps.map((s) => parseFloat(s.interval_tons) || 0));
  const maxSteps = Math.max(12, Math.floor(tons / (minInterval || 30)) + steps.length + 2);
  while (level < maxSteps) {
    let progressed = false;
    for (const step of steps) {
      const interval = parseFloat(step.interval_tons) || 0;
      if (interval <= 0) continue;
      progressed = true;
      cum = Math.round((cum + interval) * 10000) / 10000;
      level += 1;
      const entry = {
        level,
        reminder_type: step.maintenance_type,
        interval_tons: interval,
        threshold_tons: cum,
      };
      if (tons + 1e-9 >= cum) {
        due.push(entry);
      } else {
        nextStep = entry;
        return { due, nextStep };
      }
    }
    if (!progressed) break;
  }
  return { due, nextStep };
}

export function buildMaintenanceReminders(unitStats, month, maintenanceRecords, cyclesByUnit, normalizeUnitFn) {
  const reminders = [];
  const monthKey = String(month || "").slice(0, 7);

  PRODUCTION_TABLE_REMINDER_UNITS.forEach((unit) => {
    const currentTons = parseFloat((unitStats[unit] && unitStats[unit].tons) || 0) || 0;
    const currentKg = parseFloat((unitStats[unit] && unitStats[unit].kg) || 0) || 0;
    const cycleRows =
      (Array.isArray(unitStats[unit]?.cycle) && unitStats[unit].cycle.length
        ? unitStats[unit].cycle
        : null) || resolveUnitCycle(unit, cyclesByUnit);

    const { due } = buildDueMaintenanceSteps(cycleRows, currentTons);
    const consumed = {};
    due.forEach((step) => {
      const type = step.reminder_type;
      const used = consumed[type] || 0;
      const logged = countMaintenanceLoggedInMonth(
        maintenanceRecords,
        monthKey,
        unit,
        type,
        normalizeUnitFn
      );
      if (used < logged) {
        consumed[type] = used + 1;
        return;
      }
      reminders.push({
        unit,
        reminder_type: type,
        level: step.level,
        interval_tons: step.interval_tons,
        threshold_tons: step.threshold_tons,
        current_tons: currentTons,
        current_kg: currentKg,
        pending_levels: 1,
        overdue: false,
      });
    });
  });

  reminders.sort((a, b) => {
    const ui = PRODUCTION_TABLE_REMINDER_UNITS.indexOf(a.unit) - PRODUCTION_TABLE_REMINDER_UNITS.indexOf(b.unit);
    if (ui !== 0) return ui;
    return (a.level || 0) - (b.level || 0);
  });
  return reminders;
}

export function buildReminderDialogBody(reminder, overdue) {
  const unit = reminder.unit || "";
  const type = reminder.reminder_type || "";
  const current = formatTons(reminder.current_tons);
  const currentKg = formatKg(reminder.current_kg != null ? reminder.current_kg : (reminder.current_tons || 0) * 1000);
  const threshold = formatTons(reminder.threshold_tons);
  const interval = formatTons(reminder.interval_tons);
  const prefix = overdue ? "<b>Reminder (overdue):</b>" : "<b>Maintenance required:</b>";
  return (
    `${prefix}<br><br>` +
    `<b>${unit}</b> month-to-date total target: <b>${current} tons</b> (${currentKg} kg).<br>` +
    `${type} is due at the <b>${threshold} ton</b> threshold ` +
    `(interval step: ${interval} tons).<br><br>` +
    `Cycle: Die Change → Mesh 1 Change → Mesh 2 Change → repeat.<br><br>` +
    `Please log ${type} via the Maintenance button.`
  );
}

export function nextThresholdHint(unit, currentTons, cycle) {
  const cycleRows = Array.isArray(cycle) && cycle.length ? cycle : DEFAULT_MAINTENANCE_INTERVAL_CYCLE;
  const { nextStep } = buildDueMaintenanceSteps(cycleRows, currentTons);
  if (!nextStep) return "";
  return `next ${nextStep.reminder_type} @ ${formatTons(nextStep.threshold_tons)} t`;
}

export function buildMtdHeaderLabel(unitStats, cyclesOrThresholds) {
  if (!unitStats) return "";
  const tons = parseFloat(unitStats.tons) || 0;
  const cycle =
    (Array.isArray(unitStats.cycle) && unitStats.cycle) ||
    (cyclesOrThresholds && cyclesOrThresholds[unitStats.unit]) ||
    DEFAULT_MAINTENANCE_INTERVAL_CYCLE;
  const hint = nextThresholdHint(unitStats.unit, tons, cycle);
  return `MTD Target: ${formatTons(tons)} t` + (hint ? ` (${hint})` : "");
}
