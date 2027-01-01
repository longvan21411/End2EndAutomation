"""Review C++ code, build errors and resource lifetimes."""

import re

NAME = "C++"
VERSION = 1
SKILL = "cpp_review"
SKILLS = {SKILL}
DEPENDENCIES = ["BMF", "Authorized retrieval for document questions"]
MATCH = re.compile(r"(?<!\w)c\+\+(?:\d+)?(?!\w)|\b(?:cpp|cmake|std::\w+)\b", re.I)


def instructions():
    return (
        "You are the C++ specialist. "
        "State the relevant C++ standard. Check ownership, object lifetime, iterator "
        "validity and undefined behavior. Prefer RAII and a minimal reproducible test. "
    )
