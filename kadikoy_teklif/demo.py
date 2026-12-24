"""Demo veri seti (Senaryo 1 — Caddebostan mutlu yol)."""

from __future__ import annotations

from typing import List, Tuple

from .approval import ApprovalGate
from .models import (
    CepheTuru,
    ExistingUnit,
    FieldSource,
    ManzaraTuru,
    Parcel,
    RegionRule,
    UnitType,
)
from .regions import detect_region


def get_demo_data() -> Tuple[Parcel, RegionRule, List[ExistingUnit], ApprovalGate, List[str]]:
    """Şartname Senaryo 1 (Caddebostan, 500 m², KAKS 2.07, 4 daire + 1 dükkan) demo verisi."""
    parcel = Parcel(
        ilce="Kadıköy",
        mahalle="Caddebostan",
        ada="123",
        parsel="45",
        parsel_alan_m2=500.0,
        taks=0.35,
        kaks=2.07,
        yencok=21.5,
        kat_adedi=6,
    )
    region, warnings = detect_region(parcel.mahalle)
    units = [
        ExistingUnit(
            id="D-1",
            tur=UnitType.DAIRE,
            m2=110.0,
            kat=1,
            cephe=CepheTuru.BAHCE,
            manzara=ManzaraTuru.YOK,
            balkon=True,
            otopark=False,
            malik_adi="Ahmet Yılmaz",
        ),
        ExistingUnit(
            id="D-2",
            tur=UnitType.DAIRE,
            m2=120.0,
            kat=2,
            cephe=CepheTuru.CADDE,
            manzara=ManzaraTuru.PARK,
            balkon=True,
            otopark=True,
            malik_adi="Ayşe Demir",
        ),
        ExistingUnit(
            id="D-3",
            tur=UnitType.DAIRE,
            m2=125.0,
            kat=3,
            cephe=CepheTuru.CADDE,
            manzara=ManzaraTuru.DENIZ,
            balkon=True,
            otopark=True,
            malik_adi="Mehmet Kaya",
        ),
        ExistingUnit(
            id="D-4",
            tur=UnitType.DAIRE,
            m2=115.0,
            kat=4,
            cephe=CepheTuru.ARA,
            manzara=ManzaraTuru.PARK,
            balkon=True,
            otopark=False,
            malik_adi="Zeynep Şahin",
        ),
        ExistingUnit(
            id="DK-1",
            tur=UnitType.DUKKAN,
            m2=85.0,
            kat=0,
            cephe=CepheTuru.CADDE,
            manzara=ManzaraTuru.YOK,
            balkon=False,
            otopark=False,
            malik_adi="Can Ticaret Ltd.",
        ),
    ]

    gate = ApprovalGate()
    gate.set_and_approve("ilce", "İlçe", parcel.ilce, FieldSource.PROPOSAL)
    gate.set_and_approve("mahalle", "Mahalle", parcel.mahalle, FieldSource.PDF)
    gate.set_and_approve("ada", "Ada", parcel.ada, FieldSource.PDF)
    gate.set_and_approve("parsel", "Parsel", parcel.parsel, FieldSource.PDF)
    gate.set_and_approve("parsel_alan_m2", "Parsel Alanı (m²)", parcel.parsel_alan_m2, FieldSource.PDF)
    gate.set_and_approve("taks", "TAKS", parcel.taks, FieldSource.PDF)
    gate.set_and_approve("kaks", "KAKS / Emsal", parcel.kaks, FieldSource.PDF)
    gate.set_and_approve("yencok", "Yençok (m)", parcel.yencok, FieldSource.PDF)
    gate.set_and_approve("kat_adedi", "Kat Adedi", parcel.kat_adedi, FieldSource.PDF)
    gate.set_and_approve("region", "Bölge Seçimi", region.key, FieldSource.PROPOSAL)
    gate.set_and_approve("malik_payi", "Malik Payı", region.malik_payi_default, FieldSource.PROPOSAL)
    gate.set_and_approve("brut_katsayi", "Brüt Katsayı", region.brut_katsayi, FieldSource.DEFAULT)
    gate.set_and_approve("units", "Mevcut Bağımsız Bölümler", [u.id for u in units], FieldSource.USER)
    gate.set_and_approve("serefiye", "Şerefiye Katsayı Seti", region.serefiye.to_dict(), FieldSource.DEFAULT)

    return parcel, region, units, gate, warnings
