"""Explicit human operations. Never part of Chat or scheduled dispatch."""

WRITES = {
    "git_branch_create": "Create a new managed branch at an approved source.",
    "git_stage": "Replace your isolated staged tree with an approved snapshot.",
    "git_commit_create": "Commit your staged tree to the managed branch.",
    "git_push": "Publish a fast-forward update to the configured local mirror.",
    "git_merge": "Fast-forward a managed branch to the selected source.",
    "git_revert": "Create a new commit reversing the latest single-parent commit.",
    "git_pr_create": "Open a project pull request in the local review store.",
    "git_pr_comment": "Publish a comment on an unchanged local pull request.",
}
