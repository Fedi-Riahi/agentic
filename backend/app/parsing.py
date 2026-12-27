"""Turn a PDF, DOCX or Markdown file into section-based chunks."""
import io
import re
from dataclasses import dataclass, field

import pdfplumber
from docx import Document as Docx
from docx.table import Table

MAX_CHARS = 1500
MAX_PAGES = 200
NUMBERED = re.compile(r"^(\d+(?:\.\d+)*)\.?\s+(\S.*)$")


@dataclass
class Section:
    path: str  # e.g. "Spec > 2 Requirements > 2.1 Loans"
    lines: list[str] = field(default_factory=list)


class Builder:
    def __init__(self):
        self.stack: list[tuple[int, str]] = []
        self.sections = [Section("(preamble)")]

    def heading(self, level: int, title: str):
        self.stack = [(lv, t) for lv, t in self.stack if lv < level] + [(level, title)]
        self.sections.append(Section(" > ".join(t for _, t in self.stack)))

    def text(self, line: str):
        self.sections[-1].lines.append(line)


def row(cells) -> str:
    return "| " + " | ".join(" ".join((c or "").split()) for c in cells) + " |"


def parse_markdown(data: bytes, out: Builder):
    fenced = False
    for line in data.decode("utf-8-sig").splitlines():
        if line.lstrip().startswith("```"):
            fenced = not fenced
        match = None if fenced else re.match(r"^(#{1,6})\s+(.+?)\s*#*$", line)
        if match:
            out.heading(len(match[1]), match[2])
        else:
            out.text(line)


def parse_docx(data: bytes, out: Builder):
    for block in Docx(io.BytesIO(data)).iter_inner_content():
        if isinstance(block, Table):
            for r in block.rows:
                out.text(row(c.text for c in r.cells))
            continue
        style = block.style.name if block.style else ""
        match = re.match(r"Heading (\d)", style)
        if block.text.strip() and (match or style == "Title"):
            out.heading(int(match[1]) if match else 0, block.text.strip())
        else:
            out.text(block.text)


def parse_pdf(data: bytes, out: Builder):
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        if len(pdf.pages) > MAX_PAGES:
            raise ValueError("Too many pages")
        for page in pdf.pages:
            tables = page.find_tables()
            boxes = [t.bbox for t in tables]

            def outside(obj):
                return not any(
                    x0 <= obj.get("x0", 0) <= x1 and top <= obj.get("top", 0) <= bottom
                    for x0, top, x1, bottom in boxes
                )

            # Numbered short lines are treated as headings (a heuristic).
            for line in (page.filter(outside).extract_text() or "").splitlines():
                match = NUMBERED.match(line.strip())
                if match and len(line) < 80 and not line.rstrip().endswith((".", ";", ",")):
                    out.heading(match[1].count(".") + 1, line.strip())
                else:
                    out.text(line)
            # Tables follow the page's text, so they can land under a later heading.
            for table in tables:
                for r in table.extract():
                    out.text(row(r))


PARSERS = {".md": parse_markdown, ".markdown": parse_markdown,
           ".docx": parse_docx, ".pdf": parse_pdf}


def split(text: str) -> list[str]:
    parts, current = [], ""
    for line in text.splitlines():
        while len(line) > MAX_CHARS:
            parts, current = parts + ([current] if current else []), ""
            parts.append(line[:MAX_CHARS])
            line = line[MAX_CHARS:]
        if current and len(current) + len(line) + 1 > MAX_CHARS:
            parts.append(current)
            current = ""
        current = f"{current}\n{line}" if current else line
    return parts + [current] if current else parts


def chunk_file(suffix: str, data: bytes) -> list[tuple[str, str]]:
    out = Builder()
    PARSERS[suffix](data, out)
    return [
        (s.path, part)
        for s in out.sections
        if (text := "\n".join(s.lines).strip())
        for part in split(text)
    ]
