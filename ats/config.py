"""Server-only ATS settings; all environment variables use the ATS_ prefix."""

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class ATSSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ATS_", env_file=".env", extra="ignore")

    connect_timeout: float = Field(default=5, ge=1, le=30)
    read_timeout: float = Field(default=20, ge=1, le=60)
    read_retries: int = Field(default=2, ge=0, le=3)
    max_pages: int = Field(default=1000, ge=1, le=10000)
    greenhouse_base_url: str = "https://harvest.greenhouse.io/v3"
    greenhouse_client_id: str = ""
    greenhouse_client_secret: SecretStr = SecretStr("")
    greenhouse_access_token: SecretStr = SecretStr("")
    greenhouse_subject_user_id: str = ""
    # Job ID -> job interview stage ID. Never move to a different job.
    greenhouse_selected_stage_by_job: dict[str, int] = Field(default_factory=dict)
    greenhouse_rejection_reason_id: int | None = None
    lever_base_url: str = "https://api.lever.co/v1"
    lever_api_key: SecretStr = SecretStr("")
    lever_access_token: SecretStr = SecretStr("")
    lever_selected_stage_id: str = ""
    lever_rejected_archive_reason_id: str = ""
    zoho_base_url: str = "https://recruit.zoho.com/recruit/v2"
    zoho_accounts_url: str = "https://accounts.zoho.com"
    zoho_access_token: SecretStr = SecretStr("")
    zoho_client_id: str = ""
    zoho_client_secret: SecretStr = SecretStr("")
    zoho_refresh_token: SecretStr = SecretStr("")
    # Tenant API field names from settings/fields?module=Applications.
    zoho_application_candidate_field: str = ""
    zoho_application_job_field: str = ""
    zoho_application_status_field: str = ""
    zoho_selected_status: str = ""
    zoho_rejected_status: str = ""
    # Administrator-confirmed statuses allowed by this tenant's hiring pipeline.
    zoho_allowed_statuses: list[str] = Field(default_factory=list)
    workday_tenant: str = ""
    workday_service_version: str = ""
    workday_contract_reference: str = ""


def secret(value: SecretStr) -> str:
    return value.get_secret_value()
