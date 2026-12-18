import time
from collections import deque
from fnmatch import fnmatch
from pathlib import Path
from xml.sax.saxutils import escape

from winotify import Notification, audio

import database

# ---------------- AYARLAR ----------------

# Bu dosyalar değişirse/silinirse KRİTİK alarm (* = herhangi bir şey)
KRITIK_DOSYALAR = ["*.ini", "*.config", "*sifre*", "*password*", "hosts"]

# Bu uzantılarda bir dosya eklenirse ORTA alarm (çalıştırılabilir / betik dosyaları)
SUPHELI_UZANTILAR = {".exe", ".dll", ".bat", ".cmd", ".ps1", ".vbs", ".js", ".scr", ".msi"}

# TOPLU_PENCERE saniye içinde TOPLU_ESIK kadar değişiklik olursa KRİTİK alarm
TOPLU_ESIK = 20
TOPLU_PENCERE = 10

# Aynı kural için en az kaç saniye arayla Windows bildirimi gösterilsin
# (alarmlar yine her seferinde kaydedilir, sadece bildirim yağmuru engellenir)
BILDIRIM_ARALIGI = 10

GORUNEN_TUR = {"EKLENDI": "eklendi", "DEGISTI": "değiştirildi",
               "SILINDI": "silindi", "TASINDI": "taşındı/yeniden adlandırıldı"}


def guvenli(metin):
    """Bildirim metnini bozabilecek karakterleri etkisiz hale getirir.
    & < > " -> XML için, ` ve $ -> PowerShell için."""
    metin = escape(metin, {'"': "&quot;"})
    return metin.replace("`", "``").replace("$", "`$")


def bildirim_goster(seviye, kural, aciklama):
    """Windows'un sağ alt köşesinde bildirim gösterir."""
    try:
        bildirim = Notification(
            app_id="Dosya Butunlugu Takipcisi",  # Burada Türkçe karakter desteklenmiyor
            title=guvenli(f"[{seviye}] {kural}"),
            msg=guvenli(aciklama),
            duration="long" if seviye == "KRITIK" else "short",
        )
        bildirim.set_audio(audio.LoopingAlarm if seviye == "KRITIK" else audio.Default, loop=False)
        bildirim.show()
    except Exception as hata:
        print(f"  (Bildirim gösterilemedi: {hata})", flush=True)


class AlarmMotoru:
    def __init__(self):
        self.son_olaylar = deque()     # Son olayların zamanları (toplu değişiklik için)
        self.son_toplu_alarm = 0
        self.son_bildirim = {}         # kural -> son bildirim zamanı

    def alarm(self, seviye, kural, aciklama):
        """Alarmı kaydeder, ekrana yazar ve gerekiyorsa bildirim gösterir."""
        simdi = time.time()
        # Toplu saldırı sürerken tek tek ORTA alarmlar listeyi doldurmasın:
        # hepsi zaten o tek KRİTİK alarmın parçası (dosyalar geçmişte yine görünür)
        saldiri_suruyor = simdi - self.son_toplu_alarm < 60
        if saldiri_suruyor and seviye != "KRITIK":
            return

        database.alarm_ekle(seviye, kural, aciklama)
        print(f"   >>> ALARM [{seviye}] {kural}: {aciklama}", flush=True)

        # KRİTİK bildirimler asla engellenmez; diğerleri için bildirim yağmuru önlenir
        if seviye == "KRITIK" or simdi - self.son_bildirim.get(kural, 0) >= BILDIRIM_ARALIGI:
            self.son_bildirim[kural] = simdi
            bildirim_goster(seviye, kural, aciklama)

    def olay_geldi(self, tur, yol, hedef=None):
        """İzleyici her olayda bunu çağırır. Kuralları sırayla kontrol eder.
        tur: EKLENDI / DEGISTI / SILINDI / TASINDI. hedef: sadece TASINDI için yeni yol."""
        simdi = time.time()
        ad = Path(yol).name
        son_ad = Path(hedef).name if hedef else ad

        # KURAL 1 - Toplu değişiklik (fidye yazılımı davranışı)
        self.son_olaylar.append(simdi)
        while self.son_olaylar and simdi - self.son_olaylar[0] > TOPLU_PENCERE:
            self.son_olaylar.popleft()
        if len(self.son_olaylar) >= TOPLU_ESIK and simdi - self.son_toplu_alarm > 60:
            self.son_toplu_alarm = simdi
            self.alarm("KRITIK", "Toplu değişiklik",
                       f"{TOPLU_PENCERE} saniyede {len(self.son_olaylar)} dosya değişti! "
                       "Fidye yazılımı olabilir.")

        # KURAL 2 - Kritik dosyaya dokunuldu
        if tur != "EKLENDI" and any(fnmatch(ad.lower(), desen) for desen in KRITIK_DOSYALAR):
            self.alarm("KRITIK", "Kritik dosya",
                       f"Korunan dosya {GORUNEN_TUR[tur]}: {ad}")

        # KURAL 3 - Şüpheli (çalıştırılabilir) dosya geldi
        if tur in ("EKLENDI", "TASINDI") and Path(son_ad).suffix.lower() in SUPHELI_UZANTILAR:
            self.alarm("ORTA", "Şüpheli dosya", f"Çalıştırılabilir dosya belirdi: {son_ad}")

        # KURAL 4 - Uzantı değişti (rapor.docx -> rapor.docx.locked)
        if tur == "TASINDI" and Path(ad).suffix.lower() != Path(son_ad).suffix.lower():
            self.alarm("ORTA", "Uzantı değişti", f"{ad} -> {son_ad}")