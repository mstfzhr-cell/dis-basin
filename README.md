# Dış Basın

Yabancı basında **Türkiye**, **ekonomi**, **siyaset** ve **teknoloji** haberleri — 12 saatte bir (08:00 ve 20:00) otomatik güncellenen, Türkçe özetli telefon uygulaması.

- 20 büyük kaynak: Reuters, AP, Bloomberg, Financial Times, The Economist, New York Times, The Guardian, BBC, Al Jazeera, DW, France 24, Euronews, Politico Europe, Foreign Policy, Al-Monitor, CNBC, The Verge, Ars Technica, TechCrunch, Wired
- Haber yağmuru yok: her güncellemede en fazla **Türkiye 10, Ekonomi 6, Siyaset 6, Teknoloji 6** haber
- Birden çok kaynakta geçen haberler öne çıkar ve tek kartta birleşir

## Kurulum (bir kerelik, ~10 dakika)

1. **Depo oluşturun:** github.com → sağ üstte **+** → **New repository** → isim: `dis-basin` → **Public** seçili kalsın → **Create repository**.
2. **Dosyaları yükleyin:** Açılan sayfada **uploading an existing file** bağlantısına tıklayın. Bilgisayarınızda zip'i açın, `disbasin` klasörünün **içindeki her şeyi** (klasörün kendisini değil) sayfaya sürükleyin → **Commit changes**.
3. **Kontrol:** Depoda `.github` klasörü görünüyor mu? Görünmüyorsa: **Add file → Create new file** → isim kutusuna `.github/workflows/update.yml` yazın → bu dosyanın içeriğini yapıştırın → **Commit changes**.
4. **Siteyi açın:** **Settings → Pages** → *Source* kısmında **GitHub Actions** seçin.
5. **İlk güncellemeyi başlatın:** **Actions** sekmesi → soldan **Haberleri güncelle** → **Run workflow** → yeşil düğme. 2-3 dakika sonra yeşil tik çıkar.
6. **Telefona ekleyin:** Android'de Chrome ile `https://KULLANICI-ADINIZ.github.io/dis-basin/` adresini açın → sağ üstte **⋮** → **Ana ekrana ekle** (veya **Uygulamayı yükle**).

Bundan sonra hiçbir şey yapmanıza gerek yok; GitHub her gün 08:00 ve 20:00'de haberleri kendisi yeniler.

## Ayar değiştirmek

`scripts/fetch_news.py` dosyasının başında:
- `LIMITS` → bölüm başına haber sayısı
- `FEEDS` → kaynak listesi (eklemek/çıkarmak için satır ekleyip silin)
- `TURKEY_PATTERNS_CI` → Türkiye haberlerini yakalayan kelimeler

Güncelleme saatleri: `.github/workflows/update.yml` içindeki `cron` satırı (UTC saatiyle).

## Notlar

- Başlık ve özetler ücretsiz otomatik çeviriyle Türkçeleştirilir; haberin tamamı için başlığa dokunun.
- Bazı siteler (FT, Economist, Bloomberg, NYT) ücretli abonelik isteyebilir.
- Bir güncellemede hiç haber gelmezse önceki liste korunur.
