"""Review React components, Node.js runtime behavior and Express request handling."""

import re

NAME = "React/Node.js"
# This version is part of pinned profile hashes. The review contract is unchanged.
VERSION = 1
SKILL = "web_review"
REACT = {
    "react_component_analysis": "Map React component children and props.",
    "react_hooks_review": "Review hooks, effect dependencies and cleanup.",
    "react_state_analysis": "Trace state, context, stores and async transitions.",
    "react_render_debug": "Trace events to state writes and potential render failures.",
    "react_ui_review": "Review JSX semantics, visibility, keys and keyboard feedback.",
    "react_error_handling": "Check recovery paths and error boundary coverage.",
}
NODE = {
    "node_runtime_analysis": "Locate server entry points, runtime requirements and blocking calls.",
    "node_async_analysis": "Trace promise rejection, stream failures and async handoffs.",
    "node_memory_analysis": "Review listener, timer and stream lifetimes.",
    "express_route_analysis": "Resolve mounted routes, inputs and response paths.",
    "express_middleware_review": "Check middleware order, validation, authorization and errors.",
    "database_query_review": "Trace query fan-out, transactions and cache invalidation.",
}
CONTRACT = "api_contract_review"
ANALYSIS = {
    CONTRACT: "Trace client requests, candidate routes, response contracts and rendering.",
    **NODE,
    **REACT,
    "typescript_analysis": "Inspect JS/TS declarations, exports, references and calls.",
    "dependency_analysis": "Trace static import edges, package boundaries and reverse consumers.",
}
JOB = "browser_debug"
CHANGES = {
    "code_review": "Review changed lines and affected callers.",
    "architecture_review": "Review client boundaries and compatibility.",
    "react_performance": "Review blocking work, effects and paired metrics.",
}
PREVIEWS = {"test_generation": "Generate a focused Node and Playwright regression suite."}
JOBS = {"test_execution": "Run an approved regression suite in isolation."}
PREVIEWS["patch_generation"] = "Propose a minimal diff for a reproduced reply regression."
JOBS["patch_verification"] = "Reproduce and verify a proposal in isolated builds."
SKILLS = {SKILL, JOB, *ANALYSIS, *CHANGES, *PREVIEWS, *JOBS}
DEPENDENCIES = ["BMF", "Authorized retrieval for document questions"]
MATCH = re.compile(
    r"\b(?:react(?:\.js|js)?|express(?:\.js|js)|react/express|jsx|tsx|node(?:\.js|js|\s+js))\b"
    r"|\b(?:express|typescript|mdn|vite|playwright|vitest)\b"
    r"(?:\s*(?:@|v|version\s+)?[0-9]+|\s+(?:docs|documentation))\b"
    r"|\bexpress\s+(?:server|app|router|middleware|route|api)\b",
    re.I,
)


def instructions():
    return (
        "You are the React/Node.js specialist. "
        "Trace state updates, effects, HTTP requests, Express middleware order and response "
        "handling. For Node.js, consider runtime versions, event loop and async errors. "
        "Identify the relevant client or server boundary and propose a focused regression test. "
    )
