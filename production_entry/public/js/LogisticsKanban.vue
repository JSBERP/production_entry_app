<template>
  <div
    class="lk-container"
    :class="{
      'lk-mode-transfer': mode === 'transfer',
      'lk-mode-despatch': mode === 'despatch',
      'lk-mounted': mounted,
      'lk-gate-open': gateOpen,
    }"
  >
    <div class="lk-gate lk-gate-left" aria-hidden="true"><span class="lk-gate-label">IN</span></div>
    <div class="lk-gate lk-gate-right" aria-hidden="true"><span class="lk-gate-label">OUT</span></div>

    <div class="lk-hero">
      <div class="lk-hero-text">
        <h2 class="lk-title">Logistics</h2>
        <p class="lk-subtitle">Inter-company transfers and despatch lanes</p>
      </div>

      <div v-if="mode === 'transfer'" class="lk-truck-scene lk-scene-transfer" aria-hidden="true">
        <span class="lk-site lk-site-a">🏭</span>
        <div class="lk-road-transfer">
          <div class="lk-truck lk-truck-transfer">🚛</div>
        </div>
        <span class="lk-site lk-site-b">🏢</span>
      </div>
      <div v-else class="lk-truck-scene lk-scene-despatch" aria-hidden="true">
        <div class="lk-road-despatch">
          <div class="lk-truck lk-truck-despatch">🚛</div>
        </div>
        <span class="lk-customer">📦</span>
      </div>

      <div class="lk-toggle">
        <button type="button" :class="{ active: mode === 'transfer' }" :style="boardActionFrozenStyle(lkBoardAccess, 'logistics_transfer')" @click="guardedSetMode('transfer')">Transfer</button>
        <button type="button" :class="{ active: mode === 'despatch' }" :style="boardActionFrozenStyle(lkBoardAccess, 'logistics_despatch')" @click="guardedSetMode('despatch')">Despatch</button>
      </div>
    </div>

    <div class="lk-filters" :style="boardActionFrozenStyle(lkBoardAccess, 'logistics_filters')">
      <label>View</label>
      <select v-model="viewScope" @change="loadCards" class="lk-select lk-select-sm" :disabled="freezeLk('logistics_filters')">
        <option value="daily">Daily</option>
        <option value="weekly">Weekly</option>
        <option value="monthly">Monthly</option>
        <option value="all">All dates</option>
      </select>
      <template v-if="viewScope === 'daily'">
        <label>Date</label>
        <input type="date" v-model="filterDate" @change="loadCards" class="lk-input-date" :disabled="freezeLk('logistics_filters')" />
      </template>
      <template v-else-if="viewScope === 'weekly'">
        <label>Week</label>
        <input type="week" v-model="filterWeek" @change="loadCards" class="lk-input-date" :disabled="freezeLk('logistics_filters')" />
      </template>
      <template v-else-if="viewScope === 'monthly'">
        <label>Month</label>
        <input type="month" v-model="filterMonth" @change="loadCards" class="lk-input-date" :disabled="freezeLk('logistics_filters')" />
      </template>
      <label>Order code</label>
      <input
        v-model="filterOrderCode"
        type="text"
        placeholder="Filter by order…"
        class="lk-input-text"
        :disabled="freezeLk('logistics_filters')"
        @keyup.enter="loadCards"
      />
      <label v-if="mode === 'despatch'">Clubbing Sheet</label>
      <input
        v-if="mode === 'despatch'"
        v-model="filterClubbingSheet"
        type="text"
        placeholder="Filter by club ID…"
        class="lk-input-text"
        :disabled="freezeLk('logistics_filters')"
        @keyup.enter="loadDespatchCards"
      />
      <button type="button" class="cc-clear-btn" :disabled="freezeLk('logistics_filters')" @click="loadCards">Apply</button>
    </div>

    <template v-if="mode === 'transfer'">
      <div class="lk-toolbar">
        <label>From company</label>
        <select v-model="fromCompany" @change="onFromCompanyChange" class="lk-select">
          <option value="">Select company…</option>
          <option v-for="c in companies" :key="'from-' + c.name" :value="c.name">{{ c.name }}</option>
        </select>
        <label>To company</label>
        <select v-model="toCompany" @change="loadCards" class="lk-select" :disabled="!fromCompany">
          <option value="">Select company…</option>
          <option v-for="c in toCompanyOptions" :key="'to-' + c.name" :value="c.name">{{ c.name }}</option>
        </select>
        <button type="button" class="lk-link-btn" :style="boardActionFrozenStyle(lkBoardAccess, 'logistics_transfer_approvals')" @click="guardedGoApprovals">Transfer Approvals →</button>
      </div>

      <div v-if="!fromCompany || !toCompany" class="lk-hint">Select From company and To company to see transfer cards.</div>
      <div v-else-if="!activeTransferCard" class="lk-hint">No transfer lane for this company pair.</div>

      <div v-else class="lk-grid">
        <div class="lk-card-wrap" style="animation-delay: 0ms">
          <button type="button" class="lk-card" @click="openTransfer(activeTransferCard)">
            <span class="lk-card-icon">📦</span>
            <span class="lk-card-title">{{ activeTransferCard.label }}</span>
            <span class="lk-card-cta">Start transfer →</span>
          </button>

          <div class="lk-history-panel lk-approved-split-panel">
            <div class="lk-history-head">
              Transfer queue
              <span class="lk-history-hint">Start Loading → scan here → Open / Create STE</span>
            </div>
            <div class="lk-approved-columns">
              <div class="lk-approved-col is-pending">
                <div class="lk-approved-col-title">Pending</div>
                <div
                  class="lk-history-list lk-transfer-card-list"
                  @dragover.prevent
                  @drop.prevent="onHistoryDrop(activeTransferCard)"
                >
                  <div
                    v-for="ste in transferPendingList(activeTransferCard)"
                    :key="'pending-' + ste.name"
                    class="lk-da-card lk-transfer-ste-card"
                    :class="transferCardClass(ste)"
                    :draggable="ste.docstatus === 0"
                    @dragstart="onHistoryDragStart(activeTransferCard, ste, $event)"
                    @dragover.prevent="onHistoryDragOver(ste)"
                    @dragleave="onHistoryDragLeave(ste)"
                    @dragend="onHistoryDragEnd"
                  >
                    <div class="lk-da-top">
                      <span v-if="ste.docstatus === 0" class="lk-drag-grip" title="Drag to reorder">⋮⋮</span>
                      <span class="lk-da-badge">{{ ste.card_status || formatStatus(ste.status) }}</span>
                      <span class="lk-da-id">{{ ste.name }}</span>
                      <span class="lk-load-clock" @click.stop>{{ transferLoadClock(ste) }}</span>
                    </div>
                    <div class="lk-load-actions" @click.stop>
                      <button
                        v-if="transferLoadStatus(ste) === 'idle'"
                        type="button"
                        class="lk-load-btn lk-load-btn-start"
                        @click="setTransferLoad(ste, 'start')"
                      >
                        Start Loading
                      </button>
                      <button
                        v-if="transferLoadStatus(ste) === 'idle' || transferLoadStatus(ste) === 'running'"
                        type="button"
                        class="lk-load-btn lk-load-btn-pause"
                        @click="setTransferLoad(ste, 'pause')"
                      >
                        Pause Loading
                      </button>
                      <button
                        v-if="transferLoadStatus(ste) === 'paused'"
                        type="button"
                        class="lk-load-btn lk-load-btn-continue"
                        @click="setTransferLoad(ste, 'continue')"
                      >
                        Continue Loading
                      </button>
                      <button
                        v-if="transferLoadStatus(ste) !== 'stopped'"
                        type="button"
                        class="lk-load-btn lk-load-btn-stop"
                        @click="setTransferLoad(ste, 'stop')"
                      >
                        Stop &amp; Complete Loading
                      </button>
                    </div>
                    <div class="lk-da-date-row" @click.stop>
                      <span class="lk-da-label">Transfer date</span>
                      <input
                        type="date"
                        class="lk-input-date lk-da-date-input"
                        :value="(ste.transfer_date || '').toString().slice(0, 10)"
                        @change="moveTransferToDate(ste, $event.target.value)"
                      />
                      <button
                        v-if="ste.transfer_date && String(ste.transfer_date).slice(0, 10) !== todayYmd()"
                        type="button"
                        class="lk-dn-btn lk-dn-btn-muted lk-move-today-btn"
                        title="Move this card to today's lane"
                        @click="moveTransferToDate(ste, todayYmd())"
                      >
                        Today
                      </button>
                      <select
                        class="lk-rolls-menu"
                        aria-label="Rolls"
                        @change="onTransferRollsMenu(ste, $event)"
                        @click.stop
                      >
                        <option value="" selected>Rolls ▾</option>
                        <option value="view">View Rolls</option>
                        <option value="removed">Removed Rolls</option>
                        <option value="scanned">Scanned Rolls ({{ ste.scanned_total || 0 }})</option>
                        <option value="unscanned">
                          Unscanned Rolls ({{ Math.max((ste.scan_line_total || 0) - (ste.scanned_total || 0), 0) }})
                        </option>
                      </select>
                    </div>
                    <div class="lk-da-split-box" @click.stop>
                      <div class="lk-da-split-cell">
                        <span class="lk-da-label">Orders</span>
                        <span class="lk-da-val">{{ ste.order_codes_label || "—" }}</span>
                      </div>
                      <div class="lk-da-split-cell">
                        <span class="lk-da-label">Weight</span>
                        <span class="lk-da-val">{{ ste.qty_total ? ste.qty_total + " Kg" : "—" }}</span>
                      </div>
                    </div>
                    <div class="lk-da-grid">
                      <div class="lk-da-row">
                        <span class="lk-da-label">Scan</span>
                        <span class="lk-da-val">{{ ste.scanned_total || 0 }} / {{ ste.scan_line_total || ste.line_count || 0 }}</span>
                      </div>
                      <div class="lk-da-row">
                        <span class="lk-da-label">Rolls</span>
                        <span class="lk-da-val">{{ ste.scan_line_total || ste.line_count || 0 }}</span>
                      </div>
                    </div>
                    <div class="lk-club-scan" @click.stop>
                      <input
                        type="text"
                        class="lk-input-text lk-club-scan-input"
                        :value="transferScanInput[ste.name] || ''"
                        :placeholder="transferScanPlaceholder(ste)"
                        :disabled="!!ste.scan_complete"
                        :ref="(el) => setTransferScanRef(ste, el)"
                        @input="onTransferScanInput(ste, $event)"
                        @keydown.enter.prevent="onTransferScanEnter(ste)"
                      />
                      <button
                        type="button"
                        class="lk-dn-btn lk-dn-btn-scan"
                        :disabled="!!ste.scan_complete"
                        @click="runTransferCardScan(ste)"
                      >
                        Scan barcode
                      </button>
                    </div>
                    <div v-if="!ste.scan_complete" class="lk-club-scan-hint" @click.stop>
                      Start Loading first. USB gun: scan into the box — auto-adds.
                    </div>
                    <div class="lk-da-actions" @click.stop>
                      <button type="button" class="lk-dn-btn" @click="openOrCreateTransferSte(ste)">
                        {{ ste.scan_complete ? "Open Stock Entry" : "Create / Open STE" }}
                      </button>
                      <button type="button" class="lk-dn-btn lk-dn-btn-muted" @click="viewTransferRolls(ste)">
                        Approved Rolls
                      </button>
                    </div>
                  </div>
                  <p v-if="!transferPendingList(activeTransferCard).length" class="lk-no-history">No pending transfers.</p>
                </div>
              </div>
              <div class="lk-approved-col is-completed">
                <div class="lk-approved-col-title">Completed</div>
                <div class="lk-history-list">
                  <div
                    v-for="ste in transferCompletedList(activeTransferCard)"
                    :key="'done-' + ste.name"
                    class="lk-da-card lk-transfer-ste-card"
                    :class="transferCardClass(ste)"
                    @click.stop="openSte(ste.name)"
                  >
                    <div class="lk-da-top">
                      <span class="lk-da-badge">{{ ste.card_status || formatStatus(ste.status) }}</span>
                      <span class="lk-da-id">{{ ste.name }}</span>
                    </div>
                    <div class="lk-da-split-box" @click.stop>
                      <div class="lk-da-split-cell">
                        <span class="lk-da-label">Orders</span>
                        <span class="lk-da-val">{{ ste.order_codes_label || "—" }}</span>
                      </div>
                      <div class="lk-da-split-cell">
                        <span class="lk-da-label">Weight</span>
                        <span class="lk-da-val">{{ ste.qty_total ? ste.qty_total + " Kg" : "—" }}</span>
                      </div>
                    </div>
                    <div class="lk-da-grid">
                      <div class="lk-da-row">
                        <span class="lk-da-label">Transfer date</span>
                        <span class="lk-da-val">{{ formatDate(ste.transfer_date) || "—" }}</span>
                      </div>
                      <div class="lk-da-row">
                        <span class="lk-da-label">Rolls</span>
                        <span class="lk-da-val">{{ ste.scan_line_total || ste.line_count || 0 }}</span>
                      </div>
                    </div>
                    <div class="lk-da-actions" @click.stop>
                      <button type="button" class="lk-dn-btn" @click="openSte(ste.name)">Open Stock Entry</button>
                    </div>
                  </div>
                  <p v-if="!transferCompletedList(activeTransferCard).length" class="lk-no-history">No completed transfers.</p>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </template>

    <template v-else>
      <div class="lk-toolbar">
        <label>From company</label>
        <select v-model="fromCompany" @change="loadDespatchCards" class="lk-select">
          <option value="">All companies…</option>
          <option v-for="c in companies" :key="c.name" :value="c.name">{{ c.name }}</option>
        </select>
        <button type="button" class="lk-link-btn" :style="boardActionFrozenStyle(lkBoardAccess, 'logistics_despatch_approvals')" @click="guardedGoDespatchApprovals">Despatch Approvals →</button>
      </div>

      <div v-if="!despatchCards.length" class="lk-hint">No company cards for despatch.</div>
      <div v-else class="lk-grid">
        <div v-for="(card, idx) in despatchCards" :key="card.company" class="lk-card-wrap" :style="{ animationDelay: `${idx * 60}ms` }">
          <button type="button" class="lk-card" @click="openDespatch(card)">
            <span class="lk-card-icon">📦</span>
            <span class="lk-card-title">{{ card.label }}</span>
            <span class="lk-card-cta">Start despatch →</span>
          </button>

          <div v-if="pendingListFor(card).length" class="lk-history-panel">
            <div class="lk-history-head lk-history-head-arrange">
              <span>Pending approval</span>
              <span class="lk-history-hint">Drag to set delivery priority — saves automatically</span>
              <div class="lk-arrange-btns">
                <button type="button" class="lk-arrange-btn lk-arrange-btn-lock" @click.stop="toggleDespatchArrangementLock">
                  {{ despatchArrangementLocked ? "🔒 Lock Arrangment" : "🔓 Unlock Arrangment" }}
                </button>
                <button type="button" class="lk-arrange-btn lk-arrange-btn-save" @click.stop="saveDespatchArrangement(card)">
                  💾 Save Arrangment
                </button>
                <button type="button" class="lk-arrange-btn lk-arrange-btn-restore" @click.stop="restoreDespatchArrangement(card)">
                  ↩ Restore Arrangment
                </button>
              </div>
            </div>
            <div class="lk-history-list" :data-lk-pending-list="card.company">
              <div
                v-for="da in pendingListFor(card)"
                :key="da.name"
                class="lk-history-chip is-pending"
                :class="{ 'is-draggable': !despatchArrangementLocked }"
                :data-approval-name="da.name"
                @click.stop="openDespatchApproval(da.name)"
              >
                <span v-if="!despatchArrangementLocked" class="lk-drag-grip" title="Drag to reorder">⋮⋮</span>
                <span class="lk-history-badge">Pending</span>
                <span class="lk-history-main">
                  <span class="lk-history-ste">{{ da.name }}</span>
                  <span class="lk-history-meta">
                    <span v-if="da.order_codes_label">Order {{ da.order_codes_label }}</span>
                    <span v-if="da.qty_total"> · {{ da.qty_total }} Kg</span>
                  </span>
                </span>
                <span class="lk-history-go">Review →</span>
              </div>
            </div>
          </div>

          <div v-if="approvedListFor(card).length" class="lk-history-panel lk-approved-split-panel">
            <div class="lk-history-head lk-history-head-arrange">
              <span>Approved despatch</span>
              <span class="lk-history-hint">Drag to set delivery queue — saves automatically</span>
              <div class="lk-arrange-btns">
                <button type="button" class="lk-arrange-btn lk-arrange-btn-lock" @click.stop="toggleApprovedArrangementLock">
                  {{ approvedArrangementLocked ? "🔒 Lock Arrangment" : "🔓 Unlock Arrangment" }}
                </button>
                <button type="button" class="lk-arrange-btn lk-arrange-btn-save" @click.stop="saveApprovedArrangement(card)">
                  💾 Save Arrangment
                </button>
                <button type="button" class="lk-arrange-btn lk-arrange-btn-restore" @click.stop="restoreApprovedArrangement(card)">
                  ↩ Restore Arrangment
                </button>
              </div>
            </div>
            <div class="lk-approved-columns">
              <div
                v-for="lane in approvedLanes(card)"
                :key="card.company + '-' + lane.key"
                class="lk-approved-col"
                :class="'is-' + lane.key"
              >
                <div class="lk-approved-col-title">{{ lane.title }}</div>
                <div
                  class="lk-history-list"
                  :class="{ 'lk-approved-sort-list': lane.sortable }"
                  :data-lk-approved-list="lane.sortable ? card.company : undefined"
                >
              <div
                v-for="da in lane.items"
                :key="lane.key + '-' + da.name"
                class="lk-da-card"
                :data-approval-name="da.name"
                :class="[despatchCardClass(da), { 'is-club': !!da.clubbing_sheet }]"
                @click.stop="openDespatchApproval(da.name)"
              >
                <div class="lk-da-top">
                  <span v-if="lane.sortable && !approvedArrangementLocked" class="lk-drag-grip lk-drag-grip-approved" title="Drag to reorder">⋮⋮</span>
                  <span class="lk-da-badge">{{ despatchCardBadge(da) }}</span>
                  <span
                    v-if="Number(da.fg_gap || 0) > 0"
                    class="lk-da-badge lk-da-badge-fg-gap"
                    :title="`FG Stock has ${da.fg_gap} roll(s) not yet on this card`"
                  >Incomplete FG · {{ da.fg_gap }}</span>
                  <span class="lk-da-id">{{ da.clubbing_sheet || da.name }}</span>
                  <span class="lk-load-clock" @click.stop>{{ formatLoadClock(da) }}</span>
                </div>
                <div class="lk-load-actions" @click.stop>
                  <button
                    v-if="loadStatus(da) === 'idle'"
                    type="button"
                    class="lk-load-btn lk-load-btn-start"
                    @click="setDespatchLoad(da, 'start')"
                  >
                    Start Loading
                  </button>
                  <button
                    v-if="loadStatus(da) === 'idle' || loadStatus(da) === 'running'"
                    type="button"
                    class="lk-load-btn lk-load-btn-pause"
                    @click="setDespatchLoad(da, 'pause')"
                  >
                    Pause Loading
                  </button>
                  <button
                    v-if="loadStatus(da) === 'paused'"
                    type="button"
                    class="lk-load-btn lk-load-btn-continue"
                    @click="setDespatchLoad(da, 'continue')"
                  >
                    Continue Loading
                  </button>
                  <button
                    v-if="loadStatus(da) !== 'stopped'"
                    type="button"
                    class="lk-load-btn lk-load-btn-stop"
                    @click="setDespatchLoad(da, 'stop')"
                  >
                    Stop &amp; Complete Loading
                  </button>
                </div>
                <div class="lk-da-date-row" @click.stop>
                  <span class="lk-da-label">Despatch date</span>
                  <input
                    type="date"
                    class="lk-input-date lk-da-date-input"
                    :value="da.despatch_date || ''"
                    @change="moveDespatchToDate(da, $event.target.value)"
                  />
                  <button
                    v-if="da.despatch_date && da.despatch_date !== todayYmd()"
                    type="button"
                    class="lk-dn-btn lk-dn-btn-muted lk-move-today-btn"
                    title="Move this card to today's lane"
                    @click="moveDespatchToDate(da, todayYmd())"
                  >
                    Today
                  </button>
                  <select
                    class="lk-rolls-menu"
                    aria-label="Rolls"
                    @change="onRollsMenu(da, $event)"
                    @click.stop
                  >
                    <option value="" selected>Rolls ▾</option>
                    <option value="view">View Rolls</option>
                    <option value="removed">Removed Rolls</option>
                    <option value="scanned">Scanned Rolls ({{ da.scanned_total || 0 }})</option>
                    <option value="unscanned">Unscanned Rolls ({{ Math.max((da.scan_line_total || 0) - (da.scanned_total || 0), 0) }})</option>
                    <option v-if="Number(da.fg_gap || 0) > 0" value="add_fg">
                      Add remaining FG ({{ da.fg_gap }})
                    </option>
                  </select>
                </div>
                <div class="lk-da-split-box" @click.stop>
                  <div class="lk-da-split-cell">
                    <span class="lk-da-label">Orders</span>
                    <span class="lk-da-val">{{ da.order_codes_label || "—" }}</span>
                  </div>
                  <div class="lk-da-split-cell">
                    <span class="lk-da-label">Vehicle</span>
                    <span class="lk-da-val">{{ da.vehicle_no || "—" }}</span>
                  </div>
                </div>

                <template v-if="da.clubbing_sheet">
                  <div class="lk-da-grid">
                    <div class="lk-da-row">
                      <span class="lk-da-label">Approval</span>
                      <span class="lk-da-val">{{
                        da.linked_approvals && da.linked_approvals.length > 1
                          ? da.linked_approvals.join(", ")
                          : da.name
                      }}</span>
                    </div>
                    <div class="lk-da-row">
                      <span class="lk-da-label">Scan</span>
                      <span class="lk-da-val">{{ da.scanned_total || 0 }} / {{ da.scan_line_total || 0 }}</span>
                    </div>
                    <div class="lk-da-row">
                      <span class="lk-da-label">Driver</span>
                      <span class="lk-da-val">{{ da.driver_name || da.driver || "—" }}</span>
                    </div>
                    <div class="lk-da-row">
                      <span class="lk-da-label">Driver Ph</span>
                      <span class="lk-da-val">{{ da.driver_ph_no || "—" }}</span>
                    </div>
                    <div v-if="da.remarks" class="lk-da-row lk-da-remarks">
                      <span class="lk-da-label">Remarks</span>
                      <span class="lk-da-val lk-da-remarks-val">{{ da.remarks }}</span>
                    </div>
                  </div>
                  <div class="lk-club-orders" @click.stop>
                    <div
                      v-for="ord in da.club_orders || []"
                      :key="ord.party_code"
                      class="lk-club-order"
                      :class="{
                        'is-active': clubActiveOrder(da) === ord.party_code,
                        'is-done': (ord.scanned || 0) >= (ord.total || 0) && (ord.total || 0) > 0,
                      }"
                    >
                      <span class="lk-club-seq">{{ ord.loading_sequence || "—" }}</span>
                      <span class="lk-club-pc">{{ ord.party_code }}</span>
                      <span class="lk-club-prog">{{ ord.scanned || 0 }}/{{ ord.total || 0 }}</span>
                    </div>
                  </div>
                  <div v-if="da.dn_docstatus < 1 && !da.all_dns_submitted" class="lk-club-scan" @click.stop>
                    <input
                      :ref="(el) => setClubScanRef(da.name, el)"
                      :value="clubScanInput[da.name] || ''"
                      type="text"
                      class="lk-input-text lk-club-scan-input"
                      :placeholder="clubScanPlaceholder(da)"
                      :disabled="!!da.has_draft_dns || da.card_status === 'Draft DN' || da.scan_complete"
                      autocomplete="off"
                      inputmode="none"
                      @input="onClubScanTyped(da, $event)"
                      @keydown.enter.prevent="onClubScanEnter(da)"
                    />
                    <button
                      type="button"
                      class="lk-dn-btn lk-dn-btn-scan"
                      :disabled="!!da.has_draft_dns || da.card_status === 'Draft DN' || da.scan_complete"
                      @click="openClubBarcodeScanner(da)"
                    >
                      Scan barcode
                    </button>
                  </div>
                  <div v-if="da.clubbing_sheet && !da.scan_complete" class="lk-club-scan-hint" @click.stop>
                    Tap <b>Scan barcode</b> for camera (same as Delivery Note). USB gun: scan into the box — auto-adds.
                  </div>
                  <div class="lk-club-actions" @click.stop>
                    <button
                      v-if="clubNeedsMoreDns(da)"
                      type="button"
                      class="lk-dn-btn"
                      :disabled="!!da.clubbing_sheet && !(da.scanned_total > 0)"
                      @click="createClubDraftDns(da)"
                    >
                      {{
                        (da.delivery_notes && da.delivery_notes.length) || da.delivery_note
                          ? "Create missing Delivery Notes"
                          : "Create Delivery Notes"
                      }}
                    </button>
                    <button
                      v-if="(da.delivery_notes && da.delivery_notes.length) || da.delivery_note || da.has_draft_dns"
                      type="button"
                      class="lk-dn-btn lk-dn-btn-done"
                      @click="openDeliveryNote(da)"
                    >
                      {{ da.all_dns_submitted ? "Despatched — Open DN" : "Open Delivery Note" }}
                    </button>
                    <button
                      v-if="canSplitDespatchRolls(da)"
                      type="button"
                      class="lk-dn-btn lk-dn-btn-split"
                      @click="splitDespatchRolls(da)"
                    >
                      Split Rolls ({{ Math.max((da.scan_line_total || 0) - (da.scanned_total || 0), 0) }})
                    </button>
                    <button
                      v-if="canLinkDespatchClubbingSheet(da)"
                      type="button"
                      class="lk-dn-btn"
                      @click="linkDespatchClubbingSheet(da)"
                    >
                      {{ despatchClubbingSheetButtonLabel(da) }}
                    </button>
                    <div v-if="clubDnList(da).length" class="lk-club-dn-list">
                      <span
                        v-for="dn in clubDnList(da)"
                        :key="dn"
                        class="lk-club-dn-item"
                      >
                        <a
                          href="#"
                          class="lk-club-dn-link"
                          @click.prevent="openDnForm(dn)"
                        >{{ dn }}</a>
                        <button
                          v-if="da.dn_docstatus < 1"
                          type="button"
                          class="lk-club-dn-del"
                          title="Delete draft DN"
                          @click.stop="deleteClubDraftDn(da, dn)"
                        >×</button>
                      </span>
                    </div>
                  </div>
                  <div class="lk-attach" @click.stop>
                    <div class="lk-attach-head">
                      <span class="lk-da-label">Attachments</span>
                      <button
                        type="button"
                        class="lk-attach-add"
                        @click="addCardAttachment(da)"
                      >
                        + Add
                      </button>
                    </div>
                    <div v-if="cardAttachments(da).length" class="lk-attach-list">
                      <a
                        v-for="f in cardAttachments(da)"
                        :key="f.name"
                        class="lk-attach-item"
                        :href="f.file_url"
                        target="_blank"
                        rel="noopener"
                      >
                        <span class="lk-attach-name" :title="f.file_name">{{ f.file_name }}</span>
                        <button
                          type="button"
                          class="lk-attach-del"
                          title="Remove attachment"
                          @click.prevent.stop="removeCardAttachment(da, f)"
                        >×</button>
                      </a>
                    </div>
                    <div v-else class="lk-attach-empty">No attachments yet</div>
                  </div>
                </template>

                <template v-else>
                  <div class="lk-da-grid">
                    <div class="lk-da-row">
                      <span class="lk-da-label">Items / Rolls</span>
                      <span class="lk-da-val">{{ da.item_count || 0 }} · {{ da.roll_count || 0 }} rolls</span>
                    </div>
                    <div class="lk-da-row">
                      <span class="lk-da-label">Qty</span>
                      <span class="lk-da-val">{{ da.qty_total || 0 }} Kg</span>
                    </div>
                    <div class="lk-da-row">
                      <span class="lk-da-label">Driver</span>
                      <span class="lk-da-val">{{ da.driver_name || da.driver || "—" }}</span>
                    </div>
                    <div class="lk-da-row">
                      <span class="lk-da-label">Driver no.</span>
                      <span class="lk-da-val">{{ da.driver_ph_no || "—" }}</span>
                    </div>
                  </div>
                  <!-- Per-order loading slots (Center 1 / Center 2 / Outside) even when DA is not club-linked -->
                  <div v-if="(da.club_orders || []).length" class="lk-club-orders" @click.stop>
                    <div
                      v-for="ord in da.club_orders || []"
                      :key="ord.party_code"
                      class="lk-club-order"
                      :class="{
                        'is-active': clubActiveOrder(da) === ord.party_code,
                        'is-done': (ord.scanned || 0) >= (ord.total || 0) && (ord.total || 0) > 0,
                      }"
                    >
                      <span class="lk-club-seq">{{ ord.loading_sequence || "—" }}</span>
                      <span class="lk-club-pc">{{ ord.party_code }}</span>
                      <span class="lk-club-prog">{{ ord.scanned || 0 }}/{{ ord.total || 0 }}</span>
                    </div>
                  </div>
                  <div v-else class="lk-da-grid" style="margin-top: 4px;">
                    <div class="lk-da-row">
                      <span class="lk-da-label">Loading sequence</span>
                      <span class="lk-da-val">{{ despatchLoadingLabel(da) }}</span>
                    </div>
                  </div>
                  <div v-if="da.dn_docstatus < 1 && !da.all_dns_submitted" class="lk-club-scan" @click.stop>
                    <input
                      :ref="(el) => setClubScanRef(da.name, el)"
                      :value="clubScanInput[da.name] || ''"
                      type="text"
                      class="lk-input-text lk-club-scan-input"
                      :placeholder="clubScanPlaceholder(da)"
                      :disabled="!!da.has_draft_dns || da.card_status === 'Draft DN' || da.scan_complete"
                      autocomplete="off"
                      inputmode="none"
                      @input="onClubScanTyped(da, $event)"
                      @keydown.enter.prevent="onClubScanEnter(da)"
                    />
                    <button
                      type="button"
                      class="lk-dn-btn lk-dn-btn-scan"
                      :disabled="!!da.has_draft_dns || da.card_status === 'Draft DN' || da.scan_complete"
                      @click="openClubBarcodeScanner(da)"
                    >
                      Scan barcode
                    </button>
                  </div>
                  <div v-if="!da.scan_complete" class="lk-club-scan-hint" @click.stop>
                    Tap <b>Scan barcode</b> for camera. USB gun: scan into the box — auto-adds.
                  </div>
                  <div class="lk-club-actions" @click.stop>
                    <button
                      v-if="da.dn_docstatus < 1"
                      type="button"
                      class="lk-dn-btn"
                      @click.stop="openDeliveryNote(da)"
                    >
                      {{ despatchDnButtonLabel(da) }}
                    </button>
                    <button
                      v-else
                      type="button"
                      class="lk-dn-btn lk-dn-btn-done"
                      @click.stop="openDeliveryNote(da)"
                    >
                      Despatched — Open DN
                    </button>
                    <button
                      v-if="canSplitDespatchRolls(da)"
                      type="button"
                      class="lk-dn-btn lk-dn-btn-split"
                      @click.stop="splitDespatchRolls(da)"
                    >
                      Split Rolls ({{ Math.max((da.scan_line_total || 0) - (da.scanned_total || 0), 0) }})
                    </button>
                    <button
                      v-if="canLinkDespatchClubbingSheet(da)"
                      type="button"
                      class="lk-dn-btn"
                      @click.stop="linkDespatchClubbingSheet(da)"
                    >
                      {{ despatchClubbingSheetButtonLabel(da) }}
                    </button>
                  </div>
                  <div class="lk-attach" @click.stop>
                    <div class="lk-attach-head">
                      <span class="lk-da-label">Attachments</span>
                      <button
                        type="button"
                        class="lk-attach-add"
                        @click="addCardAttachment(da)"
                      >
                        + Add
                      </button>
                    </div>
                    <div v-if="cardAttachments(da).length" class="lk-attach-list">
                      <a
                        v-for="f in cardAttachments(da)"
                        :key="f.name"
                        class="lk-attach-item"
                        :href="f.file_url"
                        target="_blank"
                        rel="noopener"
                      >
                        <span class="lk-attach-name" :title="f.file_name">{{ f.file_name }}</span>
                        <button
                          type="button"
                          class="lk-attach-del"
                          title="Remove attachment"
                          @click.prevent.stop="removeCardAttachment(da, f)"
                        >×</button>
                      </a>
                    </div>
                    <div v-else class="lk-attach-empty">No attachments yet</div>
                  </div>
                </template>
              </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </template>

    <TransferDialog
      v-model="showDialog"
      board-kind="production"
      :filter-context="dialogFilters"
      :prefill="dialogPrefill"
      @submitted="loadCards"
    />
    <DespatchDialog
      v-model="showDespatchDialog"
      board-kind="production"
      :filter-context="dialogFilters"
      :prefill="despatchPrefill"
      @submitted="onDespatchSubmitted"
    />
  </div>
