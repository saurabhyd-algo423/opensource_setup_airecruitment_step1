# Docling based resume parser: handles ONE resume at a time
# Drop-in replacement for the old Azure Document Intelligence module.
# Same public functions: extract_text_from_document_async, extract_text_from_pdf_async
# All outputs (.md, .txt, .json, _validation.json) are saved on the local machine.
#
# Resume cases handled:
#   1. Normal text PDFs (Word, LaTeX, Canva, Google Docs exports)
#   2. Scanned PDFs (full page is a photo)            -> OCR
#   3. Text drawn as shapes (Print to PDF, WPS)       -> OCR, full-page OCR retry
#   4. Broken fonts / unmapped glyphs                 -> replace_broken_text_layer + clean-up
#   5. Two-column layouts                             -> layout model + rule separators
#   6. Contact details in page header/footer          -> FURNITURE layer exported
#   7. Text inside pictures/graphics (Canva)          -> traverse_pictures=True
#   8. Email / LinkedIn / GitHub only inside a link   -> "Links" section added
#   9. Ligatures (fi, fl, ff), "EducaƟon", icon junk  -> text clean-up
#  10. Anything the layout model drops                -> compared with the PDF text
#                                                       layer, missing lines added
#  11. Very large / stuck files                       -> timeout, page and size limits
#  12. .doc files                                     -> LibreOffice to .docx first

from docling.document_converter import DocumentConverter, PdfFormatOption
from docling.datamodel.base_models import DocumentStream, InputFormat, ConversionStatus
from docling.datamodel.pipeline_options import (
    PdfPipelineOptions,
    TableFormerMode,
    OcrAutoOptions,
)
from docling.datamodel.accelerator_options import AcceleratorOptions, AcceleratorDevice
from docling_core.types.doc import ContentLayer
import pypdfium2 as pdfium            # already installed with Docling
import pypdfium2.raw as pdfium_c
import asyncio
import ctypes
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import traceback
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Optional
from urllib.parse import unquote
from models.resume_schema import Resume


# ==================================================
# SETTINGS
# ==================================================

# Supported file formats (.doc is converted to .docx with LibreOffice first)
SUPPORTED_FORMATS = ['.pdf', '.docx', '.doc']

# Save outputs for each resume on the local machine
SAVE_OUTPUTS = True
# SAVE_ORIGINAL_FILE = False

# Local output folder.
# Default: "resume_batch2/output" next to this script (same place every time,
# no matter which folder you run the app from).
# To change it, set the env variable DOCLING_OUTPUT_FOLDER, for example:
#   Windows : set DOCLING_OUTPUT_FOLDER=D:\resumes\output
#   Mac/Linux: export DOCLING_OUTPUT_FOLDER=/home/me/resumes/output
_DEFAULT_OUTPUT = Path(__file__).resolve().parent / "resume_batch2" / "output"
OUTPUT_FOLDER = Path(os.getenv("DOCLING_OUTPUT_FOLDER", str(_DEFAULT_OUTPUT))).expanduser().resolve()

# False = if a file with the same name was already saved, add a time stamp
#         to the new name so old outputs are not lost.
# True  = always overwrite old outputs with the same name.
OVERWRITE_OUTPUTS = False

# Also keep a copy of the original uploaded resume in the output folder
SAVE_ORIGINAL_FILE = True

# Limits (a resume is short, anything bigger is not a resume)
MAX_PAGES = 30
MAX_FILE_SIZE_BYTES = 20 * 1024 * 1024        # 20 MB
DOCUMENT_TIMEOUT_SECONDS = 180                 # per conversion attempt
CPU_THREADS = int(os.getenv("DOCLING_THREADS", str(min(8, os.cpu_count() or 4))))

# Quality checks
MIN_WORDS_PER_PAGE = 40        # fewer words than this -> retry with full-page OCR
MIN_COVERAGE = 0.85            # below this share of PDF words -> retry with full-page OCR
ADD_MISSING_LINES = True       # add PDF text lines that Docling dropped
ADD_LINKS_SECTION = True       # add hyperlinks hidden behind text / icons

if SAVE_OUTPUTS:
    OUTPUT_FOLDER.mkdir(parents=True, exist_ok=True)
    print(f"[DOCLING] Outputs will be saved in: {OUTPUT_FOLDER}")


