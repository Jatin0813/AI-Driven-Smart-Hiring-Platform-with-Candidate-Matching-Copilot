"""One backend source for scoring and interview policy."""
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


LOCAL_MODEL = "local:qwen2.5-1.5b-instruct-q4_k_m"


def evaluation_mode(mode: str, model: str | None) -> str:
    """The model is pinned per interview, independent of the ATS delivery mode."""
    return "local" if (model or "").startswith("local:") else mode


class StudioSettings(BaseSettings):
    mode: Literal["demo", "live"] = "demo"
    live_staff_ids: list[int] = Field(default_factory=list)
    question_count: int = Field(default=5, ge=1, le=20)
    selection_threshold: float = Field(default=7.0, ge=0, le=10, allow_inf_nan=False)
    openai_api_key: SecretStr = SecretStr("")
    openai_model: str = "gpt-4.1-mini"
    local_ai_port: int = Field(default=0, ge=0, le=65535)
    local_ai_token: SecretStr = SecretStr("")
    model_timeout_seconds: float = Field(default=45, ge=1, le=120)
    evaluation_lease_seconds: int = Field(default=180, ge=130, le=1800)
    rubric_version: str = "job-evidence-v1"
    model_config = SettingsConfigDict(env_file=".env", env_prefix="STUDIO_", extra="ignore")

    @property
    def interview_model(self) -> str:
        if self.mode == "live":
            return self.openai_model
        if self.local_ai_port and self.local_ai_token.get_secret_value():
            return LOCAL_MODEL
        return "demo-evidence-v1"

    @property
    def evaluation_mode(self) -> str:
        return evaluation_mode(self.mode, self.interview_model)


settings = StudioSettings()