</template>

<script setup>
import { onMounted, onUnmounted, ref, watch, nextTick, computed } from "vue";
import Sortable from "sortablejs";
import TransferDialog from "./TransferDialog.vue";
import DespatchDialog from "./DespatchDialog.vue";
import { boardActionFrozenStyle, isBoardActionFrozen } from "./board_access_ui.js";

const API = "production_entry.production_planning.transfer_logistics";
const DESPATCH_API = "production_entry.production_planning.despatch_logistics";
const LOADING_API = "production_entry.production_planning.loading_session";
const lkBoardAccess = ref({
  unlimited: true,
  allowed_units: [],
  loaded: false,
  permitted: true,
  frozen_actions: {},
});

function freezeLk(action) {
  return isBoardActionFrozen(lkBoardAccess.value, action);
}

function guardedSetMode(m) {
  const key = m === "despatch" ? "logistics_despatch" : "logistics_transfer";
  if (freezeLk(key)) {
    frappe.msgprint(__("This Logistics mode is frozen for your access."));
    return;
  }
  setMode(m);
}

function guardedGoApprovals() {
  if (freezeLk("logistics_transfer_approvals")) {
    frappe.msgprint(__("Transfer Approvals is frozen for your access."));
    return;
  }
  goApprovals();
}

function guardedGoDespatchApprovals() {
  if (freezeLk("logistics_despatch_approvals")) {
    frappe.msgprint(__("Despatch Approvals is frozen for your access."));
    return;
  }
  goDespatchApprovals();
}

async function loadLkBoardAccess() {
  await new Promise((resolve) => {
    frappe.call({
      method: "production_entry.production_planning.board_access.get_production_board_user_context",
      args: { board_slug: "logistics-kanban" },
      callback: (r) => {
        lkBoardAccess.value = { ...((r && r.message) || {}), loaded: true };
        resolve();
      },
      error: () => {
        lkBoardAccess.value = { unlimited: true, loaded: true, frozen_actions: {} };
        resolve();
      },
    });
  });
}

const mode = ref("transfer");
const mounted = ref(false);
const gateOpen = ref(false);
const historyFilter = ref("all");
const viewScope = ref("daily");
const filterDate = ref(frappe.datetime.get_today());
const filterWeek = ref("");
const filterMonth = ref("");
const filterOrderCode = ref("");
const filterClubbingSheet = ref("");
const clubScanInput = ref({});
const transferScanInput = ref({});
/** Attachments keyed by clubbing_sheet || despatch approval name */
const cardAttachmentsByKey = ref({});
const clubScanRefs = {};
const transferScanRefs = {};
const clubScanTypedTimers = {};
const transferScanTypedTimers = {};
/**
 * USB guns type chars then send Enter. Prefer Enter-only submit.
 * Global barcode lock stops double API calls (timer+Enter, double-Enter, multi-card).
 */
let kanbanScanInFlight = false;
const kanbanScanRecentByBarcode = {};
const SCAN_DEDUPE_MS = 2000;
const SCAN_TIMER_FALLBACK_MS = 800;
const activeClubScanDa = ref("");
let transferLoadGateOpen = false;

function normalizeScanBarcode(raw) {
  return String(raw || "")
    .replace(/[\r\n\t]+/g, "")
    .trim();
}

function beginKanbanScan(bc) {
  const key = normalizeScanBarcode(bc).toUpperCase();
  if (!key) return false;
  const now = Date.now();
  const recent = kanbanScanRecentByBarcode[key];
  if (recent && now - recent < SCAN_DEDUPE_MS) return false;
  if (kanbanScanInFlight) return false;
  kanbanScanInFlight = true;
  kanbanScanRecentByBarcode[key] = now;
  return true;
}

