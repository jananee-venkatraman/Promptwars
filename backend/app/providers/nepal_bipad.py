from __future__ import annotations

from typing import List, Optional

import httpx

from ..config import settings
from ..models import ExternalLayerItem, ProviderStatus
from .base import BaseProviderAdapter, compute_freshness_label, utc_now_iso


class NepalBipadAdapter(BaseProviderAdapter):
    provider_id = "nepal_bipad"
    name = "Nepal BIPAD / Satark Portal"
    category = "National Disaster Portal (Nepal)"
    attribution = "NDRRMA Nepal — BIPAD Portal (bipadportal.gov.np)"
    official_url = "https://bipadportal.gov.np/"
    requires_credentials = False

    INCIDENTS_API = "https://bipadportal.gov.np/api/v1/incident/?limit=8&ordering=-incidentOn"

    async def fetch_status(self, region_filter: Optional[str] = None) -> ProviderStatus:
        if not settings.enable_nepal_bipad:
            return ProviderStatus(
                id=self.provider_id,
                name=self.name,
                category=self.category,
                enabled=False,
                status="unconfigured",
                last_updated=None,
                freshness="disabled by configuration",
                attribution=self.attribution,
                official_url=self.official_url,
                requires_credentials=False,
                error_detail="Provider toggle ENABLE_NEPAL_BIPAD is false.",
                items_count=0,
                layers=[],
            )

        timeout = httpx.Timeout(settings.provider_timeout_seconds)
        try:
            async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
                resp = await client.get(self.INCIDENTS_API, headers={"Accept": "application/json"})
                if resp.status_code != 200:
                    return ProviderStatus(
                        id=self.provider_id,
                        name=self.name,
                        category=self.category,
                        enabled=True,
                        status="unavailable",
                        last_updated=utc_now_iso(),
                        freshness="API returned HTTP error",
                        attribution=self.attribution,
                        official_url=self.official_url,
                        requires_credentials=False,
                        error_detail=f"BIPAD API returned HTTP {resp.status_code}. No scraping attempted.",
                        items_count=0,
                        layers=[],
                    )

                data = resp.json()
                results = data.get("results", data if isinstance(data, list) else [])
                layers: List[ExternalLayerItem] = []
                for idx, item in enumerate(results[:8]):
                    if not isinstance(item, dict):
                        continue
                    inc_id = item.get("id", idx + 1)
                    title = str(item.get("title") or item.get("streetAddress") or f"BIPAD Incident {inc_id}")
                    hazard = ""
                    if isinstance(item.get("hazard"), dict):
                        hazard = str(item["hazard"].get("title") or "")
                    incident_on = item.get("incidentOn") or item.get("createdOn")
                    severity = str(item.get("severity") or hazard or "Reported")
                    point = item.get("point")
                    geom = point if isinstance(point, dict) and point.get("type") == "Point" else None
                    layers.append(
                        ExternalLayerItem(
                            id=f"bipad-{inc_id}",
                            provider_id=self.provider_id,
                            title=title,
                            region="Nepal",
                            severity=severity,
                            status="BIPAD Public Record",
                            issued_at=str(incident_on) if incident_on else None,
                            version="v1",
                            area_description=f"Hazard: {hazard or 'Unspecified'}. Verified status: {item.get('verified', 'unknown')}.",
                            official_url=f"https://bipadportal.gov.np/incidents/{inc_id}",
                            attribution=self.attribution,
                            geometry=geom,
                            is_demo=False,
                        )
                    )

                newest = layers[0].issued_at if layers else utc_now_iso()
                return ProviderStatus(
                    id=self.provider_id,
                    name=self.name,
                    category=self.category,
                    enabled=True,
                    status="live",
                    last_updated=newest,
                    freshness=compute_freshness_label(newest),
                    attribution=self.attribution,
                    official_url=self.official_url,
                    requires_credentials=False,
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
                official_url=self.official_url,
                requires_credentials=False,
                error_detail=f"Unable to reach BIPAD public API: {type(exc).__name__}. Visit official portal directly.",
                items_count=0,
                layers=[],
            )
