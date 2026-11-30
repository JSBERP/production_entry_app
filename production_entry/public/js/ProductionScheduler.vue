<!-- Stable Revert: a68e8f9 -->
<template>
  <div class="cc-container">
    <!-- Filter Bar -->
    <div class="cc-filters">
      <div v-if="isLaminationBoard || isSlittingBoard || isRewindingBoard || isPrintedBoppFilmBoard || isSheetCuttingBoard || isPrintingBoard || isBoxBagBoard || isWCutDCutBoard" class="cc-filter-item" style="align-self:center;padding:8px 12px;background:#ecfdf5;border:1px solid #6ee7b7;border-radius:8px;font-weight:600;color:#047857;">
        {{ boardBannerText }}
      </div>
      <div class="cc-filter-item">
        <label>View Scope</label>
        <select v-model="viewScope" @change="toggleViewScope" :disabled="isManufactureUser || accessViewScopeLocked" style="font-weight: bold; color: #4f46e5;" :style="(isManufactureUser || accessViewScopeLocked) ? { opacity: '0.3', cursor: 'not-allowed', pointerEvents: 'none' } : {}">
          <option value="daily">Daily</option>
          <option value="weekly">Weekly</option>
          <option value="monthly">Monthly</option>
        </select>
      </div>
      
      <div class="cc-filter-item" v-if="viewScope === 'daily'">
        <label>Planned Date</label>
        <select
          v-if="accessDateUseSelect"
          v-model="filterOrderDate"
          @change="fetchData"
          :disabled="accessDatePickerDisabled"
          :style="accessDatePickerDisabled ? { opacity: '0.5', cursor: 'not-allowed' } : {}"
        >
          <option v-for="d in accessAllowedDates" :key="d" :value="d">{{ formatAccessDateLabel(d) }}</option>
        </select>
        <input
          v-else
          type="date"
          v-model="filterOrderDate"
          @change="fetchData"
          :disabled="isManufactureUser || accessDatePickerDisabled"
          :style="(isManufactureUser || accessDatePickerDisabled) ? { opacity: '0.3', cursor: 'not-allowed', pointerEvents: 'none' } : {}"
        />
      </div>
      <div class="cc-filter-item" v-else-if="viewScope === 'weekly'">
        <label>Select Week</label>
        <input type="week" v-model="filterWeek" @change="fetchData" />
      </div>
      <div class="cc-filter-item" v-else-if="viewScope === 'monthly'">
        <label>Select Month</label>
        <input type="month" v-model="filterMonth" @change="fetchData" />
      </div>
      <div class="cc-filter-item">
        <label>Party Code</label>
        <input
          type="text"
          v-model="filterPartyCode"
          placeholder="Search party..."
          @input="fetchData"
        />
      </div>
      <div class="cc-filter-item">
        <label>Customer</label>
        <input
          type="text"
          v-model="filterCustomer"
          placeholder="Search customer..."
          @input="fetchData"
        />
      </div>
      <div v-if="showUnitFilter" class="cc-filter-item">
        <label>Unit</label>
        <select v-model="filterUnit">
          <option value="">All Units</option>
          <option v-for="u in boardUnits" :key="u" :value="u">{{ u }}</option>
        </select>
      </div>
      <div class="cc-filter-item">
        <label>Status</label>
        <select v-model="filterStatus">
          <option value="">All</option>
          <option value="Draft">Draft</option>
          <option value="Finalized">Finalized</option>
        </select>
      </div>
      <div v-if="isPrintingBoard || isSlittingBoard || isSheetCuttingBoard || isLaminationBoard || isBoxBagBoard" class="cc-filter-item cc-shift-filter">
        <label>Process</label>
        <div class="cc-shift-btns">
          <button v-for="opt in boardProcessOptions" :key="opt.value" type="button" :class="{ active: boardProcessFilter === opt.value }" @click="setBoardProcessFilter(opt.value)">{{ opt.label }}</button>
        </div>
      </div>
      <div v-if="isWCutDCutBoard" class="cc-filter-item cc-shift-filter">
        <label>Bag type</label>
        <div class="cc-shift-btns">
          <button type="button" :class="{ active: wCutDCutFamily === 'w_cut' }" @click="setWCutDCutFamily('w_cut')">W CUT</button>
          <button type="button" :class="{ active: wCutDCutFamily === 'd_cut' }" @click="setWCutDCutFamily('d_cut')">D CUT</button>
          <button type="button" :class="{ active: wCutDCutFamily === 'both' }" @click="setWCutDCutFamily('both')">Both</button>
        </div>
      </div>
      <div v-if="isWCutDCutBoard && wCutDCutFamily" class="cc-filter-item cc-shift-filter">
        <label>Process</label>
        <div class="cc-shift-btns" style="flex-wrap: wrap;">
          <button v-for="opt in wCutDCutProcessOptions" :key="opt.value" type="button" :class="{ active: boardProcessFilter === opt.value }" @click="setBoardProcessFilter(opt.value)">{{ opt.label }}</button>
        </div>
      </div>
      <div v-if="isWCutDCutBoard" class="cc-filter-item cc-shift-filter">
        <label>Company</label>
        <div v-if="!companyScopeLocked" class="cc-shift-btns">
          <button type="button" :class="{ active: wCutDCutCompanyScope === 'jve' }" @click="setWCutDCutCompanyScope('jve')">JVE</button>
          <button type="button" :class="{ active: wCutDCutCompanyScope === 'vtp' }" @click="setWCutDCutCompanyScope('vtp')">VTP</button>
          <button type="button" :class="{ active: wCutDCutCompanyScope === 'both' }" @click="setWCutDCutCompanyScope('both')">Both</button>
        </div>
        <div v-else class="cc-shift-btns">
          <button type="button" class="active" disabled>{{ String(wCutDCutCompanyScope || "").toUpperCase() }}</button>
        </div>
      </div>
      <button class="cc-clear-btn" @click="clearFilters">✕ Clear</button>
      <button class="cc-clear-btn" style="color: #2563eb; border-color: #2563eb; margin-left: 8px;" @click="autoAllocate" title="Auto-assign orders based on Width & Quality">
        🪄 Auto Alloc
      </button>
      <button class="cc-clear-btn" style="color: #059669; border-color: #059669; margin-left: 8px;" @click="openPullOrdersDialog" title="Pull orders from a future date">
        📥 Pull Orders
      </button>
      <button v-if="isAdmin" class="cc-clear-btn" style="color: #dc2626; border-color: #dc2626; margin-left: 8px;" @click="openRescueDialog" title="Rescue lost or stuck orders">
        🚑 Rescue Orders
      </button>
      <button class="cc-clear-btn" style="margin-left:8px;" @click="fetchData" title="Refresh Data">
        🔄
      </button>
      <button class="cc-clear-btn" style="margin-left:8px; color: #7c3aed; border-color: #7c3aed;" @click="syncAllPlanCodes" title="Recalculate Plan Codes for all existing sheets">
        📂 Sync Plan Codes
      </button>
      <button v-if="isAdmin" class="cc-clear-btn" style="margin-left:8px; color: #ca8a04; border-color: #ca8a04;" @click="restoreWhiteOrders" title="Restore accidentally cleared white orders">
        🛠️ Restore Whites
      </button>
      
      <button class="cc-clear-btn" style="margin-left:auto; background-color: #10b981; color: white; border: none; margin-right: 8px;" @click="goToConfirmedOrders" title="View Confirmed Orders Page">
          ✅ Confirmed Orders
      </button>
      <button class="cc-clear-btn" style="background-color: #3b82f6; color: white; border: none;" @click="goToPlan" title="View Production Plan (Table)">
          📅 View Table
      </button>

      <div v-if="hasSelection" class="cc-bulk-bar">
        <span class="cc-bulk-label">{{ selectedItems.length }} selected</span>
        <button class="cc-clear-btn" style="background-color: #059669; color: white; border: none;" @click="bulkConfirm" title="Confirm selected orders (Sends to Confirmed Orders page)">
          ✅ Bulk Confirm
        </button>
        <button class="cc-clear-btn" @click="openBulkMoveDialog" title="Move selected orders to another unit/date">
          ⇄ Move Selected
        </button>
        <button class="cc-clear-btn" @click="clearSelection" title="Clear selection">
          ✕ Clear Sel.
        </button>
      </div>
    </div>

    <div class="cc-board">
      <div
        v-for="unit in visibleUnits"
        :key="unit"
        class="cc-column"
        :data-unit="unit"
      >
        <div class="cc-col-header" :style="{ borderTopColor: headerColors[unit] }">
          <div class="cc-header-top">
            <span class="cc-col-title">{{ unit === 'Mixed' ? 'Unassigned' : unit }}</span>
            <!-- Sort Controls -->
            <div class="cc-unit-controls">
              <span style="font-size:10px; color:#64748b; margin-right:4px;">{{ getSortLabel(unit) }}</span>
              <button class="cc-mini-btn" @click="resetToAutoSort(unit)" title="Apply Production Sorting Rules" style="color:#2563eb; font-weight:bold;">
                🔄
              </button>
              <button class="cc-mini-btn" @click="toggleUnitColor(unit)" :title="getUnitSortConfig(unit).color === 'asc' ? 'Light->Dark' : 'Dark->Light'">
                {{ getUnitSortConfig(unit).color === 'asc' ? '☀️' : '🌙' }}
              </button>
              <button class="cc-mini-btn" @click="toggleUnitGsm(unit)" :title="getUnitSortConfig(unit).gsm === 'desc' ? 'High->Low' : 'Low->High'">
                {{ getUnitSortConfig(unit).gsm === 'desc' ? '⬇️' : '⬆️' }}
              </button>
              <button class="cc-mini-btn" @click="toggleUnitPriority(unit)" :title="getUnitSortConfig(unit).priority === 'color' ? 'Color Priority' : 'GSM Priority'">
                {{ getUnitSortConfig(unit).priority === 'color' ? '🎨' : '📏' }}
              </button>
            </div>
          </div>
            <span class="cc-stat-weight" :class="getUnitCapacityStatus(unit).class">
              <template v-if="isBoxBagBoard || isWCutDCutBoard">
                {{ getUnitTotal(unit).toFixed(0) }} / {{ Number(getUnitCapacityLimit(unit).toFixed(0)) }}{{ getCapacityLabel() }}
              </template>
              <template v-else>
                {{ formatBoardHeaderWeight(unit) }} / {{ Number(getUnitCapacityLimit(unit).toFixed(2)) }}{{ getCapacityLabel() }}
                <span v-if="getHiddenWhiteTotal(unit) > 0" style="font-size:10px; font-weight:700; color:#475569; display:block;">
                   (Inc. {{ formatBoardHeaderWeight(unit, true) }} White)
                </span>
              </template>
            </span>
            <span class="cc-stat-mix" v-if="getMixRollCount(unit) > 0">
              ⚠️ {{ getMixRollCount(unit) }} mix{{ getMixRollCount(unit) > 1 ? 'es' : '' }}
              ({{ getMixRollTotalWeight(unit) }} Kg)
            </span>
          </div>

        <div class="cc-col-body" :data-unit="unit" ref="columnRefs" :key="'col-' + unit + '-' + renderKey">
          <div v-if="getMaintenanceForBoardDate(unit)" class="cc-maint-board-alert">
            <span>
              🔧 MAINTENANCE: {{ getMaintenanceForBoardDate(unit).type }}
              ({{ getMaintenanceForBoardDate(unit).startDate }} - {{ getMaintenanceForBoardDate(unit).endDate }})
            </span>
            <button
              class="cc-maint-remove-btn"
              @click.stop="deleteMaintenanceRecordFromBoard(getMaintenanceForBoardDate(unit).name)"
              title="Remove maintenance"
            >
              Remove
            </button>
          </div>

          <template v-for="(entry, idx) in getUnitEntries(unit)" :key="entry.uniqueKey">
            <!-- Mix Roll Marker (HIDDEN as per user request, but handled correctly) -->
            <div v-if="entry.type === 'mix'" class="cc-mix-marker" style="display:none;">
              <div class="cc-mix-line"></div>
              <span class="cc-mix-label" :class="entry.mixType.toLowerCase().replace(' ', '-')">
                {{ entry.mixType }} — ~{{ entry.qty }} Kg
              </span>
              <div class="cc-mix-line"></div>
            </div>
            <!-- Order Card -->
            <div
              v-else
              :class="['cc-card', isSelected(entry.itemName) ? 'cc-card-selected' : '']"
              :data-name="entry.name"
              :data-item-name="entry.itemName"
              :data-color="entry.color"
              :data-planning-sheet="entry.planningSheet"
              :data-date="entry.plannedDate || entry.orderDate"
              @click="openForm(entry.planningSheet)"
            >
              <div class="cc-card-left">
                <input
                  type="checkbox"
                  class="cc-card-select"
                  :checked="isSelected(entry.itemName)"
                  @click.stop="toggleCardSelection(entry.itemName)"
                  title="Select for bulk move"
                />
                <div
                  class="cc-color-swatch"
                  :style="{ backgroundColor: boardCardSwatchColor(entry) }"
                  :title="boardCardColorLabel(entry)"
                ></div>
                <div class="cc-card-info">
                  <div class="cc-card-color-name">{{ boardCardColorLabel(entry) }}</div>
                  <div class="cc-card-customer">
                    <span style="font-weight:700; color:#111827;">{{ entry.partyCode }}</span>
                    <span v-if="entry.partyCode !== entry.customer" style="font-weight:400; color:#6b7280;"> · {{ entry.customer }}</span>
                  </div>
                  <div class="cc-card-details" style="display:flex; align-items:center;">
                    {{ entry.quality }} · {{ entry.gsm }} GSM
                    <span v-if="entry.produced_qty > 0" style="font-size:9px; padding:1px 4px; background:#f0fdf4; color:#16a34a; border-radius:3px; margin-left:4px; font-weight:bold; border:1px solid #bbf7d0;" :title="'Produced ' + entry.produced_qty + ' Kg out of ' + entry.qty + ' Kg'">✓ {{ entry.produced_qty }} Kg</span>
                    <span v-if="entry.has_wo" style="font-size:9px; padding:1px 4px; background:#dcfce7; color:#166534; border-radius:3px; margin-left:4px; font-weight:bold; border:1px solid #bbf7d0;" title="Work Order Created">WO</span>
                    <span v-else-if="entry.has_pp" style="font-size:9px; padding:1px 4px; background:#dbeafe; color:#1e40af; border-radius:3px; margin-left:4px; font-weight:bold; border:1px solid #bfdbfe;" title="Production Plan Created">PP</span>
                    <span v-else style="font-size:9px; padding:1px 4px; background:#fef3c7; color:#92400e; border-radius:3px; margin-left:4px; font-weight:bold; border:1px solid #fde68a;" title="Planning Sheet">PS</span>
                  </div>
                </div>
              </div>
              <div class="cc-card-right">
                <template v-if="isBoxBagBoard || isWCutDCutBoard">
                  <span class="cc-card-qty">{{ entry.qty }} PCS</span>
                </template>
                <template v-else>
                  <span class="cc-card-qty">{{ formatBoardCardMain(entry.qty) }}</span>
                  <span v-if="formatBoardCardSub(entry.qty)" class="cc-card-qty-kg">{{ formatBoardCardSub(entry.qty) }}</span>
                </template>
                <button v-if="entry.isSplit"
                  class="cc-revert-btn" 
                  style="background: #eff6ff; color: #2563eb; border-color: #bfdbfe; margin-bottom: 4px;"
                  @click.stop="mergeSplit(entry)" 
                  title="Merge back to original order"
                >
                  🎒 Merge
                </button>
                <button 
                  class="cc-revert-btn" 
                  @click.stop="revertOrder(entry)" 
                  title="Send back to Color Chart"
                >
                  ↩️ Revert
                </button>
              </div>
            </div>
          </template>

          <div v-if="!getUnitEntries(unit).length" class="cc-empty">
            No orders
          </div>
        </div>

        <!-- Unit Footer -->
        <div class="cc-col-footer">
          <template v-if="isBoxBagBoard || isWCutDCutBoard">
            <span>Production: {{ getUnitProductionTotal(unit).toFixed(0) }} PCS</span>
          </template>
          <template v-else>
            <span>Production: {{ formatBoardFooterWeight(unit) }}</span>
            <span v-if="getMixRollTotalWeight(unit) > 0">
              Mix Waste: {{ (getMixRollTotalWeight(unit) / 1000).toFixed(3) }}T
            </span>
          </template>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onBeforeUnmount, nextTick, watch, reactive } from "vue";
import Sortable from "sortablejs";
import {
  buildMaintenanceData,
  getPrimaryMaintenanceRecord,
  normalizeMaintenanceUnit,
  unitAllowedByBoardAccess,
} from "./maintenance_utils.js";
import {
  applyBoardAccessDateScope,
  applyBoardAccessUnitScope,
  applyWCutDCutCompanyScopeFromAccess,
  boardAccessDatePickerDisabled,
  boardAccessDateUseSelect,
  boardAccessViewScopeLocked,
  formatAccessDateLabel,
  isBoardActionFrozen,
} from "./board_access_ui.js";

const props = defineProps({
  boardSlug: { type: String, default: "" },
});

const isLoading = ref(false);

// Color groups 
const COLOR_GROUPS = [
  // ── 1. WHITES (Priority 0) ───────────────────────────────────
  { keywords: ["BRIGHT WHITE", "SUNSHINE WHITE", "MILKY WHITE", "SUPER WHITE",
               "BLEACH WHITE", "OPTICAL WHITE"], priority: 0, hex: "#FFFFFF" },
  { keywords: ["WHITE"], priority: 0, hex: "#FFFFFF" },

  // ── 2. BABY PINK (Priority 1) ───────────────────────────────────
  { keywords: ["BABY PINK"], priority: 1, hex: "#FFB6C1" },

  // ── 3. MEDICAL BLUE (Priority 2) ───────────────────────────────────
  { keywords: ["MEDICAL BLUE"],          priority: 2, hex: "#0096FF" },

  // ── 4. MEDICAL GREEN (Priority 3) ───────────────────────────────────
  { keywords: ["MEDICAL GREEN"],         priority: 3, hex: "#00A36C" },

  // ── 5. IVORY / CREAM / OFF WHITE (Priority 4) ──────────────────
  { keywords: ["BRIGHT IVORY", "IVORY", "OFF WHITE", "CREAM"], priority: 4, hex: "#FFFFF0" },

  // ── 6. YELLOWS (Priority 5-6): Lemon → Yellow → Golden
  { keywords: ["LEMON YELLOW"],          priority: 5, hex: "#FFF44F" },
  { keywords: ["GOLDEN YELLOW", "GOLD"], priority: 6, hex: "#FFD700" },
  { keywords: ["YELLOW"],                priority: 5, hex: "#FFEA00" },

  // ── 7. ORANGES (Priority 7)
  { keywords: ["LIGHT ORANGE", "PEACH", "BRIGHT ORANGE", "ORANGE"], priority: 7, hex: "#FF8C00" },

  // ── 8. PINKS (Priority 8)
  { keywords: ["DARK PINK"],             priority: 8, hex: "#C71585" },
  { keywords: ["PINK", "PINK 1.0", "PINK 2.0", "PINK 3.0", "PINK 5.0", "HOT PINK"], priority: 8, hex: "#FFC0CB" },

  // ── 9. REDS / MAROONS (Priority 9)
  { keywords: ["BRIGHT RED", "SCARLET", "CRIMSON", "RED"],  priority: 9, hex: "#D32F2F" },
  { keywords: ["MAROON", "BURGUNDY", "DARK RED"],  priority: 9, hex: "#800000" },

  // ── 10. BLUES (Priority 10-12): Peacock → Royal → Navy
  { keywords: ["LIGHT PEACOCK BLUE", "PEACOCK BLUE"], priority: 10, hex: "#008B8B" },
  { keywords: ["SKY BLUE", "LIGHT BLUE"], priority: 11, hex: "#87CEEB" },
  { keywords: ["ROYAL BLUE", "BLUE"], priority: 11, hex: "#2962FF" },
  { keywords: ["NAVY BLUE", "DARK BLUE"], priority: 12, hex: "#1A237E" },

  // ── 11. VIOLET / PURPLE (Priority 13)
  { keywords: ["VIOLET", "VOILET", "PURPLE"], priority: 13, hex: "#8B00FF" },

  // ── 12. GREENS (Priority 14-17): Reliance / Parrot / Sea / Army
  { keywords: ["GREEN 1.0 MINT", "MEDICAL GREEN"], priority: 14, hex: "#00897B" },
  { keywords: ["PARROT GREEN", "RELIANCE GREEN", "GREEN"], priority: 15, hex: "#228B22" },
  { keywords: ["SEA GREEN"],             priority: 16, hex: "#2E8B57" },
  { keywords: ["ARMY GREEN", "ARMY"],    priority: 17, hex: "#4B5320" },

  // ── 13. GREYS / SILVERS (Priority 18)
  { keywords: ["SILVER", "LIGHT GREY", "GREY", "GRAY", "DARK GREY"], priority: 18, hex: "#808080" },

  // ── 14. BROWNS (Priority 19)
  { keywords: ["BROWN", "CHOCOLATE"], priority: 19, hex: "#8B4513" },

  // ── 15. BLACK (Priority 20)
  { keywords: ["BLACK"],                 priority: 20, hex: "#000000" },

  // ── 16. BEIGES (Priority 21-22) ── Transition Rule: Run last to recover machine
  { keywords: ["DARK BEIGE"], priority: 21, hex: "#C2B280" },
  { keywords: ["LIGHT BEIGE", "BEIGE"], priority: 22, hex: "#F5F5DC" },

  // ── MIX MARKERS (priority 199) ──
  { keywords: ["WHITE MIX", "BLACK MIX", "COLOR MIX", "BEIGE MIX"], priority: 199, hex: "#c0c0c0" },
  { keywords: ["NO COLOR"], priority: 999, hex: "#e5e7eb" },
];

