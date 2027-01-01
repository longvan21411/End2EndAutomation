"""Read-only repository adapters. Only deployment-approved targets reach the transport."""

import base64
import json
import os
import re
import selectors
import subprocess
from http.client import HTTPException, HTTPSConnection
from pathlib import Path
from time import monotonic
from urllib.parse import quote, urlsplit

from . import telemetry


class Unavailable(Exception):
    """Never expose transport or Git diagnostics."""


class Oversized(Unavailable):
    pass


def valid_path(value):
    return bool(re.fullmatch(r"[A-Za-z0-9_. /+-]{1,240}", value)) and all(
        p and p.strip() == p and p.lower() not in {".", "..", ".git"} for p in value.split("/")
    )


def valid_ref(value):
    return (
        valid_path(value)
        and not any(x in value for x in (" ", "..", ".lock"))
        and all(not p.startswith((".", "-")) and not p.endswith(".") for p in value.split("/"))
    )


def sha(value):
    if not isinstance(value, str) or not re.fullmatch("[a-f0-9]{40}", value):
        raise Unavailable
    return value


class Provider:
    operations = (
        "resolve",
        "git_repository_tree",
        "git_repository_index",
        "git_repository_sync",
        "git_branch_compare",
        "git_dependency_analysis",
        "git_impact_analysis",
        "git_diff_analysis",
        "git_code_search",
        "git_symbol_search",
        "git_architecture_analysis",
        "git_repository_info",
        "git_remote_list",
        "git_file_read",
        "git_branch_list",
        "git_tag_list",
        "git_commit_history",
        "git_commit_detail",
    )

    def resolve(self, branch):
        raise NotImplementedError