# ==================================================
# DOCLING CONVERTER
# ==================================================

# Header/footer text (FURNITURE) is kept: many resumes put name, email and
# phone in the page header.
_RESUME_LAYERS = {ContentLayer.BODY, ContentLayer.FURNITURE}


def _build_pdf_options(full_page_ocr: bool) -> PdfPipelineOptions:
    opts = PdfPipelineOptions(
        do_ocr=True,
        ocr_options=OcrAutoOptions(
    force_full_page_ocr=full_page_ocr,
            replace_broken_text_layer=True,   # bad fonts -> OCR that page
        ),
        do_table_structure=True,
        extract_form_fields=True,             # fillable PDF resumes
        use_reading_order_separators=True,    # two-column resumes with divider lines
        generate_picture_images=False,
        generate_page_images=False,
        do_code_enrichment=False,
        do_formula_enrichment=False,
        document_timeout=DOCUMENT_TIMEOUT_SECONDS,
        accelerator_options=AcceleratorOptions(
            device=AcceleratorDevice.AUTO, num_threads=CPU_THREADS
        ),
    )
    opts.table_structure_options.mode = TableFormerMode.ACCURATE
    opts.table_structure_options.do_cell_matching = True
    return opts


def _build_converter(full_page_ocr: bool) -> DocumentConverter:
    return DocumentConverter(
        format_options={
            InputFormat.PDF: PdfFormatOption(pipeline_options=_build_pdf_options(full_page_ocr))
        }
    )


# Create once and reuse (loading models is slow)
converter = _build_converter(full_page_ocr=False)

# Second converter (full-page OCR) is created only the first time it is needed
_ocr_converter: Optional[DocumentConverter] = None

# Makes sure only one resume is converted at a time
_convert_lock = threading.Lock()

# Makes sure two saves do not pick the same output name at the same time
_save_lock = threading.Lock()


class ParsingError(RuntimeError):
    """Raised when text extraction fails for a given file."""
    pass


# ==================================================
# .DOC TO .DOCX (Docling does not read old .doc files)
# ==================================================

def _find_soffice() -> Optional[str]:
    """Locate LibreOffice binary across common install paths."""
    for candidate in ["soffice", "libreoffice"]:
        path = shutil.which(candidate)
        if path:
            return path

    common_paths = [
        "/usr/bin/soffice",
        "/usr/bin/libreoffice",
        "/Applications/LibreOffice.app/Contents/MacOS/soffice",
        r"C:\Program Files\LibreOffice\program\soffice.exe",
        r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
    ]

    for path in common_paths:
        if os.path.exists(path):
            return path

    return None


def _convert_doc_to_docx(doc_path: str, output_dir: str) -> Optional[str]:
    """Convert legacy .doc to .docx using LibreOffice headless."""
    soffice = _find_soffice()
    if not soffice:
        print("[DOCLING] LibreOffice not found, cannot convert .doc")
        return None

    # Own profile folder, so it works even when LibreOffice is already open
    profile_dir = Path(output_dir) / "lo_profile"
    cmd = [
        soffice, "--headless", "--norestore",
        f"-env:UserInstallation={profile_dir.as_uri()}",
        "--convert-to", "docx",
        "--outdir", output_dir,
        doc_path
    ]

    print("[DOCLING] Converting .doc to .docx")
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
        if result.returncode != 0:
            print(f"[DOCLING] LibreOffice conversion failed: {result.stderr.strip()}")
            return None

        stem = Path(doc_path).stem
        converted = Path(output_dir) / f"{stem}.docx"
        if converted.exists():
            return str(converted)

        matches = list(Path(output_dir).glob(f"{stem}*.docx"))
        return str(matches[0]) if matches else None

    except subprocess.TimeoutExpired:
        print("[DOCLING] LibreOffice conversion timed out")
        return None
    except Exception as e:
        print(f"[DOCLING] Error during .doc conversion: {str(e)}")
        return None


# ==================================================
# TEXT CLEAN-UP (ligatures, broken glyphs, icon fonts)
# ==================================================

