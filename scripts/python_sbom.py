"""Export the installed requirements.txt dependency tree for OSV, including source pins."""

import json
from importlib.metadata import distribution
from pathlib import Path
from urllib.parse import urldefrag

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name


def inventory(manifest):
    pending = [
        Requirement(line)
        for line in manifest.read_text().splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]
    components = {}
    visited = set()
    while pending:
        req = pending.pop()
        if req.marker and not req.marker.evaluate():
            continue
        name = canonicalize_name(req.name)
        installed = distribution(name)
        if not req.specifier.contains(installed.version, prereleases=True):
            raise ValueError(f"{name} {installed.version} does not satisfy {req}")
        if req.url:
            url, fragment = urldefrag(req.url)
            source = json.loads(installed.read_text("direct_url.json") or "{}")
            digest = source.get("archive_info", {}).get("hashes", {}).get("sha256")
            if not digest or source.get("url") != url or fragment != f"sha256={digest}":
                raise ValueError(f"Reinstall {name} from the pinned archive in {manifest}")
        components[name] = {
            "type": "library",
            "name": name,
            "version": installed.version,
            "purl": f"pkg:pypi/{name}@{installed.version}",
        }
        for extra in req.extras | {""}:
            if (name, extra) in visited:
                continue
            visited.add((name, extra))
            for entry in installed.requires or ():
                child = Requirement(entry)
                if child.marker and not child.marker.evaluate({"extra": extra}):
                    continue
                child.marker = None
                pending.append(child)
    return {
        "bomFormat": "CycloneDX",
        "specVersion": "1.5",
        "version": 1,
        "components": [components[k] for k in sorted(components)],
    }


if __name__ == "__main__":
    print(json.dumps(inventory(Path("requirements.txt"))))