function endKanbanScan() {
  kanbanScanInFlight = false;
}
const companies = ref([]);
const fromCompany = ref("Jayashree Spun Bond - 1ZT");
const toCompany = ref("");
const destinationCards = ref([]);
const showDialog = ref(false);
const showDespatchDialog = ref(false);
const dialogPrefill = ref({});
const despatchPrefill = ref({});
const despatchCards = ref([]);
const dialogFilters = ref({ view_scope: "daily", date: frappe.datetime.get_today() });
const dragLane = ref(null);
const dragSte = ref(null);
const dragOverSteName = ref("");
const pendingOrderByCompany = ref({});
const approvedOrderByCompany = ref({});
const despatchArrangementLocked = ref(true);
const approvedArrangementLocked = ref(true);
const despatchSortableBusy = ref(false);
const pendingSortables = [];
const approvedSortables = [];
let refreshTimer = null;

function initWeekMonth() {
  const d = new Date();
  if (!filterWeek.value) {
    const onejan = new Date(d.getFullYear(), 0, 1);
    const week = Math.ceil(((d - onejan) / 86400000 + onejan.getDay() + 1) / 7);
    filterWeek.value = `${d.getFullYear()}-W${String(week).padStart(2, "0")}`;
  }
  if (!filterMonth.value) {
    filterMonth.value = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
  }
}

function setMode(m) {
  mode.value = m;
  if (m === "despatch") loadDespatchCards();
  else loadCards();
}

function formatDate(d) {
  if (!d) return "";
  try {
    return frappe.datetime.str_to_user(d);
  } catch {
    return String(d).slice(0, 10);
  }
}

function filteredHistory(card) {
  const list = card.transfer_history || card.draft_stock_entries || [];
  if (historyFilter.value === "draft") {
    return list.filter((x) => x.docstatus === 0 || x.status === "Draft");
  }
  if (historyFilter.value === "submitted") {
    return list.filter((x) => x.docstatus === 1 || x.status === "Submitted");
  }
  return list;
}

const toCompanyOptions = computed(() => {
  const fc = fromCompany.value;
  return (companies.value || []).filter((c) => c.name !== fc);
});

const activeTransferCard = computed(() => {
  const list = destinationCards.value || [];
  if (!list.length) return null;
  if (toCompany.value) {
    return list.find((c) => c.company === toCompany.value) || list[0];
  }
  return list[0];
});

function isTransferLoadCompleted(ste) {
  if (!ste) return false;
  if (Number(ste.docstatus) === 1) return true;
  return transferLoadStatus(ste) === "stopped";
}

function transferPendingList(card) {
  return filteredHistory(card).filter((ste) => !isTransferLoadCompleted(ste));
}

function transferCompletedList(card) {
  return filteredHistory(card).filter((ste) => isTransferLoadCompleted(ste));
}

function transferCardClass(ste) {
  const done = isTransferLoadCompleted(ste);
  const classes = [];
  if (Number(ste.docstatus) === 0) classes.push("is-draft");
  if (Number(ste.docstatus) === 1) classes.push("is-done");
  if (dragOverSteName.value === ste.name) classes.push("is-drag-over");
  if (Number(ste.docstatus) === 0) classes.push("is-draggable");
  classes.push(done ? "is-load-completed" : "is-load-pending");
  return classes;
}

function onFromCompanyChange() {
  if (toCompany.value && toCompany.value === fromCompany.value) {
    toCompany.value = "";
  }
  loadCards();
}

function onTransferRollsMenu(ste, evt) {
  const val = evt?.target?.value || "";
  if (evt?.target) evt.target.value = "";
  if (!val || !ste) return;
  if (val === "view") {
    viewTransferRolls(ste, "all");
  } else if (val === "scanned") {
    viewTransferRolls(ste, "scanned");
  } else if (val === "unscanned") {
    viewTransferRolls(ste, "unscanned");
  } else if (val === "removed") {
    viewRemovedRolls({ name: ste.name, order_codes_label: ste.order_codes_label || "" }, "Stock Entry");
  }
}

function draftSteOrder(card) {
  return transferPendingList(card)
    .filter((s) => s.docstatus === 0)
    .map((s) => s.name);
}

function formatStatus(status) {
  if (!status) return "";
  if (status.startsWith("Transferred")) return "Transferred";
  return status;
}

function transferLoadStatus(ste) {
  return String(ste?.load_session?.status || "idle").toLowerCase() || "idle";
}

function transferLoadClock(ste) {
  const sess = ste?.load_session || {};
  let sec = Number(sess.elapsed_seconds) || 0;
  if (sess.status === "running" && ste._load_session_at) {
    sec += Math.max(0, (Date.now() - ste._load_session_at) / 1000);
  }
  const s = Math.max(0, Math.floor(sec));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const r = s % 60;
  return [h, m, r].map((n) => String(n).padStart(2, "0")).join(":");
}

function applyTransferLoadSession(steName, session) {
  const at = Date.now();
  (destinationCards.value || []).forEach((card) => {
    (card.transfer_history || []).forEach((ste) => {
      if (ste && ste.name === steName) {
        ste.load_session = session || { status: "idle", elapsed_seconds: 0 };
        ste._load_session_at = at;
        const st = String(ste.load_session.status || "idle").toLowerCase();
        if (ste.docstatus === 0) {
          if (ste.scan_complete) ste.card_status = "Scan complete";
          else if ((ste.scanned_total || 0) > 0) ste.card_status = "Scanning";
          else if (st === "running") ste.card_status = "Loading";
          else if (st === "paused") ste.card_status = "Paused";
          else ste.card_status = "Draft STE";
        }
      }
    });
  });
  loadClockNow.value = at;
}

async function setTransferLoad(ste, action) {
  if (!ste?.name) return;
  const status = transferLoadStatus(ste);
  if ((action === "pause" || action === "stop") && status === "idle") {
    frappe.show_alert({ message: __("Start loading first."), indicator: "orange" });
    return;
  }
  try {
    const r = await frappe.call({
      method: `${LOADING_API}.set_loading_session`,
      args: { doctype: "Stock Entry", name: ste.name, action },
    });
    applyTransferLoadSession(ste.name, r.message || { status: "idle", elapsed_seconds: 0 });
  } catch (e) {
    frappe.msgprint((e && e.message) || __("Could not update loading."));
  }
}

function transferScanPlaceholder(ste) {
  const st = transferLoadStatus(ste);
  if (st === "paused") return __("Continue Loading to scan…");
  if (st !== "running") return __("Start Loading to scan…");
  return __("Scan barcode / batch");
}

function setTransferScanRef(ste, el) {
  if (ste?.name && el) transferScanRefs[ste.name] = el;
}

function focusTransferScanInput(ste) {
  const el = transferScanRefs[ste?.name];
  if (el && typeof el.focus === "function") {
    try {
      el.focus();
    } catch (e) {
      /* ignore */
    }
  }
}

function showTransferLoadGatePopup(ste, reason) {
  if (transferLoadGateOpen) return;
  transferLoadGateOpen = true;
  playLoadGateBeep();
  const paused = reason === "paused";
  const d = new frappe.ui.Dialog({
    title: paused ? __("Continue Loading") : __("Start Loading"),
    fields: [{ fieldtype: "HTML", fieldname: "load_gate_html" }],
    primary_action_label: paused ? __("Continue Loading") : __("Start Loading"),
    primary_action() {
      d.hide();
      setTransferLoad(ste, paused ? "continue" : "start").then(() => focusTransferScanInput(ste));
    },
    secondary_action_label: __("Cancel"),
    secondary_action() {
      d.hide();
    },
  });
  d.$body.html(
    '<div style="text-align:center;padding:12px 8px;">' +
      '<div style="font-size:16px;font-weight:700;color:#9a3412;margin-bottom:8px;">' +
      frappe.utils.escape_html(
        paused
          ? __("Loading is paused. Select Continue Loading before scanning rolls.")
          : __("Select Start Loading before scanning rolls.")
      ) +
      "</div></div>"
  );
  d.on_hide = () => {
    transferLoadGateOpen = false;
    transferScanInput.value = { ...transferScanInput.value, [ste.name]: "" };
  };
  d.show();
}

function ensureTransferLoadingAllowsScan(ste) {
  const st = transferLoadStatus(ste);
  if (st === "running") return true;
  if (st === "paused") {
    showTransferLoadGatePopup(ste, "paused");
    return false;
  }
  showTransferLoadGatePopup(ste, "idle");
  return false;
}

function onTransferScanInput(ste, ev) {
  transferScanInput.value = { ...transferScanInput.value, [ste.name]: ev?.target?.value || "" };
  clearTimeout(transferScanTypedTimers[ste.name]);
  // Slow fallback only if gun does not send Enter (most USB guns do).
  transferScanTypedTimers[ste.name] = setTimeout(() => {
    const cur = normalizeScanBarcode(transferScanInput.value[ste.name] || "");
    if (cur && looksLikeCompleteBatchBarcode(cur)) runTransferCardScan(ste, cur);
  }, SCAN_TIMER_FALLBACK_MS);
}

function onTransferScanEnter(ste) {
  if (!ste?.name) return;
  clearTimeout(transferScanTypedTimers[ste.name]);
  transferScanTypedTimers[ste.name] = null;
  runTransferCardScan(ste);
}

function showTransferWrongRollPopup(ste, barcode, detailMessage) {
  if (wrongRollAlertOpen) return;
  wrongRollAlertOpen = true;
  startWrongRollBeep();
  const esc = (v) => frappe.utils.escape_html(v == null ? "" : String(v));
  const d = new frappe.ui.Dialog({
    title: __("Wrong Roll"),
    fields: [{ fieldtype: "HTML", fieldname: "wrong_roll_html" }],
    primary_action_label: __("Yes"),
    primary_action() {
      d.hide();
    },
    secondary_action_label: __("No"),
    secondary_action() {
      d.hide();
    },
  });
  d.$body.html(
    '<div style="text-align:center;padding:14px 10px;">' +
      '<div style="font-size:40px;line-height:1;">⛔</div>' +
      '<div style="font-size:20px;font-weight:800;color:#b91c1c;margin:10px 0 6px;">' +
      esc(__("The roll you have scanned is wrong")) +
      "</div>" +
      (barcode ? '<div style="font-size:15px;font-weight:700;">' + esc(barcode) + "</div>" : "") +
      (detailMessage
        ? '<div style="font-size:13px;color:#64748b;margin-top:10px;line-height:1.35;">' +
          esc(detailMessage) +
          "</div>"
        : "") +
      "</div>"
  );
  d.on_hide = () => {
    stopWrongRollBeep();
    wrongRollAlertOpen = false;
    if (ste?.name) {
      transferScanInput.value = { ...transferScanInput.value, [ste.name]: "" };
      focusTransferScanInput(ste);
    }
  };
  d.show();
}

async function runTransferCardScan(ste, forcedBarcode) {
  if (!ste?.name || ste.docstatus !== 0) return;
  if (
    wrongRollAlertOpen ||
    transferLoadGateOpen ||
    (window.lkScanAudio && typeof window.lkScanAudio.isWrongOpen === "function" && window.lkScanAudio.isWrongOpen())
  ) {
    return;
  }
  const bc = normalizeScanBarcode(forcedBarcode || transferScanInput.value[ste.name] || "");
  if (!bc) return;
  clearTimeout(transferScanTypedTimers[ste.name]);
  transferScanTypedTimers[ste.name] = null;
  // Clear immediately so trailing Enter/timer cannot re-submit.
  transferScanInput.value = { ...transferScanInput.value, [ste.name]: "" };
  if (!beginKanbanScan(bc)) return;
  if (!ensureTransferLoadingAllowsScan(ste)) {
    endKanbanScan();
    return;
  }
  try {
    const r = await frappe.call({
      method: `${API}.record_transfer_barcode_scan`,
      args: { stock_entry: ste.name, barcode: bc },
    });
    const msg = r.message || {};
    if (msg.need_loading) {
      showTransferLoadGatePopup(ste, msg.load_status === "paused" ? "paused" : "idle");
      return;
    }
    // Same roll scanned twice → 5 beeps + Yes/No to remove scan
    if (msg.ask_unscan) {
      // Desk audio hook already played 5 beeps when present — avoid double.
      if (!(frappe.call && frappe.call.__lk_scan_audio_hooked)) {
        playDuplicateScanBeep();
      }
      frappe.confirm(
        __("Remove {0} rolls?", [msg.batch_no || bc]),
        async () => {
          const r2 = await frappe.call({
            method: `${API}.record_transfer_barcode_scan`,
            args: { stock_entry: ste.name, barcode: msg.batch_no || bc, confirm_unscan: 1 },
          });
          if (r2.message?.ok) {
            ste.scanned_total = Number(r2.message.scanned_total) || 0;
            ste.scan_line_total = Number(r2.message.scan_line_total) || ste.scan_line_total;
            ste.scan_complete = !!r2.message.scan_complete;
            ste.card_status = ste.scan_complete
              ? "Scan complete"
              : (ste.scanned_total || 0) > 0
                ? "Scanning"
                : "Loading";
            frappe.show_alert({ message: __("Scanned qty cleared"), indicator: "orange" });
          }
          focusTransferScanInput(ste);
        },
        () => focusTransferScanInput(ste)
      );
      return;
    }
    // Wrong roll → continuous beep until Yes/No
    if (!msg.ok) {
      // Desk audio helper (hooks after bundle) already shows dialog + siren when present.
      if (window.lkScanAudio && typeof window.lkScanAudio.showWrongDialog === "function") {
        if (!wrongRollAlertOpen) {
          window.lkScanAudio.showWrongDialog(
            msg.batch_no || bc,
            msg.error || __("Batch not in approved transfer list.")
          );
        }
      } else {
        showTransferWrongRollPopup(
          ste,
          msg.batch_no || bc,
          msg.error || __("Batch not in approved transfer list.")
        );
      }
      return;
    }
    ste.scanned_total = Number(msg.scanned_total) || 0;
    ste.scan_line_total = Number(msg.scan_line_total) || ste.scan_line_total;
    ste.scan_complete = !!msg.scan_complete;
    ste.card_status = ste.scan_complete
      ? "Scan complete"
      : (ste.scanned_total || 0) > 0
        ? "Scanning"
        : "Loading";
    playCorrectScanBeep();
    showCorrectScanPopup(__("Scanned {0} / {1}", [ste.scanned_total, ste.scan_line_total]));
    focusTransferScanInput(ste);
  } catch (e) {
    showTransferWrongRollPopup(ste, bc, (e && e.message) || __("Scan failed."));
  } finally {
    endKanbanScan();
  }
}

function openOrCreateTransferSte(ste) {
  const name = ste?.stock_entry || ste?.name;
  if (!name) return;
  openSte(name);
}

function viewTransferRolls(ste, mode = "all") {
  if (!ste?.name) return;
  const filterMode = String(mode || "all");
  frappe.call({
    method: `${API}.get_transfer_approval_roll_list`,
    args: {
      stock_entry: ste.name,
      approval_name: ste.approval,
      scan_filter: filterMode === "scanned" || filterMode === "unscanned" ? filterMode : "",
    },
    freeze: true,
    freeze_message:
      filterMode === "scanned"
        ? __("Loading scanned rolls…")
        : filterMode === "unscanned"
          ? __("Loading unscanned rolls…")
          : __("Loading rolls…"),
    callback(r) {
      const msg = r.message || {};
      let rolls = msg.rolls || [];
      // Client-side belt-and-suspenders (same as despatch).
      if (filterMode === "scanned") {
        rolls = rolls.filter((row) => {
          const flag = row.scanned != null ? row.scanned : row.custom_scanned;
          return !!Number(flag);
        });
      } else if (filterMode === "unscanned") {
        rolls = rolls.filter((row) => {
          const flag = row.scanned != null ? row.scanned : row.custom_scanned;
          return !Number(flag);
        });
      }
      if (!rolls.length) {
        frappe.msgprint(
          filterMode === "scanned"
            ? __("No rolls have been scanned yet.")
            : filterMode === "unscanned"
              ? __("All rolls have been scanned.")
              : __("No rolls on this transfer.")
        );
        return;
      }
      const listTitle =
        filterMode === "scanned"
          ? __("Scanned Rolls")
          : filterMode === "unscanned"
            ? __("Unscanned Rolls")
            : __("Transfer Roll List");
      if (typeof jsb_show_despatch_rolls_dialog === "function") {
        jsb_show_despatch_rolls_dialog({
          rolls,
          order_code: ste.order_codes_label || msg.order_code || "",
          sales_order: ste.order_codes_label || "",
          list_title: listTitle,
        });
        return;
      }
      frappe.msgprint(__("Roll dialog not loaded — hard refresh (Ctrl+Shift+R)."));
    },
  });
}

function onHistoryDragStart(card, ste, ev) {
  if (ste.docstatus !== 0) {
    ev.preventDefault();
    return;
  }
  dragLane.value = card;
  dragSte.value = ste;
  try {
    ev.dataTransfer.effectAllowed = "move";
    ev.dataTransfer.setData("text/plain", ste.name);
  } catch (e) {}
}

function onHistoryDragOver(ste) {
  if (ste.docstatus !== 0) return;
  dragOverSteName.value = ste.name;
}

function onHistoryDragLeave(ste) {
  if (dragOverSteName.value === ste.name) dragOverSteName.value = "";
}

function onHistoryDragEnd() {
  dragSte.value = null;
  dragLane.value = null;
  dragOverSteName.value = "";
}

async function onHistoryDrop(card) {
  const drag = dragSte.value;
  const lane = dragLane.value;
  if (!drag || !lane || lane.company !== card.company) {
    onHistoryDragEnd();
    return;
  }
  const drafts = draftSteOrder(card);
  const from = drag.name;
  const to = dragOverSteName.value;
  if (to && from !== to) {
    const fi = drafts.indexOf(from);
    const ti = drafts.indexOf(to);
    if (fi >= 0 && ti >= 0) {
      drafts.splice(fi, 1);
      drafts.splice(ti, 0, from);
    }
  }
  try {
    await frappe.call({
      method: `${API}.reorder_transfer_lane_queue`,
      args: {
        from_company: fromCompany.value,
        to_company: card.company,
        ste_names: JSON.stringify(drafts),
      },
    });
    frappe.show_alert({ message: __("Queue order saved"), indicator: "green" });
  } catch (e) {
    frappe.show_alert({ message: __("Could not save queue order"), indicator: "red" });
  }
  onHistoryDragEnd();
  await loadCards();
}

function cardLoadArgs() {
  const args = {
    from_company: fromCompany.value,
    to_company: toCompany.value || "",
  };
  if (viewScope.value !== "all") {
    args.view_scope = viewScope.value;
    if (viewScope.value === "daily") args.date = filterDate.value;
    if (viewScope.value === "weekly") args.week = filterWeek.value;
    if (viewScope.value === "monthly") args.month = filterMonth.value;
  } else {
    args.view_scope = "all";
  }
  if ((filterOrderCode.value || "").trim()) {
    args.order_code = filterOrderCode.value.trim();
  }
  return args;
}

