from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field


class InferenceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    prompt: str = Field(min_length=1, max_length=8000)


class Usage(BaseModel):
    model_config = ConfigDict(strict=True)
    input_tokens: int = Field(ge=0)
    output_tokens: int = Field(ge=0)
    total_tokens: int = Field(ge=0)


class InferenceResponse(BaseModel):
    model_config = ConfigDict(strict=True)
    answer: str = Field(min_length=1)
    model: str
    usage: Usage | None
    tools_used: list[dict] | None = Field(default=None, exclude_if=lambda value: value is None)


class SessionRequest(BaseModel):
    agent_id: str = Field(default="general", pattern=r"^[a-z][a-z0-9_-]{0,47}$")
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    title: str = Field(default="New chat", min_length=1, max_length=120, pattern=r"^[^\x00]+$")


class RenameArguments(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=120, pattern=r"^[^\x00-\x1f]+$")


class ProposedAction(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["rename_session"]
    arguments: RenameArguments


class DecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    action_id: UUID = Field(strict=False)
    comment: str | None = Field(default=None, max_length=500, pattern=r"^[^\x00]*$")


class ChatRequest(BaseModel):
    scheduled_for: AwareDatetime | None = Field(default=None, strict=False)
    action: ProposedAction | None = None
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    session_id: UUID = Field(strict=False)
    message: str = Field(min_length=1, max_length=8000, pattern=r"^[^\x00]+$")
    use_documents: bool | None = None
    source: Literal["auto", "knowledge", "repository", "chat_memory", "lessons_learned"] = "auto"
    top_k: int = Field(default=4, ge=1, le=20)


class SearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    query: str = Field(min_length=1, max_length=8000, pattern=r"^[^\x00]+$")
    top_k: int = Field(default=4, ge=1, le=20)


class MemorySettings(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    enabled: bool


class MemoryEntry(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    message_id: UUID = Field(strict=False)
    kind: Literal["chat_memory", "lessons_learned"]
    approved: bool
