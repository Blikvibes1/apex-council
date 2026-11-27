"""Configuration — stdlib only. Supports model routing, auth, metering, notifications."""

import os
from pathlib import Path
from typing import Optional, Dict, List

_env = Path(".env")
if _env.exists():
    for line in _env.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))

from .utils.security import ensure_session_secret, parse_auth_users, hash_password


class Settings:
    def __init__(self):
        self.openai_api_key: str = os.getenv("OPENAI_API_KEY", "")
        self.openai_base_url: str = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
        self.default_model: str = os.getenv("DEFAULT_MODEL", "gpt-4o")

        self.orchestrator_model: Optional[str] = os.getenv("ORCHESTRATOR_MODEL")
        self.auditor_model: Optional[str] = os.getenv("AUDITOR_MODEL")
        self.forecaster_model: Optional[str] = os.getenv("FORECASTER_MODEL")
        self.ideator_model: Optional[str] = os.getenv("IDEATOR_MODEL")
        self.educator_model: Optional[str] = os.getenv("EDUCATOR_MODEL")
        self.commercial_model: Optional[str] = os.getenv("COMMERCIAL_MODEL")
        self.positioning_model: Optional[str] = os.getenv("POSITIONING_MODEL")

        self.max_debate_rounds: int = int(os.getenv("MAX_DEBATE_ROUNDS", "3"))
        self.consensus_threshold: float = float(os.getenv("CONSENSUS_THRESHOLD", "0.70"))
        self.demo_mode: bool = False

        # Auth
        self.auth_enabled: bool = os.getenv("AUTH_ENABLED", "false").lower() in ("1", "true", "yes")
        # Prefer AUTH_USERS_HASHED=user:pbkdf2_sha256$...  or plaintext AUTH_USERS for migration
        self.auth_users: str = os.getenv("AUTH_USERS_HASHED") or os.getenv("AUTH_USERS", "admin:apexadmin")
        raw_secret = os.getenv("SESSION_SECRET", "apex-council-change-me")
        self.session_secret: str = ensure_session_secret(raw_secret)

        # Rate limit
        self.rate_limit_run: int = int(os.getenv("RATE_LIMIT_RUN", "8"))
        self.rate_limit_window: int = int(os.getenv("RATE_LIMIT_WINDOW", "60"))

        # Notifications
        self.slack_webhook_url: str = os.getenv("SLACK_WEBHOOK_URL", "")
        self.smtp_host: str = os.getenv("SMTP_HOST", "")
        self.smtp_port: int = int(os.getenv("SMTP_PORT", "587"))
        self.smtp_user: str = os.getenv("SMTP_USER", "")
        self.smtp_password: str = os.getenv("SMTP_PASSWORD", "")
        self.smtp_from: str = os.getenv("SMTP_FROM", "")
        self.notify_email_to: str = os.getenv("NOTIFY_EMAIL_TO", "")

        self.metering_enabled: bool = os.getenv("METERING_ENABLED", "true").lower() in ("1", "true", "yes")
        self.default_agents: str = os.getenv(
            "DEFAULT_AGENTS",
            "auditor,forecaster,ideator,educator,commercial,positioning",
        )

        if not self.openai_api_key or self.openai_api_key.strip() in ("", "sk-...", "your-key-here"):
            self.demo_mode = True

    def parse_users(self) -> Dict[str, str]:
        return parse_auth_users(self.auth_users)

    def agent_list(self) -> List[str]:
        return [a.strip() for a in self.default_agents.split(",") if a.strip()]


settings = Settings()
