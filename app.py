import streamlit as st
import pandas as pd
import numpy as np
import folium
from streamlit_folium import st_folium

# Sayfa ayarları
st.set_page_config(
    page_title="Batı Anadolu Antik Yerleşim Uygunluk Haritası",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Temiz tasarım + Koyu/Açık temada okunabilirlik için sabit renkli CSS
st.markdown("""
<style>
    .block-container { padding-top: 1.5rem; padding-bottom: 1rem; }
    .detail-box {
        background-color: #f8fafc;
        border: 1px solid #cbd5e1;
        border-radius: 10px;
        padding: 18px;
        margin-top: 12px;
        color: #1e293b;
    }
    .detail-box h4 {
        color: #0f172a !important;
        margin: 0;
    }
    .badge {
        display: inline-block;
        background-color: #d73027;
        color: #ffffff !important;
        padding: 4px 12px;
        border-radius: 20px;
        font-weight: bold;
        font-size: 14px;
    }
    .metric-pill {
        display: inline-block;
        background-color: #e2e8f0;
        color: #1e293b !important;
        padding: 4px 10px;
        border-radius: 6px;
        margin-right: 8px;
        font-size: 13px;
        font-weight: 500;
    }
    .legend-box {
        background-color: #ffffff;
        color: #1e293b !important;
        border: 1px solid #cbd5e1;
        border-radius: 8px;
        padding: 12px;
        font-size: 13px;
        line-height: 1.7;
        margin-top: 20px;
    }
</style>
""", unsafe_allow_html=True)

# 1. ÜST BAŞLIK
st.title("Batı Anadolu Antik Yerleşim Uygunluk Haritası")
st.caption("TÜBİTAK 2204-A | Random Forest ve Lojistik Regresyon Tabanlı Mekânsal Tahmin Modeli (Kalkolitik – Geç Tunç Çağı)")

# 2. YARDIMCI FONKSİYONLAR (5 KM HÜCRELEME & MESAFE)
def hucrele(izgara, km=5):
    """2863 sayılı Kanun gereği noktaları 5x5 km hücrelere gruplar."""
    d_lat = km / 111.0
    d_lon = km / (111.0 * np.cos(np.radians(38.5)))
    g = izgara.copy()
    g["i"] = ((g["latitude"] - 36.0) // d_lat).astype(int)
    g["j"] = ((g["longitude"] - 26.0) // d_lon).astype(int)
    
    skorlar = [c for c in g.columns if c.startswith("skor_")]
    ek_sayisal = [c for c in ["slope", "elevation", "dist_water_m"] if c in g.columns]
    agg_dict = {c: "mean" for c in skorlar + ek_sayisal}
    
    if "konum" in g.columns:
        agg_dict["konum"] = lambda x: x.mode().iloc[0] if len(x.mode()) > 0 else "Seçilen Bölge"
        
    h = g.groupby(["i", "j"]).agg(agg_dict).reset_index()
    h["latitude"] = 36.0 + (h["i"] + 0.5) * d_lat      # hücre merkezi
    h["longitude"] = 26.0 + (h["j"] + 0.5) * d_lon
    return h

def haversine_km(lat1, lon1, lat2_arr, lon2_arr):
    """Hücre merkezinden bilinen yerleşimlere kuş uçuşu mesafeyi km cinsinden hesaplar."""
    R = 6371.0
    phi1, phi2 = np.radians(lat1), np.radians(lat2_arr)
    dphi = np.radians(lat2_arr - lat1)
    dlambda = np.radians(lon2_arr - lon1)
    a = np.sin(dphi / 2.0)**2 + np.cos(phi1) * np.cos(phi2) * np.sin(dlambda / 2.0)**2
    return 2 * R * np.arcsin(np.sqrt(a))

# 3. VERİLERİ YÜKLE (ANA DİZİNDEN)
@st.cache_data
def veri_yukle():
    izgara_ham = pd.read_csv("uygunluk_izgara_v2.csv")
    return hucrele(izgara_ham, km=5)

@st.cache_data
def bilinen_yerlesimler_yukle():
    try:
        return pd.read_csv("yerlesim_donem_v2.csv")
    except FileNotFoundError:
        return None

@st.cache_data
def pleiades_yukle():
    try:
        p = pd.read_csv("pleiades_dogrulama_skorlu.csv")
        p = p[~p["name"].str.lower().str.contains("kamiros", na=False)].copy()
        agg_dict = {
            "name": "first",
            "donem": lambda x: ", ".join(sorted(set(x.astype(str)))),
            "latitude": "first",
            "longitude": "first",
            "skor": "first",
        }
        if "en_yakin_luwian_km" in p.columns:
            agg_dict["en_yakin_luwian_km"] = "first"
        p_uniq = p.groupby("pleiades_id", as_index=False).agg(agg_dict)
        return p_uniq
    except FileNotFoundError:
        return None

try:
    df = veri_yukle()
except FileNotFoundError:
    st.error("`uygunluk_izgara_v2.csv` dosyası bulunamadı. Lütfen GitHub deposunun ana dizinine eklediğinden emin ol.")
    st.stop()

yerlesim_df = bilinen_yerlesimler_yukle()
pleiades_df = pleiades_yukle()

# Şüpheli (atlas/metin kaynaklı) kayıtların notları
SUPHELI_NOTLAR = {
    "hydai": "Yıldızlı ad; detayda Geometrik-Oryantalizan nekropol notu var. Konum belirsiz, skor yorumlanmamalı.",
    "tendeba": "BAtlas 61 G3: 'Akgedik?' (soru işaretli öneri). Konum belirsiz, skor yorumlanmamalı.",
    "komba": "Yıldızlı ad; BAtlas 65 C4: Gömbe referansı. Konum belirsiz, skor yorumlanmamalı.",
}

def supheli_mi(ad):
    ad_k = str(ad).lower()
    for anahtar, not_metin in SUPHELI_NOTLAR.items():
        if anahtar in ad_k:
            return True, not_metin
    return False, ""

# Dönem bilgileri (v2 sütun adlarıyla eşleştirildi)
donem_bilgi = {
    "Kalkolitik": {"sutun": "skor_Kalkolitik", "kisa": "Kalkolitik", "rf_auc": "0.755 ± 0.039", "lr_auc": "0.754 ± 0.046", "egim_onem": "0.2044"},
    "EBA (Erken Tunç)": {"sutun": "skor_EBA", "kisa": "EBA", "rf_auc": "0.792 ± 0.019", "lr_auc": "0.758 ± 0.036", "egim_onem": "0.1954"},
    "MBA (Orta Tunç)": {"sutun": "skor_MBA", "kisa": "MBA", "rf_auc": "0.762 ± 0.011", "lr_auc": "0.729 ± 0.025", "egim_onem": "0.1584"},
    "LBA (Geç Tunç)": {"sutun": "skor_LBA", "kisa": "LBA", "rf_auc": "0.750 ± 0.030", "lr_auc": "0.730 ± 0.027", "egim_onem": "0.1660"},
}

# 4. SOL PANEL
