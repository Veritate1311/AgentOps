from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlparse

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=Path(__file__).resolve().parents[2] / ".env", extra="ignore")
    app_env: Literal["development", "test", "production"] = "development"
    app_base_url: str = "http://localhost:3000"
    database_url: str
    session_secret: str
    microsoft_tenant_id: str = ""
    microsoft_client_id: str = ""
    microsoft_client_secret: str = ""
    google_client_id: str = ""
    google_client_secret: str = ""
    google_workspace_domains: str = ""
    dev_allowed_emails: str = ""

    @model_validator(mode="after")
    def validate_security(self):
        origin = urlparse(self.app_base_url)
        if self.app_env != "test" and not self.database_url.startswith("postgresql+psycopg://"):
            raise ValueError("Application environments require PostgreSQL; SQLite is test-only")
        if len(self.session_secret) < 32 or self.session_secret.startswith("replace-"):
            raise ValueError("SESSION_SECRET must be a random secret of at least 32 characters")
        if (
            origin.scheme not in {"http", "https"}
            or not origin.netloc
            or origin.path not in {"", "/"}
            or origin.query
            or origin.fragment
            or origin.username
        ):
            raise ValueError("APP_BASE_URL must be an origin")
        self.app_base_url = self.app_base_url.rstrip("/")
        if self.app_env == "production" and origin.scheme != "https":
            raise ValueError("Production requires HTTPS")
        if self.app_env == "production" and self.dev_allowed_emails:
            raise ValueError("Development allowlist must be unset in production")
        if (
            self.app_env == "production"
            and self.google_client_id
            and not self.google_workspace_domains.strip()
        ):
            raise ValueError("Production Google sign-in requires GOOGLE_WORKSPACE_DOMAINS")
        if self.microsoft_client_id:
            from uuid import UUID

            # Never accept common/organizations or arbitrary authorities.
            self.microsoft_tenant_id = str(UUID(self.microsoft_tenant_id))
        return self

    @property
    def secure(self):
        return self.app_base_url.startswith("https://")

    @property
    def cookie_name(self):
        return "__Host-agentops_session" if self.secure else "agentops_session"

    @property
    def transaction_cookie(self):
        return "__Host-agentops_login" if self.secure else "agentops_login"


@lru_cache
def settings():
    return Settings()
