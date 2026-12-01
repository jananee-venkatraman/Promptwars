import React, { useEffect, useRef, useState } from 'react';
import L from 'leaflet';

const TIER_COLORS = {
  CRITICAL: '#ef4444',
  HIGH: '#f59e0b',
  MEDIUM: '#38bdf8',
  LOW: '#94a3b8',
};

const TIER_GLYPH = {
  CRITICAL: '▲',
  HIGH: '◆',
  MEDIUM: '●',
  LOW: '■',
};

function escapeHtml(str) {
  return String(str ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

export default function MapPanel({
  analysis,
  detections,
  selectedDetectionId,
  onSelectDetection,
}) {
  const mapContainerRef = useRef(null);
  const mapInstanceRef = useRef(null);
  const layersGroupRef = useRef(null);
  const baseLayersRef = useRef({});

  const [baseMapKey, setBaseMapKey] = useState('osm');
  const [showDetections, setShowDetections] = useState(true);
  const [showAffected, setShowAffected] = useState(true);
  const [showFacilities, setShowFacilities] = useState(true);
  const [showRoutes, setShowRoutes] = useState(true);
  const [showGroundTruth, setShowGroundTruth] = useState(true);

  const incident = analysis?.incident;

  // Initialize Leaflet map once
  useEffect(() => {
    if (!mapContainerRef.current || mapInstanceRef.current) return;

    const map = L.map(mapContainerRef.current, {
      center: [13.0358, 80.2365],
      zoom: 12,
      zoomControl: true,
    });

    const osmLayer = L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution: '&copy; OpenStreetMap contributors',
      maxZoom: 19,
    });
    const topoLayer = L.tileLayer('https://{s}.tile.opentopomap.org/{z}/{x}/{y}.png', {
      attribution: '&copy; OpenStreetMap contributors, SRTM | &copy; OpenTopoMap (CC-BY-SA)',
      maxZoom: 17,
    });
    const cartoDarkLayer = L.tileLayer(
      'https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png',
      {
        attribution: '&copy; OpenStreetMap contributors &copy; CARTO',
        maxZoom: 19,
      }
    );

    baseLayersRef.current = {
      osm: osmLayer,
      topo: topoLayer,
      dark: cartoDarkLayer,
    };
    osmLayer.addTo(map);

    const group = L.layerGroup().addTo(map);
    mapInstanceRef.current = map;
    layersGroupRef.current = group;

    return () => {
      map.remove();
      mapInstanceRef.current = null;
      layersGroupRef.current = null;
    };
  }, []);

  // Switch open-source basemap
  useEffect(() => {
    const map = mapInstanceRef.current;
    const bases = baseLayersRef.current;
    if (!map || !bases.osm) return;
    Object.values(bases).forEach((layer) => {
      if (map.hasLayer(layer)) map.removeLayer(layer);
    });
    const chosen = bases[baseMapKey] || bases.osm;
    chosen.addTo(map);
  }, [baseMapKey]);

  // Recenter when incident changes
  useEffect(() => {
    const map = mapInstanceRef.current;
    if (!map || !incident) return;
    map.setView([incident.center_lat, incident.center_lon], incident.zoom || 12);
  }, [incident?.id]);

  // Render overlays
  useEffect(() => {
    const map = mapInstanceRef.current;
    const group = layersGroupRef.current;
    if (!map || !group || !incident) return;

    group.clearLayers();

    // 1. Affected area polygons
    if (showAffected && incident.affected_area_geojson) {
      L.geoJSON(incident.affected_area_geojson, {
        style: (feature) => {
          const sev = feature?.properties?.severity;
          const color = sev === 'CRITICAL' ? '#ef4444' : '#f59e0b';
          return {
            color,
            weight: 2,
            dashArray: '6 4',
            fillColor: color,
            fillOpacity: 0.16,
          };
        },
        onEachFeature: (feature, layer) => {
          const name = feature?.properties?.name || 'Affected Area';
          const sev = feature?.properties?.severity || 'REVIEW';
          layer.bindPopup(
            `<strong>${escapeHtml(name)}</strong><br/>Severity: ${escapeHtml(sev)}<br/><small>Overlay for situational review</small>`
          );
        },
      }).addTo(group);
    }

    // 2. Road routes
    if (showRoutes && analysis?.routes) {
      analysis.routes.forEach((route) => {
        if (!route.geometry_geojson) return;
        L.geoJSON(route.geometry_geojson, {
          style: {
            color: route.status === 'ok' ? '#38bdf8' : '#f59e0b',
            weight: 4,
            opacity: 0.85,
            dashArray: route.status === 'ok' ? undefined : '8 6',
          },
        })
          .bindPopup(
            `<strong>Route to ${escapeHtml(route.to_facility)}</strong><br/>` +
              `Provider: ${escapeHtml(route.provider_name)}<br/>` +
              `Distance: ${route.distance_km ?? 'N/A'} km` +
              (route.estimated_minutes ? ` (~${route.estimated_minutes} min)` : '') +
              `<br/><small>${escapeHtml(route.road_condition_disclaimer)}</small>`
          )
          .addTo(group);
      });
    }

    // 3. Response facilities
    if (showFacilities && incident.facilities) {
      incident.facilities.forEach((fac) => {
        const icon = L.divIcon({
          className: 'custom-fac-icon',
          html: `<div style="background:#0f172a;color:#5eead4;border:2px solid #14b8a6;border-radius:6px;padding:2px 6px;font-size:11px;font-weight:700;white-space:nowrap;">✚ ${escapeHtml(
            fac.kind.toUpperCase()
          )}</div>`,
          iconSize: [74, 24],
          iconAnchor: [37, 12],
        });
        L.marker([fac.latitude, fac.longitude], { icon })
          .bindPopup(
            `<strong>${escapeHtml(fac.name)}</strong><br/>Type: ${escapeHtml(fac.kind)}<br/>` +
              (fac.is_demo ? '<em>DEMO Reference Facility</em>' : 'Facility Reference')
          )
          .addTo(group);
      });
    }

    // 4. Ground-truth validation checkpoints
    if (showGroundTruth && incident.ground_truth_points) {
      incident.ground_truth_points.forEach((gt) => {
        L.circleMarker([gt.latitude, gt.longitude], {
          radius: 7,
          color: '#22c55e',
          fillColor: '#16a34a',
          fillOpacity: 0.75,
          weight: 2,
        })
          .bindPopup(
            `<strong>Ground-Truth Pin: ${escapeHtml(gt.label)}</strong><br/>` +
              `${gt.latitude.toFixed(5)}, ${gt.longitude.toFixed(5)}`
          )
          .addTo(group);
      });
    }

    // 5. Georeferenced / NavIC Detections
    if (showDetections) {
      detections
        .filter((d) => d.latitude !== null && d.longitude !== null)
        .forEach((det) => {
          const color = TIER_COLORS[det.priority_tier] || '#38bdf8';
          const glyph = TIER_GLYPH[det.priority_tier] || '●';
          const isSelected = det.id === selectedDetectionId;
          const marker = L.circleMarker([det.latitude, det.longitude], {
            radius: isSelected ? 12 : 9,
            color: isSelected ? '#ffffff' : color,
            fillColor: color,
            fillOpacity: 0.88,
            weight: isSelected ? 3 : 2,
          });
          const popupHtml = `
            <div style="min-width:220px;font-size:12px;">
              <div><strong>${glyph} ${escapeHtml(det.priority_tier)} (${det.priority_score})</strong> — ${escapeHtml(
            det.object_class
          )}</div>
              <div style="margin:4px 0;">${escapeHtml(det.assessment_label)}</div>
              <div>Confidence: <strong>${Math.round(det.confidence * 100)}%</strong></div>
              <div>Geo Status: <strong>${escapeHtml(det.geolocation.status)}</strong></div>
              <div>Constellation/CRS: ${escapeHtml(det.geolocation.constellation || det.geolocation.crs || 'N/A')}</div>
              <div>Coords: ${det.latitude.toFixed(5)}, ${det.longitude.toFixed(5)}</div>
              <div>Source: ${escapeHtml(det.source_media)}</div>
              ${det.provenance?.is_demo ? '<div style="color:#fcd34d;margin-top:4px;"><strong>DEMO SAMPLE RECORD</strong></div>' : ''}
            </div>
          `;
          marker.bindPopup(popupHtml);
          marker.on('click', () => onSelectDetection && onSelectDetection(det));
          marker.addTo(group);
        });
    }
  }, [
    incident,
    analysis,
    detections,
    selectedDetectionId,
    showAffected,
    showRoutes,
    showFacilities,
    showGroundTruth,
    showDetections,
  ]);

  const unlocatedCount = detections.filter((d) => d.latitude === null || d.longitude === null).length;

  return (
    <section className="card" aria-label="Interactive disaster assessment map">
      <div className="section-header">
        <h2 className="section-title">
          Geospatial Operations Map
          <span className="badge badge-navic">Open-Source Basemap + NavIC/CRS</span>
        </h2>
        <div className="control-group" style={{ flexDirection: 'row', alignItems: 'center', gap: '0.5rem' }}>
          <label htmlFor="basemap-select" style={{ margin: 0 }}>
            Basemap:
          </label>
          <select
            id="basemap-select"
            value={baseMapKey}
            onChange={(e) => setBaseMapKey(e.target.value)}
          >
            <option value="osm">OpenStreetMap (Standard)</option>
            <option value="topo">OpenTopoMap (Terrain)</option>
            <option value="dark">CARTO Dark Matter</option>
          </select>
        </div>
      </div>

      <div className="map-toolbar" role="group" aria-label="Map layer visibility toggles">
        <label className="layer-toggle">
          <input
            type="checkbox"
            checked={showDetections}
            onChange={(e) => setShowDetections(e.target.checked)}
          />
          Detections ({detections.length - unlocatedCount} mapped)
        </label>
        <label className="layer-toggle">
          <input
            type="checkbox"
            checked={showAffected}
            onChange={(e) => setShowAffected(e.target.checked)}
          />
          Affected Zones
        </label>
        <label className="layer-toggle">
          <input
            type="checkbox"
            checked={showFacilities}
            onChange={(e) => setShowFacilities(e.target.checked)}
          />
          Response Facilities
        </label>
        <label className="layer-toggle">
          <input
            type="checkbox"
            checked={showRoutes}
            onChange={(e) => setShowRoutes(e.target.checked)}
          />
          Road Connectivity
        </label>
        <label className="layer-toggle">
          <input
            type="checkbox"
            checked={showGroundTruth}
            onChange={(e) => setShowGroundTruth(e.target.checked)}
          />
          Ground-Truth Pins
        </label>
      </div>

      {unlocatedCount > 0 && (
        <div className="banner banner-demo" style={{ marginBottom: '0.65rem', fontSize: '0.82rem' }}>
          <span>
            <strong>Note:</strong> {unlocatedCount} detection(s) have status{' '}
            <code>location unavailable</code> (missing GeoTIFF CRS / NavIC / EXIF GPS) and are listed in the table without fabricated map pins.
          </span>
        </div>
      )}

      <div
        ref={mapContainerRef}
        className="map-wrapper"
        role="region"
        aria-label="Interactive Leaflet map showing detections, zones, facilities, and baseline routes"
      />

      <p className="stat-sub" style={{ marginTop: '0.55rem', marginBottom: 0 }}>
        Legend: <span style={{ color: '#fecaca' }}>▲ CRITICAL</span> ·{' '}
        <span style={{ color: '#fde68a' }}>◆ HIGH</span> ·{' '}
        <span style={{ color: '#bae6fd' }}>● MEDIUM</span> ·{' '}
        <span style={{ color: '#5eead4' }}>✚ Facility</span> ·{' '}
        <span style={{ color: '#86efac' }}>● Ground-Truth Pin</span>
      </p>
    </section>
  );
}
