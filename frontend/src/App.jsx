import React, { useEffect, useMemo, useState } from 'react';
import {
  fetchIncidentResults,
  fetchIncidents,
  fetchProvidersStatus,
} from './api';
import Header from './components/Header';
import SummaryCards from './components/SummaryCards';
import MapPanel from './components/MapPanel';
import DetectionsTable from './components/DetectionsTable';
import AgentPipelinePanel from './components/AgentPipelinePanel';
import DataSourcesPanel from './components/DataSourcesPanel';
import AISummaryCard from './components/AISummaryCard';
import UploadPanel from './components/UploadPanel';
import IncidentsView from './components/IncidentsView';
import AnalyticsView from './components/AnalyticsView';

export default function App() {
  const [activeTab, setActiveTab] = useState('dashboard');
  const [regionFocus, setRegionFocus] = useState('chennai');
  const [incidents, setIncidents] = useState([]);
  const [selectedIncidentId, setSelectedIncidentId] = useState('demo-chennai-flood');
  const [analysis, setAnalysis] = useState(null);
  const [providers, setProviders] = useState([]);

  const [loadingAnalysis, setLoadingAnalysis] = useState(true);
  const [loadingProviders, setLoadingProviders] = useState(true);
  const [apiError, setApiError] = useState('');
  const [providerError, setProviderError] = useState('');

  const [classFilter, setClassFilter] = useState('ALL');
  const [priorityFilter, setPriorityFilter] = useState('ALL');
  const [timeFilter, setTimeFilter] = useState('ALL');
  const [selectedDetection, setSelectedDetection] = useState(null);

  async function loadIncidentsList() {
    const list = await fetchIncidents();
    setIncidents(list);
    return list;
  }

  async function loadIncidentDetail(incId) {
    if (!incId) return;
    setLoadingAnalysis(true);
    setApiError('');
    try {
      const data = await fetchIncidentResults(incId);
      setAnalysis(data);
      setSelectedDetection(null);
    } catch (err) {
      setApiError(err.message || 'Failed to load incident analysis.');
    } finally {
      setLoadingAnalysis(false);
    }
  }

  async function loadProviders(region) {
    setLoadingProviders(true);
    setProviderError('');
    try {
      const data = await fetchProvidersStatus(region);
      setProviders(data);
    } catch (err) {
      setProviderError(err.message || 'Unable to query provider feeds.');
    } finally {
      setLoadingProviders(false);
    }
  }

  useEffect(() => {
    (async () => {
      try {
        const list = await loadIncidentsList();
        const defaultInc =
          list.find((i) => i.region === 'chennai') || list[0];
        if (defaultInc) {
          setSelectedIncidentId(defaultInc.id);
          await loadIncidentDetail(defaultInc.id);
        }
      } catch (err) {
        setApiError(err.message || 'Backend API unreachable.');
        setLoadingAnalysis(false);
      }
    })();
  }, []);

  useEffect(() => {
    loadProviders(regionFocus);
  }, [regionFocus]);

  function handleRegionChange(nextRegion) {
    setRegionFocus(nextRegion);
    const matching = incidents.find((i) => i.region === nextRegion);
    if (matching) {
      setSelectedIncidentId(matching.id);
      loadIncidentDetail(matching.id);
    }
  }

  function handleSelectIncident(incId) {
    setSelectedIncidentId(incId);
    loadIncidentDetail(incId);
  }

  function handleIncidentCreated(created) {
    setIncidents((prev) => [created, ...prev]);
    setSelectedIncidentId(created.id);
    loadIncidentDetail(created.id);
  }

  function handleAnalysisComplete(updated) {
    setAnalysis(updated);
    setIncidents((prev) =>
      prev.map((i) => (i.id === updated.incident.id ? updated.incident : i))
    );
    setActiveTab('dashboard');
  }

  const filteredDetections = useMemo(() => {
    const all = analysis?.detections || [];
    const nowMs = Date.now();
    return all.filter((d) => {
      if (priorityFilter !== 'ALL' && d.priority_tier !== priorityFilter) return false;
      if (classFilter !== 'ALL' && d.object_class !== classFilter) return false;
      if (timeFilter !== 'ALL' && d.timestamp) {
        const tsMs = Date.parse(d.timestamp);
        if (!Number.isNaN(tsMs)) {
          const maxAgeMs = timeFilter === '1H' ? 3600_000 : 24 * 3600_000;
          if (nowMs - tsMs > maxAgeMs && !d.provenance?.is_demo) return false;
        }
      }
      return true;
    });
  }, [analysis, priorityFilter, classFilter, timeFilter]);

  const modeLabel = analysis?.mode_label || 'DEMO';

  return (
    <div className="app-shell">
      <a href="#main-content" className="skip-link">
        Skip to main dashboard content
      </a>

      <Header
        activeTab={activeTab}
        onTabChange={setActiveTab}
        regionFocus={regionFocus}
        onRegionChange={handleRegionChange}
        incidents={incidents}
        selectedIncidentId={selectedIncidentId}
        onSelectIncident={handleSelectIncident}
        modeLabel={modeLabel}
        onRefreshFeeds={() => loadProviders(regionFocus)}
        loadingProviders={loadingProviders}
      />

      <main id="main-content" className="main-content">
        {analysis?.incident?.is_demo && (
          <div className="banner banner-demo" role="status">
            <span>
              <strong>DEMO SCENARIO ACTIVE:</strong> Displaying clearly labeled sample records for{' '}
              <em>{analysis.incident.title}</em>. Sample metrics are for prototype evaluation only and are NOT live emergency intelligence.
            </span>
            <button
              type="button"
              className="btn btn-sm btn-primary"
              onClick={() => setActiveTab('upload')}
            >
              Upload Real Imagery →
            </button>
          </div>
        )}

        {apiError && (
          <div className="banner banner-error" role="alert">
            <span>
              <strong>API Error:</strong> {apiError}
            </span>
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => loadIncidentDetail(selectedIncidentId)}
            >
              Retry
            </button>
          </div>
        )}

        {loadingAnalysis && !analysis ? (
          <div className="card">Loading disaster assessment workspace…</div>
        ) : (
          <>
            <SummaryCards analysis={analysis} providers={providers} />

            {activeTab === 'dashboard' && (
              <div className="dashboard-grid">
                <div className="stack-col">
                  <MapPanel
                    analysis={analysis}
                    detections={filteredDetections}
                    selectedDetectionId={selectedDetection?.id}
                    onSelectDetection={setSelectedDetection}
                  />

                  <DetectionsTable
                    incidentId={selectedIncidentId}
                    detections={filteredDetections}
                    allDetectionsCount={(analysis?.detections || []).length}
                    classFilter={classFilter}
                    onClassFilterChange={setClassFilter}
                    priorityFilter={priorityFilter}
                    onPriorityFilterChange={setPriorityFilter}
                    timeFilter={timeFilter}
                    onTimeFilterChange={setTimeFilter}
                    selectedDetectionId={selectedDetection?.id}
                    onSelectDetection={setSelectedDetection}
                  />
                </div>

                <div className="stack-col">
                  <AISummaryCard summary={analysis?.ai_summary} />
                  <AgentPipelinePanel
                    steps={analysis?.pipeline_steps}
                    lastAnalyzedAt={analysis?.last_analyzed_at}
                  />
                  <DataSourcesPanel
                    providers={providers}
                    loading={loadingProviders}
                    error={providerError}
                  />
                </div>
              </div>
            )}

            {activeTab === 'upload' && (
              <UploadPanel
                incident={analysis?.incident}
                analysis={analysis}
                onAnalysisComplete={handleAnalysisComplete}
              />
            )}

            {activeTab === 'incidents' && (
              <IncidentsView
                incidents={incidents}
                selectedIncidentId={selectedIncidentId}
                onSelectIncident={handleSelectIncident}
                onIncidentCreated={handleIncidentCreated}
                analysis={analysis}
                onSwitchToUpload={() => setActiveTab('upload')}
              />
            )}

            {activeTab === 'analytics' && (
              <AnalyticsView analysis={analysis} providers={providers} />
            )}
          </>
        )}
      </main>

      <footer className="footer">
        AegisGeo Prototype · Not certified for real-world emergency dispatch · OpenStreetMap / OpenTopoMap / CARTO basemaps · Copernicus EMS, NDMA SACHET &amp; Nepal BIPAD API adapters
      </footer>
    </div>
  );
}