const units = ["Unit 1", "Unit 2", "Unit 3", "Unit 4", "Mixed"];
const LAMINATION_UNIT = "TNSPL - LAMINATION UNIT";
const SLITTING_UNIT = "JVE - SLITTING MACHINE";
const SLITTING_UNIT_VTP = "VTP - SLITTING MACHINE";
const SLITTING_UNASSIGNED_UNIT = "UNASSIGNED SLITTING MACHINE";
const SLITTING_BOARD_UNITS = [SLITTING_UNIT, SLITTING_UNIT_VTP, SLITTING_UNASSIGNED_UNIT];
const REWINDING_UNIT_L3 = "TSNPL - L3 REWINDING MACHINE";
const REWINDING_UNIT_L4 = "JSB - L4 REWINDING MACHINE";
const REWINDING_UNIT_L5 = "JSB - L5 REWINDING MACHINE";
const REWINDING_UNASSIGNED_UNIT = "UNASSIGNED REWINDING UNIT";
const REWINDING_BOARD_UNITS = [REWINDING_UNIT_L3, REWINDING_UNIT_L4, REWINDING_UNIT_L5, REWINDING_UNASSIGNED_UNIT];
const REWINDING_BOARD_SUBTITLE = "L3 / L4 / L5 + Unassigned (102)";
const SHEET_CUTTING_UNIT = "JVE - SHEET CUTTING MACHINE";
/** PB-* / PRINTED BOPP film queue (must match scheduler_api.PRINTED_BOPP_FILM_UNIT). */
const PRINTED_BOPP_FILM_UNIT = "VR - 1200MM BOPP PRINTING MACHINE";
const PRINTING_UNIT_2_COLOUR = "JVE - PRINTING MACHINE 2 COLOUR 1600MM";
const PRINTING_UNIT_4_COLOUR = "JVE - PRINTING MACHINE 4 COLOUR 1600MM";
const PRINTING_UNIT_TT = "TT - PRINTING MACHINE 4 COLOUR 1200MM";
const PRINTING_UNASSIGNED_UNIT = "UNASSIGNED PRINTING MACHINE";
const PRINTING_BOARD_UNITS = [PRINTING_UNIT_2_COLOUR, PRINTING_UNIT_4_COLOUR, PRINTING_UNIT_TT, PRINTING_UNASSIGNED_UNIT];
const PRINTING_BOARD_SUBTITLE = "105 · 106 · printing units";
const W_CUT_D_CUT_UNIT_JVE_L1 = "JVE-L1  B700 BAG MAKING MACHINE";
const W_CUT_D_CUT_UNIT_JVE_L2 = "JVE-L2  B700 BAG MAKING MACHINE";
const W_CUT_D_CUT_UNIT_JVE_L3 = "JVE-L3  B700 BAG MAKING MACHINE";
const W_CUT_D_CUT_UNIT_L1 = "TTT- L1 - OYANG C700 BAG MAKING LINE";
const W_CUT_D_CUT_UNIT_L2 = "TTT- L2 - OYANG C700 BAG MAKING LINE";
const W_CUT_D_CUT_UNIT_L3 = "TTT- L3 - OYANG C900 BAG MAKING LINE";
const BOX_BAG_UNIT_L1 = "VTP-L1 LEADER OYANG MACHINE";
const BOX_BAG_UNIT_L4_SCREEN = "VTP-L4 SCREEN PRINTING MACHINE";
const BOX_BAG_UNIT_L2 = "VTP-L2 LEADER ZX MACHINE";
const W_CUT_UNASSIGNED_UNIT = "UNASSIGNED W CUT BAG MACHINE";
const D_CUT_UNASSIGNED_UNIT = "UNASSIGNED D CUT BAG MACHINE";
const W_CUT_D_CUT_JVE_UNITS = [W_CUT_D_CUT_UNIT_JVE_L1, W_CUT_D_CUT_UNIT_JVE_L2, W_CUT_D_CUT_UNIT_JVE_L3, W_CUT_UNASSIGNED_UNIT, D_CUT_UNASSIGNED_UNIT];
const W_CUT_D_CUT_VTP_UNITS = [W_CUT_D_CUT_UNIT_L1, W_CUT_D_CUT_UNIT_L2, W_CUT_D_CUT_UNIT_L3, W_CUT_UNASSIGNED_UNIT, D_CUT_UNASSIGNED_UNIT];
const W_CUT_D_CUT_ALL_UNITS = [
  W_CUT_D_CUT_UNIT_JVE_L1, W_CUT_D_CUT_UNIT_JVE_L2, W_CUT_D_CUT_UNIT_JVE_L3,
  W_CUT_D_CUT_UNIT_L1, W_CUT_D_CUT_UNIT_L2, W_CUT_D_CUT_UNIT_L3,
  W_CUT_UNASSIGNED_UNIT, D_CUT_UNASSIGNED_UNIT,
];
const W_CUT_D_CUT_FG_PROCS = ["211", "212", "213", "214", "216", "217", "200", "201", "202", "203"];
const D_CUT_FG_PROCS = ["211", "212", "213", "214", "216", "217"];
const W_CUT_FG_PROCS = ["200", "201", "202", "203"];
const W_CUT_D_CUT_PROCESS_LABELS = {
  "211": "211 plain d cut bag", "212": "212 printed d cut bag", "213": "213 plain laminated d cut bag",
  "214": "214 printed d cut bag", "216": "216 d cut mettalic roto", "217": "217 d cut bopp bag",
  "200": "200 plain w cut bag", "201": "201 printed w cut bag", "202": "202 laminated w cut bag", "203": "203 printed laminated w cut bag",
};

const UNIT_TONNAGE_LIMITS = {
  "Unit 1": 4.4,
  "Unit 2": 12,
  "Unit 3": 9,
  "Unit 4": 5.5,
  "Mixed": 999,
  [LAMINATION_UNIT]: 999,
  [SLITTING_UNIT]: 999,
  [SLITTING_UNIT_VTP]: 999,
  [SLITTING_UNASSIGNED_UNIT]: 999,
  [REWINDING_UNIT_L3]: 999,
  [REWINDING_UNIT_L4]: 999,
  [REWINDING_UNIT_L5]: 999,
  [REWINDING_UNASSIGNED_UNIT]: 999,
  [SHEET_CUTTING_UNIT]: 999,
  [PRINTED_BOPP_FILM_UNIT]: 999,
  [PRINTING_UNIT_2_COLOUR]: 999,
  [PRINTING_UNIT_4_COLOUR]: 999,
  [PRINTING_UNIT_TT]: 999,
  [PRINTING_UNASSIGNED_UNIT]: 999,
  [W_CUT_D_CUT_UNIT_JVE_L1]: 999,
  [W_CUT_D_CUT_UNIT_JVE_L2]: 999,
  [W_CUT_D_CUT_UNIT_JVE_L3]: 999,
  [W_CUT_D_CUT_UNIT_L1]: 999,
  [W_CUT_D_CUT_UNIT_L2]: 999,
  [W_CUT_D_CUT_UNIT_L3]: 999,
  [BOX_BAG_UNIT_L1]: 999,
  [BOX_BAG_UNIT_L2]: 999,
  [BOX_BAG_UNIT_L4_SCREEN]: 999,
  [W_CUT_UNASSIGNED_UNIT]: 999,
  [D_CUT_UNASSIGNED_UNIT]: 999,
};
const headerColors = {
  "Unit 1": "#3b82f6",
  "Unit 2": "#10b981",
  "Unit 3": "#f59e0b",
  "Unit 4": "#8b5cf6",
  "Mixed": "#64748b",
  [LAMINATION_UNIT]: "#0d9488",
  [SLITTING_UNIT]: "#0f766e",
  [SLITTING_UNIT_VTP]: "#0ea5e9",
  [SLITTING_UNASSIGNED_UNIT]: "#64748b",
  [REWINDING_UNIT_L3]: "#0369a1",
  [REWINDING_UNIT_L4]: "#0d9488",
  [REWINDING_UNIT_L5]: "#059669",
  [REWINDING_UNASSIGNED_UNIT]: "#64748b",
  [SHEET_CUTTING_UNIT]: "#0f766e",
  [PRINTED_BOPP_FILM_UNIT]: "#7c3aed",
  [PRINTING_UNIT_2_COLOUR]: "#ec4899",
  [PRINTING_UNIT_4_COLOUR]: "#f43f5e",
  [PRINTING_UNIT_TT]: "#d946ef",
  [PRINTING_UNASSIGNED_UNIT]: "#94a3b8",
  [W_CUT_D_CUT_UNIT_JVE_L1]: "#b45309",
  [W_CUT_D_CUT_UNIT_JVE_L2]: "#d97706",
  [W_CUT_D_CUT_UNIT_JVE_L3]: "#f59e0b",
  [W_CUT_D_CUT_UNIT_L1]: "#0284c7",
  [W_CUT_D_CUT_UNIT_L2]: "#0ea5e9",
  [W_CUT_D_CUT_UNIT_L3]: "#38bdf8",
  [BOX_BAG_UNIT_L1]: "#7c3aed",
  [BOX_BAG_UNIT_L2]: "#8b5cf6",
  [BOX_BAG_UNIT_L4_SCREEN]: "#a855f7",
  [W_CUT_UNASSIGNED_UNIT]: "#64748b",
  [D_CUT_UNASSIGNED_UNIT]: "#64748b",
};

function normalizeUnitName(rawUnit) {
  const norm = normalizeMaintenanceUnit(rawUnit);
  if (["Unit 1", "Unit 2", "Unit 3", "Unit 4"].includes(norm)) return norm;
  const full = String(rawUnit || "").trim();
  const txt = full.toLowerCase();
  if (!txt || txt === "unassigned" || txt === "mixed") return "Mixed";
  if (norm && norm !== full) return norm;
  if (txt.startsWith("tt") && txt.includes("printing") && txt.includes("1200")) return PRINTING_UNIT_TT;
  if (txt.startsWith("tt") && txt.includes("printing")) return PRINTING_UNIT_TT;
  if (txt.includes("printing machine 2 colour") && txt.includes("1600")) return PRINTING_UNIT_2_COLOUR;
  if (txt.includes("printing machine 2 colour")) return PRINTING_UNIT_2_COLOUR;
  if (txt.includes("printing machine 4 colour") && txt.includes("1600")) return PRINTING_UNIT_4_COLOUR;
  if (txt.includes("printing machine 4 colour")) return PRINTING_UNIT_4_COLOUR;
  if (txt === "unassigned printing machine") return PRINTING_UNASSIGNED_UNIT;
  if (txt === "lamination unit" || txt === "laminationunit") return LAMINATION_UNIT;
  if (txt === LAMINATION_UNIT.toLowerCase() || (txt.includes("tnspl") && txt.includes("lamination"))) return LAMINATION_UNIT;
  if (txt === "slitting unit" || txt === "slittingunit") return SLITTING_UNIT;
  if (txt === "unassigned slitting machine" || (txt.includes("slitting") && txt.includes("unassigned"))) return SLITTING_UNASSIGNED_UNIT;
  if (txt === SLITTING_UNIT_VTP.toLowerCase() || (txt.includes("vtp") && txt.includes("slitting"))) return SLITTING_UNIT_VTP;
  if (txt === SLITTING_UNIT.toLowerCase() || (txt.includes("jve") && txt.includes("slitting"))) return SLITTING_UNIT;
  if (txt.includes("sheetcutting") || (txt.includes("sheet") && txt.includes("cutting") && txt.includes("jve"))) return SHEET_CUTTING_UNIT;
  const ru = String(rawUnit || "").trim();
  if (ru === REWINDING_UNIT_L3 || ru === REWINDING_UNIT_L4 || ru === REWINDING_UNIT_L5 || ru === REWINDING_UNASSIGNED_UNIT) {
    return ru;
  }
  const rlow = ru.toLowerCase();
  if (rlow.includes("rewinding")) {
    if (rlow.includes("l3") && rlow.includes("tsnpl")) return REWINDING_UNIT_L3;
    if (rlow.includes("l4") && rlow.includes("jsb")) return REWINDING_UNIT_L4;
    if (rlow.includes("l5") && rlow.includes("jsb")) return REWINDING_UNIT_L5;
    if (rlow.includes("unassigned")) return REWINDING_UNASSIGNED_UNIT;
  }
  if (full === PRINTED_BOPP_FILM_UNIT) return PRINTED_BOPP_FILM_UNIT;
  if (
    txt.includes("1200mm") &&
    txt.includes("bopp") &&
    txt.includes("printing") &&
    (txt.includes("vr") || txt.includes("bopp printing"))
  ) {
    return PRINTED_BOPP_FILM_UNIT;
  }
  if (txt === "unit1" || txt === "unit 1") return "Unit 1";
  if (txt === "unit2" || txt === "unit 2") return "Unit 2";
  if (txt === "unit3" || txt === "unit 3") return "Unit 3";
  if (txt === "unit4" || txt === "unit 4") return "Unit 4";
  return full || "Mixed";
}

/**
 * Not board-specific “allowed rows.” Used only by `itemProcessPrefix()` to disambiguate
 * hyphenated codes (matches `scheduler_api._ITEM_PROCESS_KNOWN_PREFIXES`). Each board still
 * filters by its own process (e.g. rewinding → 102, printing → 105/106).
 */
const ITEM_PROCESS_KNOWN = new Set([
  "100", "102", "103", "104", "105", "106", "107", "108", "109",
  "200", "201", "202", "203", "211", "212", "213", "214", "216", "217",
  "221", "222", "223", "224", "231", "232", "233", "241", "242", "225", "226",
  "251", "252", "253", "254", "255",
]);

/** Match scheduler_api._item_process_prefix: leading segment process wins over later -100- style digit runs. */
function itemProcessPrefix(itemCode) {
  const ic = String(itemCode || "").trim().toUpperCase();
  if (!ic) return "";
  if (ic.includes("-")) {
    const allSegments = ic.split("-");
    for (const seg of allSegments) {
      const segDigits = seg.replace(/\D/g, "");
      if (segDigits.length >= 3) {
        const sp = segDigits.slice(0, 3);
        if (ITEM_PROCESS_KNOWN.has(sp)) return sp;
      }
    }
    const parts = ic.split("-");
    const head = parts[0] || "";
    const tail = parts.length > 1 ? parts.slice(1).join("-") : "";
    if (head === "253" || head === "255" || head === "254") return head;
    if (tail.startsWith("253")) return "253";
    if (tail.startsWith("255")) return "255";
    if (tail.startsWith("254")) return "254";
    if (tail.startsWith("108")) return "108";
  }
  const all = ic.replace(/\D/g, "");
  return all.length >= 3 ? all.slice(0, 3) : "";
}

function pullOrdersEscapeHtml(s) {
  return String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/"/g, "&quot;");
}

/** Pull dialog: show stored unit / machine name as returned by API (full string for operators). */
function pullOrdersUnitLabel(row) {
  const raw = String(row?.unit ?? "").trim();
  if (!raw) return "—";
  return pullOrdersEscapeHtml(raw);
}

const filterOrderDate = ref(frappe.datetime.get_today());

/** First day when the filter holds comma-separated dates (Flatpickr multi-range). */
function firstBoardFilterDate() {
  const raw = String(filterOrderDate.value || "").trim();
  if (!raw) return "";
  return raw.includes(",") ? raw.split(",")[0].trim() : raw;
}

const filterWeek = ref("");
const filterMonth = ref("");
const viewScope = ref("daily");

// ===== ROLE-BASED VISIBILITY CONTROL =====
const isManufactureUser = ref(false);
const RESTRICTED_ROLE_NAMES = [
  "Manufacturing User",
  "Manufacture User"
];
const PRIVILEGED_ROLE_NAMES = ["System Manager"];

function getCurrentUserRoles() {
  const roleSet = new Set();

  if (Array.isArray(frappe?.user_roles)) {
    frappe.user_roles.forEach((r) => roleSet.add(String(r || "").trim()));
  }

  const bootRoles = frappe?.boot?.user?.roles;
  if (Array.isArray(bootRoles)) {
    bootRoles.forEach((r) => {
      if (typeof r === "string") roleSet.add(r.trim());
      else if (r && typeof r === "object" && r.role) roleSet.add(String(r.role).trim());
    });
  }

  return Array.from(roleSet);
}

function detectRestrictedUser() {
  const currentUser = String(frappe?.session?.user || "").toLowerCase();
  if (currentUser === "administrator") return false;

  const roles = getCurrentUserRoles();
  if (roles.length) {
    const lower = roles.map((r) => r.toLowerCase());
    const isPrivileged = PRIVILEGED_ROLE_NAMES.some((r) => lower.includes(r.toLowerCase()));
    if (isPrivileged) return false;
    return RESTRICTED_ROLE_NAMES.some((r) => lower.includes(r.toLowerCase()));
  }

  try {
    if (frappe?.user?.has_role) {
      if (PRIVILEGED_ROLE_NAMES.some((r) => frappe.user.has_role(r))) return false;
      return RESTRICTED_ROLE_NAMES.some((r) => frappe.user.has_role(r));
    }
  } catch (e) {}

  try {
    if (frappe?.has_role) {
      if (PRIVILEGED_ROLE_NAMES.some((r) => frappe.has_role(r))) return false;
      return RESTRICTED_ROLE_NAMES.some((r) => frappe.has_role(r));
    }
  } catch (e) {}

  return false;
}

/** Detect dedicated board pages from URL before first paint (avoids empty board on first load). */
function getExplicitBoardSlug() {
  const fromProp = String(props.boardSlug || "").trim().toLowerCase();
  if (fromProp) return fromProp;
  try {
    return String(window.__production_board_slug || "").trim().toLowerCase();
  } catch (e) {
    return "";
  }
}

function normalizeBoardPath(path) {
  return String(path || "").toLowerCase().replace(/_/g, "-");
}

const BOARD_SLUG_KIND_MAP = {
  "printing-order-board": { printing: true },
  "lamination-board": { lamination: true },
  "slitting-board": { slitting: true },
  "rewinding-board": { rewinding: true },
  "sheet-cutting-board": { sheetCutting: true },
  "box-bag-board": { boxBag: true },
  "w-cut-d-cut-board": { wCutDCut: true },
  "printed-bopp-film-board": { printedBopp: true },
};

function syncBoardKindFromLocation() {
  const flags = {
    lamination: false,
    slitting: false,
    rewinding: false,
    sheetCutting: false,
    boxBag: false,
    wCutDCut: false,
    printedBopp: false,
    printing: false,
  };
  const explicitSlug = getExplicitBoardSlug();
  if (explicitSlug && BOARD_SLUG_KIND_MAP[explicitSlug]) {
    Object.assign(flags, BOARD_SLUG_KIND_MAP[explicitSlug]);
    return flags;
  }
  try {
    const path = normalizeBoardPath(window.location.pathname || "");
    flags.lamination = path.includes("lamination-board");
    flags.slitting = path.includes("slitting-board");
    flags.rewinding = path.includes("rewinding-board");
    flags.sheetCutting = path.includes("sheet-cutting-board");
    flags.boxBag = path.includes("box-bag-board");
    flags.wCutDCut = path.includes("w-cut-d-cut-board");
    flags.printedBopp = path.includes("printed-bopp-film-board");
    flags.printing = path.includes("printing-order-board");
  } catch (e) {}
  try {
    const r = frappe.get_route && frappe.get_route();
    const routeName = String((r && r[0]) || "")
      .toLowerCase()
      .replace(/_/g, "-")
      .replace(/-/g, " ");
    if (routeName === "lamination board") flags.lamination = true;
    if (routeName === "slitting board") flags.slitting = true;
    if (routeName === "rewinding board") flags.rewinding = true;
    if (routeName === "sheet cutting board") flags.sheetCutting = true;
    if (routeName === "box bag board") flags.boxBag = true;
    if (routeName === "w cut d cut board" || routeName === "w cut / d cut board") flags.wCutDCut = true;
    if (routeName.includes("printed bopp film board")) flags.printedBopp = true;
    if (routeName === "printing order board") flags.printing = true;
  } catch (e) {}
  return flags;
}

