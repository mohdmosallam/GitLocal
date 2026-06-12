/**
 * charts.js — Chart.js config builders for AI Running Coach.
 * All chart instances live here; app.js calls build/update functions.
 * Requires Chart.js 4.x loaded as global `Chart`.
 */

// ---- Global Chart.js defaults (dark theme) ----
Chart.defaults.color = '#e6edf3';
Chart.defaults.borderColor = '#30363d';
Chart.defaults.font.family = 'system-ui, -apple-system, sans-serif';

// ---- Formatting helpers ----

/** Format seconds as H:MM (finish time display) */
function fmtFinish(sec) {
  if (sec == null || isNaN(sec)) return '--';
  const h = Math.floor(sec / 3600);
  let m = Math.round((sec % 3600) / 60);
  if (m === 60) { return (h + 1) + ':00'; }
  return h + ':' + String(m).padStart(2, '0');
}

/** Format seconds as H:MM:SS (tooltip) */
function fmtFinishLong(sec) {
  if (sec == null || isNaN(sec)) return '--';
  const h = Math.floor(sec / 3600);
  const m = Math.floor((sec % 3600) / 60);
  const s = Math.round(sec % 60);
  return h + ':' + String(m).padStart(2, '0') + ':' + String(s).padStart(2, '0');
}

/** Format seconds/km as m:ss /km (pace) */
function fmtPace(sec) {
  if (sec == null || isNaN(sec)) return '--';
  const m = Math.floor(sec / 60);
  const s = Math.round(sec % 60);
  return m + ':' + String(s).padStart(2, '0') + ' /km';
}

/** Reversed Y-axis tick callback for finish-time axis (seconds → H:MM) */
function finishTimeTickCb(v) {
  const h = Math.floor(v / 3600);
  const m = Math.round((v % 3600) / 60);
  if (m === 60) return (h + 1) + ':00';
  return h > 0
    ? h + ':' + String(m).padStart(2, '0')
    : Math.floor(v / 60) + ':' + String(Math.round(v % 60)).padStart(2, '0');
}

/** Reversed Y-axis tick callback for pace axis (seconds/km → m:ss) */
function paceTickCb(v) {
  const m = Math.floor(v / 60);
  const s = Math.round(v % 60);
  return m + ':' + String(s).padStart(2, '0');
}

// ---- Chart instance registry ----
const CHARTS = {};

function destroyChart(key) {
  if (CHARTS[key]) {
    CHARTS[key].destroy();
    delete CHARTS[key];
  }
}

// ---- Projection Chart ----
// Datasets: 0=actual points, 1=trend line, 2=glide path, 3=goal line
let _glideEditPoints = [];    // current glide path anchor points (from API)
let _glideRace = 'marathon';  // current race selection

