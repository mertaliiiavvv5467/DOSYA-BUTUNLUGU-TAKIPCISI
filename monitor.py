import os
import queue
import sys
import time
from datetime import datetime
from pathlib import Path

from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

import database
from alerts import AlarmMotoru
from scanner import (VARSAYILAN_KLASOR, baseline_olustur, hash_hesapla,
                     kontrol_et, yok_sayilsin_mi)

BEKLEME_SURESI = 1.0   # Bir dosyada 1 sn boyunca yeni olay olmazsa işlenir
MAKS_DENEME = 10       # Kilitli dosyayı en fazla kaç kez tekrar denesin


def yaz(simge, tur, yol):
    """Olayı ekrana saatle birlikte yazar."""
    saat = datetime.now().strftime("%H:%M:%S")
    print(f"[{saat}] {simge} {tur:<8} {yol}", flush=True)


class OlayYakalayici(FileSystemEventHandler):
    """watchdog'un bildirdiği olayları sadece kuyruğa atar.
    Asıl işi ana döngü yapar; böylece her şey tek bir yerden, sırayla işlenir."""

    def __init__(self, kuyruk):
        self.kuyruk = kuyruk

    def on_created(self, event):
        self.kuyruk.put(("degisiklik", event.src_path))

    def on_modified(self, event):
        if not event.is_directory:  # Klasörün "değişti" olayı işe yaramaz, atla
            self.kuyruk.put(("degisiklik", event.src_path))

    def on_deleted(self, event):
        self.kuyruk.put(("degisiklik", event.src_path))

    def on_moved(self, event):
        self.kuyruk.put(("tasindi", event.src_path, event.dest_path))