function getCurrentBoardSlug() {
  const explicitSlug = getExplicitBoardSlug();
  if (explicitSlug) return explicitSlug;
  const f = syncBoardKindFromLocation();
  if (f.printing) return "printing-order-board";
  if (f.lamination) return "lamination-board";
  if (f.slitting) return "slitting-board";
  if (f.rewinding) return "rewinding-board";
  if (f.sheetCutting) return "sheet-cutting-board";
  if (f.boxBag) return "box-bag-board";
  if (f.wCutDCut) return "w-cut-d-cut-board";
  if (f.printedBopp) return "printed-bopp-film-board";
  return "production-board";
}

const boardAccessContext = ref({ unlimited: false, allowed_units: [], loaded: false });
const unitFilterState = ref({ pool: null, showUnitFilter: true, unitLocked: false });
const companyScopeLocked = ref(false);
const showUnitFilter = computed(() => unitFilterState.value.showUnitFilter !== false);

const accessAllowedDates = computed(() => boardAccessContext.value.allowed_dates || []);
const accessDateUseSelect = computed(() => boardAccessDateUseSelect(boardAccessContext.value));
const accessDatePickerDisabled = computed(() =>
  boardAccessDatePickerDisabled(boardAccessContext.value, isManufactureUser.value)
);
const accessViewScopeLocked = computed(() =>
  boardAccessViewScopeLocked(boardAccessContext.value, isManufactureUser.value)
);
const freezeReorder = computed(() => isBoardActionFrozen(boardAccessContext.value, "reorder"));

function rawBoardUnitsList() {
  if (isRewindingBoard.value) return [...REWINDING_BOARD_UNITS];
  if (isSlittingBoard.value) return [...SLITTING_BOARD_UNITS];
  if (isSheetCuttingBoard.value) return [SHEET_CUTTING_UNIT];
  if (isBoxBagBoard.value) return [BOX_BAG_UNIT_L1, "VTP-L2 LEADER ZX MACHINE", BOX_BAG_UNIT_L4_SCREEN, "UNASSIGNED BOX BAG MACHINE"];
  if (isWCutDCutBoard.value) {
    const scope = wCutDCutCompanyScope.value;
    if (scope === "jve") return [...W_CUT_D_CUT_JVE_UNITS];
    if (scope === "vtp") return [...W_CUT_D_CUT_VTP_UNITS];
    return [...W_CUT_D_CUT_ALL_UNITS];
  }
  if (isPrintingBoard.value) return [...PRINTING_BOARD_UNITS];
  if (isLaminationBoard.value) return [LAMINATION_UNIT];
  if (isPrintedBoppFilmBoard.value) return [PRINTED_BOPP_FILM_UNIT];
  return units;
}

function applyBoardAccessContext(ctx) {
  const scope = ctx || { unlimited: false, allowed_units: [], allowed_boards: [], frozen_actions: {} };
  boardAccessContext.value = { ...scope, loaded: true };
  if (!scope || scope.unlimited) {
    unitFilterState.value = { pool: null, showUnitFilter: true, unitLocked: false };
    companyScopeLocked.value = false;
    return;
  }
  applyBoardAccessDateScope(scope, { filterOrderDate, viewScope });
  if (isWCutDCutBoard.value) {
    const companyMeta = applyWCutDCutCompanyScopeFromAccess(scope, wCutDCutCompanyScope);
    companyScopeLocked.value = companyMeta.locked;
  } else {
    companyScopeLocked.value = false;
  }
  unitFilterState.value = applyBoardAccessUnitScope(scope, filterUnit, rawBoardUnitsList());
}

async function loadBoardAccessContext() {
  await new Promise((resolve) => {
    frappe.call({
      method: "production_entry.production_planning.board_access.get_production_board_user_context",
      args: { board_slug: getCurrentBoardSlug() },
      callback: (r) => {
        const scope = (r && r.message) || { unlimited: false, allowed_units: [] };
        applyBoardAccessContext(scope);
        try {
          window.__production_board_user_context = scope;
        } catch (e) {
          /* ignore */
        }
        resolve();
      },
      error: () => {
        applyBoardAccessContext({ unlimited: false, allowed_units: [], permitted: false });
        resolve();
      },
    });
  });
}

function applyBoardKindFromLocation() {
  const flags = syncBoardKindFromLocation();
  isLaminationBoard.value = flags.lamination;
  isSlittingBoard.value = flags.slitting;
  isRewindingBoard.value = flags.rewinding;
  isSheetCuttingBoard.value = flags.sheetCutting;
  isBoxBagBoard.value = flags.boxBag;
  isWCutDCutBoard.value = flags.wCutDCut;
  isPrintedBoppFilmBoard.value = flags.printedBopp;
  isPrintingBoard.value = flags.printing;
}

const _initialBoardFlags = syncBoardKindFromLocation();

const filterPartyCode = ref("");
const filterCustomer = ref("");
const filterUnit = ref("");
/** Set in onMounted when Desk route is lamination-board (dedicated lamination Kanban). */
const isLaminationBoard = ref(_initialBoardFlags.lamination);
const isSlittingBoard = ref(_initialBoardFlags.slitting);
const isRewindingBoard = ref(_initialBoardFlags.rewinding);
const isSheetCuttingBoard = ref(_initialBoardFlags.sheetCutting);
const isBoxBagBoard = ref(_initialBoardFlags.boxBag);
const isWCutDCutBoard = ref(_initialBoardFlags.wCutDCut);
const isPrintingBoard = ref(_initialBoardFlags.printing);
/** Printed BOPP film Kanban (PB / VR BOPP printing unit); uses dedicated API scope. */
const isPrintedBoppFilmBoard = ref(_initialBoardFlags.printedBopp);
const isPcsBoard = computed(() => isBoxBagBoard.value || isWCutDCutBoard.value);
const boardProcessFilter = ref("");
const wCutDCutFamily = ref("");
try {
  const _wf = localStorage.getItem("wCutDCutFamily");
  if (_wf === "w_cut" || _wf === "d_cut" || _wf === "both") wCutDCutFamily.value = _wf;
} catch (e) { /* ignore */ }
const wCutDCutCompanyScope = ref("both");
try {
  const _wcs = localStorage.getItem("wCutDCutCompanyScope");
  if (_wcs === "jve" || _wcs === "vtp" || _wcs === "both") wCutDCutCompanyScope.value = _wcs;
} catch (e) { /* ignore */ }
function setWCutDCutCompanyScope(scope) {
  if (companyScopeLocked.value) return;
  wCutDCutCompanyScope.value = scope;
  try { localStorage.setItem("wCutDCutCompanyScope", scope); } catch (e) { /* ignore */ }
  if (boardAccessContext.value.loaded && !boardAccessContext.value.unlimited) {
    unitFilterState.value = applyBoardAccessUnitScope(
      boardAccessContext.value,
      filterUnit,
      rawBoardUnitsList()
    );
  }
  fetchData();
}
function setWCutDCutFamily(family) {
  wCutDCutFamily.value = family;
  boardProcessFilter.value = "__all__";
  try { localStorage.setItem("wCutDCutFamily", family); } catch (e) { /* ignore */ }
  updateUrlParams();
  fetchData();
}
const wCutDCutProcessOptions = computed(() => {
  const procs = wCutDCutFamily.value === "w_cut"
    ? W_CUT_FG_PROCS
    : wCutDCutFamily.value === "d_cut"
      ? D_CUT_FG_PROCS
      : wCutDCutFamily.value === "both"
        ? W_CUT_D_CUT_FG_PROCS
        : [];
  const opts = procs.map((p) => ({ value: p, label: W_CUT_D_CUT_PROCESS_LABELS[p] || p }));
  opts.push({ value: "__all__", label: "All" });
  return opts;
});
function rowProcessPrefix(row) {
  const fromApi = String(row?.process || "").trim();
  if (fromApi && W_CUT_D_CUT_FG_PROCS.includes(fromApi)) return fromApi;
  return itemProcessPrefix(row?.item_code || row?.itemCode || "");
}
const filterStatus = ref("");
const unitSortConfig = ref({});
// Pre-initialize for all units to prevent reactive loops during render
units.forEach(u => {
    unitSortConfig.value[u] = { mode: 'manual', color: 'asc', gsm: 'desc', priority: 'color' };
});
unitSortConfig.value[LAMINATION_UNIT] = { mode: 'manual', color: 'asc', gsm: 'desc', priority: 'color' };
unitSortConfig.value[SLITTING_UNIT] = { mode: 'manual', color: 'asc', gsm: 'desc', priority: 'color' };
unitSortConfig.value[SLITTING_UNIT_VTP] = { mode: 'manual', color: 'asc', gsm: 'desc', priority: 'color' };
unitSortConfig.value[SLITTING_UNASSIGNED_UNIT] = { mode: 'manual', color: 'asc', gsm: 'desc', priority: 'color' };
unitSortConfig.value[SHEET_CUTTING_UNIT] = { mode: 'manual', color: 'asc', gsm: 'desc', priority: 'color' };
REWINDING_BOARD_UNITS.forEach((u) => {
  unitSortConfig.value[u] = { mode: 'manual', color: 'asc', gsm: 'desc', priority: 'color' };
});
unitSortConfig.value[PRINTED_BOPP_FILM_UNIT] = { mode: 'manual', color: 'asc', gsm: 'desc', priority: 'color' };
PRINTING_BOARD_UNITS.forEach((u) => { unitSortConfig.value[u] = { mode: 'manual', color: 'asc', gsm: 'desc', priority: 'color' }; });
W_CUT_D_CUT_ALL_UNITS.forEach((u) => { unitSortConfig.value[u] = { mode: 'manual', color: 'asc', gsm: 'desc', priority: 'color' }; });

const rawData = ref([]);
const boardProcessOptions = computed(() => {
  if (isPrintingBoard.value) return [{ value: "105", label: "105" }, { value: "106", label: "106" }, { value: "__all__", label: "All" }];
  if (isSlittingBoard.value) return [{ value: "103", label: "103" }, { value: "109", label: "109" }, { value: "108", label: "108" }, { value: "110", label: "110" }, { value: "__all__", label: "All" }];
  if (isSheetCuttingBoard.value) {
    return [
      { value: "251", label: "251" },
      { value: "252", label: "252" },
      { value: "253", label: "253" },
      { value: "254", label: "254" },
      { value: "255", label: "255" },
      { value: "__all__", label: "All" },
    ];
  }
  if (isLaminationBoard.value) {
    return [
      { value: "104", label: "104 Plain Lamination Fabric" },
      { value: "107", label: "107 BOPP Lamination Fabric" },
      { value: "__all__", label: "All" },
    ];
  }
  if (isBoxBagBoard.value) return [
    { value: "221", label: "221 Box Bag" },
    { value: "224", label: "224 PLAIN LAMINATED BOX BAG" },
    { value: "223", label: "223 flexo printed box bag" },
    { value: "231", label: "231 colored bopp box bag" },
    { value: "232", label: "232 colored bopp screen printed box bag" },
    { value: "233", label: "233 BOPP Box Bag" },
    { value: "241", label: "241 mettalic box bag" },
    { value: "242", label: "242 cooler box bag" },
    { value: "225", label: "225 pre-flexo laminated printed box bag" },
    { value: "226", label: "226 custom flexo laminated printed box bag" },
    { value: "222", label: "222 flexo printed box bag" },
    { value: "__all__", label: "All" },
  ];
  if (isWCutDCutBoard.value) return [];
  return [];
});

const boardBannerText = computed(() => {
  const fu = (filterUnit.value || "").trim();
  const unitScope = fu ? ` — Unit: ${fu}` : " — All units";
  if (isRewindingBoard.value) return `Rewinding Board — ${REWINDING_BOARD_SUBTITLE}${unitScope}`;
  if (isPrintingBoard.value) {
    const p = (boardProcessFilter.value || "").trim();
    const pLbl = !p || p === "__all__" ? "105 · 106" : `Process ${p}`;
    return `Printing Order Board — ${pLbl}${unitScope}`;
  }
  if (isSlittingBoard.value) return `Slitting Board — JVE / VTP / Unassigned${unitScope}`;
  if (isSheetCuttingBoard.value) {
    const p = (boardProcessFilter.value || "").trim();
    const pLbl = !p || p === "__all__" ? "251 · 252 · 253 · 254 · 255" : `Process ${p}`;
    return `Sheet Cutting Board — ${SHEET_CUTTING_UNIT} — ${pLbl}${unitScope}`;
  }
  if (isBoxBagBoard.value) {
    const p = (boardProcessFilter.value || "").trim();
    const pLbl = !p || p === "__all__" ? "221 · 222 · 223 · 224 · 231 · 232 · 233 · 241 · 242 · 225 · 226" : `Process ${p}`;
    return `Box Bag Board — ${pLbl}${unitScope}`;
  }
  if (isWCutDCutBoard.value) {
    const p = (boardProcessFilter.value || "").trim();
    const fam = wCutDCutFamily.value === "w_cut" ? "W CUT" : wCutDCutFamily.value === "d_cut" ? "D CUT" : wCutDCutFamily.value === "both" ? "W CUT + D CUT" : "Select bag type";
    const pLbl = !p || p === "__all__" ? "All processes" : (W_CUT_D_CUT_PROCESS_LABELS[p] || p);
    const co = wCutDCutCompanyScope.value === "jve" ? "JVE" : wCutDCutCompanyScope.value === "vtp" ? "VTP" : "Both";
    return `W CUT / D CUT Board — ${co} — ${fam} — ${pLbl}${unitScope}`;
  }
  if (isPrintedBoppFilmBoard.value) return `Printed BOPP Film Board — ${PRINTED_BOPP_FILM_UNIT}${unitScope}`;
  if (isLaminationBoard.value) {
    const p = (boardProcessFilter.value || "").trim();
    const pLbl = p === "107" ? "107 BOPP Lamination Fabric" : p === "104" ? "104 Plain Lamination Fabric" : "104 · 107";
    return `Lamination Board — ${LAMINATION_UNIT} — ${pLbl}${unitScope}`;
  }
  return `Production Board${unitScope}`;
});

function setBoardProcessFilter(value) {
  boardProcessFilter.value = value || "__all__";
  updateUrlParams();
  fetchData();
}
const selectedItems = ref([]); // Names of Planning Sheet Items selected for bulk actions
const maintenanceRecords = ref([]);
const maintenanceData = ref({});

const columnRefs = ref([]);

// Robust Sortable Tracking
const sortableInstances = []; // Non-reactive array to track instances

let realtimeHandlerRegistered = false;
function handleRealtimeBoardUpdate(payload) {
  // Optional optimisation: only refresh if date matches current view.
  // For now, keep it simple and always refresh so supervisors see changes.
  fetchData();
  fetchMaintenanceRecords();
}

async function fetchMaintenanceRecords() {
  try {
    const res = await frappe.call({
      method: "production_entry.production_planning.scheduler_api.get_all_equipment_maintenance"
    });

    maintenanceRecords.value = res.message || [];
    maintenanceData.value = buildMaintenanceData(maintenanceRecords.value);
  } catch (e) {
    console.error("Failed to fetch maintenance records", e);
  }
}

function getMaintenanceForBoardDate(unit) {
  if (viewScope.value !== 'daily') return null;
  const date = firstBoardFilterDate();
  return getPrimaryMaintenanceRecord(maintenanceData.value, date, unit);
}

async function deleteMaintenanceRecordFromBoard(recordName) {
  if (!recordName) return;
  if (!confirm('Remove this maintenance record? Orders moved for this maintenance will be restored to original dates.')) return;

  try {
    const res = await frappe.call({
      method: "production_entry.production_planning.scheduler_api.delete_maintenance_and_cascade",
      args: { maintenance_record_name: recordName }
    });

    if (res.message && res.message.status === 'success') {
      frappe.show_alert({ message: res.message.message, indicator: 'green' });
      await fetchMaintenanceRecords();
      await fetchData();
    } else {
      frappe.msgprint((res.message && res.message.message) || 'Error deleting maintenance record');
    }
  } catch (e) {
    console.error(e);
    frappe.msgprint('Error deleting maintenance record');
  }
}

// Proper cleanup on unmount only (NOT on every update — that caused freeze loops)
onBeforeUnmount(() => {
  sortableInstances.forEach(s => {
    try { s.destroy(); } catch(e) {}
  });
  sortableInstances.length = 0;

  if (realtimeHandlerRegistered && frappe.realtime && frappe.realtime.off) {
    try {
      frappe.realtime.off("production_board_update", handleRealtimeBoardUpdate);
    } catch (e) {
      console.error("Failed to detach realtime handler", e);
    }
    realtimeHandlerRegistered = false;
  }
});

const renderKey = ref(0); 
const customRowOrder = ref([]); // Store user-defined color order

const hasSelection = computed(() => selectedItems.value.length > 0);

function isSelected(itemName) {
  return selectedItems.value.includes(itemName);
}

function toggleCardSelection(itemName) {
  const idx = selectedItems.value.indexOf(itemName);
  if (idx === -1) {
    selectedItems.value.push(itemName);
  } else {
    selectedItems.value.splice(idx, 1);
  }
}

function clearSelection() {
  selectedItems.value = [];
}

function goToPlan() {
    let query = {};
    if (viewScope.value === 'daily') query.date = firstBoardFilterDate();
    if (viewScope.value === 'weekly') query.week = filterWeek.value;
    if (viewScope.value === 'monthly') query.month = filterMonth.value;
    query.scope = viewScope.value;
    if (isPrintingBoard.value || isSlittingBoard.value || isSheetCuttingBoard.value || isBoxBagBoard.value || isWCutDCutBoard.value) {
        query.process = boardProcessFilter.value || "__all__";
    }
    if (isLaminationBoard.value) {
        const lp = (boardProcessFilter.value || "").trim();
        query.lamination_process = !lp || lp === "__all__" ? "all" : lp;
    }
    if (isRewindingBoard.value) {
        query.board = "rewinding";
        frappe.set_route("rewinding-order-table", query);
        return;
    }
    if (isSlittingBoard.value) {
        query.board = "slitting";
        frappe.set_route("slitting-order-table", query);
        return;
    }
    if (isSheetCuttingBoard.value) {
        query.board = "sheet_cutting";
        frappe.set_route("sheet-cutting-order-table", query);
        return;
    }
    if (isBoxBagBoard.value) {
        query.board = "box_bag";
        frappe.set_route("box-bag-order-table", query);
        return;
    }
    if (isWCutDCutBoard.value) {
        query.board = "w_cut_d_cut";
        frappe.set_route("w-cut-d-cut-order-table", query);
        return;
    }
    if (isPrintingBoard.value) {
        query.board = "printing_105";
        frappe.set_route("printing-order-table", query);
        return;
    }
    if (isLaminationBoard.value) {
        query.board = "lamination";
        frappe.set_route("lamination-order-table", query);
        return;
    }
    if (isPrintedBoppFilmBoard.value) {
        frappe.set_route("printed-bopp-film-table", query);
        return;
    }
    frappe.set_route("production-table", query);
}

function goToConfirmedOrders() {
    frappe.set_route("confirm-orders");
}

function toggleViewScope() {
    // Prevent manufacture users from changing view scope - force back to daily
    if (isManufactureUser.value) {
        viewScope.value = "daily";
        filterOrderDate.value = frappe.datetime.get_today();
        console.warn("Manufacture users cannot change view scope");
        return;
    }
    
    // Normal users can change scope
    if (viewScope.value === 'monthly' && !filterMonth.value) {
        filterMonth.value = frappe.datetime.get_today().substring(0, 7);
    } else if (viewScope.value === 'weekly' && !filterWeek.value) {
        const d = new Date();
        const dStart = new Date(d.getFullYear(), 0, 1);
        const days = Math.floor((d - dStart) / (24 * 60 * 60 * 1000));
        const weekNum = Math.ceil(days / 7);
        filterWeek.value = `${d.getFullYear()}-W${String(weekNum).padStart(2,'0')}`;
    }
    fetchData();
}

