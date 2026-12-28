"""Environment-backed application settings."""

from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field, SecretStr


class Settings(BaseSettings):
    """Runtime settings loaded from environment variables or .env."""

    database_url: str = "postgresql+psycopg://copilot:copilot@localhost:5432/hiringdb"
    upload_dir: str = "./uploads"
    max_upload_mb: int = 10
    moderator_invite_code: str = ""
    session_hours: int = 12
    app_env: str = "development"
    show_demo_email_codes: bool = False
    require_email_verification: bool = False
    email_mode: str = "console"
    frontend_base_url: str = "http://localhost:8501"
    cors_origins: str = "http://localhost:8501,http://127.0.0.1:8501"
    http_rate_limit_per_minute: int = Field(120, ge=1)
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: SecretStr = SecretStr("")
    smtp_from_email: str = "noreply@example.test"
    smtp_use_tls: bool = True
    ats_webhook_url: str = ""
    ats_webhook_token: SecretStr = SecretStr("")
    transcription_url: str = ""
    transcription_api_key: SecretStr = SecretStr("")
    llm_base_url: str = ""
    llm_api_key: SecretStr = SecretStr("")
    match_embedding_model: str = ""
    llm_model: str = ""
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