class Local(Provider):
    def __init__(self, root):
        self.deadline = monotonic() + 12
        self.root = Path(root)
        meta = self.root / ".git"
        if (
            not self.root.is_absolute()
            or self.root.resolve() != self.root
            or not meta.is_dir()
            or meta.is_symlink()
            or (meta / "commondir").exists()
            or (meta / "objects/info/alternates").exists()
        ):
            raise Unavailable

    @telemetry.provider_call
    def run(self, *args, accepted=(0,), input_bytes=None):
        try:
            with (
                subprocess.Popen(
                    [
                        "git",
                        "--no-optional-locks",
                        "--no-replace-objects",
                        "-c",
                        "core.fsmonitor=false",
                        "-c",
                        "core.hooksPath=/dev/null",
                        "-c",
                        "protocol.allow=never",
                        *args,
                    ],
                    cwd=self.root,
                    env={
                        "PATH": os.defpath,
                        "GIT_CONFIG_NOSYSTEM": "1",
                        "GIT_CONFIG_GLOBAL": os.devnull,
                        "GIT_DIR": str(self.root / ".git"),
                        "GIT_WORK_TREE": str(self.root),
                        "GIT_NO_LAZY_FETCH": "1",
                        "LC_ALL": "C",
                    },
                    stdin=subprocess.PIPE if input_bytes is not None else subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                ) as child,
                selectors.DefaultSelector() as selector,
            ):
                if input_bytes is not None:
                    child.stdin.write(input_bytes)
                    child.stdin.close()
                deadline = min(self.deadline, monotonic() + 5)
                selector.register(child.stdout, selectors.EVENT_READ)
                output = bytearray()
                try:
                    while (
                        len(output) <= 2097152
                        and monotonic() < deadline
                        and selector.select(deadline - monotonic())
                    ):
                        block = os.read(child.stdout.fileno(), 65536)
                        if not block:
                            if child.wait(timeout=max(0, deadline - monotonic())) in accepted:
                                return bytes(output)
                            break
                        output.extend(block)
                    raise Unavailable
                finally:
                    if child.poll() is None:
                        child.kill()
        except (OSError, subprocess.SubprocessError):
            raise Unavailable from None

    def resolve(self, branch):
        return sha(
            self.run(
                "rev-parse",
                "--verify",
                "--end-of-options",
                (branch if branch.startswith("refs/tags/") else "refs/heads/" + branch)
                + "^{commit}",
            )
            .strip()
            .decode("ascii", "replace")
        )

    operations = Provider.operations + (
        "git_status",
        "git_blame",
        "git_release_analysis",
        "git_conflict_analysis",
    )

    def common_base(self, base, head):
        if self.shallow():
            return None, "shallow history"
        bases = self.run("merge-base", "--all", base, head, accepted=(0, 1)).splitlines()
        if len(bases) != 1:
            return None, "multiple merge bases" if bases else "unrelated histories"
        return sha(bases[0].decode()), None

    def files(self, commit, allowed_directory):
        for line in self.run("ls-tree", "-rz", commit).split(b"\0"):
            if line:
                info, name = line.split(b"\t", 1)
                mode, _, oid = info.split()
                if mode in (b"100644", b"100755"):
                    yield name.decode("utf8", "replace"), (sha(oid.decode()), mode.decode())

    def tree(self, commit, path):
        target = commit + (":" + path if path else "")
        for line in self.run("ls-tree", "-z", target).split(b"\0"):
            if not line:
                continue
            info, name = line.split(b"\t", 1)
            mode = info.split()[0]
            if mode in (b"100644", b"100755", b"040000"):
                yield (path + "/" if path else "") + name.decode(), mode == b"040000"

    def file(self, commit, path):
        row = self.run("--literal-pathspecs", "ls-tree", "-lz", commit, "--", path)
        fields = row.split(b"\t")[0].split()
        if not fields or fields[0] not in (b"100644", b"100755"):
            raise Unavailable
        if int(fields[3]) > 262144:
            raise Oversized
        return self.run("cat-file", "blob", sha(fields[2].decode()))

    def remotes(self):
        return [
            name
            for name in self.run("remote").decode().splitlines()
            if re.fullmatch("[A-Za-z0-9_.-]{1,64}", name)
        ]

    def status(self, commit):
        if self.run("rev-parse", "HEAD").strip().decode() != commit:
            raise Unavailable
        # Configured clean filters could execute during worktree inspection.
        keys = self.run("config", "--name-only", "--list").lower().splitlines()
        if any(k.startswith((b"filter.", b"diff.", b"include.", b"includeif.")) for k in keys):
            raise Unavailable
        out = self.run(
            "status", "--porcelain=v1", "-z", "--no-renames", "--ignore-submodules=all", "-uall"
        )
        return [
            {"path": line[3:].decode(), "index": chr(line[0]), "worktree": chr(line[1])}
            for line in out.split(b"\0")
            if line
        ]

    def references(self, refs, tags):
        prefix = "refs/tags/" if tags else "refs/heads/"
        result = []
        for row in (
            self.run(
                "for-each-ref",
                "--format=%(refname) %(objecttype) %(objectname) %(*objectname)",
                prefix,
            )
            .decode()
            .splitlines()
        ):
            full, kind, oid, _ = row.split(" ")
            if (full if tags else full[len(prefix) :]) in refs and kind in {"commit", "tag"}:
                result.append(
                    {
                        "ref": full,
                        "kind": "tag" if tags else "branch",
                        "sha": self.resolve(full) if kind == "tag" else sha(oid),
                        "annotated": kind == "tag" if tags else None,
                        "protected": None,
                    }
                )
        return result

    def shallow(self):
        return self.run("rev-parse", "--is-shallow-repository").strip() == b"true"

    def commits(self, commit, base, path, offset, limit, follow):
        target = base + ".." + commit if base else commit
        options = ["--follow"] if follow and path else ["--no-renames"]
        fields = self.run(
            "--literal-pathspecs",
            "log",
            "--no-ext-diff",
            "--no-textconv",
            "--no-show-signature",
            "--topo-order",
            "-z",
            "--format=%H%x00%P%x00%cI%x00%an%x00%s",
            f"--skip={offset}",
            f"--max-count={limit}",
            *options,
            target,
            "--",
            *([path] if path else []),
        )
        parts = fields.decode("utf8", "replace").split("\0")
        if parts.pop() or len(parts) % 5:
            raise Unavailable
        return [
            {
                "sha": oid,
                "parents": parents.split(),
                "committed_at": date,
                "author": author,
                "summary": summary,
            }
            for oid, parents, date, author, summary in zip(*[iter(parts)] * 5, strict=True)
        ]

    def detail(self, commit, selected):
        if selected:
            self.run("merge-base", "--is-ancestor", sha(selected), commit)
        target = selected or commit
        row = self.commits(target, "", "", 0, 1, False)[0]
        paths = self.run(
            "diff-tree",
            "--root",
            "--no-commit-id",
            "--no-renames",
            "--no-ext-diff",
            "--no-textconv",
            "--name-only",
            "-r",
            "-z",
            *(row["parents"][:1]),
            target,
        )
        return row, [p.decode() for p in paths.split(b"\0") if p]

    def blame(self, commit, path, start, end):
        lines = self.run(
            "blame", "--no-textconv", "--line-porcelain", "-L", f"{start},{end}", commit, "--", path
        ).split(b"\n")
        return [
            {"line": int(parts[2]), "sha": sha(parts[0].decode())}
            for line in lines
            if re.fullmatch(rb"[0-9a-f]{40} [0-9]+ [0-9]+( [0-9]+)?", line)
            if (parts := line.split())
        ]


