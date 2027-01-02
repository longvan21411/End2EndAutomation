"""Standalone local source parser. The parent passes bytes over stdin, never a file path."""

import io
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import PurePosixPath
from xml.etree.ElementTree import ParseError
from zipfile import ZIP_DEFLATED, ZIP_STORED, BadZipFile, ZipFile
from zlib import error as CompressionError

MAX_TEXT = 2_000_000
MAX_BLOCKS = 10_000
MAX_DEPTH = 32
MAX_PAGES = 500
MAX_SHEETS = 32
MAX_PARTS = 512
MAX_EXPANDED = 32 * 1024 * 1024
MAX_RATIO = 200
MAX_OUTPUT = 16 * 1024 * 1024
MEMORY = 384 * 1024 * 1024
SECONDS = 10
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
X = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
REL = "{http://schemas.openxmlformats.org/package/2006/relationships}"
TYPES = "{http://schemas.openxmlformats.org/package/2006/content-types}"


def require(condition):
    if not condition:
        raise ValueError("Unsupported or invalid source")


class Manifest:
    def __init__(self):
        self.blocks = []
        self.remaining = MAX_TEXT

    def add(self, text, locator, status="read"):
        self.remaining -= len(text)
        require(self.remaining >= 0 and len(self.blocks) < MAX_BLOCKS)
        require("\x00" not in text)
        self.blocks.append({"text": text, "locator": locator, "status": status})


def lines(data, out, markdown):
    text = data.decode("utf-8-sig")
    require(len(text) <= MAX_TEXT and not text.startswith("%PDF-"))
    require(not any(ord(c) < 32 and c not in "\r\n\t" for c in text))
    path = []
    offset = 0
    for number, line in enumerate(text.splitlines(keepends=True), 1):
        value = line.rstrip("\r\n")
        heading = markdown and re.match(r"^ {0,3}(#{1,6})[ \t]+(.+)", value)
        if heading:
            level = len(heading[1])
            path = [(i, h) for i, h in path if i < level]
            require(len(heading[2]) <= 512)
            path.append((level, heading[2]))
        if value.strip():
            out.add(
                value,
                {
                    "line_start": number,
                    "line_end": number,
                    "start": offset,
                    "end": offset + len(value),
                    "headings": [h for _, h in path],
                },
            )
        offset += len(line)


def unique(pairs):
    obj = {}
    for key, value in pairs:
        require(key not in obj and len(key) <= 256 and "\x00" not in key)
        obj[key] = value
    return obj


def structured(data, out):
    # Keep number lexemes intact, including decimal precision and exponents.
    root = json.loads(
        data.decode("utf-8-sig"),
        object_pairs_hook=unique,
        parse_int=str,
        parse_float=str,
        parse_constant=lambda _: require(False),
    )
    require(isinstance(root, (list, dict)))

    def visit(node, pointer, depth, index=None):
        require(depth <= MAX_DEPTH and len(pointer) <= 2048)
        if isinstance(node, dict):
            for name, child in node.items():
                key = name.replace("~", "~0").replace("/", "~1")
                visit(child, pointer + "/" + key, depth + 1, index)
        elif isinstance(node, list):
            for i, child in enumerate(node):
                visit(child, f"{pointer}/{i}", depth + 1, i)
        else:
            value = node if isinstance(node, str) else json.dumps(node)
            out.add(value, {"pointer": pointer, "array_index": index})

    visit(root, "", 0)


def pdf(data, out):
    from pypdf import PdfReader
    from pypdf.errors import PyPdfError

    require(data.startswith(b"%PDF-"))
    reader = PdfReader(io.BytesIO(data), strict=True)
    require(not reader.is_encrypted and len(reader.pages) <= MAX_PAGES)
    for page_number, page in enumerate(reader.pages, 1):
        # Extract page text only. No actions, attachments, forms or linked resources.
        try:
            text = page.extract_text()
        except (PyPdfError, ValueError, TypeError, KeyError, IndexError):
            text = ""
        if not text.strip() or "\x00" in text:
            out.add("", {"page": page_number, "block": 1}, "unreadable")
            continue
        for number, block in enumerate(re.split(r"\n[ \t]*\n+", text), 1):
            if block.strip():
                out.add(block, {"page": page_number, "block": number})


