from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlparse
from email.utils import parseaddr
import re

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[2] / ".env", extra="ignore", hide_input_in_errors=True
    )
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
    email_delivery_mode: Literal["disabled", "resend_test", "resend"] = "disabled"
    playground_enabled: bool = False
    playground_max_output_tokens: int = Field(default=512, ge=1, le=2048)
    playground_timeout_seconds: int = Field(default=45, ge=1, le=60)
    model_credential_bindings: dict[str, dict[str, SecretStr]] = Field(default_factory=dict, repr=False)
    resend_api_key: str = Field(default="", repr=False)
    email_from: str = "AgentOps <onboarding@resend.dev>"
    resend_test_recipient: str = ""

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
        self.resend_test_recipient = self.resend_test_recipient.strip().lower()
        if self.email_delivery_mode != "disabled":
            sender = parseaddr(self.email_from)[1]
            if (
                not self.resend_api_key.strip()
                or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", sender)
                or any(c in self.email_from for c in "\r\n")
            ):
                raise ValueError("Resend requires RESEND_API_KEY and a valid EMAIL_FROM")
            if self.email_delivery_mode == "resend_test":
                if self.app_env == "production" or sender != "onboarding@resend.dev":
                    raise ValueError(
                        "Resend test mode requires the test sender and a non-production environment"
                    )
                if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", self.resend_test_recipient):
                    raise ValueError("RESEND_TEST_RECIPIENT must be your Resend account email")
            elif sender.lower().endswith("@resend.dev"):
                raise ValueError("Normal Resend sending requires your verified domain")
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
