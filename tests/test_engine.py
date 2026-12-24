"""Kadıköy Kentsel Dönüşüm Teklif Motoru test senaryoları (Bölüm 11)."""

from __future__ import annotations

import json
import pytest

from kadikoy_teklif.approval import ApprovalGate, MissingDataError
from kadikoy_teklif.demo import get_demo_data
from kadikoy_teklif.engine import calculate_offer
from kadikoy_teklif.models import (
    CepheTuru,
    ExistingUnit,
    FieldSource,
    ManzaraTuru,
    Parcel,
    SerefiyeConfig,
    UnitType,
)
from kadikoy_teklif.pdf_reader import extract_fields_from_pages
from kadikoy_teklif.regions import detect_region
from kadikoy_teklif.report import to_json, to_markdown
from kadikoy_teklif.utils import parse_tr_float


def test_turkish_number_parsing() -> None:
    assert parse_tr_float("1.234,56") == pytest.approx(1234.56)
    assert parse_tr_float("2,07") == pytest.approx(2.07)
    assert parse_tr_float("2.07") == pytest.approx(2.07)
    assert parse_tr_float("500 m²") == pytest.approx(500.0)
    assert parse_tr_float("1.000") == pytest.approx(1000.0)


def test_scenario_1_caddebostan_happy_path() -> None:
    parcel, region, units, gate, warnings = get_demo_data()
    assert region.key == "sahil_prestij"
    assert gate.is_ready()

    result = calculate_offer(
        parcel=parcel,
        region=region,
        units=units,
        approvals=gate.events,
        extra_warnings=warnings,
    )

    assert result.emsal_alan == pytest.approx(1035.0, abs=0.01)
    assert result.brut_alan == pytest.approx(1345.5, abs=0.01)
    assert result.malik_payi == pytest.approx(0.60, abs=0.001)
    assert result.malik_m2 == pytest.approx(807.3, abs=0.01)
    assert result.muteahhit_m2 == pytest.approx(538.2, abs=0.01)
    assert len(result.rows) == 5

    # Normalizasyon kontrolü: yeni m² toplamı tam olarak malik_m2'ye eşit olmalı
    assert sum(r.yeni_m2 for r in result.rows) == pytest.approx(result.malik_m2, abs=0.01)
    # Değer farkı ±%2 bandında olmalı
    for r in result.rows:
        assert abs(r.deger_farki_pct) <= 2.0

    # Markdown ve JSON çıktıları
    md = to_markdown(result)
    assert "# Kentsel Dönüşüm Teklif Özeti (1. Aşama)" in md
    assert "Fikirtepe modülü bu sürümde devre dışıdır." in md
    parsed_json = json.loads(to_json(result))
    assert parsed_json["emsal_alan"] == result.emsal_alan
    assert len(parsed_json["approvals"]) >= 9


def test_scenario_2_missing_data_blocks_calculation() -> None:
    gate = ApprovalGate()
    gate.set_and_approve("ilce", "İlçe", "Kadıköy", FieldSource.USER)
    gate.set_and_approve("mahalle", "Mahalle", "Caddebostan", FieldSource.PDF)
    gate.set_and_approve("parsel_alan_m2", "Parsel Alanı (m²)", 500.0, FieldSource.PDF)
    gate.set_and_approve("kaks", "KAKS / Emsal", 2.07, FieldSource.PDF)
    gate.set_and_approve("region", "Bölge Seçimi", "sahil_prestij", FieldSource.PROPOSAL)
    gate.set_and_approve("malik_payi", "Malik Payı", 0.60, FieldSource.PROPOSAL)
    gate.set_and_approve("brut_katsayi", "Brüt Katsayı", 1.30, FieldSource.DEFAULT)
    gate.set_and_approve("serefiye", "Şerefiye Katsayı Seti", SerefiyeConfig().to_dict(), FieldSource.DEFAULT)
    # Mevcut birimler girilmedi / onaylanmadı
    assert not gate.is_ready()
    with pytest.raises(MissingDataError) as exc:
        gate.ensure_ready()
    assert "Mevcut Bağımsız Bölümler" in exc.value.missing_fields