def package(data, kind):
    from defusedxml.ElementTree import fromstring

    require(data.startswith(b"PK\x03\x04"))
    parts = {}
    names = set()
    expanded = 0
    with ZipFile(io.BytesIO(data)) as archive:
        require(len(archive.infolist()) <= MAX_PARTS)
        for item in archive.infolist():
            name = item.filename
            lower = name.casefold()
            expanded += item.file_size
            require(expanded <= MAX_EXPANDED and item.file_size <= MAX_RATIO * item.compress_size)
            require(item.compress_type in {ZIP_STORED, ZIP_DEFLATED} and not item.flag_bits & 1)
            require(
                name == item.orig_filename
                and "\\" not in name
                and ":" not in name
                and not name.startswith("/")
                and ".." not in PurePosixPath(name).parts
                and lower not in names
            )
            names.add(lower)
            if item.is_dir():
                continue
            require(
                not any(
                    x in lower
                    for x in (
                        "vbaproject",
                        "activex",
                        "embeddings/",
                        "externallinks/",
                        "macrosheets/",
                        "connections.xml",
                        "querytables/",
                    )
                )
            )
            if not lower.endswith((".xml", ".rels")):
                require(lower.endswith((".png", ".jpg", ".jpeg", ".gif", ".emf", ".wmf")))
                continue
            root = fromstring(archive.read(item), forbid_dtd=True)
            stack = [(root, 1)]
            while stack:
                element, depth = stack.pop()
                require(depth <= MAX_DEPTH)
                stack.extend((child, depth + 1) for child in element)
                if lower.endswith(".rels") and element is not root:
                    target = element.attrib["Target"]
                    require(
                        element.get("TargetMode", "Internal") == "Internal"
                        and not re.search(r"[:\\]|^//", target.strip())
                    )
                if name == "[Content_Types].xml":
                    mime = element.get("ContentType", "").lower()
                    require(not any(x in mime for x in ("macro", "vba", "activex", "oleobject")))
            parts[name] = root
    main, typ = (
        ("word/document.xml", "wordprocessingml.document")
        if kind == "docx"
        else ("xl/workbook.xml", "spreadsheetml.sheet")
    )
    require(
        main in parts
        and any(
            part.get("PartName") == "/" + main
            and part.get("ContentType")
            == f"application/vnd.openxmlformats-officedocument.{typ}.main+xml"
            for part in parts["[Content_Types].xml"].findall(TYPES + "Override")
        )
    )
    return parts


def word(parts, out):
    root = parts["word/document.xml"]
    require(root.tag == W + "document")
    body = root.find(W + "body")
    require(body is not None)
    section = page = 1
    paragraph = table = 0

    def emit(p, location):
        nonlocal section, page, paragraph
        paragraph += 1
        fragments = [""]
        for node in p.iter():
            if node.tag == W + "t":
                fragments[-1] += node.text or ""
            elif node.tag == W + "tab":
                fragments[-1] += "\t"
            elif node.tag == W + "br" and node.get(W + "type") == "page":
                fragments.append("")
            elif node.tag in (W + "br", W + "cr"):
                fragments[-1] += "\n"
            elif node.tag in (W + "instrText", W + "fldSimple", W + "object", W + "drawing"):
                raise ValueError
        for n, value in enumerate(fragments):
            if n:
                page += 1
                require(page <= MAX_PAGES)
            if value.strip():
                out.add(
                    value,
                    {"section": section, "paragraph": paragraph, "page_segment": page, **location},
                )
        if p.find(W + "pPr/" + W + "sectPr") is not None:
            section += 1

    for child in body:
        if child.tag == W + "p":
            emit(child, {})
        elif child.tag == W + "tbl":
            table += 1
            for r, row in enumerate(child.findall(W + "tr"), 1):
                for c, cell in enumerate(row.findall(W + "tc"), 1):
                    require(cell.find(W + "tbl") is None)
                    for p in cell.findall(W + "p"):
                        emit(p, {"table": table, "row": r, "cell": c})
        elif child.tag != W + "sectPr":
            raise ValueError


