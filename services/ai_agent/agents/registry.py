"""Server-owned capabilities and selectable, declarative assistant profiles."""

import json
from hashlib import sha256
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, PrivateAttr, TypeAdapter, model_validator

from .domains import SPECIALISTS
from .skills import SKILLS, SYSTEM, catalog_skills, manifest, skill_schemas, unavailable_skills

GENERAL_ONLY = {"chat_memory", "lessons_learned"}
CORE = {"planner": ["route"], "reviewer": ["verify"], "response": ["compose"]}


class Assistant(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    id: str = Field(pattern=r"^[a-z][a-z0-9_-]{0,47}$")
    name: str = Field(min_length=1, max_length=80)
    instructions: str = Field(min_length=1, max_length=4000)
    subjects: list[str] | None = None
    documents: list[UUID] = Field(default_factory=list)
    skills: dict[str, list[str]]
    max_attempts: int = Field(default=3, ge=1, le=3, strict=True)
    model_timeout_seconds: float = Field(
        default=120.0, gt=0, le=120, allow_inf_nan=False, strict=True
    )

    @model_validator(mode="after")
    def validate_roles(self):
        if self.id in SYSTEM:
            raise ValueError("System agent ID is reserved")
        for role, names in self.skills.items():
            if (
                not names
                or len(set(names)) != len(names)
                or any((role, n) not in SKILLS for n in names)
            ):
                raise ValueError("Unknown role or skill")
        if any(self.skills.get(role) != names for role, names in CORE.items()):
            raise ValueError("Planning, review and response are required")
        if self.id != "general" and self.sources & GENERAL_ONLY:
            raise ValueError("Shared memory is reserved for General Assistant")
        if not self.sources and not self.can("tool", "chat"):
            raise ValueError("Configure retrieval or chat")
        return self

    # Request-local pins are never serialized into a shared profile or its version.
    _collection_pins: dict[UUID, int] = PrivateAttr(default_factory=dict)

    @property
    def retrieval_documents(self):
        return set(self.documents) | self._collection_pins.keys()

    def bind_collection(self, pins):
        if not pins:
            return self
        bound = self.model_copy()
        bound._collection_pins = pins
        return bound

    @property
    def sources(self):
        return set(self.skills.get("research", []))

    def can(self, role, skill):
        return skill in self.skills.get(role, [])

    @property
    def version(self):
        if self.id == "general":
            return "general"
        data = self.model_dump(
            mode="json", exclude={"subjects", "name", "max_attempts", "model_timeout_seconds"}
        )
        return sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()

    def snapshot(self):
        return {
            "profile": self.model_dump(mode="json"),
            "skills": manifest(self.skills),
            "system_versions": {role: SYSTEM[role].VERSION for role in self.skills},
        }

    @property
    def configuration_version(self):
        return sha256(json.dumps(self.snapshot(), sort_keys=True).encode()).hexdigest()

    def permits(self, payload):
        return (
            (not payload.action or self.can("tool", "rename_session"))
            and (payload.source == "auto" or payload.source in self.sources)
            and (payload.use_documents is not False or self.can("tool", "chat"))
            and (not payload.use_documents or bool(self.sources))
        )


GENERAL = Assistant(
    id="general",
    name="General Assistant",
    instructions="Help with general questions using authorized tools and sources.",
    # Registration is not authorization. Preserve the exact historical grant order.
    skills={
        **CORE,
        "research": ["chat_memory", "knowledge", "lessons_learned", "repository"],
        "api": ["health", "liveness", "readiness"],
        "tool": [
            "calculate",
            "calculator",
            "chat",
            "current_datetime",
            "get_item",
            "get_product",
            "health",
            "list_items",
            "liveness",
            "readiness",
            "rename_session",
            "selected_metrics",
        ],
        "excel": ["formula_review"],
        "git": ["git_review"],
        "cicd": ["pipeline_review"],
        "dotnet": ["dotnet_review"],
        "react_express": ["web_review"],
        "csharp": ["csharp_review"],
        "cpp": ["cpp_review"],
    },
)


# Keep previously pinned General sessions on their original capabilities.
ORIGINAL_GENERAL = GENERAL.model_copy(
    update={
        "skills": {
            role: skills for role, skills in GENERAL.skills.items() if role not in SPECIALISTS
        }
    }
)


def project_agent(project: str) -> Assistant:
    return Assistant(
        id=project.lower(),
        name=f"{project} Agent",
        instructions=(
            f"Only answer questions about the {project} project. Use {project} evidence only."
        ),
        skills={**CORE, "research": ["knowledge", "repository"]},
    )


CFW = project_agent("CFW")
FLEAT = project_agent("FLeaT")


def configured(raw):
    custom = TypeAdapter(list[Assistant]).validate_json(raw) if raw else [CFW, FLEAT]
    result = {"general": GENERAL}
    seen = set(result)
    for agent in custom:
        if agent.id in seen:
            raise ValueError("Duplicate assistant ID")
        seen.add(agent.id)
        result[agent.id] = agent
    return result


def profiles(raw, subject):
    return {
        key: a for key, a in configured(raw).items() if a.subjects is None or subject in a.subjects
    }


def catalog(agents):
    return {
        "system": [
            {
                "id": key,
                "version": module.VERSION,
                "name": getattr(module, "NAME", "API" if key == "api" else key.title()),
                "description": module.__doc__,
                "skills": sorted(module.SKILLS),
                "unavailable_skills": unavailable_skills(key),
            }
            for key, module in SYSTEM.items()
        ],
        "skills": catalog_skills(),
        "skill_schemas": skill_schemas(),
        "user": [
            {
                "id": a.id,
                "name": a.name,
                "version": a.configuration_version,
                "compatible_versions": [ORIGINAL_GENERAL.configuration_version]
                if a.id == "general"
                else [],
                "max_attempts": a.max_attempts,
                "model_timeout_seconds": a.model_timeout_seconds,
                "instructions": a.instructions,
                "skills": a.skills,
                "document_count": None if a.id == "general" else len(a.retrieval_documents),
            }
            for a in agents.values()
        ],
    }