async function loadCompanies() {
  const r = await frappe.call({ method: `${API}.get_logistics_companies` });
  companies.value = r.message || [];
}

async function loadCards() {
  if (!fromCompany.value || !toCompany.value) {
    destinationCards.value = [];
    return;
  }
  dialogFilters.value = {
    view_scope: viewScope.value === "all" ? "daily" : viewScope.value,
    date: filterDate.value,
    week: filterWeek.value,
    month: filterMonth.value,
    party_code: filterOrderCode.value,
  };
  const r = await frappe.call({
    method: `${API}.get_transfer_destination_cards`,
    args: cardLoadArgs(),
  });
  destinationCards.value = r.message || [];
}

function openTransfer(card) {
  dialogPrefill.value = {
    from_company: fromCompany.value,
    to_company: card.company,
    party_code: filterOrderCode.value || "",
    customer: "",
  };
  showDialog.value = true;
}

function openSte(name) {
  frappe.set_route("Form", "Stock Entry", name);
}

function goApprovals() {
  frappe.set_route("transfer-approval-dashboard");
}

function goDespatchApprovals() {
  frappe.set_route("despatch-approval-dashboard");
}

function syncPendingOrderFromCards(cards) {
  if (despatchSortableBusy.value) return;
  const map = { ...(pendingOrderByCompany.value || {}) };
  (cards || []).forEach((card) => {
    map[card.company] = [...(card.pending_approvals || [])];
  });
  pendingOrderByCompany.value = map;
}

function syncApprovedOrderFromCards(cards) {
  if (despatchSortableBusy.value) return;
  const map = { ...(approvedOrderByCompany.value || {}) };
  (cards || []).forEach((card) => {
    map[card.company] = [...(card.approved_approvals || [])];
  });
  approvedOrderByCompany.value = map;
}

function pendingListFor(card) {
  const list = pendingOrderByCompany.value[card.company];
  if (Array.isArray(list) && list.length) return list;
  return card.pending_approvals || [];
}

function approvedListFor(card) {
  const list = approvedOrderByCompany.value[card.company];
  let rows = Array.isArray(list) && list.length ? list : card.approved_approvals || [];
  const club = (filterClubbingSheet.value || "").trim().toLowerCase();
  if (club) {
    rows = rows.filter((a) => (a.clubbing_sheet || "").toLowerCase().includes(club));
  }
  return rows;
}

function isLoadCompleted(da) {
  return loadStatus(da) === "stopped";
}

function approvedPendingListFor(card) {
  return approvedListFor(card).filter((da) => !isLoadCompleted(da));
}

function approvedCompletedListFor(card) {
  return approvedListFor(card).filter((da) => isLoadCompleted(da));
}

function approvedLanes(card) {
  return [
    { key: "pending", title: __("Pending"), items: approvedPendingListFor(card), sortable: true },
    { key: "completed", title: __("Completed"), items: approvedCompletedListFor(card), sortable: false },
  ];
}

function reorderCardsFromDom(container, card, scope) {
  const names = [...container.querySelectorAll("[data-approval-name]")].map((el) => el.dataset.approvalName);
  const source = scope === "pending" ? pendingListFor(card) : approvedListFor(card);
  const byName = Object.fromEntries(source.map((a) => [a.name, a]));
  const ordered = names.map((n) => byName[n]).filter(Boolean);
  if (scope === "pending") {
    pendingOrderByCompany.value = { ...pendingOrderByCompany.value, [card.company]: ordered };
    return names;
  }
  // Pending-loading column is sortable; keep completed cards after it.
  const completed = approvedCompletedListFor(card);
  const full = [...ordered, ...completed.filter((a) => !ordered.find((o) => o.name === a.name))];
  approvedOrderByCompany.value = { ...approvedOrderByCompany.value, [card.company]: full };
  return full.map((a) => a.name);
}

function destroyDespatchSortables() {
  [...pendingSortables, ...approvedSortables].forEach((s) => {
    try {
      s.destroy();
    } catch (e) {}
  });
  pendingSortables.length = 0;
  approvedSortables.length = 0;
}

async function persistPendingOrder(card, names) {
  if (!names?.length) return;
  await frappe.call({
    method: `${DESPATCH_API}.save_despatch_pending_arrangement`,
    args: { from_company: card.company, approval_names: JSON.stringify(names) },
  });
}

async function persistApprovedOrder(card, names) {
  if (!names?.length) return;
  await frappe.call({
    method: `${DESPATCH_API}.save_despatch_approved_arrangement`,
    args: { from_company: card.company, approval_names: JSON.stringify(names) },
  });
}

async function initDespatchSortables() {
  await nextTick();
  destroyDespatchSortables();
  if (mode.value !== "despatch") return;

  document.querySelectorAll("[data-lk-pending-list]").forEach((el) => {
    const company = el.dataset.lkPendingList;
    const card = despatchCards.value.find((c) => c.company === company);
    if (!card) return;
    const s = new Sortable(el, {
      animation: 180,
      handle: ".lk-drag-grip",
      draggable: ".lk-history-chip",
      disabled: despatchArrangementLocked.value,
      ghostClass: "lk-sort-ghost",
      onStart() {
        despatchSortableBusy.value = true;
      },
      onEnd: async () => {
        try {
          const names = reorderCardsFromDom(el, card, "pending");
          await persistPendingOrder(card, names);
          frappe.show_alert({ message: __("Pending priority saved"), indicator: "green" });
        } catch (e) {
          frappe.show_alert({ message: __("Could not save priority"), indicator: "red" });
        } finally {
          despatchSortableBusy.value = false;
        }
      },
    });
    pendingSortables.push(s);
  });

  document.querySelectorAll("[data-lk-approved-list]").forEach((el) => {
    const company = el.dataset.lkApprovedList;
    const card = despatchCards.value.find((c) => c.company === company);
    if (!card) return;
    const s = new Sortable(el, {
      animation: 180,
      handle: ".lk-drag-grip-approved",
      draggable: ".lk-da-card",
      disabled: approvedArrangementLocked.value,
      ghostClass: "lk-sort-ghost",
      onStart() {
        despatchSortableBusy.value = true;
      },
      onEnd: async () => {
        try {
          const names = reorderCardsFromDom(el, card, "approved");
          await persistApprovedOrder(card, names);
          frappe.show_alert({ message: __("Approved queue saved"), indicator: "green" });
        } catch (e) {
          frappe.show_alert({ message: __("Could not save queue"), indicator: "red" });
        } finally {
          despatchSortableBusy.value = false;
        }
      },
    });
    approvedSortables.push(s);
  });
}

function toggleDespatchArrangementLock() {
  despatchArrangementLocked.value = !despatchArrangementLocked.value;
  pendingSortables.forEach((s) => {
    s.option("disabled", despatchArrangementLocked.value);
  });
}

function toggleApprovedArrangementLock() {
  approvedArrangementLocked.value = !approvedArrangementLocked.value;
  approvedSortables.forEach((s) => {
    s.option("disabled", approvedArrangementLocked.value);
  });
}

async function saveDespatchArrangement(card) {
  const names = pendingListFor(card).map((a) => a.name);
  if (!names.length) return;
  try {
    await persistPendingOrder(card, names);
    frappe.show_alert({ message: __("Despatch priority saved"), indicator: "green" });
  } catch (e) {
    frappe.show_alert({ message: __("Could not save arrangement"), indicator: "red" });
  }
}

async function restoreDespatchArrangement(card) {
  try {
    await frappe.call({
      method: `${DESPATCH_API}.restore_despatch_pending_arrangement`,
      args: { from_company: card.company },
    });
    frappe.show_alert({ message: __("Arrangement restored"), indicator: "green" });
    await loadDespatchCards();
  } catch (e) {
    frappe.msgprint(e?.message || __("No previous arrangement to restore."));
  }
}

async function saveApprovedArrangement(card) {
  const names = [...approvedPendingListFor(card), ...approvedCompletedListFor(card)].map((a) => a.name);
  if (!names.length) return;
  try {
    await persistApprovedOrder(card, names);
    frappe.show_alert({ message: __("Approved queue saved"), indicator: "green" });
  } catch (e) {
    frappe.show_alert({ message: __("Could not save arrangement"), indicator: "red" });
  }
}

async function restoreApprovedArrangement(card) {
  try {
    await frappe.call({
      method: `${DESPATCH_API}.restore_despatch_approved_arrangement`,
      args: { from_company: card.company },
    });
    frappe.show_alert({ message: __("Arrangement restored"), indicator: "green" });
    await loadDespatchCards();
  } catch (e) {
    frappe.msgprint(e?.message || __("No previous arrangement to restore."));
  }
}

/** One Clubbing Sheet / Trip ID → one kanban card (client safety net if server returns split DAs). */
function mergeClubbingCardsClient(list) {
  const items = Array.isArray(list) ? list.map((c) => ({ ...c })) : [];
  if (items.length < 2) return items;
  // Same Trip ID + same vehicle = one truck. Trip IDs are reused across
  // vehicles (e.g. "45" on CS/0080 and CS/0086) — never merge on trip alone
  // or Split Rolls balance cards collapse back onto Vehicle 1.
  const byTripVehicle = {};
  items.forEach((card) => {
    const trip = String(card?.trip_id || "").trim();
    if (!trip) return;
    const vehicle = String(card?.vehicle_no || "")
      .trim()
      .toUpperCase()
      .replace(/\s+/g, "");
    if (!vehicle) return;
    const key = `${trip}::${vehicle}`;
    if (!byTripVehicle[key]) byTripVehicle[key] = [];
    byTripVehicle[key].push(card);
  });
  Object.keys(byTripVehicle).forEach((key) => {
    const group = byTripVehicle[key];
    if (group.length < 2) return;
    const ranked = [...group].sort(
      (a, b) =>
        Number(b.scan_line_total || 0) - Number(a.scan_line_total || 0) ||
        (String(a.clubbing_sheet || "") ? 0 : 1) - (String(b.clubbing_sheet || "") ? 0 : 1)
    );
    const canonical = String(ranked[0]?.clubbing_sheet || "").trim();
    if (!canonical) return;
    group.forEach((c) => {
      c.clubbing_sheet = canonical;
    });
  });
  const grouped = new Map();
  const order = [];
  items.forEach((card) => {
    const club = String(card?.clubbing_sheet || "").trim();
    const trip = String(card?.trip_id || "").trim();
    const vehicle = String(card?.vehicle_no || "")
      .trim()
      .toUpperCase()
      .replace(/\s+/g, "");
    // Trip-only merge without vehicle wrongly clubs separate trucks.
    const key = club
      ? `club::${club}`
      : trip && vehicle
        ? `trip::${trip}::${vehicle}`
        : `da::${String(card?.name || "")}`;
    if (!grouped.has(key)) {
      grouped.set(key, []);
      order.push(key);
    }
    grouped.get(key).push(card);
  });
  const merged = [];
  order.forEach((key) => {
    const parts = grouped.get(key) || [];
    if (parts.length === 1 || !key.startsWith("club::")) {
      merged.push(parts[0]);
      return;
    }
    const partsSorted = [...parts].sort((a, b) => {
      const aOk = String(a.status || "") === "Approved" ? 0 : 1;
      const bOk = String(b.status || "") === "Approved" ? 0 : 1;
      if (aOk !== bOk) return aOk - bOk;
      return String(a.creation || "").localeCompare(String(b.creation || ""));
    });
    const primary = { ...partsSorted[0] };
    primary.linked_approvals = partsSorted.map((p) => p.name).filter(Boolean);
    const orderMap = {};
    partsSorted.forEach((c) => {
      (c.club_orders || []).forEach((ord) => {
        const pc = String(ord.party_code || "").trim();
        if (!pc) return;
        if (!orderMap[pc]) {
          orderMap[pc] = {
            party_code: pc,
            customer_name: ord.customer_name || "",
            loading_sequence: ord.loading_sequence || "",
            club_load_order: Number(ord.club_load_order || 0),
            total: 0,
            scanned: 0,
          };
        }
        orderMap[pc].total += Number(ord.total || 0);
        orderMap[pc].scanned += Number(ord.scanned || 0);
        if (!orderMap[pc].loading_sequence && ord.loading_sequence) {
          orderMap[pc].loading_sequence = ord.loading_sequence;
        }
      });
    });
    primary.club_orders = Object.values(orderMap).sort(
      (a, b) =>
        clubPositionLoadRank(a.loading_sequence) - clubPositionLoadRank(b.loading_sequence) ||
        (a.club_load_order || 9999) - (b.club_load_order || 9999) ||
        String(a.party_code).localeCompare(String(b.party_code))
    );
    const codes = [];
    partsSorted.forEach((c) => {
      String(c.order_codes_label || "")
        .split(",")
        .map((x) => x.trim())
        .filter(Boolean)
        .forEach((pc) => {
          if (!codes.includes(pc)) codes.push(pc);
        });
    });
    primary.order_codes_label = codes.join(", ");
    primary.scanned_total = partsSorted.reduce((s, c) => s + Number(c.scanned_total || 0), 0);
    primary.scan_line_total = partsSorted.reduce((s, c) => s + Number(c.scan_line_total || 0), 0);
    primary.line_count = partsSorted.reduce((s, c) => s + Number(c.line_count || 0), 0);
    primary.roll_count = partsSorted.reduce((s, c) => s + Number(c.roll_count || 0), 0);
    primary.qty_total = Math.round(partsSorted.reduce((s, c) => s + Number(c.qty_total || 0), 0) * 1000) / 1000;
    primary.fg_gap = partsSorted.reduce((s, c) => s + Number(c.fg_gap || 0), 0);
    primary.scan_complete = primary.scan_line_total > 0 && primary.scanned_total >= primary.scan_line_total;
    ["vehicle_no", "driver", "driver_name", "driver_ph_no"].forEach((fld) => {
      if (!primary[fld]) {
        const hit = partsSorted.find((c) => c[fld]);
        if (hit) primary[fld] = hit[fld];
      }
    });
    // Union Delivery Notes from every linked DA (one DN per order code).
    const dnList = [];
    const dnSeen = new Set();
    partsSorted.forEach((c) => {
      (c.delivery_notes || []).forEach((dn) => {
        const n = String(dn || "").trim();
        if (n && !dnSeen.has(n)) {
          dnSeen.add(n);
          dnList.push(n);
        }
      });
      const header = String(c.delivery_note || "").trim();
      if (header && !dnSeen.has(header)) {
        dnSeen.add(header);
        dnList.push(header);
      }
    });
    primary.delivery_notes = dnList;
    primary.delivery_note = dnList[0] || primary.delivery_note || "";
    primary.has_draft_dns = dnList.length > 0 || !!primary.has_draft_dns;
    if (dnList.length && partsSorted.some((c) => String(c.card_status || "") === "Draft DN")) {
      primary.card_status = "Draft DN";
    }
    merged.push(primary);
  });
  return merged;
}

function applyClubbingCardMerge(cards) {
  return (cards || []).map((card) => {
    const next = { ...card };
    ["pending_approvals", "approved_ready_dn", "approved_approvals", "despatched_approvals"].forEach((key) => {
      next[key] = mergeClubbingCardsClient(card[key] || []);
    });
    return next;
  });
}

async function loadDespatchCards() {
  dialogFilters.value = {
    view_scope: viewScope.value === "all" ? "daily" : viewScope.value,
    date: filterDate.value,
    week: filterWeek.value,
    month: filterMonth.value,
    party_code: filterOrderCode.value,
  };
  const args = { from_company: fromCompany.value || "" };
  if (viewScope.value !== "all") {
    args.view_scope = viewScope.value;
    if (viewScope.value === "daily") args.date = filterDate.value;
    if (viewScope.value === "weekly") args.week = filterWeek.value;
    if (viewScope.value === "monthly") args.month = filterMonth.value;
  } else {
    args.view_scope = "all";
  }
  if ((filterOrderCode.value || "").trim()) args.order_code = filterOrderCode.value.trim();
  const r = await frappe.call({ method: `${DESPATCH_API}.get_despatch_company_cards`, args });
  despatchCards.value = stampDespatchLoadSessions(applyClubbingCardMerge(r.message || []));
  syncPendingOrderFromCards(despatchCards.value);
  syncApprovedOrderFromCards(despatchCards.value);
  await initDespatchSortables();
  prefetchCardAttachments(despatchCards.value);
}

function openDespatch(card) {
  despatchPrefill.value = {
    from_company: card.company || fromCompany.value,
  };
  showDespatchDialog.value = true;
}

function openDespatchApproval(name) {
  frappe.route_options = { approval: name };
  frappe.set_route("despatch-approval-dashboard");
}

const loadClockNow = ref(Date.now());
let loadClockTimer = null;

function stampDespatchLoadSessions(cards) {
  const at = Date.now();
  (cards || []).forEach((card) => {
    ["pending_approvals", "approved_ready_dn", "approved_approvals", "despatched_approvals", "despatch_history"].forEach((key) => {
      (card[key] || []).forEach((da) => {
        if (da) da._load_session_at = at;
      });
    });
  });
  return cards || [];
}

function loadStatus(da) {
  return (da?.load_session && da.load_session.status) || "idle";
}

function formatHms(totalSeconds) {
  const sec = Math.max(0, Math.floor(Number(totalSeconds) || 0));
  const h = Math.floor(sec / 3600);
  const m = Math.floor((sec % 3600) / 60);
  const s = sec % 60;
  return [h, m, s].map((n) => String(n).padStart(2, "0")).join(":");
}

function formatLoadClock(da) {
  const session = da?.load_session || {};
  let sec = Number(session.elapsed_seconds) || 0;
  if (session.status === "running" && da?._load_session_at) {
    sec += Math.max(0, (loadClockNow.value - da._load_session_at) / 1000);
  }
  return formatHms(sec);
}

function applyDespatchLoadSession(name, session) {
  const at = Date.now();
  (despatchCards.value || []).forEach((card) => {
    ["pending_approvals", "approved_ready_dn", "approved_approvals", "despatched_approvals", "despatch_history"].forEach((key) => {
      (card[key] || []).forEach((da) => {
        if (da && da.name === name) {
          da.load_session = session;
          da._load_session_at = at;
        }
      });
    });
  });
  loadClockNow.value = at;
}

