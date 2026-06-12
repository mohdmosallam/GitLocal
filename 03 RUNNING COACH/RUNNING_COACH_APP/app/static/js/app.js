/**
 * app.js — tab router, UI controller for AI Running Coach.
 * Requires: api.js, charts.js (loaded before this script).
 */

// ---- Toast notification system ----
function showToast(msg, type = 'info') {
  const container = document.getElementById('toast-container');
  if (!container) return;
  const el = document.createElement('div');
  el.className = 'toast toast-' + type;
  el.textContent = msg;
  container.appendChild(el);
  setTimeout(() => {
    el.classList.add('toast-fade');
    setTimeout(() => el.remove(), 400);
  }, 4000);
}

// ---- Tab router ----
const TAB_IDS = ['dashboard', 'sessions', 'plan', 'weight', 'sync'];
let _activeTab = null;

function activateTab(name) {
  if (!TAB_IDS.includes(name)) name = 'dashboard';
  TAB_IDS.forEach(id => {
    const btn = document.getElementById('tab-' + id);
    const panel = document.getElementById('panel-' + id);
    if (btn) btn.classList.toggle('active', id === name);
    if (panel) panel.classList.toggle('hidden', id !== name);
  });
  _activeTab = name;
  loadTab(name);
}

function loadTab(name) {
  switch (name) {
    case 'dashboard': loadDashboard(); break;
    case 'sessions':  loadSessions();  break;
    case 'plan':      loadPlan();      break;
    case 'weight':    loadWeight();    break;
    case 'sync':      loadSync();      break;
  }
}

// ---- Utility helpers ----
function esc(s) {
  if (s == null) return '';
  return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
}

function fmtDate(d) { return d || '--'; }
function fmtDist(km) { return km != null ? (+km).toFixed(2) + ' km' : '--'; }
function fmtHR(hr) { return hr != null ? Math.round(hr) + ' bpm' : '--'; }
function fmtTemp(t) { return t != null ? (+t).toFixed(1) + '°C' : '--'; }
function fmtPaceStr(spm) {
  if (spm == null) return '--';
  const m = Math.floor(spm / 60);
  const s = Math.round(spm % 60);
  return m + ':' + String(s).padStart(2, '0') + ' /km';
}

function typeBadge(type, overridden) {
  const classes = {
    easy: 'badge-easy', long: 'badge-long', interval: 'badge-interval',
    tempo: 'badge-tempo', race: 'badge-race'
  };
  const cls = classes[type] || 'badge-easy';
  const lock = overridden ? ' 🔒' : '';
  return `<span class="badge ${cls}">${esc(type)}${lock}</span>`;
}

function qualityBadge(isQuality) {
  return isQuality ? '<span class="badge badge-quality">Quality</span>' : '';
}

function heatBadge(violation) {
  return violation ? `<span class="badge badge-heat" title="${esc(violation)}">⚠ Heat</span>` : '';
}

// ---- DASHBOARD TAB ----
let _projRace = 'marathon';

async function loadDashboard() {
  try {
    const [projData, weeklyData, effData] = await Promise.all([
      API.getProjection(_projRace),
      API.getWeekly(),
      API.getEfficiency()
    ]);
    buildProjectionChart('chart-projection', projData || {});
    buildWeeklyChart('chart-weekly', weeklyData || {});
    buildEfficiencyChart('chart-efficiency', effData || {});
  } catch (err) {
    showToast('Dashboard error: ' + err.message, 'error');
  }
}

function initDashboardControls() {
  const toggle = document.getElementById('race-toggle');
  if (toggle) {
    toggle.addEventListener('change', async () => {
      _projRace = toggle.value;
      try {
        const data = await API.getProjection(_projRace);
        buildProjectionChart('chart-projection', data || {});
      } catch (err) {
        showToast('Projection error: ' + err.message, 'error');
      }
    });
  }
}

// ---- SESSIONS TAB ----
let _sessionsTypeFilter = '';
let _sessionsOffset = 0;
const SESSIONS_LIMIT = 50;