class Izleyici:
    def __init__(self, klasor):
        self.klasor = klasor
        self.baseline = database.baseline_getir()  # Hızlı erişim için bellekte kopya
        self.bekleyenler = {}  # yol -> (son olay zamanı, deneme sayısı)
        self.alarm = AlarmMotoru()

    @staticmethod
    def tam_yol(yol):
        return str(Path(yol).resolve())

    def kaydet(self, yol, hash_degeri):
        """Dosyanın yeni halini baseline'a yazar (bellek + veritabanı)."""
        bilgi = os.stat(yol)
        self.baseline[yol] = {"hash": hash_degeri, "boyut": bilgi.st_size,
                              "degisim_zamani": bilgi.st_mtime}
        database.baseline_guncelle(yol, hash_degeri, bilgi.st_size, bilgi.st_mtime)

    def cikar(self, yol):
        """Dosyayı baseline'dan siler, eski kaydını döndürür."""
        eski = self.baseline.pop(yol, None)
        if eski:
            database.baseline_sil(yol)
        return eski

    def yolu_isle(self, yol):
        """Bir yolun şu anki halini baseline ile karşılaştırır.
        True: iş bitti. False: dosya kilitli, sonra tekrar denenmeli."""
        p = Path(yol)

        # Yeni bir klasör geldiyse (ör. kopyalandıysa) içindeki her dosyayı işle
        if p.is_dir():
            for alt in p.rglob("*"):
                if alt.is_file():
                    self.yolu_isle(self.tam_yol(alt))
            return True

        # Dosya var: eklenmiş mi, değişmiş mi?
        if p.is_file():
            if yok_sayilsin_mi(p):
                return True
            yeni_hash = hash_hesapla(p)
            if yeni_hash is None:
                return False  # Dosya hâlâ yazılıyor/kilitli
            eski = self.baseline.get(yol)
            if eski is None:
                tur, simge, gorunen = "EKLENDI", "[+]", "EKLENDİ"
            elif eski["hash"] != yeni_hash:
                tur, simge, gorunen = "DEGISTI", "[~]", "DEĞİŞTİ"
            else:
                return True  # İçerik aynı (sadece kaydet'e basılmış), olay değil
            try:
                self.kaydet(yol, yeni_hash)
            except OSError:
                return False
            database.olay_ekle(tur, yol, eski["hash"] if eski else None, yeni_hash)
            yaz(simge, gorunen, yol)
            self.alarm.olay_geldi(tur, yol)
            return True

        # Dosya yok: silinmiş. Bu bir klasörse içindeki tüm dosyalar da silinmiştir.
        onek = yol + os.sep
        silinenler = [k for k in self.baseline if k == yol or k.startswith(onek)]
        for k in silinenler:
            eski = self.cikar(k)
            database.olay_ekle("SILINDI", k, eski["hash"], None)
            yaz("[-]", "SİLİNDİ", k)
            self.alarm.olay_geldi("SILINDI", k)
        return True

    def tasimayi_isle(self, kaynak, hedef):
        """Yeniden adlandırma/taşıma olayını işler."""
        kaynak, hedef = self.tam_yol(kaynak), self.tam_yol(hedef)
        gercek_tasima = (
            kaynak in self.baseline
            and Path(hedef).is_file()
            and not yok_sayilsin_mi(kaynak)
            and not yok_sayilsin_mi(hedef)
        )
        if gercek_tasima:
            yeni_hash = hash_hesapla(hedef)
            if yeni_hash is not None:
                try:
                    self.kaydet(hedef, yeni_hash)
                except OSError:
                    pass
                else:
                    eski = self.cikar(kaynak)
                    database.olay_ekle("TASINDI", f"{kaynak} -> {hedef}", eski["hash"], yeni_hash)
                    yaz("[>]", "TAŞINDI", f"{kaynak} -> {hedef}")
                    self.alarm.olay_geldi("TASINDI", kaynak, hedef)
                    self.bekleyenler.pop(kaynak, None)
                    return
        # Geçici dosya içeren taşımalar (ör. Word'ün kaydetme yöntemi) veya klasör
        # taşımaları: iki ucu da normal değişiklik gibi incele
        simdi = time.time()
        self.bekleyenler[kaynak] = (simdi, 0)
        self.bekleyenler[hedef] = (simdi, 0)

    def calistir(self):
        kuyruk = queue.Queue()
        gozlemci = Observer()
        gozlemci.schedule(OlayYakalayici(kuyruk), str(self.klasor), recursive=True)
        gozlemci.start()
        print(f"İzleniyor: {self.klasor}  ({len(self.baseline)} dosya)")
        print("Durdurmak için Ctrl + C\n", flush=True)

        try:
            while True:
                # 1) Kuyruktaki yeni olayları al
                while not kuyruk.empty():
                    olay = kuyruk.get()
                    if olay[0] == "tasindi":
                        self.tasimayi_isle(olay[1], olay[2])
                    else:
                        self.bekleyenler[self.tam_yol(olay[1])] = (time.time(), 0)

                # 2) Bir süredir sakin olan dosyaları işle (debounce)
                simdi = time.time()
                for yol, (zaman, deneme) in list(self.bekleyenler.items()):
                    if simdi - zaman < BEKLEME_SURESI:
                        continue
                    del self.bekleyenler[yol]
                    if not self.yolu_isle(yol) and deneme < MAKS_DENEME:
                        self.bekleyenler[yol] = (simdi, deneme + 1)

                time.sleep(0.3)
        except KeyboardInterrupt:
            print("\nİzleme durduruldu.")
        finally:
            gozlemci.stop()
            gozlemci.join()


if __name__ == "__main__":
    # Kullanım: python monitor.py            -> varsayılan klasörü izler
    #           python monitor.py "C:\yol"   -> başka bir klasörü izler
    klasor = Path(sys.argv[1]) if len(sys.argv) > 1 else VARSAYILAN_KLASOR
    if not klasor.is_dir():
        print(f"Klasör bulunamadı: {klasor}")
        sys.exit(1)
    klasor = klasor.resolve()

    database.tablolari_olustur()
    if not database.baseline_getir():
        baseline_olustur(klasor)
    else:
        # Program kapalıyken olan değişiklikleri yakala
        print("Program kapalıyken olan değişiklikler kontrol ediliyor...")
        kontrol_et(klasor)
    print()
    Izleyici(klasor).calistir()