async function setDespatchLoad(da, action) {
  if (!da?.name) return;
  const status = loadStatus(da);
  if ((action === "pause" || action === "stop") && status === "idle") {
    frappe.show_alert({ message: __("Start loading first."), indicator: "orange" });
    return;
  }
  try {
    const r = await frappe.call({
      method: `${LOADING_API}.set_loading_session`,
      args: { doctype: "Despatch Approval", name: da.name, action },
    });
    applyDespatchLoadSession(da.name, r.message || { status: "idle", elapsed_seconds: 0 });
    if (action === "stop") {
      frappe.show_alert({ message: __("Moved to Completed"), indicator: "green" });
      await nextTick();
      await initDespatchSortables();
    }
  } catch (e) {
    frappe.msgprint(formatClubScanError(e));
  }
}

function removedRollsTable(rolls, orderCode) {
  const rows = rolls || [];
  const esc = (v) => frappe.utils.escape_html(v == null || v === "" ? "" : String(v));
  const num = (v) => {
    const n = parseFloat(v);
    return Number.isFinite(n) ? n : 0;
  };
  const orders = [];
  rows.forEach((r) => {
    const oc = String(r.party_code || r.order_code || "").trim();
    if (oc && orders.indexOf(oc) === -1) orders.push(oc);
  });
  const orderLabel = String(orderCode || orders.join(", ") || "").trim();
  let html =
    "<style>" +
    ".rr-wrap{font-family:Arial,sans-serif;color:#000;background:#fff}" +
    ".rr-head{width:100%;border-collapse:collapse;border:2px solid #2e7d32;margin-bottom:10px}" +
    ".rr-head td{padding:10px;text-align:center}" +
    ".rr-head img{height:60px;width:auto;margin-bottom:5px}" +
    ".rr-title{font-size:11px;font-weight:bold;text-transform:uppercase;border-top:1px solid #ccc;margin-top:5px;padding-top:5px}" +
    ".rr-table{width:100%;border-collapse:collapse;border:1px solid #000;font-size:11px}" +
    ".rr-table th{background:#ffb74d;border:1px solid #000;padding:6px;font-weight:700;text-transform:uppercase;text-align:center}" +
    ".rr-table td{border:1px solid #000;padding:5px 6px;text-align:center}" +
    ".rr-table tfoot td{background:#c8e6c9;border:1px solid #000;font-weight:bold;color:#1b5e20;text-align:center}" +
    "</style>" +
    '<div class="rr-wrap"><table class="rr-head"><tr><td>' +
    '<img src="/files/JSb.jpg59172c.jpeg" alt="JSB Logo"><br>' +
    '<div class="rr-title">' + __("Removed Rolls") + (orderLabel ? " | " + esc(orderLabel) : "") + "</div>" +
    "</td></tr></table>";
  if (!rows.length) {
    return html + `<p style="margin:12px 0;text-align:center;color:#64748b">${__("No rolls have been removed.")}</p></div>`;
  }
  let totalMtr = 0;
  let totalNet = 0;
  let totalGross = 0;
  const body = rows
    .map((row, i) => {
      const mtr = num(row.meter_per_roll || row.meter_roll);
      const net = num(row.net_weight || row.qty);
      const gross = num(row.gross_weight || net);
      const gsm = num(row.gsm);
      const width = num(row.width_inch);
      totalMtr += mtr;
      totalNet += net;
      totalGross += gross;
      const when = String(row.removed_at || "").replace("T", " ").replace(/\.\d+$/, "");
      return `<tr>
        <td>${i + 1}</td>
        <td>${esc(row.party_code || row.order_code || "—")}</td>
        <td style="font-weight:700">${esc(row.batch_no)}</td>
        <td>${esc(row.quality)}</td>
        <td>${esc(row.color)}</td>
        <td>${gsm ? gsm : ""}</td>
        <td>${width ? width : "-"}</td>
        <td>${mtr.toFixed(1)}</td>
        <td>${net.toFixed(2)}</td>
        <td>${gross.toFixed(2)}</td>
        <td>${esc(row.removed_by || "—")}</td>
        <td>${esc(when || "—")}</td>
      </tr>`;
    })
    .join("");
  html += `<table class="rr-table"><thead><tr>
      <th>#</th><th>${__("Order Code")}</th><th>${__("Batch No")}</th><th>${__("Quality")}</th>
      <th>${__("Color")}</th><th>${__("GSM")}</th><th>${__("Width (Inches)")}</th><th>${__("Mtrs")}</th>
      <th>${__("Net Wt")}</th><th>${__("Gross Wt")}</th><th>${__("Removed By")}</th><th>${__("Removed At")}</th>
    </tr></thead><tbody>${body}</tbody>
    <tfoot><tr>
      <td colspan="7">${__("TOTAL CONSOLIDATED DESPATCH")}</td>
      <td>${totalMtr.toFixed(1)}</td><td>${totalNet.toFixed(2)}</td><td>${totalGross.toFixed(2)}</td><td></td><td></td>
    </tr></tfoot></table></div>`;
  return html;
}

function mergeRemovedRollSpecs(removed, sourceRolls) {
  const byBatch = {};
  (sourceRolls || []).forEach((row) => {
    const batch = String(row.batch_no || "").trim();
    if (batch) byBatch[batch] = row;
  });
  return (removed || []).map((row) => {
    const match = byBatch[String(row.batch_no || "").trim()] || {};
    const next = Object.assign({}, row);
    ["quality", "color", "gsm", "width_inch", "meter_per_roll", "net_weight", "gross_weight", "item_code"].forEach((key) => {
      const current = next[key];
      const incoming = match[key];
      const empty = current == null || current === "" || current === 0 || current === "0";
      if (empty && incoming != null && incoming !== "" && incoming !== 0) next[key] = incoming;
    });
    return next;
  });
}

async function viewRemovedRolls(da, doctype) {
  if (!da?.name) return;
  try {
    const r = await frappe.call({
      method: `${LOADING_API}.get_removed_rolls`,
      args: { doctype, name: da.name },
      freeze: true,
      freeze_message: __("Loading removed rolls…"),
    });
    let rolls = (r.message && r.message.rolls) || [];
    if (doctype === "Despatch Approval") {
      const spec = await frappe.call({
        method: `${DESPATCH_API}.get_despatch_approval_roll_list`,
        args: { approval_name: da.name },
      });
      rolls = mergeRemovedRollSpecs(rolls, (spec.message && spec.message.rolls) || []);
    }
    const d = new frappe.ui.Dialog({
      title: __("Removed Rolls"),
      size: "extra-large",
    });
    d.$body.html(removedRollsTable(rolls, da.order_codes_label || ""));
    d.show();
  } catch (e) {
    frappe.msgprint(formatClubScanError(e));
  }
}

function onRollsMenu(da, ev) {
  const action = String(ev?.target?.value || "");
  if (ev?.target) ev.target.value = "";
  if (!action || !da?.name) return;
  if (action === "view") {
    viewDespatchRolls(da);
  } else if (action === "removed") {
    viewRemovedRolls(da, "Despatch Approval");
  } else if (action === "scanned") {
    viewScannedOrUnscannedRolls(da, true);
  } else if (action === "unscanned") {
    viewScannedOrUnscannedRolls(da, false);
  } else if (action === "add_fg") {
    addRemainingFgToCard(da);
  }
}

async function addRemainingFgToCard(da) {
  if (!da?.name) return;
  const gap = Number(da.fg_gap || 0);
  frappe.confirm(
    gap
      ? __(
          "Add {0} remaining FG roll(s) so View Rolls matches FG Stock for {1}?",
          [String(gap), da.order_codes_label || da.name]
        )
      : __("Check FG stock and add any missing rolls to {0}?", [da.name]),
    async () => {
      try {
        const r = await frappe.call({
          method: `${DESPATCH_API}.add_remaining_fg_rolls_to_despatch_approval`,
          args: { approval_name: da.name },
          freeze: true,
          freeze_message: __("Adding remaining FG…"),
        });
        const msg = r.message || {};
        frappe.show_alert({
          message: msg.message || __("Updated"),
          indicator: Number(msg.added || 0) > 0 ? "green" : "orange",
        });
        await loadDespatchCards();
      } catch (e) {
        frappe.msgprint(formatClubScanError(e));
      }
    }
  );
}

function despatchRollListArgs(da, opts = {}) {
  const linked = Array.isArray(da?.linked_approvals)
    ? da.linked_approvals.map((n) => String(n || "").trim()).filter(Boolean)
    : [];
  const approval_names = linked.length ? linked : [da.name];
  // View Rolls for the card = all linked DAs / all orders (e.g. 121).
  // Pass opts.party_code only when intentionally scoping to one order.
  const party_code = String(opts.party_code || "").trim();
  return {
    approval_name: da.name,
    include_linked: 1,
    approval_names,
    party_code: party_code || undefined,
  };
}

function viewDespatchRolls(da) {
  if (!da?.name) return;
  frappe.call({
    method: `${DESPATCH_API}.get_despatch_approval_roll_list`,
    args: despatchRollListArgs(da),
    freeze: true,
    freeze_message: __("Loading rolls…"),
    callback(r) {
      const msg = r.message || {};
      const rolls = msg.rolls || [];
      if (!rolls.length) {
        frappe.msgprint(__("No batches selected on this Despatch Approval."));
        return;
      }
      showKanbanDespatchRolls(rolls, da);
    },
  });
}

function viewScannedOrUnscannedRolls(da, scanned) {
  if (!da?.name) return;
  const scanFilter = scanned ? "scanned" : "unscanned";
  frappe.call({
    method: `${DESPATCH_API}.get_despatch_approval_roll_list`,
    args: { ...despatchRollListArgs(da), scan_filter: scanFilter },
    freeze: true,
    freeze_message: scanned ? __("Loading scanned rolls…") : __("Loading unscanned rolls…"),
    callback(r) {
      const all = (r.message && r.message.rolls) || [];
      // Server already filters; keep client filter as belt-and-suspenders.
      const rolls = all.filter((row) => {
        const flag = row.scanned != null ? row.scanned : row.custom_scanned;
        return scanned ? !!Number(flag) : !Number(flag);
      });
      if (!rolls.length) {
        frappe.msgprint(
          scanned ? __("No rolls have been scanned yet.") : __("All rolls have been scanned.")
        );
        return;
      }
      showKanbanDespatchRolls(rolls, da, scanned ? "Scanned Rolls" : "Unscanned Rolls");
    },
  });
}

function showKanbanDespatchRolls(rolls, da, listTitle) {
  const esc = (v) => frappe.utils.escape_html(v == null || v === "" ? "" : String(v));
  const num = (v) => {
    const n = parseFloat(v);
    return Number.isFinite(n) ? n : 0;
  };
  const orderCode = String(da.order_codes_label || "").trim();
  const today = frappe.datetime.nowdate();
  let totalMtr = 0;
  let totalNet = 0;
  let totalGross = 0;
  const body = (rolls || [])
    .map((row, i) => {
      const mtr = num(row.meter_per_roll || row.meter_roll);
      const net = num(row.net_weight || row.qty);
      const gross = num(row.gross_weight || net);
      const gsm = num(row.gsm);
      const width = num(row.width_inch);
      totalMtr += mtr;
      totalNet += net;
      totalGross += gross;
      return `<tr>
        <td>${i + 1}</td>
        <td>${esc(row.party_code || orderCode || "—")}</td>
        <td style="font-weight:700">${esc(row.batch_no)}</td>
        <td>${esc(row.quality)}</td>
        <td>${esc(row.color)}</td>
        <td>${gsm ? gsm : ""}</td>
        <td>${width ? width : "-"}</td>
        <td>${mtr.toFixed(1)}</td>
        <td>${net.toFixed(2)}</td>
        <td>${gross.toFixed(2)}</td>
      </tr>`;
    })
    .join("");
  const html =
    "<style>" +
    ".vr-wrap{font-family:Arial,sans-serif;color:#000;background:#fff}" +
    ".vr-head{width:100%;border-collapse:collapse;border:2px solid #2e7d32;margin-bottom:10px}" +
    ".vr-head td{padding:10px;text-align:center}" +
    ".vr-head img{height:60px;width:auto;margin-bottom:5px}" +
    ".vr-title{font-size:11px;font-weight:bold;text-transform:uppercase;border-top:1px solid #ccc;margin-top:5px;padding-top:5px}" +
    ".vr-info{width:100%;border-collapse:collapse;margin-bottom:10px}" +
    ".vr-info td{border:1px solid #555;padding:0;text-align:center}" +
    ".vr-label{background:#f57f17;color:#fff;font-size:8px;font-weight:700;text-transform:uppercase;padding:2px 5px}" +
    ".vr-value{font-size:11px;font-weight:700;padding:4px 5px}" +
    ".vr-table{width:100%;border-collapse:collapse;border:1px solid #000;font-size:11px}" +
    ".vr-table th{background:#ffb74d;border:1px solid #000;padding:6px;font-weight:700;text-transform:uppercase;text-align:center}" +
    ".vr-table td{border:1px solid #000;padding:5px 6px;text-align:center}" +
    ".vr-table tfoot td{background:#c8e6c9;border:1px solid #000;font-weight:bold;color:#1b5e20;text-align:center}" +
    "</style>" +
    '<div class="vr-wrap"><table class="vr-head"><tr><td>' +
    '<img src="/files/JSb.jpg59172c.jpeg" alt="JSB Logo"><br>' +
    '<div class="vr-title">' + esc(listTitle || __("Despatch Roll List")) + (orderCode ? " | " + esc(orderCode) : "") + "</div>" +
    "</td></tr></table>" +
    '<table class="vr-info"><tr>' +
    `<td><div class="vr-label">${__("Date")}</div><div class="vr-value">${esc(today)}</div></td>` +
    `<td><div class="vr-label">${__("Order Code")}</div><div class="vr-value">${esc(orderCode || "—")}</div></td>` +
    `<td><div class="vr-label">${__("No. of Rolls")}</div><div class="vr-value">${rolls.length}</div></td>` +
    `<td><div class="vr-label">${__("Report Type")}</div><div class="vr-value">${esc(listTitle || __("Order-Wise"))}</div></td>` +
    "</tr></table>" +
    `<table class="vr-table"><thead><tr>
      <th>#</th><th>${__("Order Code")}</th><th>${__("Batch No")}</th><th>${__("Quality")}</th>
      <th>${__("Color")}</th><th>${__("GSM")}</th><th>${__("Width (Inches)")}</th><th>${__("Mtrs")}</th>
      <th>${__("Net Wt")}</th><th>${__("Gross Wt")}</th>
    </tr></thead><tbody>${body}</tbody>
    <tfoot><tr>
      <td colspan="7">${__("TOTAL CONSOLIDATED DESPATCH")}</td>
      <td>${totalMtr.toFixed(1)}</td><td>${totalNet.toFixed(2)}</td><td>${totalGross.toFixed(2)}</td>
    </tr></tfoot></table></div>`;
  const d = new frappe.ui.Dialog({
    title: listTitle
      ? `${listTitle}${orderCode ? " — " + orderCode : ""}`
      : orderCode
        ? __("Rolls for Order Code: {0}", [orderCode])
        : __("Rolls"),
    size: "extra-large",
    primary_action_label: __("Print for Despatch"),
    primary_action() {
      const printWindow = window.open("", "_blank");
      if (!printWindow) return;
      printWindow.document.write("<html><head><title>Roll List</title>");
      printWindow.document.write("<style>@page { size: A4 portrait; margin: 10mm; }</style>");
      printWindow.document.write(html);
      printWindow.document.write("</body></html>");
      printWindow.document.close();
      setTimeout(() => {
        printWindow.print();
        printWindow.close();
      }, 500);
    },
  });
  d.$body.html(html);
  d.show();
}

function despatchLoadingLabel(da) {
  const seqs = [];
  (da.club_orders || []).forEach((ord) => {
    const seq = String(ord.loading_sequence || "").trim();
    if (seq && seqs.indexOf(seq) === -1) seqs.push(seq);
  });
  return seqs.join(", ") || "—";
}

function despatchCardBadge(da) {
  if (da.all_dns_submitted || da.dn_docstatus >= 1 || da.card_status === "Despatched") return "Despatched";
  if (da.has_draft_dns || da.delivery_note || da.card_status === "Draft DN") return "Draft DN";
  if (da.clubbing_sheet && !da.scan_complete) return "Scan load";
  return "Approved";
}

function despatchCardClass(da) {
  const loadDone = isLoadCompleted(da);
  if (da.all_dns_submitted || da.dn_docstatus >= 1) {
    return loadDone ? "is-despatched is-load-completed" : "is-despatched is-load-pending";
  }
  if (da.has_draft_dns || da.delivery_note) {
    return loadDone ? "is-draft-dn is-load-completed" : "is-draft-dn is-load-pending";
  }
  return loadDone ? "is-done is-load-completed" : "is-done is-load-pending";
}

function despatchDnButtonLabel(da) {
  if (da.delivery_note || (da.delivery_notes && da.delivery_notes.length)) return __("Open Draft DN");
  return __("Create Delivery Note");
}

/** Split Rolls: DN exists AND some rolls still unscanned (balance left on truck). */
function canSplitDespatchRolls(da) {
  if (!da) return false;
  const hasDn =
    !!(da.has_draft_dns || da.delivery_note || (da.delivery_notes && da.delivery_notes.length) || da.card_status === "Draft DN");
  if (!hasDn) return false;
  const scanned = Number(da.scanned_total || 0);
  const total = Number(da.scan_line_total || 0);
  return total > 0 && scanned < total;
}

/**
 * Link or change Clubbing Sheet on a logistics card.
 * Allowed when not yet despatched and no scans / load started (re-club mismatch fix).
 */
function canLinkDespatchClubbingSheet(da) {
  if (!da?.name) return false;
  if (da.all_dns_submitted || Number(da.dn_docstatus || 0) >= 1) return false;
  if (da.card_status === "Despatched") return false;
  if (Number(da.scanned_total || 0) > 0) return false;
  const ls = String(da.load_status || da.custom_load_status || "").toLowerCase();
  if (["running", "paused", "stopped", "complete", "completed"].includes(ls)) return false;
  // Standalone / no club: Link. Already linked but unloaded: Change.
  return true;
}

function despatchClubbingSheetButtonLabel(da) {
  const club = String(da?.clubbing_sheet || "").trim();
  if (club && !String(da?.kanban_standalone || "").trim()) {
    return __("Change Clubbing Sheet");
  }
  return __("Link Clubbing Sheet");
}

