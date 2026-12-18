"""Sunum için saldırı simülasyonu.

Sadece izlenen klasörde 'demo_' ile başlayan dosyalar oluşturur ve değiştirir.
Senin gerçek dosyalarına asla dokunmaz. Çalıştırmadan önce monitor.py açık olmalı.

Kullanım:  python test_saldiri.py        -> menüden seç
           python test_saldiri.py 3      -> doğrudan 3. senaryo
"""
import sys
import time
from pathlib import Path

from scanner import VARSAYILAN_KLASOR

ONEK = "demo_"
BEKLE = 3  # İzleyicinin bir adımı işlemesi için adımlar arası bekleme (saniye)


def baslik(metin):
    print(f"\n=== {metin} ===")


def kritik_dosya(klasor):
    baslik("Senaryo 1: Kritik ayar dosyası kurcalanıyor")
    dosya = klasor / f"{ONEK}ayarlar.ini"
    if not dosya.exists():
        print(f"Hazırlık: {dosya.name} oluşturuluyor...")
        dosya.write_text("port=8080\nadmin=false\n", encoding="utf-8")
        time.sleep(BEKLE)
    print(f"Saldırı: {dosya.name} içine 'admin=true' yazılıyor...")
    with open(dosya, "a", encoding="utf-8") as f:
        f.write("admin=true\n")
    print("Beklenen: KRİTİK alarm 'Kritik dosya'")


def zararli_dosya(klasor):
    baslik("Senaryo 2: Klasöre zararlı program bırakılıyor")
    dosya = klasor / f"{ONEK}trojan.exe"
    dosya.write_bytes(b"MZ - bu sahte bir demo dosyasidir, zararsizdir")
    print(f"Oluşturuldu: {dosya.name}")
    print("Beklenen: ORTA alarm 'Şüpheli dosya'")


def fidye_yazilimi(klasor, adet=25):
    baslik(f"Senaryo 3: Fidye yazılımı ({adet} belge şifreleniyor)")
    print(f"Hazırlık: {adet} belge oluşturuluyor...")
    for i in range(1, adet + 1):
        (klasor / f"{ONEK}belge{i}.txt").write_text(f"Önemli veri #{i}\n", encoding="utf-8")
    time.sleep(BEKLE)
    print("Saldırı: belgeler 'şifreleniyor' (.locked yapılıyor)...")
    for i in range(1, adet + 1):
        kaynak = klasor / f"{ONEK}belge{i}.txt"
        if kaynak.exists():
            kaynak.write_text("X7#k!9@q... (şifreli içerik)\n", encoding="utf-8")
            kaynak.rename(kaynak.with_name(kaynak.name + ".locked"))
        time.sleep(0.05)
    print("Beklenen: KRİTİK alarm 'Toplu değişiklik'")


def temizle(klasor):
    baslik("Temizlik: demo dosyaları siliniyor")
    silinen = 0
    for dosya in klasor.glob(f"{ONEK}*"):
        if dosya.is_file():
            dosya.unlink()
            silinen += 1
    print(f"{silinen} demo dosyası silindi. (Gerçek dosyalarına dokunulmadı.)")


def tam_demo(klasor):
    kritik_dosya(klasor)
    time.sleep(BEKLE)
    zararli_dosya(klasor)
    time.sleep(BEKLE)
    fidye_yazilimi(klasor)


SENARYOLAR = {
    "1": ("Kritik dosya kurcalama", kritik_dosya),
    "2": ("Zararlı program bırakma", zararli_dosya),
    "3": ("Fidye yazılımı saldırısı", fidye_yazilimi),
    "4": ("Tam demo (1 + 2 + 3 sırayla)", tam_demo),
    "5": ("Demo dosyalarını temizle", temizle),
}


if __name__ == "__main__":
    klasor = VARSAYILAN_KLASOR
    if not klasor.is_dir():
        print(f"Klasör bulunamadı: {klasor}")
        sys.exit(1)

    if len(sys.argv) > 1:
        secim = sys.argv[1]
    else:
        print(f"Hedef klasör: {klasor}")
        print("Önce başka bir terminalde 'python monitor.py' çalışıyor olmalı.\n")
        for no, (ad, _) in SENARYOLAR.items():
            print(f"  {no}) {ad}")
        secim = input("\nSeçimin (1-5): ").strip()

    if secim not in SENARYOLAR:
        print("Geçersiz seçim.")
        sys.exit(1)
    SENARYOLAR[secim][1](klasor)
    print("\nBitti. Kontrol panelini ve izleyici terminalini kontrol et.")
