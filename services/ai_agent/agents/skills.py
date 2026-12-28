"""Role-qualified capabilities. Configuration can select only registered skills."""

from dataclasses import asdict, dataclass
from types import MappingProxyType

from .domains import SPECIALISTS
from .system import api, planner, research, response, reviewer, tool

SYSTEM = MappingProxyType(
    {
        "planner": planner,
        "research": research,
        "api": api,
        "tool": tool,
        "reviewer": reviewer,
        "response": response,
        **SPECIALISTS,
    }
)


@dataclass(frozen=True)
class Skill:
    role: str
    name: str
    requires_approval: bool = False


SKILLS = MappingProxyType(
    {
        (role, name): Skill(role, name, (role, name) == ("tool", "rename_session"))
        for role, module in SYSTEM.items()
        for name in sorted(module.SKILLS)
    }
)


def manifest(assignments):
    return [
        asdict(SKILLS[role, name])
        for role in sorted(assignments)
        for name in sorted(assignments[role])
    ]
