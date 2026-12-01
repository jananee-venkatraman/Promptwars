from __future__ import annotations

from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    port: int = 8080
    cors_origins: str = "http://localhost:5173,http://localhost:8080"

    # Optional backend-only credentials
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    google_flood_hub_api_key: str = ""
    google_routes_api_key: str = ""

    # Provider toggles
    enable_copernicus_ems: bool = True
    enable_ndma_sachet: bool = True
    enable_nepal_bipad: bool = True
    enable_google_flood_hub: bool = False
    enable_osrm_routing: bool = True
    enable_google_routes: bool = False

    # Regional default focus
    default_region_focus: str = "chennai"

    # Media upload and computer vision constraints
    max_upload_mb: int = 25
    video_frame_interval_sec: float = 2.0
    max_video_frames: int = 12
    yolo_model_name: str = "yolov8n.pt"
    yolo_confidence_threshold: float = 0.30
    enable_yolo_runtime: bool = True

    # Open-source routing & timeouts
    osrm_base_url: str = "https://router.project-osrm.org"
    provider_timeout_seconds: float = 6.0

    # Runtime storage directories (outside Git)
    upload_dir: Path = BASE_DIR / "runtime_uploads"
    output_dir: Path = BASE_DIR / "runtime_outputs"

    @property
    def max_upload_bytes(self) -> int:
        return max(1, self.max_upload_mb) * 1024 * 1024

    @property
    def cors_origin_list(self) -> List[str]:
        origins = [o.strip() for o in self.cors_origins.split(",") if o.strip()]
        return origins or ["http://localhost:5173"]


settings = Settings()
settings.upload_dir.mkdir(parents=True, exist_ok=True)
settings.output_dir.mkdir(parents=True, exist_ok=True)
