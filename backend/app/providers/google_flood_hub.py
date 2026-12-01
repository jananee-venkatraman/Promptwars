from __future__ import annotations

from typing import Optional

import httpx

from ..config import settings
from ..models import ExternalLayerItem, ProviderStatus
from .base import BaseProviderAdapter, utc_now_iso


class GoogleFloodHubAdapter(BaseProviderAdapter):
    provider_id = "google_flood_hub"
    name = "Google Flood Hub"
    category = "Riverine Flood Forecasting (Optional)"
    attribution = "Google Flood Forecasting / Flood Hub"
    official_url = "https://sites.research.google/floods/"
    requires_credentials = True

    # Regional reference links (never invented forecast data)
    REGIONAL_REFERENCES = {
        "chennai": "https://sites.research.google/floods/l/13.0827,80.2707,10",
        "kerala": "https://sites.research.google/floods/l/10.8505,76.2711,8",
        "nepal": "https://sites.research.google/floods/l/27.7172,85.3240,8",
    }

    async def fetch_status(self, region_filter: Optional[str] = None) -> ProviderStatus:
        ref_url = self.REGIONAL_REFERENCES.get(region_filter or "chennai", self.official_url)
        if not settings.enable_google_flood_hub or not settings.google_flood_hub_api_key:
            return ProviderStatus(
                id=self.provider_id,
                name=self.name,
                category=self.category,
                enabled=settings.enable_google_flood_hub,
                status="unconfigured",
                last_updated=None,
                freshness="API credentials not configured",
                attribution=self.attribution,
                official_url=ref_url,
                requires_credentials=True,
                error_detail=(
                    "Optional provider: GOOGLE_FLOOD_HUB_API_KEY is not configured. "
                    "Showing official Flood Hub reference link only; no forecast data fabricated."
                ),
                items_count=1,
                layers=[
                    ExternalLayerItem(
                        id="floodhub-ref-1",
                        provider_id=self.provider_id,
                        title="Google Flood Hub Official Regional Portal (Manual Reference)",
                        region=(region_filter or "chennai").upper(),
                        severity="Reference Link Only",
                        status="Unconfigured API",
                        issued_at=None,
                        version=None,
                        area_description=(
                            "Live Flood Hub API access requires approved credentials. "
                            "Open the official Flood Hub link to inspect published river gauge forecasts."
                        ),
                        official_url=ref_url,
                        attribution=self.attribution,
                        is_demo=False,
                    )
                ],
            )

        timeout = httpx.Timeout(settings.provider_timeout_seconds)
        try:
            url = "https://floodforecasting.googleapis.com/v1/gauges:searchLatestFloodStatus"
            headers = {"X-Goog-Api-Key": settings.google_flood_hub_api_key}
            # Query Chennai / South Asia bounding box when key is provided
            body = {
                "regionCode": "IN" if region_filter in ("chennai", "kerala", None) else "NP",
                "pageSize": 5,
            }
            async with httpx.AsyncClient(timeout=timeout) as client:
                resp = await client.post(url, headers=headers, json=body)
                if resp.status_code != 200:
                    return ProviderStatus(
                        id=self.provider_id,
                        name=self.name,
                        category=self.category,
                        enabled=True,
                        status="unavailable",
                        last_updated=utc_now_iso(),
                        freshness="API error",
                        attribution=self.attribution,
                        official_url=ref_url,
                        requires_credentials=True,
                        error_detail=f"Flood Hub API returned HTTP {resp.status_code}.",
                        items_count=0,
                        layers=[],
                    )
                data = resp.json()
                statuses = data.get("floodStatuses", [])
                layers = [
                    ExternalLayerItem(
                        id=f"floodhub-{idx}",
                        provider_id=self.provider_id,
                        title=f"Gauge {st.get('gaugeId', idx)} ({st.get('severity', 'UNKNOWN')})",
                        region=(region_filter or "IN").upper(),
                        severity=str(st.get("severity", "UNKNOWN")),
                        status="Live API",
                        issued_at=st.get("issuedTime"),
                        version="v1",
                        area_description=f"Forecast trend: {st.get('forecastTrend', 'unspecified')}",
                        official_url=ref_url,
                        attribution=self.attribution,
                        is_demo=False,
                    )
                    for idx, st in enumerate(statuses[:5])
                ]
                return ProviderStatus(
                    id=self.provider_id,
                    name=self.name,
                    category=self.category,
                    enabled=True,
                    status="live",
                    last_updated=utc_now_iso(),
                    freshness="just fetched",
                    attribution=self.attribution,
                    official_url=ref_url,
                    requires_credentials=True,
                    error_detail=None,
                    items_count=len(layers),
                    layers=layers,
                )
        except Exception as exc:
            return ProviderStatus(
                id=self.provider_id,
                name=self.name,
                category=self.category,
                enabled=True,
                status="unavailable",
                last_updated=None,
                freshness="API unreachable",
                attribution=self.attribution,
                official_url=ref_url,
                requires_credentials=True,
                error_detail=f"Flood Hub request failed: {type(exc).__name__}",
                items_count=0,
                layers=[],
            )