def coordinate(value):
    match = re.fullmatch(r"([A-Z]{1,3})([1-9][0-9]{0,6})", value)
    require(match)
    col = 0
    for letter in match[1]:
        col = col * 26 + ord(letter) - 64
    require(col <= 16384 and int(match[2]) <= 1048576)
    return col, int(match[2])


def workbook(parts, out):
    root = parts["xl/workbook.xml"]
    require(root.tag == X + "workbook")
    sheets = root.findall(X + "sheets/" + X + "sheet")
    require(1 <= len(sheets) <= MAX_SHEETS)
    links = {}
    for rel in parts["xl/_rels/workbook.xml.rels"].findall(REL + "Relationship"):
        target = rel.attrib["Target"]
        require(rel.attrib["Id"] not in links)
        links[rel.attrib["Id"]] = target[1:] if target.startswith("/") else "xl/" + target
    shared = [
        "".join(t.text or "" for t in s.iter(X + "t"))
        for s in parts.get("xl/sharedStrings.xml", [])
    ]
    seen = set()
    cells = 0
    for sheet in sheets:
        name = sheet.attrib["name"]
        require(0 < len(name) <= 31 and name.casefold() not in seen)
        seen.add(name.casefold())
        path = links[sheet.attrib[R + "id"]]
        require(re.fullmatch(r"xl/worksheets/[\w.-]+\.xml", path))
        tab = parts[path]
        require(tab.tag == X + "worksheet")
        merges = {}
        for merge in tab.findall(X + "mergeCells/" + X + "mergeCell"):
            ref = merge.attrib["ref"]
            start, end = ref.split(":")
            x, y = coordinate(start)
            a, b = coordinate(end)
            require(x <= a and y <= b and start not in merges and len(merges) < MAX_BLOCKS)
            merges[start] = ref
        addresses = set()
        for cell in tab.iter(X + "c"):
            cells += 1
            addr = cell.attrib["r"]
            coordinate(addr)
            require(cells <= MAX_BLOCKS and addr not in addresses)
            addresses.add(addr)
            locator = {"sheet": name, "cell": addr, "range": merges.get(addr, addr)}
            if cell.find(X + "f") is not None:
                out.add("", locator, "formula_skipped")
                continue
            value = cell.findtext(X + "v", "")
            typ = cell.get("t", "n")
            if typ == "s":
                require(value.isdecimal() and int(value) < len(shared))
                value = shared[int(value)]
            elif typ == "inlineStr":
                value = "".join(t.text or "" for t in cell.iter(X + "t"))
            elif typ == "e":
                out.add("", locator, "unreadable")
                continue
            else:
                require(typ in ("n", "str", "b", "d"))
            if value.strip():
                out.add(value, locator)


HTML_VERSION = "html-3"


class HTMLDepthExceeded(ValueError):
    pass


class EmptyHTML(ValueError):
    pass


