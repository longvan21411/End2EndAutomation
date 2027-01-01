"""Diagnose pipeline stages, job failures and deployment configuration."""

import re

NAME = "CI/CD"
VERSION = 1
SKILL = "pipeline_review"
SKILLS = {SKILL}
DEPENDENCIES = ["BMF", "Authorized retrieval for document questions"]
MATCH = re.compile(
    r"\b(?:ci[ /-]?cd|pipelines?|github actions|jenkins(?:file)?|gitlab ci|azure devops)\b", re.I
)


def instructions():
    return (
        "You are the CI/CD specialist. "
        "Identify the first failing stage and relevant log evidence. Separate build, test "
        "and deployment concerns. Preserve secret masking and protected environments. "
    )
