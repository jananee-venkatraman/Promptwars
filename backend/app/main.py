from __future__ import annotations

from pathlib import Path
from typing import List, Optional

from fastapi import FastAPI, File, HTTPException, Query, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .config import BASE_DIR, settings
from .models import (
    AnalyzeRequest,
    GroundTruthValidationRequest,
    GroundTruthValidationSummary,
    Incident,
    IncidentAnalysisResult,
    IncidentCreate,
    MediaUploadResponse,
    ProviderStatus,
)
from .providers.base import utc_now_iso
from .services.geolocation import RASTERIO_AVAILABLE, georeference_engine
from .services.orchestrator import orchestrator
from .services.storage import (
    detections_to_csv,
    detections_to_geojson,
    sanitize_filename,
    validate_and_save_upload,
)
from .services.vision import ULTRALYTICS_AVAILABLE

app = FastAPI(
    title="Agentic AI Disaster Assessment & Response System",
    version="1.0.0",
    description=(
        "Prototype geospatial, computer-vision, and modular multi-agent disaster assessment API. "
        "Supports Chennai region focus, NavIC/IRNSS + GeoTIFF positioning, Kerala & Nepal DEMO scenarios, "
        "and transparent priority scoring."
    ),
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
)


@app.get("/api/health")
async def health_check():
    return {
        "status": "ok",
        "timestamp": utc_now_iso(),
        "default_region_focus": settings.default_region_focus,
        "capabilities": {
            "yolo_package": ULTRALYTICS_AVAILABLE,
            "rasterio_geotiff": RASTERIO_AVAILABLE,
            "gemini_configured": bool(settings.gemini_api_key),
            "google_flood_hub_configured": bool(settings.google_flood_hub_api_key),
            "google_routes_configured": bool(settings.google_routes_api_key),
        },
        "disclaimer": (
            "Prototype evaluation system. DEMO scenarios contain sample data; "
            "not certified for live operational emergency dispatch."
        ),
    }


@app.get("/api/providers/status", response_model=List[ProviderStatus])
async def get_providers_status(region: Optional[str] = Query(None, description="chennai | kerala | nepal | all")):
    return await orchestrator.get_all_provider_statuses(region)


@app.get("/api/incidents", response_model=List[Incident])
async def list_incidents():
    return orchestrator.list_incidents()


@app.post("/api/incidents", response_model=Incident, status_code=201)
async def create_incident(payload: IncidentCreate):
    result = orchestrator.create_incident(payload)
    return result.incident


@app.post("/api/incidents/{incident_id}/upload", response_model=MediaUploadResponse)
async def upload_media(incident_id: str, file: UploadFile = File(...)):
    if orchestrator.get_result(incident_id) is None:
        raise HTTPException(status_code=404, detail=f"Incident '{incident_id}' not found.")
    path, meta = await validate_and_save_upload(incident_id, file)
    orchestrator.register_upload(incident_id, path, meta)
    return meta


@app.post("/api/incidents/{incident_id}/analyze", response_model=IncidentAnalysisResult)
async def analyze_incident(incident_id: str, req: AnalyzeRequest = AnalyzeRequest()):
    if orchestrator.get_result(incident_id) is None:
        raise HTTPException(status_code=404, detail=f"Incident '{incident_id}' not found.")
    return await orchestrator.analyze_incident(incident_id, req)


@app.get("/api/incidents/{incident_id}/results", response_model=IncidentAnalysisResult)
async def get_incident_results(incident_id: str):
    res = orchestrator.get_result(incident_id)
    if res is None:
        raise HTTPException(status_code=404, detail=f"Incident '{incident_id}' not found.")
    return res


@app.post("/api/incidents/{incident_id}/validate-ground-truth", response_model=GroundTruthValidationSummary)
async def validate_ground_truth(incident_id: str, validations: List[GroundTruthValidationRequest]):
    res = orchestrator.get_result(incident_id)
    if res is None:
        raise HTTPException(status_code=404, detail=f"Incident '{incident_id}' not found.")
    summary = georeference_engine.validate_ground_truth(incident_id, res.detections, validations)
    res.ground_truth_validation = summary
    return summary


@app.get("/api/incidents/{incident_id}/export.geojson")
async def export_geojson(incident_id: str):
    res = orchestrator.get_result(incident_id)
    if res is None:
        raise HTTPException(status_code=404, detail=f"Incident '{incident_id}' not found.")
    geojson = detections_to_geojson(incident_id, res.detections)
    return JSONResponse(
        content=geojson,
        headers={"Content-Disposition": f'attachment; filename="{sanitize_filename(incident_id)}_detections.geojson"'},
    )


@app.get("/api/incidents/{incident_id}/export.csv")
async def export_csv(incident_id: str):
    res = orchestrator.get_result(incident_id)
    if res is None:
        raise HTTPException(status_code=404, detail=f"Incident '{incident_id}' not found.")
    csv_text = detections_to_csv(res.detections)
    return Response(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{sanitize_filename(incident_id)}_detections.csv"'},
    )


@app.get("/api/outputs/{filename}")
async def serve_output_preview(filename: str):
    safe = sanitize_filename(filename)
    candidate = (settings.output_dir / safe).resolve()
    if not str(candidate).startswith(str(settings.output_dir.resolve())) or not candidate.is_file():
        raise HTTPException(status_code=404, detail="Output preview not found.")
    return FileResponse(candidate, media_type="image/jpeg")


# Serve built React/Vite SPA under one public Cloud Run URL when frontend/dist exists
FRONTEND_DIST = BASE_DIR.parent / "frontend" / "dist"
if FRONTEND_DIST.is_dir():
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="frontend-assets")

    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="API endpoint not found.")
        requested = (FRONTEND_DIST / full_path).resolve()
        if full_path and str(requested).startswith(str(FRONTEND_DIST.resolve())) and requested.is_file():
            return FileResponse(requested)
        index_html = FRONTEND_DIST / "index.html"
        if index_html.is_file():
            return FileResponse(index_html)
        raise HTTPException(status_code=404, detail="Frontend build not found.")
