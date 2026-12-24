"""Kadıköy Kentsel Dönüşüm Teklif Motoru — Streamlit Web Arayüzü (1. Aşama)."""

from __future__ import annotations

import io
import pandas as pd
import streamlit as st

from kadikoy_teklif.approval import ApprovalGate, MissingDataError
from kadikoy_teklif.demo import get_demo_data
from kadikoy_teklif.engine import calculate_offer
from kadikoy_teklif.models import (
    CepheTuru,
    ExistingUnit,
    Field,
    FieldSource,
    ManzaraTuru,
    Parcel,
    SerefiyeConfig,
    UnitType,
)
from kadikoy_teklif.pdf_reader import extract_from_pdf
from kadikoy_teklif.regions import detect_region, list_active_regions, load_regions
from kadikoy_teklif.report import to_json, to_markdown
from kadikoy_teklif.utils import format_pct, format_tr, parse_tr_float, parse_tr_int

st.set_page_config(
    page_title="Kadıköy Kentsel Dönüşüm Teklif Motoru",
    page_icon="🏗️",
    layout="wide",
)

# --- Yardımcılar ---
PARCEL_FIELD_META = [
    ("ilce", "İlçe", "str"),
    ("mahalle", "Mahalle", "str"),
    ("ada", "Ada", "str"),
    ("parsel", "Parsel", "str"),
    ("parsel_alan_m2", "Parsel Alanı (m²)", "float"),
    ("taks", "TAKS", "float"),
    ("kaks", "KAKS / Emsal", "float"),
    ("yencok", "Yençok (m)", "float"),
    ("kat_adedi", "Kat Adedi", "int"),
]

SAMPLE_UNITS_COLUMNS = [
    "id",
    "tur",
    "m2",
    "kat",
    "cephe",
    "manzara",
    "balkon",
    "otopark",
    "arsa_payi",
    "malik_adi",
]


def _init_state() -> None:
    if "gate" not in st.session_state:
        gate = ApprovalGate()
        gate.propose("ilce", "İlçe", "Kadıköy", FieldSource.DEFAULT)
        for key, label, _ in PARCEL_FIELD_META:
            if key != "ilce":
                gate.propose(key, label, None, FieldSource.MISSING)
        gate.propose("region", "Bölge Seçimi", "genel_kadikoy", FieldSource.DEFAULT)
        gate.propose("malik_payi", "Malik Payı", 0.55, FieldSource.DEFAULT)
        gate.propose("brut_katsayi", "Brüt Katsayı", 1.30, FieldSource.DEFAULT)
        gate.propose("units", "Mevcut Bağımsız Bölümler", [], FieldSource.MISSING)
        regions = load_regions()
        gate.propose(
            "serefiye",
            "Şerefiye Katsayı Seti",
            regions["genel_kadikoy"].serefiye.to_dict(),
            FieldSource.DEFAULT,
        )
        st.session_state.gate = gate
    if "pdf_warnings" not in st.session_state:
        st.session_state.pdf_warnings = []
    if "units_df" not in st.session_state:
        st.session_state.units_df = pd.DataFrame(columns=SAMPLE_UNITS_COLUMNS)
    if "serefiye_cfg" not in st.session_state:
        st.session_state.serefiye_cfg = load_regions()["genel_kadikoy"].serefiye.to_dict()
    if "result" not in st.session_state:
        st.session_state.result = None
    if "region_key" not in st.session_state:
        st.session_state.region_key = "genel_kadikoy"
    if "malik_payi" not in st.session_state:
        st.session_state.malik_payi = 0.55
    if "brut_katsayi" not in st.session_state:
        st.session_state.brut_katsayi = 1.30


