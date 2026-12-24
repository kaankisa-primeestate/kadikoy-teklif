"""Bölge kuralları ve mahalle → bölge eşleme modülü.

Kurallar varsayılan olarak config/regions.json dosyasından yüklenir.
Kod içine sabit iş oranı yazılmaz; saha verisiyle JSON üzerinden güncellenebilir.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .models import RegionRule, SerefiyeConfig
from .utils import normalize_tr

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parent.parent / "config" / "regions.json"


def load_regions(config_path: Optional[Path | str] = None) -> Dict[str, RegionRule]:
    """Yapılandırma dosyasından bölge kurallarını yükler."""
    path = Path(config_path) if config_path else DEFAULT_CONFIG_PATH
    with path.open("r", encoding="utf-8") as f:
        data = json.load(f)

    default_serefiye = SerefiyeConfig.from_dict(data.get("default_serefiye", {}))
    regions: Dict[str, RegionRule] = {}

    for item in data.get("regions", []):
        serefiye = (
            SerefiyeConfig.from_dict(item["serefiye"])
            if "serefiye" in item
            else SerefiyeConfig.from_dict(default_serefiye.to_dict())
        )
        rule = RegionRule(
            key=item["key"],
            name=item["name"],
            malik_payi_default=float(item["malik_payi_default"]),
            malik_payi_min=float(item["malik_payi_min"]),
            malik_payi_max=float(item["malik_payi_max"]),
            brut_katsayi=float(item.get("brut_katsayi", 1.30)),
            ortalama_daire_m2=float(item.get("ortalama_daire_m2", 100.0)),
            serefiye=serefiye,
            aktif=bool(item.get("aktif", True)),
            not_=item.get("not_", ""),
            mahalleler=[normalize_tr(m) for m in item.get("mahalleler", [])],
        )
        regions[rule.key] = rule

    return regions


def get_region(key: str, config_path: Optional[Path | str] = None) -> RegionRule:
    """Anahtara göre bölge kuralını döndürür."""
    regions = load_regions(config_path)
    if key not in regions:
        raise KeyError(f"Bilinmeyen bölge anahtarı: {key}")
    return regions[key]


def list_active_regions(config_path: Optional[Path | str] = None) -> List[RegionRule]:
    """Bu sürümde aktif olan bölgeleri listeler."""
    return [r for r in load_regions(config_path).values() if r.aktif]


def detect_region(
    mahalle: str,
    config_path: Optional[Path | str] = None,
) -> Tuple[RegionRule, List[str]]:
    """Mahalle adına göre bölge önerisi ve varsa uyarı listesi döndürür."""
    regions = load_regions(config_path)
    norm = normalize_tr(mahalle)
    # "mahallesi" / "mah." soneklerini temizle
    for suffix in (" mahallesi", " mah.", " mah"):
        if norm.endswith(suffix):
            norm = norm[: -len(suffix)].strip()

    warnings: List[str] = []

    for rule in regions.values():
        if norm and any(norm == m or m in norm or norm in m for m in rule.mahalleler):
            if not rule.aktif:
                warnings.append(
                    f"'{mahalle}' mahallesi ({rule.name}) bu sürümde devre dışıdır. "
                    "Varsayılan 'Genel Kadıköy' kuralı önerildi."
                )
                return regions["genel_kadikoy"], warnings
            return rule, warnings

    if norm:
        warnings.append(
            f"'{mahalle}' mahallesi eşleme listesinde bulunamadı; "
            "'Genel Kadıköy' (varsayılan) bölgesi önerildi."
        )
    return regions["genel_kadikoy"], warnings
