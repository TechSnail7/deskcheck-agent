"""Local attachment readers and file writers. No user-supplied filesystem paths."""

import base64
import html
import io
import json
import re
import sys
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path

MAX_FILE = 8 * 1024 * 1024
TEXT = {"txt", "md", "csv", "json", "html", "py", "js", "css", "xml", "log", "sql", "ts"}
IMAGES = {"png", "jpg", "jpeg", "webp"}
OUTPUTS = {"txt", "md", "csv", "json", "pdf", "docx"}


@dataclass(frozen=True)
class Attachment:
    name: str
    data: bytes

    @property
    def ext(self):
        return self.name.rsplit(".", 1)[-1].lower()


def attachment(value):
    if not isinstance(value, dict) or set(value) != {"name", "base64"}:
        raise ValueError("Choose a single file.")
    name, raw = value["name"], value["base64"]
    if (not isinstance(name, str) or not name.isprintable() or len(name) > 180
            or not re.fullmatch(r'[^/\\:]+\.[A-Za-z0-9]+', name)
            or not isinstance(raw, str) or len(raw) > ((MAX_FILE + 2) // 3) * 4):
        raise ValueError("Use a simple filename and a file of up to 8 MB.")
    item = Attachment(name, base64.b64decode(raw, validate=True))
    if not 0 < len(item.data) <= MAX_FILE:
        raise ValueError("Choose a nonempty file up to 8 MB.")
    if item.ext not in TEXT | IMAGES | {"docx", "pdf"}:
        raise ValueError("Attach a DOCX, PDF, text, code, data or image file. Save older .doc files as .docx first.")
    return item


def validate_word(data):
    """Reject active content and remote resources before parsing or opening in Word."""
    from lxml import etree
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        entries = archive.infolist()
        if (len(entries) > 1500 or sum(e.file_size for e in entries) > 48 * 1024**2
                or len({e.filename.lower() for e in entries}) != len(entries)
                or "word/document.xml" not in archive.namelist()):
            raise ValueError("Invalid or oversized Word document.")
        for entry in entries:
            name = entry.filename.lower()
            if (entry.flag_bits & 1 or "\\" in name or ".." in name.split("/")
                    or name.startswith("/") or name.endswith(".bin")
                    or any(p in name for p in ("activex/", "embeddings/", "vbaproject", "altchunk"))):
                raise ValueError("Protected or embedded Word content isn't supported.")
            if not name.endswith((".xml", ".rels")):
                continue
            root = etree.fromstring(archive.read(entry), etree.XMLParser(
                resolve_entities=False, load_dtd=False, no_network=True))
            if root.getroottree().docinfo.doctype:
                raise ValueError("Document type declarations aren't supported.")
            fields = []
            for node in root.iter():
                if not isinstance(node.tag, str):
                    continue
                tag = etree.QName(node).localname
                if tag == "Relationship":
                    target = node.get("Target", "")
                    external = node.get("TargetMode", "").lower() == "external"
                    if (external or ":" in target or target.startswith(("//", "\\"))) and not (
                            node.get("Type", "").endswith("/hyperlink")
                            and re.match(r"^(https?://|mailto:)", target, re.I)):
                        raise ValueError("Remove linked external resources before converting.")
                if tag in {"instrText", "fldSimple", "delInstrText"}:
                    fields.append((node.text or "") + "".join(node.attrib.values()))
                if tag in {"altChunk", "object", "control", "attachedTemplate"}:
                    raise ValueError("Embedded Word objects and templates aren't supported.")
                if "macroenabled" in node.get("ContentType", "").lower():
                    raise ValueError("Macro-enabled files aren't supported.")
            if re.search(r"DDE|INCLUDE|LINK |DATABASE|MACROBUTTON|AUTOTEXT", "".join(fields), re.I):
                raise ValueError("Remove active or linked Word fields before converting.")


def word_pdf(data):
    """Use a fresh Word instance for layout fidelity on Windows, if installed."""
    if sys.platform != "win32":
        return None
    import pythoncom
    from win32com.client import DispatchEx
    pythoncom.CoInitialize()
    try:
        try:
            word = DispatchEx("Word.Application")
        except pythoncom.com_error:
            return None
        try:
            word.Visible = False
            word.DisplayAlerts = 0
            word.AutomationSecurity = 3
            with tempfile.TemporaryDirectory() as tmp:
                source = Path(tmp) / "input.docx"
                target = Path(tmp) / "result.pdf"
                source.write_bytes(data)
                doc = word.Documents.Open(str(source), ConfirmConversions=False,
                                          ReadOnly=True, AddToRecentFiles=False, Visible=False)
                try:
                    doc.ExportAsFixedFormat(str(target), 17)
                    return target.read_bytes()
                finally:
                    doc.Close(False)
        finally:
            word.Quit(False)
    finally:
        pythoncom.CoUninitialize()


def extract(item):
    if item.ext in TEXT:
        result = item.data.decode("utf-8-sig")
    elif item.ext == "docx":
        import docx
        validate_word(item.data)
        document = docx.Document(io.BytesIO(item.data))
        lines = []
        for block in document.iter_inner_content():
            if isinstance(block, docx.table.Table):
                for row in block.rows:
                    lines.append("\t".join(cell.text for cell in row.cells))
            else:
                lines.append(block.text)
        result = "\n".join(lines)
    elif item.ext == "pdf":
        import pymupdf
        with pymupdf.open(stream=item.data, filetype="pdf") as document:
            if document.needs_pass or len(document) > 250:
                raise ValueError("Choose an unlocked PDF of up to 250 pages.")
            lines = []
            size = 0
            for page in document:
                line = page.get_text()
                size += len(line)
                if size > 500000:
                    raise ValueError("The PDF contains too much text. Split it into smaller parts.")
                lines.append(line)
            result = "\n".join(lines)
    else:
        raise ValueError("Images can be converted locally. Text recognition isn't available.")
    if not result.strip() or "\0" in result:
        raise ValueError("No readable text found. Scanned documents need OCR first.")
    return result


def render_text(text, ext):
    if ext == "json":
        json.loads(text)
    if ext in TEXT:
        return text.encode()
    if len(text) > 300000:
        raise ValueError("Split this document into smaller sections before exporting.")
    out = io.BytesIO()
    if ext == "docx":
        import docx
        document = docx.Document()
        for line in text.splitlines():
            match = re.match(r"^(#{1,3}) (.+)", line)
            if match:
                document.add_heading(match[2], len(match[1]))
            elif line.startswith(("- ", "* ")):
                document.add_paragraph(line[2:], "List Bullet")
            else:
                document.add_paragraph(line)
        document.save(out)
    elif ext == "pdf":
        import pymupdf
        body = html.escape(text).replace("\n", "<br>")
        story = pymupdf.Story(html="<body>" + body + "</body>",
                              user_css="body { font-family: sans-serif; line-height: 1.45; }")
        page = pymupdf.paper_rect("a4")
        with pymupdf.DocumentWriter(out) as writer:
            more = True
            for _ in range(250):
                device = writer.begin_page(page)
                more, _ = story.place(page + (48, 48, -48, -48))
                story.draw(device)
                writer.end_page()
                if not more:
                    break
            if more:
                raise ValueError("The PDF would exceed 250 pages.")
    else:
        raise ValueError("Unsupported output format.")
    return out.getvalue()


def convert(item, ext):
    if item.ext == "docx" and ext == "pdf":
        validate_word(item.data)
        native = word_pdf(item.data)
        if native:
            return native, "Exported locally with Microsoft Word."
    if item.ext in IMAGES and ext in IMAGES | {"pdf"}:
        from PIL import Image, ImageOps
        with Image.open(io.BytesIO(item.data), formats=["JPEG", "PNG", "WEBP"]) as image:
            if image.width * image.height > 20000000 or getattr(image, "is_animated", False):
                raise ValueError("Choose a still image up to 20 megapixels.")
            output = io.BytesIO()
            ImageOps.exif_transpose(image).convert("RGB").save(
                output, "JPEG" if ext in {"jpg", "jpeg"} else ext.upper(), quality=94)
            return output.getvalue(), "Converted locally as a still RGB image."
    if ext not in {"pdf", "txt", "md", "docx"}:
        raise ValueError("Choose a document output, or describe how to transform the data.")
    return render_text(extract(item), ext), "Text-based conversion. Layout, styling and images may change."


def process(function, *args):
    """Avoid exposing parser messages, file contents or system paths in errors."""
    try:
        return function(*args)
    except ImportError:
        raise ValueError("Install the document dependencies from requirements.txt first.") from None
    except Exception as error:
        if type(error) is ValueError:
            raise
        raise ValueError("Couldn't process this file. Check its format, encoding and permissions.") from None
