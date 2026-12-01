import React, { useState } from 'react';
import { createIncident, validateGroundTruth } from '../api';

const REGION_DEFAULTS = {
  chennai: { lat: 13.0827, lon: 80.2707 },
  kerala: { lat: 11.5525, lon: 76.132 },
  nepal: { lat: 27.705, lon: 85.324 },
  custom: { lat: 13.0827, lon: 80.2707 },
};

export default function IncidentsView({
  incidents,
  selectedIncidentId,
  onSelectIncident,
  onIncidentCreated,
  analysis,
  onSwitchToUpload,
}) {
  const [title, setTitle] = useState('');
  const [region, setRegion] = useState('chennai');
  const [disasterType, setDisasterType] = useState('flood');
  const [lat, setLat] = useState(13.0827);
  const [lon, setLon] = useState(80.2707);
  const [desc, setDesc] = useState('');
  const [creating, setCreating] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');

  // Ground-truth validation state
  const detectionsWithGeo = (analysis?.detections || []).filter(
    (d) => d.latitude !== null && d.longitude !== null
  );
  const [gtDetectionId, setGtDetectionId] = useState('');
  const [gtLat, setGtLat] = useState('');
  const [gtLon, setGtLon] = useState('');
  const [gtLabel, setGtLabel] = useState('Surveyed Checkpoint');
  const [gtResult, setGtResult] = useState(analysis?.ground_truth_validation || null);
  const [gtError, setGtError] = useState('');

  function handleRegionSelect(nextRegion) {
    setRegion(nextRegion);
    const coords = REGION_DEFAULTS[nextRegion] || REGION_DEFAULTS.chennai;
    setLat(coords.lat);
    setLon(coords.lon);
  }

  async function handleCreate(e) {
    e.preventDefault();
    if (title.trim().length < 3) {
      setErrorMsg('Incident title must be at least 3 characters.');
      return;
    }
    setCreating(true);
    setErrorMsg('');
    try {
      const created = await createIncident({
        title: title.trim(),
        region,
        disaster_type: disasterType,
        center_lat: Number(lat),
        center_lon: Number(lon),
        description: desc.trim(),
      });
      setTitle('');
      setDesc('');
      onIncidentCreated(created);
    } catch (err) {
      setErrorMsg(err.message || 'Failed to create incident.');
    } finally {
      setCreating(false);
    }
  }

  async function handleRunValidation(e) {
    e.preventDefault();
    if (!analysis?.incident) return;
    const targetId = gtDetectionId || detectionsWithGeo[0]?.id;
    if (!targetId) {
      setGtError('No georeferenced detections available to validate.');
      return;
    }
    if (gtLat === '' || gtLon === '') {
      setGtError('Enter reference ground-truth latitude and longitude.');
      return;
    }
    setGtError('');
    try {
      const summary = await validateGroundTruth(analysis.incident.id, [
        {
          detection_id: targetId,
          reference_lat: Number(gtLat),
          reference_lon: Number(gtLon),
          label: gtLabel || 'Reference Checkpoint',
        },
      ]);
      setGtResult(summary);
    } catch (err) {
      setGtError(err.message || 'Ground-truth validation failed.');
    }
  }

  return (
    <div className="two-col-grid">
      <section className="card" aria-label="Incident directory and creation">
        <div className="section-header">
          <h2 className="section-title">Incidents &amp; Scenarios</h2>
        </div>

        <div className="pipeline-list" style={{ marginBottom: '1rem' }}>
          {incidents.map((inc) => (
            <div
              key={inc.id}
              className="pipeline-item"
              style={{
                borderColor: inc.id === selectedIncidentId ? '#38bdf8' : undefined,
              }}
            >
              <div className="provider-top">
                <strong>{inc.title}</strong>
                <span className={`badge ${inc.is_demo ? 'badge-demo' : 'badge-live'}`}>
                  {inc.is_demo ? 'DEMO SAMPLE' : 'LIVE WORKSPACE'}
                </span>
              </div>
              <div className="provider-meta">
                Region: {inc.region.toUpperCase()} · Type: {inc.disaster_type} · Positioning:{' '}
                {inc.positioning_system}
              </div>
              <div className="provider-meta">{inc.description}</div>
              <div style={{ display: 'flex', gap: '0.45rem', marginTop: '0.45rem' }}>
                <button
                  type="button"
                  className="btn btn-sm"
                  onClick={() => onSelectIncident(inc.id)}
                >
                  {inc.id === selectedIncidentId ? 'Active' : 'Open Incident'}
                </button>
                <button
                  type="button"
                  className="btn btn-sm btn-primary"
                  onClick={() => {
                    onSelectIncident(inc.id);
                    onSwitchToUpload();
                  }}
                >
                  Upload Media →
                </button>
              </div>
            </div>
          ))}
        </div>

        <h3 style={{ margin: '0.5rem 0', fontSize: '0.96rem' }}>Create New Assessment Incident</h3>
        {errorMsg && (
          <div className="banner banner-error" role="alert" style={{ marginBottom: '0.6rem' }}>
            {errorMsg}
          </div>
        )}
        <form onSubmit={handleCreate} className="form-grid">
          <div className="form-field">
            <label htmlFor="new-inc-title">Incident Title</label>
            <input
              id="new-inc-title"
              type="text"
              placeholder="e.g. Chennai North Ennore Drone Survey"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              required
            />
          </div>
          <div className="two-col-grid">
            <div className="form-field">
              <label htmlFor="new-inc-region">Region</label>
              <select
                id="new-inc-region"
                value={region}
                onChange={(e) => handleRegionSelect(e.target.value)}
              >
                <option value="chennai">Chennai</option>
                <option value="kerala">Kerala</option>
                <option value="nepal">Nepal</option>
                <option value="custom">Custom</option>
              </select>
            </div>
            <div className="form-field">
              <label htmlFor="new-inc-type">Hazard Type</label>
              <select
                id="new-inc-type"
                value={disasterType}
                onChange={(e) => setDisasterType(e.target.value)}
              >
                <option value="flood">Flood</option>
                <option value="earthquake">Earthquake</option>
                <option value="landslide">Landslide</option>
                <option value="cyclone">Cyclone</option>
                <option value="other">Other</option>
              </select>
            </div>
          </div>
          <div className="two-col-grid">
            <div className="form-field">
              <label htmlFor="new-inc-lat">Center Latitude</label>
              <input
                id="new-inc-lat"
                type="number"
                step="any"
                value={lat}
                onChange={(e) => setLat(e.target.value)}
              />
            </div>
            <div className="form-field">
              <label htmlFor="new-inc-lon">Center Longitude</label>
              <input
                id="new-inc-lon"
                type="number"
                step="any"
                value={lon}
                onChange={(e) => setLon(e.target.value)}
              />
            </div>
          </div>
          <div className="form-field">
            <label htmlFor="new-inc-desc">Description</label>
            <textarea
              id="new-inc-desc"
              rows={2}
              value={desc}
              onChange={(e) => setDesc(e.target.value)}
              placeholder="Survey scope, sensor platform, NavIC/GNSS notes…"
            />
          </div>
          <button type="submit" className="btn btn-primary" disabled={creating}>
            {creating ? 'Creating…' : '+ Create Incident'}
          </button>
        </form>
      </section>

      <section className="card" aria-label="Ground truth geolocation accuracy validation">
        <div className="section-header">
          <h2 className="section-title">Ground-Truth Positional Validation</h2>
          <span className="badge badge-navic">Mean Positional Error (m)</span>
        </div>

        <p className="provider-meta" style={{ marginTop: 0 }}>
          Measure real positional error against surveyed ground-truth coordinates. The system never claims a 10 m target unless verified by measured error below.
        </p>

        {gtError && (
          <div className="banner banner-error" role="alert" style={{ marginBottom: '0.6rem' }}>
            {gtError}
          </div>
        )}

        <form onSubmit={handleRunValidation} className="form-grid">
          <div className="form-field">
            <label htmlFor="gt-det-select">Georeferenced Detection</label>
            <select
              id="gt-det-select"
              value={gtDetectionId || detectionsWithGeo[0]?.id || ''}
              onChange={(e) => {
                setGtDetectionId(e.target.value);
                const found = detectionsWithGeo.find((d) => d.id === e.target.value);
                if (found) {
                  setGtLat(String(found.latitude));
                  setGtLon(String(found.longitude));
                }
              }}
            >
              {detectionsWithGeo.length === 0 && <option value="">No located detections</option>}
              {detectionsWithGeo.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.id} — {d.object_class} ({d.latitude.toFixed(5)}, {d.longitude.toFixed(5)})
                </option>
              ))}
            </select>
          </div>
          <div className="form-field">
            <label htmlFor="gt-label-input">Checkpoint Label</label>
            <input
              id="gt-label-input"
              type="text"
              value={gtLabel}
              onChange={(e) => setGtLabel(e.target.value)}
            />
          </div>
          <div className="two-col-grid">
            <div className="form-field">
              <label htmlFor="gt-lat-input">Reference Ground-Truth Lat</label>
              <input
                id="gt-lat-input"
                type="number"
                step="any"
                placeholder="e.g. 13.0214"
                value={gtLat}
                onChange={(e) => setGtLat(e.target.value)}
              />
            </div>
            <div className="form-field">
              <label htmlFor="gt-lon-input">Reference Ground-Truth Lon</label>
              <input
                id="gt-lon-input"
                type="number"
                step="any"
                placeholder="e.g. 80.2232"
                value={gtLon}
                onChange={(e) => setGtLon(e.target.value)}
              />
            </div>
          </div>
          <button type="submit" className="btn btn-primary" disabled={detectionsWithGeo.length === 0}>
            Measure Positional Error
          </button>
        </form>

        {gtResult && (
          <div className="pipeline-item" style={{ marginTop: '0.85rem' }}>
            <div className="provider-top">
              <strong>Measured Error Report</strong>
              <span
                className={`badge ${
                  gtResult.within_10m_target === true
                    ? 'badge-live'
                    : gtResult.within_10m_target === false
                    ? 'badge-high'
                    : 'badge-unconfigured'
                }`}
              >
                {gtResult.mean_positional_error_m !== null
                  ? `Mean: ${gtResult.mean_positional_error_m} m`
                  : 'Unmeasured'}
              </span>
            </div>
            <div className="provider-meta">{gtResult.measurement_note}</div>
            {gtResult.within_10m_target !== null && (
              <div className="provider-meta">
                ≤ 10 m benchmark met: <strong>{gtResult.within_10m_target ? 'YES (measured)' : 'NO'}</strong>
              </div>
            )}
          </div>
        )}
      </section>
    </div>
  );
}
