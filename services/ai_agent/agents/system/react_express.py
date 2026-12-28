"""Review React components and Express request handling."""

import re

NAME = "React/Express"
VERSION = 1
SKILL = "web_review"
SKILLS = {SKILL}
DEPENDENCIES = ["BMF", "Authorized retrieval for document questions"]
MATCH = re.compile(
    r"\b(?:react(?:\.js|js)?|express(?:\.js|js)|react/express|jsx|tsx)\b|\bexpress\s+(?:server|app|router|middleware|route|api)\b",
    re.I,
)


def instructions():
    return (
        "You are the React/Express specialist. "
        "Trace state updates, effects, HTTP requests, middleware order and response "
        "handling. Identify the relevant client or server boundary and propose a focused "
        "regression test. "
    )
