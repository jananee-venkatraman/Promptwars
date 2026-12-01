from __future__ import annotations

import xml.etree.ElementTree as ET
from typing import List, Optional

import httpx

from ..config import settings
from ..models import ExternalLayerItem, ProviderStatus
from .base import BaseProviderAdapter, compute_freshness_label, utc_now_iso


class NDMASachetAdapter(BaseProviderAdapter):
    provider_id = "ndma_sachet"
    name = "NDMA SACHET (India CAP Alerts)"
    category = "Official Early Warning (India)"
    attribution = "National Disaster Management Authority (NDMA) SACHET / IMD / CWC / INCOIS"
    official_url = "https://sachet.ndma.gov.in/"
    requires_credentials = False

    RSS_URL = "https://sachet.ndma.gov.in/cap_public_website/rss/rss_india.xml"

    async def fetch_status(self, region_filter: Optional[str] = None) -> ProviderStatus:
        if not settings.enable_ndma_sachet:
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
                error_detail="Provider toggle ENABLE_NDMA_SACHET is false.",
                items_count=0,
                layers=[],
            )

        timeout = httpx.Timeout(settings.provider_timeout_seconds)
        try:
            async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
                resp = await client.get(self.RSS_URL)
                if resp.status_code != 200:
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
                        error_detail=f"NDMA SACHET RSS returned HTTP {resp.status_code}.",
                        items_count=0,
                        layers=[],
                    )

                layers = self._parse_rss(resp.text, region_filter)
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
                freshness="feed unreachable",
                attribution=self.attribution,
                official_url=self.official_url,
                requires_credentials=False,
                error_detail=f"Unable to reach NDMA SACHET RSS feed: {type(exc).__name__}",
                items_count=0,
                layers=[],
            )

    def _parse_rss(self, xml_text: str, region_filter: Optional[str]) -> List[ExternalLayerItem]:
        root = ET.fromstring(xml_text)
        items = root.findall(".//item")
        keywords = []
        if region_filter == "chennai":
            keywords = ["chennai", "tamil nadu", "chengalpattu", "thiruvallur", "kancheepuram", "bay of bengal"]
        elif region_filter == "kerala":
            keywords = ["kerala", "wayanad", "idukki", "ernakulam", "thrissur", "kozhikode", "malappuram"]

        matched: List[ExternalLayerItem] = []
        fallback_items: List[ExternalLayerItem] = []

        for idx, item in enumerate(items[:40]):
            title = (item.findtext("title") or f"SACHET Alert {idx + 1}").strip()
            link = (item.findtext("link") or self.official_url).strip()
            pub_date = (item.findtext("pubDate") or "").strip() or None
            desc = (item.findtext("description") or "").strip()
            author = (item.findtext("author") or "NDMA SACHET").strip()
            combined = f"{title} {desc}".lower()

            severity = "Advisory"
            for sev in ("extreme", "severe", "red", "orange", "yellow", "moderate"):
                if sev in combined:
                    severity = sev.capitalize()
                    break

            layer = ExternalLayerItem(
                id=f"sachet-{idx + 1}",
                provider_id=self.provider_id,
                title=title,
                region="India (SACHET CAP)",
                severity=severity,
                status="Official Alert",
                issued_at=pub_date,
                version="CAP-RSS",
                area_description=desc[:260] if desc else "Official CAP alert published via NDMA SACHET.",
                official_url=link,
                attribution=f"{author} via NDMA SACHET",
                is_demo=False,
            )

            if keywords and any(k in combined for k in keywords):
                matched.append(layer)
            else:
                fallback_items.append(layer)

        return (matched if matched else fallback_items)[:10]