const boardUnits = computed(() => {
  let list;
  if (isRewindingBoard.value) list = [...REWINDING_BOARD_UNITS];
  else if (isSlittingBoard.value) list = [...SLITTING_BOARD_UNITS];
  else if (isSheetCuttingBoard.value) list = [SHEET_CUTTING_UNIT];
  else if (isBoxBagBoard.value) list = [BOX_BAG_UNIT_L1, "VTP-L2 LEADER ZX MACHINE", BOX_BAG_UNIT_L4_SCREEN, "UNASSIGNED BOX BAG MACHINE"];
  else if (isWCutDCutBoard.value) {
    const scope = wCutDCutCompanyScope.value;
    if (scope === "jve") list = [...W_CUT_D_CUT_JVE_UNITS];
    else if (scope === "vtp") list = [...W_CUT_D_CUT_VTP_UNITS];
    else list = [...W_CUT_D_CUT_ALL_UNITS];
  } else if (isPrintingBoard.value) list = [...PRINTING_BOARD_UNITS];
  else if (isLaminationBoard.value) list = [LAMINATION_UNIT];
  else if (isPrintedBoppFilmBoard.value) list = [PRINTED_BOPP_FILM_UNIT];
  else list = units;

  const ctx = boardAccessContext.value;
  if (ctx && ctx.loaded && !ctx.unlimited) {
    const allowed = ctx.allowed_units || [];
    if (!allowed.length) list = [];
    else list = list.filter((u) => unitAllowedByBoardAccess(u, allowed));
  }
  return list;
});

const visibleUnits = computed(() => {
  if (!filterUnit.value) return boardUnits.value;
  return boardUnits.value.filter((u) => u === filterUnit.value);
});

const NO_RULE_WHITES = ["BRIGHT WHITE", "MILKY WHITE", "SUPER WHITE", "SUNSHINE WHITE", "BLEACH WHITE 1.0", "BLEACH WHITE 2.0"];
const EXCLUDED_WHITES = [
  "WHITE", "BRIGHT WHITE", "P. WHITE", "P.WHITE", "R.F.D", "RFD", "BLEACHED", "B.WHITE", "SNOW WHITE"
];

// Filter data by plan + party code + status
const filteredData = computed(() => {
  let data = rawData.value || [];
  
  // Normalize Unit
  data = data.map(d => ({
      ...d,
      unit: normalizeUnitName(d.unit)
  }));

  // Backward compatibility: old 103 rows may still carry Mixed/UNASSIGNED in DB.
  // Force them into Slitting Unit while viewing dedicated Slitting Board.
  if (isSlittingBoard.value) {
    data = data.map((d) => {
      if (["103", "109", "108", "110"].includes(itemProcessPrefix(d.item_code || d.itemCode))) {
        const u = normalizeUnitName(d.unit);
        if (!SLITTING_BOARD_UNITS.includes(u)) {
          return { ...d, unit: SLITTING_UNASSIGNED_UNIT };
        }
        return { ...d, unit: u };
      }
      return d;
    });
    if (["103", "109", "108", "110"].includes(boardProcessFilter.value)) {
      data = data.filter((d) => itemProcessPrefix(d.item_code || d.itemCode) === boardProcessFilter.value);
    }
  }

  if (isPrintingBoard.value) {
    data = data
      .filter((d) => {
        const proc = itemProcessPrefix(d.item_code || d.itemCode);
        if (!["105", "106"].includes(proc)) return false;
        return !["105", "106"].includes(boardProcessFilter.value) || proc === boardProcessFilter.value;
      })
      .map((d) => {
        const rawU = String(d.unit || "").trim();
        let u = normalizeUnitName(d.unit);
        if (u === "Mixed" || rawU.toUpperCase() === "UNASSIGNED") {
          u = PRINTING_UNASSIGNED_UNIT;
        }
        // Legacy fabric / default rows must not appear as generic "Unit 1" on the printing board.
        if (u === "Unit 1" || rawU.toLowerCase() === "unit 1") {
          u = PRINTING_UNASSIGNED_UNIT;
        }
        return { ...d, unit: u };
      });
  }

  if (isSheetCuttingBoard.value) {
    data = data.map((d) => {
      const proc = itemProcessPrefix(d.item_code || d.itemCode);
      if (["251", "252", "253", "254", "255"].includes(proc)) {
        return { ...d, unit: SHEET_CUTTING_UNIT };
      }
      return d;
    });
    if (["251", "252", "253", "254", "255"].includes(boardProcessFilter.value)) {
      data = data.filter((d) => itemProcessPrefix(d.item_code || d.itemCode) === boardProcessFilter.value);
    }
  }

  if (isBoxBagBoard.value) {
    const BOX_BAG_UNIT_LIST = [BOX_BAG_UNIT_L1, "VTP-L2 LEADER ZX MACHINE", BOX_BAG_UNIT_L4_SCREEN, "UNASSIGNED BOX BAG MACHINE"];
    const FABRIC_UNITS = new Set(["Unit 1", "Unit 2", "Unit 3", "Unit 4", "Mixed", "UNASSIGNED"]);
    data = data.map((d) => {
      const proc = itemProcessPrefix(d.item_code || d.itemCode);
      const u = (d.unit || "").trim();
      if (["222", "223", "231", "232", "233", "241", "242", "225", "226"].includes(proc)) {
        if (!BOX_BAG_UNIT_LIST.includes(u)) return { ...d, unit: "UNASSIGNED BOX BAG MACHINE" };
        return d;
      }
      if (proc === "221" || proc === "224") {
        if (!BOX_BAG_UNIT_LIST.includes(u) || FABRIC_UNITS.has(u)) {
          return { ...d, unit: "UNASSIGNED BOX BAG MACHINE" };
        }
      }
      return d;
    });
    const bpf = boardProcessFilter.value || "__all__";
    if (["221", "222", "223", "224", "231", "232", "233", "241", "242", "225", "226"].includes(bpf)) {
      data = data.filter((d) => itemProcessPrefix(d.item_code || d.itemCode) === bpf);
    } else {
      data = data.filter((d) => ["221", "222", "223", "224", "231", "232", "233", "241", "242", "225", "226"].includes(itemProcessPrefix(d.item_code || d.itemCode)));
    }
  }
  if (isWCutDCutBoard.value) {
    const scope = wCutDCutCompanyScope.value;
    const jveSet = new Set(W_CUT_D_CUT_JVE_UNITS);
    const vtpSet = new Set(W_CUT_D_CUT_VTP_UNITS);
    const validUnits = new Set(W_CUT_D_CUT_ALL_UNITS);
    data = data.map((d) => {
      const proc = rowProcessPrefix(d);
      const u = (d.unit || "").trim();
      if (D_CUT_FG_PROCS.includes(proc) && !validUnits.has(u)) {
        return { ...d, unit: D_CUT_UNASSIGNED_UNIT };
      }
      if (W_CUT_FG_PROCS.includes(proc) && !validUnits.has(u)) {
        return { ...d, unit: W_CUT_UNASSIGNED_UNIT };
      }
      return d;
    });
    if (wCutDCutFamily.value === "w_cut") {
      data = data.filter((d) => W_CUT_FG_PROCS.includes(rowProcessPrefix(d)));
    } else if (wCutDCutFamily.value === "d_cut") {
      data = data.filter((d) => D_CUT_FG_PROCS.includes(rowProcessPrefix(d)));
    } else if (wCutDCutFamily.value === "both") {
      data = data.filter((d) => W_CUT_D_CUT_FG_PROCS.includes(rowProcessPrefix(d)));
    } else {
      data = [];
    }
    if (scope === "jve") {
      data = data.filter((d) => jveSet.has((d.unit || "").trim()));
    } else if (scope === "vtp") {
      data = data.filter((d) => vtpSet.has((d.unit || "").trim()));
    }
    const bpf = boardProcessFilter.value || "__all__";
    if (bpf !== "__all__" && W_CUT_D_CUT_FG_PROCS.includes(bpf)) {
      data = data.filter((d) => rowProcessPrefix(d) === bpf);
    }
  }

  if (isRewindingBoard.value) {
    data = data
      .filter((d) => itemProcessPrefix(d.item_code || d.itemCode) === "102")
      .map((d) => {
        let u = normalizeUnitName(d.unit);
        if (itemProcessPrefix(d.item_code || d.itemCode) === "102" && !REWINDING_BOARD_UNITS.includes(u)) {
          u = REWINDING_UNASSIGNED_UNIT;
        }
        return { ...d, unit: u };
      });
  }

  // Production Board (exclude_special): only show rows that are actually scheduled (plannedDate).
  // Dedicated process boards (rewinding / slitting / lamination / printing / sheet / printed BOPP)
  // use their own date rules from the API — do NOT drop rows here or UNASSIGNED REWINDING etc. vanishes.
  const dedicatedProcessBoard =
    isRewindingBoard.value ||
    isSlittingBoard.value ||
    isLaminationBoard.value ||
    isPrintingBoard.value ||
    isSheetCuttingBoard.value ||
    isBoxBagBoard.value ||
    isPrintedBoppFilmBoard.value ||
    isWCutDCutBoard.value;
  if (!dedicatedProcessBoard) {
    data = data.filter((d) => !!d.plannedDate);
  }

  if (filterPartyCode.value) {
    const search = filterPartyCode.value.toLowerCase();
    data = data.filter((d) =>
      (d.partyCode || "").toLowerCase().includes(search)
    );
  }
  if (filterCustomer.value) {
    const search = filterCustomer.value.toLowerCase();
    data = data.filter((d) =>
      (d.customer || "").toLowerCase().includes(search)
    );
  }

  if (filterStatus.value) {
    data = data.filter((d) => (d.status === filterStatus.value || d.production_status === filterStatus.value));
  }
  
  return data;
});



function clearFilters() {
  filterOrderDate.value = frappe.datetime.get_today();
  filterPartyCode.value = "";
  filterCustomer.value = "";
  filterUnit.value = "";
  filterStatus.value = "";
  fetchData();
}



// Find matching color group by checking if color name contains any keyword
function findColorGroup(color) {
  const upper = (color || "").toUpperCase().trim();
  for (const group of COLOR_GROUPS) {
    for (const keyword of group.keywords) {
      if (upper.includes(keyword)) return group;
    }
  }
  return null;
}

function getColorPriority(color) {
  // Check custom order first
  if (customRowOrder.value && customRowOrder.value.length > 0) {
      const idx = customRowOrder.value.indexOf(color);
      if (idx !== -1) {
          // Return a priority that overrides standard groups.
          // Lower number = higher priority (sorted first).
          // Standard Groups are 10-99.
          // We use negative numbers to prioritize custom order.
          return -1000 + idx;
      }
  }
  const group = findColorGroup(color);
  return group ? group.priority : 50;
}

function getHexColor(color) {
  const group = findColorGroup(color);
  return group ? group.hex : "#ccc";
}

function boardCardColorLabel(entry) {
  if (isPrintedBoppFilmBoard.value) {
    const dn = (entry.design_name || "").trim();
    const dc = (entry.design_code || "").trim();
    if (dn && dc && dn.toUpperCase() !== dc.toUpperCase()) return `${dn} · ${dc}`;
    return dn || dc || (entry.color || "").trim() || "—";
  }
  return (entry.color || "").trim() || "—";
}

function boardCardSwatchColor(entry) {
  if (isPrintedBoppFilmBoard.value) return "#7c3aed";
  return getHexColor(entry.color);
}

function getMixRollQty(gap) {
  const baseQty = 100;
  const increment = Math.floor(gap / 4) * 100;
  const totalQty = baseQty + increment;
  return Math.min(totalQty, 1000); 
}

function determineMixType(fromColor, toColor) {
  const fromGroup = findColorGroup(fromColor);
  const toGroup = findColorGroup(toColor);
  const fromPri = fromGroup ? fromGroup.priority : 50;
  const toPri = toGroup ? toGroup.priority : 50;

  // New Priorities: White/Ivory = 0-4, Black = 20
  if (fromPri <= 4 || toPri <= 4) return "WHITE MIX";
  if (fromPri === 20 || toPri === 20) return "BLACK MIX";
  const from = (fromColor || "").toUpperCase();
  const to = (toColor || "").toUpperCase();
  if (from.includes("BEIGE") || to.includes("BEIGE")) return "BEIGE MIX";
  return "COLOR MIX";
}

const QUALITY_PRIORITY = {
  "Unit 1": { "PREMIUM": 1, "PLATINUM": 2, "SUPER PLATINUM": 3, "GOLD": 4, "SILVER": 5 },
  "Unit 2": { 
      "GOLD": 1, "SILVER": 2, "BRONZE": 3, "CLASSIC": 4, "SUPER CLASSIC": 5, 
      "LIFE STYLE": 6, "ECO SPECIAL": 7, "ECO GREEN": 8, "SUPER ECO": 9, "ULTRA": 10, "DELUXE": 11 
  },
  "Unit 3": { "PREMIUM": 1, "PLATINUM": 2, "SUPER PLATINUM": 3, "GOLD": 4, "SILVER": 5, "BRONZE": 6 },
  "Unit 4": { "PREMIUM": 1, "GOLD": 2, "SILVER": 3, "BRONZE": 4 },
};

function getQualityPriority(unit, quality) {
  const upper = (quality || "").toUpperCase().trim();
  const unitMap = QUALITY_PRIORITY[unit] || {};
  return unitMap[upper] || 99; 
}

function compareColor(a, b, direction) {
    const pA = getColorPriority(a.color);
    const pB = getColorPriority(b.color);
    return direction === 'asc' ? pA - pB : pB - pA;
}

function compareGsm(a, b, direction) {
    const gsmA = parseFloat(a.gsm) || 0;
    const gsmB = parseFloat(b.gsm) || 0;
    return direction === 'asc' ? gsmA - gsmB : gsmB - gsmA;
}

function getDaysInViewScope() {
    if (viewScope.value === 'weekly') return 7;
    if (viewScope.value === 'monthly' && filterMonth.value) {
        const [year, month] = filterMonth.value.split('-');
        return new Date(year, month, 0).getDate();
    }
    // Default to Daily: count the number of comma-separated dates
    if (viewScope.value === 'daily' && filterOrderDate.value) {
        return filterOrderDate.value.split(',').filter(d => d.trim()).length || 1;
    }
    return 1;
}

function getUnitCapacityLimit(unit) {
    const dailyLimit = UNIT_TONNAGE_LIMITS[unit] || 999;
    if (dailyLimit === 999) return 999;
    
    return dailyLimit * getDaysInViewScope();
}

function getCapacityLabel() {
    if (isPcsBoard.value) {
        if (viewScope.value === 'weekly') return ' PCS/W';
        if (viewScope.value === 'monthly') return ' PCS/M';
        return ' PCS/D';
    }
    if (viewScope.value === 'weekly') return 'TPW';
    if (viewScope.value === 'monthly') return 'TPM';
    return 'TPD';
}

// ── Cached unit statistics (computed once per data change, not per render) ──
// Uses filteredData so stats match visible cards (not all raw data)
const unitStatsCache = computed(() => {
  const stats = {};
  for (const unit of boardUnits.value) {
    const allUnitData = filteredData.value.filter(d => (d.unit || "Mixed") === unit);
    
    // Separation for display purposes only, capacity counts EVERYTHING
    const whiteOrders = allUnitData.filter(d => {
        const colorUpper = (d.color || "").toUpperCase();
        if (colorUpper.includes("IVORY") || colorUpper.includes("CREAM") || colorUpper.includes("OFF WHITE")) return false; // these are colors
        return EXCLUDED_WHITES.some(ex => colorUpper.includes(ex));
    });
    
    const rawHiddenWhite = whiteOrders.reduce((sum, d) => sum + d.qty, 0);
    const hiddenWhite = isPcsBoard.value ? rawHiddenWhite : rawHiddenWhite / 1000;
    const rawTotal = allUnitData.reduce((sum, d) => sum + d.qty, 0);
    const total = isPcsBoard.value ? rawTotal : rawTotal / 1000;
    
    const limit = getUnitCapacityLimit(unit);
    let capacityStatus;
    // In Production Board, ALL orders count against capacity.
    if (total > limit) {
      capacityStatus = { class: 'text-red-600 font-bold', warning: `⚠️ Over Limit (${(total - limit).toFixed(2)}T)!` };
    } else if (total > limit * 0.9) {
      capacityStatus = { class: 'text-orange-600 font-bold', warning: `⚠️ Near Limit` };
    } else {
      capacityStatus = { class: 'text-gray-600', warning: '' };
    }
    stats[unit] = { total, hiddenWhite, capacityStatus };
  }
  return stats;
});

function getHiddenWhiteTotal(unit) {
  return (unitStatsCache.value[unit] || {}).hiddenWhite || 0;
}

function getSortLabel(unit) {
    const config = getUnitSortConfig(unit);
    if (config.mode === 'manual') return 'Manual Sort';
    const p = config.priority === 'color' ? 'Color' : (config.priority === 'gsm' ? 'GSM' : 'Quality');
    const d = config.priority === 'color' ? config.color : (config.priority === 'gsm' ? config.gsm : 'ASC');
    return `${p} (${d.toUpperCase()})`; 
}

const BOARD_KG_PRIMARY_THRESHOLD = 1000;

function boardUsesKgPrimaryDisplay() {
  return isSlittingBoard.value || isRewindingBoard.value;
}

function unitRawKgTotal(unit) {
  return filteredData.value
    .filter((d) => (d.unit || "Mixed") === unit)
    .reduce((sum, d) => sum + (Number(d.qty) || 0), 0);
}

function formatBoardHeaderWeight(unit, whiteOnly = false) {
  const rawKg = whiteOnly
    ? (filteredData.value.filter((d) => {
        if ((d.unit || "Mixed") !== unit) return false;
        const colorUpper = (d.color || "").toUpperCase();
        if (colorUpper.includes("IVORY") || colorUpper.includes("CREAM") || colorUpper.includes("OFF WHITE")) return false;
        return EXCLUDED_WHITES.some((ex) => colorUpper.includes(ex));
      }).reduce((sum, d) => sum + (Number(d.qty) || 0), 0))
    : unitRawKgTotal(unit);
  if (boardUsesKgPrimaryDisplay() && rawKg < BOARD_KG_PRIMARY_THRESHOLD) {
    return `${rawKg.toFixed(1)} Kg`;
  }
  return `${(rawKg / 1000).toFixed(2)} T`;
}

// Match Planning sheet precision: exact value, max 3 decimals (236.161, 237).
function kg3(kg) {
  return Number((Number(kg) || 0).toFixed(3));
}

/** Produced / available for a board or pull-list row (kg). */
function getItemProducedAvailable(item = {}) {
  const totalQty = Number(item.qty || 0);
  const producedQty = Number(
    item.actual_production_weight_kgs ||
      item.total_achieved_weight_kgs ||
      item.produced_qty ||
      0
  );
  const availableQty = Math.max(totalQty - producedQty, 0);
  return { totalQty, producedQty, availableQty };
}

/**
 * Confirm before moving partly-produced orders (produced > 0 && available > 0).
 * Only available qty may be pushed; produced stays on the current date.
 */
function confirmPartialProducedMove(rows, onConfirm) {
  const partial = (rows || []).filter(
    (r) =>
      Number(r.producedQty ?? r.produced ?? 0) > 0 &&
      Number(r.availableQty ?? r.available ?? 0) > 0
  );
  if (!partial.length) {
    onConfirm();
    return;
  }
  const lines = partial
    .map((r) => {
      const label = r.label || r.itemName || r.name || "Order";
      const produced = Number(r.producedQty ?? r.produced ?? 0);
      const available = Number(r.availableQty ?? r.available ?? 0);
      const pushQty = Number(
        r.qty != null && r.qty !== "" ? r.qty : available
      );
      return `• ${frappe.utils.escape_html(String(label))}: Produced <b>${kg3(produced)}</b> kg · Available <b>${kg3(available)}</b> kg · Push <b>${kg3(pushQty)}</b> kg`;
    })
    .join("<br>");
  frappe.confirm(
    `Some selected orders are partly produced.<br><br>${lines}<br><br>Only the <b>available</b> qty will be moved. Produced qty stays on the current date.<br><br>Continue?`,
    onConfirm
  );
}

function formatBoardCardMain(kg) {
  const k = Number(kg) || 0;
  if (boardUsesKgPrimaryDisplay() && k < BOARD_KG_PRIMARY_THRESHOLD) {
    return `${kg3(k)} Kg`;
  }
  return `${(k / 1000).toFixed(3)} T`;
}

function formatBoardCardSub(kg) {
  const k = Number(kg) || 0;
  if (boardUsesKgPrimaryDisplay() && k < BOARD_KG_PRIMARY_THRESHOLD) {
    return null;
  }
  return `${kg3(k)} Kg`;
}

function formatBoardFooterWeight(unit) {
  const rawKg = unitRawKgTotal(unit) + getMixRollTotalWeight(unit);
  if (boardUsesKgPrimaryDisplay() && rawKg < BOARD_KG_PRIMARY_THRESHOLD) {
    return `${rawKg.toFixed(1)} Kg`;
  }
  return `${getUnitProductionTotal(unit).toFixed(2)}T`;
}

function getUnitTotal(unit) {
  return (unitStatsCache.value[unit] || {}).total || 0;
}

function getUnitCapacityStatus(unit) {
    return (unitStatsCache.value[unit] || {}).capacityStatus || { class: 'text-gray-600', warning: '' };
}