async function loadSessions(reset = true) {
  if (reset) _sessionsOffset = 0;
  const tbody = document.getElementById('sessions-tbody');
  if (!tbody) return;

  try {
    const params = { limit: SESSIONS_LIMIT, offset: _sessionsOffset };
    if (_sessionsTypeFilter) params.type = _sessionsTypeFilter;
    const data = await API.getActivities(params);
    renderSessionsTable(data || { items: [], total: 0 });
  } catch (err) {
    showToast('Sessions error: ' + err.message, 'error');
  }
}

function renderSessionsTable(data) {
  const tbody = document.getElementById('sessions-tbody');
  if (!tbody) return;
  const items = data.items || [];
  const total = data.total || 0;

  const countEl = document.getElementById('sessions-count');
  if (countEl) countEl.textContent = `Showing ${items.length} of ${total}`;

  if (items.length === 0) {
    tbody.innerHTML = '<tr><td colspan="9" class="muted center">No sessions found.</td></tr>';
    return;
  }

  tbody.innerHTML = items.map(a => `
    <tr class="session-row" data-id="${esc(a.id)}">
      <td>${esc(fmtDate(a.start_date_local))}</td>
      <td>${esc(a.title || '—')}</td>
      <td>${typeBadge(a.activity_type, a.type_overridden)}</td>
      <td>${esc(fmtDist(a.distance_km))}</td>
      <td>${esc(fmtPaceStr(a.avg_pace_sec_per_km))}</td>
      <td>${esc(fmtHR(a.avg_hr))}</td>
      <td>${esc(fmtTemp(a.avg_temp_c))}</td>
      <td>${heatBadge(a.heat_violation)}</td>
      <td>${qualityBadge(a.is_quality)}</td>
    </tr>
    <tr class="session-detail hidden" id="detail-${esc(a.id)}">
      <td colspan="9"><div class="detail-inner">Loading…</div></td>
    </tr>
  `).join('');

  // Row click → expand
  tbody.querySelectorAll('.session-row').forEach(row => {
    row.addEventListener('click', () => toggleSessionDetail(row.dataset.id));
  });
}

async function toggleSessionDetail(id) {
  const detailRow = document.getElementById('detail-' + id);
  if (!detailRow) return;
  const isHidden = detailRow.classList.contains('hidden');
  // Collapse all others
  document.querySelectorAll('.session-detail').forEach(r => r.classList.add('hidden'));
  if (!isHidden) return; // was open, just closed it
  detailRow.classList.remove('hidden');
  const inner = detailRow.querySelector('.detail-inner');
  if (inner) inner.innerHTML = '<span class="muted">Loading…</span>';

  try {
    const data = await API.getActivity(id);
    if (!data) { inner.innerHTML = '<span class="muted">Not found.</span>'; return; }
    const act = data.activity || {};
    const laps = data.laps || [];
    const note = data.coach_note || {};

    const lapsHtml = laps.length === 0 ? '<p class="muted">No lap data.</p>' : `
      <div class="table-wrap">
      <table class="laps-table">
        <thead><tr>
          <th>#</th><th>Step</th><th>Dist</th><th>Time</th><th>Pace</th>
          <th>Avg HR</th><th>Max HR</th><th>Cadence</th><th>Power</th><th>Temp</th>
        </tr></thead>
        <tbody>
          ${laps.map(l => `<tr>
            <td>${l.lap_index != null ? l.lap_index : '--'}</td>
            <td>${esc(l.step_type || '--')}</td>
            <td>${esc(fmtDist(l.distance_km))}</td>
            <td>${esc(l.duration_sec != null ? fmtSecsDuration(l.duration_sec) : '--')}</td>
            <td>${esc(fmtPaceStr(l.pace_sec_per_km))}</td>
            <td>${esc(fmtHR(l.avg_hr))}</td>
            <td>${esc(l.max_hr != null ? Math.round(l.max_hr) + ' bpm' : '--')}</td>
            <td>${esc(l.avg_cadence_spm != null ? Math.round(l.avg_cadence_spm) + ' spm' : '--')}</td>
            <td>${esc(l.avg_power_w != null ? Math.round(l.avg_power_w) + ' W' : '--')}</td>
            <td>${esc(fmtTemp(l.avg_temp_c))}</td>
          </tr>`).join('')}
        </tbody>
      </table>
      </div>`;

    const coachHtml = `
      <div class="coach-note">
        <strong>Coach:</strong> ${esc(note.summary || 'No coach note available.')}
        ${(note.flags && note.flags.length) ? '<ul class="flags">' + note.flags.map(f => `<li>${esc(f)}</li>`).join('') + '</ul>' : ''}
        ${note.heat_violation ? `<div class="heat-warn">${esc(note.heat_violation)}</div>` : ''}
      </div>`;

    const overrideHtml = `
      <div class="override-row">
        <label>Override type:
          <select class="type-override-select" data-id="${esc(id)}">
            ${['easy','long','interval','tempo','race'].map(t =>
              `<option value="${t}" ${act.activity_type === t ? 'selected' : ''}>${t}</option>`
            ).join('')}
          </select>
        </label>
        <button class="btn btn-sm" onclick="applyTypeOverride(${esc(id)}, this)">Save</button>
        ${act.type_overridden ? '<span class="muted"> (manually set)</span>' : ''}
      </div>`;

    inner.innerHTML = lapsHtml + coachHtml + overrideHtml;
  } catch (err) {
    if (inner) inner.innerHTML = `<span class="error-text">${esc(err.message)}</span>`;
    showToast('Failed to load session detail: ' + err.message, 'error');
  }
}

