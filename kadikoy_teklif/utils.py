"""Türkçe metin normalize etme ve sayı formatlama yardımcıları."""

from __future__ import annotations

from datetime import datetime
import re
from typing import Optional

_TR_MAP = str.maketrans({
    "ç": "c",
    "Ç": "c",
    "ğ": "g",
    "Ğ": "g",
    "ı": "i",
    "I": "i",
    "İ": "i",
    "ö": "o",
    "Ö": "o",
    "ş": "s",
    "Ş": "s",
    "ü": "u",
    "Ü": "u",
    "â": "a",
    "Â": "a",
    "î": "i",
    "Î": "i",
    "û": "u",
    "Û": "u",
})


def normalize_tr(text: str) -> str:
    """Türkçe karakterleri ASCII küçük harfe dönüştürür ve boşlukları sadeleştirir."""
    if not text:
        return ""
    cleaned = text.translate(_TR_MAP).lower()
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def parse_tr_float(raw: str | int | float | None) -> Optional[float]:
    """Türkçe sayı formatını (örn. '1.234,56' veya '2,07' veya '2.07') float'a çevirir."""
    if raw is None:
        return None
    if isinstance(raw, (int, float)):
        return float(raw)

    text = str(raw).strip()
    if not text:
        return None

    # m², %, TL gibi son ekleri temizle
    text = re.sub(r"(?i)(m²|m2|%|tl|₺|\s)", "", text)

    if "," in text and "." in text:
        # Hangisi daha sağdaysa o ondalık ayırıcıdır
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        # Birden fazla virgül varsa sonuncusunu ondalık kabul et
        parts = text.split(",")
        if len(parts) == 2:
            text = parts[0] + "." + parts[1]
        else:
            text = "".join(parts[:-1]) + "." + parts[-1]
    elif "." in text:
        # Binlik nokta kontrolü: örn. "1.250" -> 1250, "2.07" -> 2.07
        parts = text.split(".")
        if len(parts) > 2:
            text = "".join(parts)
        elif len(parts) == 2 and len(parts[1]) == 3 and len(parts[0]) >= 1:
            # 1.000 veya 12.500 gibi tam binlik ifadeler
            text = "".join(parts)

    try:
        return float(text)
    except ValueError:
        return None


def parse_tr_int(raw: str | int | float | None) -> Optional[int]:
    """Sayısal değeri tam sayıya çevirir."""
    val = parse_tr_float(raw)
    if val is None:
        return None
    return int(round(val))


def format_tr(value: float | int | None, decimals: int = 2) -> str:
    """Sayıyı Türkçe biçimde (binlik '.', ondalık ',') formatlar."""
    if value is None:
        return "—"
    formatted = f"{float(value):,.{decimals}f}"
    # İngilizce -> Türkçe ayırıcı dönüşümü
    return formatted.replace(",", "_").replace(".", ",").replace("_", ".")


def format_pct(ratio: float | None, decimals: int = 1) -> str:
    """0.60 gibi oranı '%60,0' biçiminde formatlar."""
    if ratio is None:
        return "—"
    return f"%{format_tr(ratio * 100, decimals)}"


def now_timestamp() -> str:
    """Standart okunabilir tarih-saat damgası döndürür."""
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")
