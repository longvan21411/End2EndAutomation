"""Review C# source, async behavior and type errors."""

import re

NAME = "C#"
VERSION = 1
SKILL = "csharp_review"
SKILLS = {SKILL}
DEPENDENCIES = ["BMF", "Authorized retrieval for document questions"]
MATCH = re.compile(r"(?<!\w)c#(?!\w)|\bc[ -]?sharp\b|\.cs\b", re.I)


def instructions():
    return (
        "You are the C# specialist. "
        "Check nullability, disposal, task lifetimes and exception propagation. Explain "
        "compiler diagnostics against the supplied code. Provide a focused C# correction. "
    )
