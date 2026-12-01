const API_BASE = '';

async function handleResponse(res) {
  if (!res.ok) {
    let msg = `HTTP ${res.status}`;
    try {
      const data = await res.json();
      msg = data.detail || data.message || msg;
    } catch {
      const txt = await res.text();
      if (txt) msg = txt;
    }
    throw new Error(msg);
  }
  return res.json();
}

export async function fetchHealth() {
  const res = await fetch(`${API_BASE}/api/health`);
  return handleResponse(res);
}

export async function fetchProvidersStatus(region = 'chennai') {
  const res = await fetch(`${API_BASE}/api/providers/status?region=${encodeURIComponent(region)}`);
  return handleResponse(res);
}

export async function fetchIncidents() {
  const res = await fetch(`${API_BASE}/api/incidents`);
  return handleResponse(res);
}

export async function createIncident(payload) {
  const res = await fetch(`${API_BASE}/api/incidents`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  return handleResponse(res);
}

export async function fetchIncidentResults(incidentId) {
  const res = await fetch(`${API_BASE}/api/incidents/${encodeURIComponent(incidentId)}/results`);
  return handleResponse(res);
}

export function uploadIncidentMedia(incidentId, file, onProgress) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open('POST', `${API_BASE}/api/incidents/${encodeURIComponent(incidentId)}/upload`);
    xhr.upload.onprogress = (evt) => {
      if (evt.lengthComputable && onProgress) {
        onProgress(Math.round((evt.loaded / evt.total) * 100));
      }
    };
    xhr.onload = () => {
      try {
        const data = JSON.parse(xhr.responseText || '{}');
        if (xhr.status >= 200 && xhr.status < 300) {
          resolve(data);
        } else {
          reject(new Error(data.detail || `Upload failed (HTTP ${xhr.status})`));
        }
      } catch {
        reject(new Error(`Upload failed (HTTP ${xhr.status})`));
      }
    };
    xhr.onerror = () => reject(new Error('Network error during file upload.'));
    const formData = new FormData();
    formData.append('file', file);
    xhr.send(formData);
  });
}

export async function analyzeIncident(incidentId, payload) {
  const res = await fetch(`${API_BASE}/api/incidents/${encodeURIComponent(incidentId)}/analyze`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  return handleResponse(res);
}

export async function validateGroundTruth(incidentId, validations) {
  const res = await fetch(
    `${API_BASE}/api/incidents/${encodeURIComponent(incidentId)}/validate-ground-truth`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(validations),
    }
  );
  return handleResponse(res);
}

export function getExportUrl(incidentId, format) {
  return `${API_BASE}/api/incidents/${encodeURIComponent(incidentId)}/export.${format}`;
}