def _load_demo_into_state() -> None:
    parcel, region, units, gate, warnings = get_demo_data()
    st.session_state.gate = gate
    st.session_state.pdf_warnings = warnings
    st.session_state.region_key = region.key
    st.session_state.malik_payi = region.malik_payi_default
    st.session_state.brut_katsayi = region.brut_katsayi
    st.session_state.serefiye_cfg = region.serefiye.to_dict()
    rows = []
    for u in units:
        rows.append({
            "id": u.id,
            "tur": u.tur.value,
            "m2": u.m2,
            "kat": u.kat,
            "cephe": u.cephe.value,
            "manzara": u.manzara.value,
            "balkon": u.balkon,
            "otopark": u.otopark,
            "arsa_payi": u.arsa_payi,
            "malik_adi": u.malik_adi or "",
        })
    st.session_state.units_df = pd.DataFrame(rows, columns=SAMPLE_UNITS_COLUMNS)
    st.session_state.result = None


def _df_to_units(df: pd.DataFrame) -> list[ExistingUnit]:
    units: list[ExistingUnit] = []
    for idx, row in df.iterrows():
        raw_id = str(row.get("id") or "").strip()
        m2_val = parse_tr_float(row.get("m2"))
        if not raw_id and (m2_val is None or m2_val <= 0):
            continue
        if m2_val is None or m2_val <= 0:
            continue
        arsa_raw = row.get("arsa_payi")
        arsa_val = None
        if pd.notna(arsa_raw) and str(arsa_raw).strip() != "":
            arsa_val = parse_tr_float(arsa_raw)
            if arsa_val is not None and arsa_val <= 0:
                arsa_val = None

        tur_val = str(row.get("tur") or "daire").strip().lower()
        if tur_val not in ("daire", "dukkan"):
            tur_val = "daire"

        cephe_val = str(row.get("cephe") or "ara").strip().lower()
        if cephe_val == "koridor":
            cephe_val = "kor"
        if cephe_val not in ("cadde", "bahce", "ara", "kor"):
            cephe_val = "ara"

        manzara_val = str(row.get("manzara") or "yok").strip().lower()
        if manzara_val not in ("deniz", "park", "yok"):
            manzara_val = "yok"

        units.append(
            ExistingUnit(
                id=raw_id or f"B-{idx + 1}",
                tur=UnitType(tur_val),
                m2=float(m2_val),
                kat=parse_tr_int(row.get("kat")) or 0,
                cephe=CepheTuru(cephe_val),
                manzara=ManzaraTuru(manzara_val),
                balkon=bool(row.get("balkon")) if pd.notna(row.get("balkon")) else False,
                otopark=bool(row.get("otopark")) if pd.notna(row.get("otopark")) else False,
                arsa_payi=arsa_val,
                malik_adi=str(row.get("malik_adi") or "").strip() or None,
            )
        )
    return units


_init_state()
gate: ApprovalGate = st.session_state.gate
regions = load_regions()
active_regions = list_active_regions()

# --- Başlık & Yan Menü ---
st.title("🏗️ Kadıköy Kentsel Dönüşüm Teklif Motoru")
st.caption("1. Aşama: İmar hakkı hesabı, şerefiye bazlı adil dağılım ve teklif üretimi (Fikirtepe modülü bu sürümde devre dışıdır).")

with st.sidebar:
    st.header("Hızlı İşlemler")
    if st.button("🚀 Demo Verisini Yükle (Caddebostan)", use_container_width=True, type="primary"):
        _load_demo_into_state()
        st.success("Demo verisi yüklendi ve tüm alanlar onaylandı.")
        st.rerun()

    st.divider()
    st.subheader("Tam Hakimiyet Kontrolü")
    missing = gate.missing_required()
    if not missing:
        st.success("✅ Tüm zorunlu alanlar onaylı. Kesin hesaba hazır.")
    else:
        st.error(f"❌ {len(missing)} zorunlu alan eksik/onaysız:")
        for item in missing:
            st.markdown(f"- {item}")

    st.divider()
    st.info(
        "**KVKK ve Yasal Not:** Yüklenen PDF ve malik verileri yalnızca bu oturumda "
        "karar destek amacıyla işlenir. Üretilen oranlar öneridir; 6306 sayılı Kanun "
        "kapsamında hukuki danışmanlık yerine geçmez."
    )

