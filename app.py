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

# 2. VERİLERİ YÜKLE
@st.cache_data
def veri_yukle():
    return pd.read_csv("uygunluk_izgara_guncel.csv")

@st.cache_data
def pleiades_yukle():
    try:
        p = pd.read_csv("pleiades_dogrulama_skorlu.csv")
        # Kamiros varsa çıkar ve tekil yerleşim bazında birleştir (Küllüoba gibi çoklu dönemler korunur)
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
    st.error("`uygunluk_izgara_guncel.csv` dosyası bulunamadı. Lütfen GitHub deposuna eklediğinden emin ol.")
    st.stop()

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

# Dönem bilgileri (5.000 arka plan sağlamlık testi sonuçları)
donem_bilgi = {
    "Kalkolitik": {"sutun": "Kalkolitik", "rf_auc": "0.755 ± 0.039", "lr_auc": "0.754 ± 0.046", "egim_onem": "0.2044"},
    "EBA (Erken Tunç)": {"sutun": "EBA", "rf_auc": "0.792 ± 0.019", "lr_auc": "0.758 ± 0.036", "egim_onem": "0.1954"},
    "MBA (Orta Tunç)": {"sutun": "MBA", "rf_auc": "0.762 ± 0.011", "lr_auc": "0.729 ± 0.025", "egim_onem": "0.1584"},
    "LBA (Geç Tunç)": {"sutun": "LBA", "rf_auc": "0.750 ± 0.030", "lr_auc": "0.730 ± 0.027", "egim_onem": "0.1660"},
}

