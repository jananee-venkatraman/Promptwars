import React, { useState } from 'react';
import { getExportUrl } from '../api';

const TIER_BADGE = {
  CRITICAL: { cls: 'badge-critical', icon: '▲' },
  HIGH: { cls: 'badge-high', icon: '◆' },
  MEDIUM: { cls: 'badge-medium', icon: '●' },
  LOW: { cls: 'badge-low', icon: '■' },
};

export default function DetectionsTable({
  incidentId,
  detections,
  allDetectionsCount,
  classFilter,
  onClassFilterChange,
  priorityFilter,
  onPriorityFilterChange,
  timeFilter,
  onTimeFilterChange,
  selectedDetectionId,
  onSelectDetection,
}) {
  const [expandedId, setExpandedId] = useState(null);

  const uniqueClasses = Array.from(new Set((detections || []).map((d) => d.object_class)));

  return (
    <section className="card" aria-label="Detections and priority assessment table">
      <div className="section-header">
        <h2 className="section-title">
          Detections &amp; Transparent Priority Breakdown ({detections.length}/{allDetectionsCount})
        </h2>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.45rem' }}>
          <a
            className="btn btn-sm"
            href={getExportUrl(incidentId, 'geojson')}
            download
          >
            ⬇ Export GeoJSON
          </a>
          <a
            className="btn btn-sm"
            href={getExportUrl(incidentId, 'csv')}
            download
          >
            ⬇ Export CSV
          </a>
        </div>
      </div>

      <div className="map-toolbar" role="group" aria-label="Detection filters">
        <div className="control-group">
          <label htmlFor="filter-priority">Priority Tier</label>
          <select
            id="filter-priority"
            value={priorityFilter}
            onChange={(e) => onPriorityFilterChange(e.target.value)}
          >
            <option value="ALL">All Priorities</option>
            <option value="CRITICAL">▲ CRITICAL</option>
            <option value="HIGH">◆ HIGH</option>
            <option value="MEDIUM">● MEDIUM</option>
            <option value="LOW">■ LOW</option>
          </select>
        </div>

        <div className="control-group">
          <label htmlFor="filter-class">Object Class</label>
          <select
            id="filter-class"
            value={classFilter}
            onChange={(e) => onClassFilterChange(e.target.value)}
          >
            <option value="ALL">All Classes</option>
            {uniqueClasses.map((cls) => (
              <option key={cls} value={cls}>
                {cls}
              </option>
            ))}
          </select>
        </div>

        <div className="control-group">
          <label htmlFor="filter-time">Timestamp Window</label>
          <select
            id="filter-time"
            value={timeFilter}
            onChange={(e) => onTimeFilterChange(e.target.value)}
          >
            <option value="ALL">All Timestamps</option>
            <option value="24H">Last 24 Hours</option>
            <option value="1H">Last 1 Hour</option>
          </select>
        </div>
      </div>

      {detections.length === 0 ? (
        <div className="banner">
          <span>No detections match the current filters (or no imagery analyzed yet).</span>
        </div>
      ) : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Priority</th>
                <th>Class &amp; Assessment</th>
                <th>Coordinates / NavIC-CRS</th>
                <th>Source &amp; Time</th>
                <th>Factors</th>
              </tr>
            </thead>
            <tbody>
              {detections.map((det) => {
                const badge = TIER_BADGE[det.priority_tier] || TIER_BADGE.LOW;
                const isExpanded = expandedId === det.id;
                const isSelected = selectedDetectionId === det.id;
                return (
                  <React.Fragment key={det.id}>
                    <tr className={isSelected ? 'selected-row' : ''}>
                      <td>
                        <span className={`badge ${badge.cls}`}>
                          <span aria-hidden="true">{badge.icon}</span>
                          {det.priority_tier} ({det.priority_score})
                        </span>
                        {det.provenance?.is_demo && (
                          <div style={{ marginTop: '0.25rem' }}>
                            <span className="badge badge-demo">DEMO</span>
                          </div>
                        )}
                      </td>
                      <td>
                        <strong>{det.object_class}</strong> ({Math.round(det.confidence * 100)}%)
                        <div className="provider-meta">{det.assessment_label}</div>
                        <div className="provider-meta">
                          BBox px: [{det.bbox_pixel.map((n) => Math.round(n)).join(', ')}]
                        </div>
                      </td>
                      <td>
                        {det.latitude !== null && det.longitude !== null ? (
                          <div>
                            <code>
                              {det.latitude.toFixed(5)}, {det.longitude.toFixed(5)}
                            </code>
                            <div className="provider-meta">
                              <span className="badge badge-navic">{det.geolocation.status}</span>
                            </div>
                            <div className="provider-meta">
                              {det.geolocation.constellation || det.geolocation.crs}
                            </div>
                          </div>
                        ) : (
                          <div>
                            <span className="badge badge-unavailable">location unavailable</span>
                            <div className="provider-meta">{det.geolocation.notes}</div>
                          </div>
                        )}
                      </td>
                      <td>
                        <div>{det.source_media}</div>
                        {det.frame_index !== null && det.frame_index !== undefined && (
                          <div className="provider-meta">Frame #{det.frame_index}</div>
                        )}
                        <div className="provider-meta">{det.timestamp}</div>
                      </td>
                      <td>
                        <div style={{ display: 'flex', flexDirection: 'column', gap: '0.35rem' }}>
                          <button
                            type="button"
                            className="btn btn-sm"
                            aria-expanded={isExpanded}
                            onClick={() => {
                              setExpandedId(isExpanded ? null : det.id);
                              onSelectDetection && onSelectDetection(det);
                            }}
                          >
                            {isExpanded ? 'Hide Factors' : 'Inspect Score'}
                          </button>
                        </div>
                      </td>
                    </tr>
                    {isExpanded && (
                      <tr>
                        <td colSpan={5} style={{ background: '#091326' }}>
                          <div style={{ display: 'grid', gap: '0.5rem', padding: '0.35rem 0' }}>
                            <strong>
                              Priority Factor Breakdown — Total: {det.priority_breakdown.total_score}/100 (
                              {det.priority_breakdown.tier})
                            </strong>
                            <div className="provider-meta">
                              Overall Uncertainty: {det.priority_breakdown.overall_uncertainty}
                            </div>
                            {det.priority_breakdown.factors.map((f) => (
                              <div key={f.name} className="pipeline-item">
                                <div className="provider-top">
                                  <span>
                                    <strong>{f.name}</strong> (raw: <code>{String(f.raw_value)}</code>)
                                  </span>
                                  <span>
                                    <strong>
                                      {f.contribution} / {f.max_contribution} pts
                                    </strong>
                                  </span>
                                </div>
                                <div className="factor-bar-bg">
                                  <div
                                    className="factor-bar-fill"
                                    style={{
                                      width: `${Math.min(100, (f.contribution / Math.max(1, f.max_contribution)) * 100)}%`,
                                    }}
                                  />
                                </div>
                                <div className="provider-meta">
                                  {f.explanation} · <em>Uncertainty: {f.uncertainty}</em>
                                </div>
                              </div>
                            ))}
                          </div>
                        </td>
                      </tr>
                    )}
                  </React.Fragment>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
