import React, { useState } from 'react';

const STATUS_STYLE = {
  live: { cls: 'badge-live', label: 'LIVE' },
  stale: { cls: 'badge-stale', label: 'STALE' },
  unavailable: { cls: 'badge-unavailable', label: 'UNAVAILABLE' },
  unconfigured: { cls: 'badge-unconfigured', label: 'UNCONFIGURED' },
  demo_fallback: { cls: 'badge-demo', label: 'DEMO FALLBACK' },
};

export default function DataSourcesPanel({ providers, loading, error }) {
  const [expandedId, setExpandedId] = useState(null);

  return (
    <section className="card" aria-label="External data providers and feed freshness">
      <div className="section-header">
        <h2 className="section-title">External Data Feeds &amp; Attribution</h2>
        <span className="provider-meta">
          Refreshes on feed updates (not continuous live video)
        </span>
      </div>

      {error && (
        <div className="banner banner-error" role="alert">
          <span>Provider status API error: {error}</span>
        </div>
      )}

      {loading && (!providers || providers.length === 0) ? (
        <div className="banner">Loading external provider feeds…</div>
      ) : (
        <div className="provider-list">
          {(providers || []).map((prov) => {
            const st = STATUS_STYLE[prov.status] || STATUS_STYLE.unavailable;
            const isOpen = expandedId === prov.id;
            return (
              <div key={prov.id} className="provider-item">
                <div className="provider-top">
                  <div>
                    <strong>{prov.name}</strong>
                    <div className="provider-meta">{prov.category}</div>
                  </div>
                  <span className={`badge ${st.cls}`}>{st.label}</span>
                </div>

                <div className="provider-meta">
                  Freshness: <strong>{prov.freshness}</strong>
                  {prov.last_updated ? ` · Updated: ${prov.last_updated}` : ''}
                </div>
                <div className="provider-meta">Attribution: {prov.attribution}</div>

                {prov.error_detail && (
                  <div className="provider-meta" style={{ color: '#fcd34d' }}>
                    Notice: {prov.error_detail}
                  </div>
                )}

                <div style={{ display: 'flex', gap: '0.5rem', marginTop: '0.45rem', flexWrap: 'wrap' }}>
                  <a
                    href={prov.official_url}
                    target="_blank"
                    rel="noreferrer"
                    className="btn btn-sm"
                  >
                    Official Source ↗
                  </a>
                  {prov.layers && prov.layers.length > 0 && (
                    <button
                      type="button"
                      className="btn btn-sm"
                      aria-expanded={isOpen}
                      onClick={() => setExpandedId(isOpen ? null : prov.id)}
                    >
                      {isOpen ? 'Hide Items' : `View Items (${prov.layers.length})`}
                    </button>
                  )}
                </div>

                {isOpen && prov.layers && prov.layers.length > 0 && (
                  <div style={{ marginTop: '0.55rem', display: 'grid', gap: '0.4rem' }}>
                    {prov.layers.slice(0, 5).map((item) => (
                      <div
                        key={item.id}
                        style={{
                          padding: '0.45rem 0.6rem',
                          borderRadius: '6px',
                          background: '#091326',
                          border: '1px solid #233862',
                          fontSize: '0.79rem',
                        }}
                      >
                        <div>
                          <strong>{item.title}</strong> ({item.status})
                        </div>
                        <div className="provider-meta">
                          {item.region} · {item.severity || 'Info'}
                          {item.issued_at ? ` · ${item.issued_at}` : ''}
                          {item.version ? ` · ${item.version}` : ''}
                        </div>
                        <div className="provider-meta">{item.area_description}</div>
                        <a href={item.official_url} target="_blank" rel="noreferrer">
                          Official Record ↗
                        </a>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}
