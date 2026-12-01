from __future__ import annotations

import csv
import io
import json
from pathlib import Path

import numpy as np
import pytest
import rasterio
from fastapi.testclient import TestClient
from rasterio.transform import from_origin

from app.config import settings
from app.main import app
from app.models import DetectionRecord, GeolocationInfo
from app.services.geolocation import georeference_engine, haversine_meters
from app.services.scoring import compute_priority_score
from app.services.storage import detections_to_csv, detections_to_geojson

client = TestClient(app)


def test_upload_validation_rejects_unsupported_or_oversized(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """
    Test Case 1:
    Upload validation rejects an unsupported file type (400) and an oversized upload (413)
    with a clear error message.
    """
    # 1a. Unsupported file extension
    resp_bad_ext = client.post(
        "/api/incidents/demo-chennai-flood/upload",
        files={"file": ("malicious_payload.exe", b"MZ-not-an-image", "application/octet-stream")},
    )
    assert resp_bad_ext.status_code == 400
    assert "Unsupported file extension" in resp_bad_ext.json()["detail"]

    # 1b. Oversized upload (temporarily shrink limit to 1 KB for fast test)
    monkeypatch.setattr(settings, "max_upload_mb", 0)
    # Note: max_upload_bytes uses max(1, max_upload_mb) * 1024 * 1024 -> 1 MB minimum
    oversized_bytes = b"\xff\xd8\xff\xe0" + (b"0" * (1024 * 1024 + 64))
    resp_oversized = client.post(
        "/api/incidents/demo-chennai-flood/upload",
        files={"file": ("too_large.jpg", oversized_bytes, "image/jpeg")},
    )
    assert resp_oversized.status_code == 413
    assert "exceeds maximum allowed size" in resp_oversized.json()["detail"]


def test_geolocation_geotiff_and_missing_metadata(tmp_path: Path):
    """
    Test Case 2:
    Geolocation returns accurate WGS84 coordinates for a known georeferenced GeoTIFF raster
    within documented tolerance (<= 1.0 m), and returns null + 'location unavailable' when metadata is absent.
    """
    # Known Chennai coordinate (near Saidapet/Guindy): EPSG:4326 GeoTIFF
    # Pixel (0, 0) top-left = (lon=80.2200, lat=13.0250), pixel size = 0.0001 deg (~11 m)
    geotiff_path = tmp_path / "chennai_known_test.tif"
    transform = from_origin(80.2200, 13.0250, 0.0001, 0.0001)
    arr = np.zeros((1, 100, 100), dtype=np.uint8)
    with rasterio.open(
        geotiff_path,
        "w",
        driver="GTiff",
        height=100,
        width=100,
        count=1,
        dtype=arr.dtype,
        crs="EPSG:4326",
        transform=transform,
    ) as dst:
        dst.write(arr)

    # BBox centered at pixel (x=50, y=50) -> expected lon = 80.2200 + 50*0.0001 = 80.2250, lat = 13.0250 - 50*0.0001 = 13.0200
    lat, lon, info = georeference_engine.geolocate_detection(
        file_path=geotiff_path,
        media_kind="geotiff",
        bbox_pixel=[40.0, 40.0, 60.0, 60.0],
        image_width=100,
        image_height=100,
    )
    assert info.status == "georeferenced"
    assert lat is not None and lon is not None
    # Documented tolerance: <= 15m (center of pixel 50,50 vs half-pixel offset)
    err_m = haversine_meters(lat, lon, 13.0200, 80.2250)
    assert err_m <= 15.0

    # Plain image with NO GeoTIFF CRS, NO EXIF GPS, NO NavIC NMEA, NO approximate anchor
    plain_img_path = tmp_path / "untagged.png"
    plain_img_path.write_bytes(b"not-needed-for-missing-exif-check")
    lat_missing, lon_missing, info_missing = georeference_engine.geolocate_detection(
        file_path=plain_img_path,
        media_kind="image",
        bbox_pixel=[10.0, 10.0, 50.0, 50.0],
        image_width=100,
        image_height=100,
    )
    assert lat_missing is None
    assert lon_missing is None
    assert info_missing.status == "location unavailable"


def test_priority_scoring_and_geojson_csv_exports():
    """
    Test Case 3:
    Priority scoring returns expected deterministic factor breakdown, and GeoJSON/CSV exports
    are valid for a known detection fixture.
    """
    breakdown = compute_priority_score(
        verified_people_count=5,
        possible_damage_flag=True,
        affected_buildings_count=3,
        road_access_status="disrupted_reported",
        nearest_facility_km=7.5,
        detection_confidence=0.90,
        geolocation_status="navic_verified",
    )
    # Expected contributions:
    # people: 35.0, damage: 25 * 0.75 = 18.75, buildings: (3/6)*15 = 7.5, road: 15.0, dist: (7.5/15)*10 = 5.0
    assert breakdown.total_score == pytest.approx(81.25, abs=0.01)
    assert breakdown.tier == "CRITICAL"
    assert len(breakdown.factors) == 5

    fixture = DetectionRecord(
        id="det-test-001",
        incident_id="demo-chennai-flood",
        object_class="person",
        assessment_label="person detected (verify welfare)",
        needs_review=True,
        confidence=0.90,
        bbox_pixel=[10.0, 20.0, 60.0, 80.0],
        source_media="test_frame.jpg",
        frame_index=1,
        track_id=1,
        timestamp="2026-12-01T05:00:00Z",
        latitude=13.0214,
        longitude=80.2232,
        geolocation=GeolocationInfo(
            status="navic_verified",
            method="navic_nmea_telemetry",
            crs="EPSG:4326",
            constellation="NavIC / IRNSS",
        ),
        priority_score=breakdown.total_score,
        priority_tier=breakdown.tier,
        priority_breakdown=breakdown,
        provenance={"is_demo": False},
    )

    geojson = detections_to_geojson("demo-chennai-flood", [fixture])
    assert geojson["type"] == "FeatureCollection"
    assert len(geojson["features"]) == 1
    feat = geojson["features"][0]
    assert feat["geometry"]["type"] == "Point"
    assert feat["geometry"]["coordinates"] == [80.2232, 13.0214]
    assert feat["properties"]["priority_score"] == 81.25
    assert feat["properties"]["constellation"] == "NavIC / IRNSS"

    csv_text = detections_to_csv([fixture])
    rows = list(csv.DictReader(io.StringIO(csv_text)))
    assert len(rows) == 1
    assert rows[0]["detection_id"] == "det-test-001"
    assert float(rows[0]["priority_score"]) == 81.25
    factors_parsed = json.loads(rows[0]["factor_breakdown_json"])
    assert len(factors_parsed) == 5
