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

# 2. VERİYİ YÜKLE (Hızlı çalışması için önbellekleme)
@st.cache_data
def veri_yukle():
    df = pd.read_csv("uygunluk_izgara.csv")
    return df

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

# Filtreleme (tarayıcıyı yormamak için en yüksek 400 noktayı göster)
filtreli = df[df[aktif_sutun] >= esik].copy()
if len(filtreli) > 400:
    filtreli = filtreli.sort_values(by=aktif_sutun, ascending=False).head(400)

# Coğrafi ve tarihi açıklama üreteci (TÜBİTAK 2204-A Jüri Standartı)
def gerekce_olustur(row, donem, skor):
    egim = row.get("slope", 0)
    yukselti = row.get("elevation", 0)
    su = row.get("dist_water_m", 0) / 1000.0  # km

    if egim < 3:
        arazi = "düşük eğimli alüvyal taban/ova morfolojisi"
    elif egim < 7:
        arazi = "hafif eğimli etek/teras geçiş kuşağı"
    else:
        arazi = "yüksek eğimli, savunma avantajı sağlayabilen engebeli arazi"

    if yukselti < 300:
        yuk_metin = "alçak rakımlı kıyı/ova zonu"
    elif yukselti < 900:
        yuk_metin = "orta yükseltideki iç havza kuşağı"
    else:
        yuk_metin = "yüksek rakımlı yayla/dağlık zon"

    if donem == "Kalkolitik":
        tarih = (
            "Kalkolitik dönem yerleşim örüntüsünde tarıma elverişli düzlükler ve suya yakınlık "
            "temel belirleyicilerdir. 5-katlı mekânsal CV (Random Forest) sonuçlarında eğim değişkeni "
            "en yüksek permütasyon önemine (0.2044) ulaşarak bu morfolojik seçiciliği nicel olarak doğrulamaktadır."
        )
    elif "EBA" in donem:
        tarih = (
            "Erken Tunç Çağı'nda (EBA) artan nüfus yoğunluğu ve bölgesel ağların gelişimiyle höyük tipi "
            "yerleşimler verimli taban ovalarda yoğunlaşmıştır. Bu dönem, modelin mekânsal genelleme "
            "başarısının en yüksek olduğu (RF AUC: 0.792 ± 0.019) aşamadır."
        )
    elif "MBA" in donem:
        tarih = (
            "Orta Tunç Çağı'nda (MBA) Anadolu'da genişleyen ticaret ağları ve bölgesel siyasi yapılar, "
            "hem verimli ovaların hem de stratejik geçiş koridorlarının tercih edilmesine yol açmıştır. "
            "Eğim (0.1584) ve yükselti değişkenleri bu dönemin yerleşim seçiciliğinde birlikte rol oynamaktadır."
        )
    else:
        tarih = (
            "Geç Tunç Çağı'nda (LBA) yükselti faktörünün önceki dönemlere kıyasla göreceli önem kazanması; "
            "bölgesel güvenlik, kontrol noktaları ve siyasi merkezleşme dinamikleriyle örtüşmektedir "
            "(RF AUC: 0.750 ± 0.030)."
        )

    return (
        f"<b>Morfometrik Profil:</b> Seçilen grid hücresi <b>{yuk_metin}</b> ({yukselti:.0f} m) üzerinde yer almakta "
        f"ve <b>{arazi}</b> ({egim:.1f}° eğim) karakteri göstermektedir. Güncel hidrografya verisine göre "
        f"en yakın su kaynağına mesafesi yaklaşık <b>{su:.1f} km</b>'dir.<br><br>"
        f"<b>Arkeolojik Bağlam ve Model Yorumu:</b> {tarih}<br><br>"
        f"<b>Metodolojik Not (Sınırlılıklar):</b> Modelin ürettiği <b>{skor:.2f}</b> değeri kesin bir yerleşim "
        f"olasılığı değil, mevcut veri setindeki çevresel benzerliğe dayalı <i>göreli uygunluk indeksidir</i>. "
        f"Yüksek skorlu olup bilinen yerleşim barındırmayan hücreler; henüz sistematik yüzey araştırması "
        f"yapılmamış potansiyel alanları işaret edebileceği gibi alüvyal dolgu, paleocoğrafik değişim veya "
        f"modern antropojenik faaliyetler (yapılaşma/tarım) nedeniyle tahrip olmuş ya da örtülmüş de olabilir."
    )

# 4. ORTA BÖLÜM: HARİTA (API anahtarı istemeyen OpenStreetMap altlığı)
m = folium.Map(location=[38.5, 29.2], zoom_start=7, tiles="OpenStreetMap")

# Çalışma alanı sınırı
folium.Rectangle(
    bounds=[[36.0, 26.0], [41.0, 32.5]],
    color="#334155",
    weight=2,
    dash_array="6, 6",
    fill=False,
    tooltip="Çalışma Alanı Sınırı"
).add_to(m)

# Noktaları ekle
for _, row in filtreli.iterrows():
    skor = row[aktif_sutun]
    renk = "#d73027" if skor >= 0.75 else ("#fc8d59" if skor >= 0.60 else "#eab308")
    folium.CircleMarker(
        location=[row["latitude"], row["longitude"]],
        radius=5,
        color=renk,
        fill=True,
        fill_color=renk,
        fill_opacity=0.85,
        weight=1,
        tooltip=f"Skor: {skor:.2f} | Eğim: {row['slope']:.1f}°"
    ).add_to(m)

st.caption(f"Haritada **{secili_donem}** dönemi için skoru **{esik:.2f}** ve üzeri olan **{len(filtreli)}** nokta gösteriliyor. Detayları görmek için bir noktaya tıklayın.")

harita_cikti = st_folium(m, width=None, height=480, returned_objects=["last_object_clicked"])

# 5. ALT BÖLÜM: TIKLANAN NOKTANIN AÇIKLAMA PARAGRAFI
tiklanan = harita_cikti.get("last_object_clicked")

if tiklanan:
    t_lat, t_lon = tiklanan["lat"], tiklanan["lng"]
    filtreli["mesafe"] = (filtreli["latitude"] - t_lat)**2 + (filtreli["longitude"] - t_lon)**2
    secili = filtreli.loc[filtreli["mesafe"].idxmin()]
    skor = secili[aktif_sutun]
    metin = gerekce_olustur(secili, secili_donem, skor)

    st.markdown(f"""
    <div class="detail-box">
        <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:10px;">
            <h4>📍 Seçilen Bölge ({secili['latitude']:.3f}° K, {secili['longitude']:.3f}° D)</h4>
            <span class="badge">Göreli Uygunluk: {skor:.2f}</span>
        </div>
        <div style="margin-bottom:12px;">
            <span class="metric-pill">Eğim: {secili['slope']:.1f}°</span>
            <span class="metric-pill">Yükselti: {secili['elevation']:.0f} m</span>
            <span class="metric-pill">Suya Uzaklık (Modern): {secili['dist_water_m']/1000:.1f} km</span>
        </div>
        <p style="margin:0; line-height:1.65; font-size:14px; color:#334155;">{metin}</p>
    </div>
    """, unsafe_allow_html=True)
else:
    st.info("Yukarıdaki haritadan herhangi bir kırmızı/turuncu noktaya tıkladığında, o bölgenin **göreli uygunluk skoru** ve **bilimsel analiz paragrafı** burada açılacaktır.")
