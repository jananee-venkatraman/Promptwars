import React from 'react';

export default function SummaryCards({ analysis, providers }) {
  const detections = analysis?.detections || [];
  const total = detections.length;
  const criticalCount = detections.filter((d) => d.priority_tier === 'CRITICAL').length;
  const highCount = detections.filter((d) => d.priority_tier === 'HIGH').length;
  const peopleCount = detections.filter((d) => d.object_class === 'person').length;
  const reviewCount = detections.filter((d) => d.needs_review).length;
  const navicCount = detections.filter(
    (d) =>
      d.geolocation?.status === 'navic_verified' ||
      (d.geolocation?.constellation || '').toLowerCase().includes('navic')
  ).length;
  const unlocatedCount = detections.filter(
    (d) => d.geolocation?.status === 'location unavailable'
  ).length;
  const liveFeeds = (providers || []).filter((p) => p.status === 'live').length;

  return (
    <section className="summary-grid" aria-label="Assessment summary metrics">
      <div className="card stat-card">
        <div className="stat-label">Total Detections</div>
        <div className="stat-value">{total}</div>
        <div className="stat-sub">
          {analysis?.incident?.is_demo ? 'DEMO sample fixture + uploads' : 'Uploaded media analysis'}
        </div>
      </div>

      <div className="card stat-card critical">
        <div className="stat-label">Urgent / Critical Priority</div>
        <div className="stat-value">{criticalCount}</div>
        <div className="stat-sub">HIGH tier: {highCount} · Transparent 5-factor score</div>
      </div>

      <div className="card stat-card amber">
        <div className="stat-label">People &amp; Review Flags</div>
        <div className="stat-value">{peopleCount}</div>
        <div className="stat-sub">{reviewCount} item(s) marked &ldquo;needs review&rdquo;</div>
      </div>

      <div className="card stat-card teal">
        <div className="stat-label">NavIC / CRS Positioning</div>
        <div className="stat-value">{navicCount}</div>
        <div className="stat-sub">
          NavIC-tagged · {unlocatedCount} location unavailable
        </div>
      </div>

      <div className="card stat-card">
        <div className="stat-label">External Feeds Live</div>
        <div className="stat-value">
          {liveFeeds} / {(providers || []).length || 5}
        </div>
        <div className="stat-sub">Copernicus, SACHET, BIPAD, Flood Hub, Routing</div>
      </div>
    </section>
  );
}
