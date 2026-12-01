from __future__ import annotations

import asyncio
import time
import uuid
from pathlib import Path
from typing import Dict, List, Optional

from ..config import settings
from ..models import (
    AISummary,
    AgentPipelineStep,
    AnalyzeRequest,
    DetectionRecord,
    FacilityInfo,
    Incident,
    IncidentAnalysisResult,
    IncidentCreate,
    MediaUploadResponse,
    ProviderStatus,
    RoadRouteInfo,
)
from ..providers.base import utc_now_iso
from ..providers.copernicus_ems import CopernicusEMSAdapter
from ..providers.google_flood_hub import GoogleFloodHubAdapter
from ..providers.ndma_sachet import NDMASachetAdapter
from ..providers.nepal_bipad import NepalBipadAdapter
from ..providers.routing import RoadRoutingAdapter, haversine_km
from .demo_data import build_demo_store
from .gemini_summary import generate_incident_summary
from .geolocation import georeference_engine
from .scoring import compute_priority_score
from .vision import RawDetection, vision_analyzer


DEFAULT_FACILITIES_BY_REGION: Dict[str, List[FacilityInfo]] = {
    "chennai": [
        FacilityInfo(
            id="fac-chn-default-1",
            name="Rajiv Gandhi Govt General Hospital (Chennai)",
            kind="hospital",
            latitude=13.0818,
            longitude=80.2755,
            region="chennai",
            is_demo=False,
        ),
        FacilityInfo(
            id="fac-chn-default-2",
            name="Guindy / Anna Univ SDRF Staging Hub",
            kind="ndrf_hub",
            latitude=13.0108,
            longitude=80.2354,
            region="chennai",
            is_demo=False,
        ),
    ],
    "kerala": [
        FacilityInfo(
            id="fac-ker-default-1",
            name="Kalpetta Civil Station & SDRF Hub",
            kind="ndrf_hub",
            latitude=11.6103,
            longitude=76.0825,
            region="kerala",
            is_demo=False,
        )
    ],
    "nepal": [
        FacilityInfo(
            id="fac-npl-default-1",
            name="NEOC / Singh Durbar Coordination Hub",
            kind="command_post",
            latitude=27.6982,
            longitude=85.3230,
            region="nepal",
            is_demo=False,
        )
    ],
}