_GLYPH_RE = re.compile(r"GLYPH<[^>]*>")                    # unmapped glyph from the parser
_LIGATURES = {
    "\ufb00": "ff", "\ufb01": "fi", "\ufb02": "fl", "\ufb03": "ffi", "\ufb04": "ffl",
    "\ufb05": "st", "\ufb06": "st",
    "\u019f": "ti",                                          # Calibri "ti" -> "Ɵ" (EducaƟon)
}
_ZERO_WIDTH_RE = re.compile(r"[\u200b\u200c\u200d\u2060\ufeff\u00ad]")
_SPACES = {
    "\u00a0": " ", "\u2007": " ", "\u202f": " ", "\u2009": " ",
    "\u2011": "-", "\u2010": "-", "\ufffe": "-",
}
# Wingdings / Symbol bullets stored in the private-use area
_PUA_BULLETS = {"\uf0b7", "\uf0a7", "\uf06c", "\uf0fc", "\uf0a8", "\uf0d8", "\uf076", "\uf06e", "\uf0e0"}
# Single Latin-1 letters standing alone between contact items are icon-font
# glyphs (LaTeX fontawesome): "9970770373 ï omkar@gmail.com"
_LONE_ICON_RE = re.compile(r"(?:(?<=\s)|^)[\u00a1-\u00ff](?=\s|$)", re.M)
_KEEP_LONE = set("·°±×÷²³¹¼½¾")


def _clean_text(text: str) -> str:
    if not text:
        return text
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = _GLYPH_RE.sub(" ", text)
    out = []
    for ch in text:
        if ch in _LIGATURES:
            out.append(_LIGATURES[ch])
        elif ch in _SPACES:
            out.append(_SPACES[ch])
        elif ch in _PUA_BULLETS:
            out.append("•")
        elif "\ue000" <= ch <= "\uf8ff":       # other private-use icons
            out.append(" ")
        elif "\x80" <= ch <= "\x9f":           # control-char icons
            out.append(" | ")
        else:
            out.append(ch)
    text = _ZERO_WIDTH_RE.sub("", "".join(out))
    text = _LONE_ICON_RE.sub(lambda m: m.group(0) if m.group(0) in _KEEP_LONE else "|", text)
    # Font Awesome icon names that Docling writes as text: "/envelope", "/phone-alt"
    text = _ICON_NAME_RE.sub("", text)
    # Emails broken by a line wrap or a space: "name@gmail. com", "name @gmail.com"
    text = _EMAIL_GAP_RE.sub(r"\1@\2.\3", text)
    return text


_ICON_NAMES = (
    "envelope|envelope-open|envelope-square|square-envelope|mail|at|"
    "phone|phone-alt|phone-square|phone-square-alt|square-phone|mobile|mobile-alt|mobile-screen|whatsapp|"
    "map-marker|map-marker-alt|map-pin|location-dot|location-arrow|location-pin|home|house|"
    "linkedin|linkedin-in|square-linkedin|github|github-alt|github-square|square-github|gitlab|"
    "globe|link|external-link|external-link-alt|arrow-up-right-from-square|"
    "twitter|x-twitter|instagram|youtube|medium|kaggle|stack-overflow|hackerrank|"
    "user|id-card|id-badge|address-card|orcid|calendar|calendar-alt|briefcase|graduation-cap|laptop-code|code"
)
_ICON_NAME_RE = re.compile(rf"(?<![\w:/.])/(?:{_ICON_NAMES})(?![\w/.-])")


_EMAIL_GAP_RE = re.compile(
    r"([A-Za-z0-9._%+-]+)\s?@\s?([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*)\.\s+(com|in|org|net|co|edu|ac\.in|co\.in|io|ai|me|dev)\b"
)


# ==================================================
# REFERENCE TEXT + LINKS (to check Docling did not miss anything)
# ==================================================

def _pdf_links_and_text(pdf_bytes: bytes):
    """Read hyperlinks and the raw text layer of a PDF with pdfium."""
    links, pages_text = [], []
    pdf = pdfium.PdfDocument(pdf_bytes)
    try:
        for i in range(len(pdf)):
            page = pdf[i]
            textpage = page.get_textpage()
            pages_text.append(textpage.get_text_range())
            pos = ctypes.c_int(0)
            link = pdfium_c.FPDF_LINK()
            while pdfium_c.FPDFLink_Enumerate(page.raw, ctypes.byref(pos), ctypes.byref(link)):
                action = pdfium_c.FPDFLink_GetAction(link)
                if not action:
                    continue
                n = pdfium_c.FPDFAction_GetURIPath(pdf.raw, action, None, 0)
                if n <= 1:
                    continue
                buf = ctypes.create_string_buffer(n)
                pdfium_c.FPDFAction_GetURIPath(pdf.raw, action, buf, n)
                uri = buf.value.decode("utf-8", "ignore").strip()
                if uri:
                    links.append(uri)
            textpage.close()
            page.close()
    finally:
        pdf.close()
    return links, pages_text


