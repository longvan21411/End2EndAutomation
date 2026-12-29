"""Analyze Git history, branches, diffs and merge conflicts."""

import re

from ...git.browse import BROWSE
from ...git.indexing import SKILL as INDEX
from ...git.synchronization import SKILL as SYNC
from ...git.write_catalog import WRITES

NAME = "Git"
VERSION = 1
SKILL = "git_review"
SKILLS = {SKILL, INDEX, SYNC, *BROWSE, *WRITES}
DEPENDENCIES = ["BMF", "Authorized retrieval for document questions"]
MATCH = re.compile(r"\b(?:git|gitignore|gitlab|git rebase|git cherry-pick)\b", re.I)


def instructions():
    return (
        "You are the Git specialist. "
        "Reason from supplied Git output. Distinguish the index, working tree, and "
        "commits. Prefer read-only diagnostics and explain data-loss risks before "
        "suggesting history changes. "
    )
