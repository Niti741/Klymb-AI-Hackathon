from functools import lru_cache
import secrets
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "FestRescue AI"
    environment: str = "development"
    debug: bool = False

    # Security - never hardcode production secrets
    secret_key: str = ""
    access_token_expire_minutes: int = 480
    algorithm: str = "HS256"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    rate_limit_per_minute: int = 180

    # Database
    database_url: str = "sqlite:///./festrescue.db"

    # NVIDIA NIM AI (Backend only)
    nvidia_api_key: str = ""
    nvidia_base_url: str = "https://integrate.api.nvidia.com/v1"
    nvidia_model: str = "nvidia/nemotron-3.5-lightning-30b-a3b"
    nvidia_timeout_seconds: float = 25.0

    # Optimization
    solver_max_time_seconds: float = 15.0

    # Optional dev demo user overrides (hashed at seed time)
    demo_admin_email: str = "admin@festrescue.ai"
    demo_admin_password: str = "Admin@Fest2026!"
    demo_organizer_email: str = "organizer@festrescue.ai"
    demo_organizer_password: str = "Organize@Fest2026!"

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def effective_secret_key(self) -> str:
        if self.secret_key and len(self.secret_key) >= 16:
            return self.secret_key
        if self.environment.lower() == "production":
            raise RuntimeError("SECRET_KEY environment variable must be set in production (min 16 chars).")
        return _DEV_EPHEMERAL_SECRET

    @property
    def ai_configured(self) -> bool:
        return bool(self.nvidia_api_key and self.nvidia_api_key.strip())


_DEV_EPHEMERAL_SECRET = secrets.token_urlsafe(32)


@lru_cache()
def get_settings() -> Settings:
    return Settings()

