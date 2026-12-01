# AegisGeo — Agentic AI-Powered Disaster Assessment & Response System

> **Prototype Disclaimer:** This is a hackathon/evaluation prototype. Preloaded **Chennai**, **Kerala**, and **Nepal** scenarios are clearly labeled **DEMO** sample fixtures and must NOT be treated as real emergency data. The system is not certified for operational emergency dispatch and does not claim 10 m geolocation accuracy unless measured via the Ground-Truth Validation workflow.

## 1. Architecture Overview

AegisGeo is a single-service full-stack application packaged for **Google Cloud Run** (FastAPI serves both `/api/*` endpoints and the built React + Vite + Leaflet SPA from one public URL).

### Modular 6-Stage Agentic Pipeline
Each stage exchanges validated Pydantic models (`backend/app/models.py`):
1. **Ingestion & Metadata Agent (`services/storage.py`)**: Validates MIME type, extension, upload size (`MAX_UPLOAD_MB`), and decoded raster/image/video content; assigns safe server-side UUID filenames.
2. **Vision Analysis Agent (`services/vision.py`)**: Lazy-loaded Ultralytics YOLOv8 singleton + OpenCV incremental `cv2.VideoCapture` frame sampler and centroid tracker across frames. Draws bounding-box annotations and labels uncertain structural findings `"possible damage / needs review"` (never claiming ordinary object detection proves structural collapse).
3. **Geolocation & NavIC/CRS Agent (`services/geolocation.py`)**: Separate georeferencing module supporting:
   - **GeoTIFF CRS / affine transform** (`rasterio` + `pyproj` -> WGS84)
   - **Indian NavIC / IRNSS & GNSS NMEA** sentence parsing (`$IRGGA`, `$GIGGA`, `$GNGGA`) when valid receiver telemetry is provided
   - **EXIF GPS** extraction when embedded
   - **User-supplied rough anchor** explicitly labeled `"approximate"`
   - **Strict fallback**: returns `null` coordinates and `"location unavailable"` when metadata is absent
   - **Ground-Truth Validation**: computes Haversine error per checkpoint and reports measured mean positional error in meters.
4. **Spatial Context & Road Connectivity Agent (`providers/routing.py`)**: Computes distances to regional response facilities (Chennai, Kerala, Nepal) and baseline routes via modular OSRM (OpenStreetMap) or optional Google Routes API. Explicitly warns that baseline route geometry does NOT verify road passability.
5. **Transparent Priority Scoring Agent (`services/scoring.py`)**: Deterministic, explainable 0–100 score using 5 configurable weighted factors:
   - Verified People Detections (max 35)
   - Possible Damage Evidence — conservatively weighted & flagged `"needs review"` (max 25)
   - Affected Buildings / Structures (max 15)
   - Road Connectivity / Access Risk (max 15)
   - Distance to Nearest Response Facility (max 10)
6. **Optional Gemini Incident Summary Agent (`services/gemini_summary.py`)**: Uses `GEMINI_API_KEY` solely on the backend with schema-constrained structured JSON output grounded strictly in verified records, with a deterministic template fallback when unconfigured.

## 2. External Data Sources & Limitations

All provider adapters (`backend/app/providers/`) are independently toggleable and fail gracefully to `unavailable`, `stale`, or `unconfigured`:
- **Copernicus Emergency Management Service (EMS)**: Queries public Rapid Mapping activations API/RSS; displays activation timestamps, status, version, and attribution. Existing geospatial products are reused where available; Copernicus does not generate fresh products for every local incident.
- **NDMA SACHET (India)**: Queries official public CAP/RSS feed and filters Chennai/Tamil Nadu or Kerala alerts when present, preserving source, issue time, severity, and official alert link.
- **Nepal BIPAD / Satark**: Queries documented public BIPAD JSON API endpoints (no scraping or access-control bypassing). Shows `unavailable` + official portal link if unreachable.
- **Google Flood Hub (Optional)**: Requires `GOOGLE_FLOOD_HUB_API_KEY` and API access approval. When unconfigured, displays official portal reference link only without fabricating forecasts.
- **Road Connectivity (OSRM / Optional Google Routes)**: Uses open OSRM routing by default (`OSRM_BASE_URL`), or Google Routes API when `ENABLE_GOOGLE_ROUTES=true` and `GOOGLE_ROUTES_API_KEY` is configured.

## 3. Environment Variables

Copy `.env.example` to `.env` (never commit `.env`):
- `PORT` (default `8080`)
- `CORS_ORIGINS` (comma-separated allowed origins)
- `GEMINI_API_KEY` (optional, backend-only)
- `GOOGLE_FLOOD_HUB_API_KEY` (optional, backend-only)
- `GOOGLE_ROUTES_API_KEY` (optional, backend-only)
- `DEFAULT_REGION_FOCUS` (`chennai` | `kerala` | `nepal` | `all`)
- `ENABLE_COPERNICUS_EMS`, `ENABLE_NDMA_SACHET`, `ENABLE_NEPAL_BIPAD`, `ENABLE_GOOGLE_FLOOD_HUB`, `ENABLE_OSRM_ROUTING`, `ENABLE_GOOGLE_ROUTES`
- `MAX_UPLOAD_MB` (default `25`), `VIDEO_FRAME_INTERVAL_SEC`, `YOLO_MODEL_NAME`

## 4. Local Setup & Run Commands

### Backend
```bash
cd backend
python -m venv ../.venv
# Windows: ..\.venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8080 --reload
```

### Frontend (Dev or Production Build)
```bash
cd frontend
npm install
npm run dev      # dev server at http://localhost:5173 (proxies /api -> 8080)
npm run build    # builds frontend/dist served directly by FastAPI at http://localhost:8080
```

## 5. Testing (3 Focused Tests)

Run the three focused test cases covering upload validation, GeoTIFF + missing-metadata geolocation, and priority scoring + GeoJSON/CSV exports:
```bash
cd backend
..\.venv\Scripts\python.exe -m pytest tests/test_disaster_system.py -v
```

## 6. GitHub Public / Single-Branch / <10 MB Checklist

- [ ] Ensure `.env`, `.venv/`, `node_modules/`, `frontend/dist/`, `*.pt` model weights, and `backend/runtime_*` are ignored via `.gitignore`.
- [ ] Verify single branch only (`git branch -a` shows only `main`).
- [ ] Verify tracked repo size is strictly under 10 MB (`git count-objects -vH` or `git ls-files` size check).
- [ ] Ensure repository is set to **Public** on GitHub before final submission.

## 7. Google Cloud Run Deployment (Single Public URL)

Build and deploy the single container (which bundles `frontend/dist` inside FastAPI) to Google Cloud Run:
```bash
gcloud config set project YOUR_GCP_PROJECT_ID
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com

gcloud run deploy aegisgeo-disaster-assessment \
  --source . \
  --region asia-south1 \
  --platform managed \
  --allow-unauthenticated \
  --memory 2Gi \
  --cpu 2 \
  --port 8080 \
  --set-env-vars "APP_ENV=production,DEFAULT_REGION_FOCUS=chennai,CORS_ORIGINS=https://YOUR_CLOUD_RUN_URL"
```
*(Set `GEMINI_API_KEY` via Cloud Run Secret Manager or `--set-env-vars` if using optional Gemini summaries.)*
