from __future__ import annotations

from typing import Dict, List

from ..models import (
    AISummary,
    AgentPipelineStep,
    DetectionRecord,
    FacilityInfo,
    GeolocationInfo,
    GroundTruthPoint,
    Incident,
    IncidentAnalysisResult,
    RoadRouteInfo,
)
from .scoring import compute_priority_score


def _make_demo_detection(
    det_id: str,
    incident_id: str,
    obj_class: str,
    assessment_label: str,
    confidence: float,
    bbox: List[float],
    source_media: str,
    timestamp: str,
    lat: float | None,
    lon: float | None,
    geo_status: str,
    geo_method: str,
    constellation: str | None,
    people_cnt: int,
    possible_dmg: bool,
    bld_cnt: int,
    road_status: str,
    facility_km: float | None,
    frame_index: int | None = None,
) -> DetectionRecord:
    breakdown = compute_priority_score(
        verified_people_count=people_cnt,
        possible_damage_flag=possible_dmg,
        affected_buildings_count=bld_cnt,
        road_access_status=road_status,
        nearest_facility_km=facility_km,
        detection_confidence=confidence,
        geolocation_status=geo_status,
    )
    return DetectionRecord(
        id=det_id,
        incident_id=incident_id,
        object_class=obj_class,
        assessment_label=assessment_label,
        needs_review=True,
        confidence=confidence,
        bbox_pixel=bbox,
        source_media=source_media,
        frame_index=frame_index,
        track_id=None,
        timestamp=timestamp,
        latitude=lat,
        longitude=lon,
        geolocation=GeolocationInfo(
            status=geo_status,  # type: ignore[arg-type]
            method=geo_method,
            crs="EPSG:4326",
            constellation=constellation,
            uncertainty_m=7.5 if geo_status == "navic_verified" else (12.0 if geo_status == "georeferenced" else None),
            notes="DEMO sample telemetry for prototype visualization only.",
        ),
        priority_score=breakdown.total_score,
        priority_tier=breakdown.tier,
        priority_breakdown=breakdown,
        provenance={
            "is_demo": True,
            "model": "DEMO-sample-fixture",
            "pipeline_version": "1.0.0",
            "media_id": source_media,
        },
    )