async function applyTypeOverride(id, btn) {
  const select = btn.closest('.override-row').querySelector('.type-override-select');
  if (!select) return;
  const newType = select.value;
  try {
    await API.overrideActivity(id, newType);
    showToast('Activity type updated to ' + newType, 'success');
    // Refresh sessions list and close detail
    loadSessions(true);
  } catch (err) {
    showToast('Override failed: ' + err.message, 'error');
  }
}

function fmtSecsDuration(sec) {
  if (sec == null) return '--';
  const h = Math.floor(sec / 3600);
  const m = Math.floor((sec % 3600) / 60);
  const s = Math.round(sec % 60);
  if (h > 0) return h + ':' + String(m).padStart(2,'0') + ':' + String(s).padStart(2,'0');
  return m + ':' + String(s).padStart(2,'0');
}

function initSessionsControls() {
  const filter = document.getElementById('sessions-type-filter');
  if (filter) {
    filter.addEventListener('change', () => {
      _sessionsTypeFilter = filter.value;
      loadSessions(true);
    });
  }
  const loadMore = document.getElementById('sessions-load-more');
  if (loadMore) {
    loadMore.addEventListener('click', () => {
      _sessionsOffset += SESSIONS_LIMIT;
      loadSessions(false);
    });
  }
}

// ---- PLAN TAB ----
async function loadPlan() {
  const container = document.getElementById('plan-container');
  if (!container) return;
  try {
    const data = await API.getPlan();
    renderPlan(data || { phases: [] });
  } catch (err) {
    showToast('Plan error: ' + err.message, 'error');
  }
}

function renderPlan(data) {
  const container = document.getElementById('plan-container');
  if (!container) return;
  const phases = data.phases || [];

  if (phases.length === 0) {
    container.innerHTML = '<p class="muted">No training phases defined.</p>';
  } else {
    container.innerHTML = phases.map(ph => renderPhaseCard(ph)).join('');
  }

  // Add new phase button area
  const addArea = document.getElementById('plan-add-area');
  if (addArea) addArea.innerHTML = `<button class="btn" onclick="showAddPhaseForm()">+ Add phase</button>`;
}