function promptClubbingSheetForBalance(opts) {
  const title = opts?.title || __("Clubbing Sheet for balance");
  const primary = opts?.primary_label || __("Continue");
  const hint =
    opts?.hint ||
    __(
      "Select the Vehicle 2 Clubbing Sheet so this card shows that vehicle number. Leave blank to link later."
    );
  return new Promise((resolve) => {
    let settled = false;
    const finish = (v) => {
      if (settled) return;
      settled = true;
      resolve(v);
    };
    const d = new frappe.ui.Dialog({
      title,
      fields: [
        {
          fieldtype: "HTML",
          fieldname: "hint",
          options:
            '<p style="margin:0 0 8px;color:#9a3412;">' +
            frappe.utils.escape_html(hint) +
            "</p>",
        },
        {
          fieldtype: "Link",
          fieldname: "clubbing_sheet",
          label: __("Clubbing Sheet"),
          options: "Clubbing Sheet",
          reqd: !!opts?.required,
          get_query: () => ({
            filters: { docstatus: ["<", 2] },
          }),
        },
      ],
      primary_action_label: primary,
      primary_action(values) {
        const club = String(values?.clubbing_sheet || "").trim();
        if (opts?.required && !club) {
          frappe.msgprint(__("Select a Clubbing Sheet."));
          return;
        }
        // finish BEFORE hide — hide() triggers on_hide and would cancel the split
        finish(club);
        d.hide();
      },
      secondary_action_label: opts?.required ? __("Cancel") : __("Skip / link later"),
      secondary_action() {
        finish(opts?.required ? null : "");
        d.hide();
      },
    });
    d.on_hide = () => {
      // Only cancel if user closed via X without choosing an action
      finish(null);
    };
    d.show();
  });
}

async function linkDespatchClubbingSheet(da) {
  if (!canLinkDespatchClubbingSheet(da) || !da?.name) return;
  const current = String(da.clubbing_sheet || "").trim();
  const isChange = !!(current && !da.kanban_standalone);
  const club = await promptClubbingSheetForBalance({
    title: isChange ? __("Change Clubbing Sheet") : __("Link Clubbing Sheet"),
    primary_label: isChange ? __("Change") : __("Link"),
    required: true,
    hint: isChange
      ? __(
          "This card is on {0}. Pick the Clubbing Sheet where the order was re-clubbed (e.g. new vehicle). Only allowed before scanning / DN.",
          [current]
        )
      : __(
          "Pick the Clubbing Sheet that has Vehicle 2. This card will show that sheet ID and vehicle."
        ),
  });
  if (!club) return;
  if (isChange && club === current) {
    frappe.show_alert({ message: __("Already on {0}", [current]), indicator: "orange" });
    return;
  }
  try {
    // Move primary + any merged linked approvals that share this card
    const names = Array.isArray(da.linked_approvals) && da.linked_approvals.length
      ? da.linked_approvals.map((n) => String(n || "").trim()).filter(Boolean)
      : [da.name];
    let lastMsg = {};
    for (const nm of names) {
      const r = await frappe.call({
        method: `${DESPATCH_API}.attach_despatch_approval_to_clubbing_sheet`,
        args: { name: nm, clubbing_sheet: club },
        freeze: true,
        freeze_message: isChange
          ? __("Changing Clubbing Sheet…")
          : __("Linking Clubbing Sheet…"),
      });
      lastMsg = r.message || {};
    }
    frappe.show_alert({
      message:
        lastMsg.message ||
        (isChange
          ? __("Moved to {0}", [club])
          : __("Linked to {0}", [club])),
      indicator: "green",
    });
    await loadDespatchCards();
  } catch (e) {
    frappe.msgprint(formatClubScanError(e));
  }
}

async function splitDespatchRolls(da) {
  if (!canSplitDespatchRolls(da) || !da?.name) return;
  const balance = Math.max((da.scan_line_total || 0) - (da.scanned_total || 0), 0);
  const club = await promptClubbingSheetForBalance({
    title: __("Split Rolls — Clubbing Sheet"),
    primary_label: __("Split Rolls"),
    required: false,
    hint: __(
      "Move {0} unscanned roll(s) to a new card. Select Vehicle 2 Clubbing Sheet now (recommended), or skip and use Link Clubbing Sheet later. Scanned rolls + DN stay on this card.",
      [String(balance)]
    ),
  });
  if (club === null) return;
  try {
    const r = await frappe.call({
      method: `${DESPATCH_API}.split_unscanned_despatch_rolls`,
      args: { name: da.name, clubbing_sheet: club || "" },
      freeze: true,
      freeze_message: __("Splitting rolls…"),
    });
    const msg = r.message || {};
    frappe.show_alert({
      message: msg.message || __("Split complete — new card {0}", [msg.new_despatch || ""]),
      indicator: "green",
    });
    await loadDespatchCards();
  } catch (e) {
    frappe.msgprint(formatClubScanError(e));
  }
}

/** Part-load truck positions require order-by-order scanning; Full Load does not. */
function clubEnforcesLoadSequence(da) {
  return (da.club_orders || []).some((o) => {
    const s = String(o.loading_sequence || "").trim().toLowerCase();
    return s.startsWith("inside") || s.startsWith("outside") || s.startsWith("center");
  });
}

/** Inside first, Center next, Outside last (ignore inverted club_load_order). */
function clubPositionLoadRank(seq) {
  const s = String(seq || "").trim().toLowerCase();
  if (!s) return 500;
  if (s.startsWith("inside")) return 10;
  if (s.startsWith("center")) {
    const m = s.match(/(\d+)/);
    const n = m ? parseInt(m[1], 10) : 1;
    return 20 + (Number.isFinite(n) && n > 0 ? n : 1);
  }
  if (s.startsWith("outside")) return 90;
  return 500;
}

function clubActiveOrder(da) {
  // Full Load: any order's roll may be scanned — no forced active order.
  if (!clubEnforcesLoadSequence(da)) return "";
  const orders = [...(da.club_orders || [])].sort(
    (a, b) =>
      clubPositionLoadRank(a.loading_sequence) - clubPositionLoadRank(b.loading_sequence) ||
      (a.club_load_order || 9999) - (b.club_load_order || 9999) ||
      String(a.party_code || "").localeCompare(String(b.party_code || ""))
  );
  for (const o of orders) {
    if ((o.scanned || 0) < (o.total || 0)) return o.party_code;
  }
  return "";
}

function clubScanPlaceholder(da) {
  const remaining = Math.max((da.scan_line_total || 0) - (da.scanned_total || 0), 0);
  if (remaining <= 0) return __("All rolls scanned");
  if (!clubEnforcesLoadSequence(da)) return __("Scan batch…");
  const pc = clubActiveOrder(da);
  return pc ? __("Scan batch for {0}…", [pc]) : __("All rolls scanned");
}

function setClubScanRef(name, el) {
  if (el) clubScanRefs[name] = el;
}

function focusClubScanInput(da) {
  nextTick(() => {
    const el = clubScanRefs[da?.name];
    if (el && typeof el.focus === "function") el.focus();
  });
}

function formatClubScanError(e) {
  if (!e) return __("Unknown error");
  if (typeof e === "string") return e;
  if (e.message && typeof e.message === "string" && e.message !== "[object Object]") {
    return e.message;
  }
  if (e._server_messages) {
    try {
      const msgs = JSON.parse(e._server_messages);
      const parts = (msgs || []).map((m) => {
        try {
          return JSON.parse(m).message;
        } catch {
          return typeof m === "string" ? m : "";
        }
      }).filter(Boolean);
      if (parts.length) return parts.join("; ");
    } catch { /* ignore */ }
  }
  if (e.exc_type) return `${e.exc_type}: ${e.message || ""}`;
  try {
    return JSON.stringify(e);
  } catch {
    return String(e);
  }
}

/** USB gun finished barcode (avoid auto-submit mid-scan like JS-/105268/). */
function looksLikeCompleteBatchBarcode(v) {
  const s = String(v || "").trim();
  if (!s || s.length < 10) return false;
  // Ends with /rollNo — typical JS-…/…/N or JS-/105268//2
  if (/\/\d+\s*$/.test(s)) return true;
  // Long enough with slash and no trailing incomplete slash-only
  if (s.includes("/") && !s.endsWith("/") && s.replace(/[^A-Za-z0-9]/g, "").length >= 8) {
    return true;
  }
  return s.length >= 14 && !s.includes("/");
}

let wrongRollAlertOpen = false;
let wrongRollBeepTimer = null;
let loadGateAlertOpen = false;

function unlockScanAudio() {
  try {
    if (window.lkScanAudio && typeof window.lkScanAudio.unlock === "function") {
      window.lkScanAudio.unlock();
    }
  } catch (e) {
    /* ignore */
  }
}

function playToneBeeps(count, frequency = 880, durationMs = 90, gapMs = 90) {
  const n = Math.max(0, Math.min(5, Math.floor(Number(count) || 0)));
  if (!n) return;
  unlockScanAudio();
  try {
    const Ctx = window.AudioContext || window.webkitAudioContext;
    if (!Ctx) throw new Error("no audio");
    const ctx = window.__lk_scan_beep_ctx || (window.__lk_scan_beep_ctx = new Ctx());
    if (ctx.state === "suspended") ctx.resume();
    const start = ctx.currentTime + 0.02;
    for (let i = 0; i < n; i += 1) {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      // Square is much louder / clearer on warehouse PCs than sine.
      osc.type = "square";
      osc.frequency.value = frequency;
      const t0 = start + i * ((durationMs + gapMs) / 1000);
      const t1 = t0 + durationMs / 1000;
      gain.gain.setValueAtTime(0.0001, t0);
      gain.gain.exponentialRampToValueAtTime(0.6, t0 + 0.015);
      gain.gain.setValueAtTime(0.6, t1 - 0.02);
      gain.gain.exponentialRampToValueAtTime(0.0001, t1);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(t0);
      osc.stop(t1 + 0.02);
    }
  } catch (e) {
    try {
      if (frappe.utils && typeof frappe.utils.play_sound === "function") {
        for (let i = 0; i < n; i += 1) {
          setTimeout(() => frappe.utils.play_sound(frequency >= 700 ? "alert" : "error"), i * (durationMs + gapMs));
        }
      }
    } catch (err) {
      /* ignore */
    }
  }
}

function playCorrectScanBeep() {
  if (window.lkScanAudio && typeof window.lkScanAudio.playCorrect === "function") {
    window.lkScanAudio.playCorrect();
    return;
  }
  playToneBeeps(1, 980, 90, 60);
}

/** Centered green scan-success toast — auto-dismiss (not Frappe bottom-right alert). */
let correctScanToastTimer = null;
function showCorrectScanPopup(message, opts = {}) {
  const text = message == null || message === "" ? __("Scanned") : String(message);
  const esc =
    frappe.utils && typeof frappe.utils.escape_html === "function"
      ? frappe.utils.escape_html
      : (v) => String(v).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  const tone = opts.tone === "orange" ? "orange" : "green";
  const bg = tone === "orange" ? "#c2410c" : "#15803d";
  const border = tone === "orange" ? "#ea580c" : "#22c55e";
  const icon = tone === "orange" ? "!" : "✓";
  document.querySelectorAll(".lk-correct-scan-toast").forEach((el) => el.remove());
  if (correctScanToastTimer) {
    clearTimeout(correctScanToastTimer);
    correctScanToastTimer = null;
  }
  const el = document.createElement("div");
  el.className = "lk-correct-scan-toast";
  el.setAttribute("role", "status");
  el.innerHTML =
    '<div class="lk-correct-scan-toast-inner" style="' +
    "background:" +
    bg +
    ";border:3px solid " +
    border +
    ';">' +
    '<div style="font-size:42px;line-height:1;font-weight:800;margin-bottom:10px;">' +
    icon +
    "</div>" +
    '<div style="font-size:22px;font-weight:800;line-height:1.25;letter-spacing:0.01em;">' +
    esc(text) +
    "</div>" +
    "</div>";
  Object.assign(el.style, {
    position: "fixed",
    inset: "0",
    zIndex: "10050",
    display: "flex",
    alignItems: "center",
    justifyContent: "center",
    pointerEvents: "none",
    background: "rgba(15, 23, 42, 0.28)",
    opacity: "0",
    transition: "opacity 0.18s ease",
  });
  const inner = el.querySelector(".lk-correct-scan-toast-inner");
  if (inner) {
    Object.assign(inner.style, {
      minWidth: "280px",
      maxWidth: "min(520px, 88vw)",
      padding: "22px 28px",
      borderRadius: "16px",
      color: "#fff",
      textAlign: "center",
      boxShadow: "0 18px 50px rgba(0,0,0,0.35)",
      transform: "scale(0.92)",
      transition: "transform 0.18s ease",
    });
  }
  document.body.appendChild(el);
  requestAnimationFrame(() => {
    el.style.opacity = "1";
    if (inner) inner.style.transform = "scale(1)";
  });
  const ms = Number(opts.durationMs) > 0 ? Number(opts.durationMs) : 1600;
  correctScanToastTimer = setTimeout(() => {
    el.style.opacity = "0";
    if (inner) inner.style.transform = "scale(0.96)";
    setTimeout(() => {
      el.remove();
      if (correctScanToastTimer) {
        clearTimeout(correctScanToastTimer);
        correctScanToastTimer = null;
      }
    }, 200);
  }, ms);
}

function playDuplicateScanBeep() {
  if (window.lkScanAudio && typeof window.lkScanAudio.playDuplicate === "function") {
    window.lkScanAudio.playDuplicate();
    return;
  }
  playToneBeeps(5, 560, 120, 90);
}

function playLoadGateBeep() {
  playToneBeeps(1, 440, 160, 60);
}

function showLoadGatePopup(da, reason) {
  if (loadGateAlertOpen) return;
  loadGateAlertOpen = true;
  playLoadGateBeep();
  const paused = reason === "paused";
  const title = paused ? __("Continue Loading") : __("Start Loading");
  const message = paused
    ? __("Loading is paused. Select Continue Loading before scanning rolls.")
    : __("Select Start Loading before scanning rolls.");
  const d = new frappe.ui.Dialog({
    title,
    fields: [{ fieldtype: "HTML", fieldname: "load_gate_html" }],
    primary_action_label: paused ? __("Continue Loading") : __("Start Loading"),
    primary_action() {
      d.hide();
      setDespatchLoad(da, paused ? "continue" : "start").then(() => focusClubScanInput(da));
    },
    secondary_action_label: __("Cancel"),
    secondary_action() {
      d.hide();
    },
  });
  d.$body.html(
    '<div style="text-align:center;padding:12px 8px;">' +
      '<div style="font-size:16px;font-weight:700;color:#9a3412;margin-bottom:8px;">' +
      frappe.utils.escape_html(message) +
      "</div></div>"
  );
  d.on_hide = () => {
    loadGateAlertOpen = false;
    clubScanInput.value = { ...clubScanInput.value, [da.name]: "" };
  };
  d.show();
}

function ensureLoadingAllowsScan(da) {
  const st = loadStatus(da);
  if (st === "running") return true;
  if (st === "paused") {
    showLoadGatePopup(da, "paused");
    return false;
  }
  showLoadGatePopup(da, "idle");
  return false;
}

function playWrongRollSirenBurst() {
  unlockScanAudio();
  try {
    if (typeof navigator !== "undefined" && navigator.vibrate) {
      navigator.vibrate([250, 120, 250, 120, 400]);
    }
  } catch (e) {
    /* ignore */
  }
  try {
    const Ctx = window.AudioContext || window.webkitAudioContext;
    if (!Ctx) throw new Error("no audio");
    const ctx = window.__lk_wrong_roll_ctx || (window.__lk_wrong_roll_ctx = new Ctx());
    if (ctx.state === "suspended") ctx.resume();
    // Heavy alternating siren burst (~1.6s), louder for shop-floor PCs
    const start = ctx.currentTime + 0.02;
    for (let i = 0; i < 8; i += 1) {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = "square";
      osc.frequency.value = i % 2 === 0 ? 980 : 380;
      const t0 = start + i * 0.2;
      const t1 = t0 + 0.16;
      gain.gain.setValueAtTime(0.0001, t0);
      gain.gain.exponentialRampToValueAtTime(0.65, t0 + 0.015);
      gain.gain.setValueAtTime(0.65, t1 - 0.025);
      gain.gain.exponentialRampToValueAtTime(0.0001, t1);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(t0);
      osc.stop(t1 + 0.04);
    }
  } catch (e) {
    try {
      if (frappe.utils && typeof frappe.utils.play_sound === "function") {
        frappe.utils.play_sound("error");
        setTimeout(() => frappe.utils.play_sound("error"), 280);
        setTimeout(() => frappe.utils.play_sound("alert"), 560);
      }
    } catch (err) {
      /* ignore */
    }
  }
}

function startWrongRollBeep() {
  if (window.lkScanAudio && typeof window.lkScanAudio.startWrong === "function") {
    window.lkScanAudio.startWrong();
    return;
  }
  stopWrongRollBeep();
  playWrongRollSirenBurst();
  // Keep beeping until the operator presses Yes/No
  wrongRollBeepTimer = setInterval(playWrongRollSirenBurst, 1200);
}

function stopWrongRollBeep() {
  if (window.lkScanAudio && typeof window.lkScanAudio.stopWrong === "function") {
    window.lkScanAudio.stopWrong();
  }
  if (wrongRollBeepTimer) {
    clearInterval(wrongRollBeepTimer);
    wrongRollBeepTimer = null;
  }
  try {
    if (typeof navigator !== "undefined" && navigator.vibrate) navigator.vibrate(0);
  } catch (e) {
    /* ignore */
  }
}

function showWrongRollPopup(da, barcode, detailMessage) {
  if (wrongRollAlertOpen) return;
  wrongRollAlertOpen = true;
  startWrongRollBeep();
  const esc = (v) => frappe.utils.escape_html(v == null ? "" : String(v));
  const d = new frappe.ui.Dialog({
    title: __("Wrong Roll"),
    fields: [{ fieldtype: "HTML", fieldname: "wrong_roll_html" }],
    primary_action_label: __("OK"),
    primary_action() {
      d.hide();
    },
  });
  d.$body.html(
    '<div style="text-align:center;padding:14px 10px;">' +
      '<div style="font-size:40px;line-height:1;">⛔</div>' +
      '<div style="font-size:20px;font-weight:800;color:#b91c1c;margin:10px 0 6px;">' +
      esc(__("The roll you have scanned is wrong")) +
      "</div>" +
      (barcode
        ? '<div style="font-size:15px;font-weight:700;">' + esc(barcode) + "</div>"
        : "") +
      (detailMessage
        ? '<div style="font-size:13px;color:#64748b;margin-top:10px;line-height:1.35;">' +
          esc(detailMessage) +
          "</div>"
        : "") +
      "</div>"
  );
  d.on_hide = () => {
    stopWrongRollBeep();
    wrongRollAlertOpen = false;
    clubScanInput.value = { ...clubScanInput.value, [da.name]: "" };
    focusClubScanInput(da);
  };
  d.show();
}

