# Kadıköy Kentsel Dönüşüm Teklif Motoru (1. Aşama)

Kadıköy ilçesindeki kentsel dönüşüm projeleri için imar belgesinden (PDF) veri
çıkarımı, bölge bazlı paylaşım oranı önerisi, şerefiye katsayılı adil dağılım
şeması ve standart teklif çıktısı (**Markdown + JSON**) üreten web ve komut
satırı uygulamasıdır.

> **Kapsam Notu:** Bu sürüm yalnızca 1. aşamayı (teklif verme) kapsar.
> Fikirtepe modülü ve imalat maliyet hesabı (2. aşama) bu sürümde devre dışıdır.

## Kurulum

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Çalıştırma

### 1. Web Arayüzü (Streamlit)

```bash
streamlit run app.py
```

Sol menüdeki **"Demo Verisini Yükle (Caddebostan)"** butonu ile örnek veriyle
sıfırdan test edebilirsiniz.

### 2. Komut Satırı (CLI) — Demo Modu

```bash
python3 -m kadikoy_teklif.cli --demo --out-dir outputs
```

### 3. Komut Satırı (CLI) — PDF + CSV ile

```bash
python3 -m kadikoy_teklif.cli \
  --pdf imar_durum.pdf \
  --units-csv mevcut_birimler.csv \
  --out-dir outputs
```

## Testleri Çalıştırma

```bash
pytest -v
```

## Yapılandırma

Bölge oranları, mahalle eşlemeleri ve varsayılan şerefiye katsayıları kod içine
sabit yazılmamıştır; [config/regions.json](config/regions.json) dosyasından
doğrudan güncellenebilir.

## Yasal Uyarı

- Uygulama karar destek amaçlıdır; kesin teklif niteliği taşımaz.
- Üretilen oranlar öneridir; nihai sözleşme müzakere ile belirlenir.
- Maliklere ait kişisel veriler KVKK kapsamında işlenmelidir.
- 6306 sayılı Kanun ve ilgili yönetmeliklere tabidir; hukuki danışmanlık yerine geçmez.
