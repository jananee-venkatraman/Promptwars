from __future__ import annotations

import xml.etree.ElementTree as ET
from typing import List, Optional

import httpx

from ..config import settings
from ..models import ExternalLayerItem, ProviderStatus
from .base import BaseProviderAdapter, compute_freshness_label, utc_now_iso


class CopernicusEMSAdapter(BaseProviderAdapter):
    provider_id = "copernicus_ems"
    name = "Copernicus Emergency Management Service (EMS)"
    category = "Satellite Rapid Mapping"
    attribution = "European Union, Copernicus Emergency Management Service (EMS)"
    official_url = "https://mapping.emergency.copernicus.eu/"
    requires_credentials = False

    API_URL = "https://mapping.emergency.copernicus.eu/api/v1/activations/"
    RSS_URL = "https://mapping.emergency.copernicus.eu/activations/feed/"

    async def fetch_status(self, region_filter: Optional[str] = None) -> ProviderStatus:
        if not settings.enable_copernicus_ems:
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
                error_detail="Provider toggle ENABLE_COPERNICUS_EMS is false.",
                items_count=0,
                layers=[],
            )

        timeout = httpx.Timeout(settings.provider_timeout_seconds)
        try:
            async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
                resp = await client.get(self.API_URL, headers={"Accept": "application/json"})
                if resp.status_code == 200:
                    payload = resp.json()
                    results = payload.get("results", payload if isinstance(payload, list) else [])
                    layers = self._parse_api_results(results[:12], region_filter)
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

                # Fallback to official public RSS feed if REST pagination endpoint returns non-200
                rss_resp = await client.get(self.RSS_URL)
                if rss_resp.status_code == 200:
                    layers = self._parse_rss(rss_resp.text, region_filter)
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

                return ProviderStatus(
                    id=self.provider_id,
                    name=self.name,
                    category=self.category,
                    enabled=True,
                    status="unavailable",
                    last_updated=utc_now_iso(),
                    freshness="feed returned HTTP error",
                    attribution=self.attribution,
                    official_url=self.official_url,
                    requires_credentials=False,
                    error_detail=f"Copernicus EMS API returned HTTP {resp.status_code}.",
                    items_count=0,
                    layers=[],
                )
        except Exception as exc:
            return ProviderStatus(
                id=self.provider_id,
                name=self.name,
                category=self.category,
                enabled=True,
                status="unavailable",
                last_updated=None,
                freshness="feed unreachable",
                attribution=self.attribution,
                official_url=self.official_url,
                requires_credentials=False,
                error_detail=f"Unable to reach Copernicus EMS API: {type(exc).__name__}",
                items_count=0,
                layers=[],
            )

    def _parse_api_results(self, results: list, region_filter: Optional[str]) -> List[ExternalLayerItem]:
        layers: List[ExternalLayerItem] = []
        for item in results:
            if not isinstance(item, dict):
                continue
            code = str(item.get("code") or item.get("activationId") or "EMSR")
            title = str(item.get("name") or item.get("title") or code)
            country = str(item.get("countries") or item.get("country") or "")
            category = str(item.get("category") or item.get("eventType") or "Rapid Mapping")
            activation_time = item.get("activationTime") or item.get("eventTime") or item.get("created")
            version = str(item.get("version") or "v1")
            closed = item.get("closed")
            status_label = "Closed / Archive" if closed else "Active / Monitoring"
            if region_filter and region_filter != "all":
                # Keep global activations visible if regional match is absent, clearly tagged
                pass
            layers.append(
                ExternalLayerItem(
                    id=f"ems-{code}",
                    provider_id=self.provider_id,
                    title=f"{code}: {title}",
                    region=country or "Global EMS",
                    severity=category,
                    status=status_label,
                    issued_at=str(activation_time) if activation_time else None,
                    version=version,
                    area_description=f"Category: {category}. Existing EMS product metadata (reused when available; not guaranteed fresh for every local incident).",
                    official_url=f"https://mapping.emergency.copernicus.eu/activations/{code}/",
                    attribution=self.attribution,
                    is_demo=False,
                )
            )
        return layers

    def _parse_rss(self, xml_text: str, region_filter: Optional[str]) -> List[ExternalLayerItem]:
        layers: List[ExternalLayerItem] = []
        root = ET.fromstring(xml_text)
        for idx, item in enumerate(root.findall(".//item")[:10]):
            title = (item.findtext("title") or f"Copernicus Activation {idx + 1}").strip()
            link = (item.findtext("link") or self.official_url).strip()
            pub_date = (item.findtext("pubDate") or "").strip() or None
            desc = (item.findtext("description") or "").strip()
            layers.append(
                ExternalLayerItem(
                    id=f"ems-rss-{idx + 1}",
                    provider_id=self.provider_id,
                    title=title,
                    region="Global EMS",
                    severity="Rapid Mapping",
                    status="Published RSS Activation",
                    issued_at=pub_date,
                    version="RSS",
                    area_description=desc[:240],
                    official_url=link,
                    attribution=self.attribution,
                    is_demo=False,
                )
            )
        return layers
