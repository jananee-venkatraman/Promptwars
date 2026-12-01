from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime, timezone
from typing import Optional

from ..models import ProviderStatus


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def compute_freshness_label(iso_timestamp: Optional[str]) -> str:
    if not iso_timestamp:
        return "timestamp unavailable"
    try:
        cleaned = iso_timestamp.replace("Z", "+00:00")
        dt = datetime.fromisoformat(cleaned)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        age_hours = (datetime.now(timezone.utc) - dt).total_seconds() / 3600.0
        if age_hours < 0:
            return "just published"
        if age_hours < 1:
            return f"{max(1, int(age_hours * 60))}m ago (fresh)"
        if age_hours < 24:
            return f"{age_hours:.1f}h ago"
        return f"{age_hours / 24.0:.1f}d ago (stale check)"
    except Exception:
        return "unparsed timestamp"


class BaseProviderAdapter(ABC):
    provider_id: str
    name: str
    category: str
    attribution: str
    official_url: str
    requires_credentials: bool = False

    @abstractmethod
    async def fetch_status(self, region_filter: Optional[str] = None) -> ProviderStatus:
        """Query the external provider or return an explicit unavailable/unconfigured status."""
