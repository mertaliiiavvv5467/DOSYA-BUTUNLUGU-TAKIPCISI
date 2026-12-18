# 🛡️ Dosya Bütünlüğü Takipçisi (FIM)

Seçilen bir klasördeki dosyaları **gerçek zamanlı** izleyen; eklenen, silinen, değiştirilen ve yeniden adlandırılan dosyaları tespit edip kaydeden, şüpheli durumlarda **alarm** veren ve hepsini bir **web kontrol panelinde** gösteren bir güvenlik aracı.

## Özellikler

- **İçerik tabanlı bütünlük kontrolü:** Her dosyanın SHA-256 parmak izi tutulur. Değişiklik, kolayca sahte gösterilebilen tarihe göre değil, içeriğe göre tespit edilir.
- **Gerçek zamanlı izleme:** Değişiklikler 1–3 saniye içinde yakalanır. Program kapalıyken olan değişiklikler de açılışta tespit edilir.
- **Değişiklik geçmişi:** Her olay; zaman, tür, dosya, eski ve yeni hash ile SQLite veritabanına kaydedilir.
- **Alarm sistemi:** 4 kural ve Windows bildirimi. Fidye yazılımı davranışı tespit edilir.
- **Kontrol paneli:** Sayaçlar, zaman grafiği, alarm yönetimi, filtrelenebilir geçmiş ve CSV dışa aktarma. 3 saniyede bir kendini yeniler.
- **Sahte alarm önleme:** Office geçici dosyaları (`~$...`, `.tmp`) yok sayılır, tekrarlanan olaylar birleştirilir (debounce).

## Mimari

```
┌─────────────┐   yazar    ┌──────────────┐   okur    ┌───────────────┐
│ monitor.py  │ ─────────► │   fim.db     │ ◄──────── │ dashboard.py  │
│ (izleyici)  │            │   (SQLite)   │           │ (kontrol      │
│      │      │            │  baseline    │           │  paneli)      │
│      ▼      │            │  events      │           └───────────────┘
│  alerts.py  │ ─────────► │  alerts      │
│  (alarmlar) │            └──────────────┘
└─────────────┘
```

| Dosya | Görevi |
|---|---|
| `database.py` | SQLite veritabanı işlemleri (baseline, olaylar, alarmlar) |
| `scanner.py` | Klasör tarama, SHA-256 hesaplama, karşılaştırma |
| `monitor.py` | Gerçek zamanlı izleme (watchdog) |
| `alerts.py` | Alarm kuralları ve Windows bildirimleri |
| `dashboard.py` | Streamlit kontrol paneli |
| `test_saldiri.py` | Sunum için saldırı simülasyonu |
| `baslat.bat` | İzleyiciyi ve paneli tek tıkla başlatır |

## Kurulum

Python 3.10 veya üstü gerekir.

```
pip install watchdog streamlit pandas plotly winotify
```

## Kullanım

**En kolay yol:** `baslat.bat` dosyasına çift tıkla. İzleyici ve kontrol paneli ayrı pencerelerde açılır, panel tarayıcıda `http://localhost:8501` adresinde görünür.

**Elle başlatma:**

```
python monitor.py                 # izleyici
streamlit run dashboard.py        # kontrol paneli (ayrı terminalde)
```

**Tek seferlik kontrol (izleyici olmadan):**

```
python scanner.py baseline        # klasörün temiz halini kaydet
python scanner.py kontrol         # farkları bul
python scanner.py gecmis          # son olayları listele
```

Varsayılan izlenen klasör `Belgeler\fim_test`'tir. Başka bir klasör için yolu sona ekle: `python monitor.py "C:\baska\klasor"`.

## Alarm kuralları

| Kural | Ne zaman? | Seviye |
|---|---|---|
| Toplu değişiklik | 10 saniyede 20 veya daha fazla dosya değişirse (fidye yazılımı davranışı) | 🔴 KRİTİK |
| Kritik dosya | `.ini`, `.config`, `*sifre*`, `*password*`, `hosts` dosyaları değişir veya silinirse | 🔴 KRİTİK |
| Şüpheli dosya | `.exe`, `.dll`, `.bat`, `.ps1`, `.vbs` gibi çalıştırılabilir bir dosya belirirse | 🟠 ORTA |
| Uzantı değişti | `rapor.docx` → `rapor.docx.locked` gibi uzantı değişimlerinde | 🟠 ORTA |

Kurallar `alerts.py` dosyasının başındaki **AYARLAR** bölümünden değiştirilebilir.

## Demo

İzleyici çalışırken:

```
python test_saldiri.py
```

Menüden bir senaryo seç: kritik dosya kurcalama, zararlı program bırakma, fidye yazılımı ya da hepsi sırayla. Script sadece `demo_` ile başlayan dosyalar oluşturur. **5) Temizlik** seçeneği de yalnızca bu dosyaları siler.

## Bilinen sınırlamalar

- **2 saniyeden kısa yaşayan dosyalar kaydedilmez.** İzleyici, bir dosya sakinleşene kadar bekler (debounce). Bu süre içinde oluşturulup silinen bir dosya geçmişe girmez.
- **Program kapalıyken olan değişiklikler** açılışta geçmişe kaydedilir ama alarm üretmez.
- **Kayıtlar kurcalamaya karşı korumasızdır.** Bilgisayarda yetkisi olan bir saldırgan `fim.db` dosyasını silebilir veya değiştirebilir. Gerçek ürünlerde kayıtlar uzak bir sunucuya gönderilir veya hash zinciriyle korunur.
- **Aynı anda tek klasör** izlenir. Klasör değiştirildiğinde baseline yenilenmelidir.
- Bildirimler **yalnızca Windows'ta** çalışır.

## Geliştirme fikirleri

- Kayıtları hash zinciriyle birbirine bağlayıp kurcalamayı tespit etmek
- Telegram veya e-posta ile alarm göndermek
- Windows servisi olarak açılışta otomatik çalıştırmak
- Birden fazla klasörü aynı anda izlemek
