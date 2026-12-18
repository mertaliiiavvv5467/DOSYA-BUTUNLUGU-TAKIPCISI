import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

# Veritabanı dosyası, bu kod dosyasıyla aynı klasörde (fim/) duracak
DB_YOLU = Path(__file__).parent / "fim.db"


@contextmanager
def baglan():
    """Veritabanına bağlanır, iş bitince kaydedip bağlantıyı kapatır."""
    conn = sqlite3.connect(DB_YOLU, timeout=10)
    conn.row_factory = sqlite3.Row  # Sonuçlara s["yol"] gibi isimle erişmek için
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def tablolari_olustur():
    """Tablolar yoksa oluşturur. Varsa hiçbir şeye dokunmaz."""
    with baglan() as conn:
        # WAL modu: izleyici yazarken panel aynı anda okuyabilsin diye
        conn.execute("PRAGMA journal_mode=WAL")
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS baseline (
                yol             TEXT PRIMARY KEY,
                hash            TEXT NOT NULL,
                boyut           INTEGER,
                degisim_zamani  REAL
            );

            CREATE TABLE IF NOT EXISTS events (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                zaman      TEXT NOT NULL,
                tur        TEXT NOT NULL,
                yol        TEXT NOT NULL,
                eski_hash  TEXT,
                yeni_hash  TEXT
            );

            CREATE TABLE IF NOT EXISTS alerts (
                id        INTEGER PRIMARY KEY AUTOINCREMENT,
                zaman     TEXT NOT NULL,
                seviye    TEXT NOT NULL,
                kural     TEXT NOT NULL,
                aciklama  TEXT,
                goruldu   INTEGER DEFAULT 0
            );
        """)


# ---------------- BASELINE (dosyaların "temiz" hali) ----------------

def baseline_kaydet(dosyalar):
    """Eski baseline'ı siler, verilen dosya listesini yeni baseline yapar.
    dosyalar = { "yol": {"hash": ..., "boyut": ..., "degisim_zamani": ...}, ... }
    """
    with baglan() as conn:
        conn.execute("DELETE FROM baseline")
        conn.executemany(
            "INSERT INTO baseline (yol, hash, boyut, degisim_zamani) VALUES (?, ?, ?, ?)",
            [(yol, b["hash"], b["boyut"], b["degisim_zamani"]) for yol, b in dosyalar.items()],
        )


def baseline_getir():
    """Kayıtlı baseline'ı sözlük olarak döndürür."""
    with baglan() as conn:
        satirlar = conn.execute("SELECT * FROM baseline").fetchall()
    return {
        s["yol"]: {"hash": s["hash"], "boyut": s["boyut"], "degisim_zamani": s["degisim_zamani"]}
        for s in satirlar
    }


def baseline_guncelle(yol, hash_degeri, boyut, degisim_zamani):
    """Tek bir dosyanın baseline kaydını ekler veya günceller (Faz 2'de lazım olacak)."""
    with baglan() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO baseline (yol, hash, boyut, degisim_zamani) VALUES (?, ?, ?, ?)",
            (yol, hash_degeri, boyut, degisim_zamani),
        )


def baseline_sil(yol):
    """Tek bir dosyayı baseline'dan çıkarır (Faz 2'de lazım olacak)."""
    with baglan() as conn:
        conn.execute("DELETE FROM baseline WHERE yol = ?", (yol,))


# ---------------- OLAYLAR (değişiklik geçmişi) ----------------

def olay_ekle(tur, yol, eski_hash=None, yeni_hash=None):
    """Bir değişikliği geçmişe kaydeder. tur: EKLENDI / SILINDI / DEGISTI / TASINDI"""
    zaman = datetime.now().isoformat(sep=" ", timespec="seconds")
    with baglan() as conn:
        conn.execute(
            "INSERT INTO events (zaman, tur, yol, eski_hash, yeni_hash) VALUES (?, ?, ?, ?, ?)",
            (zaman, tur, yol, eski_hash, yeni_hash),
        )


def olaylari_getir(limit=100):
    """En yeni olaylar en üstte olacak şekilde geçmişi döndürür."""
    with baglan() as conn:
        satirlar = conn.execute(
            "SELECT * FROM events ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(s) for s in satirlar]

# ---------------- ALARMLAR ----------------

def alarm_ekle(seviye, kural, aciklama):
    """Bir alarmı kaydeder. seviye: DUSUK / ORTA / KRITIK"""
    zaman = datetime.now().isoformat(sep=" ", timespec="seconds")
    with baglan() as conn:
        conn.execute(
            "INSERT INTO alerts (zaman, seviye, kural, aciklama) VALUES (?, ?, ?, ?)",
            (zaman, seviye, kural, aciklama),
        )


def alarmlari_getir(limit=100, sadece_gorulmemis=False):
    """En yeni alarmlar en üstte olacak şekilde alarmları döndürür."""
    sorgu = "SELECT * FROM alerts"
    if sadece_gorulmemis:
        sorgu += " WHERE goruldu = 0"
    sorgu += " ORDER BY id DESC LIMIT ?"
    with baglan() as conn:
        satirlar = conn.execute(sorgu, (limit,)).fetchall()
    return [dict(s) for s in satirlar]


def alarm_goruldu(alarm_id):
    """Alarmı 'görüldü' olarak işaretler."""
    with baglan() as conn:
        conn.execute("UPDATE alerts SET goruldu = 1 WHERE id = ?", (alarm_id,))


# Bu dosya doğrudan çalıştırılırsa (python database.py) veritabanını kurar
if __name__ == "__main__":
    tablolari_olustur()
    print(f"Veritabanı hazır: {DB_YOLU}")