_DOCX_TEXT_PARTS = re.compile(r"word/(document|header\d*|footer\d*|footnotes|endnotes)\.xml$")


def _docx_links_and_text(docx_bytes: bytes):
    """Read hyperlinks and all text (body, headers, footers, text boxes) of a .docx."""
    links, texts = [], []
    with zipfile.ZipFile(io.BytesIO(docx_bytes)) as z:
        for name in z.namelist():
            if name.endswith(".rels") and name.startswith("word/"):
                rels = z.read(name).decode("utf-8", "ignore")
                links += re.findall(r'Target="([^"]+)"[^>]*TargetMode="External"', rels)
                links += re.findall(r'TargetMode="External"[^>]*Target="([^"]+)"', rels)
            elif _DOCX_TEXT_PARTS.search(name):
                xml = z.read(name).decode("utf-8", "ignore")
                for para in re.findall(r"<w:p[ >].*?</w:p>", xml, flags=re.S):
                    line = "".join(re.findall(r"<w:t[^>]*>([^<]*)</w:t>", para))
                    if line.strip():
                        texts.append(line)
    return links, ["\n".join(texts)]


def _normalize_link(uri: str) -> Optional[str]:
    uri = unquote(uri).strip().strip(".")
    low = uri.lower()
    if low.startswith("mailto:"):
        uri = re.sub(r"\s+", "", uri[7:].split("?")[0])
        low = uri.lower()
    if low.startswith("tel:"):
        return uri[4:].strip() or None
    # template placeholders left by resume builders
    if "example.com" in low or "youremail" in low or low in ("#", ""):
        return None
    if low.startswith(("file:", "javascript:")):
        return None
    return uri


_WORD_RE = re.compile(r"[a-z0-9]+")


def _words(text: str) -> list:
    return [w for w in _WORD_RE.findall(text.lower()) if len(w) >= 2]


def _coverage(reference_text: str, output_text: str) -> float:
    ref = set(_words(reference_text))
    if not ref:
        return 1.0
    out = set(_words(output_text))
    return len(ref & out) / len(ref)


def _missing_lines(reference_text: str, output_text: str) -> list:
    """PDF text lines that have at least one real word missing from the Docling output."""
    out = set(_words(output_text))
    missing, seen = [], set()
    for line in reference_text.splitlines():
        line = line.strip()
        words = _words(line)
        if not words:
            continue
        lost = [w for w in words if w not in out and len(w) >= 3]
        if lost and line not in seen:
            seen.add(line)
            missing.append(line)
    return missing


# ==================================================
# EXTRACTION VALIDATION FUNCTION
# ==================================================

def validate_document_extraction(text: str) -> dict:
    lower = text.lower()

    checks = {
        "Content Present": bool(text.strip()),
        "Minimum Content": len(text.split()) >= 10,
        "Email": bool(
            re.search(
                r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}",
                text
            )
        ),
        "Links": bool(
            re.search(r"https?://|www\.", text, re.IGNORECASE)
        ),
    }

    print("\nDocument Extraction Validation:")
    for field, found in checks.items():
        print(f"{field:<22}: {'FOUND' if found else 'NOT DETECTED'}")

    return checks


# ==================================================
# SAVE OUTPUT FILES ON LOCAL MACHINE
# ==================================================

def _safe_stem(filename: str) -> str:
    """Make a safe file name (no folders, no strange characters)."""
    stem = os.path.splitext(os.path.basename(filename))[0]
    stem = re.sub(r"[^\w\-. ]", "_", stem).strip(" .")
    return stem or "resume"


def _pick_output_stem(filename: str) -> str:
    """
    Pick the base name for this resume's outputs.
    If OVERWRITE_OUTPUTS is False and a .md with this name already exists,
    add a time stamp so old outputs are kept.
    """
    stem = _safe_stem(filename)
    if OVERWRITE_OUTPUTS:
        return stem

    if not (OUTPUT_FOLDER / f"{stem}.md").exists():
        return stem

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    return f"{stem}_{stamp}"


