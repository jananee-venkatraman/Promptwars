from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from PIL import ExifTags, Image

from ..models import (
    DetectionRecord,
    GeolocationInfo,
    GroundTruthErrorEntry,
    GroundTruthValidationRequest,
    GroundTruthValidationSummary,
)

try:
    import rasterio
    from pyproj import Transformer

    RASTERIO_AVAILABLE = True
except Exception:
    rasterio = None  # type: ignore
    Transformer = None  # type: ignore
    RASTERIO_AVAILABLE = False


def haversine_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    earth_r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return earth_r * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _dms_to_decimal(dms: Any, ref: str) -> Optional[float]:
    try:
        d = float(dms[0])
        m = float(dms[1])
        s = float(dms[2])
        val = d + m / 60.0 + s / 3600.0
        if ref in ("S", "W"):
            val = -val
        return round(val, 7)
    except Exception:
        return None


def parse_navic_nmea_sentence(sentence: Optional[str]) -> Optional[Dict[str, Any]]:
    """
    Parse genuine NMEA 0183 GGA/RMC sentences including Indian NavIC/IRNSS ($IRGGA, $GIGGA, $GNGGA)
    when explicitly supplied by a receiver or telemetry payload.
    Never invents coordinates if sentence is invalid or has no fix.
    """
    if not sentence:
        return None
    line = sentence.strip()
    if not line.startswith("$"):
        return None
    # Strip optional checksum
    if "*" in line:
        line = line.split("*", 1)[0]
    parts = line.split(",")
    talker_msg = parts[0][1:].upper()
    if len(talker_msg) < 5:
        return None
    talker = talker_msg[:2]
    msg_type = talker_msg[2:]

    constellation = "GNSS"
    if talker in ("IR", "GI"):
        constellation = "NavIC / IRNSS"
    elif talker == "GN":
        constellation = "Multi-GNSS (NavIC + GPS)"
    elif talker == "GP":
        constellation = "GPS"

    def nmea_coord_to_deg(raw: str, hemi: str) -> Optional[float]:
        if not raw or not hemi:
            return None
        match = re.match(r"^(\d+)(\d{2}\.\d+)$", raw)
        if not match:
            return None
        deg = float(match.group(1))
        mins = float(match.group(2))
        val = deg + mins / 60.0
        if hemi in ("S", "W"):
            val = -val
        return round(val, 7)

    if msg_type == "GGA" and len(parts) >= 10:
        fix_quality = parts[6]
        if fix_quality in ("0", ""):
            return None
        lat = nmea_coord_to_deg(parts[2], parts[3])
        lon = nmea_coord_to_deg(parts[4], parts[5])
        if lat is None or lon is None:
            return None
        hdop = float(parts[8]) if parts[8] else None
        sats = int(parts[7]) if parts[7].isdigit() else None
        uncertainty_m = round(hdop * 4.5, 1) if hdop else 8.0
        return {
            "lat": lat,
            "lon": lon,
            "constellation": constellation,
            "satellites": sats,
            "hdop": hdop,
            "uncertainty_m": uncertainty_m,
        }

    if msg_type == "RMC" and len(parts) >= 7:
        if parts[2].upper() != "A":
            return None
        lat = nmea_coord_to_deg(parts[3], parts[4])
        lon = nmea_coord_to_deg(parts[5], parts[6])
        if lat is None or lon is None:
            return None
        return {
            "lat": lat,
            "lon": lon,
            "constellation": constellation,
            "satellites": None,
            "hdop": None,
            "uncertainty_m": 10.0,
        }
    return None