class Remote(Provider):
    operations = Provider.operations + (
        "git_pr_list",
        "git_pr_detail",
        "git_pr_review",
        "git_pr_summary",
        "git_pr_risk_analysis",
    )

    def __init__(self, url, credential):
        parsed = urlsplit(url)
        if (
            parsed.scheme != "https"
            or not re.fullmatch("[A-Za-z0-9.-]+", parsed.netloc)
            or parsed.query
            or parsed.fragment
            or not valid_ref(parsed.path[1:])
            or parsed.path.count("/") < 2
        ):
            raise Unavailable
        self.deadline = monotonic() + 12
        self.host = parsed.netloc
        self.slug = parsed.path[1:]
        self.token = os.getenv("AI_GIT_TOKEN_" + credential)
        if not self.token:
            raise Unavailable

    @telemetry.provider_call
    def get(self, path, *, project=False):
        remaining = self.deadline - monotonic()
        if remaining <= 0:
            raise Unavailable
        conn = HTTPSConnection(self.host, timeout=min(5, remaining))
        try:
            conn.request(
                "GET",
                (
                    self.prefix.removesuffix("/repository")
                    if project and self.key == "id"
                    else self.prefix
                )
                + path,
                headers={"Authorization": "Bearer " + self.token},
            )
            response = conn.getresponse()
            if response.status != 200:
                if response.status in (408, 504):
                    telemetry.note(timed_out=True)
                raise Unavailable
            data = response.read(1048577)
            if len(data) > 1048576:
                raise Unavailable
            return json.loads(data)
        except TimeoutError:
            telemetry.note(timed_out=True)
            raise Unavailable from None
        except (OSError, HTTPException, ValueError):
            raise Unavailable from None
        finally:
            conn.close()

    def resolve(self, branch):
        try:
            if branch.startswith("refs/tags/"):
                return self.references([branch], True)[0]["sha"]
            data = self.get("/branches/" + quote(branch, safe=""))
            return sha(data["commit"][self.key])
        except (KeyError, TypeError):
            raise Unavailable from None

    def remotes(self):
        return [self.host]

    def entries(self, commit, path):
        if self.key == "sha":
            target = commit
            if path.count("/") > 7:
                raise Unavailable
            for directory in path.split("/") if path else []:
                parent = self.get("/git/trees/" + target)
                if parent["truncated"]:
                    raise Unavailable
                target = sha(
                    next(
                        (
                            entry["sha"]
                            for entry in parent["tree"]
                            if entry["path"] == directory and entry["mode"] == "040000"
                        ),
                        None,
                    )
                )
            result = self.get("/git/trees/" + target)
            if result["truncated"]:
                raise Unavailable
            yield from result["tree"]
        else:
            for number in range(1, 12):
                batch = self.get(
                    f"/tree?ref={commit}&path={quote(path, safe='')}&per_page=100&page={number}"
                )
                yield from batch
                if len(batch) < 100:
                    return
            raise Unavailable

    def files(self, commit, allowed_directory):
        pending = [""]
        seen = set()
        while pending:
            parent = pending.pop()
            for row in self.entries(commit, parent):
                name = row["path"]
                if self.key == "sha" and parent:
                    name = parent + "/" + name
                if name in seen or len(seen) >= 10000 or name.rpartition("/")[0] != parent:
                    raise Unavailable
                seen.add(name)
                if row["mode"] == "040000" and allowed_directory(name):
                    pending.append(name)
                elif row["mode"] in ("100644", "100755"):
                    yield name, (sha(row[self.key]), row["mode"])

    def tree(self, commit, path):
        for row in self.entries(commit, path):
            if row["mode"] in ("040000", "100644", "100755"):
                name = row["path"]
                if self.key == "sha" and path:
                    name = path + "/" + name
                yield name, row["mode"] == "040000"

    def file(self, commit, path):
        parent, _, name = path.rpartition("/")
        for row in self.entries(commit, parent):
            if row["path"] != (name if self.key == "sha" else path):
                continue
            if row["mode"] not in ("100644", "100755"):
                raise Unavailable
            if row.get("size", 0) > 262144:
                raise Oversized
            prefix = "/git/blobs/" if self.key == "sha" else "/blobs/"
            blob = self.get(prefix + sha(row[self.key]))
            if blob["encoding"] != "base64":
                raise Unavailable
            if blob["size"] > 262144:
                raise Oversized
            return base64.b64decode(blob["content"].replace("\n", ""), validate=True)
        raise Unavailable

    def references(self, refs, tags):
        result = []
        prefix = "refs/tags/" if tags else "refs/heads/"
        for ref in sorted(set(refs)):
            if ref.startswith("refs/tags/") != tags:
                continue
            name = ref.removeprefix("refs/tags/")
            encoded = quote(name, safe="")
            data = (
                self.get(("/tags/" if tags else "/branches/") + encoded)
                if not tags or self.key == "id"
                else self.get("/git/ref/tags/" + quote(name, safe="/"))
            )
            annotated = None
            if tags and self.key == "sha":
                obj = data["object"]
                annotated = obj["type"] == "tag"
                if annotated:
                    obj = self.get("/git/tags/" + sha(obj["sha"]))["object"]
                if obj["type"] != "commit":
                    raise Unavailable
                oid = sha(obj["sha"])
            else:
                oid = sha(data["commit"][self.key])
                if tags:
                    annotated = data.get("message") is not None
            result.append(
                {
                    "ref": prefix + name,
                    "kind": "tag" if tags else "branch",
                    "sha": oid,
                    "annotated": annotated,
                    "protected": data.get("protected"),
                }
            )
        return result

    def shallow(self):
        return False

    def normalize(self, row):
        if self.key == "sha":
            info = row["commit"]
            return {
                "sha": row["sha"],
                "parents": [x["sha"] for x in row["parents"]],
                "author": info["author"]["name"],
                "committed_at": info["committer"]["date"],
                "summary": info["message"].split("\n")[0],
            }
        return {
            "sha": row["id"],
            "parents": row["parent_ids"],
            "author": row["author_name"],
            "committed_at": row["committed_date"],
            "summary": row["title"],
        }

    def commits(self, commit, base, path, offset, limit, follow):
        param = "sha" if self.key == "sha" else "ref_name"
        url = f"/commits?{param}={commit}&per_page=100"
        if path:
            url += "&path=" + quote(path, safe="")
        rows = []
        for number in range(offset // 100 + 1, (offset + limit - 1) // 100 + 2):
            batch = self.get(url + f"&page={number}")
            rows.extend(batch)
            if len(batch) < 100:
                break
        return [self.normalize(row) for row in rows[offset % 100 : offset % 100 + limit]]

    def detail(self, commit, selected):
        if selected and selected != commit:
            raise Unavailable
        row = self.normalize(self.get("/commits/" + commit))
        if row["sha"] != commit:
            raise Unavailable
        return row, []


class GitHub(Remote):
    key = "sha"

    @property
    def prefix(self):
        return "/api/v3/repos/" + self.slug


class GitLab(Remote):
    key = "id"

    @property
    def prefix(self):
        return "/api/v4/projects/" + quote(self.slug, safe="") + "/repository"