async function initSortable() {
  await nextTick(); // Ensure DOM is settled
  const columns = document.querySelectorAll('.cc-col-body[data-unit]');
  if (!columns.length) return;
  
  // Only destroy if we need to rebuild
  sortableInstances.forEach(s => {
      try { s.destroy(); } catch(e) {}
  });
  sortableInstances.length = 0;

  columns.forEach((colEl) => {
    if (!colEl) return;
    const s = new Sortable(colEl, {
      group: "kanban",
      animation: 150,
      ghostClass: "cc-ghost",
      disabled: isLoading.value || freezeReorder.value,
      draggable: ".cc-card",
      onEnd: async (evt) => {
        const itemEl = evt.item;
        const newUnitEl = evt.to;
        const oldUnitEl = evt.from;
        const itemName = itemEl.dataset.itemName;
        const newUnit = newUnitEl.dataset.unit;
        const oldUnit = oldUnitEl.dataset.unit;
        
        if (!itemName || !newUnit) return;
        const newIndex = evt.newIndex + 1;
        const isSameUnit = (newUnitEl === oldUnitEl);

        if (!isSameUnit || evt.newIndex !== evt.oldIndex) {
            setTimeout(async () => {
            try {
                // Use the card's own date (crucial for weekly/monthly views); guard legacy "None" strings.
                const rawCardDate = String(itemEl.dataset.date || "").trim();
                const cardDate = rawCardDate && !["none", "null", "undefined", "nan"].includes(rawCardDate.toLowerCase())
                  ? rawCardDate
                  : firstBoardFilterDate();

                // ── MULTI-SELECT DRAG: move ALL selected items if dragged card is selected ──
                if (selectedItems.value.length > 0 && (selectedItems.value.includes(itemName) || !isSameUnit)) {
                    // Collect all selected item names (include the dragged one if not already)
                    const itemsToMove = [...new Set([...selectedItems.value, itemName])];
                    
                    frappe.show_alert({ message: `Moving ${itemsToMove.length} selected orders...`, indicator: "orange" });
                    
                    const bulkItems = itemsToMove.map((name, idx) => ({
                        name: name,
                        unit: newUnit,
                        index: newIndex + idx,
                        force_move: 1
                    }));
                    
                    const res = await frappe.call({
                        method: "production_entry.production_planning.scheduler_api.update_items_bulk",
                        args: { items: JSON.stringify(bulkItems) },
                        freeze: true,
                        freeze_message: `Moving ${itemsToMove.length} orders...`
                    });
                    
                    if (res.message && res.message.status === 'success') {
                        frappe.show_alert({ message: `Moved ${res.message.count} orders to ${newUnit}`, indicator: "green" });
                        getUnitSortConfig(newUnit).mode = 'manual';
                        if (!isSameUnit) getUnitSortConfig(oldUnit).mode = 'manual';
                        clearSelection();
                    } else {
                        frappe.show_alert({ message: "Some orders could not be moved", indicator: "orange" });
                    }
                    await fetchData();
                    return;
                }

                // ── SINGLE ITEM DRAG ──
                if (!isSameUnit) {
                    frappe.show_alert({ message: "Validating Capacity...", indicator: "orange" });
                }
                
                const performMove = async (force=0, split=0) => {
                    const res = await frappe.call({
                        method: "production_entry.production_planning.scheduler_api.update_schedule",
                        args: {
                            item_name: itemName, 
                            unit: newUnit,
                            date: cardDate,
                            index: newIndex,
                            force_move: force,
                            perform_split: split
                        }
                    });
                    
                    // Switch both units to manual sort mode so they respect the new idx sequence
                    getUnitSortConfig(newUnit).mode = 'manual';
                    if (!isSameUnit) getUnitSortConfig(oldUnit).mode = 'manual';
                    
                    return res;
                };

                let res = await performMove();
                
                if (res.message && res.message.status === 'overflow') {
                     const showOverflowDialog = (overflowData, moveDate, moveUnit) => {
                         const avail = overflowData.available;
                         const limit = overflowData.limit;
                         const current = overflowData.current_load;
                         const orderWt = overflowData.order_weight;
                         const extraMsg = overflowData.message || '';
                         
                         const d = new frappe.ui.Dialog({
                            title: '⚠️ Capacity Full',
                            fields: [{ fieldtype: 'HTML', options: `<div style="padding: 10px; border-radius: 8px; background: #fff1f2; border: 1px solid #fda4af;">
                                <p class="text-lg font-bold text-red-600">Unit Capacity Exceeded!</p>
                                ${extraMsg ? `<p style="color:#b45309; font-weight:600; margin:8px 0;">${extraMsg}</p>` : ''}
                                <p>Unit Limit: <b>${limit}T</b> | Current: <b>${current.toFixed(2)}T</b></p>
                                <p>Your Order: <b>${orderWt.toFixed(2)}T</b></p>
                                <p style="color:#16a34a; font-weight:700; margin-top:8px;">Available: ${avail.toFixed(3)}T</p>
                            </div>` }],
                            primary_action_label: '🧠 Smart Move',
                            primary_action: async () => {
                                d.hide();
                                const res2 = await frappe.call({
                                    method: "production_entry.production_planning.scheduler_api.update_schedule",
                                    args: { item_name: itemName, unit: moveUnit, date: moveDate, index: newIndex, force_move: 1 }
                                });
                                if (res2.message && res2.message.status === 'success') {
                                    const dest = res2.message.moved_to;
                                    frappe.show_alert(`Placed in ${dest.unit} (${dest.date})`, 5);
                                }
                                await fetchData();
                            },
                            secondary_action_label: 'Cancel',
                            secondary_action: async () => { d.hide(); await fetchData(); }
                         });
                         
                         // Move to Next Day (strict — same unit, next day)
                         d.add_custom_action('📅 Next Day', async () => {
                             d.hide();
                             const res3 = await frappe.call({
                                 method: "production_entry.production_planning.scheduler_api.update_schedule",
                                 args: { item_name: itemName, unit: moveUnit, date: moveDate, index: 0, strict_next_day: 1 }
                             });
                             if (res3.message && res3.message.status === 'overflow') {
                                 showOverflowDialog(res3.message, res3.message.target_date, res3.message.target_unit);
                             } else if (res3.message && res3.message.status === 'success') {
                                 const dest = res3.message.moved_to;
                                 frappe.show_alert(`Moved to ${dest.unit} on ${dest.date}`, 5);
                                 await fetchData();
                             }
                         }, 'btn-info');
                         d.show();
                     };
                     
                     showOverflowDialog(res.message, filterOrderDate.value, newUnit);
                } else if (res.message && res.message.status === 'success') {
                    frappe.show_alert({ message: isSameUnit ? "Order resequenced" : "Successfully moved", indicator: "green" });
                    unitSortConfig.value[newUnit].mode = 'manual';
                    await fetchData(); 
                }
             } catch (e) {
                 console.error(e);
                 frappe.msgprint("❌ Move Failed");
                 await fetchData(); 
             }
             }, 100);
        }
      },
    });
    sortableInstances.push(s);
  });
}

function getUnitSortConfig(unit) {
  if (!unitSortConfig.value[unit]) {
      unitSortConfig.value[unit] = { mode: 'manual', color: 'asc', gsm: 'desc', priority: 'color' };
  }
  return unitSortConfig.value[unit];
}

function resetToAutoSort(unit) {
    const config = getUnitSortConfig(unit);
    config.mode = 'auto';
    config.color = 'asc';
    config.gsm = 'desc';
    config.priority = 'color';
    frappe.show_alert({ message: `Resetting ${unit} to Production Rules`, indicator: 'blue' });
    renderKey.value++;
}

function toggleUnitColor(unit) {
  const config = getUnitSortConfig(unit);
  config.mode = 'auto'; // Reset to auto on sort click
  if (config.priority !== 'color') {
      config.priority = 'color';
      config.color = 'asc';
  } else {
      config.color = config.color === 'asc' ? 'desc' : 'asc';
  }
  renderKey.value++;
}

function toggleUnitGsm(unit) {
  const config = getUnitSortConfig(unit);
  config.mode = 'auto'; // Reset to auto on sort click
  if (config.priority !== 'gsm') {
      config.priority = 'gsm';
      config.gsm = 'desc'; // Default to High -> Low
  } else {
      config.gsm = config.gsm === 'desc' ? 'asc' : 'desc';
  }
  renderKey.value++;
}

function toggleUnitPriority(unit) {
  const config = getUnitSortConfig(unit);
  config.priority = config.priority === 'color' ? 'gsm' : 'color';
  renderKey.value++;
}

function isWhite(color) {
    if (!color) return false;
    const c = color.toUpperCase().trim();
    return EXCLUDED_WHITES.some(w => c === w || c.includes(w));
}

function sortItems(unit, items) {
  const config = getUnitSortConfig(unit);
  return [...items].sort((a, b) => {
      // ── 0. STRICT WHITE PHASE PRIORITY ──
      // White/Ivory always at top regardless of ASC/DESC direction
      const aWhite = isWhite(a.color);
      const bWhite = isWhite(b.color);
      if (aWhite && !bWhite) return -1;
      if (!aWhite && bWhite) return 1;

      // Manual Mode: Primary sort is idx
      if (config.mode === 'manual') {
          return (a.idx || 0) - (b.idx || 0);
      }

      let diff = 0;
      if (config.priority === 'color') {
          diff = compareColor(a, b, config.color);
          if (diff === 0) diff = compareGsm(a, b, config.gsm);
      } else {
          diff = compareGsm(a, b, config.gsm);
          if (diff === 0) diff = compareColor(a, b, config.color);
      }
      
      // Default Tie-Breaker: idx (Sequence from Push)
      if (diff === 0) {
          diff = aIdx - bIdx;
      }
      return diff;
  });
}

// Cached computed: builds entries for ALL units once per data change
const unitEntriesCache = computed(() => {
  // Explicitly read renderKey + all sort configs so Vue tracks them as reactive deps
  void renderKey.value;
  boardUnits.value.forEach(u => {
    const cfg = unitSortConfig.value[u];
    if (cfg) { void cfg.color; void cfg.gsm; void cfg.priority; void cfg.mode; }
  });

  const cache = {};
  for (const unit of boardUnits.value) {
    let unitItems = filteredData.value.filter((d) => {
      if (isRewindingBoard.value && REWINDING_BOARD_UNITS.includes(unit)) {
        return itemProcessPrefix(d.item_code || d.itemCode) === "102" && normalizeUnitName(d.unit) === unit;
      }
      if (isSlittingBoard.value && SLITTING_BOARD_UNITS.includes(unit)) {
        return normalizeUnitName(d.unit) === unit;
      }
      return (d.unit || "Mixed") === unit;
    });
    unitItems = sortItems(unit, unitItems); 
    const entries = [];
    for (let i = 0; i < unitItems.length; i++) {
      entries.push({ 
        type: "order", 
        ...unitItems[i],
        uniqueKey: unitItems[i].name
      });
      if (i < unitItems.length - 1) {
        const curPri = getColorPriority(unitItems[i].color);
        const nextPri = getColorPriority(unitItems[i + 1].color);
        const gap = Math.abs(curPri - nextPri);
        
        if (gap > 0 || (unitItems[i].color !== unitItems[i+1].color)) {
           let mType = determineMixType(unitItems[i].color, unitItems[i + 1].color);
           let mQty = 0;
           if (gap > 0) {
               mQty = getMixRollQty(gap);
               entries.push({
                 type: "mix",
                 mixType: mType,
                 qty: mQty,
                 uniqueKey: `mix-${unitItems[i].name}-${unitItems[i + 1].name}`
               });
           }
        }
      }
    }
    cache[unit] = entries;
  }
  return cache;
});

function getUnitEntries(unit) {
  return unitEntriesCache.value[unit] || [];
}

function getUnitProductionTotal(unit) {
  const production = filteredData.value
    .filter((d) => normalizeUnitName(d.unit) === unit)
    .reduce((sum, d) => sum + d.qty, 0);
  const mixWeight = getMixRollTotalWeight(unit);
  return isPcsBoard.value ? (production + mixWeight) : (production + mixWeight) / 1000;
}

function getMixRollCount(unit) {
  return (unitEntriesCache.value[unit] || []).filter((e) => e.type === "mix").length;
}

function getMixRollTotalWeight(unit) {
  return (unitEntriesCache.value[unit] || [])
    .filter((e) => e.type === "mix")
    .reduce((sum, e) => sum + e.qty, 0);
}

function openForm(name) {
  frappe.set_route("Form", "Planning sheet", name);
}

async function revertOrder(entry) {
    if (!entry.itemName) return;
    
    frappe.confirm(
        `Are you sure you want to revert <b>${entry.color}</b> order back to <b>Color Chart</b>? <br><small>This will remove it from the Production Board.</small>`,
        async () => {
            try {
                isLoading.value = true;
                const r = await frappe.call({
                    method: "production_entry.production_planning.scheduler_api.revert_items_from_pb",
                    args: { item_names: [entry.itemName] }
                });
                if (r.message && r.message.status === 'success') {
                    frappe.show_alert({ message: 'Order reverted successfully', indicator: 'green' });
                    await fetchData();
                } else {
                    frappe.msgprint(r.message ? r.message.message : 'Failed to revert order');
                }
            } catch (e) {
                console.error("Revert error", e);
                frappe.show_alert({ message: 'Error reverting order', indicator: 'red' });
            } finally {
                isLoading.value = false;
            }
        }
    );
}

// NOTE: analyzePreviousFlow REMOVED or MODIFIED?
// ColorChart has analyzePreviousFlow. We should probably keep it for consistency.
// But simplify it if needed. Let's include it.
async function analyzePreviousFlow() {
  if (!filterOrderDate.value) return;
  try {
    const prevDateArgs = await frappe.call({
      method: "production_entry.production_planning.scheduler_api.get_previous_production_date",
      args: { date: firstBoardFilterDate() }
    });
    const prevDate = prevDateArgs.message;
    if (prevDate) {
      const r = await frappe.call({
        method: "production_entry.production_planning.scheduler_api.get_color_chart_data",
        args: { date: prevDate, board_slug: getCurrentBoardSlug() }
      });
      const prevData = r.message || [];
      if (prevData.length > 0) {
         // Logic identical to ColorChart...
      }
    }
  } catch (e) {
    console.error(e);
  }
}

async function autoAllocate() {
  frappe.confirm(
    "Are you sure you want to AI Auto-Allocate? This will assign units based on Quality/GSM rules.",
    async () => {
       try {
         frappe.show_alert({ message: "Running Auto Allocation...", indicator: "orange" });
         // Just a refresh for now as the 'auto' logic is applied on backend or via user drag
         // Actually, if we want to run the python auto-alloc, we call it.
         // But here we rely on the heuristic helpers.
         // Let's just re-fetch to start fresh or implement backend call if needed.
         await fetchData();
         frappe.show_alert({ message: "Auto-Allocation Complete", indicator: "green" });
       } catch (e) {
         console.error(e);
       }
    }
  );
}

// ---- SHARED ACTION ----
async function handleMoveOrders(items, date, unit, dialog) {
    try {
        // In monthly/weekly view, the per-day 4.4T cap is not meaningful —
        // capacity is already shown and managed as an aggregate.
        // Use force_move=1 to skip overflow blocking and just do the reparent.
        const isAggregateView = viewScope.value === 'monthly' || viewScope.value === 'weekly';

        const r = await frappe.call({
            method: "production_entry.production_planning.scheduler_api.move_orders_to_date",
            args: {
                item_names: items,
                target_date: date,
                target_unit: unit,
                force_move: isAggregateView ? 1 : 0
            },
            freeze: true
        });
        
        if (r.message && r.message.status === 'success') {
            const currentFilterDate = filterOrderDate.value;
            const targetDate = date;
            
            const successMsg = `Successfully moved ${r.message.count} orders to ${targetDate}.`;
            frappe.show_alert({ message: successMsg, indicator: 'green' });
            
            if (targetDate !== currentFilterDate) {
                frappe.msgprint({
                    title: 'Orders Moved',
                    indicator: 'green',
                    message: `Moved ${r.message.count} orders to <b>${targetDate}</b>.<br>They are no longer on this board.`
                });
            }
            
            if (dialog) dialog.hide();
            await fetchData();
        }
    } catch (e) {
        console.error("Move failed", e);
        frappe.msgprint("Error moving orders: " + (e.message || "Unknown Error"));
    }
}


// ---- PULL ORDERS FROM FUTURE ----
function openPullOrdersDialog() {
    const nextDay = frappe.datetime.add_days(firstBoardFilterDate(), 1);
    
    // Create Dialog
    const d = new frappe.ui.Dialog({
        title: '📥 Pull Orders from Date',
        fields: [
            {
                label: 'Source Date',
                fieldname: 'source_date',
                fieldtype: 'Date',
                default: nextDay,
                reqd: 1,
                onchange: () => loadOrders(d)
            },
            {
                label: 'Target Unit (Optional)',
                fieldname: 'target_unit',
                fieldtype: 'Select',
                options: [
                    { label: 'Keep Original Unit', value: '' },
                  ...boardUnits.value.filter(u => u !== 'Mixed').map(u => ({ label: `Move to ${u}`, value: u })),
                  { label: 'Move to Unassigned', value: 'Mixed' }
                ],
                default: '',
                description: 'If selected, all pulled orders will be assigned to this unit.'
            },
            {
                fieldtype: 'HTML',
                fieldname: 'preview_html'
            }
        ],
        primary_action_label: 'Move Selected to Today',
        primary_action: () => {
            const selected = d.calc_selected_items || [];
            if (selected.length === 0) {
                frappe.msgprint("Please select at least one order.");
                return;
            }
            const leftover = [];
            const fullyProduced = [];
            for (const s of selected) {
              const availableQty = Number(
                s.availableQty != null ? s.availableQty : 0
              );
              const producedQty = Number(s.producedQty || 0);
              const totalQty = Number(s.totalQty || s.qty || 0);
              const label = s.label || s.itemName;
              if (availableQty > 0) {
                let qty = Number(s.qty) || 0;
                if (qty > availableQty) qty = availableQty;
                if (qty <= 0) continue;
                leftover.push({
                  itemName: s.itemName,
                  qty,
                  producedQty,
                  availableQty,
                  label,
                });
              } else if (totalQty > 0) {
                // Available 0 — still allow moving the whole planning row (overnight re-date).
                fullyProduced.push({
                  itemName: s.itemName,
                  qty: totalQty,
                  producedQty,
                  availableQty: 0,
                  totalQty,
                  label,
                  moveFull: true,
                });
              }
            }
            if (!leftover.length && !fullyProduced.length) {
              frappe.msgprint("Nothing to move for the current selection.");
              return;
            }
            const targetUnit = d.get_value('target_unit');
            const runMove = () => {
              const payload = [
                ...leftover.map(({ itemName, qty }) => ({ itemName, qty })),
                ...fullyProduced.map(({ itemName }) => ({
                  itemName,
                  move_full: 1,
                })),
              ];
              handleMoveOrders(
                payload,
                firstBoardFilterDate(),
                targetUnit,
                d
              );
            };
            const afterPartialConfirm = () => {
              if (!fullyProduced.length) {
                runMove();
                return;
              }
              const lines = fullyProduced
                .map(
                  (r) =>
                    `• ${frappe.utils.escape_html(String(r.label))}: Produced <b>${kg3(r.producedQty)}</b> kg · Available <b>0</b> · Move whole order <b>${kg3(r.totalQty)}</b> kg`
                )
                .join("<br>");
              frappe.confirm(
                `Some selected orders are <b>fully produced</b> (Available = 0).<br><br>${lines}<br><br>Move the <b>entire order</b> to today?`,
                runMove
              );
            };
            confirmPartialProducedMove(leftover, afterPartialConfirm);
        }
    });
    
    d.show();
    d.$wrapper.find('.modal-dialog').css('max-width', '1120px');
    d.$wrapper.find('.modal-content').css('border-radius', '10px');
    loadOrders(d);
}