# 3. SOL PANEL (Çağ Seçimi + Filtre + Uluslararası Standartta Lejant)
with st.sidebar:
    st.header("Çağ Seçimi")
    secili_donem = st.radio(
        "İncelemek istediğiniz dönemi seçin:",
        list(donem_bilgi.keys()),
        index=1
    )
    aktif_sutun = donem_bilgi[secili_donem]["sutun"]

    # Pleiades verisini seçilen çağa göre filtrele
    if pleiades_df is not None and len(pleiades_df) > 0:
        p_donem = pleiades_df[pleiades_df["donem"].str.contains(aktif_sutun, case=False, na=False)].copy()
        n_supheli_donem = sum(supheli_mi(ad)[0] for ad in p_donem["name"])
        n_temiz_donem = len(p_donem) - n_supheli_donem
    else:
        p_donem = pd.DataFrame()
        n_temiz_donem, n_supheli_donem = 0, 0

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

    # SOL ALT KÖŞE ULUSLARARASI STANDARTTA GRUPLANMIŞ LEJANT
    st.markdown(f"""
<div class="legend-box">
<div style="font-weight:700; color:#0f172a; font-size:13.5px; border-bottom:1px solid #cbd5e1; padding-bottom:4px; margin-bottom:8px;">Lejant (Harita Açıklaması)</div>
<div style="font-size:11.5px; font-weight:700; color:#475569; text-transform:uppercase; letter-spacing:0.4px; margin-bottom:3px;">Model Uygunluk Skoru (0–1)</div>
<div style="margin-bottom:8px; line-height:1.55;">
<span style="color:#d73027; font-size:14px;">●</span> Çok Yüksek (≥ 0,75)<br>
<span style="color:#fc8d59; font-size:14px;">●</span> Yüksek (0,60 – 0,74)<br>
<span style="color:#eab308; font-size:14px;">●</span> Orta-Yüksek (0,50 – 0,59)
</div>
<div style="font-size:11.5px; font-weight:700; color:#475569; text-transform:uppercase; letter-spacing:0.4px; margin-bottom:4px; border-top:1px dashed #e2e8f0; padding-top:6px;">Keşifsel Dış Kontrol ({aktif_sutun})*</div>
<div style="margin-bottom:8px; line-height:1.45; font-size:12px;">
<div style="display:flex; align-items:flex-start; gap:6px; margin-bottom:5px;">
<span style="display:inline-block; background:#1e3a8a; color:#fff; width:18px; height:18px; border-radius:50%; text-align:center; line-height:18px; font-size:11px; flex-shrink:0;">★</span>
<span><b>Doğrulanmış Konum (n={n_temiz_donem}):</b> Bilinen höyük/yerleşim</span>
</div>
<div style="display:flex; align-items:flex-start; gap:6px;">
<span style="display:inline-block; background:#94a3b8; color:#fff; width:18px; height:18px; border-radius:50%; text-align:center; line-height:18px; font-size:11px; font-weight:bold; flex-shrink:0;">?</span>
<span><b>Belirsiz Konum (n={n_supheli_donem}):</b> Atlas/metin kaynaklı; skor yorumlanmaz</span>
</div>
</div>
<div style="font-size:11.5px; font-weight:700; color:#475569; text-transform:uppercase; letter-spacing:0.4px; margin-bottom:3px; border-top:1px dashed #e2e8f0; padding-top:6px;">Referans Bilgisi</div>
<div style="line-height:1.45; font-size:11.5px; color:#334155;">
<span style="color:#334155; font-weight:bold;">- - -</span> Çalışma Alanı (36°–41° K, 26°–32,5° D)<br>
<span style="color:#64748b; font-size:10.5px;"><i>*Pleiades'ten alınan ve model eğitiminde kullanılmayan bağımsız kayıtlar. Koordinat Sistemi: WGS84 (EPSG:4326).</i></span>
</div>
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

# Filtreleme
filtreli = df[df[aktif_sutun] >= esik].copy()
if len(filtreli) > 400:
    filtreli = filtreli.sort_values(by=aktif_sutun, ascending=False).head(400)

# Coğrafi ve tarihi açıklama üreteci
def gerekce_olustur(row, donem, skor):
    egim = row.get("slope", 0)
    yukselti = row.get("elevation", 0)
    su = row.get("dist_water_m", 0) / 1000.0  # km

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

    if donem == "Kalkolitik":
        tarih = (
            "Kalkolitik Çağ'da insanlar genellikle tarıma uygun düzlükleri ve su kaynaklarına yakın "
            "alanları tercih etmiştir. Model sonuçlarımızda da eğimin en belirleyici faktör çıkması "
            "(önem skoru: 0.2044) bu tarihsel bilgiyle birebir örtüşmektedir."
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
        f"<b>Arazi Özellikleri:</b> Seçilen nokta <b>{yuk_metin}</b> ({yukselti:.0f} m) ve <b>{arazi}</b> "
        f"({egim:.1f}° eğim) yapısındadır. Güncel haritalara göre en yakın su kaynağına mesafesi yaklaşık "
        f"<b>{su:.1f} km</b>'dir.<br><br>"
        f"<b>Tarihsel Yorum ve Model Bulgusu:</b> {tarih}<br><br>"
        f"<b>Önemli Not:</b> Bu <b>{skor:.2f}</b> skoru burada kesin bir antik kent olduğu anlamına gelmez; "
        f"çevresel koşullar açısından bilinen antik yerleşimlere ne kadar benzediğini gösteren <i>göreli bir "
        f"uygunluk skorudur</i>. Yüksek skorlu olup bilinen yerleşim bulunmayan yerler henüz araştırılmamış "
        f"olabileceği gibi; zamanla toprak/alüvyon altında kalmış ya da günümüzdeki şehirleşme ve tarım "
        f"faaliyetleri yüzünden kaybolmuş da olabilir."
    )

# 4. ORTA BÖLÜM: HARİTA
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

# Model uygunluk noktaları
fg_model = folium.FeatureGroup(name=f"Model Uygunluk Izgarası ({secili_donem})", show=True)
for _, row in filtreli.iterrows():
    skor = row[aktif_sutun]
    renk = "#d73027" if skor >= 0.75 else ("#fc8d59" if skor >= 0.60 else "#eab308")
    konum_bilgisi = row.get("konum", "Seçilen Bölge")
    folium.CircleMarker(
        location=[row["latitude"], row["longitude"]],
        radius=5,
        color=renk,
        fill=True,
        fill_color=renk,
        fill_opacity=0.85,
        weight=1,
        tooltip=f"{konum_bilgisi} | Skor: {skor:.2f} | Eğim: {row['slope']:.1f}°"
    ).add_to(fg_model)
fg_model.add_to(m)

# Pleiades bağımsız dış kontrol katmanları (seçilen çağa göre filtrelenmiş)
if pleiades_df is not None:
    if len(p_donem) > 0:
        fg_temiz = folium.FeatureGroup(name=f"★ Pleiades — Doğrulanmış ({aktif_sutun}, n={n_temiz_donem})", show=True)
        fg_supheli = folium.FeatureGroup(name=f"? Pleiades — Belirsiz ({aktif_sutun}, n={n_supheli_donem})", show=True)

        for _, r in p_donem.iterrows():
            ad = r["name"]
            donem = r["donem"]
            skor_p = r["skor"]
            mesafe_str = f"{r['en_yakin_luwian_km']:.2f} km" if "en_yakin_luwian_km" in r and pd.notna(r["en_yakin_luwian_km"]) else "-"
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
                durum_str = "Üst %25 dilimde" if skor_p >= 0.170 else "Üst %25 dışında (~500 m çevre medyanı: 0.613)"
                popup_html = f"""
                <div style="font-size:12px; width:220px;">
                    <b>★ {ad}</b><br>
                    <b>Dönem:</b> {donem}<br>
                    <b>Model Skoru (Kurulum C):</b> {skor_p:.3f}<br>
                    <b>Eğitime Mesafe:</b> {mesafe_str}<br>
                    <b>Durum:</b> {durum_str}<br>
                    <i style="color:#555;">Kaynak: Pleiades (eğitimde yer almaz)</i>
                </div>
                """
                folium.Marker(
                    location=[r["latitude"], r["longitude"]],
                    popup=folium.Popup(popup_html, max_width=250),
                    tooltip=f"★ {ad} (Skor: {skor_p:.3f})",
                    icon=folium.Icon(color="darkblue", icon="star", prefix="fa"),
                ).add_to(fg_temiz)

        if n_temiz_donem > 0:
            fg_temiz.add_to(m)
        if n_supheli_donem > 0:
            fg_supheli.add_to(m)
else:
    st.warning("`pleiades_dogrulama_skorlu.csv` bulunamadığı için dış kontrol katmanı gösterilemiyor.")

folium.LayerControl(collapsed=True).add_to(m)

st.caption(f"Haritada **{secili_donem}** dönemi için skoru **{esik:.2f}** ve üzeri olan **{len(filtreli)}** uygunluk noktası ile bu döneme ait **{n_temiz_donem} doğrulanmış (★)** ve **{n_supheli_donem} belirsiz (?)** Pleiades kaydı gösteriliyor.")

harita_cikti = st_folium(m, width=None, height=480, returned_objects=["last_object_clicked"])

# Keşifsel Dış Kontrol Uyarı Kutusu
with st.expander("Keşifsel Dış Kontrol (Pleiades, eğitimde yer almayan yerleşimler) — Sınırlılıklar", expanded=False):
    st.markdown("""
    Bu katman istatistiksel doğrulama değil, **keşifsel bir kontroldür**. **Dondurulmuş model (Kurulum C)** havuzlanmış Random Forest olup **DEM (`TR_DEM_100m`) ve Eğim (`TR_Slope_100m`)** değişkenlerini kullanır. Temiz/şüpheli ayrımı skorlara bakılmadan koordinat kaynağına göre yapılmıştır.

    * **Konumu bilinen *n*=5 yerleşim (★, tüm dönemler):** Model AUC = **0,901** [bootstrap %95 GA: 0,761–0,992; *n*=5'te bootstrap GA'sı belirsizliği olduğundan az gösterebilir], eğim-tek-değişken taban çizgisi AUC = **0,746** (fark bu örneklemle yorumlanamaz). Yerleşimlerin **4/5'i (%80,0; %95 Clopper-Pearson GA: %28,4–%99,5)** arka planın üst %25 diliminde yer almış; yalnızca Çobantepe (MBA, skor = 0,099) üst %25 dışında kalmıştır (ancak arka plan medyanı olan 0,037'nin üstündedir).
    * **Atlas/metin kaynaklı 3 kayıt dâhil *n*=8 (?, tüm dönemler):** AUC = **0,828** [GA: 0,688–0,947], üst %25: **5/8 (%62,5; GA: %24,5–%91,5)**. Bu 3 kaydın skorları konum belirsizliği nedeniyle yorumlanmamalıdır.
    * **Sınırlılıklar:** Örneklem çok küçük olduğundan genelleme yapılamaz. Pleiades, Luwian Studies ile aynı arkeolojik literatüre dayanabilir. Çobantepe (2,8 km) ve Çukuriçi Höyük (3,0 km) eğitim noktalarına yakındır. Asıl geçerlilik ölçüsü mekânsal *GroupKFold*'dur.
    """)

# 5. ALT BÖLÜM: TIKLANAN NOKTANIN AÇIKLAMA PARAGRAFI
tiklanan = harita_cikti.get("last_object_clicked")

if tiklanan:
    t_lat, t_lon = tiklanan["lat"], tiklanan["lng"]
    filtreli["mesafe"] = (filtreli["latitude"] - t_lat)**2 + (filtreli["longitude"] - t_lon)**2
    min_mesafe = filtreli["mesafe"].min()
    if min_mesafe < 0.05:
        secili = filtreli.loc[filtreli["mesafe"].idxmin()]
        skor = secili[aktif_sutun]
        metin = gerekce_olustur(secili, secili_donem, skor)
        konum_baslik = secili.get("konum", "Seçilen Bölge")

        st.markdown(f"""
        <div class="detail-box">
            <div style="display:flex; justify-content:space-between; align-items:flex-start; margin-bottom:10px;">
                <div>
                    <h4>📍 {konum_baslik} <span style="font-size:13px; font-weight:normal; color:#64748b;">({secili['latitude']:.3f}° K, {secili['longitude']:.3f}° D)</span></h4>
                    <p style="font-size:12px; color:#64748b; margin:2px 0 0 0;">Günümüz idari konumu (yaklaşık). Antik dönem sınırlarıyla ilgisi yoktur.</p>
                </div>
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
    st.info("Yukarıdaki haritadan herhangi bir kırmızı/turuncu noktaya tıkladığında, o bölgenin **günümüz konumu**, **göreli uygunluk skoru** ve **coğrafi/tarihi açıklaması** burada açılacaktır. Yıldız (★) ve soru işareti (?) ikonlarına tıkladığınızda ise Pleiades dış kontrol detayları açılır.")
