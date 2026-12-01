import React from 'react';

export default function AISummaryCard({ summary }) {
  if (!summary) return null;

  return (
    <section className="card" aria-label="AI grounded incident summary">
      <div className="section-header">
        <h2 className="section-title">Grounded Incident Summary</h2>
        <span className={`badge ${summary.mode === 'gemini' ? 'badge-live' : 'badge-medium'}`}>
          {summary.mode === 'gemini' ? `GEMINI (${summary.model_name})` : 'DETERMINISTIC FALLBACK'}
        </span>
      </div>

      <p style={{ marginTop: 0, fontSize: '0.92rem' }}>{summary.executive_summary}</p>

      <div style={{ display: 'grid', gap: '0.55rem', fontSize: '0.84rem' }}>
        <div>
          <strong>Key Verified Observations ({summary.grounded_detection_count} records):</strong>
          <ul style={{ margin: '0.25rem 0 0 1.2rem', padding: 0 }}>
            {summary.key_observations.map((obs, idx) => (
              <li key={idx}>{obs}</li>
            ))}
          </ul>
        </div>

        <div>
          <strong style={{ color: '#fde68a' }}>Uncertainty &amp; Limitations:</strong>
          <ul style={{ margin: '0.25rem 0 0 1.2rem', padding: 0 }}>
            {summary.uncertainty_and_limitations.map((lim, idx) => (
              <li key={idx}>{lim}</li>
            ))}
          </ul>
        </div>

        <div>
          <strong style={{ color: '#7dd3fc' }}>Analyst Verification Checks:</strong>
          <ul style={{ margin: '0.25rem 0 0 1.2rem', padding: 0 }}>
            {summary.recommended_verification_checks.map((chk, idx) => (
              <li key={idx}>{chk}</li>
            ))}
          </ul>
        </div>
      </div>

      <p className="provider-meta" style={{ marginBottom: 0, marginTop: '0.65rem' }}>
        {summary.disclaimer}
      </p>
    </section>
  );
}
