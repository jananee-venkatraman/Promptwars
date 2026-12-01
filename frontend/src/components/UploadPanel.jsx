import React, { useState } from 'react';
import { analyzeIncident, uploadIncidentMedia } from '../api';

export default function UploadPanel({ incident, analysis, onAnalysisComplete }) {
  const [selectedFile, setSelectedFile] = useState(null);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [uploading, setUploading] = useState(false);
  const [analyzing, setAnalyzing] = useState(false);
  const [uploadedMeta, setUploadedMeta] = useState(null);
  const [errorMsg, setErrorMsg] = useState('');

  const [frameInterval, setFrameInterval] = useState(2.0);
  const [enableTracking, setEnableTracking] = useState(true);
  const [navicNmea, setNavicNmea] = useState('');
  const [approxLat, setApproxLat] = useState('');
  const [approxLon, setApproxLon] = useState('');

  async function handleUploadAndAnalyze(e) {
    e.preventDefault();
    if (!incident) return;
    if (!selectedFile) {
      setErrorMsg('Please select a satellite GeoTIFF, drone image, or drone video file first.');
      return;
    }

    setErrorMsg('');
    setUploading(true);
    setUploadProgress(0);
    try {
      const meta = await uploadIncidentMedia(incident.id, selectedFile, setUploadProgress);
      setUploadedMeta(meta);
      setUploading(false);
      setAnalyzing(true);

      const payload = {
        media_id: meta.media_id,
        frame_interval_sec: Number(frameInterval) || 2.0,
        enable_tracking: enableTracking,
        navic_nmea_sentence: navicNmea.trim() || null,
        approximate_lat: approxLat.trim() !== '' ? Number(approxLat) : null,
        approximate_lon: approxLon.trim() !== '' ? Number(approxLon) : null,
      };
      const updated = await analyzeIncident(incident.id, payload);
      onAnalysisComplete(updated);
    } catch (err) {
      setErrorMsg(err.message || 'Upload or analysis failed.');
    } finally {
      setUploading(false);
      setAnalyzing(false);
    }
  }

  const previews = analysis?.annotated_preview_urls || [];

  return (
    <div className="two-col-grid">
      <section className="card" aria-label="Upload satellite or drone media">
        <div className="section-header">
          <h2 className="section-title">Upload Satellite / Drone Imagery or Video</h2>
          <span className="badge badge-medium">Max 25 MB</span>
        </div>

        <p className="provider-meta" style={{ marginTop: 0 }}>
          Target Incident: <strong>{incident?.title}</strong>
        </p>

        {errorMsg && (
          <div className="banner banner-error" role="alert" style={{ marginBottom: '0.75rem' }}>
            <span>
              <strong>Validation / Processing Error:</strong> {errorMsg}
            </span>
          </div>
        )}

        <form onSubmit={handleUploadAndAnalyze} className="form-grid">
          <div className="form-field">
            <label htmlFor="media-file-input">
              Media File (.jpg, .png, .webp, .tif/.tiff GeoTIFF, .mp4, .avi, .mov, .webm)
            </label>
            <input
              id="media-file-input"
              type="file"
              accept=".jpg,.jpeg,.png,.webp,.bmp,.tif,.tiff,.mp4,.avi,.mov,.mkv,.webm"
              onChange={(e) => {
                setSelectedFile(e.target.files?.[0] || null);
                setErrorMsg('');
              }}
            />
          </div>

          <div className="two-col-grid">
            <div className="form-field">
              <label htmlFor="frame-interval-input">Video Frame Interval (seconds)</label>
              <input
                id="frame-interval-input"
                type="number"
                min="0.5"
                max="30"
                step="0.5"
                value={frameInterval}
                onChange={(e) => setFrameInterval(e.target.value)}
              />
            </div>

            <div className="form-field" style={{ justifyContent: 'flex-end' }}>
              <label className="layer-toggle" style={{ padding: '0.5rem 0.7rem' }}>
                <input
                  type="checkbox"
                  checked={enableTracking}
                  onChange={(e) => setEnableTracking(e.target.checked)}
                />
                Track objects across video frames
              </label>
            </div>
          </div>

          <div className="form-field">
            <label htmlFor="navic-nmea-input">
              Optional NavIC / IRNSS NMEA Sentence (e.g. $IRGGA,...) — only if from real receiver
            </label>
            <input
              id="navic-nmea-input"
              type="text"
              placeholder="$IRGGA,053000.00,1304.9620,N,08016.2420,E,1,08,1.1,12.0,M,0.0,M,,*00"
              value={navicNmea}
              onChange={(e) => setNavicNmea(e.target.value)}
            />
          </div>

          <div className="two-col-grid">
            <div className="form-field">
              <label htmlFor="approx-lat-input">Optional Rough Anchor Lat (labeled &ldquo;approximate&rdquo;)</label>
              <input
                id="approx-lat-input"
                type="number"
                step="any"
                placeholder="e.g. 13.0827"
                value={approxLat}
                onChange={(e) => setApproxLat(e.target.value)}
              />
            </div>
            <div className="form-field">
              <label htmlFor="approx-lon-input">Optional Rough Anchor Lon (labeled &ldquo;approximate&rdquo;)</label>
              <input
                id="approx-lon-input"
                type="number"
                step="any"
                placeholder="e.g. 80.2707"
                value={approxLon}
                onChange={(e) => setApproxLon(e.target.value)}
              />
            </div>
          </div>

          {(uploading || analyzing) && (
            <div>
              <div className="provider-meta" style={{ marginBottom: '0.25rem' }}>
                {uploading
                  ? `Uploading & validating media: ${uploadProgress}%`
                  : 'Running 6-agent vision, geolocation, routing & scoring pipeline…'}
              </div>
              <div className="progress-bar" role="progressbar" aria-valuenow={uploadProgress} aria-valuemin={0} aria-valuemax={100}>
                <div className="progress-fill" style={{ width: `${analyzing ? 100 : uploadProgress}%` }} />
              </div>
            </div>
          )}

          <button type="submit" className="btn btn-primary" disabled={uploading || analyzing}>
            {uploading ? 'Uploading…' : analyzing ? 'Analyzing…' : 'Upload & Run Agentic Assessment'}
          </button>
        </form>

        {uploadedMeta && (
          <div className="pipeline-item" style={{ marginTop: '0.85rem' }}>
            <strong>Latest Upload Metadata:</strong>
            <div className="provider-meta">
              File: {uploadedMeta.original_filename_sanitized} · Kind: {uploadedMeta.media_kind} · Size:{' '}
              {(uploadedMeta.size_bytes / 1024).toFixed(1)} KB
            </div>
            <div className="provider-meta">
              GeoTIFF CRS: {uploadedMeta.has_geotiff_crs ? 'Yes' : 'No'} · EXIF GNSS:{' '}
              {uploadedMeta.has_exif_gnss ? 'Yes' : 'No'} · NavIC Tag:{' '}
              {uploadedMeta.has_navic_metadata ? 'Yes' : 'No'}
            </div>
            {uploadedMeta.notes && <div className="provider-meta">{uploadedMeta.notes}</div>}
          </div>
        )}
      </section>

      <section className="card" aria-label="Annotated vision preview gallery">
        <div className="section-header">
          <h2 className="section-title">Annotated Vision Output Preview</h2>
          <span className="provider-meta">{previews.length} frame(s)</span>
        </div>

        {previews.length === 0 ? (
          <div className="banner">
            <span>
              No uploaded frame previews yet for this incident. Upload an image, GeoTIFF, or video on the left to inspect OpenCV/YOLO annotations.
            </span>
          </div>
        ) : (
          <div className="preview-grid">
            {previews.map((url, idx) => (
              <figure key={url} style={{ margin: 0 }}>
                <img
                  src={url}
                  alt={`Annotated detection preview ${idx + 1}`}
                  className="preview-img"
                />
                <figcaption className="provider-meta" style={{ marginTop: '0.25rem' }}>
                  Annotated Frame {idx + 1} — verify &ldquo;needs review&rdquo; labels manually
                </figcaption>
              </figure>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
