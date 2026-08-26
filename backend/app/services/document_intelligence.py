from azure.ai.documentintelligence import DocumentIntelligenceClient
from azure.core.credentials import AzureKeyCredential
from config import AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT, AZURE_DOCUMENT_INTELLIGENCE_KEY
import asyncio
import os
import subprocess
import tempfile
import shutil
import time
from typing import Optional, Tuple

client = DocumentIntelligenceClient(
    endpoint=AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT,
    credential=AzureKeyCredential(AZURE_DOCUMENT_INTELLIGENCE_KEY)
)

# Supported file formats
SUPPORTED_FORMATS = ['.pdf', '.docx', '.doc']


class ParsingError(RuntimeError):
    """Raised when all text-extraction strategies fail for a given file."""
    pass


def _convert_doc_to_docx(doc_path: str, output_dir: str) -> Optional[str]:
    """Convert legacy .doc to .docx using LibreOffice headless."""
    soffice = _find_soffice()
    if not soffice:
        print("[DOCUMENT_INTELLIGENCE] LibreOffice not found, cannot convert .doc")
        return None
    
    cmd = [
        soffice, "--headless", "--norestore",
        "--convert-to", "docx",
        "--outdir", output_dir,
        doc_path
    ]
    
    print(f"[DOCUMENT_INTELLIGENCE] Converting .doc to .docx")
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        if result.returncode != 0:
            print(f"[DOCUMENT_INTELLIGENCE] LibreOffice conversion failed: {result.stderr.strip()}")
            return None
        
        from pathlib import Path
        stem = Path(doc_path).stem
        converted = Path(output_dir) / f"{stem}.docx"
        if converted.exists():
            return str(converted)
        
        matches = list(Path(output_dir).glob(f"{stem}*.docx"))
        return str(matches[0]) if matches else None
        
    except subprocess.TimeoutExpired:
        print("[DOCUMENT_INTELLIGENCE] LibreOffice conversion timed out")
        return None
    except Exception as e:
        print(f"[DOCUMENT_INTELLIGENCE] Error during .doc conversion: {str(e)}")
        return None


def _find_soffice() -> Optional[str]:
    """Locate LibreOffice binary across common install paths."""
    for candidate in ["soffice", "libreoffice"]:
        try:
            path = subprocess.run(["which", candidate], capture_output=True, text=True).stdout.strip()
            if path:
                return path
        except Exception:
            pass
    
    common_paths = [
        "/usr/bin/soffice",
        "/usr/bin/libreoffice",
        "/Applications/LibreOffice.app/Contents/MacOS/soffice",
    ]
    
    for path in common_paths:
        if os.path.exists(path):
            return path
    
    return None


def _extract_word_local(file_path: str) -> Optional[Tuple[str, int]]:
    """Local fallback for Word docs when Azure is unavailable."""
    ext = os.path.splitext(file_path)[1].lower()
    tmp_dir = None
    
    try:
        docx_path = file_path
        
        if ext == '.doc':
            tmp_dir = tempfile.mkdtemp(prefix="word_parser_")
            converted = _convert_doc_to_docx(file_path, tmp_dir)
            if converted:
                docx_path = converted
            else:
                lines = _extract_via_pandoc(file_path)
                if lines:
                    return "\n".join(lines), 1
                return None
        
        lines = _extract_docx_lines(docx_path)
        
        if not lines:
            lines = _extract_via_pandoc(file_path)
        
        if lines:
            return "\n".join(lines), 1
        return None
        
    except Exception as e:
        print(f"[DOCUMENT_INTELLIGENCE] Word local parse failed: {str(e)}")
        return None
    finally:
        if tmp_dir and os.path.isdir(tmp_dir):
            shutil.rmtree(tmp_dir, ignore_errors=True)


def _extract_docx_lines(docx_path: str) -> list:
    """Extract text from .docx in document body order."""
    try:
        from docx import Document
        from docx.text.paragraph import Paragraph
        from docx.table import Table
    except ImportError:
        print("[DOCUMENT_INTELLIGENCE] python-docx not installed")
        return []
    
    doc = Document(docx_path)
    lines = []
    seen_cell_ids = set()
    
    for child in doc.element.body.iterchildren():
        tag = child.tag.split("}")[-1] if "}" in child.tag else child.tag
        
        if tag == "p":
            text = Paragraph(child, doc).text.strip()
            if text:
                lines.append(text)
        
        elif tag == "tbl":
            table = Table(child, doc)
            for row in table.rows:
                for cell in row.cells:
                    cell_id = id(cell._tc)
                    if cell_id in seen_cell_ids:
                        continue
                    seen_cell_ids.add(cell_id)
                    for para in cell.paragraphs:
                        text = para.text.strip()
                        if text:
                            lines.append(text)
    
    return lines


def _extract_via_pandoc(file_path: str) -> list:
    """Extract text using pandoc as fallback."""
    try:
        result = subprocess.run(
            ["pandoc", file_path, "-t", "plain", "--wrap=none"],
            capture_output=True, text=True, timeout=30,
        )
        if result.returncode != 0:
            return []
        return [ln.strip() for ln in result.stdout.splitlines() if ln.strip()]
    except Exception as e:
        print(f"[DOCUMENT_INTELLIGENCE] pandoc failed: {str(e)}")
        return []