function buildProjectionChart(canvasId, data) {
  destroyChart('projection');

  _glideRace = data.race || 'marathon';
  _glideEditPoints = (data.glide_path || []).map(p => ({ ...p }));

  const actualData = (data.points || []).map(p => ({
    x: p.date,
    y: (p.projected_sec != null ? p.projected_sec : null)
  })).filter(p => p.y != null);

  const trendData = (data.trend || []).map(p => ({
    x: p.date,
    y: (p.projected_sec != null ? p.projected_sec : null)
  })).filter(p => p.y != null);

  const glideData = _glideEditPoints.map(p => ({
    x: p.date || p.point_date,
    y: p.target_sec != null ? p.target_sec : null
  })).filter(p => p.y != null);

  // Goal line: horizontal across full date range
  let goalData = [];
  if (data.goal_line_sec != null) {
    const allDates = [...actualData, ...glideData].map(p => p.x).filter(Boolean).sort();
    const minDate = allDates.length ? allDates[0] : (data.glide_path && data.glide_path[0] ? (data.glide_path[0].date || data.glide_path[0].point_date) : null);
    const maxDate = allDates.length ? allDates[allDates.length - 1] : null;
    if (minDate && maxDate) {
      goalData = [
        { x: minDate, y: data.goal_line_sec },
        { x: maxDate, y: data.goal_line_sec }
      ];
    }
  }

  const canvas = document.getElementById(canvasId);
  if (!canvas) return;
  const ctx = canvas.getContext('2d');

  CHARTS['projection'] = new Chart(ctx, {
    type: 'line',
    data: {
      datasets: [
        {
          label: 'Projected finish (actual pts)',
          data: actualData,
          borderColor: '#2b4a7e',
          backgroundColor: '#2b4a7e',
          pointRadius: 5,
          pointHoverRadius: 7,
          showLine: false,
          tension: 0
        },
        {
          label: '3-pt trend',
          data: trendData,
          borderColor: '#2b4a7e',
          backgroundColor: 'transparent',
          pointRadius: 2,
          showLine: true,
          tension: 0.2,
          borderWidth: 2
        },
        {
          label: 'Glide path (click to edit)',
          data: glideData,
          borderColor: '#ff5fa2',
          backgroundColor: 'rgba(255,95,162,0.12)',
          pointRadius: 6,
          pointHoverRadius: 9,
          showLine: true,
          tension: 0,
          borderWidth: 2
        },
        {
          label: 'Goal',
          data: goalData,
          borderColor: '#ff4d4f',
          backgroundColor: 'transparent',
          pointRadius: 0,
          showLine: true,
          tension: 0,
          borderDash: [8, 4],
          borderWidth: 2
        }
      ]
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      interaction: { mode: 'nearest', axis: 'x', intersect: false },
      onClick(event, elements) {
        // Glide edit: find nearest glide point
        const chart = CHARTS['projection'];
        if (!chart) return;
        const glideDatasetIdx = 2;
        const glideEls = chart.getElementsAtEventForMode(event, 'nearest', { axis: 'xy', intersect: false }, true)
          .filter(el => el.datasetIndex === glideDatasetIdx);
        if (glideEls.length === 0) return;
        const ptIdx = glideEls[0].index;
        const pt = _glideEditPoints[ptIdx];
        if (!pt) return;
        const ptDate = pt.date || pt.point_date;
        const currentFmt = fmtFinish(pt.target_sec);
        const input = window.prompt('New target time for ' + ptDate + ' (H:MM):', currentFmt);
        if (!input) return;
        const parsed = parseHMM(input.trim());
        if (parsed === null) { showToast('Invalid time. Use H:MM format (e.g. 3:25)', 'error'); return; }
        _glideEditPoints[ptIdx] = {
          point_date: ptDate,
          target_sec: parsed,
          date: ptDate
        };
        const putPoints = _glideEditPoints.map(p => ({
          point_date: p.date || p.point_date,
          target_sec: p.target_sec
        }));
        API.putGlidePath(_glideRace, putPoints)
          .then(result => {
            showToast('Glide path updated', 'success');
            // Reload projection data
            return API.getProjection(_glideRace);
          })
          .then(newData => {
            if (newData) buildProjectionChart(canvasId, newData);
          })
          .catch(err => showToast('Failed to save glide: ' + err.message, 'error'));
      },
      scales: {
        x: {
          type: 'time',
          time: { unit: 'month', tooltipFormat: 'yyyy-MM-dd' },
          grid: { color: '#30363d' },
          ticks: { color: '#8b949e' }
        },
        y: {
          reverse: true,
          grid: { color: '#30363d' },
          ticks: {
            color: '#8b949e',
            callback: finishTimeTickCb
          }
        }
      },
      plugins: {
        legend: { labels: { color: '#e6edf3' } },
        tooltip: {
          callbacks: {
            label(ctx) {
              const v = ctx.parsed.y;
              if (v == null) return '';
              return ctx.dataset.label + ': ' + fmtFinishLong(v);
            }
          }
        }
      }
    }
  });
}

// ---- Weekly Volume Chart ----
function buildWeeklyChart(canvasId, data) {
  destroyChart('weekly');

  const weeks = data.weeks || [];
  const labels = weeks.map(w => w.week_start);
  const actual = weeks.map(w => (w.actual_km != null ? +w.actual_km.toFixed(2) : 0));
  const planMin = weeks.map(w => (w.planned_min_km != null ? w.planned_min_km : null));
  const planMax = weeks.map(w => (w.planned_max_km != null ? w.planned_max_km : null));

  const canvas = document.getElementById(canvasId);
  if (!canvas) return;
  const ctx = canvas.getContext('2d');

  CHARTS['weekly'] = new Chart(ctx, {
    type: 'bar',
    data: {
      labels,
      datasets: [
        {
          label: 'Actual km',
          data: actual,
          backgroundColor: 'rgba(43,74,126,0.8)',
          borderColor: '#2b4a7e',
          borderWidth: 1,
          order: 2
        },
        {
          label: 'Plan min',
          data: planMin,
          type: 'line',
          borderColor: 'rgba(255,95,162,0.5)',
          backgroundColor: 'transparent',
          pointRadius: 0,
          borderDash: [4, 3],
          borderWidth: 1.5,
          order: 1
        },
        {
          label: 'Plan max',
          data: planMax,
          type: 'line',
          borderColor: 'rgba(255,95,162,0.5)',
          backgroundColor: 'rgba(255,95,162,0.07)',
          fill: '-1',
          pointRadius: 0,
          borderDash: [4, 3],
          borderWidth: 1.5,
          order: 1
        }
      ]
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      scales: {
        x: { grid: { color: '#30363d' }, ticks: { color: '#8b949e' } },
        y: {
          grid: { color: '#30363d' },
          ticks: { color: '#8b949e', callback: v => v + ' km' }
        }
      },
      plugins: {
        legend: { labels: { color: '#e6edf3' } },
        tooltip: {
          callbacks: {
            label(ctx) {
              const v = ctx.parsed.y;
              if (v == null) return ctx.dataset.label + ': --';
              return ctx.dataset.label + ': ' + v.toFixed(1) + ' km';
            }
          }
        }
      }
    }
  });
}