class PageText(HTMLParser):
    """Bounded, non-rendering extraction. No requests, CSS evaluation or scripts."""

    ignored = {
        "head",
        "script",
        "style",
        "template",
        "noscript",
        "iframe",
        "svg",
        "nav",
        "footer",
        "aside",
        "form",
        "button",
        "canvas",
    }
    blocks = {"p", "div", "section", "article", "main", "br", "li", "tr", "blockquote"}
    headings = {"h1", "h2", "h3", "h4", "h5", "h6"}
    void = {
        "br",
        "hr",
        "img",
        "input",
        "source",
        "meta",
        "link",
        "wbr",
        "area",
        "base",
        "col",
        "embed",
        "param",
        "track",
    }

    # HTMLParser emits no end event for omitted end tags. Only close known
    # optional elements, keeping enclosing navigation and hidden regions intact.
    implied_by_start = {
        "li": {"li"},
        "dt": {"dt", "dd"},
        "dd": {"dt", "dd"},
        "option": {"option"},
        "td": {"td", "th"},
        "th": {"td", "th"},
        "tr": {"td", "th", "tr"},
        "p": {"p"},
    }
    optional_children = {
        "ul": {"li"},
        "ol": {"li"},
        "menu": {"li"},
        "dl": {"dt", "dd"},
        "select": {"option"},
        "optgroup": {"option"},
        "tr": {"td", "th"},
        "tbody": {"td", "th", "tr"},
        "thead": {"td", "th", "tr"},
        "tfoot": {"td", "th", "tr"},
        "table": {"td", "th", "tr", "tbody", "thead", "tfoot"},
    }

    def __init__(self, out):
        super().__init__()
        self.out = out
        self.hidden = []
        self.lines = []
        self.parts = []
        self.pre = False
        self.heading = None
        self.path = []
        self.lists = []
        self.cells = 0

    def line(self):
        text = " ".join("".join(self.parts).split())
        self.parts.clear()
        if text:
            self.lines.append(text)
        if self.heading and text:
            require(len(text) <= 512)
            self.path = [(n, h) for n, h in self.path if n < self.heading]
            self.path.append((self.heading, text))
        self.heading = None

    def flush(self):
        if self.pre:
            text = "".join(self.parts).strip("\n")
            self.parts.clear()
        else:
            self.line()
            text = "\n".join(self.lines)
            self.lines.clear()
        if text.strip():
            self.out.add(
                text,
                {
                    "parser": HTML_VERSION,
                    "block": len(self.out.blocks) + 1,
                    "headings": [h for _, h in self.path],
                    "preformatted": self.pre,
                },
            )

    def handle_starttag(self, tag, attrs):
        while self.hidden and self.hidden[-1] in self.implied_by_start.get(tag, ()):
            self.hidden.pop()
        attrs = dict(attrs)
        if (
            self.hidden
            or tag in self.ignored
            or "hidden" in attrs
            or attrs.get("aria-hidden") == "true"
            or attrs.get("role") in ("navigation", "banner", "advertisement")
        ):
            if tag not in self.void:
                if len(self.hidden) >= MAX_DEPTH:
                    raise HTMLDepthExceeded
                self.hidden.append(tag)
            return
        if self.pre:
            if tag == "br":
                self.parts.append("\n")
            return
        if tag in self.headings or tag == "pre":
            self.flush()
            if tag == "pre":
                self.pre = True
            else:
                self.heading = int(tag[1])
        elif tag in self.blocks:
            self.line()
        if tag in ("ol", "ul"):
            if len(self.lists) >= MAX_DEPTH:
                raise HTMLDepthExceeded
            self.lists.append(0 if tag == "ol" else None)
        if tag == "li":
            if self.lists and self.lists[-1] is not None:
                self.lists[-1] += 1
                self.parts.append(f"{self.lists[-1]}. ")
            else:
                self.parts.append("- ")
        if tag == "tr":
            self.cells = 0
        if tag in ("td", "th"):
            if self.cells:
                self.parts.append(" | ")
            self.cells += 1

    def handle_endtag(self, tag):
        while self.hidden and self.hidden[-1] in self.optional_children.get(tag, ()):
            self.hidden.pop()
        if self.hidden:
            if tag == self.hidden[-1]:
                self.hidden.pop()
        elif self.pre:
            if tag == "pre":
                self.flush()
                self.pre = False
        elif tag in self.blocks or tag in self.headings:
            self.line()
        elif tag in ("ol", "ul") and self.lists:
            self.lists.pop()

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


class PageLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.title = ""
        self.in_title = False
        self.refresh = None
        self.navigation = []
        self.limited = False
        self.restricted = False

    def handle_data(self, data):
        if self.in_title:
            self.title = (self.title + data)[:240]

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False

    def handle_starttag(self, tag, attrs):
        if tag == "title":
            self.in_title = True
        values = dict(attrs)
        if tag == "meta" and (values.get("name") or "").lower() == "robots":
            tokens = (values.get("content") or "").lower().replace(",", " ").split()
            self.restricted |= bool(set(tokens) & {"nofollow", "none", "noindex"})
        if "nofollow" in (values.get("rel") or "").lower().split():
            return
        if tag == "meta" and (values.get("http-equiv") or "").strip().lower() == "refresh":
            match = re.fullmatch(
                r"""\s*0(?:\.0+)?\s*;\s*url\s*=\s*(["']?)([^"'\s]{1,1024})\1\s*""",
                values.get("content") or "",
                re.I,
            )
            if match and self.refresh is None:
                self.refresh = match[2]
        if tag == "link" and set((values.get("rel") or "").lower().split()) & {
            "canonical",
            "next",
            "prev",
            "contents",
            "up",
        }:
            href = values.get("href")
            if href and len(href) <= 1024:
                if len(self.navigation) < 32:
                    self.navigation.append(href)
                else:
                    self.limited = True
        if tag != "a":
            return
        href = dict(attrs).get("href")
        if href and len(href) <= 1024:
            if len(self.links) < 256:
                self.links.append(href)
            else:
                self.limited = True


def parse(kind, data):
    out = Manifest()
    if kind in ("llms", "sitemap"):
        if kind == "llms":
            links = re.findall(r"\[[^\]\n]{1,300}\]\(([^\s()]{1,1024})\)", data.decode("utf-8-sig"))
            nested = False
        else:
            from defusedxml.ElementTree import fromstring

            root = fromstring(data, forbid_dtd=True)
            tag = root.tag.split("}")[-1]
            require(tag in ("urlset", "sitemapindex"))
            nested = tag == "sitemapindex"
            links = [node.text.strip() for node in root.findall("./*/{*}loc") if node.text]
        require(links)
        return {"links": links[:2000], "limited": len(links) > 2000, "nested": nested}
    if kind == "links":
        parser = PageLinks()
        parser.feed(data.decode("utf-8-sig"))
        parser.close()
        return {
            "links": [] if parser.restricted else parser.links,
            "refresh": None if parser.restricted else parser.refresh,
            "navigation": [] if parser.restricted else parser.navigation,
            "title": " ".join(parser.title.replace("\x00", "").split()),
            "limited": parser.limited,
            "restricted": parser.restricted,
        }
    if kind in ("txt", "md"):
        lines(data, out, kind == "md")
    elif kind == "json":
        structured(data, out)
    elif kind == "html":
        parser = PageText(out)
        parser.feed(data.decode("utf-8-sig"))
        parser.close()
        parser.flush()
        if not out.blocks:
            raise EmptyHTML
    elif kind == "pdf":
        pdf(data, out)
    elif kind in ("docx", "xlsx"):
        (word if kind == "docx" else workbook)(package(data, kind), out)
    else:
        raise ValueError
    require(out.blocks)
    return out.blocks


if __name__ == "__main__":
    import resource

    resource.setrlimit(resource.RLIMIT_AS, (MEMORY, MEMORY))
    resource.setrlimit(resource.RLIMIT_CPU, (SECONDS, SECONDS))
    from pypdf.errors import PyPdfError

    try:
        blocks = parse(sys.argv[1], sys.stdin.buffer.read())
        output = json.dumps(blocks, ensure_ascii=False).encode()
        require(len(output) <= MAX_OUTPUT)
        sys.stdout.buffer.write(output)
    except HTMLDepthExceeded:
        sys.exit(3)
    except EmptyHTML:
        sys.exit(4)
    except (
        ValueError,
        KeyError,
        IndexError,
        TypeError,
        RecursionError,
        BadZipFile,
        ParseError,
        PyPdfError,
        CompressionError,
        EOFError,
    ):
        sys.exit(2)
