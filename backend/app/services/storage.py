from __future__ import annotations

import csv
import io
import json
import uuid
from pathlib import Path
from typing import Dict, List, Literal, Optional, Tuple

import cv2
from fastapi import HTTPException, UploadFile

from ..config import settings
from ..models import DetectionRecord, MediaUploadResponse
from ..providers.base import utc_now_iso
from .geolocation import georeference_engine

ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
ALLOWED_GEOTIFF_EXTENSIONS = {".tif", ".tiff"}
ALLOWED_VIDEO_EXTENSIONS = {".mp4", ".avi", ".mov", ".mkv", ".webm"}
ALLOWED_EXTENSIONS = ALLOWED_IMAGE_EXTENSIONS | ALLOWED_GEOTIFF_EXTENSIONS | ALLOWED_VIDEO_EXTENSIONS

ALLOWED_CONTENT_TYPES = {
    "image/jpeg",
    "image/png",
    "image/webp",
    "image/bmp",
    "image/tiff",
    "image/x-tiff",
    "application/octet-stream",
    "video/mp4",
    "video/x-msvideo",
    "video/quicktime",
    "video/x-matroska",
    "video/webm",
}


def sanitize_filename(raw_name: Optional[str]) -> str:
    if not raw_name:
        return "upload.bin"
    name = Path(raw_name).name  # strip directory components
    cleaned = "".join(ch if ch.isalnum() or ch in ("-", "_", ".") else "_" for ch in name)
    return cleaned[:100] or "upload.bin"


def classify_extension(ext: str) -> Literal["image", "geotiff", "video"]:
    if ext in ALLOWED_GEOTIFF_EXTENSIONS:
        return "geotiff"
    if ext in ALLOWED_VIDEO_EXTENSIONS:
        return "video"
    return "image"


async def validate_and_save_upload(incident_id: str, file: UploadFile) -> Tuple[Path, MediaUploadResponse]:
    safe_orig = sanitize_filename(file.filename)
    ext = Path(safe_orig).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Unsupported file extension '{ext or 'none'}'. "
                f"Supported formats: {', '.join(sorted(ALLOWED_EXTENSIONS))}."
            ),
        )

    if file.content_type and file.content_type.lower() not in ALLOWED_CONTENT_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported MIME content-type '{file.content_type}'.",
        )

    media_id = f"med_{uuid.uuid4().hex[:12]}"
    server_filename = f"{media_id}{ext}"
    incident_dir = settings.upload_dir / sanitize_filename(incident_id)
    incident_dir.mkdir(parents=True, exist_ok=True)
    target_path = (incident_dir / server_filename).resolve()

    # Path traversal guard
    if not str(target_path).startswith(str(settings.upload_dir.resolve())):
        raise HTTPException(status_code=400, detail="Invalid storage path.")

    # Stream to disk while enforcing size limit
    total_bytes = 0
    chunk_size = 512 * 1024
    try:
        with open(target_path, "wb") as out_f:
            while True:
                chunk = await file.read(chunk_size)
                if not chunk:
                    break
                total_bytes += len(chunk)
                if total_bytes > settings.max_upload_bytes:
                    raise HTTPException(
                        status_code=413,
                        detail=(
                            f"Upload exceeds maximum allowed size of {settings.max_upload_mb} MB "
                            f"({settings.max_upload_bytes} bytes)."
                        ),
                    )
                out_f.write(chunk)
    except HTTPException:
        if target_path.exists():
            target_path.unlink(missing_ok=True)
        raise
    except Exception as exc:
        if target_path.exists():
            target_path.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail=f"Failed to save upload: {type(exc).__name__}")

    if total_bytes == 0:
        target_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="Uploaded file is empty (0 bytes).")

    media_kind = classify_extension(ext)
    width: Optional[int] = None
    height: Optional[int] = None
    has_geotiff_crs = False
    has_exif_gnss = False
    has_navic_metadata = False
    notes_parts: List[str] = []

    # Verify decoded media content
    if media_kind == "video":
        cap = cv2.VideoCapture(str(target_path))
        if not cap.isOpened():
            cap.release()
            target_path.unlink(missing_ok=True)
            raise HTTPException(status_code=400, detail="Uploaded video could not be decoded by OpenCV.")
        ok, _ = cap.read()
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        cap.release()
        if not ok or width <= 0 or height <= 0:
            target_path.unlink(missing_ok=True)
            raise HTTPException(status_code=400, detail="Uploaded video contains no readable frames.")
        notes_parts.append(f"Decoded video stream ({width}x{height}).")
    else:
        if media_kind == "geotiff":
            geo_info = georeference_engine.inspect_geotiff(target_path)
            has_geotiff_crs = bool(geo_info.get("has_geotiff_crs"))
            width = geo_info.get("width")
            height = geo_info.get("height")
            if has_geotiff_crs:
                notes_parts.append(f"GeoTIFF CRS detected: {geo_info.get('crs')}.")
            else:
                notes_parts.append(f"TIFF lacks georeferenced CRS ({geo_info.get('reason')}).")

        img = cv2.imread(str(target_path))
        if img is not None:
            height, width = img.shape[:2]
        elif width is None or height is None:
            target_path.unlink(missing_ok=True)
            raise HTTPException(status_code=400, detail="Uploaded image file could not be decoded.")

        exif_gps = georeference_engine.inspect_exif_gps(target_path)
        if exif_gps:
            has_exif_gnss = True
            if "navic" in str(exif_gps.get("constellation", "")).lower():
                has_navic_metadata = True
            notes_parts.append(f"EXIF GNSS detected ({exif_gps.get('constellation')}).")

    # Generate initial clean JPG preview for browser display
    preview_name = f"{media_id}_raw_preview.jpg"
    preview_path = settings.output_dir / preview_name
    _write_preview_jpeg(target_path, media_kind, preview_path)

    meta = MediaUploadResponse(
        media_id=media_id,
        incident_id=incident_id,
        original_filename_sanitized=safe_orig,
        media_kind=media_kind,
        size_bytes=total_bytes,
        width=width,
        height=height,
        has_geotiff_crs=has_geotiff_crs,
        has_exif_gnss=has_exif_gnss,
        has_navic_metadata=has_navic_metadata,
        uploaded_at=utc_now_iso(),
        preview_url=f"/api/outputs/{preview_name}",
        notes=" ".join(notes_parts),
    )
    return target_path, meta