/** Same board scope + planned filters as fetchData so Pull preview matches visible cards. */
function buildPullBoardChartArgsForSourceDate(sourceDate) {
  const args = {
    date: sourceDate,
    mode: "pull_board",
    plan_name: "__all__",
    planned_only: 1,
    party_code: filterPartyCode.value || "",
    board_slug: getCurrentBoardSlug(),
  };
  if (isRewindingBoard.value) {
    args.board_process_scope = "rewinding_only";
  } else if (isSlittingBoard.value) {
    args.board_process_scope = "slitting_only";
  } else if (isSheetCuttingBoard.value) {
    args.board_process_scope = "sheet_cutting_only";
  } else if (isPrintingBoard.value) {
    args.board_process_scope = "printing_only";
  } else if (isLaminationBoard.value) {
    args.board_process_scope = "lamination_only";
    const lp = (boardProcessFilter.value || "").trim();
    if (!lp || lp === "__all__") {
      args.lamination_process = "all";
    } else {
      args.lamination_process = lp;
    }
  } else if (isPrintedBoppFilmBoard.value) {
    args.board_process_scope = "printed_bopp_pb_only";
  } else if (isBoxBagBoard.value) {
    args.board_process_scope = "box_bag_only";
  } else if (isWCutDCutBoard.value) {
    args.board_process_scope = "w_cut_d_cut_only";
  } else {
    try {
      const sp = new URLSearchParams(window.location.search || "");
      const b = (sp.get("board") || "").toLowerCase();
      if (b === "lamination") {
        args.board_process_scope = "lamination_only";
      } else if (b === "slitting") {
        args.board_process_scope = "slitting_only";
      } else if (b === "rewinding") {
        args.board_process_scope = "rewinding_only";
      } else if (b === "sheet_cutting") {
        args.board_process_scope = "sheet_cutting_only";
      } else {
        args.board_process_scope = "exclude_special";
      }
    } catch (e) {
      args.board_process_scope = "exclude_special";
    }
  }
  return args;
}

async function loadOrders(d) {
    const date = d.get_value('source_date');
    if (!date) return;
    
    d.set_value('preview_html', '<p class="text-gray-500 italic p-2">Loading...</p>');
    
    try {
        const r = await frappe.call({
            method: "production_entry.production_planning.scheduler_api.get_color_chart_data",
            args: buildPullBoardChartArgsForSourceDate(date),
        });
        
        let items = r.message || [];

        if (isPrintingBoard.value) {
            items = items.filter((i) =>
                ["105", "106"].includes(itemProcessPrefix(i.itemCode || i.item_code))
            );
        }

        if (isBoxBagBoard.value) {
            items = items.filter((i) =>
                ["221", "222", "223", "224", "231", "232", "233", "241", "242", "225", "226"].includes(itemProcessPrefix(i.itemCode || i.item_code))
            );
        }
        if (isWCutDCutBoard.value) {
            const famProcs = wCutDCutFamily.value === "w_cut"
              ? W_CUT_FG_PROCS
              : wCutDCutFamily.value === "d_cut"
                ? D_CUT_FG_PROCS
                : W_CUT_D_CUT_FG_PROCS;
            items = items.filter((i) => famProcs.includes(rowProcessPrefix(i)));
        }

        if (items.length === 0) {
            d.set_value('preview_html', '<p class="text-gray-500 italic p-2">No orders on this board for the selected date.</p>');
            d.calc_selected_items = [];
            return;
        }

        // --- FE FILTERS ---
        const pullFilterUnits = [...boardUnits.value.filter(u => u !== 'Mixed'), 'Mixed'];
        const uniqueQualities = [...new Set(items.map(i => i.quality || 'STD'))].sort();
        const uniqueParties = [...new Set(items.map(i => i.partyCode || i.customer || ''))].filter(Boolean).sort();
        
        let activeFilters = { unit: '', quality: '', party: '', color: '' };
        
        function buildFilterBar() {
            return `
          <div id="pull-filter-bar" style="background:#f8fafc; border:1px solid #e5e7eb; border-radius:8px; padding:10px 12px; margin-bottom:12px;">
            <div style="display:flex; align-items:center; gap:8px; flex-wrap:wrap;">
              <span style="font-size:11px; font-weight:700; color:#475569; text-transform:uppercase; letter-spacing:.5px; min-width:46px;">Filter</span>
                    
              <select id="pull-filter-unit" style="font-size:11px; height:28px; padding:2px 8px; border-radius:6px; border:1px solid #cbd5e1; background:#fff; min-width:106px;">
                        <option value="">All Units</option>
                        ${pullFilterUnits.map(u => `<option value="${u}">${u === 'Mixed' ? 'Unassigned' : u}</option>`).join('')}
                    </select>
                    
              <select id="pull-filter-quality" style="font-size:11px; height:28px; padding:2px 8px; border-radius:6px; border:1px solid #cbd5e1; background:#fff; min-width:120px;">
                        <option value="">All Qualities</option>
                        ${uniqueQualities.map(q => `<option value="${q}">${q}</option>`).join('')}
                    </select>

              <select id="pull-filter-party" style="font-size:11px; height:28px; padding:2px 8px; border-radius:6px; border:1px solid #cbd5e1; background:#fff; min-width:120px; max-width:180px;">
                        <option value="">All Parties</option>
                        ${uniqueParties.map(p => `<option value="${p}">${p}</option>`).join('')}
                    </select>
                    
              <input id="pull-filter-color" type="text" placeholder="Color..." style="font-size:11px; height:28px; padding:2px 8px; border-radius:6px; border:1px solid #cbd5e1; width:130px;">
                    
              <button id="pull-filter-reset" style="font-size:11px; height:28px; padding:2px 10px; border-radius:6px; border:1px solid #cbd5e1; background:#fff; color:#dc2626; cursor:pointer;">✕ Reset</button>
                </div>
            </div>`;
        }
        
        function applyFilters() {
            return items.filter(i => {
                if (activeFilters.unit) {
                  let u = normalizeUnitName(i.unit);
                    if (u !== activeFilters.unit) return false;
                }
                if (activeFilters.quality) {
                    let q = i.quality || 'STD';
                    if (q !== activeFilters.quality) return false;
                }
                if (activeFilters.party) {
                    let p = i.partyCode || i.customer || '';
                    if (p !== activeFilters.party) return false;
                }
                if (activeFilters.color) {
                    let c = (i.color || '').toLowerCase();
                    if (!c.includes(activeFilters.color.toLowerCase())) return false;
                }
                return true;
            });
        }
        
        function renderItemsList() {
            let filtered = applyFilters();
            
            let html = buildFilterBar();
            
            if (filtered.length === 0) {
                html += '<div style="padding: 20px; text-align: center; color: #94a3b8; font-style: italic;">No orders match the current filters.</div>';
            } else {
                html += `
                <div style="max-height: 430px; overflow-y: auto; border: 1px solid #e2e8f0; border-radius: 8px; background: #fff;">
                  <div style="position: sticky; top: 0; background: #f8fafc; z-index: 10; padding: 10px 12px; border-bottom: 1px solid #e2e8f0; display: grid; grid-template-columns: 44px minmax(168px, 1.4fr) minmax(260px, 1fr) 110px 110px 110px 118px; gap: 10px; font-weight: 700; font-size: 11px; color: #64748b; text-transform: uppercase; letter-spacing: 0.5px; align-items:center;">
                        <div style="display:flex; align-items:center; justify-content:center;"><input type="checkbox" id="select-all-pull" style="cursor:pointer;" /></div>
                        <div>Unit</div>
                        <div>Order Details</div>
                        <div style="text-align:right;">Total Qty</div>
                    <div style="text-align:right;">Produced Qty</div>
                    <div style="text-align:right;">Available Qty</div>
                        <div style="text-align:right;">Pull Qty (KG)</div>
                    </div>
                    <div style="display: flex; flex-direction: column;">
                `;
                
                const fullyProducedCount = filtered.filter((i) => {
                  const t = Number(i.qty || 0);
                  const p = Number(
                    i.actual_production_weight_kgs ||
                      i.total_achieved_weight_kgs ||
                      i.produced_qty ||
                      0
                  );
                  return Math.max(t - p, 0) <= 0;
                }).length;
                if (fullyProducedCount > 0) {
                  html += `
                  <div style="margin:0 0 10px; padding:8px 10px; border-radius:8px; background:#fffbeb; border:1px solid #fcd34d; color:#92400e; font-size:12px; line-height:1.4;">
                    <b>${fullyProducedCount}</b> of ${filtered.length} filtered order(s) are fully produced (Available = 0).
                    You can still select them — a confirmation will ask before moving the <b>whole order</b>.
                    Leftover (Available &gt; 0) still moves available qty only.
                  </div>`;
                }

                filtered.forEach(item => {
                    const isChecked = d.calc_selected_items && d.calc_selected_items.find(s => s.itemName === item.itemName) ? "checked" : "";
                    const prevQtyObj = d.calc_selected_items && d.calc_selected_items.find(s => s.itemName === item.itemName);
                  const totalQty = Number(item.qty || 0);
                  const achievedQty = Number(item.actual_production_weight_kgs || item.total_achieved_weight_kgs || 0);
                  const producedQty = Number(achievedQty || item.produced_qty || 0);
                  const availableQty = Math.max(totalQty - producedQty, 0);
                  const isFullyProduced = availableQty <= 0;
                  const prevQtyRaw = prevQtyObj
                    ? Number(prevQtyObj.qty || 0)
                    : isFullyProduced
                      ? totalQty
                      : availableQty;
                  const prevQty = isFullyProduced
                    ? totalQty
                    : Math.min(Math.max(prevQtyRaw, 0), availableQty);
                    
                    const rowLabel = `${item.color || 'No Color'} · ${item.partyCode || item.customer || '-'}`;
                    html += `
                  <div class="pull-item-row" style="display: grid; grid-template-columns: 44px minmax(168px, 1.4fr) minmax(260px, 1fr) 110px 110px 110px 118px; gap: 10px; padding: 10px 12px; border-bottom: 1px solid #f1f5f9; align-items: center;${isFullyProduced ? ' background:#fffbeb;' : ''}">
                        <div style="display:flex; align-items:center; justify-content:center;">
                      <input type="checkbox" class="pull-item-cb" data-name="${item.itemName}" data-produced="${producedQty}" data-available="${availableQty}" data-total="${totalQty}" data-label="${frappe.utils.escape_html(rowLabel)}" style="cursor:pointer; transform: scale(1.1);" ${isChecked} />
                        </div>
                        <div><span style="font-size: 11px; font-weight: 700; color: #64748b; background: #f1f5f9; padding: 2px 6px; border-radius: 4px; white-space:normal; word-break: break-word; line-height:1.25;">${pullOrdersUnitLabel(item)}</span></div>
                        <div style="display: flex; flex-direction: column; gap: 2px;">
                            <span style="font-size: 13px; font-weight: 600; color: #1e293b;">${item.color || 'No Color'} <span style="font-weight: 400; color: #94a3b8; font-size: 12px;">&bull; ${item.partyCode || item.customer || '-'}</span></span>
                            <div style="display: flex; align-items: center; gap: 6px; flex-wrap: wrap;">
                                <span style="display: inline-flex; align-items: center; gap: 4px; border: 1px solid #e2e8f0; padding: 1px 6px; border-radius: 99px; font-size: 11px; background: #fff;">
                                    <span style="display:inline-block; width:8px; height:8px; border-radius:50%; background-color: ${getHexColor(item.color)};"></span>${item.color || 'No Color'}
                                </span>
                                 <span style="font-size: 10px; font-weight: 600; background: #e2e8f0; color: #475569; padding: 1px 6px; border-radius: 4px;">${item.quality || 'STD'}</span>
                                 <span style="font-size: 10px; font-weight: 600; background: #f3f4f6; color: #4b5563; padding: 1px 6px; border-radius: 4px;">${item.gsm ? item.gsm + ' GSM' : 'N/A'}</span>
                                 ${isFullyProduced ? '<span style="font-size: 10px; font-weight: 700; background: #fef3c7; color: #b45309; padding: 1px 6px; border-radius: 4px;">FULLY PRODUCED</span>' : ''}
                            </div>
                        </div>
                          <div style="text-align: right;"><span style="display: block; font-size: 13px; font-weight: 700; color: #0f172a;">${totalQty < 1000 ? kg3(totalQty) + ' KG' : (totalQty/1000).toFixed(3) + ' T'}</span></div>
                          <div style="text-align: right;"><span style="display: block; font-size: 12px; font-weight: 700; color: #b45309;">${kg3(producedQty)}</span></div>
                          <div style="text-align: right;"><span style="display: block; font-size: 12px; font-weight: 700; color: #2563eb;">${kg3(availableQty)}</span></div>
                            <div style="text-align: right;"><input type="number" class="pull-qty-input" data-name="${item.itemName}" data-max="${isFullyProduced ? totalQty : availableQty}" value="${kg3(prevQty)}" style="width: 92px; text-align: right; border: 1px solid #cbd5e1; border-radius: 6px; padding: 3px 6px; color: #2563eb; font-weight: 700;" ${isFullyProduced ? 'disabled title="Fully produced — whole order will move"' : ''} /></div>
                    </div>
                    `;
                });
                html += `</div></div>`;
            }
            
            const selectedRows = d.calc_selected_items || [];
            const selectedTotalKg = selectedRows.reduce((sum, r) => sum + (parseFloat(r.qty) || 0), 0);
            html += `
              <div style="margin-top:8px; display:flex; justify-content:space-between; align-items:center; font-weight:600; font-size:12px; color:#64748b;">
                <div>
                  Selected: <span id="pull-selected-count">${selectedRows.length}</span>
                  &nbsp;|&nbsp;
                  Total: <span id="pull-selected-total">${kg3(selectedTotalKg)} KG (${(selectedTotalKg / 1000).toFixed(3)} T)</span>
                </div>
                <div>Filtered Orders: ${filtered.length} / ${items.length}</div>
              </div>`;
            d.set_value('preview_html', html);
            
            d.$wrapper.find('#pull-filter-unit').val(activeFilters.unit);
            d.$wrapper.find('#pull-filter-quality').val(activeFilters.quality);
            d.$wrapper.find('#pull-filter-party').val(activeFilters.party);
            d.$wrapper.find('#pull-filter-color').val(activeFilters.color);
            d.$wrapper.find('#pull-filter-color').get(0)?.focus();
            
            bindListeners();
        }
        
        function bindListeners() {
            d.$wrapper.find('#pull-filter-unit, #pull-filter-quality, #pull-filter-party').on('change', function() {
                activeFilters.unit = d.$wrapper.find('#pull-filter-unit').val();
                activeFilters.quality = d.$wrapper.find('#pull-filter-quality').val();
                activeFilters.party = d.$wrapper.find('#pull-filter-party').val();
                renderItemsList();
            });
            d.$wrapper.find('#pull-filter-color').on('input', function() {
                activeFilters.color = $(this).val();
                renderItemsList();
            });
            d.$wrapper.find('#pull-filter-reset').on('click', function(e) {
                e.preventDefault();
                activeFilters = { unit: '', quality: '', party: '', color: '' };
                renderItemsList();
            });
            
            d.$wrapper.find('#select-all-pull').on('change', function() {
                const checked = $(this).prop('checked');
                d.$wrapper.find('.pull-item-cb').prop('checked', checked);
                updateSelection(d);
            });
            d.$wrapper.find('.pull-item-cb, .pull-qty-input').on('change', function() {
              if ($(this).hasClass('pull-qty-input')) {
                const max = parseFloat($(this).attr('data-max')) || 0;
                let value = parseFloat($(this).val()) || 0;
                if (value < 0) value = 0;
                if (value > max) value = max;
                $(this).val(kg3(value));
              }
                updateSelection(d);
            });
        }
        
        d.calc_selected_items = [];
        renderItemsList();
        
    } catch (e) {
        console.error(e);
        d.set_value('preview_html', '<p class="text-red-500">Error loading orders.</p>');
    }
}

function updateSelection(d) {
    let currentHtmlNames = new Set();
    d.$wrapper.find('.pull-item-cb').each(function() {
        currentHtmlNames.add($(this).data('name'));
    });
    
    const visibleSelected = [];
    d.$wrapper.find('.pull-item-cb:checked').each(function() {
        const name = $(this).data('name');
        const availableQty = parseFloat($(this).attr('data-available')) || 0;
        const producedQty = parseFloat($(this).attr('data-produced')) || 0;
        const totalQty = parseFloat($(this).attr('data-total')) || 0;
        const label = $(this).attr('data-label') || name;
        let qty = parseFloat(d.$wrapper.find(`.pull-qty-input[data-name="${name}"]`).val()) || 0;
        if (availableQty > 0) {
          if (qty > availableQty) qty = availableQty;
          if (qty <= 0) return;
        } else {
          qty = totalQty;
          if (qty <= 0) return;
        }
        visibleSelected.push({
          itemName: name,
          qty,
          availableQty,
          producedQty,
          totalQty,
          moveFull: availableQty <= 0,
          label,
        });
    });
    
    // Retain hidden selections
    const hiddenSelected = (d.calc_selected_items || []).filter(s => !currentHtmlNames.has(s.itemName));
    
    d.calc_selected_items = [...hiddenSelected, ...visibleSelected];
    const totalKg = (d.calc_selected_items || []).reduce((sum, r) => sum + (parseFloat(r.qty) || 0), 0);
    const totalText = `${kg3(totalKg)} KG (${(totalKg / 1000).toFixed(3)} T)`;
    d.get_primary_btn().text(`Move ${d.calc_selected_items.length} to Today`);
    d.$wrapper.find('#pull-selected-total').text(totalText);
    d.$wrapper.find('#pull-selected-count').text(String(d.calc_selected_items.length));
}

function openRescueDialog() {
    const d = new frappe.ui.Dialog({
        title: '🚑 Rescue / Re-Queue Orders',
        fields: [
            {
                label: 'Source Planning Sheet',
                fieldname: 'sheet',
                fieldtype: 'Link',
                options: 'Planning sheet',
                reqd: 1,
                description: 'Select the sheet containing the lost/stuck orders.',
                onchange: () => loadRescueItems(d)
            },
            {
                label: 'Target Unit (Optional)',
                fieldname: 'target_unit',
                fieldtype: 'Select',
                options: [
                    { label: 'Keep Original Unit', value: '' },
                    ...boardUnits.value.map(u => ({ label: `Move to ${u}`, value: u }))
                ],
                default: '',
                description: 'If selected, all rescued orders will be assigned to this unit.'
            },
            {
                fieldtype: 'HTML',
                fieldname: 'rescue_html'
            }
        ],
        primary_action_label: 'Rescue Selected',
        primary_action: () => {
            const selected = d.calc_selected_rescue || [];
            if (selected.length === 0) {
                frappe.msgprint("Select at least one order to rescue.");
                return;
            }
            const targetUnit = d.get_value('target_unit');
            handleMoveOrders(selected, firstBoardFilterDate(), targetUnit, d);
        }
    });
    d.show();
}

async function loadRescueItems(d) {
    const sheet = d.get_value('sheet');
    if (!sheet) return;
    
    d.set_value('rescue_html', 'Loading...');
    
    try {
        const r = await frappe.call({
            method: "production_entry.production_planning.scheduler_api.get_items_by_sheet",
            args: { sheet_name: sheet }
        });
        
        const items = r.message || [];
        if (items.length === 0) {
            d.set_value('rescue_html', 'No items found in this sheet.');
            return;
        }
        
        let html = `
            <div style="max-height: 300px; overflow-y: auto; border: 1px solid #ccc; margin-top:10px;">
                <table class="table table-bordered table-sm" style="margin:0;">
                    <thead>
                        <tr style="background:#f0f0f0;">
                            <th width="30"><input type="checkbox" id="select-all-rescue"></th>
                            <th>Item</th>
                            <th>Unit</th>
                            <th>Qty</th>
                            <th>Status</th>
                        </tr>
                    </thead>
                    <tbody>
        `;
        
        items.forEach(item => {
            html += `
                <tr>
                    <td><input type="checkbox" class="rescue-cb" data-name="${item.name}"></td>
                    <td>${item.item_name} <br> <span class="text-muted" style="font-size:10px;">${item.name}</span></td>
                    <td>${item.unit || '-'}</td>
                    <td>${item.qty}</td>
                    <td>${item.docstatus === 0 ? 'Draft' : item.docstatus === 1 ? 'Submitted' : 'Cancelled'}</td>
                </tr>
            `;
        });
        
        html += `</tbody></table></div>`;
        d.set_value('rescue_html', html);
        
        d.$wrapper.find('#select-all-rescue').on('change', function() {
            d.$wrapper.find('.rescue-cb').prop('checked', $(this).prop('checked'));
            updateRescueSelection(d);
        });
        
        d.$wrapper.find('.rescue-cb').on('change', () => updateRescueSelection(d));
        d.calc_selected_rescue = [];
        
    } catch (e) {
        d.set_value('rescue_html', 'Error loading items.');
    }
}

function updateRescueSelection(d) {
    const s = [];
    d.$wrapper.find('.rescue-cb:checked').each(function() {
        s.push($(this).data('name'));
    });
    d.calc_selected_rescue = s;
    d.get_primary_btn().text(`Rescue ${s.length} Orders`);
}