function renderPhaseCard(ph) {
  const weeks = ph.weeks || [];
  const weekRows = weeks.map(w => `
    <tr>
      <td>${esc(w.week_start)}</td>
      <td>${w.actual_km != null ? (+w.actual_km).toFixed(1) : '--'} km</td>
      <td>${ph.weekly_min_km != null ? ph.weekly_min_km : '--'} – ${ph.weekly_max_km != null ? ph.weekly_max_km : '--'} km</td>
    </tr>
  `).join('');

  return `
  <div class="phase-card" id="phase-${esc(ph.id)}">
    <div class="phase-header">
      <h3>${esc(ph.name)}</h3>
      <span class="muted">${esc(ph.start_date)} → ${esc(ph.end_date)}</span>
      <div class="phase-actions">
        <button class="btn btn-sm" onclick="showEditPhaseForm(${esc(ph.id)})">Edit</button>
        <button class="btn btn-sm btn-danger" onclick="deletePhase(${esc(ph.id)})">Delete</button>
      </div>
    </div>
    <div class="phase-meta muted">
      Volume: ${ph.weekly_min_km != null ? ph.weekly_min_km : '--'}–${ph.weekly_max_km != null ? ph.weekly_max_km : '--'} km/week
      ${ph.long_run_max_km != null ? `| Long max: ${ph.long_run_max_km} km` : ''}
      ${ph.notes ? `| ${esc(ph.notes)}` : ''}
    </div>
    ${weeks.length > 0 ? `
    <div class="table-wrap">
    <table class="plan-weeks-table">
      <thead><tr><th>Week start</th><th>Actual</th><th>Planned range</th></tr></thead>
      <tbody>${weekRows}</tbody>
    </table>
    </div>` : ''}
    <div id="phase-edit-${esc(ph.id)}" class="hidden"></div>
  </div>`;
}

function showEditPhaseForm(id) {
  const editArea = document.getElementById('phase-edit-' + id);
  if (!editArea) return;
  // Find existing phase data from DOM — re-fetch plan for accuracy
  API.getPlan().then(data => {
    const ph = (data.phases || []).find(p => p.id === id);
    if (!ph) return;
    editArea.classList.remove('hidden');
    editArea.innerHTML = phaseFormHtml(ph, false);
  }).catch(err => showToast('Error: ' + err.message, 'error'));
}

function showAddPhaseForm() {
  const addArea = document.getElementById('plan-add-area');
  if (!addArea) return;
  addArea.innerHTML = phaseFormHtml(null, true);
}

function phaseFormHtml(ph, isNew) {
  const v = isNew ? {} : (ph || {});
  return `
    <form class="phase-form" onsubmit="return false;">
      <div class="form-row">
        <label>Name <input type="text" name="name" value="${esc(v.name || '')}" required></label>
        <label>Start date <input type="date" name="start_date" value="${esc(v.start_date || '')}"></label>
        <label>End date <input type="date" name="end_date" value="${esc(v.end_date || '')}"></label>
      </div>
      <div class="form-row">
        <label>Min km/wk <input type="number" name="weekly_min_km" step="0.1" value="${v.weekly_min_km != null ? v.weekly_min_km : ''}"></label>
        <label>Max km/wk <input type="number" name="weekly_max_km" step="0.1" value="${v.weekly_max_km != null ? v.weekly_max_km : ''}"></label>
        <label>Long max km <input type="number" name="long_run_max_km" step="0.1" value="${v.long_run_max_km != null ? v.long_run_max_km : ''}"></label>
      </div>
      <div class="form-row">
        <label>Notes <input type="text" name="notes" value="${esc(v.notes || '')}"></label>
      </div>
      <div class="form-actions">
        <button class="btn" onclick="savePhase(${isNew ? 'null' : esc(v.id)}, this)">Save</button>
        <button class="btn btn-muted" onclick="cancelPhaseEdit(${isNew ? 'null' : esc(v.id)})">Cancel</button>
      </div>
    </form>`;
}

function cancelPhaseEdit(id) {
  if (id === null || id === 'null') {
    loadPlan();
  } else {
    const editArea = document.getElementById('phase-edit-' + id);
    if (editArea) editArea.classList.add('hidden');
  }
}

async function savePhase(id, btn) {
  const form = btn.closest('form');
  if (!form) return;
  const data = {};
  form.querySelectorAll('input, textarea, select').forEach(el => {
    if (!el.name) return;
    const val = el.value.trim();
    if (val === '') { data[el.name] = null; return; }
    if (['weekly_min_km','weekly_max_km','long_run_max_km'].includes(el.name)) {
      data[el.name] = parseFloat(val) || null;
    } else {
      data[el.name] = val;
    }
  });
  try {
    if (id === null || id === 'null') {
      await API.createPhase(data);
      showToast('Phase created', 'success');
    } else {
      await API.updatePhase(id, data);
      showToast('Phase updated', 'success');
    }
    loadPlan();
  } catch (err) {
    showToast('Save failed: ' + err.message, 'error');
  }
}