// ---- Efficiency Chart ----
function buildEfficiencyChart(canvasId, data) {
  destroyChart('efficiency');

  const pts = (data.points || []).filter(p => p.pace_sec_per_km != null);
  const chartData = pts.map(p => ({ x: p.date, y: p.pace_sec_per_km }));

  const canvas = document.getElementById(canvasId);
  if (!canvas) return;
  const ctx = canvas.getContext('2d');

  CHARTS['efficiency'] = new Chart(ctx, {
    type: 'line',
    data: {
      datasets: [
        {
          label: 'Pace at HR 150–160',
          data: chartData,
          borderColor: '#2b4a7e',
          backgroundColor: 'rgba(43,74,126,0.15)',
          pointRadius: 4,
          pointHoverRadius: 6,
          showLine: true,
          tension: 0.2,
          fill: false
        }
      ]
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      scales: {
        x: {
          type: 'time',
          time: { unit: 'week', tooltipFormat: 'yyyy-MM-dd' },
          grid: { color: '#30363d' },
          ticks: { color: '#8b949e' }
        },
        y: {
          reverse: true,
          grid: { color: '#30363d' },
          ticks: {
            color: '#8b949e',
            callback: paceTickCb
          }
        }
      },
      plugins: {
        legend: { labels: { color: '#e6edf3' } },
        tooltip: {
          callbacks: {
            label(ctx) {
              return 'Pace: ' + fmtPace(ctx.parsed.y);
            }
          }
        }
      }
    }
  });
}

// ---- Weight Chart ----
function buildWeightChart(canvasId, entries, targets) {
  destroyChart('weight');

  const entryData = (entries || []).map(e => ({ x: e.log_date, y: e.weight_kg != null ? +e.weight_kg.toFixed(1) : null })).filter(p => p.y != null);
  const targetData = (targets || []).map(t => ({ x: t.target_date, y: t.target_kg != null ? +t.target_kg.toFixed(1) : null })).filter(p => p.y != null);

  const canvas = document.getElementById(canvasId);
  if (!canvas) return;
  const ctx = canvas.getContext('2d');

  CHARTS['weight'] = new Chart(ctx, {
    type: 'line',
    data: {
      datasets: [
        {
          label: 'Weight (kg)',
          data: entryData,
          borderColor: '#2b4a7e',
          backgroundColor: 'rgba(43,74,126,0.15)',
          pointRadius: 4,
          pointHoverRadius: 6,
          showLine: true,
          tension: 0.2,
          fill: false
        },
        {
          label: 'Target',
          data: targetData,
          type: 'scatter',
          borderColor: '#ff5fa2',
          backgroundColor: '#ff5fa2',
          pointRadius: 8,
          pointStyle: 'star',
          showLine: false
        }
      ]
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      scales: {
        x: {
          type: 'time',
          time: { unit: 'month', tooltipFormat: 'yyyy-MM-dd' },
          grid: { color: '#30363d' },
          ticks: { color: '#8b949e' }
        },
        y: {
          grid: { color: '#30363d' },
          ticks: { color: '#8b949e', callback: v => v + ' kg' }
        }
      },
      plugins: {
        legend: { labels: { color: '#e6edf3' } },
        tooltip: {
          callbacks: {
            label(ctx) {
              return ctx.dataset.label + ': ' + (ctx.parsed.y != null ? ctx.parsed.y.toFixed(1) + ' kg' : '--');
            }
          }
        }
      }
    }
  });
}

// ---- Parse H:MM input → seconds ----
function parseHMM(str) {
  if (!str) return null;
  const parts = str.split(':');
  if (parts.length === 2) {
    const h = parseInt(parts[0], 10);
    const m = parseInt(parts[1], 10);
    if (isNaN(h) || isNaN(m) || m < 0 || m > 59) return null;
    return h * 3600 + m * 60;
  }
  if (parts.length === 3) {
    const h = parseInt(parts[0], 10);
    const m = parseInt(parts[1], 10);
    const s = parseInt(parts[2], 10);
    if (isNaN(h) || isNaN(m) || isNaN(s)) return null;
    return h * 3600 + m * 60 + s;
  }
  return null;
}
