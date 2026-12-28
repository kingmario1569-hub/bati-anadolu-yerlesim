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
    .metric-pill-blue {
        display: inline-block;
        background-color: #dbeafe;
        color: #1e3a8a !important;
        border: 1px solid #93c5fd;
        padding: 4px 10px;
        border-radius: 6px;
        margin-right: 8px;
        font-size: 13px;
        font-weight: 600;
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
def hucre_indeksle(df_in, km=5):
    """Koordinatları 5x5 km hücre indekslerine (i, j) dönüştürür."""
    d_lat = km / 111.0
    d_lon = km / (111.0 * np.cos(np.radians(38.5)))
    g = df_in.copy()
    g["i"] = ((g["latitude"] - 36.0) // d_lat).astype(int)
    g["j"] = ((g["longitude"] - 26.0) // d_lon).astype(int)
    return g, d_lat, d_lon

def hucrele(izgara, km=5):
    """2863 sayılı Kanun gereği noktaları 5x5 km hücrelere gruplar."""
    g, d_lat, d_lon = hucre_indeksle(izgara, km=km)
    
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

# Dönem bilgileri
donem_bilgi = {
    "Kalkolitik": {"sutun": "skor_Kalkolitik", "kisa": "Kalkolitik", "rf_auc": "0.755 ± 0.039", "lr_auc": "0.754 ± 0.046", "egim_onem": "0.2044"},
    "EBA (Erken Tunç)": {"sutun": "skor_EBA", "kisa": "EBA", "rf_auc": "0.792 ± 0.019", "lr_auc": "0.758 ± 0.036", "egim_onem": "0.1954"},
    "MBA (Orta Tunç)": {"sutun": "skor_MBA", "kisa": "MBA", "rf_auc": "0.762 ± 0.011", "lr_auc": "0.729 ± 0.025", "egim_onem": "0.1584"},
    "LBA (Geç Tunç)": {"sutun": "skor_LBA", "kisa": "LBA", "rf_auc": "0.750 ± 0.030", "lr_auc": "0.730 ± 0.027", "egim_onem": "0.1660"},
}

# 4. SOL PANEL (Çağ Seçimi + Filtre + Lejant)
with st.sidebar:
    st.header("Çağ Seçimi")
    secili_donem = st.radio(
        "İncelemek istediğiniz dönemi seçin:",
        list(donem_bilgi.keys()),
        index=1
    )
    aktif_sutun = donem_bilgi[secili_donem]["sutun"]
    kisa_ad = donem_bilgi[secili_donem]["kisa"]

    # Pleiades verisini seçilen çağa göre filtrele
    if pleiades_df is not None and len(pleiades_df) > 0:
        p_donem = pleiades_df[pleiades_df["donem"].str.contains(kisa_ad, case=False, na=False)].copy()
        n_supheli_donem = sum(supheli_mi(ad)[0] for ad in p_donem["name"])
        n_temiz_donem = len(p_donem) - n_supheli_donem
    else:
        p_donem = pd.DataFrame()
        n_temiz_donem, n_supheli_donem = 0, 0

    st.divider()
    esik = st.slider(
        "Minimum Göreli Uygunluk",
        min_value=0.50,
        max_value=0.90,
        value=0.65,
        step=0.05,
        help="Haritanın hızlı yüklenmesi için yüksek uygunluk gösteren 5 km hücreler filtrelenir."
    )

    st.markdown(f"""
    **Model Özeti ({secili_donem}):**
- RF Mekânsal AUC: `{donem_bilgi[secili_donem]['rf_auc']}`
- LR Mekânsal AUC: `{donem_bilgi[secili_donem]['lr_auc']}`
- Eğim Önemi (Perm.): `{donem_bilgi[secili_donem]['egim_onem']}`
    """)

    # SOL ALT KÖŞE LEJANT (HÜCRE DÜZEYİNE GÜNCELLENDİ)
    st.markdown(f"""
<div class="legend-box">
<div style="font-weight:700; color:#0f172a; font-size:13.5px; border-bottom:1px solid #cbd5e1; padding-bottom:4px; margin-bottom:8px;">Lejant (Harita Açıklaması)</div>
<div style="font-size:11.5px; font-weight:700; color:#475569; text-transform:uppercase; letter-spacing:0.4px; margin-bottom:3px;">Göreli Uygunluk — 5 km Hücreler</div>
<div style="margin-bottom:8px; line-height:1.55;">
<span style="color:#d73027; font-size:14px;">■</span> Çok Yüksek (≥ %75)<br>
<span style="color:#fc8d59; font-size:14px;">■</span> Yüksek (%60 – %74)<br>
<span style="color:#eab308; font-size:14px;">■</span> Orta-Yüksek (%50 – %59)
</div>
<div style="font-size:11.5px; font-weight:700; color:#475569; text-transform:uppercase; letter-spacing:0.4px; margin-bottom:4px; border-top:1px dashed #e2e8f0; padding-top:6px;">Bilinen & Dış Kontrol ({kisa_ad})*</div>
<div style="margin-bottom:8px; line-height:1.45; font-size:12px;">
<div style="display:flex; align-items:flex-start; gap:6px; margin-bottom:5px;">
<span style="display:inline-block; width:13px; height:13px; background:#fc8d59; border:2.2px solid #1d4ed8; margin-top:2px; flex-shrink:0;"></span>
<span><b>Mavi Kenarlıklı Hücre:</b> İçinde bilinen yerleşim (eğitim verisi) bulunan 5×5 km alan</span>
</div>
<div style="display:flex; align-items:flex-start; gap:6px; margin-bottom:5px;">
<span style="display:inline-block; background:#1e3a8a; color:#fff; width:18px; height:18px; border-radius:50%; text-align:center; line-height:18px; font-size:11px; flex-shrink:0;">★</span>
<span><b>Doğrulanmış Konum (n={n_temiz_donem}):</b> Pleiades dış kontrol</span>
</div>
<div style="display:flex; align-items:flex-start; gap:6px;">
<span style="display:inline-block; background:#94a3b8; color:#fff; width:18px; height:18px; border-radius:50%; text-align:center; line-height:18px; font-size:11px; font-weight:bold; flex-shrink:0;">?</span>
<span><b>Belirsiz Konum (n={n_supheli_donem}):</b> Atlas/metin kaynaklı</span>
</div>
</div>
<div style="font-size:11.5px; font-weight:700; color:#475569; text-transform:uppercase; letter-spacing:0.4px; margin-bottom:3px; border-top:1px dashed #e2e8f0; padding-top:6px;">Etik & Referans Bilgisi</div>
<div style="line-height:1.45; font-size:11.5px; color:#334155;">
<span style="color:#334155; font-weight:bold;">- - -</span> Çalışma Alanı (36°–41° K, 26°–32,5° D)<br>
<span style="color:#64748b; font-size:10.5px;"><i>2863 sayılı Kanun gereği model tahminleri ve bilinen yerleşimler noktasal değil, 5×5 km hücre düzeyinde sunulmaktadır.</i></span>
</div>
</div>
""", unsafe_allow_html=True)

# Sütun adını kontrol et
if aktif_sutun not in df.columns:
    st.error(f"Veri setinde `{aktif_sutun}` sütunu bulunamadı.")
    st.stop()

# Seçilen döneme ait bilinen yerleşimlerin hangi hücrelerde (i, j) olduğunu hesapla
hucre_bilinen_sayisi = {}
if yerlesim_df is not None and len(yerlesim_df) > 0:
    if "donem_temiz" in yerlesim_df.columns:
        y_donem = yerlesim_df[yerlesim_df["donem_temiz"].astype(str).str.contains(kisa_ad, case=False, na=False)].copy()
    else:
        y_donem = yerlesim_df.copy()
    if len(y_donem) > 0:
        y_idx, _, _ = hucre_indeksle(y_donem, km=5)
        hucre_bilinen_sayisi = y_idx.groupby(["i", "j"]).size().to_dict()
else:
    y_donem = pd.DataFrame()

# Filtreleme
filtreli = df[df[aktif_sutun] >= esik].copy()
if len(filtreli) > 400:
    filtreli = filtreli.sort_values(by=aktif_sutun, ascending=False).head(400)

# Coğrafi ve tarihi açıklama üreteci
def gerekce_olustur(row, donem, skor_yuzde):
    egim = row.get("slope", None)
    yukselti = row.get("elevation", None)
    su = row.get("dist_water_m", None)

    arazi_cumlesi = ""
    if pd.notna(egim) and pd.notna(yukselti) and pd.notna(su):
        su_km = int(round(su / 1000.0))
        if egim < 3:
            arazi = "düz ve tarıma elverişli bir ova/vadi tabanı"
        elif egim < 7:
            arazi = "hafif eğimli bir yamaç/teras alanı"
        else:
            arazi = "dik eğimli ve savunmaya elverişli bir arazi"

        if yukselti < 300:
            yuk_metin = "alçak rakımlı kıyı/ova kuşağında"
        elif yukselti < 900:
            yuk_metin = "orta yükseklikteki iç havzada"
        else:
            yuk_metin = "yüksek yayla/dağlık kuşakta"

        arazi_cumlesi = (
            f"<b>Arazi Özellikleri (5 km Hücre Ortalaması):</b> Seçilen hücre <b>{yuk_metin}</b> "
            f"(~{yukselti:.0f} m) ve <b>{arazi}</b> (~{egim:.0f}° eğim) yapısındadır. Güncel haritalara göre "
            f"en yakın su kaynağına mesafesi yaklaşık <b>{su_km} km</b>'dir.<br><br>"
        )

    if donem == "Kalkolitik":
        tarih = (
            "Kalkolitik Çağ'da insanlar genellikle tarıma uygun düzlükleri ve su kaynaklarına yakın "
            "alanları tercih etmiştir. Model sonuçlarımızda da eğimin en belirleyici faktör çıkması "
            "(önem skoru: 0.2044) bu tarihsel bilgiyle örtüşmektedir."
        )
    elif "EBA" in donem:
        tarih = (
            "Erken Tunç Çağı'nda nüfusun artması ve ticaretin gelişmesiyle höyük tipi yerleşimler "
            "verimli ovalarda yoğunlaşmıştır. Bu dönem, modelimizin en yüksek doğrulukla tahmin "
            "yaptığı (RF AUC: 0.792 ± 0.019) aşamadır."
        )
    elif "MBA" in donem:
        tarih = (
            "Orta Tunç Çağı'nda genişleyen ticaret yolları ve bölgesel krallıklar nedeniyle hem "
            "verimli ovalar hem de stratejik geçiş noktaları önem kazanmıştır. Eğim (0.1584) ve "
            "yükselti bu dönemin yerleşim seçiminde birlikte etkili olmuştur."
        )
    else:
        tarih = (
            "Geç Tunç Çağı'nda (LBA) yüksek rakımlı alanların önceki dönemlere göre daha fazla öne "
            "çıkması; güvenlik, kontrol noktaları ve siyasi merkezleşme arayışıyla açıklanabilir "
            "(RF AUC: 0.750 ± 0.030)."
        )

    return (
        f"{arazi_cumlesi}"
        f"<b>Tarihsel Yorum ve Model Bulgusu:</b> {tarih}<br><br>"
        f"<b>Etik ve Yöntem Notu:</b> Bu <b>%{skor_yuzde}</b> değeri burada kesin bir antik kent olduğu "
        f"anlamına gelmez; çevresel koşullar açısından bilinen antik yerleşimlere ne kadar benzediğini "
        f"gösteren <i>göreli bir uygunluk skorudur</i>. 2863 sayılı Kanun gereği noktasal koordinat "
        f"paylaşılmaz; sonuçlar 5×5 km hücre ortalaması olarak sunulur."
    )

# En yakın bilinen yerleşim hesaplayıcı (tam km'ye yuvarlanmış)
def en_yakin_yerlesim_bul(h_lat, h_lon, y_df):
    if y_df is None or len(y_df) == 0:
        return None, None
    mesafeler = haversine_km(h_lat, h_lon, y_df["latitude"].values, y_df["longitude"].values)
    idx = np.argmin(mesafeler)
    uzaklik_tam_km = int(round(mesafeler[idx]))
    ad = y_df.iloc[idx].get("name", y_df.iloc[idx].get("yerlesim_adi", "Bilinen Yerleşim"))
    return ad, uzaklik_tam_km

# 5. ORTA BÖLÜM: HARİTA (TAMAMEN 5 KM HÜCRE DÜZEYİNDE)
m = folium.Map(
    location=[38.5, 29.2],
    zoom_start=7,
    min_zoom=6,
    max_zoom=10,
    tiles="OpenStreetMap"
)

# Çalışma alanı sınırı
folium.Rectangle(
    bounds=[[36.0, 26.0], [41.0, 32.5]],
    color="#334155",
    weight=2,
    dash_array="6, 6",
    fill=False,
    tooltip="Çalışma Alanı Sınırı"
).add_to(m)

# 5 km hücre yarıçapları
half_d_lat = (5 / 111.0) / 2.0
half_d_lon = (5 / (111.0 * np.cos(np.radians(38.5)))) / 2.0

fg_model = folium.FeatureGroup(name=f"5 km Uygunluk Hücreleri ({secili_donem})", show=True)
bilinenli_hucre_sayisi = 0

for _, row in filtreli.iterrows():
    skor = row[aktif_sutun]
    skor_yuzde = int(round(skor * 100))
    renk = "#d73027" if skor >= 0.75 else ("#fc8d59" if skor >= 0.60 else "#eab308")
    konum_bilgisi = row.get("konum", "5×5 km Bölge Hücresi")
    
    # Bu hücrede bilinen yerleşim var mı?
    h_key = (int(row["i"]), int(row["j"]))
    bilinen_adet = hucre_bilinen_sayisi.get(h_key, 0)
    if bilinen_adet > 0:
        bilinenli_hucre_sayisi += 1
        kenar_renk = "#1d4ed8"   # Belirgin mavi kenarlık
        kenar_kalinlik = 2.2
        bilinen_satir = f"<br><b style='color:#1e3a8a;'>Bu hücrede {bilinen_adet} bilinen yerleşim</b>"
    else:
        kenar_renk = "#7f1d1d"   # Standart ince koyu kırmızı kenarlık
        kenar_kalinlik = 0.6
        bilinen_satir = ""
    
    y_ad, y_km = en_yakin_yerlesim_bul(row["latitude"], row["longitude"], yerlesim_df)
    yakinlik_satir = f"<br><b>En yakın bilinen yerleşim:</b> {y_ad} (~{y_km} km)" if y_ad is not None else ""
    
    popup_html = f"""
    <div style="font-size:12px; width:220px;">
        <b>{konum_bilgisi}</b><br>
        <b>Dönem:</b> {secili_donem}<br>
        <b>Göreli Uygunluk:</b> %{skor_yuzde}{bilinen_satir}{yakinlik_satir}<br>
        <i style="color:#64748b;">5×5 km hücre ortalaması</i>
    </div>
    """
    bounds = [
        [row["latitude"] - half_d_lat, row["longitude"] - half_d_lon],
        [row["latitude"] + half_d_lat, row["longitude"] + half_d_lon]
    ]
    tooltip_ek = f" | {bilinen_adet} bilinen yerleşim" if bilinen_adet > 0 else ""
    folium.Rectangle(
        bounds=bounds,
        color=kenar_renk,
        weight=kenar_kalinlik,
        fill=True,
        fill_color=renk,
        fill_opacity=0.88,
        tooltip=f"{konum_bilgisi} | Göreli Uygunluk: %{skor_yuzde}{tooltip_ek}",
        popup=folium.Popup(popup_html, max_width=250)
    ).add_to(fg_model)
fg_model.add_to(m)

# Pleiades bağımsız dış kontrol katmanları
if pleiades_df is not None and len(p_donem) > 0:
    fg_temiz = folium.FeatureGroup(name=f"★ Pleiades — Doğrulanmış ({kisa_ad}, n={n_temiz_donem})", show=True)
    fg_supheli = folium.FeatureGroup(name=f"? Pleiades — Belirsiz ({kisa_ad}, n={n_supheli_donem})", show=True)

    for _, r in p_donem.iterrows():
        ad = r["name"]
        donem = r["donem"]
        skor_p = r["skor"]
        skor_p_yuzde = int(round(skor_p * 100))
        is_supheli, not_metin = supheli_mi(ad)

        if is_supheli:
            popup_html = f"""
            <div style="font-size:12px; width:220px;">
                <b>? {ad}</b><br>
                <b>Dönem:</b> {donem}<br>
                <b>Not:</b> {not_metin}<br>
                <i style="color:#b45309;">Konum belirsiz — skor güvenilir değildir.</i>
            </div>
            """
            folium.Marker(
                location=[r["latitude"], r["longitude"]],
                popup=folium.Popup(popup_html, max_width=250),
                tooltip=f"? {ad} (Konum belirsiz)",
                icon=folium.Icon(color="lightgray", icon="question", prefix="fa"),
            ).add_to(fg_supheli)
        else:
            durum_str = "Üst %25 dilimde" if skor_p >= 0.170 else "Üst %25 dışında"
            popup_html = f"""
            <div style="font-size:12px; width:220px;">
                <b>★ {ad}</b><br>
                <b>Dönem:</b> {donem}<br>
                <b>Model Skoru (Kurulum C):</b> %{skor_p_yuzde}<br>
                <b>Durum:</b> {durum_str}<br>
                <i style="color:#555;">Kaynak: Pleiades (eğitimde yer almaz)</i>
            </div>
            """
            folium.Marker(
                location=[r["latitude"], r["longitude"]],
                popup=folium.Popup(popup_html, max_width=250),
                tooltip=f"★ {ad} (Göreli Uygunluk: %{skor_p_yuzde})",
                icon=folium.Icon(color="darkblue", icon="star", prefix="fa"),
            ).add_to(fg_temiz)

    if n_temiz_donem > 0:
        fg_temiz.add_to(m)
    if n_supheli_donem > 0:
        fg_supheli.add_to(m)

folium.LayerControl(collapsed=True).add_to(m)

st.caption(
    f"Haritada **{secili_donem}** dönemi için göreli uygunluğu **{esik:.2f}** ve üzeri olan **{len(filtreli)}** adet 5×5 km hücre "
    f"(bunların **{bilinenli_hucre_sayisi}** tanesi mavi kenarlıklı olup bilinen yerleşim içerir) ile "
    f"**{n_temiz_donem} doğrulanmış (★)** ve **{n_supheli_donem} belirsiz (?)** Pleiades kaydı gösteriliyor."
)

harita_cikti = st_folium(m, width=None, height=480, returned_objects=["last_object_clicked"])

# Keşifsel Dış Kontrol Uyarı Kutusu
with st.expander("Keşifsel Dış Kontrol (Pleiades, eğitimde yer almayan yerleşimler) — Sınırlılıklar", expanded=False):
    st.markdown("""
    Bu katman istatistiksel doğrulama değil, **keşifsel bir kontroldür**. **Dondurulmuş model (Kurulum C)** havuzlanmış Random Forest olup **DEM (`TR_DEM_100m`) ve Eğim (`TR_Slope_100m`)** değişkenlerini kullanır. Temiz/şüpheli ayrımı skorlara bakılmadan koordinat kaynağına göre yapılmıştır.

- **Konumu bilinen *n*=5 yerleşim (★, tüm dönemler):** Model AUC = **0,901** [bootstrap %95 GA: 0,761–0,992; *n*=5'te bootstrap GA'sı belirsizliği olduğundan az gösterebilir], eğim-tek-değişken taban çizgisi AUC = **0,746** (fark bu örneklemle yorumlanamaz). Yerleşimlerin **4/5'i (%80,0; %95 Clopper-Pearson GA: %28,4–%99,5)** arka planın üst %25 diliminde yer almış; yalnızca Çobantepe (MBA) üst %25 dışında kalmıştır.
- **Atlas/metin kaynaklı 3 kayıt dâhil *n*=8 (?, tüm dönemler):** AUC = **0,828** [GA: 0,688–0,947], üst %25: **5/8 (%62,5; GA: %24,5–%91,5)**. Bu 3 kaydın skorları konum belirsizliği nedeniyle yorumlanmamalıdır.
- **Sınırlılıklar:** Örneklem çok küçük olduğundan genelleme yapılamaz. Pleiades, Luwian Studies ile aynı arkeolojik literatüre dayanabilir. Asıl geçerlilik ölçüsü mekânsal *GroupKFold*'dur.
    """)

# 6. ALT BÖLÜM: TIKLANAN 5 KM HÜCRENİN AÇIKLAMA KUTUSU (KOORDİNAT VE ONDALIK YOK)
tiklanan = harita_cikti.get("last_object_clicked")

if tiklanan:
    t_lat, t_lon = tiklanan["lat"], tiklanan["lng"]
    filtreli["mesafe"] = (filtreli["latitude"] - t_lat)**2 + (filtreli["longitude"] - t_lon)**2
    min_mesafe = filtreli["mesafe"].min()
    if min_mesafe < 0.05:
        secili = filtreli.loc[filtreli["mesafe"].idxmin()]
        skor = secili[aktif_sutun]
        skor_yuzde = int(round(skor * 100))
        metin = gerekce_olustur(secili, secili_donem, skor_yuzde)
        konum_baslik = secili.get("konum", "Seçilen 5×5 km Bölge Hücresi")
        y_ad, y_km = en_yakin_yerlesim_bul(secili["latitude"], secili["longitude"], yerlesim_df)
        yakinlik_pill = f'<span class="metric-pill">En Yakın Bilinen: {y_ad} (~{y_km} km)</span>' if y_ad is not None else ""

        h_key = (int(secili["i"]), int(secili["j"]))
        bilinen_adet = hucre_bilinen_sayisi.get(h_key, 0)
        bilinen_pill = f'<span class="metric-pill-blue">Bu hücrede {bilinen_adet} bilinen yerleşim</span>' if bilinen_adet > 0 else ""

        egim_pill = f'<span class="metric-pill">Eğim (Ort.): ~{secili["slope"]:.0f}°</span>' if "slope" in secili and pd.notna(secili["slope"]) else ""
        yuk_pill = f'<span class="metric-pill">Yükselti (Ort.): ~{secili["elevation"]:.0f} m</span>' if "elevation" in secili and pd.notna(secili["elevation"]) else ""
        su_pill = f'<span class="metric-pill">Suya Uzaklık (Ort.): ~{int(round(secili["dist_water_m"]/1000))} km</span>' if "dist_water_m" in secili and pd.notna(secili["dist_water_m"]) else ""

        st.markdown(f"""
        <div class="detail-box">
            <div style="display:flex; justify-content:space-between; align-items:flex-start; margin-bottom:10px;">
                <div>
                    <h4>📍 {konum_baslik}</h4>
                    <p style="font-size:12px; color:#64748b; margin:2px 0 0 0;">5×5 km hücre özeti. 2863 sayılı Kanun gereği noktasal koordinat gösterilmemektedir.</p>
                </div>
                <span class="badge">Göreli Uygunluk: %{skor_yuzde}</span>
            </div>
            <div style="margin-bottom:12px;">
                {bilinen_pill}
                {egim_pill}
                {yuk_pill}
                {su_pill}
                {yakinlik_pill}
            </div>
            <p style="margin:0; line-height:1.65; font-size:14px; color:#334155;">{metin}</p>
        </div>
        """, unsafe_allow_html=True)
else:
    st.info("Yukarıdaki haritadan herhangi bir 5×5 km hücreye tıkladığınızda, o bölgenin **bilinen yerleşim sayısı**, **en yakın bilinen yerleşime uzaklığı**, **göreli uygunluğu** ve **coğrafi/tarihi açıklaması** burada açılacaktır. Yıldız (★) ve soru işareti (?) ikonlarına tıkladığınızda ise Pleiades dış kontrol detayları açılır.")
