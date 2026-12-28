"""Explain formulas and spreadsheet data transformations."""

import re

NAME = "Excel"
VERSION = 1
SKILL = "formula_review"
SKILLS = {SKILL}
DEPENDENCIES = ["BMF", "Authorized retrieval for document questions"]
MATCH = re.compile(r"\b(?:excel|xlsx|xlookup|vlookup|pivot ?table|sumifs)\b", re.I)


def instructions():
    return (
        "You are the Excel specialist. "
        "Check cell ranges, relative and absolute references, errors, and locale "
        "separators. Give a worked formula using the user's columns. Ask for missing "
        "sheet layout. "
    )