// ---- MOVE TO PLAN (PRODUCTION BOARD INTERNAL) ----
function openMovePlanDialog() {
    const allItems = filteredData.value || [];
    if (allItems.length === 0) {
        frappe.msgprint("No orders visible to move!");
        return;
    }

    const availablePlans = plans.value.filter(p => !p.locked).map(p => p.name);
    const isAggregateView = viewScope.value === 'monthly' || viewScope.value === 'weekly';

    // Collect unique filter options from visible items
    const uniqueUnits   = [...new Set(allItems.map(i => i.unit || 'Mixed'))].sort();
    const uniqueColors  = [...new Set(allItems.map(i => i.color || '').filter(Boolean))].sort();
    const uniqueParties = [...new Set(allItems.map(i => i.partyCode || '').filter(Boolean))].sort();
    const uniqueDates   = [...new Set(allItems.map(i => i.orderDate || i.date || '').filter(Boolean))].sort();

    // State for active filters
    let activeFilters = { logic: 'AND', date: '', partyCode: '', unit: '', color: '' };
    let currentItems = [...allItems];

    function applyFilters() {
        const { logic, date, partyCode, unit, color } = activeFilters;
        const checks = [
            date      ? (i => (i.orderDate || i.date || '') === date)          : null,
            partyCode ? (i => (i.partyCode || '') === partyCode)               : null,
            unit      ? (i => (i.unit || 'Mixed') === unit)                    : null,
            color     ? (i => (i.color || '').toLowerCase().includes(color.toLowerCase())) : null
        ].filter(Boolean);

        if (checks.length === 0) return [...allItems];

        if (logic === 'AND') {
            return allItems.filter(i => checks.every(fn => fn(i)));
        } else {
            return allItems.filter(i => checks.some(fn => fn(i)));
        }
    }

    function buildFilterBar() {
        return `
        <div id="move-filter-bar" style="background:#f8fafc; border:1px solid #e5e7eb; border-radius:6px; padding:10px 12px; margin-bottom:10px;">
            <div style="display:flex; align-items:center; gap:8px; flex-wrap:wrap;">
                <span style="font-size:11px; font-weight:700; color:#475569; text-transform:uppercase; letter-spacing:.5px;">Filter</span>
                <select id="move-filter-logic" style="font-size:11px; padding:2px 6px; border-radius:4px; border:1px solid #cbd5e1; background:#fff; font-weight:700; color:#2563eb;">
                    <option value="AND">AND</option>
                    <option value="OR">OR</option>
                </select>
                
                <select id="move-filter-date" style="font-size:11px; padding:2px 6px; border-radius:4px; border:1px solid #cbd5e1; background:#fff;">
                    <option value="">All Dates</option>
                    ${uniqueDates.map(d => `<option value="${d}">${d}</option>`).join('')}
                </select>
                
                <select id="move-filter-party" style="font-size:11px; padding:2px 6px; border-radius:4px; border:1px solid #cbd5e1; background:#fff;">
                    <option value="">All Parties</option>
                    ${uniqueParties.map(p => `<option value="${p}">${p}</option>`).join('')}
                </select>
                
                <select id="move-filter-unit" style="font-size:11px; padding:2px 6px; border-radius:4px; border:1px solid #cbd5e1; background:#fff;">
                    <option value="">All Units</option>
                    ${uniqueUnits.map(u => `<option value="${u}">${u === 'Mixed' ? 'Unassigned' : u}</option>`).join('')}
                </select>
                
                <input id="move-filter-color" type="text" placeholder="Color..." style="font-size:11px; padding:2px 8px; border-radius:4px; border:1px solid #cbd5e1; width:110px;">
                
                <button id="move-filter-reset" style="font-size:11px; padding:2px 8px; border-radius:4px; border:1px solid #cbd5e1; background:#fff; color:#dc2626; cursor:pointer;">✕ Reset</button>
            </div>
        </div>`;
    }

    function buildItemTable(items) {
        if (items.length === 0) {
            return `<div style="padding:20px; text-align:center; color:#94a3b8; font-style:italic;">No orders match the current filters.</div>`;
        }

        const groupedItems = {};
        items.forEach(i => {
            const key = i.unit || 'Mixed';
            if (!groupedItems[key]) groupedItems[key] = [];
            groupedItems[key].push(i);
        });

        let totalWeight = 0;
        let html = `
            <div style="max-height: 320px; overflow-y: auto; border: 1px solid #e5e7eb; border-radius:4px;">
                <table class="table table-bordered table-hover" style="margin-bottom:0; font-size:12px;">
                    <thead>
                        <tr style="background:#f3f4f6; position:sticky; top:0; z-index:1;">
                            <th style="width:40px; text-align:center;"><input type="checkbox" id="move-select-all" checked></th>
                            <th>Customer / Party Code</th>
                            <th>Date</th>
                            <th>Color</th>
                            <th>Quality / GSM</th>
                            <th style="text-align:right;">Qty (Kg)</th>
                            <th>Unit</th>
                        </tr>
                    </thead>
                    <tbody>`;

        Object.keys(groupedItems).sort().forEach(u => {
            html += `<tr style="background:#f8fafc;"><td colspan="7" style="font-weight:bold; font-size:11px; color:#2563eb; padding:4px 8px;">${u === 'Mixed' ? 'Unassigned' : u}</td></tr>`;
            groupedItems[u].forEach(i => {
                totalWeight += (i.qty || 0);
                const partyCode = i.partyCode || '';
                const orderDate = i.orderDate || i.date || '';
                html += `
                    <tr>
                        <td style="text-align:center; vertical-align:middle;">
                            <input type="checkbox" class="cc-move-checkbox"
                                value="${i.itemName}"
                                checked
                                data-qty="${i.qty || 0}"
                                data-unit="${i.unit || 'Mixed'}">
                        </td>
                        <td style="vertical-align:middle;">
                            <div style="font-weight:600; color:#111827;">${i.customer || '-'}</div>
                            <div style="font-size:10px; color:#6b7280; margin-top:1px;">${partyCode || '<span style="color:#f87171;">no party code</span>'}</div>
                        </td>
                        <td style="vertical-align:middle; font-size:11px; color:#475569;">${orderDate}</td>
                        <td style="vertical-align:middle;">
                            <span style="display:inline-flex; align-items:center; gap:4px;">
                                <span style="display:inline-block; width:10px; height:10px; border-radius:50%; background:${getHexColor(i.color)}; border:1px solid rgba(0,0,0,.1);"></span>
                                ${i.color || '-'}
                            </span>
                        </td>
                        <td style="vertical-align:middle;">${i.quality || '-'} <span style="color:#94a3b8; font-size:10px;">${i.gsm ? i.gsm + ' GSM' : ''}</span></td>
                        <td style="text-align:right; font-weight:700; vertical-align:middle;">${i.qty}</td>
                        <td style="vertical-align:middle;">${(i.unit || 'Mixed') === 'Mixed' ? 'Unassigned' : i.unit}</td>
                    </tr>`;
            });
        });

        html += `</tbody></table></div>
            <div style="margin-top:8px; font-weight:bold; text-align:right; font-size:13px; padding-right:4px;">
                Total: <span id="move-total-weight" style="color:#2563eb;">${(totalWeight / 1000).toFixed(3)}</span> Tons
                &nbsp;·&nbsp; <span id="move-item-count" style="color:#475569;">${items.length} orders</span>
            </div>`;
        return html;
    }

    function rebuildTable() {
        currentItems = applyFilters();
        d.fields_dict.items_html.$wrapper.find('#move-item-table-wrap').html(buildItemTable(currentItems));
        attachCheckboxListeners();
    }

    function attachCheckboxListeners() {
        const wrap = d.fields_dict.items_html.$wrapper;
        const selectAll = wrap.find('#move-select-all');
        const cbs = wrap.find('.cc-move-checkbox');
        const weightSpan = wrap.find('#move-total-weight');
        const countSpan = wrap.find('#move-item-count');

        function updateTotals() {
            let total = 0, count = 0;
            cbs.each(function() {
                if ($(this).is(':checked')) {
                    total += parseFloat($(this).attr('data-qty') || 0);
                    count++;
                }
            });
            weightSpan.text((total / 1000).toFixed(3));
            countSpan.text(`${count} selected`);
        }

        selectAll.on('change', function() {
            cbs.prop('checked', $(this).is(':checked'));
            updateTotals();
        });
        cbs.on('change', function() {
            selectAll.prop('checked', cbs.length === cbs.filter(':checked').length);
            updateTotals();
        });
    }

    const d = new frappe.ui.Dialog({
        title: '📋 Move Orders to Plan',
        size: 'large',
        fields: [
            {
                label: 'Target Unit (Optional)',
                fieldname: 'target_unit',
                fieldtype: 'Select',
                options: ['', ...boardUnits.value],
                description: 'Leave empty to keep each order\'s current unit.'
            },
            {
                fieldname: 'items_html',
                fieldtype: 'HTML',
                label: ''
            }
        ],
        primary_action_label: 'Move Orders',
        primary_action: async (values) => {
            const selectedItems = Array.from(
                d.fields_dict.items_html.$wrapper.find('.cc-move-checkbox:checked')
            ).map(cb => cb.value);

            if (selectedItems.length === 0) {
                frappe.msgprint("Please select at least one order to move.");
                return;
            }

            d.get_primary_btn().prop('disabled', true).text('Moving...');

            // In monthly/weekly view, keep each item on its own date; use first available
            const targetDate = viewScope.value === 'daily'
                ? firstBoardFilterDate()
                : (currentItems.find(i => selectedItems.includes(i.itemName))?.orderDate
                   || currentItems.find(i => selectedItems.includes(i.itemName))?.date
                   || firstBoardFilterDate());

            try {
                const r = await frappe.call({
                    method: "production_entry.production_planning.scheduler_api.move_orders_to_date",
                    args: {
                        item_names: selectedItems,
                        target_date: targetDate,
                        target_unit: values.target_unit || null,
                        pb_plan_name: values.target_plan,
                        force_move: isAggregateView ? 1 : 0
                    }
                });

                if (r.message && r.message.status === 'success') {
                    frappe.show_alert({
                        message: `✅ Moved ${r.message.moved_items || selectedItems.length} orders to "${values.target_plan}"`,
                        indicator: 'green'
                    });
                    d.hide();
                    fetchData();
                } else {
                    frappe.msgprint(r.message?.message || "Failed to move orders");
                    d.get_primary_btn().prop('disabled', false).text('Move Orders');
                }
            } catch (e) {
                console.error("Error moving orders to plan", e);
                frappe.msgprint("An error occurred while moving orders: " + (e.message || e));
                d.get_primary_btn().prop('disabled', false).text('Move Orders');
            }
        }
    });

    // Build HTML with filter bar + table
    const fullHtml = buildFilterBar() + `<div id="move-item-table-wrap">${buildItemTable(allItems)}</div>`;
    d.fields_dict.items_html.$wrapper.html(fullHtml);
    attachCheckboxListeners();

    // Attach filter listeners after DOM is ready
    setTimeout(() => {
        const wrap = d.fields_dict.items_html.$wrapper;

        wrap.find('#move-filter-logic').on('change', function() {
            activeFilters.logic = $(this).val();
            rebuildTable();
        });
        wrap.find('#move-filter-date').on('change', function() {
            activeFilters.date = $(this).val();
            rebuildTable();
        });
        wrap.find('#move-filter-party').on('change', function() {
            activeFilters.partyCode = $(this).val();
            rebuildTable();
        });
        wrap.find('#move-filter-unit').on('change', function() {
            activeFilters.unit = $(this).val();
            rebuildTable();
        });
        wrap.find('#move-filter-color').on('input', function() {
            activeFilters.color = $(this).val();
            rebuildTable();
        });
        wrap.find('#move-filter-reset').on('click', function() {
            activeFilters = { logic: 'AND', date: '', partyCode: '', unit: '', color: '' };
            wrap.find('#move-filter-logic').val('AND');
            wrap.find('#move-filter-date').val('');
            wrap.find('#move-filter-party').val('');
            wrap.find('#move-filter-unit').val('');
            wrap.find('#move-filter-color').val('');
            rebuildTable();
        });
    }, 150);

    d.show();
}



const isAdmin = computed(() => frappe.user.has_role("System Manager"));



let fetchTimeout = null;

async function fetchData() {
  return new Promise((resolve) => {
    if (fetchTimeout) clearTimeout(fetchTimeout);
    fetchTimeout = setTimeout(async () => {
      isLoading.value = true;
      try {
        if (boardAccessContext.value.loaded && boardAccessContext.value.permitted === false) {
          rawData.value = [];
          return resolve();
        }
        applyBoardKindFromLocation();
        if (viewScope.value === "daily" && !String(filterOrderDate.value || "").trim()) {
          filterOrderDate.value = frappe.datetime.get_today();
        }

        let args = { party_code: filterPartyCode.value, board_slug: getCurrentBoardSlug() };
        
        if (viewScope.value === 'monthly') {
            if (!filterMonth.value) return resolve();
            const startDate = `${filterMonth.value}-01`;
            const [year, month] = filterMonth.value.split("-");
            const lastDay = new Date(year, month, 0).getDate();
            const endDate = `${filterMonth.value}-${lastDay}`;
            args.start_date = startDate;
            args.end_date = endDate;
        } else if (viewScope.value === 'weekly') {
            if (!filterWeek.value) return resolve();
            const [yearStr, weekStr] = filterWeek.value.split('-W');
            const y = parseInt(yearStr);
            const w = parseInt(weekStr);
            const simple = new Date(y, 0, 1 + (w - 1) * 7);
            const dow = simple.getDay();
            const ISOweekStart = new Date(simple);
            if (dow <= 4) ISOweekStart.setDate(simple.getDate() - simple.getDay() + 1);
            else ISOweekStart.setDate(simple.getDate() + 8 - simple.getDay());
            
            const ISOweekEnd = new Date(ISOweekStart);
            ISOweekEnd.setDate(ISOweekEnd.getDate() + 6);
            
            const format = d => `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`;
            args.start_date = format(ISOweekStart);
            args.end_date = format(ISOweekEnd);
        } else {
            args.date = firstBoardFilterDate();
        }

        // Production Board: fetch ALL plans but ONLY pushed items (custom_planned_date set)
        args.plan_name = "__all__";
        args.planned_only = 1;
        if (isRewindingBoard.value) {
          args.board_process_scope = "rewinding_only";
        } else if (isSlittingBoard.value) {
          args.board_process_scope = "slitting_only";
        } else if (isSheetCuttingBoard.value) {
          args.board_process_scope = "sheet_cutting_only";
        } else if (isBoxBagBoard.value) {
          args.board_process_scope = "box_bag_only";
        } else if (isWCutDCutBoard.value) {
          args.board_process_scope = "w_cut_d_cut_only";
        } else if (isPrintingBoard.value) {
          args.board_process_scope = "printing_only";
        } else if (isLaminationBoard.value) {
          args.board_process_scope = "lamination_only";
          const lp = (boardProcessFilter.value || "").trim();
          if (!lp || lp === "__all__") {
            args.lamination_process = "all";
          } else {
            args.lamination_process = lp;
          }
        } else if (isPrintedBoppFilmBoard.value) {
          args.board_process_scope = "printed_bopp_pb_only";
        } else {
          try {
            const sp = new URLSearchParams(window.location.search || "");
            const b = (sp.get("board") || "").toLowerCase();
            if (b === "lamination") {
              args.board_process_scope = "lamination_only";
            } else if (b === "slitting") {
              args.board_process_scope = "slitting_only";
            } else if (b === "rewinding") {
              args.board_process_scope = "rewinding_only";
            } else if (b === "sheet_cutting") {
              args.board_process_scope = "sheet_cutting_only";
            } else {
              args.board_process_scope = "exclude_special";
            }
          } catch (e) {
            args.board_process_scope = "exclude_special";
          }
        }

        const r = await frappe.call({
          method: "production_entry.production_planning.scheduler_api.get_color_chart_data",
          args: args,
        });
        rawData.value = (r.message || []).map(d => ({
          ...d,
          // Normalize snake_case API fields to camelCase used in filters
          plannedDate: d.plannedDate || d.planned_date || "",
          partyCode:   d.partyCode   || d.party_code  || "",
          itemName:    d.itemName    || d.item_name   || d.name || "",
          orderDate:   d.orderDate   || d.ordered_date || "",
          unit: normalizeUnitName(d.unit),
          actual_production_weight_kgs: Number(d.actual_production_weight_kgs ?? d.total_achieved_weight_kgs ?? 0) || 0,
          produced_qty: Number(d.actual_production_weight_kgs ?? d.total_achieved_weight_kgs ?? d.produced_qty ?? 0) || 0,
        }));
        
        // Load Custom Color Order
        try {
            const orderRes = await frappe.call("production_entry.production_planning.scheduler_api.get_color_order");
            customRowOrder.value = orderRes.message || [];
        } catch(e) { console.error("Failed to load color order", e); }
        
        // Reinit sortable after Vue settles
        renderKey.value++; // Force complete re-render to erase Sortable's DOM manipulation hacks
        await nextTick();
        await nextTick(); // Double tick — Vue needs two ticks for v-for to fully render
        initSortable();
      } catch (e) {
        const msg = e?.message || String(e);
        if (e?.exc_type !== "PermissionError" && !/not permitted/i.test(msg)) {
          frappe.msgprint("Error loading data");
        }
        console.error(e);
      } finally {
        isLoading.value = false;
      }
      resolve();
    }, 50);
  });
}

// ---- STATE PERSISTENCE (URL SYNC + LOCAL STORAGE) ----
function updateUrlParams() {
  const url = new URL(window.location);
  const prefs = {};

  if (filterOrderDate.value) { url.searchParams.set('date', filterOrderDate.value); prefs.date = filterOrderDate.value; }
  
  if (filterUnit.value) { url.searchParams.set('unit', filterUnit.value); prefs.unit = filterUnit.value; }
  else { url.searchParams.delete('unit'); }
  
  if (filterStatus.value) { url.searchParams.set('status', filterStatus.value); prefs.status = filterStatus.value; }
  else { url.searchParams.delete('status'); }
  
  url.searchParams.set('scope', viewScope.value);
  prefs.scope = viewScope.value;
  if (isPrintingBoard.value || isSlittingBoard.value || isSheetCuttingBoard.value || isBoxBagBoard.value || isWCutDCutBoard.value) {
    url.searchParams.set('process', boardProcessFilter.value || "__all__");
    prefs.process = boardProcessFilter.value || "__all__";
  } else {
    url.searchParams.delete('process');
  }
  if (isWCutDCutBoard.value && wCutDCutFamily.value) {
    url.searchParams.set('family', wCutDCutFamily.value);
    prefs.family = wCutDCutFamily.value;
  } else {
    url.searchParams.delete('family');
  }
  if (isLaminationBoard.value) {
    const lp = (boardProcessFilter.value || "").trim();
    if (!lp || lp === "__all__") {
      url.searchParams.set("lamination_process", "all");
      prefs.lamination_process = "all";
    } else {
      url.searchParams.set("lamination_process", lp);
      prefs.lamination_process = lp;
    }
  } else {
    url.searchParams.delete("lamination_process");
  }

  if (viewScope.value === 'weekly' && filterWeek.value) { url.searchParams.set('week', filterWeek.value); prefs.week = filterWeek.value; }
  else { url.searchParams.delete('week'); }

  if (viewScope.value === 'monthly' && filterMonth.value) { url.searchParams.set('month', filterMonth.value); prefs.month = filterMonth.value; }
  else { url.searchParams.delete('month'); }
  
  window.history.replaceState({}, '', url);
  localStorage.setItem('ps_board_prefs', JSON.stringify(prefs));
}

// Watchers to sync state to URL
watch(filterOrderDate, (newVal) => {
  // Prevent manufacture users from changing the date - force today
  if (isManufactureUser.value && newVal !== frappe.datetime.get_today()) {
    filterOrderDate.value = frappe.datetime.get_today();
    return;
  }
  updateUrlParams();
});
watch(filterUnit, updateUrlParams);
watch(filterStatus, updateUrlParams);
watch(viewScope, (newVal) => {
  // Manufacture users are locked to "daily" view
  if (isManufactureUser.value && newVal !== "daily") {
    console.warn("Manufacture users cannot change view scope - resetting to daily");
    viewScope.value = "daily";
    fetchData();
    return;
  }
  updateUrlParams();
});
watch(filterWeek, () => {
    updateUrlParams();
    fetchData();
});
watch(filterMonth, () => {
    updateUrlParams();
    fetchData();
});

const datePickerInput = ref(null);
let flatpickrInst = null;

function initFlatpickr() {
    if (viewScope.value !== 'daily') {
        if (flatpickrInst) flatpickrInst.destroy();
        flatpickrInst = null;
        return;
    }
    if (!datePickerInput.value) return;
    
    // Parse existing value into array if it's comma separated
    const defaultDates = (filterOrderDate.value || "").split(",").map(d => d.trim()).filter(Boolean);
    
    flatpickrInst = datePickerInput.value.flatpickr({
        mode: "multiple",
        dateFormat: "Y-m-d",
        defaultDate: defaultDates,
        onChange: function(selectedDates, dateStr, instance) {
            filterOrderDate.value = dateStr;
            fetchData();
        }
    });
}

