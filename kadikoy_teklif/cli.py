"""Komut satırı arayüzü (CLI) — Kadıköy Kentsel Dönüşüm Teklif Motoru."""

from __future__ import annotations

import argparse
import csv
from pathlib import Path
from typing import List

from .demo import get_demo_data
from .engine import calculate_offer
from .models import ExistingUnit, FieldSource, Parcel
from .pdf_reader import extract_from_pdf
from .regions import detect_region
from .report import to_json, to_markdown
from .utils import parse_tr_float, parse_tr_int


def _parse_bool(val: str | None) -> bool:
    if not val:
        return False
    return val.strip().lower() in ("1", "true", "evet", "var", "e", "y", "yes")


def load_units_from_csv(path: Path) -> List[ExistingUnit]:
    units: List[ExistingUnit] = []
    with path.open("r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for idx, row in enumerate(reader, start=1):
            arsa_raw = row.get("arsa_payi")
            units.append(
                ExistingUnit(
                    id=(row.get("id") or f"B-{idx}").strip(),
                    tur=(row.get("tur") or "daire").strip(),
                    m2=parse_tr_float(row.get("m2")) or 0.0,
                    kat=parse_tr_int(row.get("kat")) or 0,
                    cephe=(row.get("cephe") or "ara").strip(),
                    manzara=(row.get("manzara") or "yok").strip(),
                    balkon=_parse_bool(row.get("balkon")),
                    otopark=_parse_bool(row.get("otopark")),
                    arsa_payi=parse_tr_float(arsa_raw) if arsa_raw else None,
                    malik_adi=(row.get("malik_adi") or "").strip() or None,
                )
            )
    return units


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="kadikoy-teklif",
        description="Kadıköy Kentsel Dönüşüm Teklif Motoru (1. Aşama)",
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Örnek Caddebostan verisiyle sıfır kurulumla çalıştır.",
    )
    parser.add_argument("--pdf", type=str, help="İmar belgesi PDF yolu.")
    parser.add_argument("--units-csv", type=str, help="Mevcut bağımsız bölüm CSV yolu.")
    parser.add_argument("--mahalle", type=str, help="Mahalle adı (bölge tespiti için).")
    parser.add_argument("--parsel-alan", type=float, help="Parsel alanı (m²).")
    parser.add_argument("--kaks", type=float, help="KAKS / Emsal değeri.")
    parser.add_argument("--malik-payi", type=float, help="Malik payı (örn. 0.60).")
    parser.add_argument("--brut-katsayi", type=float, help="Brüt katsayı (varsayılan 1.30).")
    parser.add_argument(
        "--out-dir",
        type=str,
        default="outputs",
        help="Markdown ve JSON çıktı klasörü (varsayılan: outputs).",
    )
    parser.add_argument(
        "--print-md",
        action="store_true",
        help="Markdown çıktısını ekrana da yazdır.",
    )
    return parser


def main(argv: List[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.demo:
        parcel, region, units, gate, warnings = get_demo_data()
        gate.ensure_ready()
        result = calculate_offer(
            parcel=parcel,
            region=region,
            units=units,
            malik_payi=args.malik_payi,
            brut_katsayi=args.brut_katsayi,
            approvals=gate.events,
            extra_warnings=warnings,
        )
    else:
        if not args.pdf and not (args.mahalle and args.parsel_alan and args.kaks):
            parser.error("Ya --demo kullanın ya da --pdf / (--mahalle --parsel-alan --kaks) bilgilerini verin.")
        if not args.units_csv:
            parser.error("Demo dışı modda --units-csv zorunludur.")

        warnings: List[str] = []
        extracted = {}
        if args.pdf:
            pdf_res = extract_from_pdf(args.pdf)
            extracted = pdf_res.fields
            warnings.extend(pdf_res.warnings)

        mahalle = args.mahalle or (extracted.get("mahalle").value if "mahalle" in extracted else "") or ""
        parsel_alan = args.parsel_alan or (
            extracted["parsel_alan_m2"].value if "parsel_alan_m2" in extracted else None
        )
        kaks = args.kaks or (extracted["kaks"].value if "kaks" in extracted else None)
        taks = extracted["taks"].value if "taks" in extracted else None
        yencok = extracted["yencok"].value if "yencok" in extracted else None
        kat_adedi = extracted["kat_adedi"].value if "kat_adedi" in extracted else None
        ada = extracted["ada"].value if "ada" in extracted else ""
        parsel_no = extracted["parsel"].value if "parsel" in extracted else ""

        parcel = Parcel(
            ilce="Kadıköy",
            mahalle=str(mahalle),
            ada=str(ada or ""),
            parsel=str(parsel_no or ""),
            parsel_alan_m2=parsel_alan,
            taks=taks,
            kaks=kaks,
            yencok=yencok,
            kat_adedi=kat_adedi,
        )
        region, reg_warnings = detect_region(parcel.mahalle)
        warnings.extend(reg_warnings)
        units = load_units_from_csv(Path(args.units_csv))

        result = calculate_offer(
            parcel=parcel,
            region=region,
            units=units,
            malik_payi=args.malik_payi,
            brut_katsayi=args.brut_katsayi,
            extra_warnings=warnings,
        )

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    md_path = out_dir / "teklif_ozeti.md"
    json_path = out_dir / "teklif_ozeti.json"

    md_text = to_markdown(result)
    json_text = to_json(result)

    md_path.write_text(md_text, encoding="utf-8")
    json_path.write_text(json_text, encoding="utf-8")

    print(f"Teklif başarıyla oluşturuldu:")
    print(f"  - Markdown: {md_path}")
    print(f"  - JSON    : {json_path}")
    print(
        f"  - Emsal: {result.emsal_alan:.2f} m² | Brüt: {result.brut_alan:.2f} m² | "
        f"Malik: {result.malik_m2:.2f} m² | Müteahhit: {result.muteahhit_m2:.2f} m²"
    )
    if args.print_md:
        print("\n" + md_text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
