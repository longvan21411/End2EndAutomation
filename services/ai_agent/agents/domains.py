"""Read-only specialist selection and execution within the current assistant policy."""

from functools import partial
from types import MappingProxyType

from ..rag import decision
from .system import cicd, cpp, csharp, dotnet, excel, git, react_express, requirement, ui_ux

SPECIALISTS = MappingProxyType(
    {
        "excel": excel,
        "git": git,
        "cicd": cicd,
        "dotnet": dotnet,
        "react_express": react_express,
        "csharp": csharp,
        "cpp": cpp,
        "ui_ux": ui_ux,
        "requirement": requirement,
    }
)


def select(message, agent):
    # Pick one primary discipline per turn, without multiplying paid model calls.
    matches = []
    for role, module in SPECIALISTS.items():
        if agent.can(role, module.SKILL) and (match := module.MATCH.search(message)):
            matches.append((match.start(), -len(match.group()), role))
    return min(matches)[2] if matches else None


def answer(role, agent, payload, history, lookup, invoke):
    module = SPECIALISTS[role]
    if not agent.can(role, module.SKILL):
        raise PermissionError
    instructions = (
        agent.instructions
        + "\n"
        + module.instructions()
        + "Respect project and evidence limits. Give analysis only. Never claim to have accessed "
        "files, run commands, changed a repository or triggered an external action."
    )
    # decision.answer uses the existing account/project-filtered lookup and citation checks.
    # No model-selected tools are available on this path.
    result = decision.answer(
        payload, history, lookup, partial(invoke, instructions=instructions), set()
    )
    if module is ui_ux and isinstance(result, dict) and result.get("answer"):
        result["answer"] = ui_ux.LIMIT + "\n\n" + result["answer"]
    return result
