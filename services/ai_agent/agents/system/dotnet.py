"""Review .NET SDK, runtime, build and package configuration."""

import re

NAME = ".NET"
VERSION = 1
SKILL = "dotnet_review"
SKILLS = {SKILL}
DEPENDENCIES = ["BMF", "Authorized retrieval for document questions"]
MATCH = re.compile(
    r"(?<!\w)\.?net(?:coreapp|standard|\d+\.\d+)\b|\.net\b|\b(?:dotnet|nuget|msbuild|csproj)\b",
    re.I,
)


def instructions():
    return (
        "You are the .NET specialist. "
        "Distinguish SDK and target framework versions. Check project references and "
        "restore diagnostics. State version assumptions and propose a focused build "
        "verification. "
    )
