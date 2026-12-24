"""PDF imar belgesinden alan çıkarımı modülü (pdfplumber tabanlı)."""

from __future__ import annotations

from dataclasses import dataclass, field
from io import BytesIO
from pathlib import Path
import re
from typing import BinaryIO, Dict, List, Optional, Tuple

from .models import Field, FieldSource
from .utils import parse_tr_float, parse_tr_int

FIELD_PATTERNS: List[Tuple[str, str, str, str]] = [
    ("mahalle", "Mahalle", r"(?i)\bMahalle(?:si)?\b\s*[:\-]?\s*([A-Za-zÇĞİÖŞÜçğıöşü]+(?:\s+[A-Za-zÇĞİÖŞÜçğıöşü]+){0,2})", "str"),
    ("ada", "Ada", r"(?i)\bAda\b\s*[:\-]?\s*(\d+)", "str"),
    ("parsel", "Parsel", r"(?i)\bParsel\b\s*[:\-]?\s*(\d+)", "str"),
    ("parsel_alan_m2", "Parsel Alanı (m²)", r"(?i)\bParsel\s+Alan[ıi]\b\s*[:\-]?\s*([0-9.,]+)", "float"),
    ("taks", "TAKS", r"(?i)\bTAKS\b\s*[:\-]?\s*([0-9.,]+)", "float"),
    ("kaks", "KAKS / Emsal", r"(?i)\b(?:KAKS|Emsal)\b\s*[:\-]?\s*([0-9.,]+)", "float"),
    ("yencok", "Yençok (m)", r"(?i)\bYen[çc]ok\b\s*[:\-]?\s*([0-9.,]+)", "float"),
    ("kat_adedi", "Kat Adedi", r"(?i)\bKat\s+Adedi\b\s*[:\-]?\s*(\d+)", "int"),
]


@dataclass
class PDFExtractionResult:
    fields: Dict[str, Field] = field(default_factory=dict)
    warnings: List[str] = field(default_factory=list)
    page_count: int = 0
    is_scanned_suspect: bool = False
    raw_text_preview: str = ""


def _clean_snippet(text: str, start: int, end: int, pad: int = 40) -> str:
    lo = max(0, start - pad)
    hi = min(len(text), end + pad)
    snippet = text[lo:hi].replace("\n", " ")
    return re.sub(r"\s+", " ", snippet).strip()


def extract_fields_from_pages(pages_text: List[str]) -> PDFExtractionResult:
    """Sayfa metin listesi üzerinde regex taraması yaparak onay bekleyen alanları döndürür."""
    result = PDFExtractionResult(page_count=len(pages_text))
    combined_len = sum(len(t.strip()) for t in pages_text)

    if combined_len < 20:
        result.is_scanned_suspect = True
        result.warnings.append(
            "PDF içinde yeterli metin bulunamadı. Belge taranmış görüntü olabilir "
            "(OCR bu sürümde desteklenmemektedir). Lütfen değerleri elle giriniz."
        )
        return result

    result.raw_text_preview = "\n\n".join(
        f"--- Sayfa {idx} ---\n{txt[:600]}" for idx, txt in enumerate(pages_text[:3], start=1)
    )

    for key, label, pattern, dtype in FIELD_PATTERNS:
        matches: List[Tuple[int, str, str]] = []
        regex = re.compile(pattern)

        for page_idx, text in enumerate(pages_text, start=1):
            for m in regex.finditer(text):
                raw_val = m.group(1).strip()
                snippet = _clean_snippet(text, m.start(), m.end())
                matches.append((page_idx, raw_val, snippet))

        if not matches:
            result.fields[key] = Field(
                key=key,
                label=label,
                value=None,
                source=FieldSource.MISSING,
                approved=False,
                note="PDF içinde eşleşme bulunamadı.",
            )
            continue

        page_idx, raw_val, snippet = matches[0]
        if dtype == "float":
            parsed = parse_tr_float(raw_val)
        elif dtype == "int":
            parsed = parse_tr_int(raw_val)
        else:
            parsed = raw_val

        note = None
        if len(matches) > 1:
            note = f"Birden fazla eşleşme: {len(matches)} adet — ilk öneri gösteriliyor."
            result.warnings.append(f"{label}: {note}")

        result.fields[key] = Field(
            key=key,
            label=label,
            value=parsed,
            source=FieldSource.PDF,
            approved=False,
            page=page_idx,
            snippet=snippet,
            note=note,
        )

    return result


def extract_from_pdf(file_or_path: Path | str | BinaryIO | bytes) -> PDFExtractionResult:
    """PDF dosya yolu, byte veya file-like nesnesinden imar alanlarını çıkarır."""
    try:
        import pdfplumber
    except ImportError as exc:
        raise RuntimeError(
            "PDF okuma için 'pdfplumber' kütüphanesi kurulu olmalıdır: pip install pdfplumber"
        ) from exc

    pages_text: List[str] = []
    source: Path | str | BinaryIO
    if isinstance(file_or_path, bytes):
        source = BytesIO(file_or_path)
    else:
        source = file_or_path

    with pdfplumber.open(source) as pdf:
        for page in pdf.pages:
            txt = page.extract_text() or ""
            pages_text.append(txt)

    return extract_fields_from_pages(pages_text)
