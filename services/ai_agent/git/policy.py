import re

from .providers import valid_path

SENSITIVE = re.compile(
    r"(?i)(?:^|/)(?:\.env|\.ssh|\.aws|\.npmrc|\.netrc|id_rsa|id_ed25519|[^/]*(?:password|secret|credential|token))|\.(?:key|pem|pfx|p12|jks|kdbx)(?:/|$)"
)
SECRET = re.compile(
    r"(?i)PRIVATE KEY|(?:password|token|secret|api[_-]?key|authorization)\s*['\"]?\s*[:=]|://[^/\s]+@|gh[pousr]_|glpat-|AKIA[A-Z0-9]{16}"
)


def permits(p, path, directory=False):
    if not valid_path(path) or SENSITIVE.search(path):
        return False
    if not any(
        x == "*"
        or x == path
        or path.startswith(x + "/")
        or (directory and x.startswith(path + "/"))
        for x in p.paths
    ):
        return False
    if directory:
        return bool(set(p.options) & {"documentation", "source", "configuration"})
    name = path.lower().split("/")[-1]
    if name.endswith((".md", ".txt", ".rst", ".adoc")) or name in {"license", "readme"}:
        kind = "documentation"
    elif (
        name.startswith(".")
        or name.endswith(
            (".config", ".ini", ".conf", ".yaml", ".yml", ".json", ".xml", ".toml", ".properties")
        )
        or name in {"dockerfile", "makefile"}
    ):
        kind = "configuration"
    else:
        kind = "source"
    return kind in p.options


def page(entries, q):
    end = q.offset + q.limit
    return {"items": entries[q.offset : end], "next_offset": end if len(entries) > end else None}