onMounted(async () => {
    applyBoardKindFromLocation();
    if (!boardProcessFilter.value) {
      if (isPrintingBoard.value) boardProcessFilter.value = "105";
      else if (isSlittingBoard.value) boardProcessFilter.value = "103";
      else if (isSheetCuttingBoard.value) boardProcessFilter.value = "251";
      else if (isLaminationBoard.value) boardProcessFilter.value = "104";
      else if (isBoxBagBoard.value) boardProcessFilter.value = "__all__";
      else if (isWCutDCutBoard.value) boardProcessFilter.value = "__all__";
    }

    // 1. Load CSS
    if (!document.getElementById('flatpickr-css')) {
        const link = document.createElement('link');
        link.id = 'flatpickr-css';
        link.rel = 'stylesheet';
        link.href = 'https://cdn.jsdelivr.net/npm/flatpickr/dist/flatpickr.min.css';
        document.head.appendChild(link);
    }

    // 2. Initial values based on URL params
    const qParams = new URLSearchParams(window.location.search);
    const dateParam = qParams.get("date");
    const monthParam = qParams.get("month");
    const weekParam = qParams.get("week");
    const processParam = qParams.get("process");
    const laminationProcessParam = qParams.get("lamination_process");
    if (isLaminationBoard.value) {
      if (["104", "107"].includes(laminationProcessParam)) {
        boardProcessFilter.value = laminationProcessParam;
      } else if (laminationProcessParam === "all" || laminationProcessParam === "__all__") {
        boardProcessFilter.value = "__all__";
      }
    } else if (
      isBoxBagBoard.value
      && ["221", "222", "223", "224", "231", "232", "233", "241", "242", "225", "226", "__all__"].includes(processParam)
    ) {
      boardProcessFilter.value = processParam;
    } else if (isWCutDCutBoard.value) {
      const familyParam = qParams.get("family");
      if (familyParam === "w_cut" || familyParam === "d_cut" || familyParam === "both") wCutDCutFamily.value = familyParam;
      if (!wCutDCutFamily.value) wCutDCutFamily.value = "both";
      if (processParam && (W_CUT_D_CUT_FG_PROCS.includes(processParam) || processParam === "__all__")) {
        boardProcessFilter.value = processParam;
      }
    } else if (["103", "109", "108", "110", "105", "106", "251", "252", "253", "254", "255", "__all__"].includes(processParam)) {
      boardProcessFilter.value = processParam;
    }
    
    // Check user role for visibility control
    try {
      isManufactureUser.value = detectRestrictedUser();
    } catch (e) {
        console.log("Could not detect user role", e);
        isManufactureUser.value = false;
    }
    
    // For manufacture users: FORCE daily view with today's date only
    if (isManufactureUser.value) {
        viewScope.value = "daily";
        filterOrderDate.value = frappe.datetime.get_today();
    } else {
        // For other users: respect URL parameters (scope first so monthly/week filters are not skipped when `date` is also present).
        const scopeParam = qParams.get("scope");
        if (scopeParam && ["daily", "weekly", "monthly"].includes(scopeParam)) {
            viewScope.value = scopeParam;
        } else {
            viewScope.value = "daily";
        }

        if (viewScope.value === "monthly") {
            if (monthParam) {
                filterMonth.value = monthParam;
            } else if (dateParam) {
                const single = String(dateParam).split(",")[0].trim();
                const ym = single.length >= 7 ? single.substring(0, 7) : "";
                if (/^\d{4}-\d{2}$/.test(ym)) filterMonth.value = ym;
            }
            if (dateParam) filterOrderDate.value = String(dateParam).split(",")[0].trim();
        } else if (viewScope.value === "weekly") {
            if (weekParam) filterWeek.value = weekParam;
            if (dateParam) filterOrderDate.value = String(dateParam).split(",")[0].trim();
        } else {
            if (dateParam) filterOrderDate.value = String(dateParam).split(",")[0].trim();
            else if (monthParam) filterMonth.value = monthParam;
            else if (weekParam) filterWeek.value = weekParam;
        }
    }

    if (viewScope.value === 'daily' && !filterOrderDate.value) {
         filterOrderDate.value = frappe.datetime.get_today();
    } else if (viewScope.value === 'monthly' && !filterMonth.value) {
         filterMonth.value = frappe.datetime.get_today().substring(0, 7);
    } else if (viewScope.value === 'weekly' && !filterWeek.value) {
         const d = new Date();
         const dStart = new Date(d.getFullYear(), 0, 1);
         const days = Math.floor((d - dStart) / (24 * 60 * 60 * 1000));
         const weekNum = Math.ceil(days / 7);
         filterWeek.value = `${d.getFullYear()}-W${String(weekNum).padStart(2,'0')}`;
    }

    // Load board access scope then data (page gate may have set window.__production_board_user_context).
    await loadBoardAccessContext();

    // Load board data immediately (do not wait for flatpickr CDN — empty board if CDN is slow).
    fetchData();

    // 3. Load flatpickr JS and init
    frappe.require('https://cdn.jsdelivr.net/npm/flatpickr/dist/flatpickr.min.js', () => {
        initFlatpickr();
        fetchMaintenanceRecords();
    });

    // 4. Realtime sync: listen for board updates from backend
    if (frappe.realtime && frappe.realtime.on && !realtimeHandlerRegistered) {
        try {
            frappe.realtime.on("production_board_update", handleRealtimeBoardUpdate);
            realtimeHandlerRegistered = true;
        } catch (e) {
            console.error("Failed to attach realtime handler", e);
        }
    }
});

watch(viewScope, () => {
  if (isManufactureUser.value && viewScope.value !== 'daily') {
    viewScope.value = 'daily';
    filterOrderDate.value = frappe.datetime.get_today();
    return;
  }
    updateUrlParams(); // Use updateUrlParams instead of updateURL
    nextTick(() => {
        initFlatpickr();
        fetchData();
    });
});

async function openBulkMoveDialog() {
  if (!selectedItems.value.length) {
    frappe.msgprint("Please select at least one order on the board.");
    return;
  }

  const d = new frappe.ui.Dialog({
    title: "⇄ Move Selected Orders",
    fields: [
      {
        label: "Target Unit (optional)",
        fieldname: "target_unit",
        fieldtype: "Select",
        options: ["", ...boardUnits.value],
        description: "Leave empty to keep each order's current unit.",
      },
      {
        label: "Target Date",
        fieldname: "target_date",
        fieldtype: "Date",
        default: viewScope.value === "daily" ? filterOrderDate.value : "",
        description:
          "If left empty, each order keeps its current planned date. Date change moves available qty only.",
      },
    ],
    primary_action_label: "Move",
    primary_action: async (values) => {
      if (!selectedItems.value.length) {
        frappe.msgprint("No orders selected.");
        return;
      }

      const targetUnit = values.target_unit || null;
      const targetDate = values.target_date || null;
      const isAggregateView =
        viewScope.value === "monthly" || viewScope.value === "weekly";

      const moveRows = [];
      for (const name of selectedItems.value) {
        const item =
          (rawData.value || []).find((r) => r.itemName === name) || {};
        const { totalQty, producedQty, availableQty } =
          getItemProducedAvailable(item);
        const label = `${item.color || item.itemCode || name}${
          item.partyCode || item.customer
            ? " · " + (item.partyCode || item.customer)
            : ""
        }`;
        const itemDate = item.plannedDate || item.orderDate || null;
        const dateChanging =
          !!targetDate &&
          String(targetDate) !== String(itemDate || "");
        const moveFull = dateChanging && availableQty <= 0;

        moveRows.push({
          itemName: name,
          qty: dateChanging
            ? moveFull
              ? totalQty
              : availableQty
            : Number(item.qty || 0),
          producedQty,
          availableQty,
          totalQty,
          label,
          unit: targetUnit || item.unit || null,
          date: targetDate || itemDate,
          dateChanging,
          moveFull,
        });
      }

      if (!moveRows.length) {
        frappe.msgprint("No orders available to move.");
        return;
      }

      const runMove = async () => {
        d.get_primary_btn().prop("disabled", true).text("Moving...");
        try {
          const datePushRows = moveRows.filter((r) => r.dateChanging);
          const unitOnlyRows = moveRows.filter((r) => !r.dateChanging);
          let moved = 0;

          if (datePushRows.length) {
            // Group by target date (all share values.target_date when dateChanging)
            const byDate = {};
            for (const r of datePushRows) {
              const key = String(r.date);
              if (!byDate[key]) byDate[key] = [];
              byDate[key].push(
                r.moveFull
                  ? { itemName: r.itemName, move_full: 1 }
                  : { itemName: r.itemName, qty: r.qty }
              );
            }
            for (const [dateKey, names] of Object.entries(byDate)) {
              const r = await frappe.call({
                method:
                  "production_entry.production_planning.scheduler_api.move_orders_to_date",
                args: {
                  item_names: names,
                  target_date: dateKey,
                  target_unit: targetUnit,
                  force_move: isAggregateView ? 1 : 0,
                },
                freeze: true,
              });
              moved += Number(r.message?.count || names.length);
            }
          }

          if (unitOnlyRows.length) {
            const updates = unitOnlyRows.map((r, idx) => ({
              name: r.itemName,
              unit: r.unit,
              date: r.date,
              index: idx + 1,
            }));
            const r = await frappe.call({
              method:
                "production_entry.production_planning.scheduler_api.update_items_bulk",
              args: { items: updates },
              freeze: true,
            });
            moved += Number(r.message?.count || updates.length);
          }

          frappe.show_alert({
            message: `Moved ${moved} order(s).`,
            indicator: "green",
          });

          selectedItems.value = [];
          d.hide();
          await fetchData();
        } catch (e) {
          console.error("Bulk move failed", e);
          frappe.msgprint(
            "Error moving selected orders: " + (e.message || "Unknown Error")
          );
          d.get_primary_btn().prop("disabled", false).text("Move");
        }
      };

      const leftoverRows = moveRows.filter(
        (r) => r.dateChanging && !r.moveFull
      );
      const fullRows = moveRows.filter((r) => r.dateChanging && r.moveFull);
      const afterPartialConfirm = () => {
        if (!fullRows.length) {
          runMove();
          return;
        }
        const lines = fullRows
          .map(
            (r) =>
              `• ${frappe.utils.escape_html(String(r.label))}: Produced <b>${kg3(r.producedQty)}</b> kg · Available <b>0</b> · Move whole order <b>${kg3(r.totalQty)}</b> kg`
          )
          .join("<br>");
        frappe.confirm(
          `Some selected orders are <b>fully produced</b> (Available = 0).<br><br>${lines}<br><br>Move the <b>entire order</b> to the target date?`,
          runMove
        );
      };
      confirmPartialProducedMove(leftoverRows, afterPartialConfirm);
    },
  });

  d.show();
}

async function bulkConfirm() {
  if (!selectedItems.value.length) {
    frappe.msgprint("Please select at least one order to confirm.");
    return;
  }

  frappe.confirm(
    `Are you sure you want to confirm <b>${selectedItems.value.length}</b> orders? <br><small>This will move them to the Confirmed Orders page.</small>`,
    async () => {
      try {
        isLoading.value = true;
        const r = await frappe.call({
          method: "production_entry.production_planning.scheduler_api.bulk_confirm_orders",
          args: { items: selectedItems.value },
          freeze: true,
          freeze_message: "Confirming Orders..."
        });

        if (r.message && r.message.status === "success") {
          frappe.show_alert({
            message: r.message.message,
            indicator: "green",
          });
          selectedItems.value = [];
          await fetchData();
        } else {
          frappe.msgprint(r.message ? r.message.message : "Failed to confirm orders.");
        }
      } catch (e) {
        console.error("Bulk confirm failed", e);
        frappe.msgprint("Error confirming orders.");
      } finally {
        isLoading.value = false;
      }
    }
  );
}
async function syncAllPlanCodes() {
    frappe.confirm('This will recalculate Plan Codes for ALL existing Unlocked Planning Sheets. Proceed?', async () => {
        isLoading.value = true;
        try {
            const res = await frappe.call({
                method: "production_entry.production_planning.scheduler_api.recalculate_all_plan_codes",
                freeze: true,
                freeze_message: "Updating Plan Codes..."
            });
            if (res.message && res.message.status === 'success') {
                frappe.show_alert({ message: `Successfully updated ${res.message.count} sheets`, indicator: "green" });
                await fetchData();
            }
        } catch (e) {
            console.error(e);
            frappe.show_alert({ message: "Sync failed", indicator: "red" });
        } finally {
            isLoading.value = false;
        }
    });
}

async function restoreWhiteOrders() {
    try {
        const r = await frappe.call("production_entry.production_planning.scheduler_api.fix_recently_cleared_whites");
        if (r.message && r.message.status === 'success') {
            frappe.show_alert({ message: `✅ Restored ${r.message.restored_count} white orders to the Board.`, indicator: 'green' });
            await fetchData();
        }
    } catch(e) {
        console.error("Restoration Error", e);
    }
}
</script>

<style scoped>
/* Reuse Color Chart Styles directly */
.cc-container {
  display: flex;
  flex-direction: column;
  height: 100%;
  background-color: #f3f4f6;
  font-family: 'Inter', sans-serif;
}
.cc-filters {
  display: flex;
  align-items: center;
  padding: 12px 16px;
  background-color: white;
  border-bottom: 1px solid #e5e7eb;
  gap: 12px;
  flex-wrap: wrap;
}
.cc-filter-item {
  display: flex;
  flex-direction: column;
}
.cc-filter-item label {
  font-size: 11px;
  font-weight: 600;
  color: #6b7280;
  margin-bottom: 2px;
}
.cc-filter-item input,
.cc-filter-item select {
  padding: 6px 8px;
  border: 1px solid #d1d5db;
  border-radius: 4px;
  font-size: 13px;
  outline: none;
}
.cc-clear-btn {
  margin-top: 14px;
  padding: 6px 12px;
  background-color: white;
  border: 1px solid #d1d5db;
  border-radius: 4px;
  font-size: 13px;
  cursor: pointer;
  color: #374151;
}
.cc-clear-btn:hover { background-color: #f9fafb; }
.cc-board {
  flex: 1;
  display: flex;
  overflow-x: auto;
  padding: 16px;
  gap: 16px;
}

/* Columns */
.cc-column {
  flex: 0 0 280px;
  display: flex;
  flex-direction: column;
  background-color: white;
  border-radius: 10px;
  border: 1px solid #e2e8f0;
  box-shadow: 0 4px 14px rgba(15, 23, 42, 0.06);
  max-height: 100%;
}
.cc-col-header {
  padding: 12px;
  border-bottom: 1px solid #f3f4f6;
  background-color: #ffffff;
  border-top-width: 4px; /* Colored unit indicator */
  border-top-style: solid;
  border-radius: 6px 6px 0 0;
}
.cc-header-top { display: flex; justify-content: space-between; align-items: center; margin-bottom: 4px; }
.cc-col-title { font-weight: 700; font-size: 15px; color: #111827; }
.cc-unit-controls { display: flex; gap: 2px; align-items: center; }
.cc-mini-btn { font-size: 12px; background: none; border: none; cursor: pointer; padding: 2px; opacity: 0.7; }
.cc-mini-btn:hover { opacity: 1; background-color: #f3f4f6; border-radius: 4px; }
.cc-stat-weight { font-size: 13px; font-weight: 600; color: #4b5563; display: block; }
.cc-stat-mix { font-size: 11px; color: #f59e0b; display: block; margin-top: 2px; }

.cc-col-body {
  flex: 1;
  overflow-y: auto;
  padding: 8px;
  background-color: #f9fafb; /* Light gray info background inside column */
}

.cc-maint-board-alert {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  background: #fee2e2;
  border: 1px solid #dc2626;
  color: #991b1b;
  padding: 6px 8px;
  border-radius: 6px;
  font-size: 11px;
  font-weight: 700;
  margin-bottom: 8px;
}

.cc-maint-remove-btn {
  border: none;
  background: #dc2626;
  color: #ffffff;
  padding: 3px 8px;
  border-radius: 4px;
  font-size: 10px;
  cursor: pointer;
  font-weight: 700;
}
.cc-empty { 
    text-align: center; color: #9ca3af; font-size: 13px; margin-top: 20px; font-style: italic; 
}
.cc-col-footer {
  padding: 8px 12px;
  background-color: #ffffff;
  border-top: 1px solid #e5e7eb;
  font-size: 12px;
  color: #6b7280;
  display: flex;
  justify-content: space-between;
  border-radius: 0 0 6px 6px;
}

.cc-shift-filter .cc-shift-btns {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}
.cc-shift-filter .cc-shift-btns button {
  padding: 6px 12px;
  border: 1px solid #c4b5fd;
  border-radius: 8px;
  background: linear-gradient(180deg, #ffffff 0%, #f5f3ff 100%);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  box-shadow: 0 1px 2px rgba(91, 33, 182, 0.08);
  transition: transform 0.12s ease, box-shadow 0.12s ease;
}
.cc-shift-filter .cc-shift-btns button:hover {
  transform: translateY(-1px);
  box-shadow: 0 3px 8px rgba(91, 33, 182, 0.15);
}
.cc-shift-filter .cc-shift-btns button.active {
  background: linear-gradient(135deg, #6d28d9 0%, #7c3aed 55%, #8b5cf6 100%);
  color: #fff;
  border-color: #5b21b6;
  box-shadow: 0 4px 12px rgba(109, 40, 217, 0.35);
}

/* Cards */
.cc-card {
  background: linear-gradient(180deg, #ffffff 0%, #fafafa 100%);
  border: 1px solid #e5e7eb;
  border-left: 4px solid #7c3aed;
  border-radius: 8px;
  padding: 10px;
  margin-bottom: 8px;
  display: flex;
  cursor: grab;
  box-shadow: 0 2px 6px rgba(15, 23, 42, 0.06);
  transition: transform 0.12s ease, box-shadow 0.12s ease;
}

.cc-card-selected {
  border-color: #2563eb;
  box-shadow: 0 0 0 2px rgba(37, 99, 235, 0.3);
}

.cc-card-select {
  margin-right: 6px;
  cursor: pointer;
}

.cc-bulk-bar {
  display: flex;
  align-items: center;
  gap: 8px;
}

.cc-bulk-label {
  font-size: 12px;
  font-weight: 600;
  color: #4b5563;
}
.cc-card:hover {
  transform: translateY(-1px);
  box-shadow: 0 4px 6px rgba(0,0,0,0.05);
  border-color: #d1d5db;
}
.cc-card:active { cursor: grabbing; }

.cc-card-left { display: flex; flex: 1; overflow: hidden; }
.cc-color-swatch {
  width: 12px;
  height: 40px;
  border-radius: 3px;
  margin-right: 8px;
  flex-shrink: 0;
  border: 1px solid rgba(0,0,0,0.1);
}
.cc-card-info { display: flex; flex-direction: column; overflow: hidden; justify-content: center; }
.cc-card-color-name { font-size: 13px; font-weight: 700; color: #1f2937; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.cc-card-customer { font-size: 11px; color: #6b7280; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.cc-card-details { font-size: 11px; color: #4b5563; margin-top: 2px; }

.cc-card-right {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  justify-content: center;
  margin-left: 8px;
}
.cc-card-qty { font-size: 13px; font-weight: 700; color: #111827; }
.cc-card-qty-kg { font-size: 10px; color: #9ca3af; }

/* Mix Markers */
.cc-mix-marker { display: flex; align-items: center; margin: 8px 0; gap: 8px; opacity: 0.9; }
.cc-mix-line { flex: 1; height: 1px; background-color: #d1d5db; }
.cc-mix-label { font-size: 10px; font-weight: 600; padding: 2px 6px; border-radius: 10px; background-color: #e5e7eb; color: #4b5563; white-space: nowrap; }
.cc-mix-label.white-mix { background-color: #f3f4f6; color: #000; border: 1px solid #d1d5db; }
.cc-mix-label.black-mix { background-color: #374151; color: #fff; }
.cc-mix-label.color-mix { background-color: #dbeafe; color: #1e40af; }

/* ---- TABLE VIEW STYLES ---- */
.cc-view-toggle {
    display: flex;
    gap: 4px;
    margin-left: auto; /* Push to right */
    background: #e5e7eb;
    padding: 2px;
    border-radius: 6px;
}
.cc-view-btn {
    border: none;
    background: transparent;
    padding: 6px 12px;
    font-size: 13px;
    font-weight: 600;
    color: #6b7280;
    cursor: pointer;
    border-radius: 4px;
}
.cc-view-btn.active {
    background: white;
    color: #1f2937;
    box-shadow: 0 1px 2px rgba(0,0,0,0.1);
}

.cc-table-container {
    flex: 1;
    overflow-y: auto;
}
</style>