from __future__ import annotations

import math
from typing import Optional

import httpx

from ..config import settings
from ..models import ProviderStatus, RoadRouteInfo
from .base import BaseProviderAdapter, utc_now_iso


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return r * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


class RoadRoutingAdapter(BaseProviderAdapter):
    provider_id = "road_routing"
    name = "Modular Road Network Routing (OSRM / Google Routes)"
    category = "Road Connectivity"
    attribution = "OpenStreetMap contributors via OSRM (or Google Routes API when configured)"
    official_url = "https://project-osrm.org/"
    requires_credentials = False

    async def fetch_status(self, region_filter: Optional[str] = None) -> ProviderStatus:
        active_provider = (
            "Google Routes API"
            if (settings.enable_google_routes and settings.google_routes_api_key)
            else "OSRM (OpenStreetMap)"
        )
        enabled = settings.enable_osrm_routing or (
            settings.enable_google_routes and bool(settings.google_routes_api_key)
        )
        if not enabled:
            return ProviderStatus(
                id=self.provider_id,
                name=self.name,
                category=self.category,
                enabled=False,
                status="unconfigured",
                last_updated=None,
                freshness="routing disabled",
                attribution=self.attribution,
                official_url=self.official_url,
                requires_credentials=False,
                error_detail="Both OSRM and Google Routes are disabled.",
                items_count=0,
                layers=[],
            )

        # Quick lightweight probe using Chennai Rajiv Gandhi Hospital -> Guindy coordinates
        route = await self.compute_route(
            from_lat=13.0818,
            from_lon=80.2755,
            to_lat=13.0067,
            to_lon=80.2206,
            from_label="Probe Origin (Chennai Central)",
            to_label="Probe Hub (Guindy)",
        )
        status = "live" if route.status == "ok" else "unavailable"
        return ProviderStatus(
            id=self.provider_id,
            name=f"Road Connectivity ({active_provider})",
            category=self.category,
            enabled=True,
            status=status,
            last_updated=route.fetched_at,
            freshness="probed just now" if status == "live" else "routing endpoint unreachable",
            attribution=self.attribution,
            official_url=self.official_url,
            requires_credentials=active_provider == "Google Routes API",
            error_detail=None if status == "live" else "Routing API unreachable; baseline straight-line distance fallback used.",
            items_count=1 if status == "live" else 0,
            layers=[],
        )

    async def compute_route(
        self,
        from_lat: float,
        from_lon: float,
        to_lat: float,
        to_lon: float,
        from_label: str,
        to_label: str,
    ) -> RoadRouteInfo:
        now = utc_now_iso()
        if settings.enable_google_routes and settings.google_routes_api_key:
            google_route = await self._compute_google_route(
                from_lat, from_lon, to_lat, to_lon, from_label, to_label, now
            )
            if google_route is not None:
                return google_route

        if settings.enable_osrm_routing:
            osrm_route = await self._compute_osrm_route(
                from_lat, from_lon, to_lat, to_lon, from_label, to_label, now
            )
            if osrm_route is not None:
                return osrm_route

        straight_km = round(haversine_km(from_lat, from_lon, to_lat, to_lon), 2)
        return RoadRouteInfo(
            from_label=from_label,
            to_facility=to_label,
            provider_name="Offline Geodesic Baseline (Routing API Unavailable)",
            distance_km=straight_km,
            estimated_minutes=None,
            geometry_geojson={
                "type": "LineString",
                "coordinates": [[from_lon, from_lat], [to_lon, to_lat]],
            },
            fetched_at=now,
            status="unavailable",
        )

    async def _compute_osrm_route(
        self,
        from_lat: float,
        from_lon: float,
        to_lat: float,
        to_lon: float,
        from_label: str,
        to_label: str,
        now: str,
    ) -> Optional[RoadRouteInfo]:
        url = (
            f"{settings.osrm_base_url.rstrip('/')}/route/v1/driving/"
            f"{from_lon},{from_lat};{to_lon},{to_lat}?overview=full&geometries=geojson"
        )
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(settings.provider_timeout_seconds)) as client:
                resp = await client.get(url)
                if resp.status_code != 200:
                    return None
                data = resp.json()
                routes = data.get("routes") or []
                if not routes:
                    return None
                best = routes[0]
                return RoadRouteInfo(
                    from_label=from_label,
                    to_facility=to_label,
                    provider_name="OSRM (OpenStreetMap Network)",
                    distance_km=round(best.get("distance", 0.0) / 1000.0, 2),
                    estimated_minutes=round(best.get("duration", 0.0) / 60.0, 1),
                    geometry_geojson=best.get("geometry"),
                    fetched_at=now,
                    status="ok",
                )
        except Exception:
            return None

    async def _compute_google_route(
        self,
        from_lat: float,
        from_lon: float,
        to_lat: float,
        to_lon: float,
        from_label: str,
        to_label: str,
        now: str,
    ) -> Optional[RoadRouteInfo]:
        url = "https://routes.googleapis.com/directions/v2:computeRoutes"
        headers = {
            "X-Goog-Api-Key": settings.google_routes_api_key,
            "X-Goog-FieldMask": "routes.duration,routes.distanceMeters,routes.polyline.geoJsonLinestring",
        }
        body = {
            "origin": {"location": {"latLng": {"latitude": from_lat, "longitude": from_lon}}},
            "destination": {"location": {"latLng": {"latitude": to_lat, "longitude": to_lon}}},
            "travelMode": "DRIVE",
        }
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(settings.provider_timeout_seconds)) as client:
                resp = await client.post(url, headers=headers, json=body)
                if resp.status_code != 200:
                    return None
                data = resp.json()
                routes = data.get("routes") or []
                if not routes:
                    return None
                best = routes[0]
                dur_str = str(best.get("duration", "0s")).rstrip("s")
                dur_sec = float(dur_str) if dur_str else 0.0
                return RoadRouteInfo(
                    from_label=from_label,
                    to_facility=to_label,
                    provider_name="Google Routes API",
                    distance_km=round(best.get("distanceMeters", 0.0) / 1000.0, 2),
                    estimated_minutes=round(dur_sec / 60.0, 1),
                    geometry_geojson=best.get("polyline", {}).get("geoJsonLinestring"),
                    fetched_at=now,
                    status="ok",
                )
        except Exception:
            return None
