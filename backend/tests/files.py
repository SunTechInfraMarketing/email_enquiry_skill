"""Makes small test files. All content is invented."""
import io
import zipfile

SOIL = ["Geotechnical investigation report", "Borehole BH-1, depth 15 m", "SPT N value at 3.0 m: 12", "Ground water table at 2.5 m", "Safe bearing capacity 18 t/m2"]
BOQ = [["Sr No", "Description", "Unit", "Qty", "Rate", "Amount"], [1, "Bored piling 600 mm dia, 20 m depth", "RMT", 2400, None, None], [2, "Pile cap concrete M30", "CUM", 120, None, None]]


def pdf(pages: list[list[str] | None]) -> bytes:
    """A PDF with one list of lines per page. None makes a page with a drawing and no text. "|" separates table columns."""
    objects = ["<< /Type /Catalog /Pages 2 0 R >>", "", "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    kids = []
    for lines in pages:
        if lines is None:
            stream = "10 10 200 200 re S"
        else:
            out = []
            for n, line in enumerate(lines):
                for column, cell in enumerate(line.split("|")):
                    safe = cell.strip().replace("\\", r"\\").replace("(", r"\(").replace(")", r"\)")
                    out.append(f"BT /F1 10 Tf {50 + 180 * column} {780 - 16 * n} Td ({safe}) Tj ET")
            stream = "\n".join(out)
        objects.append(f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream")
        objects.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents {len(objects)} 0 R /Resources << /Font << /F1 3 0 R >> >> >>")
        kids.append(f"{len(objects)} 0 R")
    objects[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(kids)} >>"
    out, at = b"%PDF-1.4\n", []
    for n, o in enumerate(objects, 1):
        at.append(len(out))
        out += f"{n} 0 obj\n{o}\nendobj\n".encode("latin-1")
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode() + b"".join(f"{a:010} 00000 n \n".encode() for a in at)
    return out + f"trailer << /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF".encode()


def xlsx(sheets: dict[str, list[list]], hidden=(), formats=None) -> bytes:
    import openpyxl
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for name, rows in sheets.items():
        ws = wb.create_sheet(name)
        for r in rows:
            ws.append(r)
        if name in hidden:
            ws.sheet_state = "hidden"
        for ref, f in (formats or {}).items():
            ws[ref].number_format = f
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def docx(paragraphs: list[str], table: list[list[str]] | None = None) -> bytes:
    import docx as d
    doc = d.Document()
    for p in paragraphs:
        doc.add_paragraph(p)
    if table:
        t = doc.add_table(rows=0, cols=len(table[0]))
        for r in table:
            for c, v in zip(t.add_row().cells, r):
                c.text = v
    b = io.BytesIO()
    doc.save(b)
    return b.getvalue()


def edit_zip(data: bytes, change: dict[str, bytes]) -> bytes:
    """Replaces or adds parts of an Office file."""
    b = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as old, zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as new:
        for i in old.infolist():
            if i.filename not in change:
                new.writestr(i, old.read(i.filename))
        for k, v in change.items():
            new.writestr(k, v)
    return b.getvalue()


PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 200