def _save_outputs(filename: str, markdown: str, plain_text: str, document,
                  original_bytes: bytes, report: dict) -> None:
    """Save markdown, plain text, raw json, validation report and original file."""

    with _save_lock:
        out_stem = _pick_output_stem(filename)

        # Reserve the name right away so a parallel save cannot take it
        markdown_output_path = OUTPUT_FOLDER / f"{out_stem}.md"
        markdown_output_path.write_text(markdown, encoding="utf-8")

    print(f"Markdown saved: {markdown_output_path}")

    # Plain text (no markdown symbols), handy for quick reading
    text_output_path = OUTPUT_FOLDER / f"{out_stem}.txt"
    text_output_path.write_text(plain_text, encoding="utf-8")
    print(f"Text saved: {text_output_path}")

    # Raw Docling JSON
    if document is not None:
        json_output_path = OUTPUT_FOLDER / f"{out_stem}.json"
        with open(json_output_path, "w", encoding="utf-8") as f:
            json.dump(document.export_to_dict(), f, indent=2, ensure_ascii=False)
        print(f"JSON saved: {json_output_path}")

    # Copy of the original resume
    original_ext = os.path.splitext(filename)[1].lower()
    if SAVE_ORIGINAL_FILE and original_bytes:
        original_output_path = OUTPUT_FOLDER / f"{out_stem}_original{original_ext}"
        original_output_path.write_bytes(original_bytes)
        print(f"Original saved: {original_output_path}")

    # Statistics + validation
    total_characters = len(markdown)
    total_words = len(markdown.split())
    total_lines = len(markdown.splitlines())

    print("\nExtraction Statistics:")
    print(f"Characters : {total_characters}")
    print(f"Words      : {total_words}")
    print(f"Lines      : {total_lines}")
    print(f"Coverage   : {report.get('coverage')}")

    validation_result = validate_document_extraction(markdown)

    validation_output_path = OUTPUT_FOLDER / f"{out_stem}_validation.json"
    validation_report = {
        "file_name": os.path.basename(filename),
        "processed_at": datetime.now().isoformat(timespec="seconds"),
        "output_folder": str(OUTPUT_FOLDER),
        "total_characters": total_characters,
        "total_words": total_words,
        "total_lines": total_lines,
        **report,
        "validation": validation_result
    }
    with open(validation_output_path, "w", encoding="utf-8") as f:
        json.dump(validation_report, f, indent=2, ensure_ascii=False)
    print(f"Validation saved: {validation_output_path}")


# ==================================================
# CORE: CONVERT ONE RESUME WITH DOCLING
# ==================================================

def _run_docling(conv: DocumentConverter, file_bytes: bytes, source_name: str):
    """One Docling run. Returns (document, markdown, plain_text, status, errors)."""
    source = DocumentStream(name=source_name, stream=io.BytesIO(file_bytes))
    with _convert_lock:
        result = conv.convert(
            source,
            raises_on_error=False,
            max_num_pages=MAX_PAGES,
            max_file_size=MAX_FILE_SIZE_BYTES,
        )

    errors = [str(getattr(e, "error_message", e)) for e in (result.errors or [])]
    if result.status not in (ConversionStatus.SUCCESS, ConversionStatus.PARTIAL_SUCCESS) \
            or result.document is None:
        return None, "", "", result.status.value, errors

    document = result.document
    markdown = document.export_to_markdown(
        escape_html=False,              # & stays &
        escape_underscores=False,       # no "\\_" in john_doe@x.com
        included_content_layers=_RESUME_LAYERS,
        traverse_pictures=True,         # text inside graphics (Canva) is kept
        image_placeholder="",           # no "<!-- image -->" noise
    )
    try:
        plain_text = document.export_to_text(
            included_content_layers=_RESUME_LAYERS, traverse_pictures=True
        )
    except Exception:
        plain_text = markdown
    return document, _clean_text(markdown), _clean_text(plain_text), result.status.value, errors


def _get_ocr_converter() -> DocumentConverter:
    global _ocr_converter
    if _ocr_converter is None:
        print("[DOCLING] Loading full-page OCR converter (first time only)")
        _ocr_converter = _build_converter(full_page_ocr=True)
    return _ocr_converter


