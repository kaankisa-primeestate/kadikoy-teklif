"""Saf (pure) hesap motoru ve şerefiye bazlı dağılım algoritması.

Bu modül Streamlit'e bağımlı değildir; CLI, testler veya gelecekteki API katmanı
tarafından doğrudan kullanılabilir.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Dict, List, Optional, Tuple

from .models import (
    ApprovalEvent,
    CepheTuru,
    ExistingUnit,
    MalikRow,
    ManzaraTuru,
    NewSlot,
    OfferResult,
    Parcel,
    RegionRule,
    SerefiyeConfig,
    UnitType,
)
from .utils import format_pct, now_timestamp


def _slot_summary(slot: NewSlot) -> str:
    tur_lbl = "Dükkan" if slot.tur == UnitType.DUKKAN else "Daire"
    kat_lbl = "Zemin" if slot.kat <= 0 else f"{slot.kat}. Kat"
    extras = []
    if slot.balkon:
        extras.append("balkon")
    if slot.otopark:
        extras.append("otopark")
    extra_str = f", {', '.join(extras)}" if extras else ""
    return f"{tur_lbl} ({kat_lbl}, {slot.cephe.value}, {slot.manzara.value}{extra_str})"


def _unit_summary(units: List[ExistingUnit]) -> str:
    parts = []
    for u in units:
        tur_lbl = "Dükkan" if u.tur == UnitType.DUKKAN else "Daire"
        parts.append(f"{u.id}: {tur_lbl} {u.m2:.0f} m² (K{u.kat})")
    return ", ".join(parts)


def suggest_new_slots(
    owner_groups: List[Tuple[str, List[ExistingUnit], float]],
    serefiye: SerefiyeConfig,
    kat_adedi: Optional[int] = None,
) -> List[NewSlot]:
    """Mevcut malik gruplarının baskın türlerine göre önerilen yeni slotları üretir."""
    max_kat = kat_adedi if kat_adedi and kat_adedi > 0 else max(
        (u.kat for _, units, _ in owner_groups for u in units),
        default=4,
    )
    # Yeni projede zemin+katlar mantıklı şekilde dağıtılır
    daire_idx = 0
    dukkan_idx = 0
    slots: List[NewSlot] = []

    for _, units, _ in owner_groups:
        has_dukkan = any(u.tur == UnitType.DUKKAN for u in units)
        # Grup ağırlıklı olarak dükkan mı?
        dukkan_m2 = sum(u.m2 for u in units if u.tur == UnitType.DUKKAN)
        total_m2 = sum(u.m2 for u in units)
        is_dukkan = has_dukkan and (dukkan_m2 >= total_m2 * 0.5)

        if is_dukkan:
            dukkan_idx += 1
            slot = NewSlot(
                id=f"YD-{dukkan_idx}",
                tur=UnitType.DUKKAN,
                kat=0,
                cephe=CepheTuru.CADDE,
                manzara=ManzaraTuru.YOK,
                balkon=False,
                otopark=False,
            )
        else:
            daire_idx += 1
            # Örnek daireyi mümkünse benzer kat/cephe/manzara özellikleriyle oluştur
            best_u = max(units, key=lambda u: u.m2)
            hedef_kat = min(max(best_u.kat, 1), max(max_kat, 1))
            slot = NewSlot(
                id=f"Y-{daire_idx}",
                tur=UnitType.DAIRE,
                kat=hedef_kat,
                cephe=best_u.cephe,
                manzara=best_u.manzara,
                balkon=best_u.balkon,
                otopark=True if best_u.otopark else True,  # Yeni binada varsayılan otopark
            )

        slot.katsayi = serefiye.calculate(
            kat=slot.kat,
            cephe=slot.cephe,
            manzara=slot.manzara,
            tur=slot.tur,
            balkon=slot.balkon,
            otopark=slot.otopark,
        )
        slots.append(slot)

    return slots


def calculate_offer(
    parcel: Parcel,
    region: RegionRule,
    units: List[ExistingUnit],
    malik_payi: Optional[float] = None,
    brut_katsayi: Optional[float] = None,
    serefiye: Optional[SerefiyeConfig] = None,
    custom_slots: Optional[List[NewSlot]] = None,
    approvals: Optional[List[ApprovalEvent]] = None,
    extra_warnings: Optional[List[str]] = None,
) -> OfferResult:
    """Tüm imar, paylaşım ve şerefiye bazlı dağılım hesaplamalarını çalıştırır."""
    if parcel.parsel_alan_m2 is None or parcel.parsel_alan_m2 <= 0:
        raise ValueError("Geçerli bir parsel alanı (m²) girilmelidir.")
    if parcel.kaks is None or parcel.kaks <= 0:
        raise ValueError("Geçerli bir KAKS / Emsal değeri girilmelidir.")
    if not units:
        raise ValueError("En az bir mevcut bağımsız bölüm girilmelidir.")

    pay = float(region.malik_payi_default if malik_payi is None else malik_payi)
    if not (0.0 < pay < 1.0):
        raise ValueError("Malik payı 0 ile 1 arasında (örn. 0.60) olmalıdır.")

    brut_k = float(region.brut_katsayi if brut_katsayi is None else brut_katsayi)
    if brut_k <= 0:
        raise ValueError("Brüt katsayı pozitif olmalıdır.")

    serefiye_cfg = serefiye or region.serefiye
    warnings: List[str] = list(extra_warnings or [])

    if not region.aktif:
        warnings.append(
            f"Seçilen bölge ({region.name}) bu sürümde devre dışıdır."
        )

    if pay < region.malik_payi_min or pay > region.malik_payi_max:
        warnings.append(
            f"Malik payı ({format_pct(pay)}) '{region.name}' bölgesi önerilen aralığı "
            f"({format_pct(region.malik_payi_min)} – {format_pct(region.malik_payi_max)}) dışındadır."
        )

    # Temel alan hesapları
    emsal_alan = parcel.parsel_alan_m2 * parcel.kaks
    brut_alan = emsal_alan * brut_k
    malik_m2 = brut_alan * pay
    muteahhit_m2 = brut_alan - malik_m2

    # 1. Malik bazında gruplama
    grouped: Dict[str, List[ExistingUnit]] = defaultdict(list)
    for u in units:
        grouped[u.owner_key].append(u)

    # 2. Hak puanı hesabı: tüm birimlerde arsa payı varsa arsa payı bazlı, yoksa şerefiye bazlı
    all_have_arsa_payi = all(u.arsa_payi is not None and u.arsa_payi > 0 for u in units)
    some_have_arsa_payi = any(u.arsa_payi is not None and u.arsa_payi > 0 for u in units)

    if all_have_arsa_payi:
        dagitim_baz = "arsa_payi"
    else:
        dagitim_baz = "serefiye_deger"
        if some_have_arsa_payi:
            warnings.append(
                "Arsa payı tüm birimlerde girilmediği için dağıtım mevcut m² × şerefiye katsayısı üzerinden yapıldı."
            )

    owner_data: List[Tuple[str, List[ExistingUnit], float]] = []
    for owner_name, owner_units in grouped.items():
        if dagitim_baz == "arsa_payi":
            hak_puani = sum(float(u.arsa_payi or 0.0) for u in owner_units)
        else:
            hak_puani = sum(
                u.m2
                * serefiye_cfg.calculate(
                    kat=u.kat,
                    cephe=u.cephe,
                    manzara=u.manzara,
                    tur=u.tur,
                    balkon=u.balkon,
                    otopark=u.otopark,
                )
                for u in owner_units
            )
        owner_data.append((owner_name, owner_units, hak_puani))

    toplam_hak_puani = sum(hp for _, _, hp in owner_data)
    if toplam_hak_puani <= 0:
        raise ValueError("Toplam hak puanı sıfırdan büyük olmalıdır.")

    # 3 & 4. Hisse oranı ve hedef m²
    owner_entries = []
    for owner_name, owner_units, hak_puani in owner_data:
        hisse = hak_puani / toplam_hak_puani
        hedef_m2 = malik_m2 * hisse
        dukkan_m2 = sum(u.m2 for u in owner_units if u.tur == UnitType.DUKKAN)
        total_m2 = sum(u.m2 for u in owner_units)
        preferred_tur = UnitType.DUKKAN if dukkan_m2 >= total_m2 * 0.5 and dukkan_m2 > 0 else UnitType.DAIRE
        owner_entries.append({
            "owner_name": owner_name,
            "units": owner_units,
            "mevcut_toplam_m2": total_m2,
            "hak_puani": hak_puani,
            "hisse": hisse,
            "hedef_m2": hedef_m2,
            "preferred_tur": preferred_tur,
        })

    # 5. Slot hazırlığı
    if custom_slots and len(custom_slots) >= len(owner_entries):
        slots = []
        for s in custom_slots:
            k = s.katsayi if s.katsayi and s.katsayi > 0 else serefiye_cfg.calculate(
                kat=s.kat,
                cephe=s.cephe,
                manzara=s.manzara,
                tur=s.tur,
                balkon=s.balkon,
                otopark=s.otopark,
            )
            slots.append(
                NewSlot(
                    id=s.id,
                    tur=s.tur,
                    kat=s.kat,
                    cephe=s.cephe,
                    manzara=s.manzara,
                    balkon=s.balkon,
                    otopark=s.otopark,
                    katsayi=k,
                    m2=s.m2,
                )
            )
        if len(custom_slots) > len(owner_entries):
            warnings.append(
                f"Önerilen slot sayısı ({len(custom_slots)}), malik grubu sayısından ({len(owner_entries)}) fazla; "
                "kalan slotlar müteahhit stoğuna bırakıldı."
            )
    else:
        if custom_slots:
            warnings.append(
                f"Girilen slot sayısı ({len(custom_slots)}) malik grubu sayısından ({len(owner_entries)}) az olduğu için "
                "otomatik slot üretimi kullanıldı."
            )
        slots = suggest_new_slots(owner_data, serefiye_cfg, parcel.kat_adedi)

    # 6. Eşleştirme politikası: m² koruma
    # Tür bazında eşleştir; büyük hedef m²'li malike yüksek katsayılı slot atanır.
    remaining_slots = list(slots)
    assignments: Dict[str, NewSlot] = {}

    for tur in (UnitType.DUKKAN, UnitType.DAIRE):
        group_owners = sorted(
            [e for e in owner_entries if e["preferred_tur"] == tur],
            key=lambda e: e["hedef_m2"],
            reverse=True,
        )
        matching_slots = sorted(
            [s for s in remaining_slots if s.tur == tur],
            key=lambda s: s.katsayi,
            reverse=True,
        )
        for entry, slot in zip(group_owners, matching_slots):
            assignments[entry["owner_name"]] = slot
            remaining_slots.remove(slot)

    # Eşleşmeyen malik kaldıysa kalan slotlardan en uygun katsayılı olanı ata
    unassigned = sorted(
        [e for e in owner_entries if e["owner_name"] not in assignments],
        key=lambda e: e["hedef_m2"],
        reverse=True,
    )
    remaining_slots.sort(key=lambda s: s.katsayi, reverse=True)
    for entry, slot in zip(unassigned, remaining_slots):
        assignments[entry["owner_name"]] = slot
        warnings.append(
            f"'{entry['owner_name']}' için aynı türde boş slot bulunamadığından '{slot.id}' ({slot.tur.value}) atandı."
        )

    # 7. Normalizasyon: sum(yeni_m2_i) == malik_m2
    # yeni_m2_i = (hedef_m2_i / slot_katsayi_i) * F
    raw_weights = [
        entry["hedef_m2"] / assignments[entry["owner_name"]].katsayi
        for entry in owner_entries
    ]
    weight_sum = sum(raw_weights)
    norm_factor = malik_m2 / weight_sum if weight_sum > 0 else 1.0

    # Önce ham yeni_m2 hesapla, sonra yuvarlama farkını en büyük satıra düzelt
    raw_new_m2s = [w * norm_factor for w in raw_weights]
    rounded_new_m2s = [round(v, 2) for v in raw_new_m2s]
    target_total_rounded = round(malik_m2, 2)
    diff = round(target_total_rounded - sum(rounded_new_m2s), 2)
    if diff != 0.0 and rounded_new_m2s:
        max_idx = max(range(len(rounded_new_m2s)), key=lambda i: rounded_new_m2s[i])
        rounded_new_m2s[max_idx] = round(rounded_new_m2s[max_idx] + diff, 2)

    # 8. Değer farkı hesabı
    total_yeni_deger = sum(
        rounded_new_m2s[i] * assignments[entry["owner_name"]].katsayi
        for i, entry in enumerate(owner_entries)
    )

    rows: List[MalikRow] = []
    # Büyükten küçüğe hisse sırasıyla tablo oluştur
    indexed = sorted(
        enumerate(owner_entries),
        key=lambda pair: pair[1]["hisse"],
        reverse=True,
    )
    for i, entry in indexed:
        slot = assignments[entry["owner_name"]]
        yeni_m2 = rounded_new_m2s[i]
        slot.m2 = yeni_m2
        yeni_deger = yeni_m2 * slot.katsayi
        hedef_deger = total_yeni_deger * entry["hisse"]
        deger_farki_pct = (
            ((yeni_deger - hedef_deger) / hedef_deger) * 100.0
            if hedef_deger > 0
            else 0.0
        )

        rows.append(
            MalikRow(
                malik_adi=entry["owner_name"],
                mevcut_birimler=_unit_summary(entry["units"]),
                mevcut_toplam_m2=round(entry["mevcut_toplam_m2"], 2),
                hak_puani=round(entry["hak_puani"], 4),
                hisse_orani=round(entry["hisse"], 6),
                hedef_m2=round(entry["hedef_m2"], 2),
                yeni_slot_id=slot.id,
                yeni_slot_tur=slot.tur.value,
                yeni_slot_ozet=_slot_summary(slot),
                yeni_katsayi=round(slot.katsayi, 4),
                yeni_m2=yeni_m2,
                m2_farki=round(yeni_m2 - entry["hedef_m2"], 2),
                hedef_deger=round(hedef_deger, 2),
                yeni_deger=round(yeni_deger, 2),
                deger_farki_pct=round(deger_farki_pct, 2),
            )
        )

    return OfferResult(
        parcel=parcel,
        region=region,
        malik_payi=round(pay, 4),
        brut_katsayi=round(brut_k, 4),
        emsal_alan=round(emsal_alan, 2),
        brut_alan=round(brut_alan, 2),
        malik_m2=round(malik_m2, 2),
        muteahhit_m2=round(muteahhit_m2, 2),
        dagitim_baz=dagitim_baz,
        rows=rows,
        slots=slots,
        warnings=warnings,
        approvals=list(approvals or []),
        created_at=now_timestamp(),
    )
