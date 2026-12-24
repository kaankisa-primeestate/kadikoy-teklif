"""Veri modelleri (dataclass ve enum tanımları)."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class UnitType(str, Enum):
    DAIRE = "daire"
    DUKKAN = "dukkan"


class CepheTuru(str, Enum):
    CADDE = "cadde"
    BAHCE = "bahce"
    ARA = "ara"
    KOR = "kor"


class ManzaraTuru(str, Enum):
    DENIZ = "deniz"
    PARK = "park"
    YOK = "yok"


class FieldSource(str, Enum):
    PDF = "pdf"
    USER = "user"
    PROPOSAL = "proposal"
    DEFAULT = "default"
    MISSING = "missing"


class ApprovalAction(str, Enum):
    PROPOSE = "propose"
    APPROVE = "approve"
    MODIFY = "modify"


@dataclass
class Parcel:
    ilce: str = "Kadıköy"
    mahalle: str = ""
    ada: str = ""
    parsel: str = ""
    parsel_alan_m2: Optional[float] = None
    taks: Optional[float] = None
    kaks: Optional[float] = None
    yencok: Optional[float] = None
    kat_adedi: Optional[int] = None


@dataclass
class ExistingUnit:
    id: str
    tur: UnitType | str = UnitType.DAIRE
    m2: float = 0.0
    kat: int = 1
    cephe: CepheTuru | str = CepheTuru.ARA
    manzara: ManzaraTuru | str = ManzaraTuru.YOK
    balkon: bool = False
    otopark: bool = False
    arsa_payi: Optional[float] = None
    malik_adi: Optional[str] = None

    def __post_init__(self) -> None:
        if isinstance(self.tur, str):
            self.tur = UnitType(self.tur.lower().strip())
        if isinstance(self.cephe, str):
            c = self.cephe.lower().strip()
            if c == "koridor":
                c = "kor"
            self.cephe = CepheTuru(c)
        if isinstance(self.manzara, str):
            self.manzara = ManzaraTuru(self.manzara.lower().strip())

    @property
    def owner_key(self) -> str:
        if self.malik_adi and self.malik_adi.strip():
            return self.malik_adi.strip()
        return self.id


@dataclass
class NewSlot:
    id: str
    tur: UnitType | str = UnitType.DAIRE
    kat: int = 1
    cephe: CepheTuru | str = CepheTuru.ARA
    manzara: ManzaraTuru | str = ManzaraTuru.YOK
    balkon: bool = False
    otopark: bool = False
    katsayi: float = 1.0
    m2: float = 0.0

    def __post_init__(self) -> None:
        if isinstance(self.tur, str):
            self.tur = UnitType(self.tur.lower().strip())
        if isinstance(self.cephe, str):
            c = self.cephe.lower().strip()
            if c == "koridor":
                c = "kor"
            self.cephe = CepheTuru(c)
        if isinstance(self.manzara, str):
            self.manzara = ManzaraTuru(self.manzara.lower().strip())


@dataclass
class SerefiyeConfig:
    kat: Dict[str, float] = field(default_factory=lambda: {
        "zemin": 0.95,
        "1": 0.97,
        "2-4": 1.00,
        "5-7": 1.03,
        "8+": 1.06,
    })
    cephe: Dict[str, float] = field(default_factory=lambda: {
        "cadde": 1.05,
        "bahce": 1.03,
        "ara": 1.00,
        "kor": 0.97,
    })
    manzara: Dict[str, float] = field(default_factory=lambda: {
        "deniz": 1.10,
        "park": 1.05,
        "yok": 1.00,
    })
    tur: Dict[str, float] = field(default_factory=lambda: {
        "daire": 1.00,
        "dukkan": 1.15,
    })
    balkon: Dict[str, float] = field(default_factory=lambda: {
        "var": 1.02,
        "yok": 1.00,
    })
    otopark: Dict[str, float] = field(default_factory=lambda: {
        "var": 1.03,
        "yok": 1.00,
    })
    min_katsayi: float = 0.80
    max_katsayi: float = 1.30

    def kat_band(self, kat: int) -> str:
        if kat <= 0:
            return "zemin"
        if kat == 1:
            return "1"
        if 2 <= kat <= 4:
            return "2-4"
        if 5 <= kat <= 7:
            return "5-7"
        return "8+"

    def calculate(
        self,
        kat: int,
        cephe: CepheTuru | str,
        manzara: ManzaraTuru | str,
        tur: UnitType | str,
        balkon: bool,
        otopark: bool,
    ) -> float:
        cephe_key = cephe.value if isinstance(cephe, Enum) else str(cephe).lower().strip()
        if cephe_key == "koridor":
            cephe_key = "kor"
        manzara_key = manzara.value if isinstance(manzara, Enum) else str(manzara).lower().strip()
        tur_key = tur.value if isinstance(tur, Enum) else str(tur).lower().strip()

        raw = (
            self.kat.get(self.kat_band(kat), 1.0)
            * self.cephe.get(cephe_key, 1.0)
            * self.manzara.get(manzara_key, 1.0)
            * self.tur.get(tur_key, 1.0)
            * self.balkon.get("var" if balkon else "yok", 1.0)
            * self.otopark.get("var" if otopark else "yok", 1.0)
        )
        return round(max(self.min_katsayi, min(self.max_katsayi, raw)), 4)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "SerefiyeConfig":
        return cls(
            kat=dict(data.get("kat", cls().kat)),
            cephe=dict(data.get("cephe", cls().cephe)),
            manzara=dict(data.get("manzara", cls().manzara)),
            tur=dict(data.get("tur", cls().tur)),
            balkon=dict(data.get("balkon", cls().balkon)),
            otopark=dict(data.get("otopark", cls().otopark)),
            min_katsayi=float(data.get("min_katsayi", 0.80)),
            max_katsayi=float(data.get("max_katsayi", 1.30)),
        )


@dataclass
class RegionRule:
    key: str
    name: str
    malik_payi_default: float
    malik_payi_min: float
    malik_payi_max: float
    brut_katsayi: float
    ortalama_daire_m2: float
    serefiye: SerefiyeConfig = field(default_factory=SerefiyeConfig)
    aktif: bool = True
    not_: str = ""
    mahalleler: List[str] = field(default_factory=list)


@dataclass
class Field:
    key: str
    label: str
    value: Any = None
    source: FieldSource = FieldSource.MISSING
    approved: bool = False
    page: Optional[int] = None
    snippet: Optional[str] = None
    note: Optional[str] = None


@dataclass
class ApprovalEvent:
    key: str
    label: str
    old_value: Any
    new_value: Any
    source: str
    action: ApprovalAction | str
    timestamp: str


@dataclass
class MalikRow:
    malik_adi: str
    mevcut_birimler: str
    mevcut_toplam_m2: float
    hak_puani: float
    hisse_orani: float
    hedef_m2: float
    yeni_slot_id: str
    yeni_slot_tur: str
    yeni_slot_ozet: str
    yeni_katsayi: float
    yeni_m2: float
    m2_farki: float
    hedef_deger: float
    yeni_deger: float
    deger_farki_pct: float


@dataclass
class OfferResult:
    parcel: Parcel
    region: RegionRule
    malik_payi: float
    brut_katsayi: float
    emsal_alan: float
    brut_alan: float
    malik_m2: float
    muteahhit_m2: float
    dagitim_baz: str
    rows: List[MalikRow]
    slots: List[NewSlot] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    approvals: List[ApprovalEvent] = field(default_factory=list)
    created_at: str = ""

    def to_dict(self) -> Dict[str, Any]:
        """JSON serileştirmeye hazır sözlük çıktısı."""
        def _convert(obj: Any) -> Any:
            if isinstance(obj, Enum):
                return obj.value
            if hasattr(obj, "__dataclass_fields__"):
                return {k: _convert(v) for k, v in asdict(obj).items()}
            if isinstance(obj, list):
                return [_convert(x) for x in obj]
            if isinstance(obj, dict):
                return {k: _convert(v) for k, v in obj.items()}
            return obj

        return _convert(self)