# --- Sekmeler ---
tab_pdf, tab_onay, tab_units, tab_region, tab_serefiye, tab_result, tab_audit = st.tabs([
    "1. PDF Yükle",
    "2. Veri Onayı",
    "3. Mevcut Birimler",
    "4. Bölge & Oran",
    "5. Şerefiye",
    "6. Dağılım & Rapor",
    "7. Onay Kayıtları",
])

# --- 1. PDF YÜKLE ---
with tab_pdf:
    st.subheader("İmar Belgesi (PDF) Yükleme")
    uploaded_pdf = st.file_uploader(
        "Belediyeden alınan imar durum belgesini (PDF) yükleyin",
        type=["pdf"],
    )
    if uploaded_pdf is not None:
        if st.button("Verileri Çıkar", type="primary"):
            with st.spinner("PDF taranıyor..."):
                try:
                    pdf_res = extract_from_pdf(uploaded_pdf.getvalue())
                    st.session_state.pdf_warnings = pdf_res.warnings
                    for key, fld in pdf_res.fields.items():
                        gate.propose(
                            key=key,
                            label=fld.label,
                            value=fld.value,
                            source=fld.source,
                            page=fld.page,
                            snippet=fld.snippet,
                            note=fld.note,
                        )
                    # Mahalle bulunduysa bölge önerisini güncelle
                    mah_fld = pdf_res.fields.get("mahalle")
                    if mah_fld and mah_fld.value:
                        det_region, det_warns = detect_region(str(mah_fld.value))
                        st.session_state.region_key = det_region.key
                        st.session_state.malik_payi = det_region.malik_payi_default
                        st.session_state.brut_katsayi = det_region.brut_katsayi
                        gate.propose("region", "Bölge Seçimi", det_region.key, FieldSource.PROPOSAL)
                        gate.propose("malik_payi", "Malik Payı", det_region.malik_payi_default, FieldSource.PROPOSAL)
                        st.session_state.pdf_warnings.extend(det_warns)

                    if pdf_res.is_scanned_suspect:
                        st.warning(pdf_res.warnings[0])
                    else:
                        st.success(f"{pdf_res.page_count} sayfa tarandı. Lütfen '2. Veri Onayı' sekmesinde alanları kontrol edin.")
                except Exception as exc:
                    st.error(f"PDF okunurken hata oluştu: {exc}")

    if st.session_state.pdf_warnings:
        for w in st.session_state.pdf_warnings:
            st.warning(f"⚠️ {w}")

