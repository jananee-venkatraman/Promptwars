from __future__ import annotations

import json
import logging
from typing import List

from pydantic import BaseModel

from ..config import settings
from ..models import AISummary, DetectionRecord, Incident, RoadRouteInfo
from ..providers.base import utc_now_iso

logger = logging.getLogger(__name__)

try:
    from google import genai
    from google.genai import types

    GENAI_AVAILABLE = True
except Exception:
    genai = None  # type: ignore
    types = None  # type: ignore
    GENAI_AVAILABLE = False


class _GeminiStructuredOutput(BaseModel):
    executive_summary: str
    key_observations: List[str]
    uncertainty_and_limitations: List[str]
    recommended_verification_checks: List[str]


def _deterministic_fallback(
    incident: Incident, detections: List[DetectionRecord], routes: List[RoadRouteInfo]
) -> AISummary:
    now = utc_now_iso()
    total = len(detections)
    people = sum(1 for d in detections if d.object_class == "person")
    critical = sum(1 for d in detections if d.priority_tier == "CRITICAL")
    high = sum(1 for d in detections if d.priority_tier == "HIGH")
    unavailable_loc = sum(1 for d in detections if d.geolocation.status == "location unavailable")
    approx_loc = sum(1 for d in detections if d.geolocation.status == "approximate")
    needs_review = sum(1 for d in detections if d.needs_review)

    demo_tag = "[DEMO SAMPLE] " if incident.is_demo else ""
    if total == 0:
        exec_sum = (
            f"{demo_tag}Incident '{incident.title}' ({incident.region.upper()}) currently has 0 verified detections. "
            "Upload georeferenced satellite GeoTIFF or drone media to run the assessment pipeline."
        )
    else:
        exec_sum = (
            f"{demo_tag}Structured assessment for '{incident.title}' ({incident.region.upper()}) recorded "
            f"{total} detection(s): {people} person detection(s), {critical} CRITICAL-tier, and {high} HIGH-tier records. "
            f"{needs_review} item(s) remain flagged 'needs review' pending human verification."
        )

    observations = [
        f"Total verified detection records: {total} (People: {people}, Critical: {critical}, High: {high}).",
        f"Positioning summary: {total - unavailable_loc - approx_loc} georeferenced/GNSS/NavIC, "
        f"{approx_loc} approximate, {unavailable_loc} location unavailable.",
    ]
    if routes:
        r0 = routes[0]
        dist_txt = f"{r0.distance_km} km" if r0.distance_km is not None else "distance unavailable"
        observations.append(
            f"Nearest baseline facility route ({r0.to_facility}): {dist_txt} via {r0.provider_name} (passability unverified)."
        )

    uncertainties = [
        "Object detection outputs do not prove structural damage; ambiguous items are labeled 'possible damage / needs review'.",
        "Baseline road routes do not verify flood clearance or bridge safety without official/field confirmation.",
    ]
    if unavailable_loc > 0:
        uncertainties.append(
            f"{unavailable_loc} detection(s) lack GeoTIFF CRS, EXIF GPS, or NavIC NMEA metadata ('location unavailable')."
        )
    if incident.is_demo:
        uncertainties.append("This incident contains clearly labeled DEMO sample records for evaluation only.")

    checks = [
        "Have an analyst inspect annotated frames for all 'needs review' detections before acting.",
        "Confirm road passability via local authorities or NDMA/state feeds before routing teams.",
        "Validate geolocation accuracy against surveyed ground-truth checkpoints where available.",
    ]

    return AISummary(
        mode="deterministic_fallback",
        model_name="deterministic-template-v1",
        generated_at=now,
        executive_summary=exec_sum,
        key_observations=observations,
        uncertainty_and_limitations=uncertainties,
        recommended_verification_checks=checks,
        grounded_detection_count=total,
    )


def generate_incident_summary(
    incident: Incident, detections: List[DetectionRecord], routes: List[RoadRouteInfo]
) -> AISummary:
    """
    Generate an optional Gemini structured summary strictly grounded in verified detections.
    Gemini NEVER receives raw unverified claims and NEVER alters detections, coordinates, scores, or road conditions.
    Falls back cleanly to deterministic summary if GEMINI_API_KEY is absent or fails.
    """
    if not settings.gemini_api_key or not GENAI_AVAILABLE:
        return _deterministic_fallback(incident, detections, routes)

    try:
        client = genai.Client(api_key=settings.gemini_api_key)
        compact_detections = [
            {
                "id": d.id,
                "class": d.object_class,
                "assessment_label": d.assessment_label,
                "confidence": d.confidence,
                "lat": d.latitude,
                "lon": d.longitude,
                "geolocation_status": d.geolocation.status,
                "constellation": d.geolocation.constellation,
                "priority_score": d.priority_score,
                "priority_tier": d.priority_tier,
                "is_demo": d.provenance.get("is_demo", False),
            }
            for d in detections[:30]
        ]
        compact_routes = [
            {
                "to_facility": r.to_facility,
                "distance_km": r.distance_km,
                "estimated_minutes": r.estimated_minutes,
                "provider": r.provider_name,
                "status": r.status,
            }
            for r in routes[:5]
        ]

        prompt = (
            "You are summarizing verified structured disaster-assessment outputs for analysts.\n"
            "STRICT RULES:\n"
            "1. Only reference facts present in the JSON below. NEVER invent coordinates, counts, damage facts, scores, or road status.\n"
            "2. Do NOT issue emergency commands or tell responders a road is open/safe.\n"
            "3. Preserve DEMO status if is_demo is true.\n"
            "4. Emphasize uncertainties ('possible damage / needs review', 'location unavailable', unverified road conditions).\n\n"
            f"INCIDENT: {json.dumps({'title': incident.title, 'region': incident.region, 'disaster_type': incident.disaster_type, 'is_demo': incident.is_demo})}\n"
            f"DETECTIONS: {json.dumps(compact_detections)}\n"
            f"ROUTES: {json.dumps(compact_routes)}"
        )

        resp = client.models.generate_content(
            model=settings.gemini_model,
            contents=prompt,
            config=types.GenerateContentConfig(
                temperature=0.1,
                response_mime_type="application/json",
                response_schema=_GeminiStructuredOutput,
            ),
        )
        parsed = _GeminiStructuredOutput.model_validate_json(resp.text)
        return AISummary(
            mode="gemini",
            model_name=settings.gemini_model,
            generated_at=utc_now_iso(),
            executive_summary=parsed.executive_summary,
            key_observations=parsed.key_observations[:5],
            uncertainty_and_limitations=parsed.uncertainty_and_limitations[:5],
            recommended_verification_checks=parsed.recommended_verification_checks[:4],
            grounded_detection_count=len(detections),
        )
    except Exception as exc:
        logger.warning("Gemini summary fallback triggered: %s", type(exc).__name__)
        return _deterministic_fallback(incident, detections, routes)