async function deletePhase(id) {
  if (!confirm('Delete this phase?')) return;
  try {
    await API.deletePhase(id);
    showToast('Phase deleted', 'success');
    loadPlan();
  } catch (err) {
    showToast('Delete failed: ' + err.message, 'error');
  }
}

// ---- WEIGHT TAB ----
async function loadWeight() {
  try {
    const data = await API.getWeight();
    renderWeightTab(data || { entries: [], targets: [] });
  } catch (err) {
    showToast('Weight error: ' + err.message, 'error');
  }
}

function renderWeightTab(data) {
  const entries = data.entries || [];
  const targets = data.targets || [];

  buildWeightChart('chart-weight', entries, targets);

  const list = document.getElementById('weight-entries');
  if (list) {
    list.innerHTML = entries.length === 0
      ? '<p class="muted">No weight entries yet.</p>'
      : `<div class="table-wrap"><table class="weight-table">
          <thead><tr><th>Date</th><th>Weight</th><th>Note</th><th></th></tr></thead>
          <tbody>
            ${entries.map(e => `<tr>
              <td>${esc(e.log_date)}</td>
              <td>${e.weight_kg != null ? (+e.weight_kg).toFixed(1) + ' kg' : '--'}</td>
              <td>${esc(e.note || '')}</td>
              <td><button class="btn btn-sm btn-danger" onclick="deleteWeight(${esc(e.id)})">Delete</button></td>
            </tr>`).join('')}
          </tbody>
        </table></div>`;
  }
}

async function deleteWeight(id) {
  if (!confirm('Delete this weight entry?')) return;
  try {
    await API.deleteWeight(id);
    showToast('Entry deleted', 'success');
    loadWeight();
  } catch (err) {
    showToast('Delete failed: ' + err.message, 'error');
  }
}

function initWeightForm() {
  const form = document.getElementById('weight-form');
  if (!form) return;
  form.addEventListener('submit', async e => {
    e.preventDefault();
    const log_date = form.querySelector('[name="log_date"]').value.trim();
    const weight_kg = parseFloat(form.querySelector('[name="weight_kg"]').value);
    const noteEl = form.querySelector('[name="note"]');
    const note = noteEl ? noteEl.value.trim() || null : null;
    if (!log_date || isNaN(weight_kg)) {
      showToast('Please enter a valid date and weight.', 'error');
      return;
    }
    try {
      await API.postWeight({ log_date, weight_kg, note });
      showToast('Weight logged', 'success');
      form.reset();
      loadWeight();
    } catch (err) {
      showToast('Error: ' + err.message, 'error');
    }
  });
}

// ---- SYNC TAB ----
async function loadSync() {
  try {
    const data = await API.getSyncStatus();
    renderSyncStatus(data || {});
  } catch (err) {
    showToast('Sync status error: ' + err.message, 'error');
    renderSyncStatus({ state: 'SYNC_FAILED', last_error: err.message, recent_log: [] });
  }
}

function renderSyncStatus(data) {
  const state = data.state || 'UNKNOWN';
  const banner = document.getElementById('sync-banner');
  if (banner) {
    const stateClass = {
      NO_CREDS: 'banner-warn', NEEDS_MFA: 'banner-error', TOKEN_EXPIRED: 'banner-error',
      SYNC_FAILED: 'banner-error', SYNC_OK: 'banner-ok'
    }[state] || 'banner-warn';
    const stateMsg = {
      NO_CREDS: 'No Garmin credentials configured. Set GARMIN_EMAIL and GARMIN_PASSWORD in .env.',
      NEEDS_MFA: 'MFA required — run: python -m app.cli.garmin_login',
      TOKEN_EXPIRED: 'Garmin session expired — run: python -m app.cli.garmin_login',
      SYNC_FAILED: 'Last sync failed: ' + (data.last_error || 'unknown error'),
      SYNC_OK: 'Sync OK — last synced ' + (data.last_sync_utc || 'unknown')
    }[state] || 'State: ' + state;
    banner.className = 'sync-banner ' + stateClass;
    banner.textContent = stateMsg;
  }

  // Recent log table
  const logBody = document.getElementById('sync-log-tbody');
  if (logBody) {
    const log = data.recent_log || [];
    logBody.innerHTML = log.length === 0
      ? '<tr><td colspan="5" class="muted center">No sync history.</td></tr>'
      : log.map(l => `<tr>
          <td>${esc(l.ts_utc || '--')}</td>
          <td>${esc(l.trigger || '--')}</td>
          <td>${esc(l.state_after || '--')}</td>
          <td>${l.new_activities != null ? l.new_activities : '--'}</td>
          <td>${esc(l.message || '')}</td>
        </tr>`).join('');
  }

  // Activities count
  const actCount = document.getElementById('sync-activities-count');
  if (actCount) actCount.textContent = data.activities_last_run != null ? data.activities_last_run : '--';
}

