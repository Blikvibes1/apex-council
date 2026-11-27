"""
Prettier pure-Python PDF writer for Apex Council reports.
Headers, footers, page numbers, section emphasis — no external deps.
"""

from pathlib import Path
from datetime import datetime
from typing import List, Union, Tuple
import re


def _escape_pdf(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _wrap(text: str, width: int = 88) -> List[str]:
    lines = []
    for paragraph in text.splitlines():
        paragraph = paragraph.rstrip()
        if not paragraph:
            lines.append("")
            continue
        while len(paragraph) > width:
            cut = paragraph.rfind(" ", 0, width)
            if cut < 16:
                cut = width
            lines.append(paragraph[:cut])
            paragraph = paragraph[cut:].lstrip()
        lines.append(paragraph)
    return lines


def markdown_to_blocks(md: str) -> List[Tuple[str, str]]:
    """
    Returns list of (kind, text) where kind in:
    title, h1, h2, body, bullet, blank
    """
    blocks: List[Tuple[str, str]] = []
    for line in md.splitlines():
        raw = line.rstrip()
        if not raw.strip():
            blocks.append(("blank", ""))
            continue
        m = re.match(r"^(#{1,6})\s+(.*)", raw)
        if m:
            level = len(m.group(1))
            title = re.sub(r"\*\*(.+?)\*\*", r"\1", m.group(2)).strip()
            if level == 1:
                blocks.append(("h1", title))
            else:
                blocks.append(("h2", title))
            continue
        line = re.sub(r"\*\*(.+?)\*\*", r"\1", raw)
        line = re.sub(r"\*(.+?)\*", r"\1", line)
        line = re.sub(r"`(.+?)`", r"\1", line)
        if line.strip().startswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if all(set(c) <= set("-: ") for c in cells):
                continue
            blocks.append(("body", "  ·  ".join(cells)))
            continue
        if re.match(r"^[-*•]\s+", line.strip()):
            blocks.append(("bullet", re.sub(r"^[-*•]\s+", "", line.strip())))
            continue
        blocks.append(("body", line))
    return blocks


def write_pdf(text: str, path: Union[str, Path], title: str = "Apex Council Report") -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    blocks = markdown_to_blocks(text)
    # Expand wraps
    items: List[Tuple[str, str]] = []
    for kind, content in blocks:
        if kind in ("body", "bullet"):
            wrapped = _wrap(content, 90 if kind == "body" else 86)
            for i, w in enumerate(wrapped):
                items.append((kind if i == 0 else "body", w))
        else:
            items.append((kind, content))

    page_width, page_height = 612, 792  # Letter
    margin_left, margin_right = 54, 54
    margin_top = 720
    margin_bottom = 54
    line_h = 13
    usable = margin_top - margin_bottom

    # Paginate with different heights per block type
    pages: List[List[Tuple[str, str]]] = []
    current: List[Tuple[str, str]] = []
    y_used = 0

    def flush():
        nonlocal current, y_used
        if current:
            pages.append(current)
        current = []
        y_used = 0

    for kind, content in items:
        h = line_h
        if kind == "h1":
            h = 22
        elif kind == "h2":
            h = 18
        elif kind == "blank":
            h = 8
        if y_used + h > usable and current:
            flush()
        current.append((kind, content))
        y_used += h
    flush()
    if not pages:
        pages = [[("body", "")]]

    objects: List[bytes] = []

    def add_obj(content: str) -> int:
        objects.append(content.encode("latin-1", errors="replace"))
        return len(objects)

    add_obj("<< /Type /Catalog /Pages 2 0 R >>")
    objects.append(b"")  # placeholder pages node (obj 2)

    font_reg = add_obj("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    font_bold = add_obj("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>")

    page_ids = []
    date_str = datetime.now().strftime("%Y-%m-%d")
    total_pages = len(pages)

    for page_idx, page_items in enumerate(pages):
        parts = ["BT"]
        # header
        parts += [
            f"/F2 9 Tf",
            f"1 0 0 1 {margin_left} 760 Tm",
            f"({_escape_pdf('Apex Council')}) Tj",
            f"/F1 8 Tf",
            f"1 0 0 1 {page_width - margin_right - 80} 760 Tm",
            f"({_escape_pdf(date_str)}) Tj",
        ]
        # thin line under header approximated by underscore text
        parts += [
            f"/F1 8 Tf",
            f"1 0 0 1 {margin_left} 748 Tm",
            f"({_escape_pdf('─' * 70)}) Tj",
        ]

        y = margin_top
        for kind, content in page_items:
            safe = _escape_pdf(content)
            if kind == "h1":
                y -= 6
                parts += [f"/F2 14 Tf", f"1 0 0 1 {margin_left} {y} Tm", f"({safe}) Tj"]
                y -= 18
            elif kind == "h2":
                y -= 4
                parts += [f"/F2 11 Tf", f"1 0 0 1 {margin_left} {y} Tm", f"({safe}) Tj"]
                y -= 15
            elif kind == "blank":
                y -= 8
            elif kind == "bullet":
                parts += [
                    f"/F1 10 Tf",
                    f"1 0 0 1 {margin_left} {y} Tm",
                    f"({_escape_pdf('• ' + content)}) Tj",
                ]
                y -= line_h
            else:
                parts += [f"/F1 10 Tf", f"1 0 0 1 {margin_left} {y} Tm", f"({safe}) Tj"]
                y -= line_h

        # footer page number
        footer = f"Page {page_idx + 1} of {total_pages}"
        parts += [
            f"/F1 8 Tf",
            f"1 0 0 1 {page_width/2 - 30} 36 Tm",
            f"({_escape_pdf(footer)}) Tj",
            "ET",
        ]
        stream = "\n".join(parts)
        stream_bytes = stream.encode("latin-1", errors="replace")
        content_id = add_obj(f"<< /Length {len(stream_bytes)} >>\nstream\n{stream}\nendstream")
        page_id = add_obj(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {page_width} {page_height}] "
            f"/Contents {content_id} 0 R /Resources << /Font << /F1 {font_reg} 0 R /F2 {font_bold} 0 R >> >> >>"
        )
        page_ids.append(page_id)

    kids = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects[1] = f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>".encode("latin-1")

    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for i, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out.extend(f"{i} 0 obj\n".encode("latin-1"))
        out.extend(obj)
        out.extend(b"\nendobj\n")
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objects)+1}\n".encode("latin-1"))
    out.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("latin-1"))
    out.extend(
        f"trailer\n<< /Size {len(objects)+1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("latin-1")
    )
    path.write_bytes(bytes(out))
    return path