def _extract_with_azure(file_bytes: bytes, file_extension: str, file_path: str = None) -> Tuple[str, int]:
    """
    Extract text from document using Azure Document Intelligence.
    Returns tuple (text, pages_processed)
    """
    tmp_dir = None
    max_retries = 3
    retry_delay = 2
    
    for attempt in range(max_retries):
        try:
            # For .doc files, convert to .docx first
            if file_extension == '.doc':
                tmp_dir = tempfile.mkdtemp(prefix="doc_conversion_")
                temp_doc_path = os.path.join(tmp_dir, "temp_file.doc")
                
                with open(temp_doc_path, "wb") as f:
                    f.write(file_bytes)
                
                docx_path = _convert_doc_to_docx(temp_doc_path, tmp_dir)
                if not docx_path:
                    raise Exception("Failed to convert .doc file to .docx")
                
                with open(docx_path, "rb") as f:
                    file_bytes = f.read()
                file_extension = '.docx'
            
            print(f"[DOCUMENT_INTELLIGENCE] Sending to Azure ADI: {len(file_bytes)} bytes (attempt {attempt + 1})")
            
            poller = client.begin_analyze_document(
                model_id="prebuilt-layout",
                body=file_bytes
            )
            
            result = poller.result()
            pages_processed = len(result.pages) if result.pages else 1
            
            text_parts = []
            
            if hasattr(result, 'paragraphs') and result.paragraphs:
                print(f"[DOCUMENT_INTELLIGENCE] Using paragraphs strategy ({len(result.paragraphs)} paragraphs)")
                
                def _para_sort_key(para):
                    try:
                        region = para.bounding_regions[0]
                        page = region.page_number or 0
                        top_y = region.polygon[1] if region.polygon else 0
                        return (page, top_y)
                    except (AttributeError, IndexError, TypeError):
                        return (0, 0)
                
                sorted_paragraphs = sorted(result.paragraphs, key=_para_sort_key)
                
                for para in sorted_paragraphs:
                    content = getattr(para, "content", "").strip()
                    if content:
                        text_parts.append(content)
            
            if not text_parts and result.pages:
                print("[DOCUMENT_INTELLIGENCE] Using page-lines strategy")
                for page in result.pages:
                    if page.lines:
                        for line in page.lines:
                            content = getattr(line, "content", "").strip()
                            if content:
                                text_parts.append(content)
            
            extracted_text = "\n".join(text_parts)
            extracted_text = "\n".join(line.strip() for line in extracted_text.split("\n") if line.strip())
            
            if not extracted_text.strip():
                raise Exception("Azure returned empty text")
            
            print(f"[DOCUMENT_INTELLIGENCE] Extraction complete: {len(extracted_text)} characters from {pages_processed} pages")
            return extracted_text, pages_processed
            
        except Exception as e:
            error_msg = str(e)
            print(f"[DOCUMENT_INTELLIGENCE] Attempt {attempt + 1} failed: {error_msg}")
            
            retryable_errors = [
                "EOF occurred in violation of protocol",
                "Connection reset",
                "Connection refused",
                "Timeout",
                "ServiceRequestError"
            ]
            
            is_retryable = any(err in error_msg for err in retryable_errors)
            
            if is_retryable and attempt < max_retries - 1:
                print(f"[DOCUMENT_INTELLIGENCE] Retrying in {retry_delay} seconds...")
                time.sleep(retry_delay)
                retry_delay *= 2
                continue
            else:
                raise
        
        finally:
            if tmp_dir and os.path.isdir(tmp_dir):
                shutil.rmtree(tmp_dir, ignore_errors=True)
    
    raise Exception(f"All {max_retries} attempts failed for Azure extraction")


async def extract_text_from_document_async(file_bytes: bytes, filename: str) -> str:
    """
    Extract text from document (.pdf, .docx, .doc) using Azure Document Intelligence.
    Returns ONLY the extracted text (string), not a tuple.
    """
    loop = asyncio.get_event_loop()
    file_ext = os.path.splitext(filename)[1].lower()
    
    if file_ext not in SUPPORTED_FORMATS:
        raise ValueError(f"Unsupported file format: {file_ext}. Supported: {', '.join(SUPPORTED_FORMATS)}")
    
    print(f"[DOCUMENT_INTELLIGENCE] Extracting text from {filename} (type: {file_ext})")
    
    def sync_extract() -> str:
        try:
            result = _extract_with_azure(file_bytes, file_ext, filename)
            # result is (text, pages), extract just the text
            if isinstance(result, tuple):
                text, pages = result
                return text
            return result
        except Exception as e:
            print(f"[DOCUMENT_INTELLIGENCE] Azure failed: {str(e)}")
            if file_ext in ('.docx', '.doc'):
                print("[DOCUMENT_INTELLIGENCE] Falling back to local Word parsing")
                with tempfile.NamedTemporaryFile(delete=False, suffix=file_ext) as tmp:
                    tmp.write(file_bytes)
                    tmp_path = tmp.name
                try:
                    result = _extract_word_local(tmp_path)
                    if result:
                        text, pages = result
                        print(f"[DOCUMENT_INTELLIGENCE] Local Word parsing succeeded: {len(text)} chars")
                        return text
                finally:
                    if os.path.exists(tmp_path):
                        os.unlink(tmp_path)
            
            raise ParsingError(f"All parsing methods failed for {filename}")
    
    try:
        text = await loop.run_in_executor(None, sync_extract)
        return text
    except ParsingError:
        raise
    except Exception as e:
        print(f"[DOCUMENT_INTELLIGENCE] Extraction failed for {filename}: {str(e)}")
        raise ParsingError(f"Extraction failed for {filename}: {str(e)}")


async def extract_text_from_pdf_async(file_bytes: bytes, filename: str = "document.pdf") -> str:
    """Legacy wrapper function for backward compatibility."""
    return await extract_text_from_document_async(file_bytes, filename)
