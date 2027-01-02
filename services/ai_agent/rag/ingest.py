import hashlib
import io
import json
import subprocess
import sys
from pathlib import Path

from pydantic import BaseModel, Field, model_validator

from . import requirement_parser

STRUCTURED = (".docx", ".xlsx", ".json")
FORMATS = (".txt", ".md", ".pdf", *STRUCTURED)
MAX_BYTES = 20 * 1024 * 1024
MAX_CHUNKS = 2000
MAX_PAGES = 500
APPROVED = ("README.md", "CHECKLIST.md", "bmf-ai-agents/docs/API_DESIGN.md")
ROOT = Path(__file__).resolve().parents[3]


class InvalidDocument(ValueError):
    message = "Check file content, format and extraction limits."


class HTMLDepthExceeded(InvalidDocument):
    message = (
        f"HTML nesting exceeds the {requirement_parser.MAX_DEPTH}-level limit. "
        "Try a simpler page or a Markdown version."
    )


class EmptyHTML(InvalidDocument):
    message = "No readable text in the static HTML. Try a Markdown version or a text file."


class Unavailable(Exception):
    pass


class ModelUnavailable(Unavailable):
    pass


class Options(BaseModel):
    directory: Path
    host: str = Field(pattern=r"^[a-zA-Z0-9._-]+$")
    port: int = Field(ge=1, le=65535)
    size: int = Field(ge=64, le=1000)
    overlap: int = Field(ge=0)
    max_distance: float = Field(ge=0, le=4)
    readers: frozenset[str]

    @model_validator(mode="after")
    def check_overlap(self):
        if self.overlap >= self.size:
            raise ValueError("Overlap must be smaller than chunk size")
        return self

    @property
    def version(self):
        return f"all-MiniLM-L6-v2:chars-v1:{self.size}:{self.overlap}"


def original(options, did, revision):
    return options.directory / f"{did}.{revision}"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def pages(source, data):
    ext = Path(source).suffix.lower()
    if not data or len(data) > MAX_BYTES or ext not in {".txt", ".md", ".pdf"}:
        raise InvalidDocument
    if ext == ".pdf":
        if not data.startswith(b"%PDF-"):
            raise InvalidDocument
        from pypdf import PdfReader

        try:
            reader = PdfReader(io.BytesIO(data))
            if reader.is_encrypted or len(reader.pages) > MAX_PAGES:
                raise InvalidDocument
            for number, page in enumerate(reader.pages, 1):
                yield number, page.extract_text()
        except Exception as exc:
            raise InvalidDocument from exc
    else:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeError as exc:
            raise InvalidDocument from exc
        if text.startswith("%PDF-") or any(ord(c) < 32 and c not in "\r\n\t" for c in text):
            raise InvalidDocument
        yield None, text.replace("\r\n", "\n").replace("\r", "\n")


def parse_blocks(filename, data):
    kind = Path(filename).suffix.lower().lstrip(".")
    if filename.startswith("https://") and "." + kind not in FORMATS:
        kind = "html"
    return run_parser(kind, data)


def run_parser(kind, data):
    try:
        proc = subprocess.run(
            [sys.executable, "-I", requirement_parser.__file__, kind],
            input=data,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env={},
            timeout=requirement_parser.SECONDS + 2,
        )
        if kind == "html" and proc.returncode == 3:
            raise HTMLDepthExceeded
        if kind == "html" and proc.returncode == 4:
            raise EmptyHTML
        if proc.returncode == 2:
            raise InvalidDocument
        if proc.returncode or len(proc.stdout) > requirement_parser.MAX_OUTPUT:
            raise Unavailable
        return json.loads(proc.stdout)
    except InvalidDocument:
        raise
    except (subprocess.TimeoutExpired, OSError, ValueError) as exc:
        raise Unavailable from exc


def sections(source, data):
    if Path(source).suffix.lower() in STRUCTURED or (
        source.startswith("https://") and Path(source).suffix.lower() not in FORMATS
    ):
        if not data or len(data) > MAX_BYTES:
            raise InvalidDocument
        for block in parse_blocks(source, data):
            if block["status"] == "read":
                yield block["locator"], block["text"]
    else:
        for page, text in pages(source, data):
            yield {"page": page} if page else None, text


def split(source, data, options):
    chunks = []
    remaining = 2_000_000
    for position, text in sections(source, data):
        remaining -= len(text)
        if remaining < 0 or "\x00" in text:
            raise InvalidDocument
        start = 0
        line = 1
        while start < len(text):
            end = min(start + options.size, len(text))
            block = text[start:end]
            if block.strip():
                locator = position or {
                    "line_start": line + block[: len(block) - len(block.lstrip())].count("\n"),
                    "line_end": line + block.rstrip().count("\n"),
                }
                if locator.get("preformatted"):
                    chunks.append((block, locator))
                else:
                    chunks.append((block.strip(), locator))
                if len(chunks) > MAX_CHUNKS:
                    raise InvalidDocument
            if end == len(text):
                break
            nxt = end - options.overlap
            line += text.count("\n", start, nxt)
            start = nxt
    if not chunks:
        raise InvalidDocument
    return chunks


def repository_file(source):
    path = ROOT / source
    if source not in APPROVED or path.resolve() != path:
        raise InvalidDocument
    with path.open("rb") as f:
        return f.read(MAX_BYTES + 1)