function clubScanApprovalNames(da) {
  const linked = Array.isArray(da?.linked_approvals)
    ? da.linked_approvals.map((n) => String(n || "").trim()).filter(Boolean)
    : [];
  const primary = String(da?.name || "").trim();
  const names = [];
  for (const n of [...linked, primary]) {
    if (n && !names.includes(n)) names.push(n);
  }
  return names.length ? names : primary ? [primary] : [];
}

function clubScanMsgSkipToNextApproval(msg) {
  if (!msg) return false;
  if (msg.already_complete) return true;
  const text = String(msg.message || "").toLowerCase();
  // Roll belongs to another linked DA on this club card — try the next approval.
  if (msg.wrong_roll && text.includes("not on this despatch")) return true;
  return false;
}

async function submitClubScan(da, forcedBarcode) {
  if (wrongRollAlertOpen || loadGateAlertOpen) {
    return;
  }
  if (!da?.name) return;
  const bc = normalizeScanBarcode(forcedBarcode || clubScanInput.value[da.name] || "");
  if (!bc) {
    openClubBarcodeScanner(da);
    return;
  }
  clearTimeout(clubScanTypedTimers[da.name]);
  clubScanTypedTimers[da.name] = null;
  // Clear immediately so gun Enter + timer cannot double-submit.
  clubScanInput.value = { ...clubScanInput.value, [da.name]: "" };
  if (!beginKanbanScan(bc)) return;
  if (!ensureLoadingAllowsScan(da)) {
    endKanbanScan();
    return;
  }
  try {
    const names = clubScanApprovalNames(da);
    let msg = {};
    let matchedName = da.name;
    for (const name of names) {
      const r = await frappe.call({
        method: `${DESPATCH_API}.record_despatch_club_scan`,
        args: { name, barcode: bc },
      });
      msg = r.message || {};
      matchedName = name;
      if (clubScanMsgSkipToNextApproval(msg)) {
        continue;
      }
      break;
    }
    if (msg.wrong_roll) {
      showWrongRollPopup(da, msg.batch_no || bc, msg.message);
      return;
    }
    if (msg.ask_unscan && msg.batch_no) {
      playDuplicateScanBeep();
      const batch = msg.batch_no;
      const unscanName = matchedName || da.name;
      frappe.confirm(
        __("Remove {0} rolls?", [batch]),
        async () => {
          await frappe.call({
            method: `${DESPATCH_API}.record_despatch_club_scan`,
            args: { name: unscanName, barcode: batch, confirm_unscan: 1 },
          });
          frappe.show_alert({
            message: __("Scanned qty for {0} set to 0", [batch]),
            indicator: "orange",
          });
          await loadDespatchCards();
          focusClubScanInput(da);
        },
        () => focusClubScanInput(da)
      );
      return;
    }
    if (msg.already_complete) {
      frappe.show_alert({
        message: msg.message || __("All rolls already scanned."),
        indicator: "green",
      });
      await loadDespatchCards();
      focusClubScanInput(da);
      return;
    }
    if (msg.duplicate) {
      playDuplicateScanBeep();
    } else {
      playCorrectScanBeep();
    }
    showCorrectScanPopup(msg.message || __("Scanned"), {
      tone: msg.duplicate ? "orange" : "green",
    });
    await loadDespatchCards();
    focusClubScanInput(da);
  } catch (e) {
    showWrongRollPopup(da, bc);
  } finally {
    endKanbanScan();
  }
}

function onClubScanTyped(da, ev) {
  const raw = ev?.target?.value || "";
  const v = normalizeScanBarcode(raw);
  clubScanInput.value = { ...clubScanInput.value, [da.name]: raw };
  // Slow fallback only if gun does not send Enter.
  if (!v) return;
  clearTimeout(clubScanTypedTimers[da.name]);
  clubScanTypedTimers[da.name] = setTimeout(() => {
    const cur = normalizeScanBarcode(clubScanInput.value[da.name] || "");
    if (cur && cur === v && looksLikeCompleteBatchBarcode(cur)) {
      submitClubScan(da, cur);
    }
  }, SCAN_TIMER_FALLBACK_MS);
}

function onClubScanEnter(da) {
  if (!da?.name) return;
  clearTimeout(clubScanTypedTimers[da.name]);
  clubScanTypedTimers[da.name] = null;
  submitClubScan(da);
}

function openClubBarcodeScanner(da) {
  if (!ensureLoadingAllowsScan(da)) {
    return;
  }
  // Same engine as Delivery Note "Scan QRCode" (html5-qrcode via frappe.ui.Scanner)
  if (typeof frappe.ui.Scanner !== "function") {
    frappe.msgprint(__("Scanner not loaded. Hard-refresh the page, or use the USB barcode gun in the scan box."));
    focusClubScanInput(da);
    return;
  }
  try {
    // eslint-disable-next-line no-new
    new frappe.ui.Scanner({
      dialog: true,
      multiple: true,
      on_scan(data) {
        const code = String(data?.decodedText || data?.result?.text || data || "").trim();
        if (code) {
          submitClubScan(da, code);
        }
      },
    });
  } catch (e) {
    frappe.msgprint(formatClubScanError(e) || __("Could not open camera scanner."));
    focusClubScanInput(da);
  }
}

function clubDnList(da) {
  const out = [];
  const seen = new Set();
  const push = (dn) => {
    const n = String(dn || "").trim();
    if (n && !seen.has(n)) {
      seen.add(n);
      out.push(n);
    }
  };
  (Array.isArray(da?.delivery_notes) ? da.delivery_notes : []).forEach(push);
  push(da?.delivery_note);
  return out;
}

function cardAttachKey(da) {
  const club = String(da?.clubbing_sheet || "").trim();
  if (club) return `club::${club}`;
  return `da::${String(da?.name || "").trim()}`;
}

function cardAttachments(da) {
  return cardAttachmentsByKey.value[cardAttachKey(da)] || [];
}

async function loadCardAttachments(da) {
  if (!da?.name && !da?.clubbing_sheet) return;
  const key = cardAttachKey(da);
  try {
    const r = await frappe.call({
      method: `${DESPATCH_API}.get_despatch_card_attachments`,
      args: {
        name: da.name,
        clubbing_sheet: da.clubbing_sheet || "",
      },
    });
    const list = (r.message && r.message.attachments) || [];
    cardAttachmentsByKey.value = { ...cardAttachmentsByKey.value, [key]: list };
  } catch (e) {
    /* leave existing list */
  }
}

function prefetchCardAttachments(cards) {
  const seen = new Set();
  (cards || []).forEach((card) => {
    ["approved_approvals", "approved_ready_dn", "pending_approvals", "despatched_approvals"].forEach((bucket) => {
      (card[bucket] || []).forEach((da) => {
        const key = cardAttachKey(da);
        if (!key || seen.has(key)) return;
        seen.add(key);
        loadCardAttachments(da);
      });
    });
  });
}

function addCardAttachment(da) {
  if (!da?.name && !da?.clubbing_sheet) return;
  const club = String(da.clubbing_sheet || "").trim();
  const doctype = club ? "Clubbing Sheet" : "Despatch Approval";
  const docname = club || da.name;
  new frappe.ui.FileUploader({
    doctype,
    docname,
    folder: "Home/Attachments",
    make_attachments_public: false,
    restrictions: {
      max_file_size: 25 * 1024 * 1024,
    },
    on_success() {
      frappe.show_alert({ message: __("Attachment added"), indicator: "green" });
      loadCardAttachments(da);
    },
  });
}

async function removeCardAttachment(da, file) {
  if (!file?.name) return;
  frappe.confirm(__("Remove attachment {0}?", [file.file_name || file.name]), async () => {
    try {
      await frappe.call({
        method: `${DESPATCH_API}.delete_despatch_card_attachment`,
        args: {
          file_name: file.name,
          name: da.name,
          clubbing_sheet: da.clubbing_sheet || "",
        },
        freeze: true,
        freeze_message: __("Removing…"),
      });
      frappe.show_alert({ message: __("Attachment removed"), indicator: "green" });
      await loadCardAttachments(da);
    } catch (e) {
      frappe.msgprint(formatClubScanError(e) || __("Could not remove attachment."));
    }
  });
}

function clubDnsCount(da) {
  return clubDnList(da).length;
}

function clubOrderCount(da) {
  const fromOrders = (da?.club_orders || [])
    .map((o) => String(o?.party_code || "").trim())
    .filter(Boolean);
  if (fromOrders.length) return new Set(fromOrders).size;
  const fromLabel = String(da?.order_codes_label || "")
    .split(",")
    .map((x) => x.trim())
    .filter(Boolean);
  if (fromLabel.length) return new Set(fromLabel).size;
  return 0;
}

/** True when this card still needs at least one draft DN (one per order code). */
function clubNeedsMoreDns(da) {
  if (!da || Number(da.dn_docstatus || 0) >= 1) return false;
  if (da.all_dns_submitted) return false;
  const dns = clubDnsCount(da);
  const orders = clubOrderCount(da);
  if (orders > 1) return dns < orders;
  return dns === 0;
}

async function createClubDraftDns(da) {
  try {
    const linked = clubScanApprovalNames(da);
    const r = await frappe.call({
      method: `${DESPATCH_API}.create_draft_delivery_notes_from_despatch`,
      args: {
        name: da.name,
        // One DN per order: create for every linked DA on the club card.
        approval_names: linked.length ? linked : [da.name],
      },
      freeze: true,
      freeze_message: __("Creating Delivery Notes…"),
    });
    const notes = r.message?.delivery_notes || [];
    frappe.show_alert({
      message: __("Created {0} draft DN(s)", [String(notes.length)]),
      indicator: "green",
    });
    await loadDespatchCards();
  } catch (e) {
    frappe.msgprint(formatClubScanError(e));
  }
}

function openDnForm(dn) {
  if (dn) frappe.set_route("Form", "Delivery Note", dn);
}

async function deleteClubDraftDn(da, dn) {
  if (!dn || !da?.name) return;
  frappe.confirm(
    __("Delete draft DN {0} only for this Despatch Approval? Other DNs for this club are not affected.", [dn]),
    async () => {
      try {
        await frappe.call({
          method: `${DESPATCH_API}.delete_draft_delivery_note`,
          args: { delivery_note: dn, despatch_approval: da.name },
          freeze: true,
          freeze_message: __("Deleting Delivery Note…"),
        });
        frappe.show_alert({ message: __("Deleted {0}", [dn]), indicator: "green" });
        await loadDespatchCards();
      } catch (e) {
        frappe.msgprint(formatClubScanError(e));
      }
    }
  );
}

function todayYmd() {
  try {
    return frappe.datetime.get_today();
  } catch (e) {
    return new Date().toISOString().slice(0, 10);
  }
}

async function moveDespatchToDate(da, laneDate) {
  if (!da?.name || !laneDate || laneDate === da.despatch_date) return;
  try {
    await frappe.call({
      method: `${DESPATCH_API}.move_despatch_approval_to_date`,
      args: { name: da.name, lane_date: laneDate },
      freeze: true,
      freeze_message: __("Moving despatch date…"),
    });
    frappe.show_alert({ message: __("Moved to {0}", [laneDate]), indicator: "green" });
    await loadDespatchCards();
  } catch (e) {
    frappe.msgprint(formatClubScanError(e));
  }
}

async function moveTransferToDate(ste, laneDate) {
  const ymd = String(laneDate || "").slice(0, 10);
  const cur = String(ste?.transfer_date || "").slice(0, 10);
  if (!ste?.name || !ymd || ymd === cur) return;
  try {
    await frappe.call({
      method: `${API}.move_transfer_ste_to_date`,
      args: {
        stock_entry: ste.name,
        approval: ste.approval || "",
        lane_date: ymd,
      },
      freeze: true,
      freeze_message: __("Moving transfer date…"),
    });
    frappe.show_alert({ message: __("Moved to {0}", [ymd]), indicator: "green" });
    await loadCards();
  } catch (e) {
    frappe.msgprint(formatClubScanError(e));
  }
}

async function openDeliveryNote(da) {
  if (!da?.name) return;
  const first = (da.delivery_notes && da.delivery_notes[0]) || da.delivery_note;
  if (first) {
    frappe.set_route("Form", "Delivery Note", first);
    return;
  }
  // No DN yet — create draft(s) from scanned rolls, then open the form.
  // (Old path called prepare_* then routed to DN List, which looked like a no-op redirect.)
  try {
    const linked = clubScanApprovalNames(da);
    const r = await frappe.call({
      method: `${DESPATCH_API}.create_draft_delivery_notes_from_despatch`,
      args: {
        name: da.name,
        approval_names: linked.length ? linked : [da.name],
      },
      freeze: true,
      freeze_message: __("Creating Delivery Note…"),
    });
    const notes = r.message?.delivery_notes || [];
    if (!notes.length) {
      frappe.msgprint(__("Could not create Delivery Note. Scan at least one roll first."));
      return;
    }
    frappe.show_alert({
      message: __("Created {0} draft DN(s)", [String(notes.length)]),
      indicator: "green",
    });
    await loadDespatchCards();
    frappe.set_route("Form", "Delivery Note", notes[0]);
  } catch (e) {
    frappe.msgprint(formatClubScanError(e));
  }
}

function onDespatchSubmitted() {
  loadDespatchCards();
}

function reloadBoard() {
  if (mode.value === "despatch") loadDespatchCards();
  else loadCards();
}

watch(fromCompany, reloadBoard);
watch(toCompany, reloadBoard);
watch([viewScope, filterDate, filterWeek, filterMonth, filterOrderCode, filterClubbingSheet], reloadBoard);

onMounted(async () => {
  unlockScanAudio();
  await loadLkBoardAccess();
  initWeekMonth();
  requestAnimationFrame(() => {
    mounted.value = true;
    setTimeout(() => {
      gateOpen.value = true;
    }, 120);
  });
  loadCompanies();
  loadCards();
  loadClockTimer = window.setInterval(() => {
    loadClockNow.value = Date.now();
  }, 1000);
  refreshTimer = window.setInterval(() => {
    if (showDialog.value || showDespatchDialog.value) return;
    if (despatchSortableBusy.value) return;
    if (mode.value === "despatch") loadDespatchCards();
    else loadCards();
  }, 60000);
});

onUnmounted(() => {
  destroyDespatchSortables();
  if (refreshTimer) {
    window.clearInterval(refreshTimer);
    refreshTimer = null;
  }
  if (loadClockTimer) {
    window.clearInterval(loadClockTimer);
    loadClockTimer = null;
  }
});

watch([despatchArrangementLocked, approvedArrangementLocked, mode], () => {
  if (mode.value === "despatch") initDespatchSortables();
});
</script>

