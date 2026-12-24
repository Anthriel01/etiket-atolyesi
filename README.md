# Etiket Atölyesi

Bilgisayarında çalışan etiketleme ve düzeltme aracı. Her şey `http://127.0.0.1:8790` adresinde, veriler kendi klasörlerinde kalır.

- **Ses:** sesi dinle, okunan kelime transkriptte vurgulansın, yanlışı yerinde düzelt. Düzeltme gerçek dosyaya yazılır.
- **Görsel:** isim ve renk sahibi gruplar oluştur, fotoğraflardaki nesneleri kutuya al, YOLO ya da COCO olarak dışa aktar.
- **Öneriler:** yapay zeka ajanları düzeltme önerir, sen onaylamadan hiçbir dosya değişmez.

## Çalıştırma

`baslat.bat` dosyasına çift tıkla (Python 3.12+, Node.js ve ffmpeg gerekir). İlk açılışta kurulum yapılır.

## Ses kaynakları

| Kaynak | Transkript nerede | Düzeltme ne zaman yazılır |
|---|---|---|
| Klasör (wav, flac, mp3, ogg, m4a...) | aynı adlı `.txt` | anında |
| Tablo (`csv`, `tsv`, `jsonl`) | metin sütunu | anında |
| `parquet` (düz ses sütunu ya da Hugging Face biçimi) | metin sütunu | **Dosyaya işle** düğmesiyle |
| `tar`, `tar.gz`, `tgz` | içindeki `.txt` ya da tablo | **Dosyaya işle** düğmesiyle |

Parquet ve arşiv her düzeltmede baştan yazılmak zorunda olduğu için düzeltmeler önce `data/atolye.db` içinde birikir. Uygulama kapansa da kaybolmaz.

İlk yazmadan önce orijinal dosya yanındaki `.etiket-yedek/` klasöründe saklanır. Dosya dışarıdan değişmişse üzerine yazılmaz, uyarı çıkar.

Veride kelime zamanları (`words` ya da `segments`) varsa vurgu gerçektir. Yoksa sesin dolu yerlerinden tahmin edilir ve ekranda "vurgu yaklaşık" yazar.

### Kısayollar

| Tuş | İş |
|---|---|
| Ctrl+Boşluk (metin dışında Boşluk) | oynat, durdur |
| Alt+← / Alt+→ | 2 sn geri, ileri |
| Ctrl+Enter | tamam işaretle, sonrakine geç |
| Alt+↑ / Alt+↓ | önceki, sonraki kayıt |
| Alt+X | sorunlu işaretle |
| Dalga formunda sürükle, Alt+L | seçtiğin bölümü ya da son 3 saniyeyi döngüde çalar (Esc kapatır) |
| Ctrl+tık | o kelimeden çal |

## Görsel etiketler

Etiketler fotoğraf klasöründeki `.etiket/` içinde durur, klasörle birlikte taşınır. Dışa aktarırken verdiğin isimle `disa-aktarim/<isim>/yolo` (ya da `coco`) klasörü açılır. Var olan bir çıktının üstüne hiç yazılmaz, bu yüzden asıl görselleri silsen de eski çıktılar tam kalır. Görseller mümkünse kopyalanmaz, aynı dosyaya ikinci bir ad verilir (hardlink): Windows klasör boyutunda iki kez sayar ama diskte bir kez yer kaplar. Bu yüzden asıl fotoğrafı bir programla açıp üstüne kaydedersen çıktıdaki de değişebilir. 
**Doğrulama ayrımı:** Dışa aktarırken "Videoya göre ayır" aynı videonun karelerini bölmez, böylece ölçülen başarı şişmez. Video, dosya adından anlaşılır: `goruntu-isleme` aracının `video_00012_00004500ms.jpg` biçimi ya da `video_0012.jpg` gibi numaralı adlar. Bir grup yalnız tek videoda varsa o video eğitimde kalır. "Ayırma" seçilirse YOLO dosyasında `val`, `train` ile aynı klasördür ve sonuç gerçek başarıyı göstermez.

**Araları doldurma (V):** Etiketli iki kare arasındaki boş kareleri, kareler arasındaki gerçek zamana göre düz çizgide hesaplar. Nesne kıvrılıyorsa araya bir kare daha etiketle. Doldurulanlar tamam işaretlenmez, **Kontrol** süzgecinde onayını bekler.

## Hata taraması

Üst çubuktaki liste simgesi. Bulduğuna tıklayınca o kayda gider, hiçbir şeyi kendisi değiştirmez.

- **Ses:** boş metin, süresiyle uyuşmayan metin, takılıp tekrar eden söz, beklenmeyen karakter, q/w/x geçen kelime, rakam, boşluk hatası.
- **Görsel:** üst üste iki kutu, çok küçük ya da görseli kaplayan kutu, açılamayan dosya, kontrol edilmemiş kutular.

### Kısayollar