# --- 2. VERİ ONAYI ---
with tab_onay:
    st.subheader("Parsel ve İmar Verileri Onayı")
    st.caption("Sistem PDF'ten çıkarılan değerleri önerir. Kesin hesaba geçmek için zorunlu alanların (ilçe, mahalle, parsel alanı, KAKS) onaylanması gerekir.")

    col_h1, col_h2, col_h3, col_h4, col_h5 = st.columns([2, 2.2, 2.2, 1.4, 1.8])
    col_h1.markdown("**Alan**")
    col_h2.markdown("**Değer**")
    col_h3.markdown("**Kaynak / Snippet**")
    col_h4.markdown("**Durum**")
    col_h5.markdown("**İşlem**")

    for key, label, dtype in PARCEL_FIELD_META:
        fld: Field = gate.fields.get(key) or Field(key=key, label=label)
        c1, c2, c3, c4, c5 = st.columns([2, 2.2, 2.2, 1.4, 1.8])
        c1.write(label)

        current_str = "" if fld.value is None else str(fld.value)
        new_val_str = c2.text_input(
            label,
            value=current_str,
            key=f"input_{key}",
            label_visibility="collapsed",
        )

        src_text = f"`{fld.source.value}`"
        if fld.page:
            src_text += f" (s.{fld.page})"
        if fld.snippet:
            c3.caption(f"{src_text} — _{fld.snippet[:90]}..._")
        elif fld.note:
            c3.caption(f"{src_text} — {fld.note}")
        else:
            c3.caption(src_text)

        if fld.approved:
            c4.success("Onaylı")
        else:
            c4.warning("Bekliyor")

        if c5.button("Onayla / Kaydet", key=f"btn_{key}", use_container_width=True):
            if new_val_str.strip() == "":
                parsed_val = None
            elif dtype == "float":
                parsed_val = parse_tr_float(new_val_str)
            elif dtype == "int":
                parsed_val = parse_tr_int(new_val_str)
            else:
                parsed_val = new_val_str.strip()

            if parsed_val is None and key in ("ilce", "mahalle", "parsel_alan_m2", "kaks"):
                st.error(f"'{label}' zorunlu bir alandır ve boş bırakılamaz.")
            else:
                if str(parsed_val) != str(fld.value):
                    gate.modify(key, label, parsed_val, FieldSource.USER, approve_now=True)
                else:
                    gate.approve(key, label)
                if key == "mahalle" and parsed_val:
                    det_r, det_w = detect_region(str(parsed_val))
                    st.session_state.region_key = det_r.key
                    st.session_state.malik_payi = det_r.malik_payi_default
                    gate.propose("region", "Bölge Seçimi", det_r.key, FieldSource.PROPOSAL)
                    gate.propose("malik_payi", "Malik Payı", det_r.malik_payi_default, FieldSource.PROPOSAL)
                    st.session_state.pdf_warnings.extend(det_w)
                st.rerun()

    st.divider()
    if st.button("Tüm Dolu Alanları Onayla", type="secondary"):
        for key, label, dtype in PARCEL_FIELD_META:
            raw_s = st.session_state.get(f"input_{key}", "")
            if str(raw_s).strip() == "":
                continue
            if dtype == "float":
                val = parse_tr_float(raw_s)
            elif dtype == "int":
                val = parse_tr_int(raw_s)
            else:
                val = str(raw_s).strip()
            gate.set_and_approve(key, label, val, FieldSource.USER)
        st.rerun()

# --- 3. MEVCUT BİRİMLER ---
with tab_units:
    st.subheader("Mevcut Bağımsız Bölümler")
    st.caption("Tabloya doğrudan satır ekleyebilir veya CSV dosyası yükleyebilirsiniz. Aynı `malik_adi` değerine sahip birimler otomatik olarak tek grupta birleştirilir.")

    csv_col1, csv_col2 = st.columns([3, 1])
    uploaded_csv = csv_col1.file_uploader("Mevcut birimleri CSV olarak yükle", type=["csv"])
    if uploaded_csv is not None:
        try:
            df_csv = pd.read_csv(uploaded_csv)
            for col in SAMPLE_UNITS_COLUMNS:
                if col not in df_csv.columns:
                    df_csv[col] = False if col in ("balkon", "otopark") else ""
            st.session_state.units_df = df_csv[SAMPLE_UNITS_COLUMNS]
            st.success(f"{len(df_csv)} satır CSV'den yüklendi.")
        except Exception as exc:
            st.error(f"CSV okunamadı: {exc}")

    template_csv = io.StringIO()
    pd.DataFrame([
        {
            "id": "D-1", "tur": "daire", "m2": 110, "kat": 2, "cephe": "cadde",
            "manzara": "park", "balkon": True, "otopark": True, "arsa_payi": "", "malik_adi": "Örnek Malik",
        }
    ]).to_csv(template_csv, index=False)
    csv_col2.download_button(
        "Örnek CSV İndir",
        data=template_csv.getvalue().encode("utf-8-sig"),
        file_name="mevcut_birimler_sablon.csv",
        mime="text/csv",
        use_container_width=True,
    )

    edited_df = st.data_editor(
        st.session_state.units_df,
        num_rows="dynamic",
        use_container_width=True,
        column_config={
            "id": st.column_config.TextColumn("ID", help="Benzersiz bölüm kodu (örn. D-1)"),
            "tur": st.column_config.SelectboxColumn("Tür", options=["daire", "dukkan"], default="daire"),
            "m2": st.column_config.NumberColumn("Mevcut m²", min_value=1.0, step=1.0),
            "kat": st.column_config.NumberColumn("Kat", min_value=0, step=1),
            "cephe": st.column_config.SelectboxColumn("Cephe", options=["cadde", "bahce", "ara", "kor"], default="ara"),
            "manzara": st.column_config.SelectboxColumn("Manzara", options=["deniz", "park", "yok"], default="yok"),
            "balkon": st.column_config.CheckboxColumn("Balkon", default=False),
            "otopark": st.column_config.CheckboxColumn("Otopark", default=False),
            "arsa_payi": st.column_config.NumberColumn("Arsa Payı (ops.)", min_value=0.0, step=0.01),
            "malik_adi": st.column_config.TextColumn("Malik Adı", help="Boş bırakılırsa ID kullanılır"),
        },
        key="units_editor",
    )

    if st.button("Mevcut Birimleri Kaydet ve Onayla", type="primary"):
        st.session_state.units_df = edited_df
        parsed_units = _df_to_units(edited_df)
        if not parsed_units:
            st.error("En az bir geçerli (m² > 0) bağımsız bölüm girmelisiniz.")
        else:
            gate.set_and_approve(
                "units",
                "Mevcut Bağımsız Bölümler",
                [u.id for u in parsed_units],
                FieldSource.USER,
            )
            st.success(f"{len(parsed_units)} bağımsız bölüm onaylandı.")
            st.rerun()

