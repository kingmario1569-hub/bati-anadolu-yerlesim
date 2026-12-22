import streamlit as st
import pandas as pd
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

# 2. VERİYİ YÜKLE
@st.cache_data
def veri_yukle():
    return pd.read_csv("uygunluk_izgara.csv")

try:
    df = veri_yukle()
except FileNotFoundError:
    st.error("`uygunluk_izgara.csv` dosyası bulunamadı. Lütfen GitHub deposuna eklediğinden emin ol.")
    st.stop()

# Dönem bilgileri (5.000 arka plan sağlamlık testi sonuçları)
donem_bilgi = {
    "Kalkolitik": {"sutun": "Kalkolitik", "rf_auc": "0.755 ± 0.039", "lr_auc": "0.754 ± 0.046", "egim_onem": "0.2044"},
    "EBA (Erken Tunç)": {"sutun": "EBA", "rf_auc": "0.792 ± 0.019", "lr_auc": "0.758 ± 0.036", "egim_onem": "0.1954"},
    "MBA (Orta Tunç)": {"sutun": "MBA", "rf_auc": "0.762 ± 0.011", "lr_auc": "0.729 ± 0.025", "egim_onem": "0.1584"},
    "LBA (Geç Tunç)": {"sutun": "LBA", "rf_auc": "0.750 ± 0.030", "lr_auc": "0.730 ± 0.027", "egim_onem": "0.1660"},
}

# 3. SOL PANEL (Çağ Seçimi + Filtre + Minik Lejant)
with st.sidebar:
    st.header("Çağ Seçimi")
    secili_donem = st.radio(
        "İncelemek istediğiniz dönemi seçin:",
        list(donem_bilgi.keys()),
        index=1
    )
    aktif_sutun = donem_bilgi[secili_donem]["sutun"]

    st.divider()
    esik = st.slider(
        "Minimum Uygunluk Skoru",
        min_value=0.50,
        max_value=0.90,
        value=0.65,
        step=0.05,
        help="Haritanın hızlı yüklenmesi için yüksek uygunluk gösteren noktalar filtrelenir."
    )

    st.markdown(f"""
    **Model Özeti ({secili_donem}):**
    - RF Mekânsal AUC: `{donem_bilgi[secili_donem]['rf_auc']}`
    - LR Mekânsal AUC: `{donem_bilgi[secili_donem]['lr_auc']}`
    - Eğim Önemi (Perm.): `{donem_bilgi[secili_donem]['egim_onem']}`
    """)

    # SOL ALT KÖŞE MİNİK LEJANT
    st.markdown("""
    <div class="legend-box">
        <b style="color:#0f172a;">Harita Lejantı</b><br>
        <span style="color:#d73027;">●</span> Çok Yüksek (≥ 0.75)<br>
        <span style="color:#fc8d59;">●</span> Yüksek (0.60 – 0.74)<br>
        <span style="color:#eab308;">●</span> Orta-Yüksek (0.50 – 0.59)<br>
        <span style="color:#334155;">- - -</span> Çalışma Alanı (36°–41° K, 26°–32.5° D)
    </div>
    """, unsafe_allow_html=True)

# Sütun adını kontrol et
if aktif_sutun not in df.columns:
    olasi = [c for c in df.columns if aktif_sutun.lower() in c.lower()]
    if olasi:
        aktif_sutun = olasi[0]
    else:
        st.error(f"Veri setinde `{aktif_sutun}` sütunu bulunamadı.")
        st.stop()

# Filt
