"""Onay mekanizması ('Tam Hakimiyet' kuralı) ve audit log modülü."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from .models import ApprovalAction, ApprovalEvent, Field, FieldSource
from .utils import now_timestamp

REQUIRED_KEYS = [
    ("ilce", "İlçe"),
    ("mahalle", "Mahalle"),
    ("parsel_alan_m2", "Parsel Alanı (m²)"),
    ("kaks", "KAKS / Emsal"),
    ("region", "Bölge Seçimi"),
    ("malik_payi", "Malik Payı"),
    ("brut_katsayi", "Brüt Katsayı"),
    ("units", "Mevcut Bağımsız Bölümler"),
    ("serefiye", "Şerefiye Katsayı Seti"),
]


class MissingDataError(Exception):
    """'Tam Hakimiyet' kuralı sağlanmadığında fırlatılır."""

    def __init__(self, missing_fields: List[str]) -> None:
        self.missing_fields = missing_fields
        msg = "Kesin hesaba geçilemiyor. Onaylanmamış veya eksik alanlar: " + ", ".join(missing_fields)
        super().__init__(msg)


class ApprovalGate:
    """Her alanı öneri/onay/değişiklik akışıyla izleyen onay kapısı."""

    def __init__(self) -> None:
        self.fields: Dict[str, Field] = {}
        self.events: List[ApprovalEvent] = []

    def propose(
        self,
        key: str,
        label: str,
        value: Any,
        source: FieldSource = FieldSource.PROPOSAL,
        page: Optional[int] = None,
        snippet: Optional[str] = None,
        note: Optional[str] = None,
    ) -> Field:
        old = self.fields[key].value if key in self.fields else None
        fld = Field(
            key=key,
            label=label,
            value=value,
            source=source,
            approved=False,
            page=page,
            snippet=snippet,
            note=note,
        )
        self.fields[key] = fld
        self.events.append(
            ApprovalEvent(
                key=key,
                label=label,
                old_value=old,
                new_value=value,
                source=source.value,
                action=ApprovalAction.PROPOSE.value,
                timestamp=now_timestamp(),
            )
        )
        return fld

    def approve(self, key: str, label: Optional[str] = None) -> Field:
        if key not in self.fields:
            raise KeyError(f"Onaylanacak alan bulunamadı: {key}")
        fld = self.fields[key]
        if label:
            fld.label = label
        fld.approved = True
        self.events.append(
            ApprovalEvent(
                key=key,
                label=fld.label,
                old_value=fld.value,
                new_value=fld.value,
                source=fld.source.value,
                action=ApprovalAction.APPROVE.value,
                timestamp=now_timestamp(),
            )
        )
        return fld

    def modify(
        self,
        key: str,
        label: str,
        new_value: Any,
        source: FieldSource = FieldSource.USER,
        approve_now: bool = True,
        note: Optional[str] = None,
    ) -> Field:
        old = self.fields[key].value if key in self.fields else None
        fld = self.fields.get(key)
        if fld is None:
            fld = Field(
                key=key,
                label=label,
                value=new_value,
                source=source,
                approved=approve_now,
                note=note,
            )
            self.fields[key] = fld
        else:
            fld.label = label
            fld.value = new_value
            fld.source = source
            fld.approved = approve_now
            if note is not None:
                fld.note = note

        self.events.append(
            ApprovalEvent(
                key=key,
                label=label,
                old_value=old,
                new_value=new_value,
                source=source.value,
                action=ApprovalAction.MODIFY.value,
                timestamp=now_timestamp(),
            )
        )
        return fld

    def set_and_approve(
        self,
        key: str,
        label: str,
        value: Any,
        source: FieldSource = FieldSource.USER,
        note: Optional[str] = None,
    ) -> Field:
        return self.modify(key, label, value, source=source, approve_now=True, note=note)

    def missing_required(self) -> List[str]:
        """Onaylanmamış veya boş zorunlu alan etiketlerini döndürür."""
        missing: List[str] = []
        for key, label in REQUIRED_KEYS:
            fld = self.fields.get(key)
            if fld is None or not fld.approved:
                missing.append(label)
                continue
            val = fld.value
            if val is None:
                missing.append(label)
            elif isinstance(val, str) and not val.strip():
                missing.append(label)
            elif isinstance(val, (list, dict)) and len(val) == 0:
                missing.append(label)
        return missing

    def ensure_ready(self) -> None:
        """Tüm zorunlu alanlar onaylanmadıysa MissingDataError fırlatır."""
        missing = self.missing_required()
        if missing:
            raise MissingDataError(missing)

    def is_ready(self) -> bool:
        return len(self.missing_required()) == 0