class DisasterAssessmentOrchestrator:
    """
    Lightweight modular 6-stage agentic orchestrator passing validated Pydantic models
    between specialized services:
      1. Ingestion & metadata
      2. Vision analysis (YOLOv8 + OpenCV)
      3. Geolocation (GeoTIFF CRS / NavIC NMEA / EXIF / approximate / null)
      4. Spatial context & modular road connectivity
      5. Transparent deterministic priority scoring
      6. Optional backend-only Gemini structured summary (with deterministic fallback)
    """

    def __init__(self) -> None:
        self.store: Dict[str, IncidentAnalysisResult] = build_demo_store()
        self.media_paths: Dict[str, Path] = {}
        self.media_meta: Dict[str, MediaUploadResponse] = {}
        self.copernicus = CopernicusEMSAdapter()
        self.sachet = NDMASachetAdapter()
        self.bipad = NepalBipadAdapter()
        self.flood_hub = GoogleFloodHubAdapter()
        self.routing = RoadRoutingAdapter()

    def list_incidents(self) -> List[Incident]:
        return [res.incident for res in self.store.values()]

    def get_result(self, incident_id: str) -> Optional[IncidentAnalysisResult]:
        return self.store.get(incident_id)

    def create_incident(self, payload: IncidentCreate) -> IncidentAnalysisResult:
        inc_id = f"inc-{uuid.uuid4().hex[:8]}"
        now = utc_now_iso()
        facilities = [
            f.model_copy() for f in DEFAULT_FACILITIES_BY_REGION.get(payload.region, DEFAULT_FACILITIES_BY_REGION["chennai"])
        ]
        incident = Incident(
            id=inc_id,
            title=payload.title,
            region=payload.region,
            disaster_type=payload.disaster_type,
            status="active",
            is_demo=False,
            center_lat=payload.center_lat,
            center_lon=payload.center_lon,
            zoom=12,
            created_at=now,
            updated_at=now,
            description=payload.description,
            positioning_system="NavIC/IRNSS + GeoTIFF CRS + EXIF GNSS",
            facilities=facilities,
        )
        empty_summary = AISummary(
            mode="deterministic_fallback",
            model_name="deterministic-template-v1",
            generated_at=now,
            executive_summary=f"Incident '{incident.title}' created. Upload satellite or drone media to run analysis.",
            key_observations=["No imagery analyzed yet."],
            uncertainty_and_limitations=["Awaiting uploaded media and metadata verification."],
            recommended_verification_checks=["Upload GeoTIFF, drone image, or drone video to begin assessment."],
            grounded_detection_count=0,
        )
        result = IncidentAnalysisResult(
            incident=incident,
            mode_label="LIVE",
            detections=[],
            routes=[],
            pipeline_steps=[],
            ai_summary=empty_summary,
            annotated_preview_urls=[],
            last_analyzed_at=None,
        )
        self.store[inc_id] = result
        return result

    def register_upload(self, incident_id: str, path: Path, meta: MediaUploadResponse) -> None:
        result = self.store[incident_id]
        result.incident.uploaded_media.append(meta)
        result.incident.updated_at = utc_now_iso()
        self.media_paths[meta.media_id] = path
        self.media_meta[meta.media_id] = meta

    async def get_all_provider_statuses(self, region_filter: Optional[str] = None) -> List[ProviderStatus]:
        region = region_filter or settings.default_region_focus
        statuses = await asyncio.gather(
            self.copernicus.fetch_status(region),
            self.sachet.fetch_status(region),
            self.bipad.fetch_status(region),
            self.flood_hub.fetch_status(region),
            self.routing.fetch_status(region),
        )
        return list(statuses)

    async def analyze_incident(self, incident_id: str, req: AnalyzeRequest) -> IncidentAnalysisResult:
        result = self.store[incident_id]
        incident = result.incident
        steps: List[AgentPipelineStep] = []

        # Step 1: Ingestion & Metadata Agent
        t0 = time.perf_counter()
        target_media_id = req.media_id or (
            incident.uploaded_media[-1].media_id if incident.uploaded_media else None
        )
        if not target_media_id or target_media_id not in self.media_paths:
            # Re-run summary / routing on existing detections if no new upload
            steps.append(
                AgentPipelineStep(
                    step_number=1,
                    agent_name="Ingestion & Metadata Agent",
                    status="completed",
                    duration_ms=round((time.perf_counter() - t0) * 1000, 2),
                    summary="No new uploaded media specified; re-evaluated existing incident records.",
                )
            )
            result.pipeline_steps = steps
            result.ai_summary = generate_incident_summary(incident, result.detections, result.routes)
            result.last_analyzed_at = utc_now_iso()
            return result

        media_path = self.media_paths[target_media_id]
        media_meta = self.media_meta[target_media_id]
        steps.append(
            AgentPipelineStep(
                step_number=1,
                agent_name="Ingestion & Metadata Agent",
                status="completed",
                duration_ms=round((time.perf_counter() - t0) * 1000, 2),
                summary=f"Validated {media_meta.media_kind} '{media_meta.original_filename_sanitized}' ({media_meta.size_bytes} bytes).",
                uncertainty_note=media_meta.notes or None,
            )
        )

        # Step 2: Vision Analysis Agent
        t1 = time.perf_counter()
        raw_dets: List[RawDetection] = []
        preview_urls: List[str] = []
        img_w = media_meta.width
        img_h = media_meta.height

        if media_meta.media_kind == "video":
            raw_dets, annotated_paths, img_w, img_h, sampled_cnt, model_used = vision_analyzer.analyze_video(
                media_path,
                settings.output_dir,
                media_meta.media_id,
                frame_interval_sec=req.frame_interval_sec,
                enable_tracking=req.enable_tracking,
            )
            media_meta.frame_count_sampled = sampled_cnt
            preview_urls = [f"/api/outputs/{p.name}" for p in annotated_paths]
        else:
            out_name = f"{media_meta.media_id}_annotated.jpg"
            out_path = settings.output_dir / out_name
            raw_dets, img_w, img_h, model_used = vision_analyzer.analyze_image(media_path, out_path)
            preview_urls = [f"/api/outputs/{out_name}"]

        steps.append(
            AgentPipelineStep(
                step_number=2,
                agent_name="Vision Analysis Agent (YOLO/OpenCV)",
                status="completed",
                duration_ms=round((time.perf_counter() - t1) * 1000, 2),
                summary=f"Processed via {model_used}; found {len(raw_dets)} detection(s). All structural interpretations marked 'needs review'.",
                uncertainty_note="Object detection alone does not prove structural damage.",
            )
        )

        # Step 3: Geolocation & NavIC/CRS Agent
        t2 = time.perf_counter()
        located_items = []
        geo_counts = {"georeferenced": 0, "navic_verified": 0, "exif_gnss": 0, "approximate": 0, "location unavailable": 0}
        for raw in raw_dets:
            lat, lon, geo_info = georeference_engine.geolocate_detection(
                file_path=media_path,
                media_kind=media_meta.media_kind,
                bbox_pixel=raw.bbox_pixel,
                image_width=img_w,
                image_height=img_h,
                navic_nmea=req.navic_nmea_sentence,
                approximate_lat=req.approximate_lat,
                approximate_lon=req.approximate_lon,
            )
            geo_counts[geo_info.status] = geo_counts.get(geo_info.status, 0) + 1
            located_items.append((raw, lat, lon, geo_info))

        steps.append(
            AgentPipelineStep(
                step_number=3,
                agent_name="Geolocation & NavIC/CRS Agent",
                status="completed",
                duration_ms=round((time.perf_counter() - t2) * 1000, 2),
                summary=(
                    f"Georeferenced: {geo_counts['georeferenced']}, NavIC: {geo_counts['navic_verified']}, "
                    f"EXIF GNSS: {geo_counts['exif_gnss']}, Approximate: {geo_counts['approximate']}, "
                    f"Location unavailable: {geo_counts['location unavailable']}."
                ),
            )
        )

        # Step 4: Spatial Context & Road Connectivity Agent
        t3 = time.perf_counter()
        routes: List[RoadRouteInfo] = []
        first_coord = next(((lat, lon) for _, lat, lon, _ in located_items if lat is not None and lon is not None), None)
        if first_coord and incident.facilities:
            nearest_fac = min(
                incident.facilities,
                key=lambda f: haversine_km(first_coord[0], first_coord[1], f.latitude, f.longitude),
            )
            route = await self.routing.compute_route(
                from_lat=first_coord[0],
                from_lon=first_coord[1],
                to_lat=nearest_fac.latitude,
                to_lon=nearest_fac.longitude,
                from_label=f"Detection Cluster ({media_meta.original_filename_sanitized})",
                to_label=nearest_fac.name,
            )
            routes.append(route)
            # Recenter map on uploaded georeferenced detection when incident isn't fixed DEMO
            if not incident.is_demo:
                incident.center_lat = first_coord[0]
                incident.center_lon = first_coord[1]

        steps.append(
            AgentPipelineStep(
                step_number=4,
                agent_name="Spatial Context & Road Agent",
                status="completed",
                duration_ms=round((time.perf_counter() - t3) * 1000, 2),
                summary=(
                    f"Computed {len(routes)} baseline road route(s) to nearest response facility."
                    if routes
                    else "No coordinates available to compute facility road connectivity."
                ),
                uncertainty_note="Baseline road routes do not verify flood clearance or open status.",
            )
        )

        # Step 5: Transparent Priority Scoring Agent
        t4 = time.perf_counter()
        people_total = sum(1 for r, _, _, _ in located_items if r.object_class == "person")
        buildings_ctx = sum(1 for r, _, _, _ in located_items if r.object_class in ("building", "structure_or_debris"))
        now_iso = utc_now_iso()
        new_detections: List[DetectionRecord] = []

        for idx, (raw, lat, lon, geo_info) in enumerate(located_items):
            nearest_km: Optional[float] = None
            if lat is not None and lon is not None and incident.facilities:
                nearest_km = round(
                    min(haversine_km(lat, lon, f.latitude, f.longitude) for f in incident.facilities),
                    2,
                )
            road_status = "baseline_route_only" if routes and routes[0].status == "ok" else "unverified"
            is_person = raw.object_class == "person"
            possible_dmg = "possible damage" in raw.assessment_label or raw.object_class != "person"
            breakdown = compute_priority_score(
                verified_people_count=people_total if is_person else 0,
                possible_damage_flag=possible_dmg,
                affected_buildings_count=buildings_ctx,
                road_access_status=road_status,
                nearest_facility_km=nearest_km,
                detection_confidence=raw.confidence,
                geolocation_status=geo_info.status,
            )
            new_detections.append(
                DetectionRecord(
                    id=f"det-{uuid.uuid4().hex[:8]}",
                    incident_id=incident_id,
                    object_class=raw.object_class,
                    assessment_label=raw.assessment_label,
                    needs_review=raw.needs_review,
                    confidence=raw.confidence,
                    bbox_pixel=raw.bbox_pixel,
                    source_media=media_meta.original_filename_sanitized,
                    frame_index=raw.frame_index,
                    track_id=raw.track_id,
                    timestamp=now_iso,
                    latitude=lat,
                    longitude=lon,
                    geolocation=geo_info,
                    priority_score=breakdown.total_score,
                    priority_tier=breakdown.tier,
                    priority_breakdown=breakdown,
                    provenance={
                        "is_demo": False,
                        "model": model_used,
                        "pipeline_version": "1.0.0",
                        "media_id": media_meta.media_id,
                        "timestamp_offset_sec": raw.timestamp_offset_sec,
                    },
                )
            )

        steps.append(
            AgentPipelineStep(
                step_number=5,
                agent_name="Transparent Priority Scoring Agent",
                status="completed",
                duration_ms=round((time.perf_counter() - t4) * 1000, 2),
                summary=f"Scored {len(new_detections)} detection record(s) with explainable 5-factor breakdown.",
            )
        )

        # Merge uploaded detections with incident (if DEMO, keep sample flagged or append; mark HYBRID)
        if incident.is_demo:
            result.detections = new_detections + result.detections
            result.mode_label = "HYBRID"
        else:
            result.detections = new_detections + result.detections
            result.mode_label = "LIVE"

        if routes:
            result.routes = routes + result.routes[:2]
        result.annotated_preview_urls = preview_urls + result.annotated_preview_urls[:6]

        # Step 6: Optional Gemini Summary Agent
        t5 = time.perf_counter()
        summary = generate_incident_summary(incident, result.detections, result.routes)
        steps.append(
            AgentPipelineStep(
                step_number=6,
                agent_name="Gemini Incident Summary Agent",
                status="completed" if summary.mode == "gemini" else "fallback",
                duration_ms=round((time.perf_counter() - t5) * 1000, 2),
                summary=f"Generated grounded summary via {summary.mode} ({summary.model_name}).",
            )
        )

        result.pipeline_steps = steps
        result.ai_summary = summary
        result.last_analyzed_at = now_iso
        incident.updated_at = now_iso
        return result


orchestrator = DisasterAssessmentOrchestrator()