class GeoreferenceEngine:
    """
    Separate georeferencing module supporting:
    1. GeoTIFF affine geotransform + CRS projection via rasterio & pyproj
    2. Drone/camera EXIF GPS & NavIC/IRNSS telemetry metadata when present and valid
    3. Explicit user-supplied approximate anchor (clearly marked 'approximate')
    4. Clean null + 'location unavailable' when metadata is absent
    Designed so ground control points (GCPs) or photogrammetry transforms can be plugged in later.
    """

    def inspect_geotiff(self, file_path: Path) -> Dict[str, Any]:
        if not RASTERIO_AVAILABLE:
            return {"has_geotiff_crs": False, "crs": None, "reason": "rasterio unavailable"}
        try:
            with rasterio.open(file_path) as src:
                if src.crs is None or src.transform is None:
                    return {"has_geotiff_crs": False, "crs": None, "reason": "GeoTIFF lacks CRS"}
                # Reject identity/ungeoreferenced default transforms if CRS is None
                if src.transform.is_identity and not src.crs.is_projected and not src.crs.is_geographic:
                    return {"has_geotiff_crs": False, "crs": None, "reason": "Missing valid transform"}
                return {
                    "has_geotiff_crs": True,
                    "crs": str(src.crs),
                    "width": src.width,
                    "height": src.height,
                }
        except Exception as exc:
            return {"has_geotiff_crs": False, "crs": None, "reason": str(exc)}

    def inspect_exif_gps(self, file_path: Path) -> Optional[Dict[str, Any]]:
        try:
            with Image.open(file_path) as img:
                exif = img.getexif()
                if not exif:
                    return None
                gps_ifd = exif.get_ifd(0x8825)
                if not gps_ifd:
                    return None
                gps_parsed = {ExifTags.GPSTAGS.get(k, k): v for k, v in gps_ifd.items()}
                lat = _dms_to_decimal(gps_parsed.get("GPSLatitude"), str(gps_parsed.get("GPSLatitudeRef", "N")))
                lon = _dms_to_decimal(gps_parsed.get("GPSLongitude"), str(gps_parsed.get("GPSLongitudeRef", "E")))
                if lat is None or lon is None:
                    return None
                if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
                    return None
                make_model = f"{exif.get(271, '')} {exif.get(272, '')}".strip()
                constellation = "NavIC / IRNSS + GNSS" if "navic" in make_model.lower() or "irnss" in make_model.lower() else "EXIF GNSS"
                return {
                    "lat": lat,
                    "lon": lon,
                    "constellation": constellation,
                    "notes": f"Extracted from EXIF GPS IFD ({make_model or 'camera metadata'}). Frame footprint assumed centered near sensor GPS.",
                }
        except Exception:
            return None

    def pixel_to_wgs84_geotiff(
        self, file_path: Path, pixel_x: float, pixel_y: float
    ) -> Tuple[Optional[float], Optional[float], GeolocationInfo]:
        if not RASTERIO_AVAILABLE:
            return None, None, GeolocationInfo(
                status="location unavailable",
                method="rasterio_not_installed",
                notes="GDAL/rasterio not available to read GeoTIFF CRS.",
            )
        try:
            with rasterio.open(file_path) as src:
                if src.crs is None:
                    return None, None, GeolocationInfo(
                        status="location unavailable",
                        method="missing_geotiff_crs",
                        notes="Raster has no embedded coordinate reference system.",
                    )
                x_crs, y_crs = src.xy(pixel_y, pixel_x)
                crs_str = str(src.crs)
                if crs_str.upper() in ("EPSG:4326", "OGC:CRS84"):
                    lon, lat = float(x_crs), float(y_crs)
                else:
                    transformer = Transformer.from_crs(src.crs, "EPSG:4326", always_xy=True)
                    lon, lat = transformer.transform(x_crs, y_crs)
                if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
                    return None, None, GeolocationInfo(
                        status="location unavailable",
                        method="invalid_transformed_coords",
                        crs=crs_str,
                        notes="Transformed coordinates fell outside valid WGS84 bounds.",
                    )
                return round(float(lat), 7), round(float(lon), 7), GeolocationInfo(
                    status="georeferenced",
                    method="geotiff_affine_crs_transform",
                    crs=crs_str,
                    constellation="Ortho/Raster CRS -> WGS84",
                    uncertainty_m=None,
                    notes="Exact pixel-to-coordinate transform via rasterio affine geotransform & pyproj. Accuracy depends on source raster orthorectification.",
                )
        except Exception as exc:
            return None, None, GeolocationInfo(
                status="location unavailable",
                method="geotiff_read_error",
                notes=f"Unable to extract georeferenced coordinates: {type(exc).__name__}",
            )

    def geolocate_detection(
        self,
        file_path: Path,
        media_kind: str,
        bbox_pixel: List[float],
        image_width: Optional[int],
        image_height: Optional[int],
        navic_nmea: Optional[str] = None,
        approximate_lat: Optional[float] = None,
        approximate_lon: Optional[float] = None,
    ) -> Tuple[Optional[float], Optional[float], GeolocationInfo]:
        cx = (bbox_pixel[0] + bbox_pixel[2]) / 2.0
        cy = (bbox_pixel[1] + bbox_pixel[3]) / 2.0

        # 1. GeoTIFF exact CRS transform when available
        if media_kind == "geotiff":
            lat, lon, info = self.pixel_to_wgs84_geotiff(file_path, cx, cy)
            if lat is not None and lon is not None:
                return lat, lon, info

        # 2. Genuine NavIC / IRNSS NMEA fix if provided
        navic_fix = parse_navic_nmea_sentence(navic_nmea)
        if navic_fix is not None:
            return navic_fix["lat"], navic_fix["lon"], GeolocationInfo(
                status="navic_verified",
                method="navic_nmea_telemetry",
                crs="EPSG:4326 (WGS84 / NavIC Datum aligned)",
                constellation=navic_fix["constellation"],
                uncertainty_m=navic_fix.get("uncertainty_m"),
                notes=(
                    "Located using receiver NavIC/GNSS NMEA fix. Pixel offset within frame is not "
                    "orthorectified without camera pitch/roll/DEM photogrammetry."
                ),
            )

        # 3. Embedded EXIF GPS metadata (for images)
        if media_kind in ("image", "geotiff"):
            exif_gps = self.inspect_exif_gps(file_path)
            if exif_gps is not None:
                return exif_gps["lat"], exif_gps["lon"], GeolocationInfo(
                    status="exif_gnss",
                    method="exif_gps_tag",
                    crs="EPSG:4326",
                    constellation=exif_gps["constellation"],
                    uncertainty_m=15.0,
                    notes=exif_gps["notes"],
                )

        # 4. User-supplied rough/approximate coordinate anchor
        if approximate_lat is not None and approximate_lon is not None:
            # Apply tiny deterministic pixel-normalized visual jitter ONLY as documented approximate offset?
            # No — keep the user-supplied anchor and explicitly mark it 'approximate' without fabricating precision.
            return round(approximate_lat, 6), round(approximate_lon, 6), GeolocationInfo(
                status="approximate",
                method="user_supplied_approximate_anchor",
                crs="EPSG:4326",
                constellation="Manual / Uncalibrated",
                uncertainty_m=250.0,
                notes="User-supplied rough area anchor. Not surveyed or orthorectified.",
            )

        # 5. Otherwise strictly return null and 'location unavailable'
        return None, None, GeolocationInfo(
            status="location unavailable",
            method="no_geospatial_metadata",
            crs=None,
            constellation=None,
            uncertainty_m=None,
            notes="No GeoTIFF CRS, EXIF GPS, NavIC NMEA fix, or approximate anchor present.",
        )

    def validate_ground_truth(
        self,
        incident_id: str,
        detections: List[DetectionRecord],
        validations: List[GroundTruthValidationRequest],
    ) -> GroundTruthValidationSummary:
        det_map = {d.id: d for d in detections}
        entries: List[GroundTruthErrorEntry] = []
        errors_m: List[float] = []
        skipped = 0

        for req in validations:
            det = det_map.get(req.detection_id)
            if det is None:
                entries.append(
                    GroundTruthErrorEntry(
                        detection_id=req.detection_id,
                        label=req.label,
                        predicted_lat=None,
                        predicted_lon=None,
                        reference_lat=req.reference_lat,
                        reference_lon=req.reference_lon,
                        error_meters=None,
                        status="detection_not_found",
                    )
                )
                skipped += 1
                continue

            if det.latitude is None or det.longitude is None:
                entries.append(
                    GroundTruthErrorEntry(
                        detection_id=det.id,
                        label=req.label,
                        predicted_lat=None,
                        predicted_lon=None,
                        reference_lat=req.reference_lat,
                        reference_lon=req.reference_lon,
                        error_meters=None,
                        status="location unavailable",
                    )
                )
                skipped += 1
                continue

            err = round(haversine_meters(det.latitude, det.longitude, req.reference_lat, req.reference_lon), 2)
            errors_m.append(err)
            entries.append(
                GroundTruthErrorEntry(
                    detection_id=det.id,
                    label=req.label,
                    predicted_lat=det.latitude,
                    predicted_lon=det.longitude,
                    reference_lat=req.reference_lat,
                    reference_lon=req.reference_lon,
                    error_meters=err,
                    status="measured",
                )
            )

        mean_err = round(sum(errors_m) / len(errors_m), 2) if errors_m else None
        max_err = round(max(errors_m), 2) if errors_m else None
        within_10m = (mean_err <= 10.0) if mean_err is not None else None
        note = (
            f"Measured mean positional error across {len(errors_m)} georeferenced checkpoint(s): {mean_err} m."
            if mean_err is not None
            else "No georeferenced detections matched ground-truth checkpoints; positional accuracy unverified."
        )
        return GroundTruthValidationSummary(
            incident_id=incident_id,
            evaluated_count=len(errors_m),
            skipped_unavailable_count=skipped,
            mean_positional_error_m=mean_err,
            max_positional_error_m=max_err,
            within_10m_target=within_10m,
            measurement_note=note,
            entries=entries,
        )


georeference_engine = GeoreferenceEngine()
