from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field


PriorityTier = Literal["CRITICAL", "HIGH", "MEDIUM", "LOW"]
GeolocationStatus = Literal[
    "georeferenced",
    "navic_verified",
    "exif_gnss",
    "approximate",
    "location unavailable",
]
ProviderHealthStatus = Literal[
    "live",
    "stale",
    "unavailable",
    "unconfigured",
    "demo_fallback",
]


class FacilityInfo(BaseModel):
    id: str
    name: str
    kind: Literal["hospital", "ndrf_hub", "shelter", "fire_station", "command_post"]
    latitude: float
    longitude: float
    region: str
    is_demo: bool = True
    notes: str = ""


class GroundTruthPoint(BaseModel):
    id: str
    label: str
    latitude: float
    longitude: float
    source: str = "field_survey_reference"
    is_demo: bool = True


class GroundTruthValidationRequest(BaseModel):
    detection_id: str
    reference_lat: float = Field(..., ge=-90.0, le=90.0)
    reference_lon: float = Field(..., ge=-180.0, le=180.0)
    label: str = "Ground truth checkpoint"


class GroundTruthErrorEntry(BaseModel):
    detection_id: str
    label: str
    predicted_lat: Optional[float]
    predicted_lon: Optional[float]
    reference_lat: float
    reference_lon: float
    error_meters: Optional[float]
    status: str


class GroundTruthValidationSummary(BaseModel):
    incident_id: str
    evaluated_count: int
    skipped_unavailable_count: int
    mean_positional_error_m: Optional[float]
    max_positional_error_m: Optional[float]
    within_10m_target: Optional[bool]
    measurement_note: str
    entries: List[GroundTruthErrorEntry]


class GeolocationInfo(BaseModel):
    status: GeolocationStatus
    method: str
    crs: Optional[str] = None
    constellation: Optional[str] = None  # e.g., "NavIC/IRNSS", "GPS+NavIC", "WGS84 Raster"
    uncertainty_m: Optional[float] = None
    notes: str = ""


class PriorityFactor(BaseModel):
    name: str
    raw_value: Any
    weight: float
    contribution: float
    max_contribution: float
    uncertainty: str
    explanation: str


class PriorityBreakdown(BaseModel):
    total_score: float
    tier: PriorityTier
    factors: List[PriorityFactor]
    overall_uncertainty: str
    methodology_note: str


class DetectionRecord(BaseModel):
    id: str
    incident_id: str
    object_class: str
    assessment_label: str
    needs_review: bool = True
    confidence: float = Field(..., ge=0.0, le=1.0)
    bbox_pixel: List[float]  # [x1, y1, x2, y2]
    source_media: str
    frame_index: Optional[int] = None
    track_id: Optional[int] = None
    timestamp: str
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    geolocation: GeolocationInfo
    priority_score: float
    priority_tier: PriorityTier
    priority_breakdown: PriorityBreakdown
    provenance: Dict[str, Any] = Field(default_factory=dict)


class RoadRouteInfo(BaseModel):
    from_label: str
    to_facility: str
    provider_name: str
    distance_km: Optional[float] = None
    estimated_minutes: Optional[float] = None
    geometry_geojson: Optional[Dict[str, Any]] = None
    fetched_at: str
    status: Literal["ok", "unavailable", "demo_fallback"]
    road_condition_disclaimer: str = (
        "Route geometry reflects baseline road network data only. "
        "Do NOT assume road is open or flood-free without verified field/authority confirmation."
    )


class ExternalLayerItem(BaseModel):
    id: str
    provider_id: str
    title: str
    region: str
    severity: Optional[str] = None
    status: str
    issued_at: Optional[str] = None
    version: Optional[str] = None
    area_description: str = ""
    official_url: str
    attribution: str
    geometry: Optional[Dict[str, Any]] = None
    is_demo: bool = False


class ProviderStatus(BaseModel):
    id: str
    name: str
    category: str
    enabled: bool
    status: ProviderHealthStatus
    last_updated: Optional[str] = None
    freshness: str
    attribution: str
    official_url: str
    requires_credentials: bool = False
    error_detail: Optional[str] = None
    items_count: int = 0
    layers: List[ExternalLayerItem] = Field(default_factory=list)


class AgentPipelineStep(BaseModel):
    step_number: int
    agent_name: str
    status: Literal["completed", "skipped", "fallback", "error"]
    duration_ms: float
    summary: str
    uncertainty_note: Optional[str] = None


class AISummary(BaseModel):
    mode: Literal["gemini", "deterministic_fallback"]
    model_name: str
    generated_at: str
    executive_summary: str
    key_observations: List[str]
    uncertainty_and_limitations: List[str]
    recommended_verification_checks: List[str]
    grounded_detection_count: int
    disclaimer: str = (
        "Summary generated strictly from verified structured detections and provider metadata. "
        "Not an operational emergency command."
    )


class MediaUploadResponse(BaseModel):
    media_id: str
    incident_id: str
    original_filename_sanitized: str
    media_kind: Literal["image", "geotiff", "video"]
    size_bytes: int
    width: Optional[int] = None
    height: Optional[int] = None
    frame_count_sampled: Optional[int] = None
    has_geotiff_crs: bool = False
    has_exif_gnss: bool = False
    has_navic_metadata: bool = False
    uploaded_at: str
    preview_url: str
    notes: str = ""


class IncidentCreate(BaseModel):
    title: str = Field(..., min_length=3, max_length=140)
    region: Literal["chennai", "kerala", "nepal", "custom"] = "chennai"
    disaster_type: Literal["flood", "earthquake", "landslide", "cyclone", "other"] = "flood"
    center_lat: float = Field(13.0827, ge=-90.0, le=90.0)
    center_lon: float = Field(80.2707, ge=-180.0, le=180.0)
    description: str = Field("", max_length=1000)


class Incident(BaseModel):
    id: str
    title: str
    region: str
    disaster_type: str
    status: str = "active"
    is_demo: bool = False
    center_lat: float
    center_lon: float
    zoom: int = 12
    created_at: str
    updated_at: str
    description: str = ""
    positioning_system: str = "NavIC/IRNSS + WGS84"
    affected_area_geojson: Optional[Dict[str, Any]] = None
    facilities: List[FacilityInfo] = Field(default_factory=list)
    ground_truth_points: List[GroundTruthPoint] = Field(default_factory=list)
    uploaded_media: List[MediaUploadResponse] = Field(default_factory=list)


class AnalyzeRequest(BaseModel):
    media_id: Optional[str] = None
    frame_interval_sec: float = Field(2.0, ge=0.2, le=30.0)
    enable_tracking: bool = True
    approximate_lat: Optional[float] = Field(None, ge=-90.0, le=90.0)
    approximate_lon: Optional[float] = Field(None, ge=-180.0, le=180.0)
    navic_nmea_sentence: Optional[str] = Field(None, max_length=500)


class IncidentAnalysisResult(BaseModel):
    incident: Incident
    mode_label: Literal["DEMO", "LIVE", "HYBRID"]
    detections: List[DetectionRecord]
    routes: List[RoadRouteInfo]
    pipeline_steps: List[AgentPipelineStep]
    ai_summary: AISummary
    annotated_preview_urls: List[str] = Field(default_factory=list)
    last_analyzed_at: Optional[str] = None
    ground_truth_validation: Optional[GroundTruthValidationSummary] = None