def build_demo_store() -> Dict[str, IncidentAnalysisResult]:
    store: Dict[str, IncidentAnalysisResult] = {}

    # ------------------------------------------------------------------
    # 1. CHENNAI REGION DEMO SCENARIO (Primary Default Focus + NavIC)
    # ------------------------------------------------------------------
    chennai_inc = Incident(
        id="demo-chennai-flood",
        title="[DEMO] Chennai Coastal & Adyar Basin Flood Assessment",
        region="chennai",
        disaster_type="flood",
        status="active",
        is_demo=True,
        center_lat=13.0358,
        center_lon=80.2365,
        zoom=12,
        created_at="2026-12-01T04:15:00Z",
        updated_at="2026-12-01T05:10:00Z",
        description=(
            "DEMO SAMPLE SCENARIO (Not real-time emergency data): Simulated post-cyclone urban waterlogging "
            "assessment across Velachery, Adyar estuary, and Saidapet corridors in Chennai using NavIC/IRNSS "
            "telemetry + open-source OSM road context."
        ),
        positioning_system="NavIC / IRNSS + WGS84 (DEMO)",
        affected_area_geojson={
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "properties": {"name": "Velachery / Pallikaranai Waterlogging Zone (DEMO)", "severity": "HIGH"},
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [
                            [
                                [80.205, 12.965],
                                [80.242, 12.965],
                                [80.242, 12.995],
                                [80.205, 12.995],
                                [80.205, 12.965],
                            ]
                        ],
                    },
                },
                {
                    "type": "Feature",
                    "properties": {"name": "Adyar / Saidapet Low-Lying Corridor (DEMO)", "severity": "CRITICAL"},
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [
                            [
                                [80.218, 13.010],
                                [80.258, 13.010],
                                [80.258, 13.032],
                                [80.218, 13.032],
                                [80.218, 13.010],
                            ]
                        ],
                    },
                },
            ],
        },
        facilities=[
            FacilityInfo(
                id="fac-chn-1",
                name="Rajiv Gandhi Govt General Hospital (Chennai Central)",
                kind="hospital",
                latitude=13.0818,
                longitude=80.2755,
                region="chennai",
                is_demo=True,
                notes="Tertiary emergency hospital",
            ),
            FacilityInfo(
                id="fac-chn-2",
                name="Guindy / Anna Univ SDRF Staging Hub",
                kind="ndrf_hub",
                latitude=13.0108,
                longitude=80.2354,
                region="chennai",
                is_demo=True,
                notes="State disaster response staging reference",
            ),
            FacilityInfo(
                id="fac-chn-3",
                name="Velachery Relief Shelter (School Campus)",
                kind="shelter",
                latitude=12.9815,
                longitude=80.2180,
                region="chennai",
                is_demo=True,
                notes="Sample evacuation shelter",
            ),
        ],
        ground_truth_points=[
            GroundTruthPoint(
                id="gt-chn-1",
                label="Saidapet Bridge Survey Pin (DEMO)",
                latitude=13.0214,
                longitude=80.2232,
                is_demo=True,
            ),
            GroundTruthPoint(
                id="gt-chn-2",
                label="Velachery Main Rd Junction (DEMO)",
                latitude=12.9791,
                longitude=80.2214,
                is_demo=True,
            ),
        ],
    )

    chennai_dets = [
        _make_demo_detection(
            "det-chn-01",
            chennai_inc.id,
            "person",
            "person detected (rooftop cluster — verify welfare)",
            0.89,
            [142.0, 118.0, 210.0, 198.0],
            "demo_chennai_adyar_uav_01.tif",
            "2026-12-01T04:22:00Z",
            13.02135,
            80.22315,
            "navic_verified",
            "navic_nmea_telemetry",
            "NavIC / IRNSS ($IRGGA)",
            people_cnt=4,
            possible_dmg=True,
            bld_cnt=3,
            road_status="disrupted_reported",
            facility_km=1.78,
        ),
        _make_demo_detection(
            "det-chn-02",
            chennai_inc.id,
            "boat",
            "watercraft / rescue boat observed",
            0.84,
            [312.0, 205.0, 415.0, 268.0],
            "demo_chennai_velachery_frame04.jpg",
            "2026-12-01T04:30:00Z",
            12.97915,
            80.22135,
            "navic_verified",
            "navic_nmea_telemetry",
            "Multi-GNSS (NavIC + GPS)",
            people_cnt=2,
            possible_dmg=False,
            bld_cnt=4,
            road_status="unverified",
            facility_km=0.45,
            frame_index=4,
        ),
        _make_demo_detection(
            "det-chn-03",
            chennai_inc.id,
            "car",
            "vehicle detected in standing water — possible damage / needs review",
            0.78,
            [490.0, 310.0, 588.0, 382.0],
            "demo_chennai_pallikaranai_sat.tif",
            "2026-12-01T04:40:00Z",
            12.9718,
            80.2145,
            "georeferenced",
            "geotiff_affine_crs_transform",
            "WGS84 / UTM 44N -> NavIC Datum",
            people_cnt=0,
            possible_dmg=True,
            bld_cnt=2,
            road_status="disrupted_reported",
            facility_km=1.15,
        ),
        _make_demo_detection(
            "det-chn-04",
            chennai_inc.id,
            "building",
            "inundated structure roof — possible damage / needs review",
            0.71,
            [88.0, 260.0, 224.0, 370.0],
            "demo_chennai_ennore_untagged.jpg",
            "2026-12-01T04:50:00Z",
            None,
            None,
            "location unavailable",
            "no_geospatial_metadata",
            None,
            people_cnt=0,
            possible_dmg=True,
            bld_cnt=5,
            road_status="unverified",
            facility_km=None,
        ),
    ]

    store[chennai_inc.id] = IncidentAnalysisResult(
        incident=chennai_inc,
        mode_label="DEMO",
        detections=chennai_dets,
        routes=[
            RoadRouteInfo(
                from_label="Saidapet / Adyar Cluster (DEMO)",
                to_facility="Guindy / Anna Univ SDRF Staging Hub",
                provider_name="OSRM Baseline (DEMO Sample)",
                distance_km=2.4,
                estimated_minutes=7.5,
                geometry_geojson={
                    "type": "LineString",
                    "coordinates": [[80.22315, 13.02135], [80.2285, 13.0165], [80.2354, 13.0108]],
                },
                fetched_at="2026-12-01T05:00:00Z",
                status="demo_fallback",
            )
        ],
        pipeline_steps=[
            AgentPipelineStep(step_number=1, agent_name="Ingestion & Metadata Agent", status="completed", duration_ms=12.4, summary="Loaded 4 DEMO sample media frames for Chennai region."),
            AgentPipelineStep(step_number=2, agent_name="Vision Analysis Agent (YOLO/OpenCV)", status="completed", duration_ms=48.2, summary="4 object detections annotated; uncertain damage marked 'needs review'."),
            AgentPipelineStep(step_number=3, agent_name="Geolocation & NavIC/CRS Agent", status="completed", duration_ms=9.1, summary="2 NavIC/IRNSS fixes, 1 GeoTIFF CRS transform, 1 location unavailable."),
            AgentPipelineStep(step_number=4, agent_name="Spatial Context & Road Agent", status="completed", duration_ms=14.8, summary="Computed baseline distance to Guindy SDRF Hub (road passability unverified)."),
            AgentPipelineStep(step_number=5, agent_name="Transparent Priority Scoring Agent", status="completed", duration_ms=2.3, summary="Computed explainable 5-factor scores (1 CRITICAL, 2 HIGH, 1 MEDIUM)."),
            AgentPipelineStep(step_number=6, agent_name="Incident Summary Agent", status="fallback", duration_ms=1.9, summary="Deterministic grounded summary generated (DEMO mode)."),
        ],
        ai_summary=AISummary(
            mode="deterministic_fallback",
            model_name="deterministic-template-v1",
            generated_at="2026-12-01T05:00:00Z",
            executive_summary=(
                "[DEMO SAMPLE] Chennai Adyar/Velachery flood sample includes 4 detections: 1 CRITICAL cluster "
                "(4 persons near Saidapet with NavIC/IRNSS coordinates), 2 HIGH-priority records, and 1 untagged "
                "frame with 'location unavailable'."
            ),
            key_observations=[
                "NavIC/IRNSS telemetry positioned 2 detections in the Adyar/Velachery basin.",
                "1 uploaded frame lacks geospatial metadata and is correctly marked 'location unavailable'.",
                "Nearest baseline facility is Guindy SDRF Staging Hub (~2.4 km baseline route).",
            ],
            uncertainty_and_limitations=[
                "Sample DEMO dataset for demonstration only — not live satellite or live emergency data.",
                "Road passability cannot be assumed open without verified field/NDMA SACHET updates.",
            ],
            recommended_verification_checks=[
                "Review annotated frames for all 'possible damage / needs review' flags.",
                "Check NDMA SACHET live RSS panel for active Tamil Nadu / Chennai warnings.",
            ],
            grounded_detection_count=4,
        ),
        last_analyzed_at="2026-12-01T05:00:00Z",
    )

    # ------------------------------------------------------------------
    # 2. KERALA FLOOD & LANDSLIDE DEMO SCENARIO
    # ------------------------------------------------------------------
    kerala_inc = Incident(
        id="demo-kerala-flood",
        title="[DEMO] Kerala Monsoon Flood & Landslide Assessment (Wayanad / Thrissur)",
        region="kerala",
        disaster_type="flood",
        status="active",
        is_demo=True,
        center_lat=11.5525,
        center_lon=76.1320,
        zoom=11,
        created_at="2026-12-01T03:00:00Z",
        updated_at="2026-12-01T04:45:00Z",
        description=(
            "DEMO SAMPLE SCENARIO: Simulated monsoon flood & terrain impact assessment in Wayanad/Chaliyar basin, Kerala."
        ),
        positioning_system="NavIC / IRNSS + GeoTIFF EPSG:32643 (DEMO)",
        affected_area_geojson={
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "properties": {"name": "Meppadi / Chooralmala Terrain Watch Zone (DEMO)", "severity": "CRITICAL"},
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [
                            [
                                [76.115, 11.485],
                                [76.165, 11.485],
                                [76.165, 11.525],
                                [76.115, 11.525],
                                [76.115, 11.485],
                            ]
                        ],
                    },
                }
            ],
        },
        facilities=[
            FacilityInfo(
                id="fac-ker-1",
                name="Wayanad District Hospital (Mananthavady)",
                kind="hospital",
                latitude=11.8014,
                longitude=76.0044,
                region="kerala",
                is_demo=True,
            ),
            FacilityInfo(
                id="fac-ker-2",
                name="Kalpetta SDRF & Civil Station Hub",
                kind="ndrf_hub",
                latitude=11.6103,
                longitude=76.0825,
                region="kerala",
                is_demo=True,
            ),
        ],
        ground_truth_points=[
            GroundTruthPoint(
                id="gt-ker-1",
                label="Meppadi Access Bridge Pin (DEMO)",
                latitude=11.5558,
                longitude=76.1355,
                is_demo=True,
            )
        ],
    )

    kerala_dets = [
        _make_demo_detection(
            "det-ker-01",
            kerala_inc.id,
            "person",
            "person detected near landslide margin (verify welfare)",
            0.86,
            [200.0, 140.0, 265.0, 230.0],
            "demo_kerala_wayanad_01.tif",
            "2026-12-01T03:45:00Z",
            11.5042,
            76.1388,
            "georeferenced",
            "geotiff_affine_crs_transform",
            "EPSG:32643 -> WGS84",
            people_cnt=3,
            possible_dmg=True,
            bld_cnt=4,
            road_status="disrupted_reported",
            facility_km=13.2,
        ),
        _make_demo_detection(
            "det-ker-02",
            kerala_inc.id,
            "truck",
            "utility vehicle stranded — possible damage / needs review",
            0.79,
            [350.0, 240.0, 460.0, 310.0],
            "demo_kerala_kalpetta_drone.jpg",
            "2026-12-01T04:00:00Z",
            11.55585,
            76.13545,
            "navic_verified",
            "navic_nmea_telemetry",
            "NavIC / IRNSS ($IRGGA)",
            people_cnt=1,
            possible_dmg=True,
            bld_cnt=2,
            road_status="unverified",
            facility_km=8.3,
        ),
    ]

    store[kerala_inc.id] = IncidentAnalysisResult(
        incident=kerala_inc,
        mode_label="DEMO",
        detections=kerala_dets,
        routes=[
            RoadRouteInfo(
                from_label="Meppadi Sector (DEMO)",
                to_facility="Kalpetta SDRF & Civil Station Hub",
                provider_name="OSRM Baseline (DEMO Sample)",
                distance_km=11.4,
                estimated_minutes=24.0,
                geometry_geojson={
                    "type": "LineString",
                    "coordinates": [[76.1388, 11.5042], [76.120, 11.555], [76.0825, 11.6103]],
                },
                fetched_at="2026-12-01T04:10:00Z",
                status="demo_fallback",
            )
        ],
        pipeline_steps=[
            AgentPipelineStep(step_number=1, agent_name="Ingestion & Metadata Agent", status="completed", duration_ms=10.1, summary="Loaded 2 DEMO sample media items for Kerala."),
            AgentPipelineStep(step_number=2, agent_name="Vision Analysis Agent (YOLO/OpenCV)", status="completed", duration_ms=41.0, summary="Detected 1 person cluster and 1 utility truck; damage flagged for review."),
            AgentPipelineStep(step_number=3, agent_name="Geolocation & NavIC/CRS Agent", status="completed", duration_ms=8.5, summary="Converted GeoTIFF UTM Zone 43N & NavIC telemetry to WGS84."),
            AgentPipelineStep(step_number=4, agent_name="Spatial Context & Road Agent", status="completed", duration_ms=12.0, summary="Linked Kalpetta SDRF Hub baseline route (~11.4 km)."),
            AgentPipelineStep(step_number=5, agent_name="Transparent Priority Scoring Agent", status="completed", duration_ms=1.8, summary="1 CRITICAL and 1 HIGH priority record scored."),
            AgentPipelineStep(step_number=6, agent_name="Incident Summary Agent", status="fallback", duration_ms=1.5, summary="Deterministic grounded summary generated (DEMO mode)."),
        ],
        ai_summary=AISummary(
            mode="deterministic_fallback",
            model_name="deterministic-template-v1",
            generated_at="2026-12-01T04:10:00Z",
            executive_summary=(
                "[DEMO SAMPLE] Kerala Wayanad scenario highlights 2 detections (3 persons near landslide margin; "
                "1 vehicle flagged for road blockage review). Sample data only."
            ),
            key_observations=[
                "GeoTIFF UTM Zone 43N + NavIC telemetry used to project detections onto map.",
                "Nearest response hub is Kalpetta (~11.4 km baseline route; mountain road passability unverified).",
            ],
            uncertainty_and_limitations=[
                "DEMO scenario; not live imagery or real-time emergency dispatch.",
                "Possible structural/terrain damage requires visual analyst verification.",
            ],
            recommended_verification_checks=[
                "Check NDMA SACHET Kerala alerts and Copernicus EMS activations.",
            ],
            grounded_detection_count=2,
        ),
        last_analyzed_at="2026-12-01T04:10:00Z",
    )

    # ------------------------------------------------------------------
    # 3. NEPAL EARTHQUAKE DEMO SCENARIO
    # ------------------------------------------------------------------
    nepal_inc = Incident(
        id="demo-nepal-earthquake",
        title="[DEMO] Nepal Earthquake Structural & Access Assessment (Kathmandu Valley)",
        region="nepal",
        disaster_type="earthquake",
        status="active",
        is_demo=True,
        center_lat=27.7050,
        center_lon=85.3240,
        zoom=12,
        created_at="2026-12-01T02:30:00Z",
        updated_at="2026-12-01T04:00:00Z",
        description=(
            "DEMO SAMPLE SCENARIO: Simulated post-seismic urban building & corridor assessment in Kathmandu Valley, Nepal."
        ),
        positioning_system="GeoTIFF EPSG:32645 + EXIF GNSS (DEMO)",
        affected_area_geojson={
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "properties": {"name": "Patan / Lalitpur Historic Core Review Zone (DEMO)", "severity": "HIGH"},
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [
                            [
                                [85.312, 27.665],
                                [85.338, 27.665],
                                [85.338, 27.685],
                                [85.312, 27.685],
                                [85.312, 27.665],
                            ]
                        ],
                    },
                }
            ],
        },
        facilities=[
            FacilityInfo(
                id="fac-npl-1",
                name="Tribhuvan University Teaching Hospital",
                kind="hospital",
                latitude=27.7357,
                longitude=85.3304,
                region="nepal",
                is_demo=True,
            ),
            FacilityInfo(
                id="fac-npl-2",
                name="NEOC / Singh Durbar Coordination Hub",
                kind="command_post",
                latitude=27.6982,
                longitude=85.3230,
                region="nepal",
                is_demo=True,
            ),
        ],
        ground_truth_points=[
            GroundTruthPoint(
                id="gt-npl-1",
                label="Patan Durbar Open Assembly Pin (DEMO)",
                latitude=27.6727,
                longitude=85.3253,
                is_demo=True,
            )
        ],
    )

    nepal_dets = [
        _make_demo_detection(
            "det-npl-01",
            nepal_inc.id,
            "person",
            "person cluster in open assembly area (verify welfare)",
            0.91,
            [110.0, 180.0, 210.0, 270.0],
            "demo_nepal_patan_01.tif",
            "2026-12-01T02:50:00Z",
            27.67275,
            85.32528,
            "georeferenced",
            "geotiff_affine_crs_transform",
            "EPSG:32645 -> WGS84",
            people_cnt=5,
            possible_dmg=True,
            bld_cnt=6,
            road_status="unverified",
            facility_km=2.85,
        ),
        _make_demo_detection(
            "det-npl-02",
            nepal_inc.id,
            "bus",
            "transit vehicle near narrow corridor — possible blockage / needs review",
            0.76,
            [400.0, 190.0, 520.0, 285.0],
            "demo_nepal_bhaktapur_approx.jpg",
            "2026-12-01T03:05:00Z",
            27.6710,
            85.4298,
            "approximate",
            "user_supplied_approximate_anchor",
            "Manual / Uncalibrated",
            people_cnt=0,
            possible_dmg=True,
            bld_cnt=3,
            road_status="disrupted_reported",
            facility_km=10.9,
        ),
    ]

    store[nepal_inc.id] = IncidentAnalysisResult(
        incident=nepal_inc,
        mode_label="DEMO",
        detections=nepal_dets,
        routes=[
            RoadRouteInfo(
                from_label="Patan Core (DEMO)",
                to_facility="NEOC / Singh Durbar Coordination Hub",
                provider_name="OSRM Baseline (DEMO Sample)",
                distance_km=3.4,
                estimated_minutes=11.0,
                geometry_geojson={
                    "type": "LineString",
                    "coordinates": [[85.32528, 27.67275], [85.3210, 27.6850], [85.3230, 27.6982]],
                },
                fetched_at="2026-12-01T03:15:00Z",
                status="demo_fallback",
            )
        ],
        pipeline_steps=[
            AgentPipelineStep(step_number=1, agent_name="Ingestion & Metadata Agent", status="completed", duration_ms=9.8, summary="Loaded 2 DEMO sample media items for Nepal."),
            AgentPipelineStep(step_number=2, agent_name="Vision Analysis Agent (YOLO/OpenCV)", status="completed", duration_ms=39.4, summary="Detected 5-person assembly cluster and 1 corridor vehicle."),
            AgentPipelineStep(step_number=3, agent_name="Geolocation & NavIC/CRS Agent", status="completed", duration_ms=7.2, summary="1 GeoTIFF CRS projection + 1 user-supplied approximate anchor."),
            AgentPipelineStep(step_number=4, agent_name="Spatial Context & Road Agent", status="completed", duration_ms=11.4, summary="Computed baseline route to NEOC Singh Durbar (~3.4 km)."),
            AgentPipelineStep(step_number=5, agent_name="Transparent Priority Scoring Agent", status="completed", duration_ms=2.0, summary="1 CRITICAL and 1 HIGH priority record computed."),
            AgentPipelineStep(step_number=6, agent_name="Incident Summary Agent", status="fallback", duration_ms=1.4, summary="Deterministic grounded summary generated (DEMO mode)."),
        ],
        ai_summary=AISummary(
            mode="deterministic_fallback",
            model_name="deterministic-template-v1",
            generated_at="2026-12-01T03:15:00Z",
            executive_summary=(
                "[DEMO SAMPLE] Nepal Kathmandu Valley scenario includes 2 detections: 1 CRITICAL cluster in Patan "
                "and 1 HIGH-priority vehicle near Bhaktapur marked 'approximate'."
            ),
            key_observations=[
                "GeoTIFF UTM Zone 45N coordinates aligned near Patan assembly area.",
                "Bhaktapur detection uses approximate anchor and requires surveyed verification.",
            ],
            uncertainty_and_limitations=[
                "DEMO sample records only; connect Nepal BIPAD public feed for published national incidents.",
                "Object detection does not prove structural safety or collapse.",
            ],
            recommended_verification_checks=[
                "Cross-check Nepal BIPAD Portal status and Copernicus EMS activations.",
            ],
            grounded_detection_count=2,
        ),
        last_analyzed_at="2026-12-01T03:15:00Z",
    )

    return store
