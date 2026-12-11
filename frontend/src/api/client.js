const API_BASE = '/api/v1';

let currentRole = 'MANAGER';

export function setClientRole(role) {
  currentRole = role || 'MANAGER';
}

export function getClientRole() {
  return currentRole;
}

/**
 * Fetch wrapper for /api/v1 JSON endpoints with consistent error parsing.
 * @param {string} path
 * @param {RequestInit} [options]
 * @returns {Promise<any>}
 */
export async function apiFetch(path, options = {}) {
  const url = path.startsWith('/api/') ? path : `${API_BASE}${path}`;
  const headers = {
    'Content-Type': 'application/json',
    'X-Role': currentRole,
    ...(options.headers || {}),
  };

  const resp = await fetch(url, { ...options, headers });
  if (!resp.ok) {
    let payload = null;
    try {
      payload = await resp.json();
    } catch {
      payload = { code: `HTTP_${resp.status}`, message: resp.statusText, details: {} };
    }
    const err = new Error(payload?.message || `Request failed (${resp.status})`);
    err.status = resp.status;
    err.code = payload?.code || `HTTP_${resp.status}`;
    err.details = payload?.details || {};
    throw err;
  }
  const contentType = resp.headers.get('content-type') || '';
  if (contentType.includes('application/json')) {
    return resp.json();
  }
  return resp.text();
}