def test_scenario_3_out_of_range_share_warns_but_allows() -> None:
    parcel, region, units, gate, _ = get_demo_data()
    result = calculate_offer(
        parcel=parcel,
        region=region,
        units=units,
        malik_payi=0.70,
    )
    assert result.malik_payi == pytest.approx(0.70)
    assert any("aralığı" in w for w in result.warnings)


def test_scenario_4_multiple_units_same_owner_grouped() -> None:
    parcel = Parcel(ilce="Kadıköy", mahalle="Göztepe", parsel_alan_m2=600.0, kaks=2.0)
    region, _ = detect_region(parcel.mahalle)
    assert region.key == "ic_kesim"

    units = [
        ExistingUnit(id="D-1", tur=UnitType.DAIRE, m2=90.0, kat=2, cephe=CepheTuru.ARA, malik_adi="Ali Veli"),
        ExistingUnit(id="D-2", tur=UnitType.DAIRE, m2=110.0, kat=2, cephe=CepheTuru.ARA, malik_adi="Ali Veli"),
        ExistingUnit(id="D-3", tur=UnitType.DAIRE, m2=100.0, kat=2, cephe=CepheTuru.ARA, malik_adi="Ayşe Kara"),
    ]
    result = calculate_offer(parcel=parcel, region=region, units=units)
    assert len(result.rows) == 2

    ali_row = next(r for r in result.rows if r.malik_adi == "Ali Veli")
    assert ali_row.mevcut_toplam_m2 == pytest.approx(200.0)
    assert ali_row.hisse_orani == pytest.approx(2 / 3, abs=0.001)


def test_scenario_5_arsa_payi_based_distribution() -> None:
    parcel = Parcel(ilce="Kadıköy", mahalle="Suadiye", parsel_alan_m2=500.0, kaks=2.0)
    region, _ = detect_region(parcel.mahalle)
    units = [
        ExistingUnit(id="D-1", m2=100.0, kat=1, arsa_payi=30.0, malik_adi="Malik A"),
        ExistingUnit(id="D-2", m2=100.0, kat=5, manzara=ManzaraTuru.DENIZ, arsa_payi=70.0, malik_adi="Malik B"),
    ]
    result = calculate_offer(parcel=parcel, region=region, units=units)
    assert result.dagitim_baz == "arsa_payi"
    malik_a = next(r for r in result.rows if r.malik_adi == "Malik A")
    malik_b = next(r for r in result.rows if r.malik_adi == "Malik B")
    assert malik_a.hisse_orani == pytest.approx(0.30, abs=0.001)
    assert malik_b.hisse_orani == pytest.approx(0.70, abs=0.001)


def test_fikirtepe_is_disabled_and_falls_back() -> None:
    region, warnings = detect_region("Fikirtepe Mahallesi")
    assert region.key == "genel_kadikoy"
    assert any("devre dışı" in w for w in warnings)


def test_pdf_extraction_multiple_matches_and_turkish_numbers() -> None:
    pages = [
        "Kadıköy Belediyesi İmar Durumu\nMahalle: Caddebostan\nAda: 123\nParsel: 45\nParsel Alanı: 500,50 m2\n",
        "TAKS: 0,35\nKAKS: 2,07\nEmsal: 2,07\nYençok: 21,5\nKat Adedi: 6\n",
    ]
    res = extract_fields_from_pages(pages)
    assert not res.is_scanned_suspect
    assert res.fields["ada"].value == "123"
    assert res.fields["parsel"].value == "45"
    assert res.fields["parsel_alan_m2"].value == pytest.approx(500.50)
    assert res.fields["taks"].value == pytest.approx(0.35)
    assert res.fields["kaks"].value == pytest.approx(2.07)
    assert res.fields["yencok"].value == pytest.approx(21.5)
    assert res.fields["kat_adedi"].value == 6
    assert res.fields["kaks"].note is not None
    assert "Birden fazla eşleşme" in res.fields["kaks"].note
    assert any("Birden fazla eşleşme" in w for w in res.warnings)
