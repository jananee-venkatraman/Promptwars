import React from 'react';

const TABS = [
  { id: 'dashboard', label: 'Dashboard' },
  { id: 'upload', label: 'Upload' },
  { id: 'incidents', label: 'Incidents' },
  { id: 'analytics', label: 'Analytics' },
];

export default function Header({
  activeTab,
  onTabChange,
  regionFocus,
  onRegionChange,
  incidents,
  selectedIncidentId,
  onSelectIncident,
  modeLabel,
  onRefreshFeeds,
  loadingProviders,
}) {
  const modeClass =
    modeLabel === 'LIVE' ? 'badge-live' : modeLabel === 'HYBRID' ? 'badge-hybrid' : 'badge-demo';
  const modeText =
    modeLabel === 'LIVE'
      ? 'LIVE ANALYSIS'
      : modeLabel === 'HYBRID'
      ? 'HYBRID (DEMO + UPLOAD)'
      : 'DEMO MODE (SAMPLE DATA)';

  return (
    <header className="top-header" role="banner">
      <div className="header-row">
        <div className="brand">
          <div className="brand-icon" aria-hidden="true">
            AG
          </div>
          <div>
            <h1 className="brand-title">AegisGeo — Agentic Disaster Assessment &amp; Response</h1>
            <p className="brand-subtitle">
              Chennai Regional Focus · NavIC/IRNSS + GeoTIFF Positioning · Copernicus EMS, NDMA SACHET, BIPAD
            </p>
          </div>
        </div>

        <div className="header-controls">
          <div className="control-group">
            <label htmlFor="region-focus-select">Region Filter</label>
            <select
              id="region-focus-select"
              value={regionFocus}
              onChange={(e) => onRegionChange(e.target.value)}
            >
              <option value="chennai">Chennai Region (Default)</option>
              <option value="kerala">Kerala (Monsoon / Flood)</option>
              <option value="nepal">Nepal (Earthquake / BIPAD)</option>
              <option value="all">All Regions</option>
            </select>
          </div>

          <div className="control-group">
            <label htmlFor="incident-selector">Active Incident</label>
            <select
              id="incident-selector"
              value={selectedIncidentId || ''}
              onChange={(e) => onSelectIncident(e.target.value)}
            >
              {incidents.map((inc) => (
                <option key={inc.id} value={inc.id}>
                  {inc.title}
                </option>
              ))}
            </select>
          </div>

          <span className={`badge ${modeClass}`} aria-label={`System mode: ${modeText}`}>
            <span aria-hidden="true">{modeLabel === 'LIVE' ? '●' : '◆'}</span>
            {modeText}
          </span>
        </div>
      </div>

      <div className="nav-bar">
        <nav className="nav-tabs" aria-label="Primary sections">
          {TABS.map((tab) => (
            <button
              key={tab.id}
              type="button"
              className={`nav-tab ${activeTab === tab.id ? 'active' : ''}`}
              aria-current={activeTab === tab.id ? 'page' : undefined}
              onClick={() => onTabChange(tab.id)}
            >
              {tab.label}
            </button>
          ))}
        </nav>

        <button
          type="button"
          className="btn btn-sm"
          onClick={onRefreshFeeds}
          disabled={loadingProviders}
        >
          {loadingProviders ? 'Refreshing Feeds…' : '↻ Refresh External Feeds'}
        </button>
      </div>
    </header>
  );
}
