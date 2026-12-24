"""Teklif dosyası üretici (Markdown ve JSON çıktıları)."""

from __future__ import annotations

import json
from typing import Any

from .models import OfferResult
from .utils import format_pct, format_tr


def _fmt_val(val: Any) -> str:
    if val is None or val == "":
        return "—"
    if isinstance(val, float):
        return format_tr(val, 2)
    if isinstance(val, (list, dict)):
        return f"({len(val)} kayıt)"
    return str(val)


def to_markdown(result: OfferResult) -> str:
    """OfferResult nesnesini şartname 9.1 şablonuna uygun Markdown teklifine dönüştürür."""
    p = result.parcel
    r = result.region
    ada_parsel = f"{p.ada or '—'}/{p.parsel or '—'}"
    dagitim_lbl = (
        "Arsa Payı"
        if result.dagitim_baz == "arsa_payi"
        else "Mevcut m² × Şerefiye Değeri"
    )

    lines = [
        "# Kentsel Dönüşüm Teklif Özeti (1. Aşama)",
        "",
        f"**Bölge:** {r.name}",
        f"**Ada/Parsel:** {ada_parsel} — {p.mahalle or '—'}, {p.ilce}",
        f"**Tarih:** {result.created_at}",
        "",
        "## 1. Parsel ve İmar",
        "",
        "| Parametre | Değer |",
        "|---|---|",
        f"| İlçe / Mahalle | {p.ilce} / {p.mahalle or '—'} |",
        f"| Ada / Parsel | {ada_parsel} |",
        f"| Parsel Alanı | {format_tr(p.parsel_alan_m2, 2)} m² |",
        f"| TAKS | {format_tr(p.taks, 2) if p.taks is not None else '—'} |",
        f"| KAKS (Emsal) | {format_tr(p.kaks, 2)} |",
        f"| Yençok | {format_tr(p.yencok, 2) + ' m' if p.yencok is not None else '—'} |",
        f"| Kat Adedi | {p.kat_adedi if p.kat_adedi is not None else '—'} |",
        "",
        "## 2. Paylaşım Önerisi",
        "",
        "| Parametre | Değer |",
        "|---|---|",
        f"| Bölge | {r.name} (`{r.key}`) |",
        f"| Malik Payı | {format_pct(result.malik_payi, 1)} |",
        f"| Müteahhit Payı | {format_pct(1.0 - result.malik_payi, 1)} |",
        f"| Brüt Katsayı | {format_tr(result.brut_katsayi, 2)} |",
        f"| Bölge Önerilen Aralık | {format_pct(r.malik_payi_min, 0)} – {format_pct(r.malik_payi_max, 0)} |",
        f"| Dağılım Esası | {dagitim_lbl} |",
        "",
        "## 3. Hesap Özeti",
        "",
        "| Kalem | Alan (m²) |",
        "|---|---|",
        f"| Emsal İnşaat Alanı | {format_tr(result.emsal_alan, 2)} m² |",
        f"| Brüt İnşaat Alanı | {format_tr(result.brut_alan, 2)} m² |",
        f"| Malik Toplam Hakkı | {format_tr(result.malik_m2, 2)} m² |",
        f"| Müteahhit Payı | {format_tr(result.muteahhit_m2, 2)} m² |",
        "",
        "## 4. Dağılım Şeması",
        "",
        "| Malik | Mevcut | Hisse | m² Hakkı | Yeni Slot | Şerefiye | Yeni m² | m² Farkı | Değer Farkı |",
        "|---|---|---|---|---|---|---|---|---|",
    ]

    for row in result.rows:
        m2_fark = f"{'+' if row.m2_farki > 0 else ''}{format_tr(row.m2_farki, 2)}"
        deg_fark = f"{'+' if row.deger_farki_pct > 0 else ''}{format_tr(row.deger_farki_pct, 2)}%"
        lines.append(
            f"| {row.malik_adi} | {row.mevcut_birimler} | {format_pct(row.hisse_orani, 2)} | "
            f"{format_tr(row.hedef_m2, 2)} | {row.yeni_slot_id} ({row.yeni_slot_tur}) | "
            f"{format_tr(row.yeni_katsayi, 2)} | {format_tr(row.yeni_m2, 2)} | {m2_fark} | {deg_fark} |"
        )

    toplam_yeni_m2 = sum(rw.yeni_m2 for rw in result.rows)
    lines.extend([
        f"| **TOPLAM** | — | **%100,00** | **{format_tr(result.malik_m2, 2)}** | — | — | **{format_tr(toplam_yeni_m2, 2)}** | — | — |",
        "",
        "> Bu bir öneridir, kesin teklif değildir. Dağılım şeması kullanıcı tarafından değiştirilebilir.",
        "",
        "## 5. Onay Kayıtları",
        "",
    ])

    if result.approvals:
        lines.extend([
            "| Zaman | Alan | İşlem | Kaynak | Eski Değer | Yeni Değer |",
            "|---|---|---|---|---|---|",
        ])
        for ev in result.approvals:
            lines.append(
                f"| {ev.timestamp} | {ev.label} | {ev.action} | {ev.source} | "
                f"{_fmt_val(ev.old_value)} | {_fmt_val(ev.new_value)} |"
            )
    else:
        lines.append("_Kayıtlı onay olayı bulunmuyor._")

    lines.extend(["", "## 6. Uyarılar", ""])
    if result.warnings:
        for w in result.warnings:
            lines.append(f"- ⚠️ {w}")
    else:
        lines.append("_Herhangi bir uyarı bulunmuyor._")

    lines.extend([
        "",
        "---",
        "Fikirtepe modülü bu sürümde devre dışıdır.",
        "",
        "_Not: Uygulama karar destek amaçlıdır; hukuki danışmanlık yerine geçmez. 6306 sayılı Kanun ve KVKK hükümleri saklıdır._",
        "",
    ])
    return "\n".join(lines)


def to_json(result: OfferResult, indent: int = 2) -> str:
    """OfferResult nesnesini UTF-8 JSON metnine dönüştürür."""
    return json.dumps(result.to_dict(), ensure_ascii=False, indent=indent)
