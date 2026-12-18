from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

import database
from scanner import VARSAYILAN_KLASOR, baseline_olustur

st.set_page_config(page_title="Dosya Bütünlüğü Takipçisi", page_icon="🛡️", layout="wide")

# Olay türleri: veritabanındaki ad -> ekranda görünen ad
TUR_ETIKET = {"EKLENDI": "Eklendi", "DEGISTI": "Değişti", "SILINDI": "Silindi", "TASINDI": "Taşındı"}
# Renk körlüğüne karşı test edilmiş palet (sırası önemli, değiştirme).
# Açık ve koyu tema için aynı renklerin o zemine uygun tonları.
TUR_RENK_ACIK = {"Eklendi": "#257de0", "Değişti": "#f47230", "Silindi": "#00b894", "Taşındı": "#f2a600"}
TUR_RENK_KOYU = {"Eklendi": "#338ced", "Değişti": "#e76624", "Silindi": "#00a888", "Taşındı": "#d28e05"}
# Alarm seviyeleri: renk tek başına anlam taşımasın diye simge + yazı
SEVIYE_ETIKET = {"KRITIK": "🔴 KRİTİK", "ORTA": "🟠 ORTA", "DUSUK": "🟡 DÜŞÜK"}

# Zaman aralığı seçenekleri: (ne kadar geriye, grafikte hangi aralıkla gruplansın)
ARALIKLAR = {
    "Son 1 saat": (timedelta(hours=1), "1min"),
    "Son 24 saat": (timedelta(hours=24), "1h"),
    "Son 7 gün": (timedelta(days=7), "1D"),
}

database.tablolari_olustur()


def renkler():
    """Tarayıcı koyu temadaysa koyu tonları, değilse açık tonları döndürür."""
    return TUR_RENK_KOYU if st.context.theme.type == "dark" else TUR_RENK_ACIK


def oku(sql, parametreler=()):
    """SQL sorgusunun sonucunu tablo (DataFrame) olarak döndürür."""
    with database.baglan() as conn:
        return pd.read_sql_query(sql, conn, params=parametreler)


def say(sql, parametreler=()):
    """Tek sayı döndüren sorgular için (COUNT gibi)."""
    return int(oku(sql, parametreler).iloc[0, 0])


def tablo_yuksekligi(satir_sayisi):
    """Tablo az satırlıysa boş satır göstermesin, çoksa en fazla 420 piksel olsun."""
    return min(420, 35 * (satir_sayisi + 1) + 3)


def dosya_adi(yol):
    """Uzun yoldan sadece dosya adını çıkarır. Taşımalarda 'eski -> yeni' gösterir."""
    if " -> " in yol:
        kaynak, hedef = yol.split(" -> ", 1)
        return f"{Path(kaynak).name} → {Path(hedef).name}"
    return Path(yol).name


# ---------------- KENAR ÇUBUĞU ----------------
with st.sidebar:
    st.title("🛡️ FIM")
    st.caption("Dosya Bütünlüğü Takipçisi")
    canli = st.toggle("Canlı yenileme (3 sn)", value=True)

    st.divider()
    st.subheader("Baseline")
    klasor = st.text_input("İzlenen klasör", str(VARSAYILAN_KLASOR))
    if st.button("🔄 Baseline'ı yenile", width="stretch"):
        if Path(klasor).is_dir():
            baseline_olustur(Path(klasor))
            st.success("Baseline yenilendi. Klasörün şu anki hali 'temiz hal' olarak kaydedildi.")
        else:
            st.error("Klasör bulunamadı.")
    st.caption("İzleyici (monitor.py) çalışırken baseline'ı yenilersen izleyiciyi yeniden başlat.")


