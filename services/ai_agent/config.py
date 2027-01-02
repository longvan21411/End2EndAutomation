import os
from pathlib import Path
from typing import Self

from dotenv import dotenv_values
from pydantic import BaseModel, ConfigDict, Field, HttpUrl, SecretStr, model_validator


class BMFSettings(BaseModel):
    model_config = ConfigDict(frozen=True, str_strip_whitespace=True, allow_inf_nan=False)

    endpoint: HttpUrl
    deployment: str = Field(min_length=1)
    api_key: SecretStr
    api_version: str = ""
    temperature: float = Field(default=0, ge=0, le=2)
    timeout_seconds: float = Field(default=10, gt=0, le=120)
    max_tokens: int | None = Field(default=None, ge=1)
    max_retries: int = Field(default=1, ge=0, le=3)

    @property
    def compatible(self) -> bool:
        return self.endpoint.path.rstrip("/").endswith("/chat/completions")

    @model_validator(mode="after")
    def validate_provider(self) -> Self:
        url = self.endpoint
        if url.username or url.password or url.query or url.fragment:
            raise ValueError("Use an endpoint without credentials, query or fragment")
        if not self.api_key.get_secret_value().strip():
            raise ValueError("Missing API key")
        if not self.compatible and not self.api_version:
            raise ValueError("Azure requires a version")
        return self


def load_config() -> dict:
    # Read only this service's keys without changing other services' environments.
    local = dotenv_values(Path(__file__).resolve().parents[2] / ".env")
    values = {**local, **os.environ}
    options = {}
    for field in BMFSettings.model_fields:
        key = f"BMF_{field.upper()}"
        if key in values:
            options[field] = values[key]
    return {
        "AI_REQUESTS_PER_MINUTE": int(values.get("AI_REQUESTS_PER_MINUTE") or 120),
        "AI_AGENT_TOKEN": values.get("AI_AGENT_TOKEN"),
        "AI_AGENT_USER_TOKENS": values.get("AI_AGENT_USER_TOKENS") or "{}",
        "AI_SCHEDULED_SUBJECTS": values.get("AI_SCHEDULED_SUBJECTS", ""),
        "AI_AGENT_ADMINS": values.get("AI_AGENT_ADMINS", ""),
        "AI_RESEARCH_URL_ROOTS": values.get("AI_RESEARCH_URL_ROOTS", ""),
        "AI_KB_WEBSITE": values.get("AI_KB_WEBSITE", ""),
        "AI_KB_SLASH_ROOTS": values.get("AI_KB_SLASH_ROOTS", ""),
        "AI_KB_POLICY": values.get("AI_KB_POLICY", ""),
        "AI_KB_POLICY_ADMINS": values.get("AI_KB_POLICY_ADMINS", ""),
        "AI_KB_INDEX_URLS": values.get("AI_KB_INDEX_URLS", ""),
        "AI_KB_SYNC_INTERVALS": values.get("AI_KB_SYNC_INTERVALS", "60"),
        **{
            key: values.get(key, "")
            for key in (
                "AI_CONFLUENCE_SITE",
                "AI_CONFLUENCE_CLOUD_ID",
                "AI_CONFLUENCE_SPACES",
                "AI_CONFLUENCE_TOKENS",
                "AI_SHAREPOINT_LIBRARY",
                "AI_SHAREPOINT_TOKENS",
            )
        },
        "AI_EXPLORER_ADMINS": values.get("AI_EXPLORER_ADMINS", ""),
        "AI_BROWSER_TARGETS": values.get("AI_BROWSER_TARGETS") or "[]",
        "AI_UI_INSPECTION_GRANTS": values.get("AI_UI_INSPECTION_GRANTS") or "[]",
        "AI_UI_MEDIA_GRANTS": values.get("AI_UI_MEDIA_GRANTS") or "[]",
        "AI_UI_MEDIA_KEY": values.get("AI_UI_MEDIA_KEY") or "",
        "AI_UI_MODEL_RATES": values.get("AI_UI_MODEL_RATES") or "{}",
        "AI_TEST_TARGETS": values.get("AI_TEST_TARGETS") or "[]",
        "AI_USER_AGENTS": values.get("AI_USER_AGENTS", ""),
        "AI_CFW_EVALUATIONS": values.get("AI_CFW_EVALUATIONS", "{}"),
        "AI_REQUIREMENT_EVIDENCE": values.get("AI_REQUIREMENT_EVIDENCE", "[]"),
        "AI_REQUIREMENT_OBSERVATIONS": values.get("AI_REQUIREMENT_OBSERVATIONS", "[]"),
        "AI_AGENT_TOOL_PERMISSIONS": values.get("AI_AGENT_TOOL_PERMISSIONS", ""),
        "AI_CATALOG_ORIGIN": values.get("AI_CATALOG_ORIGIN") or "http://127.0.0.1:5177",
        "AI_AGENT_APPROVERS": values.get("AI_AGENT_APPROVERS", ""),
        "BMF_OPTIONS": options,
        "AI_RAG": {
            "host": values.get("CHROMA_HOST", "127.0.0.1"),
            "port": values.get("CHROMA_PORT", "8000"),
            "directory": values.get("AI_ORIGINALS_DIR", ".ai-originals"),
            "size": values.get("AI_CHUNK_SIZE", "360"),
            "overlap": values.get("AI_CHUNK_OVERLAP", "60"),
            "max_distance": values.get("AI_MAX_DISTANCE", "1.30"),
            "readers": [v.strip() for v in values.get("AI_REPOSITORY_READERS", "").split(",")],
        },
        "AI_DATABASE": {
            "host": values.get("POSTGRES_HOST", "127.0.0.1"),
            "port": values.get("POSTGRES_PORT", "5432"),
            "dbname": values.get("POSTGRES_DB", "ai_agent"),
            "user": values.get("POSTGRES_USER", "ai_agent"),
            "password": values.get("POSTGRES_PASSWORD"),
        },
    }