# --- 4. BÖLGE & ORAN ---
with tab_region:
    st.subheader("Bölge Seçimi ve Paylaşım Oranı Önerisi")
    mah_val = gate.fields["mahalle"].value or ""
    if mah_val:
        auto_r, auto_w = detect_region(str(mah_val))
        st.info(f"Mahalle (`{mah_val}`) için otomatik önerilen bölge: **{auto_r.name}** (Önerilen malik payı: {format_pct(auto_r.malik_payi_default, 0)})")
        for w in auto_w:
            st.warning(f"⚠️ {w}")

    region_options = {r.key: f"{r.name} — Varsayılan {format_pct(r.malik_payi_default, 0)} ({format_pct(r.malik_payi_min, 0)}–{format_pct(r.malik_payi_max, 0)})" for r in active_regions}
    current_idx = list(region_options.keys()).index(st.session_state.region_key) if st.session_state.region_key in region_options else 0

    selected_region_key = st.selectbox(
        "Aktif Bölge Kuralı (Fikirtepe bu sürümde devre dışıdır)",
        options=list(region_options.keys()),
        index=current_idx,
        format_func=lambda k: region_options[k],
    )
    sel_region = regions[selected_region_key]
    st.caption(sel_region.not_)

    col_r1, col_r2 = st.columns(2)
    malik_pct = col_r1.slider(
        "Malik Payı (%)",
        min_value=30.0,
        max_value=80.0,
        value=round(float(st.session_state.malik_payi) * 100, 1),
        step=0.5,
    )
    malik_ratio = malik_pct / 100.0
    brut_k = col_r2.number_input(
        "Brüt Katsayı",
        min_value=1.00,
        max_value=2.00,
        value=float(st.session_state.brut_katsayi),
        step=0.01,
    )

    if malik_ratio < sel_region.malik_payi_min or malik_ratio > sel_region.malik_payi_max:
        st.warning(
            f"⚠️ Seçilen malik payı ({format_pct(malik_ratio, 1)}), **{sel_region.name}** bölgesi için önerilen "
            f"{format_pct(sel_region.malik_payi_min, 0)} – {format_pct(sel_region.malik_payi_max, 0)} aralığının dışındadır."
        )

    if st.button("Bölge ve Oranları Onayla", type="primary"):
        st.session_state.region_key = selected_region_key
        st.session_state.malik_payi = malik_ratio
        st.session_state.brut_katsayi = brut_k
        gate.set_and_approve("region", "Bölge Seçimi", selected_region_key, FieldSource.USER)
        gate.set_and_approve("malik_payi", "Malik Payı", round(malik_ratio, 4), FieldSource.USER)
        gate.set_and_approve("brut_katsayi", "Brüt Katsayı", round(brut_k, 4), FieldSource.USER)
        st.success("Bölge ve paylaşım oranları onaylandı.")
        st.rerun()