| Tuş | İş |
|---|---|
| Sürükle | kutu çizer (Shift ile başka kutunun üstünde de) |
| Gruba atadığın tuş | imlecin yerine o gruptan hazır kutu koyar (tuşu grup adının yanındaki kutucuktan ata) |
| C | önceki görselin kutularını kopyalar |
| V | önceki etiketli kareyle bu karenin arasındaki boş kareleri doldurur |
| 1-9, G | grup seçer (kutu seçiliyse grubunu değiştirir), yeni grup |
| Enter | tamam işaretler, sonrakine geçer |
| A / D ya da oklar | önceki, sonraki görsel |
| Tekerlek, Boşluk+sürükle, F | yakınlaştırır, kaydırır, sığdırır |
| Del, Ctrl+Z, Ctrl+Shift+Z | siler, geri alır, yineler |
| ? | tüm kısayollar |

## Ajanla canlı etiketleme

Ajan, görselleri senin ekranında etiketler: görsel açılır, kutular gözünün önünde belirir.

1. Görsel ekranında **Ajanla etiketle** düğmesine bas ve modu seç.
   - **Otomatik:** verdiğin sayıda görseli ya da sen durdurana kadar arka arkaya etiketler. Bitince **Kontrole başla** ile hepsinden geçersin.
   - **Tek tek:** bir görseli etiketler ve bekler. Kontrol edip `Enter`'a basınca sıradakine geçer.
2. Çıkan metni kopyalayıp kullandığın ajana (Claude Code, Codex, agy...) yapıştır.

Ajan yalnız sen oturum açıkken, yalnız o projeye ve yalnız sırası gelen görsele yazabilir. Kutusu olan ya da tamam işaretli görsellere dokunmaz, hiçbir görseli kendisi tamam işaretlemez. **Durdur** dediğin an yazamaz. MCP ile bağlanan ajanlar komut satırından belirgin biçimde hızlıdır.

## Ajan bağlama

Canlı oturum dışında ajanlar yalnız öneri gönderir. Uygulama açıkken:

```bash
# Komut satırı (JSON çıktı)
cd backend
.venv\Scripts\python.exe -m app.agent.cli sources
.venv\Scripts\python.exe -m app.agent.cli --author codex suggest-text <kaynak> <anahtar> "düzeltilmiş metin" --note "neden"
```

MCP (stdio) kullanan istemciler için:

```json
{
  "mcpServers": {
    "etiket-atolyesi": {
      "command": "C:\\Project\\etiket-atolyesi\\backend\\.venv\\Scripts\\python.exe",
      "args": ["-m", "app.agent.mcp_server"],
      "env": { "PYTHONPATH": "C:\\Project\\etiket-atolyesi\\backend", "ATOLYE_AJAN": "claude" }
    }
  }
}
```

HTTP sözleşmesi: [docs/SPEC.md](docs/SPEC.md).

## Drive ve Colab

Bilgisayarda **Masaüstü için Google Drive** uygulaması açıksa Drive, klasör seçicinin en üstünde kendiliğinden çıkar.

- **Doğrudan Drive'da çalışma:** Drive klasörünü normal klasör gibi ekle, düzeltme ve etiketler Drive'daki dosyaya yazılır.
- **Bilgisayara indirme:** Yavaş gelirse seçicideki "Bilgisayara indir" klasörü `veri/` altına kopyalar. Kesilirse aynı düğme kaldığı yerden sürer, buradaki dosyaların üstüne yazmaz. İndirilen kopyadaki değişiklikler Drive'a gitmez.
- **Dışa aktarımı gönderme:** Dışa aktar penceresindeki "Gönder", çıktıyı tek zip ya da klasör olarak Drive'a (ya da başka klasöre) kopyalar. Hedefteki aynı isimli çıktının üstüne yazmaz.

Drive uygulaması yoksa "Gönder" ile alınan zip, tarayıcıdan Drive'a elle yüklenebilir. Başka ortamda çalıştırmak için ayarlar ortam değişkenleridir: `ATOLYE_DATA` (veritabanı ve önbellek), `ATOLYE_VERI` (varsayılan veri klasörü), `ATOLYE_HOSTS` (izin verilen ek adresler). Giriş sistemi yoktur, uygulamayı internete açma.

## Geliştirme

```
backend\.venv\Scripts\python.exe -m pytest backend
cd frontend && npm run dev
```

| Eklenecek şey | Nereye |
|---|---|
| Yeni ses biçimi | `adapters/audio/` içinde `DatasetProvider`, `container.py` içinde bir satır |
| Yeni hata denetimi | `services/audio_checks.py` içinde `RULES` listesine bir kural |
| Yeni dışa aktarma | `adapters/images/exporters.py` içinde `LabelExporter`, `container.py` içinde bir satır |
| Yeni öneri türü | `services/suggestions.py` içinde `SuggestionKind`, `container.py` içinde bir satır |
| Yeni sayfa | `frontend/src/pages/`, `App.tsx` içinde bir satır |