# ---------------- ANA PANEL ----------------
# Bu bölüm canlı yenileme açıksa 3 saniyede bir kendini günceller
@st.fragment(run_every=3 if canli else None)
def panel():
    bugun = datetime.now().strftime("%Y-%m-%d")
    dosya_sayisi = say("SELECT COUNT(*) FROM baseline")
    bugunku_olay = say("SELECT COUNT(*) FROM events WHERE zaman >= ?", (bugun,))
    gorulmemis = say("SELECT COUNT(*) FROM alerts WHERE goruldu = 0")
    kritik = say("SELECT COUNT(*) FROM alerts WHERE goruldu = 0 AND seviye = 'KRITIK'")

    st.title("Kontrol Paneli")
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Dosya", dosya_sayisi, border=True, help="Baseline'da kayıtlı, izlenen dosya sayısı")
    k2.metric("Bugün", bugunku_olay, border=True, help="Bugün kaydedilen değişiklik sayısı")
    k3.metric("Yeni alarm", gorulmemis, border=True, help="Henüz 'görüldü' işaretlenmemiş alarmlar")
    k4.metric("Kritik", kritik, border=True, help="Görülmemiş KRİTİK alarmlar")

    if kritik:
        st.error(f"🚨 {kritik} görülmemiş KRİTİK alarm var! 'Alarmlar' sekmesine bak.")
    else:
        st.success("✅ Görülmemiş kritik alarm yok. Dosyalar güvende görünüyor.")

    genel, alarm_sekmesi, gecmis_sekmesi = st.tabs(["📊 Genel Bakış", "🚨 Alarmlar", "📜 Değişiklik Geçmişi"])

    # ----- GENEL BAKIŞ -----
    with genel:
        aralik = st.segmented_control("Zaman aralığı", list(ARALIKLAR), default="Son 1 saat", key="aralik")
        sure, kova = ARALIKLAR[aralik or "Son 1 saat"]
        baslangic = (datetime.now() - sure).isoformat(sep=" ", timespec="seconds")
        olaylar = oku("SELECT zaman, tur, yol FROM events WHERE zaman >= ?", (baslangic,))

        if olaylar.empty:
            st.info("Bu zaman aralığında hiç değişiklik yok.")
        else:
            olaylar["zaman"] = pd.to_datetime(olaylar["zaman"])
            olaylar["Tür"] = olaylar["tur"].map(TUR_ETIKET)
            olaylar["Dosya"] = olaylar["yol"].map(dosya_adi)

            renk = renkler()
            sol, sag = st.columns([3, 2])
            with sol:
                st.markdown("**Zamana göre değişiklikler**")
                olaylar["Zaman"] = olaylar["zaman"].dt.floor(kova)
                sayim = olaylar.groupby(["Zaman", "Tür"]).size().reset_index(name="Adet")
                grafik = px.bar(sayim, x="Zaman", y="Adet", color="Tür",
                                color_discrete_map=renk,
                                category_orders={"Tür": list(renk)})
                # Çubuk genişliği = zaman aralığının %80'i (aksi halde tek çubuk ekranı kaplar)
                grafik.update_traces(width=pd.Timedelta(kova).total_seconds() * 1000 * 0.8)
                # Yatay eksen her zaman seçilen aralığın tamamını göstersin (ör. son 60 dakika)
                simdi = pd.Timestamp.now()
                grafik.update_xaxes(range=[simdi - sure, simdi + pd.Timedelta(kova)])
                grafik.update_layout(height=340, margin=dict(l=0, r=0, t=30, b=0), bargap=0.25,
                                     legend=dict(orientation="h", y=1.12, x=0, title=None),
                                     xaxis_title=None, yaxis_title="Değişiklik sayısı")
                st.plotly_chart(grafik, width="stretch")
            with sag:
                st.markdown("**En çok değişen 10 dosya**")
                # Taşımalarda dosyanın yeni adını say (belge.txt -> belge.txt.locked ise belge.txt.locked)
                son_ad = olaylar["Dosya"].str.split(" → ").str[-1]
                en_cok = son_ad.value_counts().head(10).rename_axis("Dosya").reset_index(name="Adet")
                grafik2 = px.bar(en_cok.sort_values("Adet"), x="Adet", y="Dosya", orientation="h",
                                 color_discrete_sequence=[renk["Eklendi"]])
                grafik2.update_layout(height=340, margin=dict(l=0, r=0, t=30, b=0),
                                      xaxis_title="Değişiklik sayısı", yaxis_title=None)
                # Eksende 0.5 gibi kesirli değerler çıkmasın
                grafik2.update_xaxes(tickformat="d", dtick=max(1, -(-int(en_cok["Adet"].max()) // 5)))
                grafik2.update_yaxes(automargin=True)
                st.plotly_chart(grafik2, width="stretch")

        st.markdown("**Son 10 olay**")
        son = oku("SELECT zaman, tur, yol FROM events ORDER BY id DESC LIMIT 10")
        if son.empty:
            st.caption("Henüz olay yok.")
        else:
            son["tur"] = son["tur"].map(TUR_ETIKET)
            son["yol"] = son["yol"].map(dosya_adi)
            st.dataframe(son.rename(columns={"zaman": "Zaman", "tur": "Tür", "yol": "Dosya"}),
                         hide_index=True, width="stretch")

    # ----- ALARMLAR -----
    with alarm_sekmesi:
        a1, a2 = st.columns([1, 1])
        sadece_yeni = a1.toggle("Sadece görülmemişleri göster", key="sadece_yeni")
        if a2.button("✓ Tümünü görüldü işaretle", disabled=gorulmemis == 0):
            with database.baglan() as conn:
                conn.execute("UPDATE alerts SET goruldu = 1 WHERE goruldu = 0")
            st.rerun(scope="fragment")

        alarmlar = oku("SELECT zaman, seviye, kural, aciklama, goruldu FROM alerts ORDER BY id DESC LIMIT 500")
        if sadece_yeni:
            alarmlar = alarmlar[alarmlar["goruldu"] == 0]
        if alarmlar.empty:
            st.info("Gösterilecek alarm yok.")
        else:
            alarmlar["seviye"] = alarmlar["seviye"].map(SEVIYE_ETIKET).fillna(alarmlar["seviye"])
            alarmlar["goruldu"] = alarmlar["goruldu"].map({0: "🆕 Yeni", 1: "Görüldü"})
            st.dataframe(
                alarmlar.rename(columns={"zaman": "Zaman", "seviye": "Seviye", "kural": "Kural",
                                         "aciklama": "Açıklama", "goruldu": "Durum"}),
                hide_index=True, width="stretch", height=tablo_yuksekligi(len(alarmlar)),
            )

    # ----- DEĞİŞİKLİK GEÇMİŞİ -----
    with gecmis_sekmesi:
        f1, f2 = st.columns([1, 2])
        secili = f1.multiselect("Tür", list(TUR_ETIKET.values()),
                                default=list(TUR_ETIKET.values()), key="tur_filtre")
        arama = f2.text_input("Dosya adında ara", key="arama", placeholder="ör. rapor")

        gecmis = oku("SELECT zaman, tur, yol, eski_hash, yeni_hash FROM events ORDER BY id DESC LIMIT 5000")
        if gecmis.empty:
            st.info("Henüz değişiklik kaydı yok.")
        else:
            gecmis["tur"] = gecmis["tur"].map(TUR_ETIKET)
            gecmis.insert(2, "Dosya", gecmis["yol"].map(dosya_adi))
            gecmis = gecmis[gecmis["tur"].isin(secili)]
            if arama:
                gecmis = gecmis[gecmis["Dosya"].str.contains(arama, case=False, regex=False)]
            gecmis = gecmis.rename(columns={"zaman": "Zaman", "tur": "Tür", "yol": "Tam yol",
                                            "eski_hash": "Eski hash", "yeni_hash": "Yeni hash"})

            st.caption(f"{len(gecmis)} kayıt")
            st.dataframe(
                gecmis, hide_index=True, width="stretch", height=tablo_yuksekligi(len(gecmis)),
                column_config={
                    "Eski hash": st.column_config.TextColumn(width="small"),
                    "Yeni hash": st.column_config.TextColumn(width="small"),
                },
            )
            st.download_button("⬇️ CSV olarak indir", gecmis.to_csv(index=False).encode("utf-8-sig"),
                               "degisiklik_gecmisi.csv", "text/csv")

    st.caption(f"Son güncelleme: {datetime.now():%H:%M:%S}")


panel()