# --- 5. ŞEREFİYE ---
with tab_serefiye:
    st.subheader("Şerefiye (Değer) Katsayıları")
    st.caption("Katsayılar çarpım olarak hesaplanır ve alt/üst sınır bandına kırpılır.")
    cfg = SerefiyeConfig.from_dict(st.session_state.serefiye_cfg)

    sc1, sc2, sc3 = st.columns(3)
    with sc1:
        st.markdown("**Kat**")
        for k, v in cfg.kat.items():
            cfg.kat[k] = st.number_input(f"Kat: {k}", value=float(v), step=0.01, key=f"ser_kat_{k}")
        st.markdown("**Tür**")
        for k, v in cfg.tur.items():
            cfg.tur[k] = st.number_input(f"Tür: {k}", value=float(v), step=0.01, key=f"ser_tur_{k}")
    with sc2:
        st.markdown("**Cephe**")
        for k, v in cfg.cephe.items():
            cfg.cephe[k] = st.number_input(f"Cephe: {k}", value=float(v), step=0.01, key=f"ser_cep_{k}")
        st.markdown("**Balkon**")
        for k, v in cfg.balkon.items():
            cfg.balkon[k] = st.number_input(f"Balkon: {k}", value=float(v), step=0.01, key=f"ser_bal_{k}")
    with sc3:
        st.markdown("**Manzara**")
        for k, v in cfg.manzara.items():
            cfg.manzara[k] = st.number_input(f"Manzara: {k}", value=float(v), step=0.01, key=f"ser_man_{k}")
        st.markdown("**Otopark**")
        for k, v in cfg.otopark.items():
            cfg.otopark[k] = st.number_input(f"Otopark: {k}", value=float(v), step=0.01, key=f"ser_oto_{k}")

    bc1, bc2 = st.columns(2)
    cfg.min_katsayi = bc1.number_input("Alt Sınır Katsayı", value=float(cfg.min_katsayi), step=0.01)
    cfg.max_katsayi = bc2.number_input("Üst Sınır Katsayı", value=float(cfg.max_katsayi), step=0.01)

    if st.button("Şerefiye Katsayılarını Onayla", type="primary"):
        st.session_state.serefiye_cfg = cfg.to_dict()
        gate.set_and_approve("serefiye", "Şerefiye Katsayı Seti", cfg.to_dict(), FieldSource.USER)
        st.success("Şerefiye katsayıları onaylandı.")
        st.rerun()