def _write_preview_jpeg(source_path: Path, media_kind: str, out_path: Path) -> None:
    try:
        if media_kind == "video":
            cap = cv2.VideoCapture(str(source_path))
            ok, frame = cap.read()
            cap.release()
            if ok and frame is not None:
                cv2.imwrite(str(out_path), frame)
                return
        frame = cv2.imread(str(source_path))
        if frame is not None:
            cv2.imwrite(str(out_path), frame)
            return
        if media_kind == "geotiff":
            from .vision import vision_analyzer

            bgr = vision_analyzer._read_geotiff_preview_bgr(source_path)
            if bgr is not None:
                cv2.imwrite(str(out_path), bgr)
    except Exception:
        pass


def detections_to_geojson(incident_id: str, detections: List[DetectionRecord]) -> Dict:
    features = []
    for d in detections:
        geometry = (
            {"type": "Point", "coordinates": [d.longitude, d.latitude]}
            if (d.latitude is not None and d.longitude is not None)
            else None
        )
        features.append(
            {
                "type": "Feature",
                "id": d.id,
                "geometry": geometry,
                "properties": {
                    "incident_id": d.incident_id,
                    "object_class": d.object_class,
                    "assessment_label": d.assessment_label,
                    "needs_review": d.needs_review,
                    "confidence": d.confidence,
                    "bbox_pixel": d.bbox_pixel,
                    "source_media": d.source_media,
                    "frame_index": d.frame_index,
                    "track_id": d.track_id,
                    "timestamp": d.timestamp,
                    "geolocation_status": d.geolocation.status,
                    "geolocation_method": d.geolocation.method,
                    "constellation": d.geolocation.constellation,
                    "crs": d.geolocation.crs,
                    "priority_score": d.priority_score,
                    "priority_tier": d.priority_tier,
                    "priority_factors": [f.model_dump() for f in d.priority_breakdown.factors],
                    "provenance": d.provenance,
                },
            }
        )
    return {
        "type": "FeatureCollection",
        "name": f"incident_{incident_id}_detections",
        "features": features,
    }


def detections_to_csv(detections: List[DetectionRecord]) -> str:
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "detection_id",
            "incident_id",
            "object_class",
            "assessment_label",
            "needs_review",
            "confidence",
            "bbox_pixel",
            "source_media",
            "frame_index",
            "track_id",
            "timestamp",
            "latitude",
            "longitude",
            "geolocation_status",
            "geolocation_method",
            "constellation",
            "priority_score",
            "priority_tier",
            "factor_breakdown_json",
            "is_demo",
        ]
    )
    for d in detections:
        writer.writerow(
            [
                d.id,
                d.incident_id,
                d.object_class,
                d.assessment_label,
                d.needs_review,
                d.confidence,
                json.dumps(d.bbox_pixel),
                d.source_media,
                d.frame_index if d.frame_index is not None else "",
                d.track_id if d.track_id is not None else "",
                d.timestamp,
                d.latitude if d.latitude is not None else "",
                d.longitude if d.longitude is not None else "",
                d.geolocation.status,
                d.geolocation.method,
                d.geolocation.constellation or "",
                d.priority_score,
                d.priority_tier,
                json.dumps(
                    [
                        {"name": f.name, "contribution": f.contribution, "raw_value": f.raw_value}
                        for f in d.priority_breakdown.factors
                    ]
                ),
                bool(d.provenance.get("is_demo", False)),
            ]
        )
    return output.getvalue()
