/**
 * api.js — thin API client for AI Running Coach.
 * Handles the uniform error envelope: { error: { code, message, detail } }
 * All functions return resolved data or throw an ApiError.
 */

class ApiError extends Error {
  constructor(code, message, detail, httpStatus) {
    super(message);
    this.code = code;
    this.detail = detail || {};
    this.httpStatus = httpStatus;
  }
}

async function apiFetch(path, options = {}) {
  let resp;
  try {
    resp = await fetch(path, options);
  } catch (networkErr) {
    throw new ApiError('NETWORK', 'Network error: ' + networkErr.message, {}, 0);
  }

  // Handle no-content responses (e.g. DELETE 204)
  if (resp.status === 204) return null;

  let body;
  try {
    body = await resp.json();
  } catch (_) {
    throw new ApiError('PARSE', 'Server returned non-JSON response (status ' + resp.status + ')', {}, resp.status);
  }

  if (!resp.ok || (body && body.error)) {
    const err = (body && body.error) ? body.error : { code: 'HTTP_' + resp.status, message: 'HTTP ' + resp.status };
    throw new ApiError(err.code || 'UNKNOWN', err.message || 'Unknown error', err.detail || {}, resp.status);
  }

  return body;
}

function apiGet(path) {
  return apiFetch(path);
}

function apiPost(path, data) {
  return apiFetch(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data)
  });
}

function apiPut(path, data) {
  return apiFetch(path, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data)
  });
}

function apiDelete(path) {
  return apiFetch(path, { method: 'DELETE' });
}

async function apiUploadFile(path, formData) {
  // multipart — do NOT set Content-Type; browser sets boundary
  return apiFetch(path, { method: 'POST', body: formData });
}

// ---- Domain helpers ----

const API = {
  // Sync
  getSyncStatus: () => apiGet('/api/sync/status'),
  triggerSync: () => apiPost('/api/sync/now', {}),
  uploadFile: (formData) => apiUploadFile('/api/upload', formData),

  // Activities
  getActivities: (params = {}) => {
    const qs = new URLSearchParams();
    for (const [k, v] of Object.entries(params)) {
      if (v !== null && v !== undefined && v !== '') qs.append(k, v);
    }
    const q = qs.toString();
    return apiGet('/api/activities' + (q ? '?' + q : ''));
  },
  getActivity: (id) => apiGet('/api/activities/' + id),
  overrideActivity: (id, activity_type) => apiPut('/api/activities/' + id + '/override', { activity_type }),

  // Dashboard
  getProjection: (race = 'marathon') => apiGet('/api/dashboard/projection?race=' + race),
  putGlidePath: (race, points) => apiPut('/api/dashboard/projection/glide', { race, points }),
  getWeekly: () => apiGet('/api/dashboard/weekly'),
  getEfficiency: () => apiGet('/api/dashboard/efficiency'),

  // Plan
  getPlan: () => apiGet('/api/plan'),
  createPhase: (data) => apiPost('/api/plan', data),
  updatePhase: (id, data) => apiPut('/api/plan/' + id, data),
  deletePhase: (id) => apiDelete('/api/plan/' + id),

  // Weight
  getWeight: () => apiGet('/api/weight'),
  postWeight: (data) => apiPost('/api/weight', data),
  deleteWeight: (id) => apiDelete('/api/weight/' + id),

  // Coach
  getCoachNote: (activityId) => apiGet('/api/coach/notes?activity_id=' + activityId),
  getWeeklyCoach: (weekStart) => {
    const qs = weekStart ? '?week_start=' + weekStart : '';
    return apiGet('/api/coach/weekly' + qs);
  }
};
