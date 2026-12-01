import React from 'react';

const STATUS_BADGE = {
  completed: 'badge-live',
  fallback: 'badge-demo',
  skipped: 'badge-unconfigured',
  error: 'badge-unavailable',
};

export default function AgentPipelinePanel({ steps, lastAnalyzedAt }) {
  return (
    <section className="card" aria-label="Agentic workflow pipeline status">
      <div className="section-header">
        <h2 className="section-title">Modular Agentic Pipeline</h2>
        <span className="provider-meta">
          {lastAnalyzedAt ? `Last run: ${new Date(lastAnalyzedAt).toLocaleString()}` : 'Not run yet'}
        </span>
      </div>

      {!steps || steps.length === 0 ? (
        <div className="banner">
          <span>Upload media and run analysis to view live 6-agent execution telemetry.</span>
        </div>
      ) : (
        <div className="pipeline-list">
          {steps.map((step) => (
            <div key={step.step_number} className="pipeline-item">
              <div className="provider-top">
                <strong>
                  {step.step_number}. {step.agent_name}
                </strong>
                <span className={`badge ${STATUS_BADGE[step.status] || 'badge-medium'}`}>
                  {step.status.toUpperCase()} · {step.duration_ms} ms
                </span>
              </div>
              <div className="provider-meta">{step.summary}</div>
              {step.uncertainty_note && (
                <div className="provider-meta" style={{ color: '#fde68a' }}>
                  Uncertainty: {step.uncertainty_note}
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