def _extract_with_docling(file_bytes: bytes, file_extension: str, filename: str) -> str:
    """
    Convert ONE resume (given as bytes) to markdown using Docling.
    Returns the markdown text.
    """
    tmp_dir = None
    original_bytes = file_bytes

    try:
        source_name = os.path.basename(filename)
        if len(file_bytes) > MAX_FILE_SIZE_BYTES:
            raise ParsingError(f"File too large ({len(file_bytes)} bytes): {filename}")

        # Docling cannot read .doc, so convert it to .docx first
        if file_extension == '.doc':
            tmp_dir = tempfile.mkdtemp(prefix="doc_conversion_")
            temp_doc_path = os.path.join(tmp_dir, "temp_file.doc")

            with open(temp_doc_path, "wb") as f:
                f.write(file_bytes)

            docx_path = _convert_doc_to_docx(temp_doc_path, tmp_dir)
            if not docx_path:
                raise ParsingError(f"Failed to convert .doc file to .docx: {filename}")

            with open(docx_path, "rb") as f:
                file_bytes = f.read()

            source_name = os.path.splitext(source_name)[0] + ".docx"
            file_extension = ".docx"

        # Lower-case the extension in the name Docling sees (".PDF" -> ".pdf")
        source_name = os.path.splitext(source_name)[0] + file_extension

        # ---- Reference text + links straight from the file ----
        ref_links, ref_pages, ref_error = [], [], None
        try:
            if file_extension == ".pdf":
                ref_links, ref_pages = _pdf_links_and_text(file_bytes)
            else:
                ref_links, ref_pages = _docx_links_and_text(file_bytes)
        except Exception as e:
            ref_error = str(e)
            print(f"[DOCLING] Could not read reference text: {ref_error}")
            if file_extension == ".pdf" and "password" in ref_error.lower():
                raise ParsingError(f"PDF is password protected: {filename}")
        reference_text = _clean_text("\n".join(ref_pages))
        page_count = max(1, len(ref_pages))

        print(f"[DOCLING] Converting {source_name} ({len(file_bytes)} bytes, {page_count} page(s))")

        # ---- Pass 1: normal Docling run ----
        document, markdown, plain_text, status, errors = _run_docling(converter, file_bytes, source_name)
        coverage = _coverage(reference_text, plain_text)
        words = len(_words(plain_text))
        ocr_retry_used = False

        # ---- Pass 2: full-page OCR if text is thin or much of it is missing ----
        if file_extension == ".pdf" and (
            words < MIN_WORDS_PER_PAGE * page_count or coverage < MIN_COVERAGE or document is None
        ):
            print(f"[DOCLING] Pass 1 weak (words={words}, coverage={coverage:.2f}, status={status}). "
                  f"Retrying with full-page OCR")
            try:
                d2, md2, pt2, st2, err2 = _run_docling(_get_ocr_converter(), file_bytes, source_name)
                cov2 = _coverage(reference_text, pt2)
                words2 = len(_words(pt2))
                if d2 is not None and (document is None or (cov2, words2) > (coverage, words)):
                    document, markdown, plain_text, status = d2, md2, pt2, st2
                    coverage, words = cov2, words2
                    ocr_retry_used = True
                errors += err2
            except Exception as e:
                print(f"[DOCLING] Full-page OCR retry failed: {e}")

        # ---- Last fallback: Docling failed completely, use the raw text layer ----
        used_raw_fallback = False
        if document is None:
            if not reference_text.strip():
                raise ParsingError(f"Docling failed for {filename}: status={status}, errors={errors}")
            print("[DOCLING] Docling failed, using raw PDF text layer")
            markdown = plain_text = reference_text
            coverage = 1.0
            used_raw_fallback = True

        # ---- Add lines Docling dropped (keeps 100% of the text layer) ----
        missing = _missing_lines(reference_text, plain_text) if ADD_MISSING_LINES else []
        if missing:
            block = "\n".join(missing)
            markdown += "\n\n## Additional text (not captured by layout)\n\n" + block + "\n"
            plain_text += "\n\nAdditional text (not captured by layout)\n" + block + "\n"

        # ---- Add hyperlinks that are not visible as text ----
        added_links = []
        if ADD_LINKS_SECTION:
            seen = set()
            low_md = markdown.lower()
            for raw in ref_links:
                link = _normalize_link(raw)
                if not link or link.lower() in seen:
                    continue
                seen.add(link.lower())
                bare = re.sub(r"^https?://(www\.)?", "", link.lower()).rstrip("/")
                if bare not in low_md:
                    added_links.append(link)
            if added_links:
                block = "\n".join(f"- {l}" for l in added_links)
                markdown += "\n\n## Links\n\n" + block + "\n"
                plain_text += "\n\nLinks\n" + block + "\n"

        if not markdown.strip():
            raise ParsingError(f"Docling returned empty text for {filename}")

        if len(markdown) < 100:
            print("\nWARNING: Very little content extracted!")

        report = {
            "pages": page_count,
            "docling_status": status,
            "docling_errors": errors,
            "ocr_retry_used": ocr_retry_used,
            "raw_text_fallback_used": used_raw_fallback,
            "coverage": round(_coverage(reference_text, plain_text), 4),
            "coverage_before_fixes": round(coverage, 4),
            "pdf_text_layer_words": len(set(_words(reference_text))),
            "missing_lines_added": len(missing),
            "links_added": added_links,
            "reference_error": ref_error,
        }

        if SAVE_OUTPUTS:
            # A save problem (disk full, no permission) must not break extraction
            try:
                _save_outputs(filename, markdown, plain_text, document, original_bytes, report)
            except Exception as e:
                print(f"[DOCLING] Could not save outputs for {filename}: {str(e)}")
                traceback.print_exc()

        print(f"[DOCLING] Extraction complete: {len(markdown)} characters, coverage {report['coverage']}")
        return markdown

    finally:
        if tmp_dir and os.path.isdir(tmp_dir):
            shutil.rmtree(tmp_dir, ignore_errors=True)