# --- 6. DAĞILIM & RAPOR ---
with tab_result:
    st.subheader("Kesin Hesap, Dağılım Şeması ve Teklif İndirme")
    missing_now = gate.missing_required()

    if missing_now:
        st.error("Kesin hesaba geçilemiyor. Onaylanmamış veya eksik alanlar: " + ", ".join(missing_now))
        st.button("Kesin Hesabı Çalıştır", disabled=True, type="primary")
    else:
        if st.button("Kesin Hesabı Çalıştır", type="primary"):
            try:
                gate.ensure_ready()
                def _fv(key: str, default=None):
                    fld = gate.fields.get(key)
                    return default if fld is None else fld.value

                parcel = Parcel(
                    ilce=str(_fv("ilce", "Kadıköy") or "Kadıköy"),
                    mahalle=str(_fv("mahalle", "") or ""),
                    ada=str(_fv("ada", "") or ""),
                    parsel=str(_fv("parsel", "") or ""),
                    parsel_alan_m2=float(_fv("parsel_alan_m2")),
                    taks=_fv("taks"),
                    kaks=float(_fv("kaks")),
                    yencok=_fv("yencok"),
                    kat_adedi=_fv("kat_adedi"),
                )
                sel_r = regions[st.session_state.region_key]
                parsed_units = _df_to_units(st.session_state.units_df)
                ser_cfg = SerefiyeConfig.from_dict(st.session_state.serefiye_cfg)
                result = calculate_offer(
                    parcel=parcel,
                    region=sel_r,
                    units=parsed_units,
                    malik_payi=st.session_state.malik_payi,
                    brut_katsayi=st.session_state.brut_katsayi,
                    serefiye=ser_cfg,
                    approvals=gate.events,
                    extra_warnings=st.session_state.pdf_warnings,
                )
                st.session_state.result = result
                st.success("Teklif hesaplandı!")
            except MissingDataError as exc:
                st.error(str(exc))
            except Exception as exc:
                st.error(f"Hesaplama hatası: {exc}")

    res = st.session_state.result
    if res is not None:
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Emsal Alanı", f"{format_tr(res.emsal_alan, 2)} m²")
        m2.metric("Brüt İnşaat Alanı", f"{format_tr(res.brut_alan, 2)} m²")
        m3.metric("Malik Toplam Hakkı", f"{format_tr(res.malik_m2, 2)} m²", format_pct(res.malik_payi, 1))
        m4.metric("Müteahhit Payı", f"{format_tr(res.muteahhit_m2, 2)} m²", format_pct(1.0 - res.malik_payi, 1))

        if res.warnings:
            for w in res.warnings:
                st.warning(f"⚠️ {w}")

        st.markdown("### Dağılım Şeması")
        table_rows = [
            {
                "Malik": r.malik_adi,
                "Mevcut Birimler": r.mevcut_birimler,
                "Mevcut m²": r.mevcut_toplam_m2,
                "Hisse (%)": round(r.hisse_orani * 100, 2),
                "Hedef m²": r.hedef_m2,
                "Yeni Slot": f"{r.yeni_slot_id} ({r.yeni_slot_tur})",
                "Şerefiye": r.yeni_katsayi,
                "Yeni m²": r.yeni_m2,
                "m² Farkı": r.m2_farki,
                "Değer Farkı (%)": r.deger_farki_pct,
            }
            for r in res.rows
        ]
        st.dataframe(pd.DataFrame(table_rows), use_container_width=True, hide_index=True)

        st.caption(
            f"**Toplam Yeni Malik m²:** {format_tr(sum(r.yeni_m2 for r in res.rows), 2)} m² "
            f"(Hedef: {format_tr(res.malik_m2, 2)} m²) | "
            f"**Dağılım Esası:** {'Arsa Payı' if res.dagitim_baz == 'arsa_payi' else 'Mevcut m² × Şerefiye Değeri'}"
        )
        st.info("Bu bir öneridir, kesin teklif değildir.")

        chart_df = pd.DataFrame(
            {
                "Malik": [r.malik_adi for r in res.rows],
                "Hedef m²": [r.hedef_m2 for r in res.rows],
                "Yeni m²": [r.yeni_m2 for r in res.rows],
            }
        ).set_index("Malik")
        st.bar_chart(chart_df)

        md_out = to_markdown(res)
        json_out = to_json(res)
        d1, d2 = st.columns(2)
        d1.download_button(
            "📄 Markdown Teklif İndir (.md)",
            data=md_out.encode("utf-8"),
            file_name=f"teklif_{res.parcel.ada or 'ada'}_{res.parcel.parsel or 'parsel'}.md",
            mime="text/markdown",
            use_container_width=True,
        )
        d2.download_button(
            "📦 JSON Çıktısı İndir (.json)",
            data=json_out.encode("utf-8"),
            file_name=f"teklif_{res.parcel.ada or 'ada'}_{res.parcel.parsel or 'parsel'}.json",
            mime="application/json",
            use_container_width=True,
        )

# --- 7. ONAY KAYITLARI ---
with tab_audit:
    st.subheader("Onay Kayıtları (Audit Log)")
    if gate.events:
        audit_rows = [
            {
                "Zaman": ev.timestamp,
                "Alan": ev.label,
                "İşlem": ev.action,
                "Kaynak": ev.source,
                "Eski Değer": str(ev.old_value) if ev.old_value is not None else "—",
                "Yeni Değer": str(ev.new_value) if ev.new_value is not None else "—",
            }
            for ev in reversed(gate.events)
        ]
        st.dataframe(pd.DataFrame(audit_rows), use_container_width=True, hide_index=True)
    else:
        st.info("Henüz kayıtlı onay olayı yok.")