<style scoped>
.lk-container {
  position: relative;
  padding: 20px 24px 32px;
  font-family: system-ui, sans-serif;
  background: linear-gradient(160deg, #f0f9ff 0%, #f8fafc 45%, #f1f5f9 100%);
  min-height: calc(100vh - 80px);
  opacity: 0;
  transform: translateY(10px);
  transition: opacity 0.45s ease, transform 0.45s ease;
  overflow: hidden;
}
.lk-container.lk-mounted {
  opacity: 1;
  transform: none;
}
.lk-gate {
  position: fixed;
  top: 0;
  bottom: 0;
  width: 48vw;
  background: linear-gradient(90deg, #042f49 0%, #0c4a6e 40%, #0369a1 100%);
  z-index: 9998;
  pointer-events: none;
  display: flex;
  align-items: center;
  justify-content: center;
  transition:
    transform 0.85s cubic-bezier(0.22, 1, 0.36, 1),
    opacity 0.6s ease;
  box-shadow: 0 0 40px rgba(3, 105, 161, 0.45);
}
.lk-gate-label {
  color: rgba(255, 255, 255, 0.35);
  font-size: 11px;
  font-weight: 800;
  letter-spacing: 0.2em;
}
.lk-gate-left {
  left: 0;
  transform-origin: left center;
}
.lk-gate-right {
  right: 0;
  transform-origin: right center;
  background: linear-gradient(270deg, #042f49 0%, #0c4a6e 40%, #0369a1 100%);
}
.lk-container:not(.lk-gate-open) .lk-gate-left {
  transform: translateX(0);
  opacity: 1;
}
.lk-container:not(.lk-gate-open) .lk-gate-right {
  transform: translateX(0);
  opacity: 1;
}
.lk-container.lk-gate-open .lk-gate-left {
  transform: translateX(-102%);
  opacity: 0.6;
}
.lk-container.lk-gate-open .lk-gate-right {
  transform: translateX(102%);
  opacity: 0.6;
}
.lk-hero {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 16px 24px;
  margin-bottom: 16px;
  padding: 20px 24px;
  background: linear-gradient(135deg, #0c4a6e 0%, #0369a1 55%, #0ea5e9 100%);
  border-radius: 16px;
  color: #ffffff;
  box-shadow: 0 8px 24px rgba(3, 105, 161, 0.25);
  position: relative;
  z-index: 1;
  overflow: hidden;
}
.lk-title {
  margin: 0;
  font-size: 28px;
  font-weight: 800;
  color: #ffffff;
}
.lk-subtitle {
  margin: 6px 0 0;
  color: rgba(255, 255, 255, 0.92);
  font-size: 13px;
  font-weight: 600;
}
.lk-hero-text {
  flex: 1;
  min-width: 180px;
}
.lk-scene-transfer {
  display: flex;
  align-items: flex-end;
  gap: 4px;
  width: 260px;
  min-height: 48px;
}
.lk-site {
  font-size: 24px;
  line-height: 1;
  opacity: 0.95;
  flex-shrink: 0;
}
.lk-road-transfer {
  position: relative;
  flex: 1;
  height: 36px;
  border-bottom: 3px dashed rgba(255, 255, 255, 0.55);
}
.lk-truck-transfer {
  position: absolute;
  bottom: 8px;
  left: 0;
  font-size: 24px;
  line-height: 1;
  transform: scaleX(-1);
  animation: lk-transfer-end-to-end 5s linear infinite;
}
@keyframes lk-transfer-end-to-end {
  0% {
    left: 0;
    transform: scaleX(-1);
  }
  48% {
    left: calc(100% - 28px);
    transform: scaleX(-1);
  }
  50% {
    left: calc(100% - 28px);
    transform: scaleX(1);
  }
  98% {
    left: 0;
    transform: scaleX(1);
  }
  100% {
    left: 0;
    transform: scaleX(-1);
  }
}
.lk-scene-despatch {
  position: relative;
  width: 220px;
  height: 44px;
  flex-shrink: 0;
}
.lk-road-despatch {
  position: absolute;
  bottom: 6px;
  left: 0;
  right: 40px;
  height: 4px;
  background: rgba(255, 255, 255, 0.45);
  border-radius: 2px;
}
.lk-truck-despatch {
  position: absolute;
  bottom: 10px;
  left: 0;
  font-size: 24px;
  /* Emoji truck faces left by default — flip so it runs toward customer (right). */
  transform: scaleX(-1);
  animation: lk-despatch-to-customer 4s ease-in-out infinite;
}
.lk-customer {
  position: absolute;
  bottom: 8px;
  right: 0;
  font-size: 26px;
}
@keyframes lk-despatch-to-customer {
  0% {
    left: 0;
    transform: scaleX(1);
  }
  92% {
    left: calc(100% - 36px);
    transform: scaleX(1);
  }
  100% {
    left: calc(100% - 36px);
    transform: scaleX(1);
  }
}
.lk-toggle {
  display: flex;
  border-radius: 10px;
  overflow: hidden;
  border: 1px solid rgba(255, 255, 255, 0.35);
  z-index: 1;
}
.lk-toggle button {
  padding: 10px 20px;
  border: none;
  background: rgba(255, 255, 255, 0.15);
  color: #fff;
  cursor: pointer;
  font-weight: 600;
  font-size: 13px;
}
.lk-toggle button.active {
  background: #fff;
  color: #0369a1;
}
.lk-filters {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  align-items: center;
  margin-bottom: 14px;
  padding: 12px 14px;
  background: #fff;
  border: 1px solid #e2e8f0;
  border-radius: 10px;
  position: relative;
  z-index: 1;
}
.lk-filters label {
  font-size: 11px;
  font-weight: 700;
  color: #64748b;
  text-transform: uppercase;
}
.lk-toolbar {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  align-items: center;
  margin-bottom: 20px;
  position: relative;
  z-index: 1;
}
.lk-toolbar label {
  font-size: 12px;
  font-weight: 700;
  color: #475569;
}
.lk-select {
  min-width: 260px;
  padding: 8px 10px;
  border-radius: 8px;
  border: 1px solid #cbd5e1;
}
.lk-select-sm {
  min-width: 150px;
}
.lk-input-date,
.lk-input-text {
  padding: 7px 10px;
  border-radius: 8px;
  border: 1px solid #cbd5e1;
  font-size: 13px;
}
.lk-input-text {
  min-width: 140px;
}
.lk-link-btn {
  margin-left: auto;
  background: #fff;
  border: 1px solid #0ea5e9;
  color: #0369a1;
  padding: 8px 14px;
  border-radius: 8px;
  font-weight: 600;
  cursor: pointer;
}
.lk-hint,
.lk-no-history {
  color: #64748b;
  padding: 16px;
  text-align: center;
  font-size: 13px;
}
.lk-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(300px, 1fr));
  gap: 16px;
  position: relative;
  z-index: 1;
}
.lk-mode-despatch .lk-grid,
.lk-mode-transfer .lk-grid {
  /* Full-width company rows so Pending | Completed can split equally */
  grid-template-columns: 1fr;
}
.lk-mode-despatch .lk-card,
.lk-mode-transfer .lk-card {
  max-width: 480px;
}
.lk-card-wrap {
  opacity: 0;
  animation: lk-card-in 0.45s ease forwards;
  display: flex;
  flex-direction: column;
  gap: 10px;
}
@keyframes lk-card-in {
  to {
    opacity: 1;
    transform: none;
  }
}
.lk-card {
  text-align: left;
  border: 1px solid #e2e8f0;
  border-radius: 14px;
  padding: 20px 18px;
  cursor: pointer;
  background: #fff;
  width: 100%;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.lk-card:hover {
  border-color: #0ea5e9;
  box-shadow: 0 8px 20px rgba(14, 165, 233, 0.12);
}
.lk-card-icon {
  font-size: 28px;
}
.lk-card-title {
  font-size: 17px;
  font-weight: 800;
  color: #0f172a;
  line-height: 1.25;
}
.lk-card-cta {
  font-size: 13px;
  font-weight: 700;
  color: #0284c7;
  margin-top: 4px;
}
.lk-history-panel {
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  border-radius: 12px;
  padding: 12px;
}
.lk-history-head {
  font-size: 11px;
  font-weight: 800;
  text-transform: uppercase;
  color: #475569;
  margin-bottom: 10px;
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.lk-history-hint {
  font-size: 10px;
  font-weight: 600;
  text-transform: none;
  color: #94a3b8;
}
.lk-history-head-arrange {
  gap: 6px;
}
.lk-arrange-btns {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 6px;
}
.lk-arrange-btn {
  font-size: 11px;
  font-weight: 700;
  padding: 7px 14px;
  border-radius: 999px;
  border: none;
  cursor: pointer;
  box-shadow: 0 2px 8px rgba(15, 23, 42, 0.12);
  transition: transform 0.12s ease, box-shadow 0.12s ease;
}
.lk-arrange-btn:hover {
  transform: translateY(-1px);
  box-shadow: 0 4px 14px rgba(15, 23, 42, 0.18);
}
.lk-arrange-btn-lock {
  background: linear-gradient(135deg, #f8fafc 0%, #e2e8f0 100%);
  color: #334155;
  border: 1px solid #cbd5e1;
}
.lk-arrange-btn-save {
  background: linear-gradient(135deg, #22c55e 0%, #16a34a 100%);
  color: #fff;
}
.lk-arrange-btn-restore {
  background: linear-gradient(135deg, #38bdf8 0%, #0ea5e9 100%);
  color: #fff;
}
.lk-history-chip.is-pending.is-draggable,
.lk-da-card .lk-drag-grip-approved {
  cursor: grab;
}
.lk-approved-sort-list {
  gap: 10px;
}
.lk-sort-ghost {
  opacity: 0.45;
  background: #e0f2fe !important;
  border: 2px dashed #0ea5e9 !important;
}
.lk-drag-grip-approved {
  margin-right: 4px;
  flex-shrink: 0;
}
.lk-history-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.lk-history-chip {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  width: 100%;
  border-radius: 10px;
  padding: 12px 12px;
  cursor: pointer;
  border: 1px solid #e2e8f0;
  background: #fff;
  text-align: left;
  transition: box-shadow 0.15s ease, border-color 0.15s ease;
}
.lk-history-chip.is-draggable {
  cursor: grab;
}
.lk-history-chip.is-drag-over {
  border-color: #0ea5e9;
  box-shadow: 0 0 0 2px rgba(14, 165, 233, 0.25);
}
.lk-history-chip.is-draft {
  border-color: #fcd34d;
  background: #fffbeb;
}
.lk-history-chip.is-done {
  border-color: #86efac;
  background: #f0fdf4;
}
.lk-drag-grip {
  font-size: 14px;
  color: #94a3b8;
  line-height: 1;
  padding-top: 2px;
  user-select: none;
}
.lk-history-badge {
  font-size: 10px;
  font-weight: 800;
  padding: 3px 8px;
  border-radius: 6px;
  color: #fff;
  flex-shrink: 0;
}
.lk-history-chip.is-draft .lk-history-badge {
  background: #f59e0b;
}
.lk-history-chip.is-done .lk-history-badge {
  background: #16a34a;
}
.lk-history-main {
  flex: 1;
  min-width: 0;
}
.lk-history-ste {
  font-size: 14px;
  font-weight: 800;
  font-family: ui-monospace, monospace;
  color: #0f172a;
  display: block;
}
.lk-history-meta {
  font-size: 13px;
  color: #475569;
  display: block;
  margin-top: 4px;
  line-height: 1.35;
}
.lk-history-chip.is-pending .lk-history-badge {
  background: #ea580c;
}
.lk-history-chip.is-despatched .lk-history-badge {
  background: #0369a1;
}
.lk-history-chip.is-despatched {
  border-color: #bae6fd;
  background: #f0f9ff;
}
.lk-da-card {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 12px 14px;
  border-radius: 10px;
  border: 1px solid #bbf7d0;
  background: #f0fdf4;
  cursor: pointer;
  width: 100%;
  max-width: 100%;
  box-sizing: border-box;
  overflow: hidden;
}
.lk-da-card.is-draft-dn {
  border-color: #fde68a;
  background: #fffbeb;
}
.lk-da-card.is-despatched {
  border-color: #bae6fd;
  background: #f0f9ff;
}
.lk-da-top {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.lk-da-badge {
  font-size: 10px;
  font-weight: 800;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  padding: 3px 8px;
  border-radius: 6px;
  background: #16a34a;
  color: #fff;
}
.lk-da-badge-fg-gap {
  background: #b45309 !important;
  color: #fff !important;
}
.lk-da-card.is-draft-dn .lk-da-badge {
  background: #d97706;
}
.lk-da-card.is-despatched .lk-da-badge {
  background: #0369a1;
}
.lk-da-id {
  font-size: 12px;
  font-weight: 700;
  font-family: ui-monospace, monospace;
  color: #334155;
}
.lk-load-clock {
  margin-left: 6px;
  font-family: ui-monospace, monospace;
  font-size: 13px;
  font-weight: 800;
  color: #14532d;
  background: #dcfce7;
  border: 1px solid #86efac;
  border-radius: 6px;
  padding: 2px 8px;
  letter-spacing: 0.03em;
}
.lk-load-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin: 2px 0 6px;
}
.lk-load-btn {
  border: none;
  border-radius: 8px;
  padding: 4px 8px;
  font-size: 11px;
  font-weight: 700;
  color: #fff;
  cursor: pointer;
}
.lk-load-btn-start { background: #16a34a; }
.lk-load-btn-pause { background: #d97706; }
.lk-load-btn-continue { background: #0284c7; }
.lk-load-btn-stop { background: #dc2626; }
.lk-load-btn:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}
.lk-transfer-card-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.lk-transfer-ste-card {
  cursor: default;
}
.lk-transfer-ste-card.is-drag-over {
  outline: 2px dashed #0284c7;
}
.lk-da-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 8px;
}
.lk-dn-btn-muted {
  background: #64748b !important;
}
.lk-da-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px 14px;
}
.lk-da-row {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}
.lk-da-label {
  font-size: 10px;
  font-weight: 700;
  text-transform: uppercase;
  color: #64748b;
  letter-spacing: 0.03em;
}
.lk-da-val {
  font-size: 13px;
  font-weight: 600;
  color: #0f172a;
  word-break: break-word;
}
.lk-da-remarks {
  grid-column: 1 / -1;
}
.lk-da-remarks-val {
  white-space: pre-wrap;
  font-weight: 500;
  color: #334155;
}
.lk-dn-btn {
  align-self: flex-start;
  flex-shrink: 0;
  padding: 8px 14px;
  border-radius: 8px;
  border: none;
  background: #16a34a;
  color: #fff;
  font-size: 12px;
  font-weight: 700;
  cursor: pointer;
}
.lk-dn-btn:hover {
  background: #15803d;
}
.lk-dn-btn-done {
  background: #0369a1;
}
.lk-dn-btn-done:hover {
  background: #075985;
}
.lk-dn-btn-split {
  background: #c2410c !important;
  border-color: #9a3412 !important;
  color: #fff !important;
}
.lk-dn-btn-split:hover {
  background: #9a3412 !important;
}
.lk-da-card.is-club {
  border-color: #0ea5e9;
  background: linear-gradient(180deg, #f0f9ff 0%, #fff 48%);
}
.lk-approved-split-panel {
  width: 100%;
}
.lk-approved-columns {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 14px;
  width: 100%;
  align-items: start;
}
.lk-approved-col {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.lk-approved-col-title {
  font-size: 12px;
  font-weight: 800;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  padding: 6px 10px;
  border-radius: 8px;
}
.lk-approved-col.is-pending .lk-approved-col-title {
  background: #ffedd5;
  color: #9a3412;
}
.lk-approved-col.is-completed .lk-approved-col-title {
  background: #dcfce7;
  color: #166534;
}
.lk-approved-col .lk-history-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
  min-height: 48px;
}
.lk-da-card.is-load-pending {
  background: #fff7ed !important;
  border-color: #fdba74 !important;
}
.lk-da-card.is-load-completed {
  background: #f0fdf4 !important;
  border-color: #86efac !important;
}
.lk-da-card.is-club.is-load-pending {
  background: linear-gradient(180deg, #ffedd5 0%, #fff7ed 48%) !important;
}
.lk-da-card.is-club.is-load-completed {
  background: linear-gradient(180deg, #dcfce7 0%, #f0fdf4 48%) !important;
}
.lk-da-split-box {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 0;
  margin: 0 0 10px;
  border: 1px solid #cbd5e1;
  border-radius: 8px;
  overflow: hidden;
  background: #fff;
}
.lk-da-split-cell {
  padding: 8px 10px;
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}
.lk-da-split-cell + .lk-da-split-cell {
  border-left: 1px solid #cbd5e1;
}
.lk-da-split-cell .lk-da-label {
  font-size: 10px;
}
.lk-da-split-cell .lk-da-val {
  font-size: 18px;
  font-weight: 800;
  line-height: 1.2;
}
@media (max-width: 1100px) {
  .lk-approved-columns {
    grid-template-columns: 1fr;
  }
}
.lk-club-orders {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin: 8px 0;
}
.lk-club-order {
  display: grid;
  grid-template-columns: 90px 1fr auto;
  gap: 8px;
  align-items: center;
  padding: 6px 8px;
  border-radius: 8px;
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  font-size: 12px;
}
.lk-club-order.is-active {
  border-color: #0ea5e9;
  background: #e0f2fe;
  font-weight: 700;
}
.lk-club-order.is-done {
  opacity: 0.75;
  background: #ecfdf5;
  border-color: #86efac;
}
.lk-club-seq {
  color: #0369a1;
  font-weight: 700;
}
.lk-club-scan {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin: 8px 0;
  align-items: stretch;
  width: 100%;
  max-width: 100%;
  box-sizing: border-box;
  min-width: 0;
}
.lk-club-scan-hint {
  font-size: 11px;
  color: #64748b;
  margin: -2px 0 8px;
}
.lk-dn-btn-cam {
  background: #0ea5e9 !important;
  border-color: #0284c7 !important;
}
.lk-dn-btn-scan {
  background: #0f172a !important;
  border-color: #0f172a !important;
  color: #fff !important;
  font-weight: 700;
  flex: 0 1 auto;
  min-width: 0;
  white-space: nowrap;
}
.lk-club-scan-input {
  flex: 1 1 160px;
  min-width: 0;
  max-width: 100%;
  box-sizing: border-box;
}
.lk-dn-btn-scan {
  background: #0284c7;
}
.lk-dn-btn:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}
.lk-club-actions {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-top: 8px;
  width: 100%;
  min-width: 0;
}
.lk-club-actions .lk-dn-btn {
  align-self: stretch;
  width: 100%;
  text-align: center;
  box-sizing: border-box;
}
.lk-club-dn-list {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.lk-club-dn-item {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  background: #f0f9ff;
  border-radius: 4px;
  padding: 0 4px;
}
.lk-club-dn-link {
  font-size: 11px;
  font-weight: 600;
  color: #0369a1;
}
.lk-club-dn-del {
  border: none;
  background: transparent;
  color: #b91c1c;
  font-size: 14px;
  font-weight: 700;
  line-height: 1;
  cursor: pointer;
  padding: 0 2px;
}
.lk-attach {
  margin-top: 10px;
  padding-top: 8px;
  border-top: 1px dashed #94a3b8;
  width: 100%;
  min-width: 0;
  box-sizing: border-box;
}
.lk-attach-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 6px;
}
.lk-attach-add {
  border: 1px solid #0369a1;
  background: #e0f2fe;
  color: #0369a1;
  font-size: 11px;
  font-weight: 700;
  border-radius: 5px;
  padding: 3px 8px;
  cursor: pointer;
  line-height: 1.2;
}
.lk-attach-add:hover {
  background: #bae6fd;
}
.lk-attach-list {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.lk-attach-item {
  display: flex;
  align-items: center;
  gap: 6px;
  background: #f8fafc;
  border: 1px solid #cbd5e1;
  border-radius: 5px;
  padding: 4px 6px;
  text-decoration: none;
  color: #0f172a;
}
.lk-attach-item:hover {
  border-color: #0284c7;
  background: #f0f9ff;
}
.lk-attach-name {
  flex: 1;
  min-width: 0;
  font-size: 11px;
  font-weight: 600;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.lk-attach-del {
  border: none;
  background: transparent;
  color: #b91c1c;
  font-size: 14px;
  font-weight: 700;
  line-height: 1;
  cursor: pointer;
  padding: 0 2px;
  flex: 0 0 auto;
}
.lk-attach-del:hover {
  color: #7f1d1d;
}
.lk-attach-empty {
  font-size: 11px;
  color: #64748b;
  font-style: italic;
}
.lk-club-dn-del:hover {
  color: #7f1d1d;
}
.lk-da-date-row {
  margin: 4px 0 8px;
  padding: 0;
  display: flex;
  flex-direction: row;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  width: 100%;
  min-width: 0;
  box-sizing: border-box;
}
.lk-da-date-row .lk-da-label {
  flex: 0 0 100%;
}
.lk-move-today-btn {
  padding: 2px 8px;
  font-size: 11px;
  white-space: nowrap;
  flex: 0 0 auto;
}
.lk-da-date-row .lk-da-date-input {
  flex: 0 1 160px;
  width: auto;
  min-width: 140px;
  max-width: 180px;
  height: 32px;
  line-height: 1.2;
  align-self: center;
  box-sizing: border-box;
}
.lk-view-rolls-btn {
  margin-left: auto;
  font-size: 11px !important;
  padding: 4px 8px !important;
  flex: 0 0 auto;
  align-self: center;
  height: 32px;
}
.lk-removed-rolls-btn {
  background: #b45309 !important;
  font-size: 11px !important;
  padding: 4px 8px !important;
  flex: 0 0 auto;
  align-self: center;
  height: 32px;
}
.lk-rolls-menu {
  margin-left: auto;
  flex: 0 0 auto;
  align-self: center;
  height: 32px;
  max-width: 168px;
  font-size: 11px;
  font-weight: 700;
  color: #fff;
  background: #0f172a;
  border: 1px solid #0f172a;
  border-radius: 6px;
  padding: 4px 6px;
  cursor: pointer;
}
.lk-rolls-menu option {
  color: #0f172a;
  background: #fff;
  font-weight: 600;
}
.lk-da-date-input {
  max-width: 180px;
  font-size: 11px;
  padding: 4px 8px;
}
.lk-history-go {
  font-size: 12px;
  font-weight: 700;
  color: #0284c7;
  flex-shrink: 0;
  padding-top: 2px;
}
@media (prefers-reduced-motion: reduce) {
  .lk-gate,
  .lk-truck-transfer,
  .lk-truck-despatch,
  .lk-card-wrap,
  .lk-container {
    animation: none !important;
    transition: none !important;
  }
}
</style>