# ==================================================
# PUBLIC FUNCTIONS
# ==================================================

async def extract_text_from_document_async(file_bytes: bytes, filename: str) -> str:
    """
    Extract text from ONE document (.pdf, .docx, .doc) using Docling.
    Returns ONLY the extracted text (markdown string).
    """
    file_ext = os.path.splitext(filename)[1].lower()

    if file_ext not in SUPPORTED_FORMATS:
        raise ValueError(f"Unsupported file format: {file_ext}. Supported: {', '.join(SUPPORTED_FORMATS)}")

    print(f"[DOCLING] Extracting text from {filename} (type: {file_ext})")

    loop = asyncio.get_running_loop()

    try:
        # Docling is blocking, so run it in a thread to keep the event loop free
        return await loop.run_in_executor(None, _extract_with_docling, file_bytes, file_ext, filename)
    except ParsingError:
        raise
    except Exception as e:
        print(f"[DOCLING] Extraction failed for {filename}: {str(e)}")
        traceback.print_exc()
        raise ParsingError(f"Extraction failed for {filename}: {str(e)}")


async def extract_text_from_pdf_async(file_bytes: bytes, filename: str = "document.pdf") -> str:
    """Legacy wrapper function for backward compatibility."""
    return await extract_text_from_document_async(file_bytes, filename)


def extract_text_from_file(file_path: str) -> str:
    """Simple sync helper: give a file path, get the text back."""
    with open(file_path, "rb") as f:
        file_bytes = f.read()
    return asyncio.run(extract_text_from_document_async(file_bytes, os.path.basename(file_path)))


# ==================================================
# RUN DIRECTLY: python document_intelligence.py path/to/resume.pdf
# ==================================================

if __name__ == "__main__":

    if len(sys.argv) != 2:
        print("Usage: python document_intelligence.py <resume.pdf | resume.docx | resume.doc>")
        sys.exit(1)

    path = sys.argv[1]

    if not os.path.isfile(path):
        print(f"File not found: {path}")
        sys.exit(1)

    try:
        text = extract_text_from_file(path)
        print("\n" + "=" * 70)
        print("PROCESSING COMPLETED")
        print("=" * 70)
        print(f"File       : {path}")
        print(f"Characters : {len(text)}")
        if SAVE_OUTPUTS:
            print(f"Output     : {OUTPUT_FOLDER}")
    except Exception as e:
        print(f"\nERROR processing: {path}")
        print(f"Reason: {e}")
        sys.exit(1)