function initSyncControls() {
  const syncBtn = document.getElementById('sync-now-btn');
  if (syncBtn) {
    syncBtn.addEventListener('click', async () => {
      syncBtn.disabled = true;
      syncBtn.textContent = 'Syncing…';
      try {
        const result = await API.triggerSync();
        showToast('Sync complete: ' + (result.new_activities || 0) + ' new activities', 'success');
        loadSync();
      } catch (err) {
        // Handle 409 SYNC_STATE gracefully — show message, not unhandled rejection
        if (err.code === 'SYNC_STATE') {
          showToast('Cannot sync: ' + err.message, 'warn');
        } else {
          showToast('Sync failed: ' + err.message, 'error');
        }
        loadSync();
      } finally {
        syncBtn.disabled = false;
        syncBtn.textContent = 'Sync now';
      }
    });
  }

  const uploadForm = document.getElementById('upload-form');
  if (uploadForm) {
    uploadForm.addEventListener('submit', async e => {
      e.preventDefault();
      const fileInput = uploadForm.querySelector('[name="file"]');
      const dateInput = uploadForm.querySelector('[name="activity_date"]');
      if (!fileInput || !fileInput.files.length) {
        showToast('Please select a file to upload.', 'error');
        return;
      }
      const fd = new FormData();
      fd.append('file', fileInput.files[0]);
      if (dateInput && dateInput.value) fd.append('activity_date', dateInput.value);

      const resultArea = document.getElementById('upload-result');
      if (resultArea) resultArea.innerHTML = '<span class="muted">Uploading…</span>';
      try {
        const result = await API.uploadFile(fd);
        const imported = result.imported || [];
        const skipped = result.skipped || [];
        const fmt = result.format_detected || 'unknown';
        let html = `<div class="upload-result-ok">
          Format: <strong>${esc(fmt)}</strong> |
          Imported: <strong>${imported.length}</strong> |
          Skipped: <strong>${skipped.length}</strong>
        </div>`;
        if (imported.length) {
          html += '<ul>' + imported.map(a =>
            `<li>${esc(a.start_date_local)} — ${esc(fmtDist(a.distance_km))} ${esc(a.activity_type)}</li>`
          ).join('') + '</ul>';
        }
        if (skipped.length) {
          html += '<details><summary>Skipped</summary><ul>' + skipped.map(s =>
            `<li>${esc(s.reason)}: ${esc(s.date || '')} ${s.distance_km != null ? fmtDist(s.distance_km) : ''}</li>`
          ).join('') + '</ul></details>';
        }
        if (resultArea) resultArea.innerHTML = html;
        showToast('Upload complete', 'success');
        uploadForm.reset();
      } catch (err) {
        const msg = err.message || 'Upload failed';
        const detail = err.detail && err.detail.unmatched_headers
          ? ' Unmatched headers: ' + err.detail.unmatched_headers.join(', ')
          : '';
        if (resultArea) resultArea.innerHTML = `<span class="error-text">${esc(msg + detail)}</span>`;
        showToast('Upload error: ' + msg, 'error');
      }
    });
  }
}

// ---- Bootstrap ----
document.addEventListener('DOMContentLoaded', () => {
  // Wire tab buttons
  TAB_IDS.forEach(id => {
    const btn = document.getElementById('tab-' + id);
    if (btn) btn.addEventListener('click', () => activateTab(id));
  });

  // Init controls
  initDashboardControls();
  initSessionsControls();
  initWeightForm();
  initSyncControls();

  // Activate first tab
  activateTab('dashboard');
});
