import hashlib
import sys
from pathlib import Path

import database

# Varsayılan olarak izlenecek klasör (Faz 2'de config.json'a taşıyacağız)
VARSAYILAN_KLASOR = Path.home() / "Documents" / "fim_test"

# Sahte alarm üretmesin diye yok sayılan geçici/sistem dosyaları
YOK_SAYILAN_ONEKLER = ("~$", ".~lock")
YOK_SAYILAN_UZANTILAR = (".tmp", ".swp", ".crdownload", ".part")
YOK_SAYILAN_ISIMLER = ("desktop.ini", "thumbs.db")


def yok_sayilsin_mi(yol):
    """Geçici veya sistem dosyasıysa True döner."""
    ad = Path(yol).name.lower()
    return (
        ad.startswith(YOK_SAYILAN_ONEKLER)
        or ad.endswith(YOK_SAYILAN_UZANTILAR)
        or ad in YOK_SAYILAN_ISIMLER
    )


def hash_hesapla(yol):
    """Dosyanın SHA-256 parmak izini çıkarır.
    Büyük dosyalar belleği doldurmasın diye 64 KB'lık parçalar halinde okunur.
    Dosya kilitliyse veya bu arada silindiyse None döner."""
    sha = hashlib.sha256()
    try:
        with open(yol, "rb") as f:
            while parca := f.read(65536):
                sha.update(parca)
        return sha.hexdigest()
    except (PermissionError, FileNotFoundError, OSError):
        return None


def klasoru_tara(klasor):
    """Klasördeki (alt klasörler dahil) tüm dosyaları tarar.
    Dönüş: { "tam_yol": {"hash": ..., "boyut": ..., "degisim_zamani": ...}, ... }"""
    sonuc = {}
    for yol in Path(klasor).rglob("*"):
        if not yol.is_file() or yok_sayilsin_mi(yol):
            continue
        hash_degeri = hash_hesapla(yol)
        if hash_degeri is None:
            print(f"  [!] Okunamadı, atlandı: {yol}")
            continue
        bilgi = yol.stat()
        sonuc[str(yol.resolve())] = {
            "hash": hash_degeri,
            "boyut": bilgi.st_size,
            "degisim_zamani": bilgi.st_mtime,
        }
    return sonuc


def karsilastir(eski, yeni):
    """İki tarama sonucunu karşılaştırır.
    Dönüş: (eklenenler, silinenler, degisenler) - hepsi dosya yolu listesi"""
    eklenenler = sorted(yeni.keys() - eski.keys())
    silinenler = sorted(eski.keys() - yeni.keys())
    degisenler = sorted(
        yol for yol in eski.keys() & yeni.keys()
        if eski[yol]["hash"] != yeni[yol]["hash"]
    )
    return eklenenler, silinenler, degisenler


def baseline_olustur(klasor):
    """Klasörün şu anki halini 'temiz hal' olarak kaydeder."""
    print(f"Taranıyor: {klasor}")
    dosyalar = klasoru_tara(klasor)
    database.baseline_kaydet(dosyalar)
    print(f"Baseline oluşturuldu: {len(dosyalar)} dosya kaydedildi.")


def kontrol_et(klasor):
    """Klasörü baseline ile karşılaştırır, farkları ekrana ve geçmişe yazar."""
    eski = database.baseline_getir()
    if not eski:
        print("Henüz baseline yok. Önce: python scanner.py baseline")
        return

    print(f"Kontrol ediliyor: {klasor}")
    yeni = klasoru_tara(klasor)
    eklenenler, silinenler, degisenler = karsilastir(eski, yeni)

    for yol in eklenenler:
        print(f"  [+] EKLENDİ : {yol}")
        database.olay_ekle("EKLENDI", yol, None, yeni[yol]["hash"])
    for yol in silinenler:
        print(f"  [-] SİLİNDİ : {yol}")
        database.olay_ekle("SILINDI", yol, eski[yol]["hash"], None)
    for yol in degisenler:
        print(f"  [~] DEĞİŞTİ : {yol}")
        database.olay_ekle("DEGISTI", yol, eski[yol]["hash"], yeni[yol]["hash"])

    toplam = len(eklenenler) + len(silinenler) + len(degisenler)
    if toplam == 0:
        print("Değişiklik yok. Tüm dosyalar sağlam.")
    else:
        print(f"Toplam {toplam} değişiklik bulundu ve geçmişe kaydedildi.")
        # Aynı değişiklik bir sonraki kontrolde tekrar bildirilmesin diye
        # şu anki hal yeni baseline olur. Eski hal geçmişte saklı kalır.
        database.baseline_kaydet(yeni)


if __name__ == "__main__":
    # Kullanım:
    #   python scanner.py baseline   -> temiz hali kaydet
    #   python scanner.py kontrol    -> farkları bul
    #   python scanner.py gecmis     -> son olayları listele
    # İstersen sonuna klasör yolu ekleyebilirsin: python scanner.py kontrol "C:\baska\klasor"
    if len(sys.argv) < 2 or sys.argv[1] not in ("baseline", "kontrol", "gecmis"):
        print("Kullanım: python scanner.py [baseline | kontrol | gecmis] [klasör]")
        sys.exit(1)

    komut = sys.argv[1]
    klasor = Path(sys.argv[2]) if len(sys.argv) > 2 else VARSAYILAN_KLASOR

    database.tablolari_olustur()

    if komut == "gecmis":
        for o in database.olaylari_getir(20):
            print(f"  {o['zaman']}  {o['tur']:<8}  {o['yol']}")
        sys.exit(0)

    if not klasor.is_dir():
        print(f"Klasör bulunamadı: {klasor}")
        sys.exit(1)

    if komut == "baseline":
        baseline_olustur(klasor)
    else:
        kontrol_et(klasor)