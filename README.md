# Uydu destekli sulama asistanı

Tarlanın sınırını bir kez girersiniz. Program her sabah:

1. Sentinel-2 uydusunun son bulutsuz görüntüsünden tarlanın **NDVI** (bitki gelişimi) ve **NDMI** (yaprak suyu) haritasını çıkarır,
2. Open-Meteo'dan dünün ve önümüzdeki 7 günün **ET0** (buharlaşma) ve yağış değerlerini alır,
3. Tarlayı NDVI'ya göre 3 bölgeye ayırıp her bölgenin toprak su dengesini (FAO-56) hesaplar,
4. "Orta bölge: 2 gün sonra 125 mm, yaklaşık 24 saat" gibi bir öneri üretip `docs/oneri.json` dosyasına yazar,
5. Sulama bugün veya yarın gerekiyorsa **Telegram** ile çiftçinin telefonuna bildirim gönderir.

Telefon ekranı `docs/` klasöründeki web uygulamasıdır. GitHub Pages ile yayınlanır, telefonda “Ana ekrana ekle” denince uygulama gibi açılır.

Hiçbir veri kaynağı ücret, üyelik ya da anahtar istemez.

## Dosyalar

| Dosya | Ne işe yarar |
| --- | --- |
| `tarla.json` | Tarlanın sınırı (boylam, enlem), toprak türü, sulama yöntemi, ekim/hasat tarihleri, debi |
| `sulamalar.csv` | Bu sezon gerçekten yapılan sulamalar (tarih, saat). Boşsa önerilere uyulduğu varsayılır |
| `calistir.py` | Günlük öneri |
| `gecmis_sezon.py` | Geçen sezon: asistan ne önerirdi, çiftçi ne verdi? Rapor tabloları ve grafikleri |
| `asistan/uydu.py` | Sentinel-2 okuma, NDVI ve NDMI |
| `asistan/hava.py` | Open-Meteo ET0, yağış, tahmin |
| `asistan/model.py` | Bölgeleme, NDVI → Kc, su dengesi, öneri |
| `docs/` | Telefon uygulaması (index.html) ve her gün güncellenen oneri.json, harita.png |
| `.github/workflows/gunluk.yml` | Her sabah 06:00'da otomatik çalıştırma |
| `ornek/` | Harran örnek tarlası için 2026 hava verisi ve örnek çiftçi takvimi |

## Bilgisayarda çalıştırma

Python 3.10 veya üstü gerekir.

```
pip install -r requirements.txt
python calistir.py --tarih 2026-08-12          # 12 Ağustos'u "bugün" gibi çalıştırır (sunum için)
python gecmis_sezon.py --ciftci ornek/ciftci_2026_ornek.csv --wapor
```

İlk çalıştırma uydu görüntülerini indirdiği için birkaç dakika sürer. Sonrakiler `onbellek/` klasörünü kullanır.
Telefon ekranını bilgisayarda görmek için: `python -m http.server -d docs 8000`, sonra tarayıcıda `http://localhost:8000`.

## Gerçek tarlaya geçmek

1. **Sınır:** Google Maps'te tarlanın köşelerine sırayla basıp koordinatları (enlem, boylam) yazın. `tarla.json` içindeki `sinir` listesine **[boylam, enlem]** sırasıyla girin. Boylam Türkiye'de 26–45, enlem 36–42 arasındadır.
2. **Tarihler:** `ekim`, `son_sulama`, `hasat`. `bolge_donemi` için geçen yılın en yeşil 30 gününü girin (ikinci ürün mısırda genelde Ağustos ortası – Eylül ortası).
3. **Toprak:** `kil`, `tin` veya `kum`. **Yöntem:** `salma`, `yagmurlama` veya `damla`. **Debi:** pompanın ya da prizin m³/saat değeri.
4. `mgrs` alanını silebilirsiniz. Program uydu sahnelerini kendisi bulur. Bu alan yalnızca yedek yol içindir.

## Geçen sezon analizi (araştırma sorusu)

Çiftçinin 2026 sulamalarını `ciftci_2026.csv` dosyasına yazın:

```
tarih,saat
2026-07-03,56
2026-07-12,40-60
```

Saat yerine `mm` sütunu da kullanılabilir. Çiftçi tam hatırlamıyorsa `40-60` gibi bir aralık yazın. Program en az ve en çok iki senaryo hesaplar, sonucu "%X ile %Y arası" diye verir.

```
python gecmis_sezon.py --ciftci ciftci_2026.csv --wapor
```

`sonuclar/` klasörüne şunları yazar:
- `ozet.md`: su miktarı, sulama sayısı, susuz gün ve kayıp tablosu, tasarruf aralığı, NDMI testi, WaPOR doğrulaması
- `sezon.png`: her bölge için su eksikliği grafiği (rapor için hazır)
- `gunluk.csv`: her günün hesabı (Excel'de açılır)
- `bolgeler.png`: bölge haritası

## Her sabah otomatik çalıştırma (GitHub)

1. github.com'da yeni bir depo açın, bu klasördeki her şeyi yükleyin.
2. **Settings → Pages**: Source = “Deploy from a branch”, Branch = `main`, klasör = `/docs`. Birkaç dakika sonra telefon adresi `https://KULLANICI.github.io/DEPO/` olur.
3. **Settings → Actions → General → Workflow permissions**: “Read and write” seçin.
4. Telegram bildirimi için (isteğe bağlı):
   - Telegram'da `@BotFather`'a `/newbot` yazın, adını verin, size bir **token** verir.
   - Çiftçinin telefonundan bu bota bir mesaj atın. Sonra tarayıcıda `https://api.telegram.org/bot<TOKEN>/getUpdates` açın, `"chat":{"id":...}` içindeki sayıyı alın.
   - Depoda **Settings → Secrets and variables → Actions** bölümüne `TELEGRAM_TOKEN` ve `TELEGRAM_CHAT` ekleyin.
5. **Actions** sekmesinden “Günlük sulama önerisi” → “Run workflow” ile ilk kez elle çalıştırın.

**Sunum modu:** Depoda **Settings → Secrets and variables → Actions → Variables** altında `DEMO_TARIH` değişkeni varsa (ör. `2026-08-12`), otomatik çalışma o günü "bugün" kabul eder ve bildirim göndermez. Gerçek sezon başlayınca bu değişkeni silin.

Sezon dışında (ekimden önce) uygulama "Öneriler ekimden sonra başlayacak" der. Jüriye göstermek için bilgisayarda `--tarih 2026-08-12` ile geçmiş bir günü çalıştırıp `docs/` klasörünü yükleyin.

## Model özeti

- Bitki örtüsü: fc = (NDVI − 0,15) / 0,70
- Bitki katsayısı: Kc = 0,15 + 1,00·fc + 0,25·(1 − fc)
- Kök derinliği 0,3 m'den 1,0 m'ye fc ile büyür. TAW = 1000·(θFC − θWP)·Zr, RAW = p·TAW
- Su eksikliği: Dr = Dr(dün) − etkili yağış − net sulama + Ks·Kc·ET0
- Dr ertesi gün RAW'ı geçecekse ve 2 gün içinde anlamlı yağış yoksa sulama önerilir. Önerilen net miktar Dr'dir, brüt miktar = net / yöntem verimi.

Kaynak: Allen vd. (1998), FAO Sulama ve Drenaj Yayını 56.
