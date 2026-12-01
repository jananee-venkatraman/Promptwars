import React from 'react';

export default function AnalyticsView({ analysis, providers }) {
  const detections = analysis?.detections || [];

  const classCounts = detections.reduce((acc, d) => {
    acc[d.object_class] = (acc[d.object_class] || 0) + 1;
    return acc;
  }, {});

  const geoCounts = detections.reduce((acc, d) => {
    const k = d.geolocation?.status || 'location unavailable';
    acc[k] = (acc[k] || 0) + 1;
    return acc;
  }, {});

  const tierCounts = detections.reduce((acc, d) => {
    acc[d.priority_tier] = (acc[d.priority_tier] || 0) + 1;
    return acc;
  }, {});

  const maxClass = Math.max(1, ...Object.values(classCounts));
  const maxGeo = Math.max(1, ...Object.values(geoCounts));

  return (
    <div className="two-col-grid">
      <section className="card" aria-label="Detection class and priority analytics">
        <div className="section-header">
          <h2 className="section-title">Detection Class &amp; Priority Distribution</h2>
          {analysis?.incident?.is_demo && <span className="badge badge-demo">DEMO SAMPLE</span>}
        </div>

        {detections.length === 0 ? (
          <div className="banner">No detections available to chart for this incident.</div>
        ) : (
          <div className="pipeline-list">
            <div className="pipeline-item">
              <strong>By Priority Tier</strong>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.5rem', marginTop: '0.45rem' }}>
                {['CRITICAL', 'HIGH', 'MEDIUM', 'LOW'].map((tier) => (
                  <span key={tier} className={`badge badge-${tier.toLowerCase()}`}>
                    {tier}: {tierCounts[tier] || 0}
                  </span>
                ))}
              </div>
            </div>

            {Object.entries(classCounts).map(([cls, count]) => (
              <div key={cls} className="pipeline-item">
                <div className="provider-top">
                  <strong>{cls}</strong>
                  <span>{count}</span>
                </div>
                <div className="factor-bar-bg">
                  <div
                    className="factor-bar-fill"
                    style={{ width: `${(count / maxClass) * 100}%` }}
                  />
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      <section className="card" aria-label="Geolocation and NavIC constellation analytics">
        <div className="section-header">
          <h2 className="section-title">Positioning Method &amp; Provider Health</h2>
        </div>

        <div className="pipeline-list">
          {Object.entries(geoCounts).map(([status, count]) => (
            <div key={status} className="pipeline-item">
              <div className="provider-top">
                <strong>{status}</strong>
                <span>{count} record(s)</span>
              </div>
              <div className="factor-bar-bg">
                <div
                  className="factor-bar-fill"
                  style={{ width: `${(count / maxGeo) * 100}%` }}
                />
              </div>
            </div>
          ))}

          <div className="pipeline-item">
            <strong>Priority Scoring Model Weights (Transparent)</strong>
            <div className="provider-meta">
              People Detected: 35 pts · Possible Damage (Needs Review): 25 pts · Affected Structures: 15 pts · Road Access Risk: 15 pts · Facility Distance: 10 pts
            </div>
          </div>

          <div className="pipeline-item">
            <strong>Configured Provider Summary</strong>
            <div className="provider-meta">
              {(providers || []).map((p) => `${p.name}: ${p.status.toUpperCase()}`).join(' · ')}
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}
