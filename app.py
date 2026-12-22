# Coğrafi ve tarihi açıklama üreteci (TÜBİTAK 2204-A Jüri Standartı)
def gerekce_olustur(row, donem, skor):
    egim = row.get("slope", 0)
    yukselti = row.get("elevation", 0)
    su = row.get("dist_water_m", 0) / 1000.0  # km

    # Morfometrik sınıflandırma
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

    # Döneme özgü arkeolojik bağlam ve model bulgusu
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
